# `UNPACR_TILIZE` (Unpack one tile from a row-major tensor in L1)

**Summary:** On Quasar, reads one 16x16x4 tile from a row-major tensor in L1 (32 datums per tensor row, two faces side by side) and writes it in tile order, face by face, into `SrcA`, `SrcB` or `Dst`. Where in L1 it reads and where in the register it writes come from its unpacker's face [address counters](ADCs.md#quasars-address-counters) and configuration.

Wormhole and Blackhole do not have this instruction.

**Backend execution unit:** [Unpackers](Unpackers/README.md)

## Syntax

```c
TT_UNPACR_TILIZE(/* u9 */ Reserved, /* u2 */ CntrResetMask, /* u2 */ DstFaceInc, /* u2 */ SrcFaceInc,
                 /* u2 */ UnpackSel, /* u5 */ DescSel, /* bool */ SetDatValid)
```

## Encoding

![](../../Diagrams/Out/Bits32_UNPACR_TILIZE.svg)

The opcode is 0xBE. `UnpackSel` chooses the unpacker and the register: 0 is unpacker 0 into `SrcA`, 1 unpacker 1 into `SrcB`, and 3 unpacker 0 into `Dst`.

## Functional model

```c
if (Reserved != 0 || UnpackSel == 2) {
  UnsupportedFunctionality();
}
unsigned Target = UnpackSel == 3 ? 2 : UnpackSel; // 0 for SrcA, 1 for SrcB, 2 for Dst
unsigned u = Target == 1 ? 1 : 0; // The unpacker

// Quasar has a single configuration state.
auto& ConfigState = Config[0];
auto& UnpackerConfig = ConfigState.THCON_UNPACKER[u];
uint8_t OutFormat = UnpackerConfig.OUT_DATA_FORMAT;
if (UnpackerConfig.SELF_CHECK_EN) {
  UndefinedBehavior(); // A hardware self-test
}

BufferDescriptor Desc;
Desc.L1Base = BufferDescriptorTable[DescSel].L1Base;
Desc.Format = BufferDescriptorTable[DescSel].Format;
Desc.L1Limit = BufferDescriptorTable[DescSel].L1Limit;
Desc.TileX = BufferDescriptorTable[DescSel].TileX;
Desc.TileY = BufferDescriptorTable[DescSel].TileY;
Desc.TileZ = BufferDescriptorTable[DescSel].TileZ;
if (!QuasarUnpackPairIsLegal(Desc.Format, OutFormat, Target == 2)
 || (Desc.L1Limit != 0 && Desc.L1Limit < Desc.L1Base)
 || Desc.TileX != 16 || Desc.TileY != 16 || Desc.TileZ != 4) {
  UndefinedBehavior();
}
if (UnpackerConfig.ENABLE_ARG_FIFO || UnpackerConfig.TRANSPOSE
 || (Target != 2 && UnpackerConfig.UNPACR_STRIDE_SET_STRIDE && L1DatumBits(Desc.Format) != 16)
 || OutFormat == MXFP4_2x_A || OutFormat == MXFP4_2x_B) {
  UnsupportedFunctionality(); // The argument mailbox, transposes, set stride and MXFP4_2x are not described here
}

// The tile's first tensor row is 16-datum group G0 of the buffer, and its tensor rows are Stride groups apart; the
// tile is written from datum R0 of the register.
uint16_t SrcZStride = UnpackerConfig.UNPACK_TILIZE_SRC_Z_STRIDE;
uint8_t DstZStride = UnpackerConfig.UNPACK_TILIZE_DST_Z_STRIDE;
uint32_t G0 = UnpackerConfig.TILIZE_SRC_ADDR_OFFSET + AddressCounters[u].Src.Face * (SrcZStride == 0 ? 2 : SrcZStride);
unsigned Stride = UnpackerConfig.UNPACK_STRIDE_OFFSET[0];
uint32_t R0 = AddressCounters[u].Dst.Face * (DstZStride == 0 ? 1024 : 16 * DstZStride);
if (QuasarUnpackWriteUnitCrossed(Target, L1DatumBits(Desc.Format), R0, 1024)) {
  UnsupportedFunctionality();
}
for (unsigned i = 0; i < 1024; ++i) {
  unsigned Face = i / 256, Row = (i / 16) % 16, Col = i % 16;
  uint32_t L1Datum = 16 * (G0 + (16 * (Face / 2) + Row) * Stride + Face % 2) + Col;
  QuasarUnpackWrite(Target, R0 + i, L1Datum, L1Datum, false);
}

// The address counters (ADCs.md): the tile counters step by Pow2Inc of the bits where the face forms keep their tile
// steps, Src.Tile wrapped at WRAP_TILE_DIM tiles unless that is 0; the face counters step by the face fields, or go to
// 0 with CntrResetMask, without wrapping; Dst.Row goes to 0.
uint3_t SrcTileStep = ((SrcFaceInc & 1) << 2) | UnpackSel;
uint2_t DstTileStep = ((DstFaceInc & 1) << 1) | (SrcFaceInc >> 1);
uint18_t NewSrcTile = AddressCounters[u].Src.Tile + ((1 << SrcTileStep) >> 1);
if (UnpackerConfig.WRAP_TILE_DIM != 0 && NewSrcTile >= UnpackerConfig.WRAP_TILE_DIM) {
  NewSrcTile -= UnpackerConfig.WRAP_TILE_DIM;
}
AddressCounters[u].Src.Tile = NewSrcTile;
AddressCounters[u].Src.Face = (CntrResetMask & 1) ? 0 : AddressCounters[u].Src.Face + SrcFaceInc;
if (SetDatValid) {
  // The next bank starts at its first row.
  AddressCounters[u].Dst.Tile = 0;
  AddressCounters[u].Dst.Face = 0;
  AddressCounters[u].Dst.Row = 0;
  QuasarUnpackHandOff(Target);
} else {
  AddressCounters[u].Dst.Tile += (1 << DstTileStep) >> 1;
  AddressCounters[u].Dst.Face = (CntrResetMask & 2) ? 0 : AddressCounters[u].Dst.Face + DstFaceInc;
  AddressCounters[u].Dst.Row = 0;
}
```

`QuasarUnpackPairIsLegal` and the [format conversion](Unpackers/FormatConversion.md#quasar) are as for every unpack, `L1DatumBits` is with the [buffer descriptors](BufferDescriptors.md), and `QuasarUnpackWrite`, `QuasarUnpackWriteUnitCrossed` and `QuasarUnpackHandOff` are with the [unpackers](Unpackers/README.md#functional-model-of-an-unpack-on-quasar). Register datum `i` is column `i % 16` of row `(i / 16) % 16` of face `i / 256`, which is datum `i % 16` of half `Face % 2` of tensor row `16 * (Face / 2) + Row`. A 16-datum group is a datum index into the buffer as a tile buffer's datums are, so an MX buffer's scale sections sit between each 64 groups ([`L1DatumAddress`](BufferDescriptors.md#layout-in-l1)); in a FIFO buffer the groups are read as the [FIFO rules](BufferDescriptors.md#fifo-buffers) say for a tilize. The order in which the datums are written is not described here. The unpacker's tile and row counters take no part in the addresses, and the strided masks do not act on a tilize.

The configuration fields are `TILIZE_SRC_ADDR_OFFSET` (in 16-datum groups), `UNPACK_TILIZE_SRC_Z_STRIDE` and `UNPACK_TILIZE_DST_Z_STRIDE` of unpackers 0 and 1, with `UNPACK_STRIDE_OFFSET[0]` as the tensor row stride, also in 16-datum groups.
