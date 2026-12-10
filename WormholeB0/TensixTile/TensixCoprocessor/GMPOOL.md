# `GMPOOL` (`max` reduction along `SrcA` columns)

**Summary:** An aligned 16x16 block of `SrcA` is reduced to a single 1x16 row by performing `max` along every column. An element-wise `max` is then performed between this 1x16 row and a 1x16 row from `Dst`, with the result written back to `Dst`. The row of `Dst` must be the top row of an aligned 4x16 block, and zero will be written to the other rows of the block. To get the effect of avoiding the element-wise `max` with `Dst`, [`ZEROACC`](ZEROACC.md) can be used prior to `GMPOOL`, as `GMPOOL` reads undefined rows as minus infinity (i.e. all bits set). When operating on floating-point data, the `SrcA` matrix is element-wise scaled before the `max` operation, where the matrix of scaling factors is formed by starting with a 1x16 row of `SrcB` (the top row of some aligned 8x16 block), taking just the exponents (i.e. element-wise `exp2 ∘ floor ∘ log2`), transposing that row to form a 16x1 column, and then broadcasting that column to a 16x16 matrix. If software does not want scaling, it should ensure that this 1x16 row of `SrcB` contains the value `1.0` in all datums.

The supported data type combinations are:

|[`Dst` data type](Dst.md#data-types)|[`SrcA` data type](SrcASrcB.md#data-types)|[`SrcB` data type](SrcASrcB.md#data-types) (exponent only, will be transposed)|
|---|---|---|
|1x16 row of either TF32 or BF16|16x16 matrix of either TF32 or BF16|1x16 row of either TF32 or BF16|
|1x16 row of either TF32 or FP16|16x16 matrix of FP16|1x16 row of FP16|
|1x16 row of integer "32" (†)|16x16 matrix of integer "8"|1x16 row of any type (‡)|

(†) For integer data in `Dst`, only the sign bit and the low 19 bits of magnitude are used for `max` input, and the magnitude is truncated to just 13 bits for `max` output.

(‡) Exponent of zero causes scaling by zero. With `ALU_ACC_CTRL_Fp32_enabled` clear, non-zero exponent causes scaling by one (i.e. no scaling). Non-zero datums always have a non-zero exponent.

An integer `max` needs `ALU_ACC_CTRL_Fp32_enabled` clear. With it set, `SrcA` datums are ranked as if they were BF16: their exponent (16 for integer "8") plus the exponent from `SrcB`, then the high seven bits of their magnitude. With integer "8" data in `SrcB`, every non-zero `SrcA` datum then ranks above any `Dst` integer whose magnitude is less than 2<sup>15</sup>, and when a `SrcA` datum is the maximum, the low three bits of its magnitude are cleared in the result.

On Wormhole, there is also _partial_ support for `argmax` (Blackhole ignores `ArgMax`, behaving as if it were false): within each column of `SrcA`, the _index_ of the largest value within the _first eight rows_ is tracked. Depending on the data type in use, this index can be returned as well as the largest value from all 16 rows, or instead of the largest value. A non-linear transform is applied to the index value, which software needs to reverse if it wants the original index value. When several of those rows (or `Dst`) hold the largest value, which one's index is returned depends on their sign and position, as given in the functional model. In any event, the index value is only returned when `Dst` is accessed in 32-bit mode, with the index in the low bits (for FP16 or BF16 data, the largest value is simultaneously returned in the high bits). The supported data type combinations for `argmax` are therefore:

|[`Dst` data type](Dst.md#data-types)|[`SrcA` data type](SrcASrcB.md#data-types)|[`SrcB` data type](SrcASrcB.md#data-types) (exponent only, will be transposed)|
|---|---|---|
|1x16 row of integer "32" (index only)|8x16 matrix of TF32|1x8 half-row of TF32|
|1x16 row of TF32 with the index in its low 12 bits|(16 or 8 †)x16 matrix of BF16|1x16 row of BF16|
|1x16 row of FP16 and integer "16" pairs|(16 or 8 †)x16 matrix of FP16|1x16 row of FP16|
|1x16 row of integer "32" (index only)|8x16 matrix of integer "8"|1x8 half-row of any type (‡)|

(†) 16x16 input matrix used for the BF16 or FP16 `max` part of the output, but only the top half of that (i.e. 8x16) used for the index part of the output.

(‡) As for the `max` part; see the note on integer data above.

**Backend execution unit:** [Matrix Unit (FPU)](MatrixUnit.md)

## Syntax

```c
TT_GMPOOL(((/* bool */ FlipSrcB) << 1) +
            /* bool */ FlipSrcA,
            true,
            /* u2 */ AddrMod,
            /* bool */ ArgMax,
            /* u10 */ DstRow)
```

## Encoding

![](../../../Diagrams/Out/Bits32_GMPOOL.svg)

On Blackhole, `AddrMod` is a `u3` rather than a `u2`, giving this encoding:

![](../../../Diagrams/Out/Bits32_GMPOOL_BH.svg)

## Functional model

This instruction will, if necessary, spend time waiting at the Wait Gate before being dispatched to the Matrix Unit (FPU):

```c
while (SrcA[MatrixUnit.SrcABank].AllowedClient != MatrixUnit
    || SrcB[MatrixUnit.SrcBBank].AllowedClient != MatrixUnit) {
  wait;
}
```

Once dispatched to the Matrix Unit (FPU):
```c
uint1_t StateID = ThreadConfig[CurrentThread].CFG_STATE_ID_StateID;
auto& ConfigState = Config[StateID];

if (TTArchitecture == Blackhole) {
  ArgMax = false; // Blackhole ignores ArgMax.
}

// Determine the data formats.
uint4_t SrcAStyle, DstStyle;
bool UseDst32b;
uint4_t SrcAFmt = ConfigState.ALU_FORMAT_SPEC_REG_SrcA_override ? ConfigState.ALU_FORMAT_SPEC_REG_SrcA_val : ConfigState.ALU_FORMAT_SPEC_REG0_SrcA;
uint4_t SrcBFmt = ConfigState.ALU_FORMAT_SPEC_REG_SrcB_override ? ConfigState.ALU_FORMAT_SPEC_REG_SrcB_val : ConfigState.ALU_FORMAT_SPEC_REG1_SrcB; // Read only by TruncateSrc, which only Wormhole applies
if ((TTArchitecture == Blackhole) && !ThreadConfig[CurrentThread].DISABLE_IMPLIED_SRCA_FMT_Base) {
  SrcAFmt = ImpliedSrcAFmt[MatrixUnit.SrcABank];
}
bool Fp32Enabled = ConfigState.ALU_ACC_CTRL_Fp32_enabled;
bool INT8MathEnabled = ConfigState.ALU_ACC_CTRL_INT8_math_enabled;
if (ThreadConfig[CurrentThread].FP16A_FORCE_Enable) {
  UnsupportedFunctionality(); // No known usage
  // The instruction runs as if SrcAFmt and SrcBFmt were FP16 and neither Fp32_enabled nor INT8_math_enabled were set.
  SrcAFmt = FP16;
  SrcBFmt = FP16;
  Fp32Enabled = false;
  INT8MathEnabled = false;
}
if (INT8MathEnabled) {
  // With Fp32_enabled, integer "8" datums are ranked as if they were BF16.
  SrcAStyle = Fp32Enabled ? BF16 : INT8;
  DstStyle = INT32;
  UseDst32b = true;
} else {
  UseDst32b = Fp32Enabled;
  if (SrcAFmt in {FP32, BF16, BFP8, BFP4, BFP2, INT32, INT16}) {
    SrcAStyle = BF16;
    DstStyle = UseDst32b ? TF32 : BF16; // With ArgMax, the index is returned in the low bits.
  } else if (SrcAFmt in {FP16, FP8, BFP8a, BFP4a, BFP2a, INT8}) {
    SrcAStyle = FP16;
    if (ArgMax && UseDst32b) {
      DstStyle = FP16; // FP16 in high bits, with index returned in low bits.
    } else {
      DstStyle = UseDst32b ? TF32 : FP16;
    }
  } else if (SrcAFmt == TF32) {
    SrcAStyle = TF32;
    DstStyle = UseDst32b ? TF32 : BF16; // With ArgMax, only the index is returned.
  } else {
    UnsupportedFunctionality(); // SrcAFmt is not a data format
  }
}
bool IndexOnly = (DstStyle == INT32 || SrcAStyle == TF32);
bool FlushDenormals = !ConfigState.ALU_ACC_CTRL_Zero_Flag_disabled_src;
if (!FlushDenormals) {
  UnsupportedFunctionality(); // Asymmetric "keep SrcB denormals" mode that cannot represent 0.0 should not be used
}

struct Datum {
  uint1_t Sign;
  uint9_t Exponent;
  uint10_t MagOrMan;
};

// Determine the row range.
uint6_t SrcARow = RWCs[CurrentThread].SrcA & 0x30;
uint6_t SrcBRow = RWCs[CurrentThread].SrcB & 0x38;
DstRow += ThreadConfig[CurrentThread].DEST_TARGET_REG_CFG_MATH_Offset;
DstRow += RWCs[CurrentThread].Dst + ConfigState.DEST_REGW_BASE_Base;
DstRow &= 0x3fc;

// Iterate over SrcA columns.
for (unsigned j = 0; j < 16; ++j) {
  // Read value from Dst.
  uint32_t DstVal;
  if (UseDst32b) {
    DstVal = Dst32b[DstRow][j];
  } else {
    DstVal = Dst16b[DstRow][j] << 16;
  }
  Datum DstMax = ReadDst(DstVal, DstStyle);
  uint8_t DstIndex = DstVal & 0xff;
  if (DstStyle != INT32 && ((DstVal >> 16) & (DstStyle == FP16 ? 0x1f : 0xff)) == 0) {
    // A Dst datum whose exponent field is zero competes as +0, and its index as 0.
    DstMax.Sign = 0;
    DstMax.Exponent = 0;
    DstMax.MagOrMan = 0;
    DstIndex = 0;
  }
  uint32_t IndexPhase = (DstVal + 0x100) & 0xf00;
  // Read SrcA rows (scaled by SrcB columns).
  Datum x[16];
  for (unsigned i = 0; i < 16; ++i) {
    uint19_t SrcAVal = TruncateSrc(SrcA[MatrixUnit.SrcABank][SrcARow + i][j], SrcAFmt);
    uint19_t SrcBVal = TruncateSrc(SrcB[MatrixUnit.SrcBBank][SrcBRow    ][i], SrcBFmt);
    x[i] = ReadAndScaleSrc(SrcAVal, SrcAStyle, SrcBVal, FlushDenormals);
    if (SrcAStyle == FP16 && DstStyle == TF32) {
      // With a 32-bit Dst, an FP16-style SrcA keeps only the top seven bits of its mantissa.
      x[i].MagOrMan &= 0x3f8;
    }
  }
  // Determine Max.
  Datum Max = DstMax;
  for (unsigned i = 0; i < 16; ++i) {
    if (AsComparable(x[i]) > AsComparable(Max)) {
      Max = x[i];
    }
  }
  // Determine MaxIndex (only used if ArgMax) from Dst and the first eight SrcA rows, by a tree of pairwise compares.
  static const uint8_t NONLINEAR_I_TRANSFORM[] = {0, 3, 6, 1, 4, 7, 2, 5};
  unsigned Best[2];
  for (unsigned h = 0; h < 2; ++h) {
    unsigned a = KeepFirst(x[h * 4 + 0], x[h * 4 + 1]) ? h * 4 + 0 : h * 4 + 1;
    unsigned b = KeepFirst(x[h * 4 + 2], x[h * 4 + 3]) ? h * 4 + 2 : h * 4 + 3;
    Best[h] = KeepFirst(x[a], x[b]) ? a : b;
  }
  unsigned i = KeepFirst(x[Best[1]], x[Best[0]]) ? Best[1] : Best[0];
  uint8_t MaxIndex;
  if (KeepFirst(DstMax, x[i])) {
    MaxIndex = DstIndex;
  } else {
    MaxIndex = (IndexPhase >> 4) + NONLINEAR_I_TRANSFORM[i];
  }
  // Write result back to Dst.
  if (ArgMax) {
    uint32_t IndexResult = IndexPhase | MaxIndex;
    if (IndexOnly) {
      DstVal = IndexResult;
    } else {
      DstVal = WriteDst(Max, DstStyle) | IndexResult;
    }
  } else {
    DstVal = WriteDst(Max, DstStyle);
    if (DstStyle == TF32 && SrcAFmt == TF32) {
      DstVal |= ((DstVal >> 13) & 7) << 10; // The low three mantissa bits again, at bits 12 through 10
    }
  }
  if (UseDst32b) {
    Dst32b[DstRow][j] = DstVal;
    for (unsigned i = 1; i < 4; ++i) { // Zero or garbage to other three Dst rows.
      Dst32b[DstRow + i][j] = ArgMax ? (Dst32b[DstRow + i][j] + 0x100) & 0xf00 : 0;
    }
  } else {
    Dst16b[DstRow][j] = DstVal >> 16;
    for (unsigned i = 1; i < 4; ++i) { // Zero to other three Dst rows.
      Dst16b[DstRow + i][j] = 0;
    }
  }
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

Supporting definitions:
```c
Datum ReadDst(uint32_t DstVal, uint4_t DstStyle) {
  Datum d;
  d.Sign = DstVal >> 31;
  switch (DstStyle) {
  case INT32:
    // Int32 in Dst is Sign,MagMiddle(7b),MagHi(8b),MagLo(16b)
    // Compute Mag = MagHi,MagMiddle,MagLo; then MagOrMan gets
    // low 10 bits of Mag and Exponent gets next 9.
    d.MagOrMan = DstVal & 0x3ff;
    d.Exponent = (DstVal >> 10) & 0x3f;
    d.Exponent += ((DstVal >> 24) & 7) << 6;
    break;
  case FP16:
    // High 16 bits of Dst has Sign,Man(10b),Exp(5b)
    d.Exponent = ((DstVal >> 16) & 0x1f) + 15;
    d.MagOrMan = (DstVal >> 21) & 0x3ff;
    break;
  case BF16:
  case TF32:
    // High 16 bits of Dst has Sign,Man(7b),Exp(8b)
    d.Exponent = ((DstVal >> 16) & 0xff) + 127;
    d.MagOrMan = ((DstVal >> 24) & 0x7f) << 3;
    if (DstStyle == TF32) {
      // Next three bits of Dst have more of Man.
      d.MagOrMan += (DstVal >> 13) & 7;
    }
    break;
  }
  return d;
}

uint32_t WriteDst(Datum d, uint4_t DstStyle) {
  switch (DstStyle) {
  case INT32:
    // Int32 in Dst is Sign,MagMiddle(7b),MagHi(8b),MagLo(16b)
    // Just the sign and 13 bits of magnitude are written here, the rest set to zero
    return (d.Sign << 31) | ((d.Exponent & 7) << 10) | d.MagOrMan;
  case FP16:
    if ((d.Exponent & 0x3f) == 0) {
      return 0;
    } else {
      d.Exponent -= 15; // Can cause wraparound if SrcB scaler wasn't 1.0!
      // High 16 bits of Dst has Sign,Man(10b),Exp(5b)
      return (d.Sign << 31) | (d.MagOrMan << 21) | ((d.Exponent & 0x1f) << 16);
    }
  case BF16:
  case TF32:
    if (d.Exponent == 0) {
      return 0;
    } else {
      d.Exponent -= 127; // Can cause wraparound if SrcB scaler wasn't 1.0!
      // High 16 bits of Dst has Sign,Man(7b),Exp(8b)
      uint32_t x = (d.Sign << 31) | ((d.MagOrMan & 0x3f8) << 21) | ((d.Exponent & 0xff) << 16);
      if (DstStyle == TF32) {
        // Next three bits of Dst have more of Man.
        x += (d.MagOrMan & 7) << 13;
      }
      return x;
    }
  }
}

Datum ReadAndScaleSrc(uint19_t SrcAVal, uint4_t SrcAStyle, uint19_t SrcBVal, bool FlushDenormals) {
  // Src holds BF16 as Sign,Man(10b),Exp(8b) with bottom three bits of Man zero/unused
  // Src holds TF32 as Sign,Man(10b),Exp(8b)
  // Src holds FP16 as Sign,Man(10b),Zero(3b),Exp(5b)
  // Src holds INT8 as Sign,Mag(10b),Zero(3b),Exp(5b) where Exp has value 16
  Datum Result;
  uint19_t SrcAExponent = SrcAVal & 0xff;
  uint19_t SrcBExponent = SrcBVal & 0xff;
  if (SrcBExponent == 0 && FlushDenormals) {
    // This effectively sets Result to negative infinity. Without FlushDenormals, a SrcB datum whose
    // exponent is 0 scales like any other.
    Result.Sign = 1;
    Result.Exponent = ~0u;
    Result.MagOrMan = ~0u;
  } else if (SrcAExponent == 0) {
    // This is flushing denormals to zero.
    Result.Sign = 0;
    Result.Exponent = 0;
    Result.MagOrMan = 0;
  } else {
    uint10_t SrcAMagOrMan = (SrcAVal >> 8) & 0x3ff;
    Result.Sign = SrcAVal >> 18;
    switch (SrcAStyle) {
    case INT8:
      Result.Exponent = 0;
      Result.MagOrMan = SrcAMagOrMan;
      break;
    case FP16:
      Result.Exponent = (SrcAExponent & 0x1f) + (SrcBExponent & 0x1f);
      Result.MagOrMan = SrcAMagOrMan;
      break;
    case TF32:
      Result.Exponent = SrcAExponent + SrcBExponent;
      Result.MagOrMan = SrcAMagOrMan;
      break;
    case BF16:
      Result.Exponent = SrcAExponent + SrcBExponent;
      Result.MagOrMan = SrcAMagOrMan & 0x3f8;
      break;
    }
  }
  return Result;
}

int32_t AsComparable(Datum x) {
  // Sign-magnitude order, with -0 below +0.
  int32_t Mag = (x.Exponent << 10) + x.MagOrMan;
  return x.Sign ? ~Mag : Mag;
}

bool KeepFirst(Datum a, Datum b) {
  // Whether a pairwise max keeps its first operand: when it is greater, or when it is equal and negative.
  return AsComparable(a) > AsComparable(b) || (AsComparable(a) == AsComparable(b) && a.Sign);
}
```
