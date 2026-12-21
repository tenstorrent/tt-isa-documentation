# `RV_PACR` (Pack one tile to L1, described by GPRs)

**Summary:** On Quasar, packs one tile from `Dst` (packer 0) or [`SrcS`](SrcS.md) (packer 1) to L1, as [`PACR_TILE`](PACR_TILE.md) does, or untilizes one as [`PACR_UNTILIZE`](PACR_UNTILIZE.md) does, but takes its packer, its buffer, its formats and its addresses from three GPRs of the TRISC that pushes it, rather than from a [buffer descriptor](BufferDescriptors.md) and the packer's configuration.

Wormhole and Blackhole do not have this instruction.

**Backend execution unit:** [Packers](Packers/README.md)

## Syntax

```c
TT_RV_PACR(/* u5 */ RegIdx2, /* u5 */ RegIdx1, /* u5 */ RegIdx0)
```

## Encoding

![](../../Diagrams/Out/Bits32_RV_PACR.svg)

The opcode is 0x35. `RegIdx0`, `RegIdx1` and `RegIdx2` name GPRs of the TRISC that pushes the instruction, and the instruction carries their values, as they were when it was pushed, to the packer. Only an instruction pushed in the first word of a TRISC store with the custom encoding carries them: one pushed any other way, or emitted by the MOP Expander or the Replay Expander, has no operands of its own, and is `UndefinedBehavior`. The model below takes the instruction from these three:

```c
uint32_t Operand0; // GPR RegIdx0
uint32_t Operand1; // GPR RegIdx1
uint32_t Operand2; // GPR RegIdx2
```

|Operand|Bits|Meaning|
|---|---|---|
|`Operand0`|1:0|The packer: 0 reading `Dst`, 1 reading `SrcS` (2 and 3 are reserved)|
|`Operand0`|19:2|The buffer's start in L1, in 16-byte units|
|`Operand0`|22:20|The tile shape: 0 16x16x4, 1 16x16x1, 2 16x8x1, 3 16x4x1, 4 16x2x1, 5 16x1x1 (6 and 7 are reserved)|
|`Operand0`|23|Untilize|
|`Operand0`|24|Address the tile by the tile counters from the buffer's start, rather than by raw addresses|
|`Operand0`|25, 26|Step the `Src` and `Dst` tile counters by one|
|`Operand1`|7:0|The L1 [format](BufferDescriptors.md#format-codes)|
|`Operand1`|15:8|The register format, in place of the packer's `IN_DATA_FORMAT`|
|`Operand1`|31:16|For an untilize, the tensor row stride, in 16-datum groups|
|`Operand2`|0|`ClrDatValid`|
|`Operand2`|10:1|The first register row, for raw addresses|
|`Operand2`|28:11|For raw addresses, the tile's own address in L1, in 16-byte units; for an untilize, the first 16-datum group, counted from the buffer's start plus `UNTILIZE_DST_ADDR_OFFSET`|

## Functional model

```c
uint32_t Sel = Operand0 & 3;
if (Sel >= 2) {
  UndefinedBehavior(); // A reserved packer
}
bool Untilize = (Operand0 >> 23) & 1;
if (Untilize) {
  QuasarPackUntilize(Sel, 0, 0, 0, 0, Operand2 & 1, true, Operand0, Operand1, Operand2);
} else {
  QuasarPack(Sel, true, false, false, 0, 0, 0, 0, 0, 0, 0, 0, 0, Operand2 & 1, true, Operand0, Operand1, Operand2);
}
```

`QuasarPack` is described with the [packers](Packers/README.md#functional-model-of-a-pack-on-quasar), and `QuasarPackUntilize` with [`PACR_UNTILIZE`](PACR_UNTILIZE.md). Without untilize, the pack is a whole tile, of the shape `Operand0` gives, in the format of `Operand1` bits 7:0, to a buffer with no FIFO; it reads no descriptor and not the packer's `IN_DATA_FORMAT`, but the rest of the packer's configuration applies. Its addresses see the packer's face and row counters as 0, but those counters still wrap at the tile's faces and rows, as for `PACR_TILE`. With `Operand0` bit 24 set, it packs from the register tile the `Src` tile counter names to the tile the `Dst` tile counter names of the buffer at `Operand0` bits 19:2. With it clear, it packs from register row `Operand2` bits 10:1 (plus packer 1's offset into `SrcS`, but not `SRC_ADDR_OFFSET`) to the tile at `Operand2` bits 28:11 (an MX tile's scale section first, then its data), and the tile counters take no part. Either way, `Operand0` bits 25 and 26 then step the `Src` and `Dst` tile counters by one, the `Dst` tile counter wrapping at `WRAP_TILE_DIM` as usual, and `ClrDatValid` hands the rows back and sets the packer's three `Src` counters to zero. With raw addresses, `READ_MODE` bit 0 does not transpose `Operand2`'s register row. Packer 1 runs an `RV_PACR` when it is issued, without waiting for its `SrcS` bank: one issued before the bank has been handed to packer 1 is `UnsupportedFunctionality`.

An untilize (`Operand0` bit 23) is `PACR_UNTILIZE`'s, on packer 0 only, with the buffer starting at `Operand0` bits 19:2 in the format of `Operand1` bits 7:0, which must be of the 16x16x4 shape; the register rows from `Operand2` bits 10:1 with raw addresses and from row 0 with `Operand0` bit 24, the first 16-datum group `UNTILIZE_DST_ADDR_OFFSET` plus `Operand2` bits 28:11 (the face counters take no part), and the tensor rows `Operand1` bits 31:16 groups apart. Afterwards the face counters keep their values, and the tile counters step only where `Operand0` bits 25 and 26 say so. An untilize with packer 1 is `UnsupportedFunctionality`.

The other bits of the three operands are not read.
