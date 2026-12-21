# `UNPACR_TILE_MISC` (Unpack one tile from L1: row broadcast, set stride or sparsity metadata)

**Summary:** On Quasar, unpacks one tile of a [buffer](BufferDescriptors.md) in L1 in one of three special ways, as `UnpackType` chooses: a row broadcast writes one 16-datum row of the tile to every row of a register tile in `SrcA`, `SrcB`, [`SrcS`](SrcS.md) or `Dst`; set stride writes the tile into `SrcA` or `SrcB` with its rows spread over the bank's 16-row sets; and type 0 writes a `UINT8` tile into the sparsity metadata of `SrcB`. The tile is found and the tile counters stepped as for [`UNPACR_TILE`](UNPACR_TILE.md).

Wormhole and Blackhole do not have this instruction.

**Backend execution unit:** [Unpackers](Unpackers/README.md)

## Syntax

```c
TT_UNPACR_TILE_MISC(/* u3 */ UnpackType, /* u6 */ BcastRowIdx, /* bool */ TileIdxInc, /* u2 */ DstTileIdx,
                    /* u5 */ SrcTileIdx, /* u5 */ DescSel, /* bool */ SetDatValid)
```

## Encoding

![](../../Diagrams/Out/Bits32_UNPACR_TILE_MISC.svg)

The opcode is 0xBF. `UnpackType` chooses the unpacker and what it writes:

|`UnpackType`|Unpacker|Writes|
|---|---|---|
|0|0|The sparsity metadata of `SrcB`|
|1|0|`SrcA`, with set stride|
|2|1|`SrcB`, with set stride|
|3|0|`SrcA`, a row broadcast|
|4|1|`SrcB`, a row broadcast|
|5|2|`SrcS`, a row broadcast|
|6|0|`Dst`, a row broadcast|
|7|None|`UndefinedBehavior`|

With `TileIdxInc`, `SrcTileIdx` and `DstTileIdx` are the steps of the `Src` and `Dst` tile counters, rather than indices, as in the `_TILE_INC` forms.

## Functional model

```c
if (UnpackType == 7) {
  UndefinedBehavior(); // No unpacker takes it
}
uint32_t Target = UnpackType == 0 ? 4 : UnpackType == 1 || UnpackType == 3 ? 0 : UnpackType == 2 || UnpackType == 4 ? 1
                : UnpackType == 5 ? 3 : 2;
QuasarUnpack(Target, true, false, TileIdxInc, SrcTileIdx, DstTileIdx, 0, 0, 0, 0, 0, 0, DescSel, SetDatValid,
             UnpackType >= 3, BcastRowIdx, UnpackType == 1 || UnpackType == 2);
```

`QuasarUnpack` is described with the [unpackers](Unpackers/README.md#functional-model-of-an-unpack-on-quasar). It finds the tile as `UNPACR_TILE` does, from datum `(Src.Tile + SrcTileIdx) * DatumsPerTile + Src.Face * DatumsPerFace + Src.Row * 16` of the buffer that descriptor `DescSel` describes, and writes the register tile from datum `(Dst.Tile + DstTileIdx) * DatumsPerTile + Dst.Face * DatumsPerFace + Dst.Row * 16`, each index adding its unpacker's counter of that name; with `TileIdxInc` the indices are 0 in these sums, and the two tile counters step by `SrcTileIdx` and `DstTileIdx` afterwards. With `SetDatValid`, the unpack hands its bank on, and sets its unpacker's three `Dst` counters to zero.

A row broadcast (types 3 to 6) reads only row `BcastRowIdx / 4` of face `BcastRowIdx % 4` of the tile, with the `Src` face and row counters added to those, and writes those 16 datums to every 16-datum row of the register tile, as many rows as the tile has. Into `SrcS`, it needs the register format `FP32` or `INT32`; with any other, the behavior is `UnsupportedFunctionality`.

Set stride (types 1 and 2) writes each row `r` of the tile that would land in the bank's 64 rows to another row: row `16 * (r % 4) + r / 4` of `SrcA` (the four 16-row sets in turn), or with unpacker 0's or 1's `SET_STRIDE_MODE` row `32 * (r / 32) + 16 * (r % 2) + r % 32 / 2` (the two sets in each half of the bank in turn). `SrcB` has no four-set form: without `SET_STRIDE_MODE`, type 2 writes none of those rows, though the bank still records the register format. With `MXFP4_2x_A` or `MXFP4_2x_B` the packed layout comes first: row `r` picks the half and the cell row as without set stride (see [`SrcA` and `SrcB`](SrcASrcB.md)), and the cell row then moves the same way, so into `SrcA` the four-set form spreads cell rows 0 through 31 over rows 0 through 7 of all four sets.

Type 0 reads a `UINT8` tile and writes its datums, as `UINT8`, to the sparsity metadata that the Matrix Unit reads with `SrcB` (the register format must be `UINT8` too; anything else is `UndefinedBehavior`), in place of `SrcA`, which it does not change. It waits for the metadata's own bank, not for `SrcA`, and its hand-off gives that bank to the Matrix Unit. It is described here for whole 8-row units of the first 16 rows: a register position or tile size that is not a multiple of 128 datums, or that runs past datum 256, is `UnsupportedFunctionality`.
