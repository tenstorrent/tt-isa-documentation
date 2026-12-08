# `MOVB2D` (Move rows from `SrcB` to `Dst`, with optional broadcasting)

**Summary:** Move one row of datums from `SrcB` to `Dst`, or move an aligned block of four rows of datums from `SrcB` to `Dst`, or broadcast one row of `SrcB` to an aligned block of eight rows of `Dst`. Furthermore, within each row, there can optionally be broadcasting of column 0 to all columns. To bridge the gap between [`SrcB` data types](SrcASrcB.md#data-types) and [`Dst` data types](Dst.md#data-types), TF32 / BF16 in `SrcB` can be converted to FP32 in `Dst`, and any of BF16 / FP16 / Integer "8" in `SrcB` can be passed through unchanged to `Dst`. If used with care, software can also use a pair of `MOVB2D` instructions to lanewise combine two spans of 16-bit data in `SrcB` to form a single span of 32-bit data in `Dst`.

**Backend execution unit:** [Matrix Unit (FPU)](MatrixUnit.md)

## Syntax

```c
TT_MOVB2D(/* bool */ UseDst32bLo,
          /* u6 */ SrcRow,
          /* u2 */ AddrMod,
        ((/* bool */ Move4Rows) << 2) +
        ((/* bool */ Broadcast1RowTo8) << 1) +
          /* bool */ BroadcastCol0,
          /* u10 */ DstRow)
```

## Encoding

![](../../../Diagrams/Out/Bits32_MOVB2D.svg)

On Blackhole, `AddrMod` is a `u3` rather than a `u2`, and the three modifier bits below it are one bit lower, giving this encoding:

![](../../../Diagrams/Out/Bits32_MOVB2D_BH.svg)

## Functional model

This instruction will, if necessary, spend time waiting at the Wait Gate before being dispatched to the Matrix Unit (FPU):

```c
while (SrcB[MatrixUnit.SrcBBank].AllowedClient != MatrixUnit) {
  wait;
}
```

Once dispatched to the Matrix Unit (FPU):
```c
uint1_t StateID = ThreadConfig[CurrentThread].CFG_STATE_ID_StateID;
auto& ConfigState = Config[StateID];

// Determine the data formats.
// This is not a documentation typo; SrcAFmt really is used.
uint4_t SrcAFmt = ConfigState.ALU_FORMAT_SPEC_REG_SrcA_override ? ConfigState.ALU_FORMAT_SPEC_REG_SrcA_val : ConfigState.ALU_FORMAT_SPEC_REG0_SrcA;
uint4_t SrcBFmt = ConfigState.ALU_FORMAT_SPEC_REG_SrcB_override ? ConfigState.ALU_FORMAT_SPEC_REG_SrcB_val : ConfigState.ALU_FORMAT_SPEC_REG1_SrcB;
if ((TTArchitecture == Blackhole) && !ThreadConfig[CurrentThread].DISABLE_IMPLIED_SRCA_FMT_Base) {
  SrcAFmt = ImpliedSrcBFmt[MatrixUnit.SrcBBank];
}
if ((TTArchitecture == Blackhole) && !ThreadConfig[CurrentThread].DISABLE_IMPLIED_SRCB_FMT_Base) {
  SrcBFmt = ImpliedSrcBFmt[MatrixUnit.SrcBBank];
}
bool Use8bExponent;
bool UseDst32b;
if (ThreadConfig[CurrentThread].FP16A_FORCE_Enable) {
  UnsupportedFunctionality(); // No known usage, confidence in specification below is weak
  if (TTArchitecture == Wormhole) {
    SrcBFmt = FP16;
  }
  Use8bExponent = false;
  UseDst32b = false;
} else {
  if ((TTArchitecture == Blackhole) && ConfigState.ALU_ACC_CTRL_Fp32_enabled) {
    // On Blackhole, MOV[DBG][A,B]2D pretend that SrcAFmt is TF32 whenever fp32 accumulation
    // is enabled, so that the move writes 32-bit Dst datums at 32-bit Dst addresses (matching
    // what the rest of Dst is using). Wormhole lacks this, so on Wormhole a move with fp32
    // accumulation enabled and SrcAFmt != TF32 writes a 16-bit datum at a 16-bit Dst address.
    SrcAFmt = TF32;
  }
  if (ConfigState.ALU_ACC_CTRL_Fp32_enabled || ConfigState.ALU_ACC_CTRL_INT8_math_enabled) {
    // Note that ALU_ACC_CTRL_INT8_math_enabled does _not_ cause 32-bit Dst datums to be
    // written, even though integer "32" math elsewhere uses 32-bit Dst datums.
    Use8bExponent = true;
  } else if (SrcAFmt in {FP32, TF32, BF16, BFP8, BFP4, BFP2, INT32, INT16}) {
    Use8bExponent = true;
  } else {
    Use8bExponent = false;
  }
  UseDst32b = (SrcAFmt == TF32);
}
bool FlushDenormals = !ConfigState.ALU_ACC_CTRL_Zero_Flag_disabled_src;

if ((UseDst32b || UseDst32bLo) != (ConfigState.ALU_ACC_CTRL_Fp32_enabled ||
                                   ConfigState.ALU_ACC_CTRL_INT8_math_enabled)) {
  if (UseDst32bLo && !UseDst32b) {
    // Data is written as below, but DstRowValid is updated at the wrong row (see below)
    NonContractualBehavior();
  } else {
    UndefinedBehavior(); // DstRowValid update addressing is incorrect in this case
  }
}

// Determine the row range.
unsigned NumRows;
DstRow += ThreadConfig[CurrentThread].DEST_TARGET_REG_CFG_MATH_Offset;
DstRow += RWCs[CurrentThread].Dst + ConfigState.DEST_REGW_BASE_Base;
SrcRow += RWCs[CurrentThread].SrcB;
bool DstRowBit2 = DstRow & 4; // Before DstRow is aligned down
if (Broadcast1RowTo8) {
  NumRows = 8;
  DstRow &= 0x3f8;
  SrcRow &= 0x3f;
} else if (Move4Rows) {
  NumRows = 4;
  DstRow &= 0x3fc;
  SrcRow &= 0x3c;
} else {
  NumRows = 1;
  DstRow &= 0x3ff;
  SrcRow &= 0x3f;
}

// Actually copy the row(s).
uint10_t FirstDstRow = DstRow;
bool OneRow = NumRows == 1;
for (; NumRows; --NumRows, ++DstRow, SrcRow += !Broadcast1RowTo8) {
  for (unsigned Column = 0; Column < 16; ++Column) {
    if (LaneConfig[Column / 2].BLOCK_DEST_MOV.Bit[Column & 1]) continue;
    uint19_t SrcBVal = SrcB[MatrixUnit.SrcBBank][SrcRow][BroadcastCol0 ? 0 : Column];
    if (FlushDenormals && !(SrcBVal & 0xff)) SrcBVal = 0;
    SrcBVal = TruncateSrc(SrcBVal, SrcBFmt);
    uint16_t Val16b = Use8bExponent ? RemoveLowMantissa(SrcBVal) : RemoveHighExponent(SrcBVal);
    if (UseDst32b) {
      uint16_t LowMantissa = ((SrcBVal >> 8) & 7) << 13; // The bits removed by RemoveLowMantissa.
      if (UseDst32bLo) {
        if (TTArchitecture == Blackhole) {
          // HW erratum TEN-4245: the low 16 bits also get Val16b (see below).
          NonContractualBehavior();
          LowMantissa |= Val16b;
        } else {
          UndefinedBehavior(); // Wormhole behavior is unlikely to be useful
        }
      }
      // Dst holds TF32 as Sign,HiMan(7b),Exp(8b),LoMan(3b),Zeros(13b)
      // This is compatible with Dst FP32, where Zeros extends LoMan.
      Dst32b[DstRow][Column] = (uint32_t(Val16b) << 16) | LowMantissa;
    } else if (UseDst32bLo) {
      // This is unlikely to be useful, unless software is deliberately
      // packing two bf16 or fp16 values into 32 bits and storing them in Dst32b.
      // To store a pair of 16b values, first use MOVB2D with SrcAFmt=TF32 to
      // store the high 16b, then use MOVB2D with SrcAFmt!=TF32 and
      // UseDst32bLo=true to store the low 16b. If the first MOVB2D uses any other
      // SrcAFmt, then a mixture of Dst16b and Dst32b accesses will occur, which
      // can be made to work, but software needs to really know what it is doing.
      Dst32b[DstRow][Column] = (Dst32b[DstRow][Column] & 0xffff0000) | Val16b;
    } else {
      // Dst holds BF16 as Sign,Man(7b),Exp(8b)
      // Dst holds FP16 as Sign,Man(10b),Exp(5b)
      Dst16b[DstRow][Column] = Val16b;
    }
  }
}

// Mark rows of Dst as valid. The width of the valid bits follows the configuration, whatever
// width the move writes (see below), and columns that BLOCK_DEST_MOV skips make no difference.
// A four-row or eight-row move marks rows of the aligned block of eight rows containing DstRow,
// whichever of them it writes.
bool ValidIs32b = ConfigState.ALU_ACC_CTRL_Fp32_enabled || ConfigState.ALU_ACC_CTRL_INT8_math_enabled;
if (OneRow) {
  DstRowValid[ValidIs32b ? Adj32(FirstDstRow) : FirstDstRow] = true;
} else {
  uint10_t Block = FirstDstRow & 0x3f8;
  for (unsigned i = DstRowBit2 ? 4 : 0; i < 8; ++i) {
    DstRowValid[ValidIs32b ? Adj32(Block + i) : Block + i] = true;
  }
}

// Advance the RWCs.
ApplyAddrMod(AddrMod);
```

As the model shows, a four-row `MOVB2D` with bit 2 of `DstRow` clear also marks the four rows after the ones it writes as defined (they then read as whatever they hold rather than as undefined), and an eight-row `MOVB2D` with bit 2 set leaves `DstRowValid` of rows 0 through 3 unchanged. This is `NonContractualBehavior`: software should not read rows a four-row `MOVB2D` marked this way before writing them, and should keep bit 2 of `DstRow` clear for eight-row moves.

On Blackhole, `DstRowValid` is indexed as described in [`Dst.md` in the Blackhole tree](../../../BlackholeA0/TensixTile/TensixCoprocessor/Dst.md): the valid bit of `Row` is `DstRowValid[ValidIs32b ? Adj32NoSwizzle(Row) : Adj16(Row)]`.

On Blackhole, a `MOVB2D` with `UseDst32bLo` set while neither `ALU_ACC_CTRL_Fp32_enabled` nor `ALU_ACC_CTRL_INT8_math_enabled` is set, and `UseDst32b` is `false`, writes the low 16 bits of each `Dst32b` row as the functional model shows, but the `DstRowValid` bit it sets for each row is the one for a `Dst16b` access to that row, `DstRowValid[Adj16(Row)]`, rather than `DstRowValid[Adj32NoSwizzle(Row)]` (both as described in [`Dst.md` in the Blackhole tree](../../../BlackholeA0/TensixTile/TensixCoprocessor/Dst.md)). So the `Dst32b` row keeps its old valid bit, and the valid bit of some other row is set instead. Its data writes are also clocked like a `Dst16b` access to `Row`: while the clock gaters of `Dst` are enabled (as they are from reset; see [`RISCV_DEBUG_REG_DEST_CG_CTRL`](../../../BlackholeA0/TensixTile/ClockGating.md#riscv_debug_reg_dest_cg_ctrl)), the move clocks the quarter of `Dst` that a `Dst16b` access to `Row` would write, so with `DEST_ACCESS_CFG` at zero its writes to `Dst32b` rows 128 and above are lost, unless that part of `Dst` happens to be clocked by another write at the time. This is `NonContractualBehavior`; to write the low halves of `Dst32b` rows, software should set `ALU_ACC_CTRL_INT8_math_enabled` (which, unlike `ALU_ACC_CTRL_Fp32_enabled`, does not turn the move into a TF32 move).

On Blackhole, a `MOVB2D` with `UseDst32bLo` set that moves by TF32 (`UseDst32b` is `true`, as it always is while `ALU_ACC_CTRL_Fp32_enabled` is set) writes the whole `Dst32b` datum, as the same move without `UseDst32bLo` would, except that its low 16 bits are the OR of the bits that move would write there and `Val16b` (HW erratum TEN-4245); it sets the same `DstRowValid` bits as that move. So the high 16 bits get `Val16b` too, and a datum whose low mantissa bits are not all zero gets them ORed into the top of `Val16b` in the low half. This is `NonContractualBehavior`; to write only the low halves of `Dst32b` rows, software should set `ALU_ACC_CTRL_INT8_math_enabled` in place of `ALU_ACC_CTRL_Fp32_enabled` (see above).

On Wormhole likewise, a `MOVB2D` with `UseDst32bLo` set while neither `ALU_ACC_CTRL_Fp32_enabled` nor `ALU_ACC_CTRL_INT8_math_enabled` is set, and `UseDst32b` is `false`, writes the low 16 bits of each `Dst32b` row as the functional model shows, but sets the `DstRowValid` bits that the same move writing `Dst16b` rows would set (`DstRowValid[Row]`, rather than `DstRowValid[Adj32(Row)]`; see [`Dst`](Dst.md)). So the `Dst32b` rows keep their old valid bits, and the valid bits of other rows are set instead. This is `NonContractualBehavior`; to write the low halves of `Dst32b` rows on Wormhole, software should set `ALU_ACC_CTRL_Fp32_enabled` or `ALU_ACC_CTRL_INT8_math_enabled`.

## Instruction scheduling

If `MOVB2D` is used, then for the next three cycles, software should avoid reading from the region of `Dst` which was written to. To partially enforce this, if a thread presents an instruction from the following list (regardless of where in `Dst` it might access), hardware will automatically stall the thread for an appropriate number of cycles: `MOVD2A`, `MOVD2B`, `ELWMUL`, `MVMUL`, `DOTPV`, `GMPOOL`, `GAPOOL`, `MFCONV3S1`, `CONV3S1`, `MPOOL3S1`, `APOOL3S1`, `CONV3S2`, `MPOOL3S2`, `APOOL3S2`.

[`PACR`](PACR.md) and [`SFPLOAD`](SFPLOAD.md) are not in this list, and if the Matrix Unit (FPU) is still working on earlier instructions from the thread when the thread issues `MOVB2D`, its write to `Dst` can happen later than three cycles after the thread issues it. Software can use [`STALLWAIT`](STALLWAIT.md) (with condition code C7, and block bit B2 for `PACR` or B8 for `SFPLOAD`) to wait for it; see [`Dst`](Dst.md#instruction-scheduling) and [`SFPLOAD`](SFPLOAD.md#instruction-scheduling).
