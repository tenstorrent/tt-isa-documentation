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
uint32_t Sel = Operand0 & 3;
bool Tilize = Operand0.Bit[23];
if (Tilize) {
  QuasarUnpackTilize(Sel, 0, 0, 0, 0, Operand2 & 1, true, Operand0, Operand1, Operand2);
} else {
  uint32_t Target = Sel == 2 ? 3 : Sel == 3 ? 2 : Sel; // 0 for SrcA, 1 for SrcB, 2 for Dst, 3 for SrcS
  QuasarUnpack(Target, true, false, true, Operand0.Bit[26], Operand0.Bit[25], 0, 0, 0, 0, 0, 0, 0,
               Operand2 & 1, false, 0, false, true, Operand0, Operand1, Operand2);
}
```

`QuasarUnpack` is described with the [unpackers](Unpackers/README.md#functional-model-of-an-unpack-on-quasar), and `QuasarUnpackTilize` with [`UNPACR_TILIZE`](UNPACR_TILIZE.md).

The other bits of the three operands are not read.
