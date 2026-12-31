# `MOVA2D` (Move one row or eight rows from `SrcA` to `Dst`)

**Summary:** Move one row of datums from `SrcA` to `Dst`, or move an aligned block of eight rows of datums from `SrcA` to `Dst`. To bridge the gap between [`SrcA` data types](SrcASrcB.md#data-types) and [`Dst` data types](Dst.md#data-types), TF32 / BF16 in `SrcA` can be converted to FP32 in `Dst`, and any of BF16 / FP16 / Integer "8" in `SrcA` can be passed through unchanged to `Dst`. If used with care, software can also use a pair of `MOVA2D` instructions to lanewise combine two spans of 16-bit data in `SrcA` to form a single span of 32-bit data in `Dst`.

On Quasar, one, four or eight rows can be moved, and the move records its format in the `Dst` bank it writes.

**Backend execution unit:** [Matrix Unit (FPU)](MatrixUnit.md)

## Syntax

```c
TT_MOVA2D(/* bool */ UseDst32bLo,
          /* u6 */ SrcRow,
          /* u2 */ AddrMod,
         (/* bool */ Move8Rows) << 1,
          /* u10 */ DstRow)
```

On Quasar, the syntax is instead:

```c
TT_MOVA2D(/* bool */ UseDst32bLo,
          /* u6 */ SrcRow,
          /* u3 */ AddrMod,
          /* u2 */ Rows,
          /* u11 */ DstRow)
```

## Encoding

![](../../Diagrams/Out/Bits32_MOVA2D.svg)

On Blackhole, `AddrMod` is a `u3` rather than a `u2`, giving this encoding:

![](../../Diagrams/Out/Bits32_MOVA2D_BH.svg)

On Quasar, `DstRow` is bits 10 through 0, `Rows` bits 13 and 12, `AddrMod` bits 16 through 14, `SrcRow` bits 22 through 17 and `UseDst32bLo` bit 23. `Rows` is 0 for one row, 1 for four rows and 2 for eight rows. Bit 10 of `DstRow` selects nothing (with the low six bits of `SrcRow` plus `RWCs[CurrentThread].SrcA`, only the low six bits select a `SrcA` row).

## Functional model

This instruction will, if necessary, spend time waiting at the Wait Gate before being dispatched to the Matrix Unit (FPU):

```c
while (SrcA[MatrixUnit.SrcABank].AllowedClient != MatrixUnit) {
  wait;
}
```

On Quasar, it also waits for the data-valid condition of the `Dst` bank it writes, as the Matrix Unit's [`Dst`](Dst.md) client: `DstWait(Bank, ConfigState.MATH_DEST_DVALID_CTRL_wait_mask, ConfigState.MATH_DEST_DVALID_CTRL_wait_polarity)`, with `Bank` and `ConfigState` as in the Quasar model below.

Once dispatched to the Matrix Unit (FPU):
```c
if (TTArchitecture == Quasar) {
  if (Insn.Bit[11]) {
    UnsupportedFunctionality();
  }
  // Quasar has a single configuration state.
  auto& ConfigState = Config[0];

  // Determine the data formats.
  uint8_t SrcAFmt = ConfigState.ALU_FORMAT_SPEC_REG_SrcA_override ? ConfigState.ALU_FORMAT_SPEC_REG_SrcA_val : ConfigState.ALU_FORMAT_SPEC_REG0_SrcA;
  if (!ThreadConfig[CurrentThread].DISABLE_IMPLIED_SRCA_FMT_Base) {
    SrcAFmt = ImpliedSrcAFmt[MatrixUnit.SrcABank];
  }
  bool Fp32Enabled = ConfigState.ALU_ACC_CTRL_Fp32_enabled;
  bool INT8MathEnabled = ConfigState.ALU_ACC_CTRL_INT8_math_enabled;
  uint2_t FidelityPhase = RWCs[CurrentThread].FidelityPhase + ThreadConfig[CurrentThread].FIDELITY_BASE_Phase;
  if (ThreadConfig[CurrentThread].FP16A_FORCE_Enable) {
    UnsupportedFunctionality();
  }
  if (SrcAFmt in {6, 7, 12, 13}) {
    UndefinedBehavior(); // Not a Quasar format
  }
  if (!(SrcAFmt in {FP16, BF16, TF32, INT8, UINT8, INT16, MXFP4_2x_A, MXFP4_2x_B})
   || (FidelityPhase != 0 && SrcAFmt in {MXFP4_2x_A, MXFP4_2x_B})
   || ConfigState.SRC_ACCESS_CFG_math_view_srca_as_one_bank
   || Rows == 3) {
    UnsupportedFunctionality();
  }
  if (SrcAFmt in {MXFP4_2x_A, MXFP4_2x_B}) {
    // Each cell moves as one datum, its bits 18 through 0 (the upper half's sign dropped), laid out as FP16
    // for MXFP4_2x_A and BF16 for MXFP4_2x_B.
    NonContractualBehavior();
  }
  // The layout of a 16-bit Dst cell (see below): whether its shared bits take the exponent's top three
  // bits (Exp8) or the mantissa's low three (Man10), or the OR of both.
  bool Exp8 = INT8MathEnabled || !(SrcAFmt in {FP16, MXFP4_2x_A});
  bool Man10 = !INT8MathEnabled && (SrcAFmt in {FP16, MXFP4_2x_A, TF32, INT8, UINT8});

  // Determine the rows. The Dst wait and the format record are for the bank of a 32-bit access under
  // Fp32_enabled or INT8_math_enabled; the rows written are 32-bit rows under Fp32_enabled, for TF32 or
  // with UseDst32bLo.
  uint32_t NumRows = Rows == 0 ? 1 : Rows == 1 ? 4 : 8;
  bool Wait32b = Fp32Enabled || INT8MathEnabled;
  bool Wide = Fp32Enabled || SrcAFmt == TF32;
  if (ThreadConfig[CurrentThread].DEST_TARGET_REG_CFG_MATH_Offset >= 1024) {
    NonContractualBehavior(); // Past the end of Dst: the offset wraps
  }
  uint10_t Base = (DstRow & 0x3ff) + ThreadConfig[CurrentThread].DEST_TARGET_REG_CFG_MATH_Offset;
  Base += RWCs[CurrentThread].Dst + ConfigState.DEST_REGW_BASE_Base;
  uint10_t Row = Base ^ (Wait32b ? (DstClients[1].Bank << 8) : (DstClients[1].Bank << 9));
  uint10_t WRow = Base ^ (Wide ? (DstClients[1].Bank << 8) : (DstClients[1].Bank << 9));
  uint6_t SrcARow = (SrcRow + RWCs[CurrentThread].SrcA) & 0x3f;
  if (Wait32b && Row >= 512) {
    UndefinedBehavior(); // Not a Dst32b row
  }
  uint1_t Bank = Wait32b ? Row.Bit[8] : Row.Bit[9];
  if ((Wide ? WRow.Bit[8] : WRow.Bit[9]) != Bank) {
    UndefinedBehavior(); // The rows written leave the bank the move waits on
  }
  if ((Wide || UseDst32bLo) && WRow >= 512) {
    UndefinedBehavior(); // Not a Dst32b row
  }
  if ((Row & (NumRows - 1)) != 0 || (SrcARow & (NumRows - 1)) != 0) {
    UnsupportedFunctionality(); // Misaligned
  }

  // Copy the rows: SrcA row SrcARow + i to Dst row WRow + i, a zero-flagged datum as +0. A 32-bit row
  // gets the datum whole (a TF32 datum is then an exact FP32); a 16-bit row's cell gets the sign, the
  // mantissa's top seven bits, the exponent's low five bits and three shared bits. A TF32 move without
  // Fp32_enabled writes a 32-bit row all the same: its high half laid out as a 16-bit cell, and its
  // low half the mantissa's low three bits at the top. With UseDst32bLo only the low half of the 32-bit
  // row is written, and it gets the sign, the mantissa's top seven bits and the exponent.
  for (unsigned i = 0; i < NumRows; ++i) {
    for (unsigned Column = 0; Column < 16; ++Column) {
      uint19_t Val = SrcA[MatrixUnit.SrcABank][SrcARow + i][Column] & 0x7ffff;
      if (SrcA[MatrixUnit.SrcABank].ZeroFlag[SrcARow + i][Column] && !ConfigState.ALU_ACC_CTRL_Zero_Flag_disabled_src) {
        Val = 0;
      }
      uint1_t Sign = Val.Bit[18];
      uint10_t Man = Val.Bits[17:8];
      uint8_t Exp = Val.Bits[7:0];
      uint3_t Shared = (Exp8 ? Exp.Bits[7:5] : 0) | (Man10 ? Man.Bits[2:0] : 0);
      uint10_t HiRow = (Wide || UseDst32bLo) ? Adj32(WRow + i) : WRow + i;
      if (UseDst32bLo) {
        DstBits[Adj32Low(WRow + i)][Column] = (Sign << 15) | (Man.Bits[9:3] << 8) | Exp;
      } else if (Fp32Enabled) {
        DstBits[HiRow][Column] = (Sign << 15) | (Man.Bits[9:3] << 8) | Exp;
        DstBits[Adj32Low(WRow + i)][Column] = Man.Bits[2:0] << 13;
      } else if (Wide) {
        DstBits[HiRow][Column] = (Sign << 15) | (Man.Bits[9:3] << 8) | (Shared << 5) | Exp.Bits[4:0];
        DstBits[Adj32Low(WRow + i)][Column] = Man.Bits[2:0] << 13;
      } else {
        DstBits[HiRow][Column] = (Sign << 15) | (Man.Bits[9:3] << 8) | (Shared << 5) | Exp.Bits[4:0];
      }
      DstRowValid[HiRow] = true;
    }
  }

  // Record the format the bank now holds: FP32 under Fp32_enabled, else FP16, BF16, INT8 and UINT8
  // their own, any other format none (0xff).
  DstBanks[Bank].FormatRecord = Fp32Enabled ? FP32 : (SrcAFmt in {FP16, BF16, INT8, UINT8}) ? SrcAFmt : 0xff;

  // Advance the RWCs.
  ApplyAddrMod(AddrMod);
  return;
}
uint1_t StateID = ThreadConfig[CurrentThread].CFG_STATE_ID_StateID;
auto& ConfigState = Config[StateID];

// Determine the data formats.
uint4_t SrcAFmt = ConfigState.ALU_FORMAT_SPEC_REG_SrcA_override ? ConfigState.ALU_FORMAT_SPEC_REG_SrcA_val : ConfigState.ALU_FORMAT_SPEC_REG0_SrcA;
if ((TTArchitecture == Blackhole) && !ThreadConfig[CurrentThread].DISABLE_IMPLIED_SRCA_FMT_Base) {
  if (SrcA[MatrixUnit.SrcABank].AllowedClient == SrcClient::MatrixUnit) {
    SrcAFmt = ImpliedSrcAFmt[MatrixUnit.SrcABank];
  } else {
    // Only MOVDBGA2D, which skips the Wait Gate, reaches this.
    NonContractualBehavior();
    SrcAFmt = ThreadConfig[CurrentThread].SFPU_DEST_FMT_Base;
  }
}
bool Fp32Enabled = ConfigState.ALU_ACC_CTRL_Fp32_enabled;
bool INT8MathEnabled = ConfigState.ALU_ACC_CTRL_INT8_math_enabled;
if (ThreadConfig[CurrentThread].FP16A_FORCE_Enable) {
  NonContractualBehavior(); // No known usage
  // The move runs as if SrcAFmt were FP16 and neither Fp32_enabled nor INT8_math_enabled were set.
  SrcAFmt = FP16;
  Fp32Enabled = false;
  INT8MathEnabled = false;
}
if ((TTArchitecture == Blackhole) && Fp32Enabled) {
  // On Blackhole, MOV[DBG][A,B]2D pretend that SrcAFmt is TF32 whenever fp32 accumulation
  // is enabled, so that the move writes 32-bit Dst datums at 32-bit Dst addresses (matching
  // what the rest of Dst is using). Wormhole lacks this, so on Wormhole a move with fp32
  // accumulation enabled and SrcAFmt != TF32 writes a 16-bit datum at a 16-bit Dst address.
  SrcAFmt = TF32;
}
bool Use8bExponent;
if (Fp32Enabled || INT8MathEnabled) {
  // Note that ALU_ACC_CTRL_INT8_math_enabled does _not_ cause 32-bit Dst datums to be
  // written, even though integer "32" math elsewhere uses 32-bit Dst datums.
  Use8bExponent = true;
} else if (SrcAFmt in {FP32, TF32, BF16, BFP8, BFP4, BFP2, INT32, INT16}) {
  Use8bExponent = true;
} else {
  Use8bExponent = false;
}
bool UseDst32b = (SrcAFmt == TF32);
bool FlushDenormals = !ConfigState.ALU_ACC_CTRL_Zero_Flag_disabled_src;

if ((UseDst32b || UseDst32bLo) != (Fp32Enabled || INT8MathEnabled)) {
  if (UseDst32bLo && !UseDst32b) {
    // Data is written as below, but DstRowValid is updated at the wrong row (see below)
    NonContractualBehavior();
  } else {
    UndefinedBehavior(); // DstRowValid update addressing is incorrect in this case
  }
}
if (UseDst32b && UseDst32bLo) {
  if (TTArchitecture == Blackhole) {
    // HW erratum TEN-4245: the low 16 bits of each Dst32b datum also get Val16b (see below).
    NonContractualBehavior();
  } else {
    UndefinedBehavior(); // Wormhole behavior is unlikely to be useful
  }
}

// Determine the row range.
uint32_t NumRows;
DstRow += ThreadConfig[CurrentThread].DEST_TARGET_REG_CFG_MATH_Offset;
DstRow += RWCs[CurrentThread].Dst + ConfigState.DEST_REGW_BASE_Base;
SrcRow += RWCs[CurrentThread].SrcA;
bool DstRowBit2 = DstRow & 4; // Before DstRow is aligned down
if (Move8Rows) {
  NumRows = 8;
  DstRow &= 0x3f8;
  SrcRow &= 0x38;
} else {
  if ((TTArchitecture == Blackhole) && AddrMod.Bit[0]) {
    // On Blackhole, the low bit of AddrMod also selects a four-row mode: the move copies the aligned
    // group of four rows of SrcA to the aligned group of four rows of Dst (and AddrMod still advances
    // the RWCs). No known usage.
    NonContractualBehavior();
    NumRows = 4;
    DstRow &= 0x3fc;
    SrcRow &= 0x3c;
  } else {
    NumRows = 1;
    DstRow &= 0x3ff;
    SrcRow &= 0x3f;
  }
}
// Erratum (Wormhole and Blackhole): the one-row and four-row forms move SrcA rows 16 through 31 and
// 48 through 63 as zeros. The eight-row form is unaffected.
bool SrcAReadsZero = !Move8Rows && SrcRow.Bit[4];
if (SrcAReadsZero) {
  NonContractualBehavior();
}

// Actually copy the row(s).
for (unsigned i = 0; i < NumRows; ++i) {
  for (unsigned Column = 0; Column < 16; ++Column) {
    if (LaneConfig[Column / 2].BLOCK_DEST_MOV.Bit[Column & 1]) { continue; }
    uint19_t SrcAVal = SrcAReadsZero ? 0 : SrcA[MatrixUnit.SrcABank][SrcRow + i][Column];
    if (FlushDenormals && (SrcAVal & 0xff) == 0) { SrcAVal = 0; }
    SrcAVal = TruncateSrc(SrcAVal, SrcAFmt);
    uint16_t Val16b = Use8bExponent ? RemoveLowMantissa(SrcAVal) : RemoveHighExponent(SrcAVal);
    if (UseDst32b) {
      uint16_t LowMantissa = SrcAVal.Bits[10:8] << 13; // The bits removed by RemoveLowMantissa.
      if (UseDst32bLo) {
        LowMantissa |= Val16b; // HW erratum TEN-4245 (see above)
      }
      // Dst holds TF32 as Sign,HiMan(7b),Exp(8b),LoMan(3b),Zeros(13b)
      // This is compatible with Dst FP32, where Zeros extends LoMan.
      Dst32b[DstRow + i][Column] = (uint32_t(Val16b) << 16) | LowMantissa;
    } else if (UseDst32bLo) {
      // This is unlikely to be useful, unless software is deliberately
      // packing two bf16 or fp16 values into 32 bits and storing them in Dst32b.
      // To store a pair of 16b values, first use MOVA2D with SrcAFmt=TF32 to
      // store the high 16b, then use MOVA2D with SrcAFmt!=TF32 and
      // UseDst32bLo=true to store the low 16b. If the first MOVA2D uses any other
      // SrcAFmt, then a mixture of Dst16b and Dst32b accesses will occur, which
      // can be made to work, but software needs to really know what it is doing.
      Dst32b[DstRow + i][Column] = (Dst32b[DstRow + i][Column] & 0xffff0000) | Val16b;
    } else {
      // Dst holds BF16 as Sign,Man(7b),Exp(8b)
      // Dst holds FP16 as Sign,Man(10b),Exp(5b)
      Dst16b[DstRow + i][Column] = Val16b;
    }
  }
}

// Mark rows of Dst as valid. The width of the valid bits follows the configuration, whatever
// width the move writes (see below), and columns that BLOCK_DEST_MOV skips make no difference.
bool ValidIs32b = Fp32Enabled || INT8MathEnabled;
if (Move8Rows) {
  for (unsigned i = 0; i < 4; ++i) {
    if (DstRowBit2 && !DstRowValid[ValidIs32b ? Adj32NoSwizzle(DstRow + i) : Adj16(DstRow + i)]) {
      NonContractualBehavior(); // See below
    }
  }
}
for (unsigned i = 0; i < NumRows; ++i) {
  if (!Move8Rows || i >= 4 || !DstRowBit2) {
    DstRowValid[ValidIs32b ? Adj32NoSwizzle(DstRow + i) : Adj16(DstRow + i)] = true;
  }
}

// Advance the RWCs.
ApplyAddrMod(AddrMod);
```

Where the rows the model marks as valid differ from the rows written, this is `NonContractualBehavior`:
* An eight-row `MOVA2D` with bit 2 of `DstRow` set leaves rows 0 through 3 of its block unmarked (where they were not already valid); software should keep bit 2 of `DstRow` clear for eight-row moves.
* A `MOVA2D` with `UseDst32bLo` set while neither `ALU_ACC_CTRL_Fp32_enabled` nor `ALU_ACC_CTRL_INT8_math_enabled` is set marks `Dst16b` valid bits. To write the low halves of `Dst32b` rows, software should set `ALU_ACC_CTRL_INT8_math_enabled`; on Wormhole `ALU_ACC_CTRL_Fp32_enabled` also works, but on Blackhole it makes the move a TF32 move, which with `UseDst32bLo` gets erratum TEN-4245.

On Blackhole, the data writes of that last kind of move are also clocked like a `Dst16b` access to `Row`: while the clock gaters of `Dst` are enabled (as they are from reset; see [`RISCV_DEBUG_REG_DEST_CG_CTRL`](../ClockGating.md#riscv_debug_reg_dest_cg_ctrl)), the move clocks the quarter of `Dst` that a `Dst16b` access to `Row` would write, so with `DEST_ACCESS_CFG` at zero its writes to `Dst32b` rows 128 and above are lost, unless that part of `Dst` happens to be clocked by another write at the time. This is `NonContractualBehavior` too.

## Instruction scheduling

On Quasar, a `MOVA2D` right after an [`SFPSTORE`](SFPSTORE.md) of a `Dst` datum it writes, which the store holds back, or in the cycle right after an [`SFPLOADMACRO`](SFPLOADMACRO.md) whose scheduled store writes that datum, can leave either value: the datum is an `UnpredictableValue()`.

The rest of this section describes Wormhole and Blackhole.

A later Matrix Unit (FPU) instruction from the thread that reads the rows `MOVA2D` wrote reads what it wrote, however soon after it the instruction comes. If the thread presents one of the following instructions in the next three cycles (wherever in `Dst` it accesses), hardware automatically stalls the thread for an appropriate number of cycles: `MOVD2A`, `MOVD2B`, `ELWMUL`, `MVMUL`, `DOTPV`, `GMPOOL`, `GAPOOL`, `MFCONV3S1`, `CONV3S1`, `MPOOL3S1`, `APOOL3S1`, `CONV3S2`, `MPOOL3S2` and `APOOL3S2`. `ELWADD` and `ELWSUB` with `AddDst`, which do not stall, read the new contents too.

[`PACR`](PACR.md) and [`SFPLOAD`](SFPLOAD.md) are not in this list. A `PACR` right behind the `MOVA2D` still packs the rows it wrote when the Matrix Unit (FPU) has no earlier arithmetic instruction from the thread in progress (on Blackhole, [`Dst`](Dst.md#blackhole) tracks which client uses each half). But if the Matrix Unit is still working on earlier arithmetic instructions from the thread (`ELWADD`, `ELWSUB`, `ELWMUL`, `MVMUL`, `DOTPV`, `GAPOOL` or `GMPOOL`; a `ZEROACC` or another move in front of it doesn't delay it) when the thread issues `MOVA2D`, its write to `Dst` can happen later than three cycles after the thread issues it, so a `PACR` issued after the `MOVA2D` can read the old contents of the rows it writes, and that `PACR`'s output is then `UnpredictableValue` (e.g. on Blackhole, two `ELWMUL`s into the other half of `Dst`, a `MOVB2D` of row 0, then right behind it a `PACR` of rows 0 through 3: the `PACR` packed row 0's old contents; on Wormhole, an `MVMUL` or one to eight `ELWMUL`s, then a `MOVB2D` of row 0 and a `PACR` of it with up to two `NOP`s between, all from the replay buffer, did the same; `MOVA2D` waits for the Matrix Unit in the same way). Software can use [`STALLWAIT`](STALLWAIT.md) (with condition code C7 on Wormhole or C4 on Blackhole, and block bit B2 for `PACR` or B8 for `SFPLOAD`) to wait for it; see [`Dst`](Dst.md#instruction-scheduling) and [`SFPLOAD`](SFPLOAD.md#instruction-scheduling).
