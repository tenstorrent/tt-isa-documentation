# `ELWADD` (`Dst = SrcA + SrcB` or `Dst += SrcA + SrcB`)

**Summary:** An aligned 8x16 block of `SrcA` is added element-wise to an aligned 8x16 block of `SrcB`, and the result either assigned to an aligned 8x16 block of `Dst` or added element-wise to an aligned 8x16 block of `Dst`. Broadcasting is supported on the `SrcB` operand; any 1x16 row can be broadcasted up to 8x16 and/or column 0 can be broadcasted to all columns.

The supported data type combinations are:

|[`Dst` data type](Dst.md#data-types)|= or +=|[`SrcA` data type](SrcASrcB.md#data-types)|+|[`SrcB` data type](SrcASrcB.md#data-types)|
|---|---|---|---|---|
|8x16 matrix of either FP32 or BF16|= or +=|8x16 matrix of either TF32 or BF16|+|8x16 matrix of either TF32 or BF16|
|8x16 matrix of either FP32 or FP16|= or +=|8x16 matrix of FP16|+|8x16 matrix of FP16|
|8x16 matrix of integer "32"|= or +=|8x16 matrix of integer "8"|+|8x16 matrix of integer "8"|

When `Dst += SrcA + SrcB` is performed for integers, the computation is really `Dst = Saturate(Dst + SrcA + SrcB)`, where `Saturate` clamps at ±(2<sup>31</sup>-1).

**Backend execution unit:** [Matrix Unit (FPU)](MatrixUnit.md)

Quasar also has [`ELWADDDI`](#elwadddi), which is `ELWADD` with the `SrcA`, `SrcB` and `Dst` row offsets in the instruction.

## Syntax

```c
TT_ELWADD(((/* bool */ FlipSrcB) << 1) +
            /* bool */ FlipSrcA,
            /* bool */ AddDst,
          ((/* bool */ BroadcastSrcBRow) << 1) +
            /* bool */ BroadcastSrcBCol0,
            /* u2 */ AddrMod,
            /* u10 */ DstRow)
```

On Quasar, the syntax is instead:

```c
TT_ELWADD(((/* bool */ FlipSrcB) << 1) +
            /* bool */ FlipSrcA,
            /* bool */ AddDst,
          ((/* bool */ BroadcastSrcBRow) << 1) +
            /* bool */ BroadcastSrcBCol0,
            /* u3 */ AddrMod,
            /* u11 */ DstRow)
```

## Encoding

![](../../Diagrams/Out/Bits32_ELWADD.svg)

On Blackhole, `AddrMod` is a `u3` rather than a `u2`, giving this encoding:

![](../../Diagrams/Out/Bits32_ELWADD_BH.svg)

On Quasar, `DstRow` is bits 10 through 0, `AddrMod` bits 16 through 14, `BroadcastSrcBCol0` bit 19, `BroadcastSrcBRow` bit 20, `AddDst` bit 21, `FlipSrcA` bit 22 and `FlipSrcB` bit 23. Bits 13 and 12 are reserved; setting either is `UnsupportedFunctionality`.

## Functional model

This instruction will, if necessary, spend time waiting at the Wait Gate before being dispatched to the Matrix Unit (FPU):

```c
while (SrcA[MatrixUnit.SrcABank].AllowedClient != MatrixUnit
    || SrcB[MatrixUnit.SrcBBank].AllowedClient != MatrixUnit) {
  wait;
}
```

On Quasar, it also waits for the data-valid condition of the `Dst` bank it writes, as the Matrix Unit's [`Dst`](Dst.md) client: `DstWait(Bank, ConfigState.MATH_DEST_DVALID_CTRL_wait_mask, ConfigState.MATH_DEST_DVALID_CTRL_wait_polarity)`, with `Bank` and `ConfigState` as in its [Quasar model](#quasar). As the first Matrix Unit instruction to read its `SrcB` bank after an unpack gives the bank over, it can read some of that unpack's datums with their old exponents; see the [hardware bug](SrcASrcB.md#hardware-bug-the-first-srcb-read-after-an-unpack-on-quasar).

Once dispatched to the Matrix Unit (FPU):
```c
if (TTArchitecture == Quasar) {
  QuasarElementwise(/* Mul */ false, /* Sub */ false, FlipSrcA, FlipSrcB, AddDst, BroadcastSrcBRow,
                    BroadcastSrcBCol0, AddrMod, DstRow, 0, 0, false);
  return;
}
uint1_t StateID = ThreadConfig[CurrentThread].CFG_STATE_ID_StateID;
auto& ConfigState = Config[StateID];

// Determine the data formats.
uint4_t SrcAStyle;
bool UseDst32b;
uint4_t SrcAFmt = ConfigState.ALU_FORMAT_SPEC_REG_SrcA_override ? ConfigState.ALU_FORMAT_SPEC_REG_SrcA_val : ConfigState.ALU_FORMAT_SPEC_REG0_SrcA;
uint4_t SrcBFmt = ConfigState.ALU_FORMAT_SPEC_REG_SrcB_override ? ConfigState.ALU_FORMAT_SPEC_REG_SrcB_val : ConfigState.ALU_FORMAT_SPEC_REG1_SrcB; // Read only by TruncateSrc, which only Wormhole applies
if ((TTArchitecture == Blackhole) && !ThreadConfig[CurrentThread].DISABLE_IMPLIED_SRCA_FMT_Base) {
  SrcAFmt = ImpliedSrcAFmt[MatrixUnit.SrcABank];
}
bool Fp32Enabled = ConfigState.ALU_ACC_CTRL_Fp32_enabled;
bool INT8MathEnabled = ConfigState.ALU_ACC_CTRL_INT8_math_enabled;
if (ThreadConfig[CurrentThread].FP16A_FORCE_Enable) {
  NonContractualBehavior(); // No known usage
  // The instruction runs as if SrcAFmt and SrcBFmt were FP16 and neither Fp32_enabled nor INT8_math_enabled were set.
  SrcAFmt = FP16;
  SrcBFmt = FP16;
  Fp32Enabled = false;
  INT8MathEnabled = false;
}
if (INT8MathEnabled) {
  SrcAStyle = INT8;
  UseDst32b = true;
} else {
  if (SrcAFmt in {FP32, BF16, BFP8, BFP4, BFP2, INT32, INT16}) {
    SrcAStyle = BF16;
  } else if (SrcAFmt in {FP16, FP8, BFP8a, BFP4a, BFP2a, INT8}) {
    SrcAStyle = FP16;
  } else if (SrcAFmt == TF32) {
    SrcAStyle = TF32;
  } else {
    UnsupportedFunctionality(); // SrcAFmt is not a data format
  }
  UseDst32b = Fp32Enabled;
}
bool FlushDenormals = !ConfigState.ALU_ACC_CTRL_Zero_Flag_disabled_src;
if (!FlushDenormals) {
  NonContractualBehavior(); // Asymmetric "keep SrcB denormals" mode, which cannot represent 0.0
  // No SrcB datum is then zero: one whose exponent field is 0 takes part as a nonzero datum (see
  // MatrixUnitArithmetic.md). SrcA datums whose exponent field is 0 are still zero.
}

// Determine the row range.
uint6_t SrcARow = RWCs[CurrentThread].SrcA & 0x38;
uint6_t SrcBRow = RWCs[CurrentThread].SrcB & (BroadcastSrcBRow ? 0x3f : 0x38);
DstRow += ThreadConfig[CurrentThread].DEST_TARGET_REG_CFG_MATH_Offset;
DstRow += RWCs[CurrentThread].Dst + ConfigState.DEST_REGW_BASE_Base;
bool DstRowBit2 = DstRow & 4; // Before DstRow is aligned down
DstRow &= 0x3f8;

// Determine the fidelity phase.
uint2_t FidelityPhase = RWCs[CurrentThread].FidelityPhase;
FidelityPhase += ThreadConfig[CurrentThread].FIDELITY_BASE_Phase;
FidelityPhase &= 3;
if (FidelityPhase) {
  UnsupportedFunctionality(); // ELWADD/SUB should not be used with FidelityPhase
}

// Perform the element-wise computation. Note that, unusually, these writes do not themselves
// update DstRowValid; that is done as a separate step below.
for (unsigned i = 0; i < 8; ++i) {
  for (unsigned j = 0; j < 16; ++j) {
    uint19_t SrcAVal = TruncateSrc(SrcA[MatrixUnit.SrcABank][SrcARow + i][j], SrcAFmt);
    uint19_t SrcBVal = TruncateSrc(SrcB[MatrixUnit.SrcBBank][SrcBRow + (BroadcastSrcBRow ? 0 : i)][BroadcastSrcBCol0 ? 0 : j], SrcBFmt);
    if (SrcAStyle == INT8) {
      int32_t SrcAValInt = ReadSrcInt8(SrcAVal, true);
      int32_t SrcBValInt = ReadSrcInt8(SrcBVal, FlushDenormals);
      int32_t Result = SrcAValInt + SrcBValInt;
      // Dst is INT32.
      if (AddDst) { Result = SaturateAddInt32(Result, DstDecodeInt32(Dst32b[DstRow + i][j])); }
      Dst32b[DstRow + i][j] = DstEncodeInt32(Result);
    } else {
      float SrcAValFP, SrcBValFP;
      switch (SrcAStyle) {
      case BF16: SrcAValFP = SrcDecodeBF16(SrcAVal); SrcBValFP = SrcDecodeBF16(SrcBVal); break;
      case FP16: SrcAValFP = SrcDecodeFP16(SrcAVal); SrcBValFP = SrcDecodeFP16(SrcBVal); break;
      case TF32: SrcAValFP = SrcDecodeTF32(SrcAVal); SrcBValFP = SrcDecodeTF32(SrcBVal); break;
      }
      float Result = SrcAValFP + SrcBValFP;
      if (UseDst32b) {
        // Dst is FP32, regardless of SrcAStyle.
        if (AddDst) { Result += ReadDstFP32(Dst32b[DstRow + i][j]); }
        Dst32b[DstRow + i][j] = WriteDstFP32(Result);
      } else if (SrcAStyle == FP16) {
        // Dst is FP16, just like SrcAStyle.
        if (AddDst) { Result += ReadDstFP16(Dst16b[DstRow + i][j]); }
        Dst16b[DstRow + i][j] = WriteDstFP16(Result);
      } else {
        // Dst is BF16 (SrcAStyle is either BF16 or TF32).
        if (AddDst) { Result += ReadDstBF16(Dst16b[DstRow + i][j]); }
        Dst16b[DstRow + i][j] = WriteDstBF16(Result);
      }
    }
  }
}

// Mark rows of Dst as valid: the rows written above, less rows 0 through 3 if bit 2 of DstRow
// was set (see below).
for (unsigned i = DstRowBit2 ? 4 : 0; i < 8; ++i) {
  DstRowValid[UseDst32b ? Adj32NoSwizzle(DstRow + i) : Adj16(DstRow + i)] = true;
}

// Possibly flip source banks.
if (FlipSrcA) {
  if (!ThreadConfig[CurrentThread].CLR_DVALID_SrcA_Disable) {
    SrcA[MatrixUnit.SrcABank].AllowedClient = SrcClient::Unpackers;
  }
  MatrixUnit.SrcABank ^= 1;
}
if (FlipSrcB) {
  if (!ThreadConfig[CurrentThread].CLR_DVALID_SrcB_Disable) {
    SrcB[MatrixUnit.SrcBBank].AllowedClient = SrcClient::Unpackers;
  }
  MatrixUnit.SrcBBank ^= 1;
}

// Advance the RWCs.
ApplyAddrMod(AddrMod);
```

For floating-point computation, the functional model should be taken as a rough guide rather than an exact description: operations might be performed in a different order to that shown, various operations might be fused together, and precision could be either lower or higher than what is shown. Denormals will be flushed to zero, and handling of NaN/infinity does _not_ conform to IEEE754. The exact arithmetic is given in [Matrix Unit floating-point arithmetic](MatrixUnitArithmetic.md).

If bit 2 of `DstRow` is set before it is aligned down to a multiple of 8, rows 0 through 3 of the aligned 8x16 block of `Dst` are read (when `AddDst` is set) as whatever they contain even when `DstRowValid` marks them as undefined (rather than as zero). This, and the model's leaving their `DstRowValid` bits as they were, is `NonContractualBehavior`: software should keep bit 2 of `DstRow` clear.

## ELWADDDI

`ELWADDDI` is `ELWADD` with the instruction's own row offsets: `SrcAAddr`, `SrcBAddr` and `DstRow` are each in units of four rows, and are added to the `SrcA`, `SrcB` and `Dst` rows that `ELWADD` would use (where `ELWADD` adds only its `DstRow`). Wormhole and Blackhole do not have this instruction.

### Syntax

```c
TT_ELWADDDI(((/* bool */ FlipSrcB) << 1) +
           /* bool */ FlipSrcA,
         ((/* bool */ AddDst) << 2) +
         ((/* bool */ BroadcastSrcBRow) << 1) +
           /* bool */ BroadcastSrcBCol0,
           /* u4 */ SrcBAddr,
           /* u4 */ SrcAAddr,
           /* u3 */ AddrMod,
           /* u8 */ DstRow)
```

### Encoding

![](../../Diagrams/Out/Bits32_ELWADDDI.svg)

### Functional model

`ELWADDDI` waits at the Wait Gate as `ELWADD` does, and once dispatched to the Matrix Unit (FPU) runs [`ELWADD`'s Quasar model](#quasar) with its offsets:

```c
void ExecuteELWADDDI(bool FlipSrcA, bool FlipSrcB, bool AddDst, bool BroadcastSrcBRow, bool BroadcastSrcBCol0,
                     uint4_t SrcBAddr, uint4_t SrcAAddr, uint3_t AddrMod, uint8_t DstRow) {
  QuasarElementwise(/* Mul */ false, /* Sub */ false, FlipSrcA, FlipSrcB, AddDst, BroadcastSrcBRow, BroadcastSrcBCol0,
                    AddrMod, DstRow * 4, SrcAAddr * 4, SrcBAddr * 4, ((SrcAAddr >> 1) & 3) == 1);
}
```

Each offset is added before the row is aligned, as `ELWADD`'s `DstRow` is: `ELWADDDI` uses aligned 8-row blocks of `SrcA`, `SrcB` and `Dst`, so an odd `SrcAAddr`, `SrcBAddr` or `DstRow` names rows the alignment drops, except that with `BroadcastSrcBRow` the `SrcB` row is used as it is.

When `SrcAAddr` is 2, 3, 10 or 11, `ELWADDDI` without `BroadcastSrcBRow` reads `SrcB` with the two 4-row halves of its aligned 8-row block swapped whenever the `Dst` row is even and bit 2 of it differs from bit 2 of the `SrcB` row: output row `i` of the block takes row `i ^ 4` of `SrcB`'s block (`SwapSrcBHalves` in `QuasarElementwise`). This is a hardware erratum, and relying on it is `NonContractualBehavior`: software that wants the plain result keeps the `SrcB` and `Dst` rows in the same 4-row half, or avoids those `SrcAAddr` values.

## Quasar

On Quasar, `ELWADD`, `ELWSUB` and `ELWMUL` share one model, `QuasarElementwise`, which each instruction's functional model calls. It computes each datum with the Matrix Unit's exact arithmetic ([`QuasarMatrixDatum`](MatrixUnitArithmetic.md#quasar)), on lane r0 alone: `ELWMUL` multiplies `SrcA` by `SrcB` on pair 0; `ELWADD` presents `SrcA` times one on pair 0 and one times `SrcB` on pair 1, which the lane adds without multiplying; `ELWSUB` is `ELWADD` with the sign of `SrcB` flipped as it is read. With `AddDst` the result is added to `Dst`; without, `Dst` is overwritten.

```c
// The multiplier pair of Src datums A and B (each 20 bits and a zero flag) at the fidelity phase:
// SrcA's slice by bit 0 of the phase and SrcB's by bit 1, or with Int8 each magnitude's low byte.
// SrcB's whole mantissa reaches the lane rebuilt from its slice and its low three bits.
QuasarPair QuasarPairOf(QuasarLaneControl c, uint20_t A, bool AZero, uint20_t B, bool BZero) {
  uint10_t ManA = (A >> 8) & 0x3ff;
  uint10_t ManB = (B >> 8) & 0x3ff;
  QuasarPair p;
  p.ExpA = A & 0xff;
  p.ExpB = B & 0xff;
  p.SliceA = c.Int8 ? ManA & 0xff : QuasarMulSlice(ManA, c.FidelityPhase & 1);
  p.SliceB = c.Int8 ? ManB & 0xff : QuasarMulSlice(ManB, c.FidelityPhase >> 1);
  p.ManA = ManA;
  p.ManB = ((p.SliceB & 0x7f) << 3) | (ManB & 7);
  p.SignA = (A >> 18) & 1;
  p.SignB = (B >> 18) & 1;
  p.ZeroA = AZero;
  p.ZeroB = BZero;
  p.ExpZeroA = AZero;
  p.ExpZeroB = BZero;
  return p;
}

// One output datum, in FP32 layout, from SrcA datum A and SrcB datum B (each with its zero flag) and
// the Dst datum d. One is in SrcA's format: exponent 0x0F for FP16 (0x10 with Int8) and 0x7F otherwise, mantissa 0, or
// with Int8 a magnitude of 1. Sub flips B's sign (ELWSUB). The other pairs are zero-flagged.
uint32_t QuasarElementwiseDatum(QuasarLaneControl c, uint8_t SrcAFmt, uint20_t A, bool AZero, uint20_t B,
                                bool BZero, bool Sub, QuasarDst d) {
  uint20_t One = (c.Int8 ? 0x100 : 0) | (SrcAFmt == FP16 ? (c.Int8 ? 0x10 : 0x0f) : 0x7f);
  QuasarPair NoPair = {0, 0, 0, 0, 0, 0, 0, 0, true, true, true, true};
  QuasarFp4Pair NoFp4Pair = {0, 0, 0, 0, 0, 0, true, true, true, true};
  QuasarPair p[16];
  QuasarFp4Pair q[16];
  for (unsigned i = 0; i < 16; ++i) {
    p[i] = NoPair;
    q[i] = NoFp4Pair;
  }
  if (c.Add) {
    // SrcA times one, which the lanes are handed already sliced, whatever the phase.
    p[0] = QuasarPairOf(c, A, AZero, One, false);
    p[0].SliceB = c.Int8 ? 1 : 0x80;
    p[0].ManB = c.Int8 ? 8 : 0;
    p[1] = QuasarPairOf(c, One, false, Sub ? B ^ 0x40000 : B, BZero);
  } else {
    p[0] = QuasarPairOf(c, A, AZero, B, BZero);
    p[1] = QuasarPairOf(c, One, false, 0, true);
  }
  return QuasarMatrixDatum(c, p, q, d);
}

void QuasarElementwise(bool Mul, bool Sub, bool FlipSrcA, bool FlipSrcB, bool AddDst, bool BroadcastSrcBRow,
                       bool BroadcastSrcBCol0, uint3_t AddrMod, uint11_t DstRow, uint7_t SrcAOffset,
                       uint7_t SrcBOffset, bool SwapSrcBHalves) {
  if (TTArchitecture != Quasar) {
    return; // Wormhole and Blackhole: the functional model above
  }
  // Quasar has a single configuration state.
  auto& ConfigState = Config[0];

  // Determine the data formats.
  uint8_t SrcAFmt = ConfigState.ALU_FORMAT_SPEC_REG_SrcA_override ? ConfigState.ALU_FORMAT_SPEC_REG_SrcA_val : ConfigState.ALU_FORMAT_SPEC_REG0_SrcA;
  if (!ThreadConfig[CurrentThread].DISABLE_IMPLIED_SRCA_FMT_Base) {
    SrcAFmt = ImpliedSrcAFmt[MatrixUnit.SrcABank];
  }
  uint8_t SrcBFmt = ConfigState.ALU_FORMAT_SPEC_REG_SrcB_override ? ConfigState.ALU_FORMAT_SPEC_REG_SrcB_val : ConfigState.ALU_FORMAT_SPEC_REG1_SrcB;
  if (!ThreadConfig[CurrentThread].DISABLE_IMPLIED_SRCB_FMT_Base) {
    SrcBFmt = ImpliedSrcBFmt[MatrixUnit.SrcBBank];
  }
  bool Fp32Enabled = ConfigState.ALU_ACC_CTRL_Fp32_enabled;
  bool INT8MathEnabled = ConfigState.ALU_ACC_CTRL_INT8_math_enabled;
  bool FlushSrcA = !ConfigState.ALU_ACC_CTRL_Zero_Flag_disabled_src;
  uint2_t FidelityPhase = RWCs[CurrentThread].FidelityPhase + ThreadConfig[CurrentThread].FIDELITY_BASE_Phase;
  if (ThreadConfig[CurrentThread].FP16A_FORCE_Enable) {
    UnsupportedFunctionality();
  }
  if (ConfigState.ALU_ROUNDING_MODE_Fpu_srnd_en) {
    NonContractualBehavior(); // Stochastic rounding
  }
  if (SrcAFmt in {6, 7, 12, 13} || SrcBFmt in {6, 7, 12, 13}) {
    UndefinedBehavior(); // Not a Quasar format
  }
  if (!(SrcAFmt in {FP16, BF16, TF32, INT8, UINT8, FP32})
   || SrcBFmt in {MXFP4_2x_A, MXFP4_2x_B}
   || (INT8MathEnabled && (SrcAFmt == FP32 || SrcBFmt == FP32))
   || ConfigState.SRC_ACCESS_CFG_math_view_srca_as_one_bank
   || ConfigState.SRC_ACCESS_CFG_math_view_srcb_as_one_bank
   || (DstRow >> 10)) {
    UnsupportedFunctionality();
  }
  if (SrcB[MatrixUnit.SrcBBank].Packed) {
    UndefinedBehavior(); // Reading whole datums from a bank of packed MXFP4_2x data
  }
  if (FlipSrcB && SrcB[MatrixUnit.SrcBBank ^ 1].Packed) {
    UndefinedBehavior(); // Erratum TEN-4332: SrcB's signs and upper mantissas read wrong
  }
  if (SrcAFmt == FP32 || SrcBFmt == FP32) {
    // FP32 datums are taken as they are, with 8-bit exponents; an FP32 SrcA has the bias of 5-bit ones.
    NonContractualBehavior();
  }
  if (INT8MathEnabled != (SrcAFmt in {INT8, UINT8}) || INT8MathEnabled != (SrcBFmt in {INT8, UINT8})) {
    NonContractualBehavior(); // The datums are taken as they are, by INT8_math_enabled
  }
  if (INT8MathEnabled && FidelityPhase != 0) {
    NonContractualBehavior(); // Computes what phase 0 does
    FidelityPhase = 0;
  }
  QuasarLaneControl c = {false, !Mul, SrcAFmt in {BF16, TF32}, Fp32Enabled, INT8MathEnabled, false, FidelityPhase,
                         AddDst, ConfigState.ALU_ROUNDING_MODE_Fpu_srnd_en};
  // Dst: 32-bit rows with Fp32_enabled or INT8_math_enabled, else 16-bit cells whose three shared bits
  // hold the exponent's top three bits (Exp8), the mantissa's low three (Man10), or the OR of both.
  bool UseDst32b = Fp32Enabled || INT8MathEnabled;
  bool Exp8 = SrcAFmt != FP16;
  bool Man10 = SrcAFmt in {FP16, TF32, INT8, UINT8};

  // Determine the rows.
  if (ThreadConfig[CurrentThread].DEST_TARGET_REG_CFG_MATH_Offset >= 1024) {
    NonContractualBehavior(); // Past the end of Dst: the offset wraps
  }
  uint10_t Row = (DstRow & 0x3ff) + ThreadConfig[CurrentThread].DEST_TARGET_REG_CFG_MATH_Offset;
  Row += RWCs[CurrentThread].Dst + ConfigState.DEST_REGW_BASE_Base;
  Row ^= UseDst32b ? (DstClients[1].Bank << 8) : (DstClients[1].Bank << 9);
  if (UseDst32b && Row >= 512) {
    UndefinedBehavior(); // Not a Dst32b row
  }
  uint1_t Bank = UseDst32b ? (Row >> 8) & 1 : Row >> 9;
  uint6_t SrcARow = (SrcAOffset + RWCs[CurrentThread].SrcA) & 0x38;
  uint6_t SrcBAddressed = (SrcBOffset + RWCs[CurrentThread].SrcB) & 0x3f;
  uint6_t SrcBRow = SrcBAddressed & (BroadcastSrcBRow ? 0x3f : 0x38);
  // With SwapSrcBHalves, an even Dst row whose bit 2 differs from SrcBAddressed's reads SrcB's 4-row halves swapped.
  bool SwapHalves = SwapSrcBHalves && !(Row & 1) && ((SrcBAddressed ^ Row) & 4);
  if (SwapHalves && !BroadcastSrcBRow) {
    NonContractualBehavior(); // A hardware erratum (see above)
  }
  Row &= 0x3f8;

  // Compute each datum from its old value: a Dst row that DstRowValid marks undefined reads as zero
  // unless Zero_Flag_disabled_dst is set. Each row is read whole before any of it is written.
  for (unsigned i = 0; i < 8; ++i) {
    for (unsigned j = 0; j < 16; ++j) {
      uint20_t A = SrcA[MatrixUnit.SrcABank][SrcARow + i][j];
      bool AZero = FlushSrcA && SrcA[MatrixUnit.SrcABank].ZeroFlag[SrcARow + i][j];
      uint6_t BRow = SrcBRow + (BroadcastSrcBRow ? 0 : (SwapHalves ? i ^ 4 : i));
      uint32_t BCol = BroadcastSrcBCol0 ? 0 : j;
      uint20_t B = SrcB[MatrixUnit.SrcBBank][BRow][BCol];
      bool BZero = SrcB[MatrixUnit.SrcBBank].ZeroFlag[BRow][BCol];
      if (BZero && !FlushSrcA) {
        UndefinedBehavior(); // The lanes get bits an earlier SrcB read left
      }
      uint10_t HiRow = UseDst32b ? Adj32(Row + i) : Row + i;
      uint16_t Hi = DstBits[HiRow][j];
      uint16_t Lo = UseDst32b ? DstBits[Adj32Low(Row + i)][j] : 0;
      if (!DstRowValid[HiRow] && !ConfigState.ALU_ACC_CTRL_Zero_Flag_disabled_dst) {
        Hi = 0;
        Lo = 0;
      }
      QuasarDst d;
      d.Sign = Hi >> 15;
      d.Exp = UseDst32b ? Hi & 0xff : (Exp8 ? Hi & 0xe0 : 0) | (Hi & 0x1f);
      d.Man = (((Hi >> 8) & 0x7f) << 3) | (UseDst32b ? Lo >> 13 : Man10 ? (Hi >> 5) & 7 : 0);
      d.Lo = Lo & 0x1fff;
      uint32_t v = QuasarElementwiseDatum(c, SrcAFmt, A, AZero, B, BZero, Sub, d);
      if (UseDst32b) {
        DstBits[HiRow][j] = ((v >> 31) << 15) | (((v >> 16) & 0x7f) << 8) | ((v >> 23) & 0xff);
        DstBits[Adj32Low(Row + i)][j] = v & 0xffff;
      } else {
        uint3_t Shared = (Exp8 ? (v >> 28) & 7 : 0) | (Man10 ? (v >> 13) & 7 : 0);
        DstBits[HiRow][j] = ((v >> 31) << 15) | (((v >> 16) & 0x7f) << 8) | (Shared << 5) | ((v >> 23) & 0x1f);
      }
    }
  }

  // Mark the rows written as valid.
  for (unsigned k = 0; k < 8; ++k) {
    DstRowValid[UseDst32b ? Adj32(Row + k) : Row + k] = true;
  }
  MatrixUnit.Fp32LowBits = Fp32Enabled;

  // Record the format the bank now holds: with INT8_math_enabled INT32 for INT8 and UINT8, none (0xff)
  // for the rest; with Fp32_enabled FP32, none for INT8 and UINT8; else FP16 or BF16 for those, none (0xff) for the rest.
  DstBanks[Bank].FormatRecord = INT8MathEnabled ? (SrcAFmt in {INT8, UINT8} ? INT32 : 0xff) : Fp32Enabled ? (SrcAFmt in {INT8, UINT8} ? 0xff : FP32) : (SrcAFmt in {FP16, BF16}) ? SrcAFmt : 0xff;

  // Possibly flip source banks.
  if (FlipSrcA) {
    if (!ThreadConfig[CurrentThread].CLR_DVALID_SrcA_Disable) {
      SrcA[MatrixUnit.SrcABank].AllowedClient = SrcClient::Unpackers;
    }
    MatrixUnit.SrcABank ^= 1;
  }
  if (FlipSrcB) {
    if (!ThreadConfig[CurrentThread].CLR_DVALID_SrcB_Disable) {
      SrcB[MatrixUnit.SrcBBank].AllowedClient = SrcClient::Unpackers;
      SrcB[MatrixUnit.SrcBBank].MetadataValid = false;
    }
    MatrixUnit.SrcBBank ^= 1;
  }

  // Advance the RWCs.
  ApplyAddrMod(AddrMod);
}
```
