# `MOVD2A` (Move one row or four rows from `Dst` to `SrcA`)

**Summary:** Move one row of datums from `Dst` to `SrcA`, or move an aligned block of four rows of datums from `Dst` to `SrcA`. To bridge the gap between [`Dst` data types](Dst.md#data-types) and [`SrcA` data types](SrcASrcB.md#data-types), either of FP32 / BF16 in `Dst` can be converted to either of TF32 / BF16 in `SrcA`, and either of FP16 / Integer "8" in `Dst` can be passed through unchanged to `SrcA`. If used with care, software can also take 32-bit data in `Dst` and move either the low or high bits of each datum to `SrcA`.

On Quasar, one, four or eight rows can be moved, and the data is converted by the format record of the `Dst` bank it is read from.

**Backend execution unit:** [Matrix Unit (FPU)](MatrixUnit.md)

## Syntax

```c
TT_MOVD2A(/* bool */ UseDst32bLo,
          /* u6 */ SrcRow,
          /* u2 */ AddrMod,
         (/* bool */ Move4Rows) << 1,
          /* u10 */ DstRow)
```

On Quasar, the syntax is instead:

```c
TT_MOVD2A(/* bool */ UseDst32bLo,
          /* u6 */ SrcRow,
          /* u3 */ AddrMod,
          /* u2 */ Rows,
          /* u11 */ DstRow)
```

## Encoding

![](../../Diagrams/Out/Bits32_MOVD2A.svg)

On Blackhole, `AddrMod` is a `u3` rather than a `u2`, giving this encoding:

![](../../Diagrams/Out/Bits32_MOVD2A_BH.svg)

On Quasar, `DstRow` is bits 10 through 0, `Rows` bits 13 and 12, `AddrMod` bits 16 through 14, `SrcRow` bits 22 through 17 and `UseDst32bLo` bit 23. `Rows` is 0 for one row, 1 for four rows and 2 for eight rows. Bit 10 of `DstRow` selects nothing (with the low six bits of `SrcRow` plus `RWCs[CurrentThread].SrcA`, only the low six bits select a `SrcA` row).

## Functional model

```c
if (TTArchitecture == Quasar) {
  if (Insn.Bit[11]) {
    UnsupportedFunctionality();
  }
  // Quasar has a single configuration state.
  auto& ConfigState = Config[0];

  // Determine the data formats: the SrcA format the move converts for, and the format the Dst
  // data is read as (the record of the Dst bank it is read from, or with Dstacc_override the
  // format the Matrix Unit's arithmetic would write).
  uint8_t SrcAFmt = ConfigState.ALU_FORMAT_SPEC_REG_SrcA_override ? ConfigState.ALU_FORMAT_SPEC_REG_SrcA_val : ConfigState.ALU_FORMAT_SPEC_REG0_SrcA;
  if (!ThreadConfig[CurrentThread].DISABLE_IMPLIED_SRCA_FMT_Base) {
    SrcAFmt = ImpliedSrcAFmt[MatrixUnit.SrcABank];
  }
  bool Fp32Enabled = ConfigState.ALU_ACC_CTRL_Fp32_enabled;
  bool INT8MathEnabled = ConfigState.ALU_ACC_CTRL_INT8_math_enabled;
  bool UseDst32b = Fp32Enabled || INT8MathEnabled;
  bool Packed = SrcAFmt in {MXFP4_2x_A, MXFP4_2x_B};
  if (ThreadConfig[CurrentThread].FP16A_FORCE_Enable) {
    UnsupportedFunctionality();
  }
  if (SrcAFmt in {6, 7, 12, 13}) {
    UndefinedBehavior(); // Not a Quasar format
  }
  if (!(SrcAFmt in {FP16, BF16, TF32, INT8, UINT8, INT16, MXFP4_2x_A, MXFP4_2x_B})
   || ConfigState.SRC_ACCESS_CFG_math_view_srca_as_one_bank
   || Rows == 3
   || (!Packed && Unpackers[0].MoveStride == 2)
   || (Packed && (Unpackers[0].MoveStride != 0 || Unpackers[0].MoveHalf == 2))) {
    UnsupportedFunctionality();
  }

  // Determine the rows: both aligned, Dst's in the Matrix Unit's Dst bank.
  uint32_t NumRows = Rows == 0 ? 1 : Rows == 1 ? 4 : 8;
  if (ThreadConfig[CurrentThread].DEST_TARGET_REG_CFG_MATH_Offset >= 1024) {
    NonContractualBehavior(); // Past the end of Dst: the offset wraps
  }
  uint10_t Row = (DstRow & 0x3ff) + ThreadConfig[CurrentThread].DEST_TARGET_REG_CFG_MATH_Offset;
  Row += RWCs[CurrentThread].Dst + ConfigState.DEST_REGW_BASE_Base;
  Row ^= UseDst32b ? (DstClients[1].Bank << 8) : (DstClients[1].Bank << 9);
  uint6_t SrcARow = (SrcRow + RWCs[CurrentThread].SrcA) & 0x3f;
  if ((Row & (NumRows - 1)) != 0 || (SrcARow & (NumRows - 1)) != 0) {
    UnsupportedFunctionality(); // Misaligned
  }
  if ((UseDst32b || UseDst32bLo) && Row >= 512) {
    UndefinedBehavior(); // Not a Dst32b row
  }
  if (SrcA[MatrixUnit.SrcABank].AllowedClient != SrcClient::MatrixUnit) {
    UndefinedBehavior();
  }
  if (!Packed && Unpackers[0].MoveStride == 1) {
    // After a 16-bit tilize into SrcA, the move writes row 16 * (Row % 4) + Row / 4 for each row it names.
    NonContractualBehavior();
  }
  if (Packed) {
    // The half written is the one unpacker 0's last write into SrcA used, not one the move's rows name.
    NonContractualBehavior();
  }
  uint8_t Rec = DstBanks[UseDst32b ? Row.Bit[8] : Row >> 9].FormatRecord;
  if (ConfigState.ALU_FORMAT_SPEC_REG_Dstacc_override) {
    Rec = Fp32Enabled ? FP32 : INT8MathEnabled ? INT32 : SrcAFmt == MXFP4_2x_A ? FP16 : SrcAFmt == MXFP4_2x_B ? BF16 : SrcAFmt;
  }
  if (!UseDst32b && !UseDst32bLo && (Rec in {INT32, FP32, TF32})) {
    // 32-bit data read through a 16-bit access (the format of math done under Fp32_enabled or
    // INT8_math_enabled, cleared since): the cell read is the high half, the cell of the row with bit 8
    // set the low half.
    NonContractualBehavior();
  }
  SrcA[MatrixUnit.SrcABank].Packed = Packed;

  // Copy the rows: Dst row Row + i to SrcA row SrcARow + i, each datum converted as MOVD2B converts it
  // (Int32ToSrcInt8 and Fp32ToSrcFp16 are on the MOVD2B page).
  for (unsigned i = 0; i < NumRows; ++i) {
    for (unsigned Column = 0; Column < 16; ++Column) {
      uint10_t HiRow = (UseDst32b || UseDst32bLo) ? Adj32(Row + i) : Row + i;
      uint16_t Hi = DstBits[HiRow][Column];
      uint16_t Lo = (UseDst32b || UseDst32bLo) ? DstBits[Adj32Low(Row + i)][Column] : DstBits[(Row + i) | 0x100][Column];
      if (!DstRowValid[HiRow] && !ConfigState.ALU_ACC_CTRL_Zero_Flag_disabled_dst) {
        Hi = 0;
        Lo = 0;
      }
      uint19_t Val;
      if (UseDst32bLo) {
        Val = ShuffleBF16(Lo); // The low half, as bf16
      } else if (Rec in {BF16, INT16}) {
        Val = ShuffleBF16(Hi);
      } else if (Rec == INT32) {
        Val = Int32ToSrcInt8(Hi, Lo, SrcAFmt == UINT8);
      } else if (Rec in {FP32, TF32}) {
        Val = SrcAFmt == FP16 ? Fp32ToSrcFp16(Hi, Lo) : ShuffleTF32(((Hi << 3) | (Lo >> 13)) & 0x7ffff);
      } else {
        Val = ShuffleFP16(Hi); // Also INT8 and UINT8, and a bank with no record yet
      }
      uint6_t WRow = SrcARow + i;
      if (Packed) {
        // One half of a cell: sign, top mantissa bit and exponent.
        uint10_t Half = ((Val >> 17) << 8) | (Val & 0xff);
        WRow &= 31;
        if (Unpackers[0].MoveHalf == 1) {
          SrcA[MatrixUnit.SrcABank][WRow][Column] = (SrcA[MatrixUnit.SrcABank][WRow][Column] & 0x3ff) | (Half << 10);
          SrcA[MatrixUnit.SrcABank].UpperZeroFlag[WRow][Column] = false;
        } else {
          SrcA[MatrixUnit.SrcABank][WRow][Column] = (SrcA[MatrixUnit.SrcABank][WRow][Column] & 0xffc00) | Half;
          SrcA[MatrixUnit.SrcABank].ZeroFlag[WRow][Column] = false;
        }
      } else {
        if (Unpackers[0].MoveStride == 1) { WRow = 16 * (WRow % 4) + WRow / 4; }
        SrcA[MatrixUnit.SrcABank][WRow][Column] = Val;
        SrcA[MatrixUnit.SrcABank].ZeroFlag[WRow][Column] = false;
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
uint4_t SrcAStyle;
if (ThreadConfig[CurrentThread].FP16A_FORCE_Enable) {
  NonContractualBehavior(); // No known usage
  UseDst32b = false;
  SrcAStyle = FP16;
} else {
  uint4_t SrcAFmt = ConfigState.ALU_FORMAT_SPEC_REG_SrcA_override ? ConfigState.ALU_FORMAT_SPEC_REG_SrcA_val : ConfigState.ALU_FORMAT_SPEC_REG0_SrcA;
  if ((TTArchitecture == Blackhole) && !ThreadConfig[CurrentThread].DISABLE_IMPLIED_SRCA_FMT_Base) {
    if (SrcA[MatrixUnit.SrcABank].AllowedClient == SrcClient::MatrixUnit) {
      SrcAFmt = ImpliedSrcAFmt[MatrixUnit.SrcABank];
    } else {
      NonContractualBehavior();
      SrcAFmt = ThreadConfig[CurrentThread].SFPU_DEST_FMT_Base;
    }
  }
  UseDst32b = ConfigState.ALU_ACC_CTRL_Fp32_enabled || ConfigState.ALU_ACC_CTRL_INT8_math_enabled;
  if (SrcAFmt in {FP32, BF16, BFP8, BFP4, BFP2, INT32, INT16}) {
    SrcAStyle = BF16;
  } else if (SrcAFmt in {FP16, FP8, BFP8a, BFP4a, BFP2a, INT8}) {
    SrcAStyle = FP16;
  } else if (SrcAFmt == TF32) {
    SrcAStyle = TF32;
  } else {
    UnsupportedFunctionality(); // SrcAFmt is not a data format
  }
}

// Determine the row range.
uint32_t NumRows;
DstRow += ThreadConfig[CurrentThread].DEST_TARGET_REG_CFG_MATH_Offset;
DstRow += RWCs[CurrentThread].Dst + ConfigState.DEST_REGW_BASE_Base;
SrcRow += RWCs[CurrentThread].SrcA;
if (Move4Rows) {
  if ((SrcRow & 3) != 0) {
    // The SrcA rows are not aligned down (the Dst rows still are); no known usage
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

// Actually copy the row(s): none past the aligned group of 16 SrcA rows that contains the first.
for (unsigned i = 0; i < NumRows; ++i) {
  if (((SrcRow + i) & ~15) != (SrcRow & ~15)) { continue; }
  for (unsigned Column = 0; Column < 16; ++Column) {
    if (LaneConfig[Column / 2].BLOCK_DEST_MOV.Bit[Column & 1]) { continue; }
    uint19_t SrcAVal;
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
      if (SrcAStyle == BF16) {
        // Treat DstVal as fp32 or tf32, truncate to bf16.
        SrcAVal = ShuffleBF16(DstVal >> 16);
      } else if (SrcAStyle == FP16) {
        // This is unlikely to be useful, unless software has deliberately
        // packed two fp16 values into 32 bits and written them to Dst32b.
        SrcAVal = ShuffleFP16(DstVal >> 16);
      } else if (!UseDst32bLo) {
        // Treat DstVal as fp32 or tf32, truncate to tf32.
        SrcAVal = ShuffleTF32(DstVal >> 13);
      } else {
        // This gives the 13 bits which are discarded by the fp32 -> tf32 conversion
        // in the above branch, but they're unlikely to be useful for anything other
        // than a subsequent MOVA2D with UseDst32bLo=true.
        SrcAVal = DstVal & 0x1fff;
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
      if (SrcAStyle == BF16) {
        // Treat DstVal as bf16.
        SrcAVal = ShuffleBF16(DstVal);
      } else if (SrcAStyle == FP16) {
        // Treat DstVal as fp16.
        // This branch also applies to "integer 8" data, as it is overlaid onto fp16.
        SrcAVal = ShuffleFP16(DstVal);
      } else {
        // DstVal isn't wide enough to contain fp32 or tf32 data.
        UndefinedBehavior();
      }
    }
    SrcA[MatrixUnit.SrcABank][SrcRow + i][Column] = SrcAVal;
  }
}

// Advance the RWCs.
ApplyAddrMod(AddrMod);
```

Supporting definitions:
```c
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

On Quasar, a `MOVD2A` right after an [`SFPSTORE`](SFPSTORE.md) of a `Dst` datum it reads, or while a store that an [`SFPLOADMACRO`](SFPLOADMACRO.md) scheduled has yet to write that datum (or wrote it within the two cycles before), can read the datum's old or new contents: the SrcA datum it makes is an `UnpredictableValue()`. So can one with one instruction other than a Vector Unit (SFPU) instruction between it and an `SFPSTORE` that the Vector Unit instruction before the store holds back ([`SFPSTORE`'s instruction scheduling](SFPSTORE.md#instruction-scheduling)). A [`STALLWAIT`](STALLWAIT.md#quasar) with block bit B6 and condition C18 before the move orders it after every such store.

The rest of this section describes Wormhole and Blackhole.

`MOVD2A` does not wait at the Wait Gate for `SrcA[MatrixUnit.SrcABank].AllowedClient == SrcClient::MatrixUnit`: it writes the bank that `MatrixUnit.SrcABank` selects even while the Unpackers own it, which is the bank unpacker 0 writes next. If unpacker 0 writes that bank (an [`UNPACR`](UNPACR_Regular.md), or an [`UNPACR_NOP`](UNPACR_NOP.md#clearing-srca-or-srcb) that clears it) before giving it to the Matrix Unit, and `MOVD2A` runs before the Matrix Unit has the bank, then which of the two writes survives depends on timing, and the result is `UndefinedBehavior`. This includes an unpacker instruction issued before `MOVD2A`, even from the same thread, as the Unpackers can finish it after `MOVD2A` writes. It also includes one issued after `MOVD2A` that writes that bank before the Matrix Unit has it: the race is the same in either order. It is the same whichever rows of the bank each of the two writes, and a bank that an `UNPACR` with `FlipSrc` gives is not the Matrix Unit's for this rule until an instruction has waited for it, as below. Only the waits below order the two: a `STALLWAIT` that waits for the Matrix Unit to finish (C7, or C4 on Blackhole) doesn't count for this rule. Software should first make sure the Matrix Unit has the bank: with [`STALLWAIT`](STALLWAIT.md) (block bit B6 and condition code C10, or C7 on Blackhole), with an earlier instruction from the same thread that waits for it (e.g. `MOVA2D` or `ELWADD`), or by having the thread that issued the unpacker's instructions wait for that unpacker to finish (`STALLWAIT` condition C1) before it signals this thread. The `STALLWAIT` needs no Matrix Unit drain (C7, or C4 on Blackhole) when an earlier instruction of the same thread that clears `SrcA`'s data valid (`ELWADD`, `MVMUL` or `SETRWC` with `CLR_A`) is still in the Matrix Unit: the condition waits for the bank that instruction moves `MatrixUnit.SrcABank` to. If the Unpackers give the bank without writing it ([`SETDVALID`](SETDVALID.md), or the [`UNPACR_NOP`](UNPACR_NOP.md#giving-a-bank-to-the-matrix-unit) that only gives it), what `MOVD2A` wrote is still there once the Matrix Unit has the bank.

If `MOVD2A` is used, then on the next cycle, the only instructions that the Matrix Unit (FPU) can accept are `MOVD2A` and `MOVB2A`. If a thread presents any other Matrix Unit (FPU) instruction, then hardware will automatically stall the thread for one cycle. On Blackhole, this restriction instead applies for the next two cycles, and the automatic stall is for up to two cycles.

On Blackhole with implied formats, software should set `DISABLE_IMPLIED_SRCA_FMT_Base` before a `MOVD2A` into a bank the Matrix Unit does not own.
