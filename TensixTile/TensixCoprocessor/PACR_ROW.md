# `PACR_ROW` (Pack one row to L1)

**Summary:** On Quasar, packs one row of 16 datums from `Dst` (packer 0) or [`SrcS`](SrcS.md) (packer 1) to a [buffer](BufferDescriptors.md) in L1, at its packer's [address counters](ADCs.md#quasars-address-counters) plus the instruction's face and row indices. The `_INC` forms pack at the counters alone, and then step the face and row counters by their fields. Both step the tile counters.

Wormhole and Blackhole do not have these instructions; their packs are [`PACR`](PACR.md).

**Backend execution unit:** [Packers](Packers/README.md)

## Syntax

```c
TT_PACR0_ROW(/* u4 */ DstRow, /* u4 */ SrcRow, /* u2 */ DstFace, /* u2 */ SrcFace, /* u3 */ DstTileStep, /* u2 */ SrcTileStep, /* u5 */ DescSel, /* bool */ ClrDatValid)
```

`TT_PACR1_ROW` and the two `_INC` forms take the same arguments.

## Encoding

![](../../Diagrams/Out/Bits32_PACR_ROW.svg)

|Instruction|Opcode|Packer|Reads|
|---|---|---|---|
|`PACR0_ROW`|0x2A|0|`Dst`|
|`PACR1_ROW`|0x3B|1|`SrcS`|
|`PACR0_ROW_INC`|0x2B|0|`Dst`|
|`PACR1_ROW_INC`|0x6E|1|`SrcS`|

In the `_INC` forms, `SrcFace`, `DstFace`, `SrcRow` and `DstRow` are the steps of the face and row counters, rather than indices.

The model below takes the instruction from these two:

```c
uint32_t Packer; // 0 for the PACR0_ forms, 1 for PACR1_
bool Inc;        // true for the _INC forms
```

## Functional model

```c
QuasarPack(Packer, false, true, Inc, 0, 0, SrcTileStep, DstTileStep, SrcFace, DstFace, SrcRow, DstRow, DescSel, ClrDatValid);
```

`QuasarPack` is described with the [packers](Packers/README.md#functional-model-of-a-pack-on-quasar). It reads register row `Src.Tile * RowsPerTile + (Src.Face + SrcFace) * 16 + Src.Row + SrcRow` (the face term only for a tile of four faces, `RowsPerTile` being `DatumsPerTile / 16`), plus `SRC_ADDR_OFFSET`, and writes it to datum `Dst.Tile * DatumsPerTile + (Dst.Face + DstFace) * DatumsPerFace + (Dst.Row + DstRow) * 16` of the buffer that descriptor `DescSel` describes, where each tile, face and row index adds its packer's counter of that name. The tile counters then step by `(1 << SrcTileStep) >> 1` and `(1 << DstTileStep) >> 1`, and the `_INC` forms step the face and row counters by their fields, each wrapped at the tile's faces or rows (the face and row indices are 0 in the sums for them). An MX format can't be packed a row at a time. With `ClrDatValid`, the pack hands its rows back, and sets its packer's three `Src` counters to zero.
