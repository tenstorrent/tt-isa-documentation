# `MOVD2B` (Move one row or four rows from `Dst` to `SrcB`)

**Summary:** Move one row of datums from `Dst` to `SrcB`, or move an aligned block of four rows of datums from `Dst` to `SrcB`. To bridge the gap between [`Dst` data types](Dst.md#data-types) and [`SrcB` data types](SrcASrcB.md#data-types), either of FP32 / BF16 in `Dst` can be converted to either of TF32 / BF16 in `SrcB`, and either of FP16 / Integer "8" in `Dst` can be passed through unchanged to `SrcB`. If used with care, software can also take 32-bit data in `Dst` and move either the low or high bits of each datum to `SrcB`.

On Quasar, one, four or eight rows can be moved, the data is converted by the format record of the `Dst` bank it is read from, and the rows can be transposed on the way.

**Backend execution unit:** [Matrix Unit (FPU)](MatrixUnit.md)

## Syntax

```c
TT_MOVD2B(/* bool */ UseDst32bLo,
          /* u6 */ SrcRow,
          /* u2 */ AddrMod,
         (/* bool */ Move4Rows) << 1,
          /* u10 */ DstRow)
```

On Quasar, the syntax is instead:

```c
TT_MOVD2B(/* bool */ UseDst32bLo,
          /* u6 */ SrcRow,
          /* u3 */ AddrMod,
          /* u2 */ Rows,
          /* bool */ Transpose,
          /* u11 */ DstRow)
```

## Encoding

![](../../Diagrams/Out/Bits32_MOVD2B.svg)

On Blackhole, `AddrMod` is a `u3` rather than a `u2`, giving this encoding:

![](../../Diagrams/Out/Bits32_MOVD2B_BH.svg)

On Quasar, `DstRow` is bits 10 through 0, `Transpose` bit 11, `Rows` bits 13 and 12, `AddrMod` bits 16 through 14, `SrcRow` bits 22 through 17 and `UseDst32bLo` bit 23. `Rows` is 0 for one row, 1 for four rows and 2 for eight rows. Bit 10 of `DstRow` selects nothing (with the low six bits of `SrcRow` plus `RWCs[CurrentThread].SrcB`, only the low six bits select a `SrcB` row).

## Functional model

```c
if (TTArchitecture == Quasar) {
  // Quasar has a single configuration state.
  auto& ConfigState = Config[0];

  // Determine the data formats: the SrcB format the move converts for, and the format the Dst
  // data is read as (the record of the Dst bank it is read from, or with Dstacc_override the
  // format the Matrix Unit's arithmetic would write).
  uint8_t SrcBFmt = ConfigState.ALU_FORMAT_SPEC_REG_SrcB_override ? ConfigState.ALU_FORMAT_SPEC_REG_SrcB_val : ConfigState.ALU_FORMAT_SPEC_REG1_SrcB;
  if (!ThreadConfig[CurrentThread].DISABLE_IMPLIED_SRCB_FMT_Base) {
    SrcBFmt = ImpliedSrcBFmt[MatrixUnit.SrcBBank];
  }
  bool Fp32Enabled = ConfigState.ALU_ACC_CTRL_Fp32_enabled;
  bool INT8MathEnabled = ConfigState.ALU_ACC_CTRL_INT8_math_enabled;
  bool UseDst32b = Fp32Enabled || INT8MathEnabled;
  bool Packed = SrcBFmt in {MXFP4_2x_A, MXFP4_2x_B};
  if (SrcBFmt in {6, 7, 12, 13}) {
    UndefinedBehavior(); // Not a Quasar format
  }
  if (!(SrcBFmt in {FP16, BF16, TF32, INT8, UINT8, INT16, MXFP4_2x_A, MXFP4_2x_B})
   || ConfigState.SRC_ACCESS_CFG_math_view_srcb_as_one_bank
   || Rows == 3
   || (ConfigState.ALU_FORMAT_SPEC_REG_Dstacc_override && ThreadConfig[CurrentThread].FP16A_FORCE_Enable)) {
    UnsupportedFunctionality();
  }

  // Determine the rows: Dst's aligned, in the Matrix Unit's Dst bank; SrcB's from the row given.
  uint32_t NumRows = Rows == 0 ? 1 : Rows == 1 ? 4 : 8;
  if (ThreadConfig[CurrentThread].DEST_TARGET_REG_CFG_MATH_Offset >= 1024) {
    NonContractualBehavior(); // Past the end of Dst: the offset wraps
  }
  uint10_t Row = (DstRow & 0x3ff) + ThreadConfig[CurrentThread].DEST_TARGET_REG_CFG_MATH_Offset;
  Row += RWCs[CurrentThread].Dst + ConfigState.DEST_REGW_BASE_Base;
  Row ^= UseDst32b ? (DstClients[1].Bank << 8) : (DstClients[1].Bank << 9);
  uint6_t SrcBRow = (SrcRow + RWCs[CurrentThread].SrcB) & 0x3f;
  if ((Row & (NumRows - 1)) != 0 || (SrcBRow & (NumRows - 1)) != 0) {
    UnsupportedFunctionality(); // Misaligned
  }
  if ((UseDst32b || UseDst32bLo) && Row >= 512) {
    UndefinedBehavior(); // Not a Dst32b row
  }
  if (SrcB[MatrixUnit.SrcBBank].AllowedClient != SrcClient::MatrixUnit) {
    UndefinedBehavior();
  }
  uint8_t Rec = DstBanks[UseDst32b ? Row.Bit[8] : Row >> 9].FormatRecord;
  if (ConfigState.ALU_FORMAT_SPEC_REG_Dstacc_override) {
    uint8_t SrcAFmt = ConfigState.ALU_FORMAT_SPEC_REG_SrcA_override ? ConfigState.ALU_FORMAT_SPEC_REG_SrcA_val : ConfigState.ALU_FORMAT_SPEC_REG0_SrcA;
    if (!ThreadConfig[CurrentThread].DISABLE_IMPLIED_SRCA_FMT_Base) {
      SrcAFmt = ImpliedSrcBFmt[MatrixUnit.SrcBBank];
    }
    Rec = Fp32Enabled ? FP32 : INT8MathEnabled ? INT32 : SrcAFmt == MXFP4_2x_A ? FP16 : SrcAFmt == MXFP4_2x_B ? BF16 : SrcAFmt;
  }
  if (!UseDst32b && !UseDst32bLo && (Rec in {INT32, FP32, TF32})) {
    // 32-bit data read through a 16-bit access (the format of math done under Fp32_enabled or
    // INT8_math_enabled, cleared since): the cell read is the high half, the cell of the row with bit 8
    // set the low half.
    NonContractualBehavior();
  }
  SrcB[MatrixUnit.SrcBBank].Packed = Packed;

  // Copy the rows: Dst row Row + i to SrcB row SrcBRow + i, which is 0 past the end of SrcBRow's
  // aligned group of 8 rows, and is not written past row 63; with Transpose, through the 16x16
  // transpose of the 16-row box it is in.
  for (unsigned i = 0; i < NumRows; ++i) {
    for (unsigned Column = 0; Column < 16; ++Column) {
      uint6_t SRow = SrcBRow + i;
      uint19_t Val = 0;
      if ((SRow >> 3) == (SrcBRow >> 3)) {
        uint10_t HiRow = (UseDst32b || UseDst32bLo) ? Adj32(Row + i) : Row + i;
        uint16_t Hi = DstBits[HiRow][Column];
        uint16_t Lo = (UseDst32b || UseDst32bLo) ? DstBits[Adj32Low(Row + i)][Column] : DstBits[(Row + i) | 0x100][Column];
        if (!DstRowValid[HiRow] && !ConfigState.ALU_ACC_CTRL_Zero_Flag_disabled_dst) {
          Hi = 0;
          Lo = 0;
        }
        if (UseDst32bLo) {
          Val = ShuffleBF16(Lo); // The low half, as bf16
        } else if (Rec in {BF16, INT16}) {
          Val = ShuffleBF16(Hi);
        } else if (Rec == INT32) {
          Val = Int32ToSrcInt8(Hi, Lo, SrcBFmt == UINT8);
        } else if (Rec in {FP32, TF32}) {
          Val = SrcBFmt == FP16 ? Fp32ToSrcFp16(Hi, Lo) : ShuffleTF32(((Hi << 3) | (Lo >> 13)) & 0x7ffff);
        } else {
          Val = ShuffleFP16(Hi); // Also INT8 and UINT8, and a bank with no record yet
        }
      }
      if (Packed) {
        // One half of a cell: the row an unpack of SrcBRow would place it in, the half bit 4
        // of SrcBRow names.
        uint6_t PRow = 16 * (SrcBRow >> 5) + (SrcBRow & 15) + i;
        uint6_t WRow = Transpose ? 16 * (PRow >> 4) + Column : PRow;
        uint32_t WCol = Transpose ? PRow & 15 : Column;
        uint10_t Half = ((Val >> 17) << 8) | (Val & 0xff);
        if (SrcBRow.Bit[4]) {
          SrcB[MatrixUnit.SrcBBank][WRow][WCol] = (SrcB[MatrixUnit.SrcBBank][WRow][WCol] & 0x3ff) | (Half << 10);
          SrcB[MatrixUnit.SrcBBank].UpperZeroFlag[WRow][WCol] = false;
        } else {
          SrcB[MatrixUnit.SrcBBank][WRow][WCol] = (SrcB[MatrixUnit.SrcBBank][WRow][WCol] & 0xffc00) | Half;
          SrcB[MatrixUnit.SrcBBank].ZeroFlag[WRow][WCol] = false;
        }
      } else if (SrcBRow + i < 64) {
        uint6_t WRow = Transpose ? 16 * (SRow >> 4) + Column : SRow;
        uint32_t WCol = Transpose ? SRow & 15 : Column;
        SrcB[MatrixUnit.SrcBBank][WRow][WCol] = Val;
        SrcB[MatrixUnit.SrcBBank].ZeroFlag[WRow][WCol] = false;
      }
    }
  }

  // Advance the RWCs.
  ApplyAddrMod(AddrMod);
  return;
}
uint1_t StateID = ThreadConfig[CurrentThread].CFG_STATE_ID_StateID;
auto& ConfigState = Config[StateID];

// Determine the data formats.
bool UseDst32b;
uint4_t SrcBStyle;
if (ThreadConfig[CurrentThread].FP16A_FORCE_Enable) {
  NonContractualBehavior(); // No known usage
  UseDst32b = false;
  SrcBStyle = FP16;
} else {
  // This is not a documentation typo; SrcAFmt really is used to determine SrcBStyle.
  uint4_t SrcAFmt = ConfigState.ALU_FORMAT_SPEC_REG_SrcA_override ? ConfigState.ALU_FORMAT_SPEC_REG_SrcA_val : ConfigState.ALU_FORMAT_SPEC_REG0_SrcA;
  if ((TTArchitecture == Blackhole) && !ThreadConfig[CurrentThread].DISABLE_IMPLIED_SRCA_FMT_Base) {
    if (SrcB[MatrixUnit.SrcBBank].AllowedClient == SrcClient::MatrixUnit) {
      SrcAFmt = ImpliedSrcBFmt[MatrixUnit.SrcBBank];
    } else {
      NonContractualBehavior();
      SrcAFmt = ThreadConfig[CurrentThread].SFPU_DEST_FMT_Base;
    }
  }
  UseDst32b = ConfigState.ALU_ACC_CTRL_Fp32_enabled || ConfigState.ALU_ACC_CTRL_INT8_math_enabled;
  if (SrcAFmt in {FP32, BF16, BFP8, BFP4, BFP2, INT32, INT16}) {
    SrcBStyle = BF16;
  } else if (SrcAFmt in {FP16, FP8, BFP8a, BFP4a, BFP2a, INT8}) {
    SrcBStyle = FP16;
  } else if (SrcAFmt == TF32) {
    SrcBStyle = TF32;
  } else {
    UnsupportedFunctionality(); // SrcAFmt is not a data format
  }
}

// Determine the row range.
uint32_t NumRows;
DstRow += ThreadConfig[CurrentThread].DEST_TARGET_REG_CFG_MATH_Offset;
DstRow += RWCs[CurrentThread].Dst + ConfigState.DEST_REGW_BASE_Base;
SrcRow += RWCs[CurrentThread].SrcB;
if (Move4Rows) {
  if ((SrcRow & 3) != 0) {
    // The SrcB rows are not aligned down (the Dst rows still are); no known usage
    NonContractualBehavior();
  }
  NumRows = 4;
  DstRow &= 0x3fc;
  SrcRow &= 0x3f;
} else {
  NumRows = 1;
  DstRow &= 0x3ff;
  SrcRow &= 0x3f;
}

// Actually copy the row(s): none past SrcB row 63.
for (unsigned i = 0; i < NumRows; ++i) {
  if (SrcRow + i > 63) { continue; }
  for (unsigned Column = 0; Column < 16; ++Column) {
    if (LaneConfig[Column / 2].BLOCK_DEST_MOV.Bit[Column & 1]) { continue; }
    uint19_t SrcBVal;
    if (UseDst32b) {
      // Read from Dst in 32-bit mode.
      uint32_t DstVal = Dst32b[DstRow + i][Column];
      if (!DstRowValid[Adj32NoSwizzle(DstRow + i)]) {
        // A row that ZEROACC marked as undefined reads as zero.
        if (ConfigState.ALU_ACC_CTRL_Zero_Flag_disabled_dst) {
          NonContractualBehavior(); // It reads the row's bits (see ZEROACC)
        } else {
          DstVal = 0;
        }
      }
      if (UseDst32bLo) {
        // This is unlikely to be useful, unless software has deliberately
        // packed two bf16 or fp16 values into 32 bits and written them to Dst32b.
        DstVal = (DstVal << 16) | (DstVal & 0xffff);
      }
      if (SrcBStyle == BF16) {
        // Treat DstVal as fp32 or tf32, truncate to bf16.
        SrcBVal = ShuffleBF16(DstVal >> 16);
      } else if (SrcBStyle == FP16) {
        // This is unlikely to be useful, unless software has deliberately
        // packed two fp16 values into 32 bits and written them to Dst32b.
        SrcBVal = ShuffleFP16(DstVal >> 16);
      } else if (!UseDst32bLo) {
        // Treat DstVal as fp32 or tf32, truncate to tf32.
        SrcBVal = ShuffleTF32(DstVal >> 13);
      } else {
        // This gives the 13 bits which are discarded by the fp32 -> tf32 conversion
        // in the above branch, but they're unlikely to be useful for anything other
        // than a subsequent MOVA2D with UseDst32bLo=true.
        SrcBVal = DstVal & 0x1fff;
      }
    } else {
      // Read from Dst in 16-bit mode.
      uint16_t DstVal = Dst16b[DstRow + i][Column];
      if (!DstRowValid[Adj16(DstRow + i)]) {
        // A row that ZEROACC marked as undefined reads as zero.
        if (ConfigState.ALU_ACC_CTRL_Zero_Flag_disabled_dst) {
          NonContractualBehavior(); // It reads the row's bits (see ZEROACC)
        } else {
          DstVal = 0;
        }
      }
      if (UseDst32bLo) {
        // DstVal isn't wide enough to contain 32-bit data.
        UndefinedBehavior();
      }
      if (SrcBStyle == BF16) {
        // Treat DstVal as bf16.
        SrcBVal = ShuffleBF16(DstVal);
      } else if (SrcBStyle == FP16) {
        // Treat DstVal as fp16.
        // This branch also applies to "integer 8" data, as it is overlaid onto fp16.
        SrcBVal = ShuffleFP16(DstVal);
      } else {
        // DstVal isn't wide enough to contain fp32 or tf32 data.
        UndefinedBehavior();
      }
    }
    SrcB[MatrixUnit.SrcBBank][SrcRow + i][Column] = SrcBVal;
  }
}

// Advance the RWCs.
ApplyAddrMod(AddrMod);
```

Supporting definitions:
```c
uint19_t Int32ToSrcInt8(uint16_t Hi, uint16_t Lo, bool Unsigned) {
  // Quasar: a sign-magnitude int32 Dst datum (Dst32b's high half Hi, low half Lo) as an integer "8"
  // SrcB datum, its magnitude saturated to 127, or for a UINT8 SrcB format to 255 without the sign.
  uint1_t Sign = Hi >> 15;
  uint32_t Mag = (uint32_t(Hi.Bits[7:0]) << 23) | (uint32_t(Hi.Bits[14:8]) << 16) | Lo;
  uint19_t Result;
  if (Unsigned) {
    Result = Mag == 0 ? 0 : ((Mag >= 256 ? 0xff : Mag) << 8) | 16;
  } else {
    Result = Mag == 0 ? Sign << 18 : (Sign << 18) | ((Mag >= 128 ? 0x7f : Mag) << 8) | 16;
  }
  return Result;
}

uint19_t Fp32ToSrcFp16(uint16_t Hi, uint16_t Lo) {
  // Quasar: an fp32 Dst datum as an FP16 SrcB datum: below the FP16 range +-0, above it
  // +-infinity (or NaN for an fp32 NaN), else rebiased with the mantissa's top ten bits.
  uint1_t Sign = Hi >> 15;
  uint8_t Exp = Hi & 0xff;
  uint10_t Man = (Hi.Bits[14:8] << 3) | (Lo >> 13);
  bool NaN = Exp == 255 && ((Hi & 0x7f00) != 0 || Lo);
  uint19_t Result = (Sign << 18) | (Man << 8) | (Exp - 112);
  if (Exp <= 112) {
    Result = Sign << 18;
  } else if (Exp - 112 >= 31) {
    Result = (Sign << 18) | (NaN << 8) | 0x1f;
  }
  return Result;
}

uint19_t ShuffleBF16(uint16_t x) {
  // Dst holds BF16 as Sign,Man(7b),Exp(8b)
  // Src holds BF16 as Sign,Man(10b),Exp(8b)
  return ((x & 0xFF00) << 3) | (x & 0xFF);
}

uint19_t ShuffleFP16(uint16_t x) {
  // Dst holds FP16 as Sign,Man(10b),Exp(5b)
  // Src holds FP16 as Sign,Man(10b),Zero(3b),Exp(5b)
  return ((x & 0xFFE0) << 3) | (x & 0x1F);
}

uint19_t ShuffleTF32(uint19_t x) {
  // Dst holds TF32 as Sign,HiMan(7b),Exp(8b),LoMan(3b)
  // Src holds TF32 as Sign,Man(10b),Exp(8b)
  uint19_t SignHiMan = x & 0x7f800;
  uint19_t Exp       = x & 0x007f8;
  uint19_t LoMan     = x & 0x00007;
  return SignHiMan | (LoMan << 8) | (Exp >> 3);
}
```

## Instruction scheduling

On Quasar, a `MOVD2B` right after an [`SFPSTORE`](SFPSTORE.md) of a `Dst` datum it reads, or while a store that an [`SFPLOADMACRO`](SFPLOADMACRO.md) scheduled has yet to write that datum (or wrote it within the two cycles before), can read the datum's old or new contents: the SrcB datum it makes is an `UnpredictableValue()`. So can one with one instruction other than a Vector Unit (SFPU) instruction between it and an `SFPSTORE` that the Vector Unit instruction before the store holds back ([`SFPSTORE`'s instruction scheduling](SFPSTORE.md#instruction-scheduling)). A [`STALLWAIT`](STALLWAIT.md#quasar) with block bit B6 and condition C18 before the move orders it after every such store.

The rest of this section describes Wormhole and Blackhole.

`MOVD2B` does not wait at the Wait Gate for `SrcB[MatrixUnit.SrcBBank].AllowedClient == SrcClient::MatrixUnit`: it writes the bank that `MatrixUnit.SrcBBank` selects even while the Unpackers own it, which is the bank unpacker 1 writes next. If unpacker 1 writes that bank (an [`UNPACR`](UNPACR_Regular.md), or an [`UNPACR_NOP`](UNPACR_NOP.md#clearing-srca-or-srcb) that clears it) before giving it to the Matrix Unit, and `MOVD2B` runs before the Matrix Unit has the bank, then which of the two writes survives depends on timing, and the result is `UndefinedBehavior`. This includes an unpacker instruction issued before `MOVD2B`, even from the same thread, as the Unpackers can finish it after `MOVD2B` writes. It also includes one issued after `MOVD2B` that writes that bank before the Matrix Unit has it: the race is the same in either order. It is the same whichever rows of the bank each of the two writes, and a bank that an `UNPACR` with `FlipSrc` gives is not the Matrix Unit's for this rule until an instruction has waited for it, as below. Only the waits below order the two: a `STALLWAIT` that waits for the Matrix Unit to finish (C7, or C4 on Blackhole) doesn't count for this rule. Software should first make sure the Matrix Unit has the bank: with [`STALLWAIT`](STALLWAIT.md) (block bit B6 and condition code C11, or C8 on Blackhole), with an earlier instruction from the same thread that waits for it (e.g. `MOVB2D` or `ELWADD`), or by having the thread that issued the unpacker's instructions wait for that unpacker to finish (`STALLWAIT` condition C2) before it signals this thread. If the Unpackers give the bank without writing it ([`SETDVALID`](SETDVALID.md), or the [`UNPACR_NOP`](UNPACR_NOP.md#giving-a-bank-to-the-matrix-unit) that only gives it), what `MOVD2B` wrote is still there once the Matrix Unit has the bank.

If `MOVD2B` is used, then during the next three cycles, the only instruction that the Matrix Unit (FPU) can accept is another `MOVD2B`. If a thread presents any other Matrix Unit (FPU) instruction, then hardware will automatically stall the thread for an appropriate number of cycles.

On Blackhole with implied formats, software should set `DISABLE_IMPLIED_SRCA_FMT_Base` before a `MOVD2B` into a bank the Matrix Unit does not own.
