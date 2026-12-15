# `UNPACR_FACE` (Unpack one face from L1)

**Summary:** On Quasar, unpacks one face of a [buffer](BufferDescriptors.md) in L1 into `SrcA`, `SrcB`, [`SrcS`](SrcS.md) or `Dst`, at its unpacker's [address counters](ADCs.md#quasars-address-counters) plus the instruction's face indices. The `_INC` forms unpack at the counters alone, and then step the face counters by their face fields. Both step the tile counters.

Wormhole and Blackhole do not have these instructions; their unpacks are [`UNPACR`](UNPACR_Regular.md).

**Backend execution unit:** [Unpackers](Unpackers/README.md)

## Syntax

```c
TT_UNPACR0_FACE(/* u2 */ DstFace, /* u2 */ SrcFace, /* u2 */ DstTileStep, /* u3 */ SrcTileStep, /* u5 */ DescSel, /* bool */ SetDatValid)
```

`TT_UNPACR1_FACE`, `TT_UNPACR2_FACE`, `TT_UNPACR_DEST_FACE` and the four `_INC` forms take the same arguments.

## Encoding

![](../../Diagrams/Out/Bits32_UNPACR_FACE.svg)

|Instruction|Opcode|Unpacker|Writes|
|---|---|---|---|
|`UNPACR0_FACE`|0x47|0|`SrcA`|
|`UNPACR1_FACE`|0x6A|1|`SrcB`|
|`UNPACR2_FACE`|0x9D|2|`SrcS`|
|`UNPACR_DEST_FACE`|0xAE|0|`Dst`|
|`UNPACR0_FACE_INC`|0x3F|0|`SrcA`|
|`UNPACR1_FACE_INC`|0x6B|1|`SrcB`|
|`UNPACR2_FACE_INC`|0x9E|2|`SrcS`|
|`UNPACR_DEST_FACE_INC`|0xAF|0|`Dst`|

In the `_INC` forms, `SrcFace` and `DstFace` are the steps of the `Src` and `Dst` face counters, rather than indices.

The model below takes the instruction from these two:

```c
unsigned Target; // 0 for the UNPACR0_ forms, 1 for UNPACR1_, 3 for UNPACR2_, 2 for UNPACR_DEST_
bool Inc;        // true for the _INC forms
```

## Functional model

```c
QuasarUnpack(Target, false, false, Inc, 0, 0, SrcTileStep, DstTileStep, SrcFace, DstFace, 0, 0, DescSel, SetDatValid);
```

`QuasarUnpack` is described with the [unpackers](Unpackers/README.md#functional-model-of-an-unpack-on-quasar). It reads a face's datums from datum `Src.Tile * DatumsPerTile + (Src.Face + SrcFace) * DatumsPerFace + Src.Row * 16` of the buffer that descriptor `DescSel` describes, and writes them from datum `Dst.Tile * DatumsPerTile + (Dst.Face + DstFace) * DatumsPerFace + Dst.Row * 16` of the register, where each tile, face and row index adds its unpacker's counter of that name. The tile counters then step by `(1 << SrcTileStep) >> 1` and `(1 << DstTileStep) >> 1`, and the `_INC` forms step the face counters by `SrcFace` and `DstFace`, each wrapped at the tile's faces (the face indices are 0 in the sums for them). With `SetDatValid`, the unpack hands its bank on, and sets its unpacker's three `Dst` counters to zero.
