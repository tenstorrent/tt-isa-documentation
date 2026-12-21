# `PACR_FACE` (Pack one face to L1)

**Summary:** On Quasar, packs one face from `Dst` (packer 0) or [`SrcS`](SrcS.md) (packer 1) to a [buffer](BufferDescriptors.md) in L1, at its packer's [address counters](ADCs.md#quasars-address-counters) plus the instruction's face indices. The `_INC` forms pack at the counters alone, and then step the face counters by their face fields. Both step the tile counters.

Wormhole and Blackhole do not have these instructions; their packs are [`PACR`](PACR.md).

**Backend execution unit:** [Packers](Packers/README.md)

## Syntax

```c
TT_PACR0_FACE(/* u2 */ DstFace, /* u2 */ SrcFace, /* u3 */ DstTileStep, /* u2 */ SrcTileStep, /* u5 */ DescSel, /* bool */ ClrDatValid)
```

`TT_PACR1_FACE` and the two `_INC` forms take the same arguments.

## Encoding

![](../../Diagrams/Out/Bits32_PACR_FACE.svg)

|Instruction|Opcode|Packer|Reads|
|---|---|---|---|
|`PACR0_FACE`|0x1F|0|`Dst`|
|`PACR1_FACE`|0x2E|1|`SrcS`|
|`PACR0_FACE_INC`|0x20|0|`Dst`|
|`PACR1_FACE_INC`|0x2F|1|`SrcS`|

In the `_INC` forms, `SrcFace` and `DstFace` are the steps of the `Src` and `Dst` face counters, rather than indices.

The model below takes the instruction from these two:

```c
uint32_t Packer; // 0 for the PACR0_ forms, 1 for PACR1_
bool Inc;        // true for the _INC forms
```

## Functional model

```c
QuasarPack(Packer, false, false, Inc, 0, 0, SrcTileStep, DstTileStep, SrcFace, DstFace, 0, 0, DescSel, ClrDatValid);
```

`QuasarPack` is described with the [packers](Packers/README.md#functional-model-of-a-pack-on-quasar). It reads a face's rows from register row `Src.Tile * RowsPerTile + (Src.Face + SrcFace) * 16 + Src.Row` (the face term only for a tile of four faces, `RowsPerTile` being `DatumsPerTile / 16`), plus `SRC_ADDR_OFFSET`, and writes them from datum `Dst.Tile * DatumsPerTile + (Dst.Face + DstFace) * DatumsPerFace + Dst.Row * 16` of the buffer that descriptor `DescSel` describes, where each tile, face and row index adds its packer's counter of that name. The tile counters then step by `(1 << SrcTileStep) >> 1` and `(1 << DstTileStep) >> 1`, and the `_INC` forms step the face counters by `SrcFace` and `DstFace`, each wrapped at the tile's faces (the face indices are 0 in the sums for them). With `ClrDatValid`, the pack hands its rows back, and sets its packer's three `Src` counters to zero.
