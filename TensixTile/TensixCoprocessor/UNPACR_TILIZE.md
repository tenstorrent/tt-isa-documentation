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
if (Reserved != 0) {
  UnsupportedFunctionality();
}
QuasarUnpackTilize(UnpackSel, CntrResetMask, DstFaceInc, SrcFaceInc, DescSel, SetDatValid);
```

[`RV_UNPACR`](RV_UNPACR.md) runs `QuasarUnpackTilize` too, with `RV` set and its three operands, which then replace the descriptor, the register format, `TILIZE_SRC_ADDR_OFFSET` with the `Src` face term, `UNPACK_STRIDE_OFFSET[0]` and the register position, and can make either tile counter's step 1:

```c
void QuasarUnpackTilize(uint2_t UnpackSel, uint2_t CntrResetMask, uint2_t DstFaceInc, uint2_t SrcFaceInc,
                        uint5_t DescSel, bool SetDatValid,
                        bool RV = false, uint32_t Operand0 = 0, uint32_t Operand1 = 0, uint32_t Operand2 = 0) {
  if (UnpackSel == 2) {
    UnsupportedFunctionality();
  }
  unsigned Target = UnpackSel == 3 ? 2 : UnpackSel; // 0 for SrcA, 1 for SrcB, 2 for Dst
  unsigned u = Target == 1 ? 1 : 0; // The unpacker

  // Quasar has a single configuration state.
  auto& ConfigState = Config[0];
  auto& UnpackerConfig = ConfigState.THCON_UNPACKER[u];
  uint8_t OutFormat = RV ? (Operand1 >> 8) & 0xFF : UnpackerConfig.OUT_DATA_FORMAT;
  if (UnpackerConfig.SELF_CHECK_EN) {
    UndefinedBehavior(); // A hardware self-test
  }

  BufferDescriptor Desc;
  if (RV) {
    // The buffer starts at Operand0 bits 19:2 and has no FIFO; Operand0 bits 22:20 give its tile shape.
    if (((Operand0 >> 20) & 7) != 0) {
      UndefinedBehavior(); // Not 16x16x4
    }
    Desc.L1Base = (Operand0 >> 2) & 0x3FFFF;
    Desc.Format = Operand1 & 0xFF;
    Desc.L1Limit = 0;
    Desc.TileX = 16;
    Desc.TileY = 16;
    Desc.TileZ = 4;
  } else {
    Desc.L1Base = BufferDescriptorTable[DescSel].L1Base;
    Desc.Format = BufferDescriptorTable[DescSel].Format;
    Desc.L1Limit = BufferDescriptorTable[DescSel].L1Limit;
    Desc.TileX = BufferDescriptorTable[DescSel].TileX;
    Desc.TileY = BufferDescriptorTable[DescSel].TileY;
    Desc.TileZ = BufferDescriptorTable[DescSel].TileZ;
  }
  if (!QuasarUnpackPairIsLegal(Desc.Format, OutFormat, Target == 2)
   || (Desc.L1Limit != 0 && Desc.L1Limit < Desc.L1Base)
   || Desc.TileX != 16 || Desc.TileY != 16 || Desc.TileZ != 4) {
    UndefinedBehavior();
  }
  if (UnpackerConfig.ENABLE_ARG_FIFO && UnpackerConfig.ARG_FIFO_MODE) {
    UndefinedBehavior(); // Mode 1 of the argument mailbox, which does not serve this unpack
  }
  // Set stride acts on a tilize from an L1 format other than a 16-bit one, always in its four-set form (see below).
  bool SetStride = Target != 2 && UnpackerConfig.UNPACR_STRIDE_SET_STRIDE && L1DatumBits(Desc.Format) != 16;
  bool Packed = OutFormat == MXFP4_2x_A || OutFormat == MXFP4_2x_B;
  bool Transpose = UnpackerConfig.TRANSPOSE;
  if (Transpose && SetStride) {
    UnsupportedFunctionality(); // A transpose with set stride
  }
  if (Transpose && Target == 2) {
    if (QuasarUnpackIs32Bit(Desc.Format, OutFormat, true)) {
      UnsupportedFunctionality(); // The low 16 bits of the cells written
    }
    NonContractualBehavior(); // Only the 8x8 blocks on the diagonal of each 16-row box are written
  }
  // From a 16-bit L1 format into SrcA or SrcB, TRANSPOSE does not transpose (see below).
  bool Transpose16 = Transpose && Target != 2 && L1DatumBits(Desc.Format) == 16;
  if (Transpose16) {
    NonContractualBehavior();
  }

  // The tile's first tensor row is 16-datum group G0 of the buffer, and its tensor rows are Stride groups apart; the
  // tile is written from datum R0 of the register (for RV_UNPACR, from register row Operand2 bits 10:1, or with
  // Operand0 bit 24 from the first).
  uint16_t SrcZStride = UnpackerConfig.UNPACK_TILIZE_SRC_Z_STRIDE;
  uint8_t DstZStride = UnpackerConfig.UNPACK_TILIZE_DST_Z_STRIDE;
  uint32_t G0 = RV ? (Operand2 >> 11) & 0x3FFFF
              : UnpackerConfig.TILIZE_SRC_ADDR_OFFSET + AddressCounters[u].Src.Face * (SrcZStride == 0 ? 2 : SrcZStride);
  unsigned Stride = RV ? Operand1 >> 16 : UnpackerConfig.UNPACK_STRIDE_OFFSET[0];
  uint32_t R0 = RV ? (((Operand0 >> 24) & 1) ? 0 : 16 * ((Operand2 >> 1) & 0x3FF))
              : AddressCounters[u].Dst.Face * (DstZStride == 0 ? 1024 : 16 * DstZStride);
  if (QuasarUnpackWriteUnitCrossed(Target, L1DatumBits(Desc.Format), R0, 1024)) {
    UnsupportedFunctionality();
  }
  if (Target == 2) {
    QuasarUnpackWaitDst(R0 / 16, (R0 + 1023) / 16, Desc.Format, OutFormat);
  }
  for (unsigned i = 0; i < 1024; ++i) {
    unsigned Face = i / 256, Row = (i / 16) % 16, Col = i % 16;
    uint32_t L1Datum = 16 * (G0 + (16 * (Face / 2) + Row) * Stride + Face % 2) + Col;
    unsigned RegRow = (R0 + i) / 16;
    unsigned RegCol = Col;
    if (Transpose16) {
      // SrcB takes no datum; SrcA takes tensor row R, column C at a position of its own.
      if (Target == 1) {
        continue;
      }
      unsigned R = 16 * (Face / 2) + Row, C = 16 * (Face % 2) + Col;
      RegRow = R0 / 16 + 16 * (C % 4) + 4 * (R % 16 / 4) + C % 16 / 4;
      RegCol = 4 * (R % 4) + 2 * (R / 16) + C / 16;
    } else if (Transpose) {
      // Row and column swap within the 16-row box, as for every unpack.
      if (Target == 2 && Col / 8 != RegRow % 16 / 8) {
        continue;
      }
      RegCol = RegRow % 16;
      RegRow = 16 * (RegRow / 16) + Col;
    }
    // With set stride, the row (or, packed, its cell row) moves as in UNPACR_TILE_MISC's four-set form.
    unsigned StrideSets = 0;
    if (SetStride && RegRow < 64) {
      if (Target == 1) {
        continue; // SrcB has no four-set form
      }
      if (Packed) {
        StrideSets = 4;
      } else {
        RegRow = QuasarSetStrideRow(RegRow, 4);
      }
    }
    QuasarUnpackWrite(Target, Desc, OutFormat, 16 * RegRow + RegCol, L1Datum, L1Datum, false, StrideSets);
  }
  if (Transpose16 && Target == 1 && SrcB[Unpackers[1].SrcBank].Packed) {
    UnsupportedFunctionality(); // The record of a tilize that writes no datum over a packed bank
  }
  QuasarUnpackRecord(Target, Desc.Format, OutFormat, R0 / 16, (R0 + 1023) / 16);

  // The address counters (ADCs.md): the tile counters step by Pow2Inc of the bits where the face forms keep their tile
  // steps, or by 1 with Operand0 bits 26 and 25, Src.Tile wrapped at WRAP_TILE_DIM tiles unless that is 0; the face
  // counters step by the face fields, or go to 0 with CntrResetMask, without wrapping; Dst.Row goes to 0.
  uint3_t SrcTileStep = ((SrcFaceInc & 1) << 2) | UnpackSel;
  uint2_t DstTileStep = ((DstFaceInc & 1) << 1) | (SrcFaceInc >> 1);
  uint18_t NewSrcTile = AddressCounters[u].Src.Tile + (RV && ((Operand0 >> 26) & 1) ? 1 : (1 << SrcTileStep) >> 1);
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
    QuasarUnpackHandOff(Target, Desc.Format, OutFormat, R0 / 16, (R0 + 1023) / 16);
  } else {
    AddressCounters[u].Dst.Tile += RV && ((Operand0 >> 25) & 1) ? 1 : (1 << DstTileStep) >> 1;
    AddressCounters[u].Dst.Face = (CntrResetMask & 2) ? 0 : AddressCounters[u].Dst.Face + DstFaceInc;
    AddressCounters[u].Dst.Row = 0;
  }
}
```

`QuasarUnpackPairIsLegal` and the [format conversion](Unpackers/FormatConversion.md#quasar) are as for every unpack, `L1DatumBits` is with the [buffer descriptors](BufferDescriptors.md), and `QuasarUnpackWaitDst`, `QuasarUnpackWrite`, `QuasarUnpackRecord`, `QuasarUnpackWriteUnitCrossed`, `QuasarUnpackIs32Bit`, `QuasarSetStrideRow` and `QuasarUnpackHandOff` are with the [unpackers](Unpackers/README.md#functional-model-of-an-unpack-on-quasar). Register datum `i` is column `i % 16` of row `(i / 16) % 16` of face `i / 256`, which is datum `i % 16` of half `Face % 2` of tensor row `16 * (Face / 2) + Row`. A 16-datum group is a datum index into the buffer as a tile buffer's datums are, so an MX buffer's scale sections sit between each 64 groups ([`L1DatumAddress`](BufferDescriptors.md#layout-in-l1)); in a FIFO buffer the groups are read as the [FIFO rules](BufferDescriptors.md#fifo-buffers) say for a tilize. The order in which the datums are written is not described here. Into `SrcB`, the first Matrix Unit instruction to read the bank after a tilize gives it over can read datums of the tilize's last writes with their old exponents (a [hardware bug](SrcASrcB.md#hardware-bug-the-first-srcb-read-after-an-unpack-on-quasar)). With `TRANSPOSE`, a tilize from a 16-bit L1 format (`FP16`, `BF16`, `INT16`) does not transpose its tile: into `SrcA` each datum goes to a position of its own, as in the model, and into `SrcB` no datum is written (the bank keeps its contents, and is still handed on with `SetDatValid`); into `Dst`, and from every other L1 format, it transposes as every unpack does. The unpacker's tile and row counters take no part in the addresses, and the strided masks do not act on a tilize. With `UNPACR_STRIDE_SET_STRIDE`, a tilize into `SrcA` or `SrcB` from an L1 format other than a 16-bit one writes its rows as [`UNPACR_TILE_MISC`](UNPACR_TILE_MISC.md)'s set stride does in its four-set form, whatever `SET_STRIDE_MODE` says, so into `SrcB` it writes none of them (the bank still records the register format); a 16-bit one lands as without it. With `MXFP4_2x_A` or `MXFP4_2x_B`, each datum is one half of a packed cell, as for every unpack into `SrcA` or `SrcB`.

The configuration fields are `TILIZE_SRC_ADDR_OFFSET` (in 16-datum groups), `UNPACK_TILIZE_SRC_Z_STRIDE` and `UNPACK_TILIZE_DST_Z_STRIDE` of unpackers 0 and 1, with `UNPACK_STRIDE_OFFSET[0]` as the tensor row stride, also in 16-datum groups.
