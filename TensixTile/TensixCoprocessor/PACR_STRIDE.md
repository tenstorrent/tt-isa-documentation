# `PACR_STRIDE` (Pack four rows to L1, a stride apart)

**Summary:** On Quasar, packs four 16-datum rows from `Dst` (packer 0) or [`SrcS`](SrcS.md) (packer 1) to four rows of one tile of a [buffer](BufferDescriptors.md) in L1, a configured stride apart, replacing or skipping the datums that the packer's strided masks select.

Wormhole and Blackhole do not have this instruction.

**Backend execution unit:** [Packers](Packers/README.md)

## Syntax

```c
TT_PACR_STRIDE(/* u6 */ SrcRowIdx, /* bool */ SrcRowInc, /* u3 */ TileIdx, /* bool */ TileIdxInc,
               /* u6 */ L1RowIdx, /* u5 */ DescSel, /* bool */ PackerSel, /* bool */ ClrDatValid)
```

## Encoding

![](../../Diagrams/Out/Bits32_PACR_STRIDE.svg)

The opcode is 0x1D. `PackerSel` selects the packer, 0 reading `Dst` and 1 reading `SrcS`. `SrcRowIdx` counts four register rows: without `SrcRowInc` it is added to the `Src` row counter for this pack, and with it, it is the counter's step instead. Likewise `TileIdx` is added to the `Dst` tile counter for this pack without `TileIdxInc`, and with it, the counter steps by `1 << TileIdx`. `L1RowIdx` is the first row of the four within the L1 tile, in 16-datum rows.

## Functional model

```c
// Quasar has a single configuration state.
auto& ConfigState = Config[0];
uint32_t p = PackerSel;
auto& PackerConfig = ConfigState.THCON_PACKER[p];
uint8_t InFormat = PackerConfig.IN_DATA_FORMAT;
uint18_t WrapTileDim = PackerConfig.WRAP_TILE_DIM;
if (ConfigState.THCON_PACKER[0].SELF_CHECK_EN) {
  UndefinedBehavior(); // A hardware self-test
}
if (PackerConfig.STOCH_RND_EN) {
  if (p == 1) {
    UnsupportedFunctionality(); // Packer 1's stochastic rounding is not described here
  }
  NonContractualBehavior(); // Stochastic rounding (Packers/FormatConversion.md)
}
if (p == 0 && (PackerConfig.READ_MODE & 2)) {
  UnsupportedFunctionality(); // READ_MODE bit 1 is not described here
}
if (p == 0 && QuasarOddMXUntilizes) {
  UndefinedBehavior(); // Behind an odd number of MX PACR_UNTILIZEs (Packers/README.md)
}

// The buffer (BufferDescriptors.md) and the formats (FormatConversion.md).
BufferDescriptor Desc;
Desc.L1Base = BufferDescriptorTable[DescSel].L1Base;
Desc.Format = BufferDescriptorTable[DescSel].Format;
Desc.L1Limit = BufferDescriptorTable[DescSel].L1Limit;
Desc.TileX = BufferDescriptorTable[DescSel].TileX;
Desc.TileY = BufferDescriptorTable[DescSel].TileY;
Desc.TileZ = BufferDescriptorTable[DescSel].TileZ;
bool MX = IsMXFormat(Desc.Format);
if (!QuasarPackPairIsLegal(InFormat, Desc.Format) || (Desc.L1Limit != 0 && Desc.L1Limit < Desc.L1Base)
 || !TileShapeIsLegal(Desc) || (MX && Desc.TileY == 1)) {
  UndefinedBehavior();
}
bool Wide = InFormat == FP32 || InFormat == INT32; // 32-bit register rows

// The masks: a datum is masked when the bit of its row (of the four) and the bit of its column are both set; an
// all-zero mask counts as all ones when the other is nonzero. A masked datum is not written with
// PACK_STRIDE_NO_WRITE, and PACK_STRIDE_MASK_VAL is written in its place without it (with READ_MODE bit 0, by
// another row's bit: below).
uint4_t RowMask = PackerConfig.PACK_STRIDE_ROW_MASK;
uint16_t ColMask = PackerConfig.PACK_STRIDE_COL_MASK;
if (RowMask != 0 && ColMask == 0) {
  ColMask = 0xffff;
} else if (RowMask == 0 && ColMask != 0) {
  RowMask = 0xf;
}
bool NoWrite = PackerConfig.PACK_STRIDE_NO_WRITE;
bool Nothing = NoWrite && RowMask == 0xf && ColMask == 0xffff; // Every datum masked and not written
if (MX && (PackerConfig.L1_ACC || !Nothing)) {
  UnsupportedFunctionality(); // Strided packs of MX datums are not described here
}
uint32_t MaskValue = PackerConfig.ZERO_WRITE ? 0
                   : Desc.Format == TF32 ? PackerConfig.PACK_STRIDE_MASK_VAL << 13 : PackerConfig.PACK_STRIDE_MASK_VAL;
if (PackerConfig.PACK_STRIDE_VAL_SOURCE && !Nothing) {
  uint16_t Offset0 = PackerConfig.PACK_STRIDE_OFFSET[0];
  uint16_t Offset1 = PackerConfig.PACK_STRIDE_OFFSET[1];
  uint16_t Offset2 = PackerConfig.PACK_STRIDE_OFFSET[2];
  uint16_t Offset3 = PackerConfig.PACK_STRIDE_OFFSET[3];
  if (Offset0 == Offset1 || Offset0 == Offset2 || Offset0 == Offset3 || Offset1 == Offset2 || Offset1 == Offset3
   || Offset2 == Offset3) {
    UnsupportedFunctionality(); // Two rows on the same L1 bytes: which one L1 ends up holding depends on timing
  }
} else if (PackerConfig.PACK_STRIDE_OFFSET[0] == 0 && !Nothing) {
  UnsupportedFunctionality(); // The four rows on the same L1 bytes: which one L1 ends up holding depends on timing
}

// The register side: the first register row read, from the packer's Src address counters (ADCs.md) and SrcRowIdx,
// as for the tile, face and row forms (Packers/README.md): with READ_MODE bit 0 (packer 0 only) that row transposed
// in 11 bits; then SRC_ADDR_OFFSET, and packer 1 starts two SrcS slices in. The four rows are Start to Start + 3, or
// with READ_MODE bit 0 the four rows 16 apart in the aligned 64 holding Start, from Start on, wrapping in the 64.
bool Strided = p == 0 && (PackerConfig.READ_MODE & 1);
bool WrapWide = p == 0 && (PackerConfig.DEST_REG_WRAP_MODE & 1);
if (Strided) {
  NonContractualBehavior(); // A strided read, below: its masks split between two rows
}
uint18_t SrcTileNum = AddressCounters[3 + p].Src.Tile;
uint11_t SrcFaceNum = AddressCounters[3 + p].Src.Face;
uint11_t SrcRowNum = AddressCounters[3 + p].Src.Row + (SrcRowInc ? 0 : 4 * SrcRowIdx);
uint11_t Row0 = (Desc.TileZ == 4 ? 64 * SrcTileNum + 16 * SrcFaceNum : Desc.TileY * SrcTileNum) + SrcRowNum;
uint32_t g = (Wide ? 4 : 5) + WrapWide;
uint11_t Row1 = Strided ? 16 * (Row0 % (1 << g)) + Row0 / (1 << g) : Row0;
uint32_t SrcSOffset = p == 1 && !PackerConfig.DISABLE_SRCS_OFFSET ? (Wide ? 8 : 16) : 0;
uint32_t Start = Row1 + PackerConfig.SRC_ADDR_OFFSET + SrcSOffset;
uint32_t WrapBit = (Wide ? 8 : 9) + WrapWide;
if (Start % 4 != 0) {
  UndefinedBehavior(); // The rows read then depend on the hardware's address arithmetic
}

// The L1 side: the first 16-datum group written (G0), from the packer's Dst address counters, TileIdx and L1RowIdx,
// its place in its tile in 11 bits.
uint18_t DstTileNum = AddressCounters[3 + p].Dst.Tile + (TileIdxInc ? 0 : TileIdx);
uint11_t DstFaceNum = AddressCounters[3 + p].Dst.Face;
uint11_t InTile = DstFaceNum * DatumsPerFace(Desc) + L1RowIdx * 16;
uint32_t G0 = DstTileNum * (DatumsPerTile(Desc) / 16) + InTile / 16;

// Packer 0 reads its four Dst rows in one request, and waits for the bank they are in to be the packer's (Dst.md).
// Packer 1 waits for its SrcS bank to be handed to it (SrcS.md).
uint32_t Half = Wide ? 256 : 512;
uint32_t Bank = 0;
if (p == 0) {
  if (Start >= 2 * Half) {
    UndefinedBehavior(); // A row past Dst
  }
  Bank = (Start >= Half) ^ DstClients[3].Bank;
  QuasarPackWaitDst(Bank == 0, Bank == 1);
}

// Row i of the four is register row QuasarPackReadRow(p, Start, i, Strided, WrapBit) (above), converted in blocks of
// two rows (rows 0 and 1, rows 2 and 3), and goes to 16-datum group G0 + Delta of the buffer.
uint32_t WordDatums = 128 / L1DatumBits(Desc.Format); // Datums per 16-byte word
for (unsigned i = 0; i < 4; ++i) {
  uint32_t r = QuasarPackReadRow(p, Start, i, Strided, WrapBit);
  if (p == 1 && r >= (Wide ? 12 : 24)) {
    UndefinedBehavior(); // A row past SrcS
  }
  uint32_t Delta = PackerConfig.PACK_STRIDE_VAL_SOURCE ? PackerConfig.PACK_STRIDE_OFFSET[i]
                                                       : i * PackerConfig.PACK_STRIDE_OFFSET[0];
  // MaskValue replaces the datums ValueMasked selects, which take the row bit of the read port the row came in on:
  // with READ_MODE bit 0 that is row i's place rotated by Start's 16 rows in the aligned 64 (Start / 16 % 4);
  // PACK_STRIDE_NO_WRITE skips the datums Skipped selects, which take row i's own bit.
  uint32_t Rot = Strided ? Start / 16 % 4 : 0;
  uint16_t ValueMasked = (RowMask >> ((Rot + i) % 4)) & 1 ? ColMask : 0;
  uint16_t Skipped = NoWrite && ((RowMask >> i) & 1) ? ColMask : 0;
  for (unsigned c = 0; c < 16; ++c) {
    uint32_t L1Datum = 16 * (G0 + Delta) + c;
    bool Written = !((Skipped >> c) & 1);
    if (!Written && PackerConfig.L1_ACC) {
      // With L1_ACC, L1 is written a 16-byte word at a time, so a skipped datum is still added where its word holds
      // a datum the pack writes.
      uint16_t Word = (0xffff >> (16 - WordDatums)) << (c - c % WordDatums);
      Written = (Skipped & Word) != Word;
    }
    if (Written && ((ValueMasked >> c) & 1)) {
      QuasarPackWriteBits(p, Desc, L1Datum, L1DatumAddress(Desc, L1Datum), MaskValue);
    } else if (Written) {
      uint32_t Steps = (L1DatumBits(Desc.Format) == 32 ? c / 8 : 0) + 1;
      uint32_t RoundCount = QuasarPackRoundCount(QuasarPackRounders[QuasarPackRounder(r, Strided, c)], Steps);
      QuasarPackWrite(p, InFormat, Desc, r, r - SrcSOffset, c,
                      QuasarPackReadRow(p, Start, i - i % 2, Strided, WrapBit),
                      QuasarPackReadRow(p, Start, i - i % 2 + 1, Strided, WrapBit), L1Datum,
                      L1DatumAddress(Desc, L1Datum), RoundCount);
    }
  }
}
if (PackerConfig.STOCH_RND_EN) {
  QuasarPackStepRounders(L1DatumBits(Desc.Format) == 32 ? 2 : 1);
}

// The address counters (ADCs.md): Src.Tile steps by Pow2Inc of L1RowIdx's low two bits; Dst.Tile by 1 << TileIdx
// with TileIdxInc, wrapped at WRAP_TILE_DIM tiles unless that is 0; Src.Row by 4 * SrcRowIdx with SrcRowInc, or to 0
// if SrcRowIdx is 0, without wrapping at the tile.
AddressCounters[3 + p].Src.Tile += (1 << (L1RowIdx & 3)) >> 1;
uint18_t NewDstTile = AddressCounters[3 + p].Dst.Tile + (TileIdxInc ? 1 << TileIdx : 0);
if (WrapTileDim != 0 && NewDstTile >= WrapTileDim) {
  NewDstTile -= WrapTileDim;
}
AddressCounters[3 + p].Dst.Tile = NewDstTile;
if (SrcRowInc) {
  AddressCounters[3 + p].Src.Row = SrcRowIdx == 0 ? 0 : AddressCounters[3 + p].Src.Row + 4 * SrcRowIdx;
}
if (ClrDatValid) {
  // The next pack starts at the register's first row.
  AddressCounters[3 + p].Src.Tile = 0;
  AddressCounters[3 + p].Src.Face = 0;
  AddressCounters[3 + p].Src.Row = 0;
  QuasarPackHandOff(p, Bank);
}
```

`QuasarPackPairIsLegal` is with the [format conversion](Packers/FormatConversion.md#quasar), `QuasarPackRounders`, `QuasarPackRounder`, `QuasarPackRoundCount` and `QuasarPackStepRounders` with its [stochastic rounding](Packers/FormatConversion.md#stochastic-rounding), `TileShapeIsLegal`, `IsMXFormat`, `DatumsPerTile`, `DatumsPerFace`, `L1DatumBits` and `L1DatumAddress` are with the [buffer descriptors](BufferDescriptors.md), and `QuasarPackReadRow`, `QuasarPackWaitDst`, `QuasarPackWrite`, `QuasarPackWriteBits`, `QuasarPackHandOff` and `QuasarOddMXUntilizes` are with the [packers](Packers/README.md#functional-model-of-a-pack-on-quasar). A row's 16-datum group is a datum index into the buffer, so it can lie in a later tile. The packer sends the four rows to L1 as separate writes, through two write ports that L1 serves independently, so where two rows land on the same group, which row's data L1 ends up holding there depends on timing. With `PACK_STRIDE_NO_WRITE` and masks that cover every datum, the pack writes nothing to L1, so it is defined for an MX format too: it still waits for its rows, steps the counters and hands its rows back.

The configuration fields are `PACK_STRIDE_ROW_MASK`, `PACK_STRIDE_COL_MASK`, `PACK_STRIDE_NO_WRITE`, `PACK_STRIDE_VAL_SOURCE`, `PACK_STRIDE_MASK_VAL` and the four `PACK_STRIDE_OFFSET_<i>`, written `PACK_STRIDE_OFFSET[i]` above (in 16-datum groups); with `PACK_STRIDE_VAL_SOURCE`, row `i` is `PACK_STRIDE_OFFSET[i]` groups from `G0`, and without it, `i * PACK_STRIDE_OFFSET[0]` groups. `Src.Face`, `Dst.Face` and `Dst.Row` are left as they were. `Src.Tile` steps even though `PACR_STRIDE` has no `Src` tile field: `L1RowIdx`'s low two bits sit where the face and row forms have `SrcTileStep`, so software using the `Src` tile counter after a `PACR_STRIDE` whose `L1RowIdx` is not a multiple of four should set it again first.
