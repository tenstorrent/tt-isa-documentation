# `UNPACR_STRIDE` (Unpack eight strided rows from L1)

**Summary:** On Quasar, unpacks eight 16-datum rows of one tile of a [buffer](BufferDescriptors.md) in L1, each at its own offset, into eight consecutive rows of `SrcA`, `SrcB`, [`SrcS`](SrcS.md) or `Dst`, starting at its unpacker's `Dst` row [address counter](ADCs.md#quasars-address-counters). The unpacker's strided masks can replace chosen datums with a fixed value, or leave them unwritten.

Wormhole and Blackhole do not have this instruction; their unpacks are [`UNPACR`](UNPACR_Regular.md).

**Backend execution unit:** [Unpackers](Unpackers/README.md)

## Syntax

```c
TT_UNPACR0_STRIDE(/* u4 */ DstRowInc, /* u3 */ TileIdx, /* bool */ TileIdxInc, /* u3 */ RowMaskSel, /* u6 */ RowIdx,
                  /* u5 */ DescSel, /* bool */ SetDatValid)
```

`TT_UNPACR1_STRIDE`, `TT_UNPACR2_STRIDE` and `TT_UNPACR_DEST_STRIDE` take the same arguments.

## Encoding

![](../../Diagrams/Out/Bits32_UNPACR_STRIDE.svg)

|Instruction|Opcode|Unpacker|Writes|
|---|---|---|---|
|`UNPACR0_STRIDE`|0x6F|0|`SrcA`|
|`UNPACR1_STRIDE`|0xAA|1|`SrcB`|
|`UNPACR2_STRIDE`|0x4E|2|`SrcS`|
|`UNPACR_DEST_STRIDE`|0xBD|0|`Dst`|

The model below takes the instruction from this:

```c
uint32_t Target; // 0 for UNPACR0_STRIDE, 1 for UNPACR1_STRIDE, 3 for UNPACR2_STRIDE, 2 for UNPACR_DEST_STRIDE
```

## Functional model

```c
// Quasar has a single configuration state.
auto& ConfigState = Config[0];
uint32_t u = Target == 1 ? 1 : Target == 3 ? 2 : 0; // The unpacker
auto& UnpackerConfig = ConfigState.THCON_UNPACKER[u];
uint8_t OutFormat = UnpackerConfig.OUT_DATA_FORMAT;
if (UnpackerConfig.SELF_CHECK_EN) {
  UndefinedBehavior(); // A hardware self-test
}
if (UnpackerConfig.ENABLE_ARG_FIFO && UnpackerConfig.ARG_FIFO_MODE) {
  UndefinedBehavior(); // Mode 1 of the argument mailbox, which does not serve this unpack
}
bool SetStride = Target != 2 && UnpackerConfig.UNPACR_STRIDE_SET_STRIDE;
bool Packed = OutFormat == MXFP4_2x_A || OutFormat == MXFP4_2x_B;
bool Transpose = UnpackerConfig.TRANSPOSE;
if (Transpose && SetStride) {
  UnsupportedFunctionality(); // A transpose with set stride
}
if (SetStride && Packed && Target == 1 && UnpackerConfig.SET_STRIDE_MODE) {
  UnsupportedFunctionality(); // Two-set set stride into SrcB with MXFP4_2x is not described here
}

BufferDescriptor Desc;
Desc.L1Base = BufferDescriptorTable[DescSel].L1Base;
Desc.Format = BufferDescriptorTable[DescSel].Format;
Desc.L1Limit = BufferDescriptorTable[DescSel].L1Limit;
Desc.TileX = BufferDescriptorTable[DescSel].TileX;
Desc.TileY = BufferDescriptorTable[DescSel].TileY;
Desc.TileZ = BufferDescriptorTable[DescSel].TileZ;
if (!QuasarUnpackPairIsLegal(Desc.Format, OutFormat, Target >= 2)
 || (Desc.L1Limit != 0 && Desc.L1Limit < Desc.L1Base)
 || !TileShapeIsLegal(Desc) || (IsMXFormat(Desc.Format) && Desc.TileY == 1)) {
  UndefinedBehavior();
}
if (Transpose && Target == 2) {
  if (QuasarUnpackIs32Bit(Desc.Format, OutFormat, true)) {
    UnsupportedFunctionality(); // The low 16 bits of the cells written
  }
  NonContractualBehavior(); // Only the 8x8 blocks on the diagonal of each 16-row box are written
}

// The masks: a datum is masked when the bit of its row (of the eight) and the bit of its column are both set; an
// all-zero mask counts as all ones when the other is nonzero.
uint8_t RowMask = UnpackerConfig.UNPACK_STRIDE_ROW_MASK[RowMaskSel];
uint16_t ColMask = UnpackerConfig.UNPACK_STRIDE_COL_MASK;
if (RowMask != 0 && ColMask == 0) {
  ColMask = 0xffff;
} else if (RowMask == 0 && ColMask != 0) {
  RowMask = 0xff;
}

// Row i of the eight is 16-datum group G0 + Delta of the buffer, and goes to register row Dst.Row + i.
uint18_t SrcTileNum = AddressCounters[u].Src.Tile + (TileIdxInc ? 0 : TileIdx);
uint32_t n = DatumsPerTile(Desc);
uint32_t G0 = SrcTileNum * (n / 16) + RowIdx;
uint32_t R0 = AddressCounters[u].Dst.Row * 16;
if (QuasarUnpackWriteUnitCrossed(Target, L1DatumBits(Desc.Format), R0, 128)) {
  UnsupportedFunctionality();
}
if (Target == 2) {
  QuasarUnpackWaitDst(R0 / 16, R0 / 16 + 7, Desc.Format, OutFormat);
}
for (unsigned i = 0; i < 8; ++i) {
  uint32_t Delta = UnpackerConfig.UNPACK_STRIDE_VAL_SOURCE ? UnpackerConfig.UNPACK_STRIDE_OFFSET[i]
                                                           : i * UnpackerConfig.UNPACK_STRIDE_OFFSET[0];
  for (unsigned c = 0; c < 16; ++c) {
    uint32_t L1Datum = 16 * (G0 + Delta) + c;
    // With TRANSPOSE, row and column swap within the 16-row box, as for every unpack.
    uint32_t RegRow = R0 / 16 + i;
    uint32_t RegCol = c;
    if (Transpose) {
      if (Target == 2 && c / 8 != RegRow % 16 / 8) {
        continue;
      }
      RegCol = RegRow % 16;
      RegRow = 16 * (RegRow / 16) + c;
    }
    // With set stride, the row moves as for UNPACR_TILE_MISC's set stride (or, packed, its cell row does).
    uint32_t StrideSets = 0;
    if (SetStride && RegRow < 64) {
      StrideSets = UnpackerConfig.SET_STRIDE_MODE ? 2 : 4;
      if (Target == 1 && StrideSets == 4) {
        continue; // SrcB has no four-set form
      }
      if (!Packed) {
        RegRow = QuasarSetStrideRow(RegRow, StrideSets);
        StrideSets = 0;
      }
    }
    if ((RowMask >> i) & (ColMask >> c) & 1) {
      if (!UnpackerConfig.UNPACK_STRIDE_NO_WRITE) {
        QuasarUnpackWriteMaskValue(Target, Desc, OutFormat, 16 * RegRow + RegCol, StrideSets);
      }
    } else {
      QuasarUnpackWrite(Target, Desc, OutFormat, 16 * RegRow + RegCol, L1Datum, L1Datum, false, StrideSets);
    }
  }
}
QuasarUnpackRecord(Target, Desc.Format, OutFormat, R0 / 16, R0 / 16 + 7);

// The address counters (ADCs.md): Src.Tile steps by 1 << TileIdx with TileIdxInc, wrapped at WRAP_TILE_DIM tiles
// unless that is 0; Dst.Tile by Pow2Inc of RowIdx's bits 3 and 4; Dst.Row by DstRowInc, or to 0 if DstRowInc is 0,
// without wrapping at the tile.
uint18_t NewSrcTile = AddressCounters[u].Src.Tile + (TileIdxInc ? 1 << TileIdx : 0);
if (UnpackerConfig.WRAP_TILE_DIM != 0 && NewSrcTile >= UnpackerConfig.WRAP_TILE_DIM) {
  NewSrcTile -= UnpackerConfig.WRAP_TILE_DIM;
}
AddressCounters[u].Src.Tile = NewSrcTile;
if (SetDatValid) {
  // The next bank starts at its first row.
  AddressCounters[u].Dst.Tile = 0;
  AddressCounters[u].Dst.Face = 0;
  AddressCounters[u].Dst.Row = 0;
  QuasarUnpackHandOff(Target, Desc.Format, OutFormat, R0 / 16, R0 / 16 + 7);
} else {
  AddressCounters[u].Dst.Tile += (1 << ((RowIdx >> 3) & 3)) >> 1;
  AddressCounters[u].Dst.Row = DstRowInc == 0 ? 0 : AddressCounters[u].Dst.Row + DstRowInc;
}

// UNPACK_STRIDE_MASK_VAL in place of a masked datum, at datum RegDatum of the target's bank: with a 32-bit register
// format the word itself, else its bits as a value of the register format (StrideSets as for QuasarUnpackStore).
void QuasarUnpackWriteMaskValue(uint32_t Target, BufferDescriptor Desc, uint8_t OutFormat, uint32_t RegDatum,
                                uint32_t StrideSets) {
  uint32_t u = Target == 1 ? 1 : Target == 3 ? 2 : 0;
  uint32_t m = Config[0].THCON_UNPACKER[u].UNPACK_STRIDE_MASK_VAL;
  bool Wide = QuasarUnpackIs32Bit(Desc.Format, OutFormat, Target >= 2);
  QuasarUnpackStore(Target, RegDatum, OutFormat, Wide, Wide ? 0 : QuasarUnpackMaskValue(OutFormat, m), m, StrideSets);
}

// The mask value m as a converted datum (sign, 10-bit mantissa, 8-bit exponent) of register format OutFormat: FP16
// from bits 15:0 as an FP16 value, BF16 from bits 15:0 as a BF16 value, TF32 from bits 18:0 as a sign, an 8-bit
// exponent and a 10-bit mantissa, INT16 from bits 15:0, INT8 and UINT8 from bits 7:0; MXFP4_2x_A as FP16 and
// MXFP4_2x_B as TF32, of which the packed half keeps the sign, the mantissa's high bit and the exponent.
uint19_t QuasarUnpackMaskValue(uint8_t OutFormat, uint32_t m) {
  switch (OutFormat) {
  case MXFP4_2x_A:
  case FP16:  return (((m >> 15) & 1) << 18) | ((m & 0x3ff) << 8) | ((m >> 10) & 0x1f);
  case BF16:  return (((m >> 15) & 1) << 18) | ((m & 0x7f) << 11) | ((m >> 7) & 0xff);
  case MXFP4_2x_B:
  case TF32:  return (((m >> 18) & 1) << 18) | ((m & 0x3ff) << 8) | ((m >> 10) & 0xff);
  case INT16: return (((m >> 15) & 1) << 18) | (((m >> 8) & 0x7f) << 11) | (m & 0xff);
  case INT8:  return (((m >> 7) & 1) << 18) | ((m & 0x7f) << 8) | ((m & 0x7f) == 0 ? 0 : 16);
  default:    return ((m & 0xff) << 8) | ((m & 0xff) == 0 ? 0 : 16); // UINT8
  }
}
```

`QuasarUnpackPairIsLegal` and the [format conversion](Unpackers/FormatConversion.md#quasar) are as for every unpack, `TileShapeIsLegal`, `IsMXFormat`, `DatumsPerTile` and `L1DatumBits` are with the [buffer descriptors](BufferDescriptors.md), and `QuasarUnpackWrite`, `QuasarUnpackWriteUnitCrossed`, `QuasarUnpackIs32Bit` and `QuasarUnpackHandOff` are with the [unpackers](Unpackers/README.md#functional-model-of-an-unpack-on-quasar). A row's 16-datum group is a datum index into the buffer, so it can lie in a later tile; its address is as `L1DatumAddress` gives, past that tile's MX scale section or padding, and in a FIFO buffer it is read as the [FIFO rules](BufferDescriptors.md#fifo-buffers) say for a strided read. Every datum of the eight rows is read, masked or not, and with `TRANSPOSE` a masked datum moves as an unmasked one does. `QuasarUnpackStore`, `QuasarUnpackRecord` and `QuasarSetStrideRow` are with the unpackers too, and so is `QuasarUnpackWaitDst`. A masked datum's value lands in its cell as a converted datum does, zero flags included.

`UNPACR_DEST_STRIDE` writes `Dst` through unpacker 0, with its bank, waits and hand-off as for `UNPACR_DEST_ROW`. `UNPACK_STRIDE_OFFSET[i]` counts 16-datum groups. With unpacker 0's or 1's `UNPACR_STRIDE_SET_STRIDE`, `UNPACR0_STRIDE` and `UNPACR1_STRIDE` move each row as [`UNPACR_TILE_MISC`](UNPACR_TILE_MISC.md)'s set stride does, by `SET_STRIDE_MODE`; a four-set write into `SrcB` writes no row, but the bank still records the register format. With `MXFP4_2x_A` or `MXFP4_2x_B`, each datum is one half of a packed cell, as for every unpack into `SrcA` or `SrcB`, and a masked datum's value is taken as `FP16` or `TF32`; `UNPACR1_STRIDE` with two-set set stride is then `UnsupportedFunctionality`. `Src.Face`, `Src.Row` and `Dst.Face` are left as they were.
