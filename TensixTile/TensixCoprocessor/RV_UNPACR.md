# `RV_UNPACR` (Unpack one tile from L1, described by GPRs)

**Summary:** On Quasar, unpacks one tile from L1 into `SrcA`, `SrcB`, [`SrcS`](SrcS.md) or `Dst`, as [`UNPACR_TILE`](UNPACR_TILE.md) does, or tilizes one as [`UNPACR_TILIZE`](UNPACR_TILIZE.md) does, but takes its unpacker, its buffer, its formats and its addresses from three GPRs of the TRISC that pushes it, rather than from a [buffer descriptor](BufferDescriptors.md) and the unpacker's configuration.

Wormhole and Blackhole do not have this instruction.

**Backend execution unit:** [Unpackers](Unpackers/README.md)

## Syntax

```c
TT_RV_UNPACR(/* u5 */ RegIdx2, /* u5 */ RegIdx1, /* u5 */ RegIdx0)
```

## Encoding

![](../../Diagrams/Out/Bits32_RV_UNPACR.svg)

The opcode is 0x39. `RegIdx0`, `RegIdx1` and `RegIdx2` name GPRs of the TRISC that pushes the instruction, and the instruction carries their values, as they were when it was pushed, to the unpacker. Only an instruction pushed in the first word of a TRISC store with the custom encoding carries them: one pushed any other way, or emitted by the MOP Expander or the Replay Expander, has no operands of its own, and is `UndefinedBehavior`. The model below takes the instruction from these three:

```c
uint32_t Operand0; // GPR RegIdx0
uint32_t Operand1; // GPR RegIdx1
uint32_t Operand2; // GPR RegIdx2
```

|Operand|Bits|Meaning|
|---|---|---|
|`Operand0`|1:0|0: unpacker 0 into `SrcA`, 1: unpacker 1 into `SrcB`, 2: unpacker 2 into `SrcS`, 3: unpacker 0 into `Dst`|
|`Operand0`|19:2|The buffer's start in L1, in 16-byte units|
|`Operand0`|22:20|The tile shape: 0 16x16x4, 1 16x16x1, 2 16x8x1, 3 16x4x1, 4 16x2x1, 5 16x1x1 (6 and 7 are reserved)|
|`Operand0`|23|Tilize|
|`Operand0`|24|Address the tile by the tile counters from the buffer's start, rather than by raw addresses|
|`Operand0`|25, 26|Step the `Dst` and `Src` tile counters by one|
|`Operand1`|7:0|The L1 [format](BufferDescriptors.md#format-codes)|
|`Operand1`|15:8|The register format, in place of the unpacker's `OUT_DATA_FORMAT`|
|`Operand1`|31:16|For a tilize, the tensor row stride, in 16-datum groups|
|`Operand2`|0|`SetDatValid`|
|`Operand2`|10:1|The first register row, for raw addresses or a tilize|
|`Operand2`|28:11|For raw addresses, the tile's own address in L1, in 16-byte units; for a tilize, the first 16-datum group, counted from the buffer's start|

## Functional model

```c
unsigned Sel = Operand0 & 3;
bool Tilize = (Operand0 >> 23) & 1;
if (Tilize) {
  QuasarUnpackTilize(Sel, 0, 0, 0, 0, Operand2 & 1, true, Operand0, Operand1, Operand2);
} else {
  unsigned Target = Sel == 2 ? 3 : Sel == 3 ? 2 : Sel; // 0 for SrcA, 1 for SrcB, 2 for Dst, 3 for SrcS
  QuasarUnpack(Target, true, false, true, (Operand0 >> 26) & 1, (Operand0 >> 25) & 1, 0, 0, 0, 0, 0, 0, 0,
               Operand2 & 1, false, 0, false, true, Operand0, Operand1, Operand2);
}
```

`QuasarUnpack` is described with the [unpackers](Unpackers/README.md#functional-model-of-an-unpack-on-quasar), and `QuasarUnpackTilize` with [`UNPACR_TILIZE`](UNPACR_TILIZE.md). Without tilize, the unpack is a whole tile, of the shape `Operand0` gives, in the format of `Operand1` bits 7:0, from a buffer with no FIFO; it reads no descriptor and not the unpacker's `OUT_DATA_FORMAT`, but the rest of the unpacker's configuration applies. Its addresses see the unpacker's face and row counters as 0, but those counters still wrap at the tile's faces and rows, as for `UNPACR_TILE`. With `Operand0` bit 24 set, it unpacks the tile the `Src` tile counter names from the buffer at `Operand0` bits 19:2, into the register tile the `Dst` tile counter names. With it clear, it unpacks the tile at `Operand2` bits 28:11 (an MX tile's scale section first, then its data) into the register from row `Operand2` bits 10:1, and the tile counters take no part. Either way, `Operand0` bits 26 and 25 then step the `Src` and `Dst` tile counters by one, the `Src` tile counter wrapping at `WRAP_TILE_DIM` as usual, and `SetDatValid` hands the bank on and sets the unpacker's three `Dst` counters to zero.

A tilize (`Operand0` bit 23) is `UNPACR_TILIZE`'s, for the same unpacker and register, with the buffer starting at `Operand0` bits 19:2 in the format of `Operand1` bits 7:0, which must be of the 16x16x4 shape; the first 16-datum group at `Operand2` bits 28:11 (the `Src` face counter takes no part), the tensor rows `Operand1` bits 31:16 groups apart, and the register from row `Operand2` bits 10:1, or with `Operand0` bit 24 from the first row. Afterwards the face counters keep their values, `Dst.Row` goes to 0, and the tile counters step as for an `UNPACR_TILIZE` with its face fields 0 (the `Src` tile counter by 0 into `SrcA`, 1 into `SrcB` and 4 into `Dst`; the `Dst` tile counter by 0), or by one where `Operand0` bit 26 or 25 says so. A tilize with unpacker 2 is `UnsupportedFunctionality`.

The other bits of the three operands are not read.
