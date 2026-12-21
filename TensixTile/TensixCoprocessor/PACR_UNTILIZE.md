# `PACR_UNTILIZE` (Pack one tile to L1, row-major)

**Summary:** On Quasar, packs one 16x16x4 tile from `Dst` to a [buffer](BufferDescriptors.md) in L1 in row-major order: the tile's four faces as a 32x32 tensor, faces 0 and 1 side by side in its first 16 rows, faces 2 and 3 in the rest, each tensor row a configured stride from the last. Only packer 0 has it.

Wormhole and Blackhole do not have this instruction.

**Backend execution unit:** [Packers](Packers/README.md)

## Syntax

```c
TT_PACR_UNTILIZE(/* u2 */ CntrResetMask, /* u2 */ DstFaceInc, /* u2 */ SrcFaceInc, /* bool */ PackerSel,
                 /* u5 */ DescSel, /* bool */ ClrDatValid)
```

## Encoding

![](../../Diagrams/Out/Bits32_PACR_UNTILIZE.svg)

The opcode is 0x42. `PackerSel` must be 0. `SrcFaceInc` and `DstFaceInc` step the `Src` and `Dst` face counters, and bits 0 and 1 of `CntrResetMask` set them to zero instead.

## Functional model

```c
QuasarPackUntilize(PackerSel, SrcFaceInc, DstFaceInc, CntrResetMask, DescSel, ClrDatValid);
```

[`RV_PACR`](RV_PACR.md) runs `QuasarPackUntilize` too, with `RV` set and its three operands, which then replace the descriptor, the register format, the `Src` face term of the first register row, the `Dst` face term of the first L1 group and `PACK_STRIDE_OFFSET[0]`, and can make either tile counter's step 1:

```c
void QuasarPackUntilize(uint32_t PackerSel, uint2_t SrcFaceInc, uint2_t DstFaceInc, uint2_t CntrResetMask,
                        uint5_t DescSel, bool ClrDatValid, bool RV = false, uint32_t Operand0 = 0,
                        uint32_t Operand1 = 0, uint32_t Operand2 = 0) {
  // Quasar has a single configuration state.
  auto& ConfigState = Config[0];
  auto& PackerConfig = ConfigState.THCON_PACKER[0];
  uint8_t InFormat = RV ? (Operand1 >> 8) & 0xFF : PackerConfig.IN_DATA_FORMAT;
  uint18_t WrapTileDim = PackerConfig.WRAP_TILE_DIM;
  if (PackerSel != 0) {
    UnsupportedFunctionality(); // Packer 1 has no untilize
  }
  if (PackerConfig.SELF_CHECK_EN) {
    UndefinedBehavior(); // A hardware self-test
  }
  if (PackerConfig.STOCH_RND_EN) {
    NonContractualBehavior(); // Stochastic rounding (Packers/FormatConversion.md)
  }
  if ((PackerConfig.READ_MODE & 1) || PackerConfig.L1_ACC) {
    UnsupportedFunctionality(); // READ_MODE bit 0 and L1 accumulation are not described here
  }

  // The buffer (BufferDescriptors.md) and the formats (FormatConversion.md). RV_PACR's has no FIFO, and starts at
  // Operand0 bits 19:2.
  BufferDescriptor Desc;
  if (RV) {
    uint3_t Shape = (Operand0 >> 20) & 7;
    if (Shape >= 6) {
      NonContractualBehavior(); // Reserved: taken as 16x1x1
    }
    Desc.L1Base = (Operand0 >> 2) & 0x3FFFF;
    Desc.Format = Operand1 & 0xFF;
    Desc.L1Limit = 0;
    Desc.TileX = 16;
    Desc.TileY = Shape <= 1 ? 16 : Shape == 2 ? 8 : Shape == 3 ? 4 : Shape == 4 ? 2 : 1;
    Desc.TileZ = Shape == 0 ? 4 : 1;
  } else {
    Desc.L1Base = BufferDescriptorTable[DescSel].L1Base;
    Desc.Format = BufferDescriptorTable[DescSel].Format;
    Desc.L1Limit = BufferDescriptorTable[DescSel].L1Limit;
    Desc.TileX = BufferDescriptorTable[DescSel].TileX;
    Desc.TileY = BufferDescriptorTable[DescSel].TileY;
    Desc.TileZ = BufferDescriptorTable[DescSel].TileZ;
  }
  bool MX = IsMXFormat(Desc.Format);
  if (!QuasarPackPairIsLegal(InFormat, Desc.Format) || (Desc.L1Limit != 0 && Desc.L1Limit < Desc.L1Base)
   || Desc.TileX != 16 || Desc.TileY != 16 || Desc.TileZ != 4) {
    UndefinedBehavior();
  }
  if (QuasarOddMXUntilizes && !MX) {
    UndefinedBehavior(); // It never finishes (Packers/README.md)
  }
  bool Wide = InFormat == FP32 || InFormat == INT32; // 32-bit register rows
  uint32_t Bits = L1DatumBits(Desc.Format);

  // The register side: the first register row read is the Src face counter times PACK_UNTILIZE_SRC_Z_STRIDE (64 if
  // that is 0), or for RV_PACR, Operand2 bits 10:1 with raw addresses (Operand0 bit 24 clear) and 0 without; the rows
  // come from the aligned group of 64 holding it (QuasarPackUntilizeRow).
  bool Raw = RV && !((Operand0 >> 24) & 1);
  uint32_t SrcZStride = PackerConfig.PACK_UNTILIZE_SRC_Z_STRIDE;
  uint11_t SrcFaceNum = RV ? 0 : AddressCounters[3].Src.Face;
  uint32_t Start = Raw ? (Operand2 >> 1) & 0x3FF : SrcFaceNum * (SrcZStride == 0 ? 64 : SrcZStride);
  if (Start % 64 != 0) {
    if (MX) {
      UnsupportedFunctionality(); // An MX untilize from such a start is not described here
    }
    NonContractualBehavior(); // Rows past the group wrap to its first rows, as QuasarPackUntilizeRow says
  }

  // Packer 0 reads Dst in one request, and waits for the bank of its group of rows to be the packer's (Dst.md).
  uint32_t Half = Wide ? 256 : 512;
  uint32_t Group = Start - Start % 64;
  if (Group >= 2 * Half) {
    UndefinedBehavior(); // A row past Dst
  }
  uint32_t Bank = (Group >= Half) ^ DstClients[3].Bank;
  QuasarPackWaitDst(Bank == 0, Bank == 1);

  // The L1 side: half h (0 or 1) of tensor row t (0 to 31) goes to 16-datum group UBase + t * Stride + h of the
  // buffer, from UNTILIZE_DST_ADDR_OFFSET plus the Dst face counter times PACK_UNTILIZE_DST_Z_STRIDE (2 if that is 0),
  // or for RV_PACR Operand2 bits 28:11; Stride is PACK_STRIDE_OFFSET[0], or for RV_PACR Operand1 bits 31:16.
  uint32_t DstZStride = PackerConfig.PACK_UNTILIZE_DST_Z_STRIDE;
  uint11_t DstFaceNum = AddressCounters[3].Dst.Face;
  uint32_t UBase = PackerConfig.UNTILIZE_DST_ADDR_OFFSET
                 + (RV ? (Operand2 >> 11) & 0x3FFFF : DstFaceNum * (DstZStride == 0 ? 2 : DstZStride));
  uint32_t Stride = RV ? Operand1 >> 16 : PackerConfig.PACK_STRIDE_OFFSET[0];
  if (Stride < 2) {
    UnsupportedFunctionality(); // Tensor rows on the same L1 bytes: which one L1 ends up holding depends on timing
  }
  if (MX && (UBase % 2 != 0 || Stride % 2 != 0)) {
    NonContractualBehavior(); // An MX tensor row from an odd group: below
  }

  // The datums: row j of the pack is row j / 4 of face j % 4, so faces 0 and 1 make tensor rows 0 to 15 and faces 2
  // and 3 tensor rows 16 to 31; rows 2m and 2m + 1 of the pack (one tensor row) are converted as one block. An MX
  // tensor row is one block of the format, whose scale goes to the scale byte of its group, or for tensor rows 16 to
  // 31 the next group's. A 4-bit MX row starting at an odd group goes to the group below and that group, and the second
  // half of a 2-bit MX row starting 3 past a multiple of 4 groups is not written.
  for (unsigned i = 0; i < 1024; ++i) {
    uint32_t j = i / 16;
    uint32_t t = j / 4 + 16 * ((j % 4) / 2);
    uint32_t h = j % 2;
    uint32_t g = UBase + t * Stride;
    uint32_t G = MX && Bits == 4 ? g - g % 2 + h : g + h;
    uint32_t r = QuasarPackUntilizeRow(Start, j);
    if (!(MX && Bits == 2 && h == 1 && g % 4 == 3)) {
      uint32_t Steps = (Bits == 32 ? 2 * (j / 4) + i % 16 / 8 : j / 4) + 1;
      uint32_t RoundCount = QuasarPackRoundCount(QuasarPackRounders[QuasarPackRounder(r, true, i % 16)], Steps);
      QuasarPackWrite(0, InFormat, Desc, r, r, i % 16, QuasarPackUntilizeRow(Start, j - h),
                      QuasarPackUntilizeRow(Start, j - h + 1), 16 * G + i % 16, L1DatumAddress(Desc, 16 * G + i % 16),
                      RoundCount);
    }
  }
  if (PackerConfig.STOCH_RND_EN) {
    QuasarPackStepRounders((Bits == 32 ? 2 : 1) * 16);
  }
  if (MX) {
    for (unsigned m = 0; m < 32; ++m) {
      uint32_t t = m / 2 + 16 * (m % 2);
      uint32_t g = UBase + t * Stride;
      QuasarPackWriteScale(0, InFormat, Desc, QuasarPackUntilizeRow(Start, 2 * m),
                           QuasarPackUntilizeRow(Start, 2 * m + 1),
                           L1ScaleAddress(Desc, 16 * (t >= 16 ? g + 1 : g)));
    }
    QuasarOddMXUntilizes = !QuasarOddMXUntilizes;
  }

  // The address counters (ADCs.md): the tile counters by Pow2Inc of the bits where the face and row forms have their
  // tile steps (SrcFaceInc bit 0 and PackerSel; DstFaceInc and SrcFaceInc bit 1), or by 1 where Operand0 bit 25 or 26
  // says so, the Dst tile counter wrapped at WRAP_TILE_DIM tiles unless that is 0; the face counters by SrcFaceInc
  // and DstFaceInc, without wrapping at the tile, or to 0 by CntrResetMask.
  uint3_t SrcTileStep = 2 * (SrcFaceInc & 1) + PackerSel;
  uint3_t DstTileStep = 2 * DstFaceInc + (SrcFaceInc >> 1);
  AddressCounters[3].Src.Tile += RV && ((Operand0 >> 25) & 1) ? 1 : (1 << SrcTileStep) >> 1;
  uint18_t NewDstTile = AddressCounters[3].Dst.Tile + (RV && ((Operand0 >> 26) & 1) ? 1 : (1 << DstTileStep) >> 1);
  if (WrapTileDim != 0 && NewDstTile >= WrapTileDim) {
    NewDstTile -= WrapTileDim;
  }
  AddressCounters[3].Dst.Tile = NewDstTile;
  AddressCounters[3].Src.Face = CntrResetMask & 1 ? 0 : AddressCounters[3].Src.Face + SrcFaceInc;
  AddressCounters[3].Dst.Face = CntrResetMask & 2 ? 0 : AddressCounters[3].Dst.Face + DstFaceInc;
  if (ClrDatValid) {
    // The next pack starts at the register's first row.
    AddressCounters[3].Src.Tile = 0;
    AddressCounters[3].Src.Face = 0;
    AddressCounters[3].Src.Row = 0;
    QuasarPackHandOff(0, Bank);
  }
}

// The register row packer 0 reads for row j of an untilize from Start: row j / 4 of face j % 4, the faces 16 rows
// apart, in the aligned group of 64 rows holding Start, wrapping inside it.
uint32_t QuasarPackUntilizeRow(uint32_t Start, uint32_t j) {
  return Start - Start % 64 + (Start % 64 + j / 4 + 16 * (j % 4)) % 64;
}
```

`QuasarPackPairIsLegal` is with the [format conversion](Packers/FormatConversion.md#quasar), `QuasarPackRounders`, `QuasarPackRounder`, `QuasarPackRoundCount` and `QuasarPackStepRounders` with its [stochastic rounding](Packers/FormatConversion.md#stochastic-rounding), `IsMXFormat`, `L1DatumBits`, `L1DatumAddress` and `L1ScaleAddress` are with the [buffer descriptors](BufferDescriptors.md), and `QuasarPackWaitDst`, `QuasarPackWrite`, `QuasarPackWriteScale`, `QuasarPackHandOff` and `QuasarOddMXUntilizes` are with the [packers](Packers/README.md#functional-model-of-a-pack-on-quasar). A 16-datum group is a datum index into the buffer, so a tensor row can lie in a later 1024-datum tile; an MX buffer's 1024-datum tiles each start with their scale section, as `L1DatumAddress` and `L1ScaleAddress` say, so each tensor row's scale is byte `(G % 64) / 2` of its tile's section, shared with the group beside it. With an MX format, `UBase` and `Stride` should be even, so that each tensor row is a block of its own.

The configuration fields are `UNTILIZE_DST_ADDR_OFFSET`, `PACK_UNTILIZE_SRC_Z_STRIDE` and `PACK_UNTILIZE_DST_Z_STRIDE` of packer 0, all in 16-datum groups but the `Src` stride, which is in register rows, with `PACK_STRIDE_OFFSET[0]` as the tensor row stride, also in 16-datum groups. `SRC_ADDR_OFFSET`, `READ_MODE` bit 1 and `DEST_REG_WRAP_MODE` are not read. The row counters are left as they were. An MX `PACR_UNTILIZE` right behind another whose block scales land on any of the same bytes of L1 is `UnsupportedFunctionality`: the order of the two's scale writes is not described here.
