# `PACR_TILE` (Pack one tile to L1)

**Summary:** On Quasar, packs one tile from `Dst` (packer 0) or [`SrcS`](SrcS.md) (packer 1) to a [buffer](BufferDescriptors.md) in L1, at its packer's [address counters](ADCs.md#quasars-address-counters) plus the instruction's tile indices. The `_INC` forms pack at the counters alone, and then step the tile counters by their index fields.

Wormhole and Blackhole do not have these instructions; their packs are [`PACR`](PACR.md).

**Backend execution unit:** [Packers](Packers/README.md)

## Syntax

```c
TT_PACR0_TILE(/* u8 */ DstTileIdx, /* u9 */ SrcTileIdx, /* u5 */ DescSel, /* bool */ ClrDatValid)
```

`TT_PACR1_TILE` and the two `_INC` forms take the same arguments.

## Encoding

![](../../Diagrams/Out/Bits32_PACR_TILE.svg)

|Instruction|Opcode|Packer|Reads|
|---|---|---|---|
|`PACR0_TILE`|0x0F|0|`Dst`|
|`PACR1_TILE`|0x2C|1|`SrcS`|
|`PACR0_TILE_INC`|0x19|0|`Dst`|
|`PACR1_TILE_INC`|0x2D|1|`SrcS`|

In the `_INC` forms, `SrcTileIdx` and `DstTileIdx` are the steps of the `Src` and `Dst` tile counters, rather than indices.

The model below takes the instruction from these two:

```c
unsigned Packer; // 0 for the PACR0_ forms, 1 for PACR1_
bool Inc;        // true for the _INC forms
```

## Functional model

```c
QuasarPack(Packer, true, false, Inc, SrcTileIdx, DstTileIdx, 0, 0, 0, 0, 0, 0, DescSel, ClrDatValid);
```

`QuasarPack` is described with the [packers](Packers/README.md#functional-model-of-a-pack-on-quasar). It reads a tile's rows from register row `(Src.Tile + SrcTileIdx) * RowsPerTile + Src.Face * 16 + Src.Row` (the face term only for a tile of four faces, `RowsPerTile` being `DatumsPerTile / 16`), plus `SRC_ADDR_OFFSET`, and writes them from datum `(Dst.Tile + DstTileIdx) * DatumsPerTile + Dst.Face * DatumsPerFace + Dst.Row * 16` of the buffer that descriptor `DescSel` describes, where each tile, face and row index adds its packer's counter of that name. Without `_INC` the indices are 0 in these sums, and the `_INC` forms step the two tile counters by `SrcTileIdx` and `DstTileIdx` afterwards. With `ClrDatValid`, the pack hands its rows back, and sets its packer's three `Src` counters to zero.
