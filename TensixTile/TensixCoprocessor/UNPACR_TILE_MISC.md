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

`QuasarUnpack` is described with the [unpackers](Unpackers/README.md#functional-model-of-an-unpack-on-quasar).
