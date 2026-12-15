# `UNPACR_ROW` (Unpack one row of 16 datums from L1)

**Summary:** On Quasar, unpacks one row of 16 datums of a [buffer](BufferDescriptors.md) in L1 into `SrcA`, `SrcB`, [`SrcS`](SrcS.md) or `Dst`, at its unpacker's [address counters](ADCs.md#quasars-address-counters) plus the instruction's face and row indices. The `_INC` forms unpack at the counters alone, and then step the face and row counters by their face and row fields. Both step the tile counters.

Wormhole and Blackhole do not have these instructions; their unpacks are [`UNPACR`](UNPACR_Regular.md).

**Backend execution unit:** [Unpackers](Unpackers/README.md)

## Syntax

```c
TT_UNPACR0_ROW(/* u4 */ DstRow, /* u4 */ SrcRow, /* u2 */ DstFace, /* u2 */ SrcFace, /* u2 */ DstTileStep, /* u3 */ SrcTileStep, /* u5 */ DescSel, /* bool */ SetDatValid)
```

`TT_UNPACR1_ROW`, `TT_UNPACR2_ROW`, `TT_UNPACR_DEST_ROW` and the four `_INC` forms take the same arguments.

## Encoding

![](../../Diagrams/Out/Bits32_UNPACR_ROW.svg)

|Instruction|Opcode|Unpacker|Writes|
|---|---|---|---|
|`UNPACR0_ROW`|0x4B|0|`SrcA`|
|`UNPACR1_ROW`|0x6C|1|`SrcB`|
|`UNPACR2_ROW`|0x9F|2|`SrcS`|
|`UNPACR_DEST_ROW`|0xA7|0|`Dst`|
|`UNPACR0_ROW_INC`|0x4C|0|`SrcA`|
|`UNPACR1_ROW_INC`|0x6D|1|`SrcB`|
|`UNPACR2_ROW_INC`|0xA8|2|`SrcS`|
|`UNPACR_DEST_ROW_INC`|0x65|0|`Dst`|

In the `_INC` forms, `SrcFace`, `DstFace`, `SrcRow` and `DstRow` are the steps of the face and row counters, rather than indices.

The model below takes the instruction from these two:

```c
unsigned Target; // 0 for the UNPACR0_ forms, 1 for UNPACR1_, 3 for UNPACR2_, 2 for UNPACR_DEST_
bool Inc;        // true for the _INC forms
```

## Functional model

```c
QuasarUnpack(Target, false, true, Inc, 0, 0, SrcTileStep, DstTileStep, SrcFace, DstFace, SrcRow, DstRow, DescSel, SetDatValid);
```

`QuasarUnpack` is described with the [unpackers](Unpackers/README.md#functional-model-of-an-unpack-on-quasar). It reads 16 datums from datum `Src.Tile * DatumsPerTile + (Src.Face + SrcFace) * DatumsPerFace + (Src.Row + SrcRow) * 16` of the buffer that descriptor `DescSel` describes, and writes them from datum `Dst.Tile * DatumsPerTile + (Dst.Face + DstFace) * DatumsPerFace + (Dst.Row + DstRow) * 16` of the register, where each tile, face and row index adds its unpacker's counter of that name. The tile counters then step by `(1 << SrcTileStep) >> 1` and `(1 << DstTileStep) >> 1`, and the `_INC` forms step the face and row counters by their fields, each wrapped at the tile's faces or rows (the face and row indices are 0 in the sums for them). With `SetDatValid`, the unpack hands its bank on, and sets its unpacker's three `Dst` counters to zero.
