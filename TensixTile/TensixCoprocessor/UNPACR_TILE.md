# `UNPACR_TILE` (Unpack one tile from L1)

**Summary:** On Quasar, unpacks one tile of a [buffer](BufferDescriptors.md) in L1 into `SrcA`, `SrcB`, [`SrcS`](SrcS.md) or `Dst`, at its unpacker's [address counters](ADCs.md#quasars-address-counters) plus the instruction's tile indices. The `_INC` forms unpack at the counters alone, and then step the tile counters by their index fields.

Wormhole and Blackhole do not have these instructions; their unpacks are [`UNPACR`](UNPACR_Regular.md).

**Backend execution unit:** [Unpackers](Unpackers/README.md)

## Syntax

```c
TT_UNPACR0_TILE(/* u9 */ DstTileIdx, /* u8 */ SrcTileIdx, /* u5 */ DescSel, /* bool */ SetDatValid)
```

`TT_UNPACR1_TILE`, `TT_UNPACR2_TILE`, `TT_UNPACR_DEST_TILE` and the four `_INC` forms take the same arguments.

## Encoding

![](../../Diagrams/Out/Bits32_UNPACR_TILE.svg)

|Instruction|Opcode|Unpacker|Writes|
|---|---|---|---|
|`UNPACR0_TILE`|0x3C|0|`SrcA`|
|`UNPACR1_TILE`|0x5F|1|`SrcB`|
|`UNPACR2_TILE`|0x9B|2|`SrcS`|
|`UNPACR_DEST_TILE`|0xAC|0|`Dst`|
|`UNPACR0_TILE_INC`|0x44|0|`SrcA`|
|`UNPACR1_TILE_INC`|0x69|1|`SrcB`|
|`UNPACR2_TILE_INC`|0x9C|2|`SrcS`|
|`UNPACR_DEST_TILE_INC`|0xAD|0|`Dst`|

In the `_INC` forms, `SrcTileIdx` and `DstTileIdx` are the steps of the `Src` and `Dst` tile counters, rather than indices.

The model below takes the instruction from these two:

```c
uint32_t Target; // 0 for the UNPACR0_ forms, 1 for UNPACR1_, 3 for UNPACR2_, 2 for UNPACR_DEST_
bool Inc;        // true for the _INC forms
```

## Functional model

```c
QuasarUnpack(Target, true, false, Inc, SrcTileIdx, DstTileIdx, 0, 0, 0, 0, 0, 0, DescSel, SetDatValid);
```

`QuasarUnpack` is described with the [unpackers](Unpackers/README.md#functional-model-of-an-unpack-on-quasar). It reads a tile's datums from datum `(Src.Tile + SrcTileIdx) * DatumsPerTile + Src.Face * DatumsPerFace + Src.Row * 16` of the buffer that descriptor `DescSel` describes, and writes them from datum `(Dst.Tile + DstTileIdx) * DatumsPerTile + Dst.Face * DatumsPerFace + Dst.Row * 16` of the register, where each tile, face and row index adds its unpacker's counter of that name. Without `_INC` the indices are 0 in these sums, and the `_INC` forms step the two tile counters by `SrcTileIdx` and `DstTileIdx` afterwards. With `SetDatValid`, the unpack hands its bank on, and sets its unpacker's three `Dst` counters to zero.
