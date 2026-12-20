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

On Quasar, the syntax is instead:

```c
TT_GMPOOL(((/* bool */ FlipSrcB) << 1) +
            /* bool */ FlipSrcA,
            true,
            /* u3 */ AddrMod,
            false,
            /* u11 */ DstRow)
```

## Encoding

![](../../Diagrams/Out/Bits32_GMPOOL.svg)

On Blackhole, `AddrMod` is a `u3` rather than a `u2`, giving this encoding:

![](../../Diagrams/Out/Bits32_GMPOOL_BH.svg)

On Quasar, `DstRow` is bits 10 through 0, `AddrMod` bits 17 through 15, `FlipSrcA` bit 22 and `FlipSrcB` bit 23. Bit 19 must be `1`; clear, it is `UnsupportedFunctionality`. There is no `ArgMax`: bits 21, 20, 18, 14 and 11 are read by nothing, and setting any of them is `NonContractualBehavior`. Bits 13 and 12 are reserved; setting either is `UnsupportedFunctionality`.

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
  QuasarMaxPool(FlipSrcA, FlipSrcB, AddrMod, DstRow);
  return;
}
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
  NonContractualBehavior(); // No known usage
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
  NonContractualBehavior(); // Asymmetric "keep SrcB denormals" mode, which cannot represent 0.0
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
  uint32_t Best[2];
  for (unsigned h = 0; h < 2; ++h) {
    uint32_t a = KeepFirst(x[h * 4 + 0], x[h * 4 + 1]) ? h * 4 + 0 : h * 4 + 1;
    uint32_t b = KeepFirst(x[h * 4 + 2], x[h * 4 + 3]) ? h * 4 + 2 : h * 4 + 3;
    Best[h] = KeepFirst(x[a], x[b]) ? a : b;
  }
  uint32_t i = KeepFirst(x[Best[1]], x[Best[0]]) ? Best[1] : Best[0];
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
    for (unsigned i = 1; i < 4; ++i) { // Zero to the other three Dst rows, or with ArgMax their next IndexPhase.
      Dst32b[DstRow + i][j] = ArgMax ? (Dst32b[DstRow + i][j] + 0x100) & 0xf00 : 0;
    }
  } else {
    Dst16b[DstRow][j] = DstVal >> 16;
    for (unsigned i = 1; i < 4; ++i) { // Zero to the other three Dst rows.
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

## Quasar

On Quasar, `GMPOOL` reduces the aligned 16x16 block of `SrcA` to one row by `max` along each column, and takes the `max` of that row with the top row of an aligned 8x16 block of `Dst`, writing the result there and zero to the other seven rows. There is no `ArgMax`. `SrcB` is read as on the other Quasar Matrix Unit instructions: row `i` of `SrcA` is paired with datum `i` of the top row of an aligned 8x16 block of `SrcB`, and software should hold `1.0` there (a pair whose `SrcB` datum is zero is left out). Any other `SrcB` datum scales the key of its `SrcA` datum by its exponent, which is `NonContractualBehavior`. The `max` compares sign-magnitude keys, so `-0` is below `+0`, and a NaN among the datums taken, or in `Dst`, gives the canonical NaN.

```c
// The comparison key of a pair: a sign, a 9-bit exponent and a 10-bit mantissa. The exponent is the
// product exponent of the pair (QuasarProductExp), so with SrcB's 1.0 the SrcA datum's own exponent plus
// the format's bias; FP16 keys keep its low six bits, BF16 keys only the mantissa's top seven bits.
uint20_t QuasarMaxKeyOfPair(QuasarLaneControl c, bool Tf32, QuasarPair p) {
  QuasarProductExponent e = QuasarProductExp(p.ExpA, p.ExpB, p.ExpZeroA, p.ExpZeroB, c.Exp8);
  uint1_t Sign = p.ZeroA ? 0 : p.SignA;
  uint10_t Man = p.ZeroA ? 0 : p.ManA;
  uint9_t KeyExp = (Tf32 || c.Exp8) ? e.Code : e.Code & 0x3f;
  uint10_t KeyMan = (Tf32 || !c.Exp8) ? Man : Man & 0x3f8;
  return (Sign << 19) | (KeyExp << 10) | KeyMan;
}

// The key of the Dst datum: its exponent moved to the products' bias, mod 512, so with an FP32 Dst and
// FP16 operands an exponent below 97 wraps to a large key. An exponent of 0 is a signed zero.
uint20_t QuasarMaxKeyOfDst(QuasarLaneControl c, QuasarDst d) {
  uint9_t Adj = c.Exp8 ? 127 : c.Fp32 ? 512 - 97 : 15;
  uint9_t e = d.Exp + Adj;
  return (d.Sign << 19) | (d.Exp == 0 ? 0 : (e << 10) | d.Man);
}

// The larger of two keys, in sign-magnitude order.
uint20_t QuasarMaxKey(uint20_t x, uint20_t y) {
  uint1_t SignX = x >> 19;
  uint1_t SignY = y >> 19;
  bool XMagGreater = (x & 0x7ffff) > (y & 0x7ffff);
  bool XGreater = (SignX == 0 && SignY == 1) || (SignX == 0 && SignY == 0 && XMagGreater)
               || (SignX == 1 && SignY == 1 && !XMagGreater);
  return XGreater ? x : y;
}

// The result, in FP32 layout, from the winning key: its exponent moved back to the result's bias,
// mod 256. An exponent of 0 (its low six bits for FP16 into a 16-bit Dst) gives a signed zero, the
// infinity codes an infinity, and a NaN the canonical NaN.
uint32_t QuasarMaxResult(QuasarLaneControl c, uint20_t k, bool NaN) {
  uint1_t Sign = k >> 19;
  uint9_t e = (k >> 10) & 0x1ff;
  bool Fp16Into16b = !c.Exp8 && !c.Fp32;
  bool Zero = Fp16Into16b ? (e & 0x3f) == 0 : e == 0;
  uint9_t Adj = c.Exp8 ? 512 - 127 : c.Fp32 ? 97 : 512 - 15;
  uint8_t ResultExp = e + Adj;
  bool Inf = !Zero && ((!c.Exp8 && e == 0x3d) || e == 0x1fd);
  uint19_t v;
  if (NaN || e == 0x1ff) {
    v = 0x3ffff;
  } else if (Inf) {
    v = (Sign << 18) | (0xff << 10);
  } else if (Zero) {
    v = Sign << 18;
  } else {
    v = (Sign << 18) | (ResultExp << 10) | (k & 0x3ff);
  }
  return v << 13;
}

// With INT8_math_enabled: the key of a pair taken is its SrcA datum's sign and ten-bit magnitude, or with
// a BF16 or TF32 SrcA the floating-point key (with SrcB's 1, {0, 1, 16}; a SrcB datum whose exponent is 0
// or all ones leaves the pair out, any other acts as 1), a SrcA datum whose exponent is all ones and
// whose magnitude is not 0 is a NaN with the largest key, and the Dst datum's key is its sign and the low
// 19 bits of its INT32 magnitude. The result is an INT32 of the winner's sign and the low 13 bits of its
// key.
uint32_t QuasarMaxPoolDatumInt8(QuasarLaneControl c, bool Tf32, QuasarPair p[16], QuasarDst d) {
  uint8_t AllOnes = c.Exp8 ? 0xff : 0x1f;
  uint20_t Key = QuasarMaxKey(0xfffff, (d.Sign << 19) | ((d.Man & 0x3f) << 13) | d.Lo);
  for (unsigned k = 0; k < 16; ++k) {
    if (!p[k].ZeroB) {
      if (p[k].ZeroA) {
        Key = QuasarMaxKey(Key, 0);
      } else if (p[k].ExpB != 0 && p[k].ExpB != AllOnes) {
        if (p[k].ExpA != 0 && p[k].ExpA != 16) {
          NonContractualBehavior(); // The unpackers and the moves write INT8 exponents of 0 and 16 only
        }
        if (p[k].ExpA == AllOnes && p[k].ManA != 0) {
          Key = QuasarMaxKey(Key, 0x7ffff); // A NaN
        } else {
          Key = QuasarMaxKey(Key, c.Exp8 ? QuasarMaxKeyOfPair(c, Tf32, p[k]) : (p[k].SignA << 19) | p[k].ManA);
        }
      }
    }
  }
  return ((Key >> 19) << 31) | (Key & 0x1fff);
}

// One output datum, in FP32 layout, from its column's 16 pairs (SrcA datum k with SrcB datum k) and
// the Dst datum d. A pair is left out when its SrcB datum is zero-flagged, or, with its SrcA datum not
// zero-flagged, when SrcB's exponent is 0 or all ones; a zero-flagged SrcA datum with an unflagged SrcB
// datum takes part as +0. d is a NaN by its 10-bit mantissa, and by its low 13 bits too with LowBits
// (MatrixUnit.Fp32LowBits).
uint32_t QuasarMaxPoolDatum(QuasarLaneControl c, bool Tf32, QuasarPair p[16], QuasarDst d, bool LowBits) {
  if (c.Int8) {
    return QuasarMaxPoolDatumInt8(c, Tf32, p, d);
  }
  uint8_t AllOnes = c.Exp8 ? 0xff : 0x1f;
  uint8_t DstAllOnes = (c.Exp8 || c.Fp32) ? 0xff : 0x1f;
  uint20_t Key = QuasarMaxKey(0xfffff, QuasarMaxKeyOfDst(c, d));
  bool NaN = d.Exp == DstAllOnes && (d.Man != 0 || (LowBits && d.Lo != 0));
  for (unsigned k = 0; k < 16; ++k) {
    if (!p[k].ZeroB) {
      if (p[k].ZeroA) {
        Key = QuasarMaxKey(Key, 0);
      } else if (p[k].ExpB != 0 && p[k].ExpB != AllOnes) {
        NaN = NaN || (p[k].ExpA == AllOnes && p[k].ManA != 0);
        Key = QuasarMaxKey(Key, QuasarMaxKeyOfPair(c, Tf32, p[k]));
      }
    }
  }
  return QuasarMaxResult(c, Key, NaN);
}

void QuasarMaxPool(bool FlipSrcA, bool FlipSrcB, uint3_t AddrMod, uint11_t DstRow) {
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
  if (!(SrcAFmt in {FP16, BF16, TF32, INT8, UINT8})
   || SrcBFmt in {MXFP4_2x_A, MXFP4_2x_B}
   || SrcBFmt == FP32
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
  if (INT8MathEnabled != (SrcAFmt in {INT8, UINT8}) || INT8MathEnabled != (SrcBFmt in {INT8, UINT8})) {
    NonContractualBehavior(); // The datums are taken as they are, by INT8_math_enabled
  }
  if (INT8MathEnabled && FidelityPhase != 0) {
    NonContractualBehavior(); // Computes what phase 0 does
    FidelityPhase = 0;
  }
  QuasarLaneControl c = {true, false, SrcAFmt in {BF16, TF32}, Fp32Enabled, INT8MathEnabled, false, FidelityPhase,
                         false, ConfigState.ALU_ROUNDING_MODE_Fpu_srnd_en};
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
  Row &= 0x3f8;
  uint6_t SrcARow = RWCs[CurrentThread].SrcA & 0x30;
  uint6_t SrcBRow = RWCs[CurrentThread].SrcB & 0x38;

  // SrcB should hold 0 or 1.0 (with INT8_math_enabled, the integer 1).
  uint19_t One = INT8MathEnabled ? 0x110 : c.Exp8 ? 0x7f : 0x0f;
  for (unsigned k = 0; k < 16; ++k) {
    uint20_t B = SrcB[MatrixUnit.SrcBBank][SrcBRow][k];
    if (!(SrcB[MatrixUnit.SrcBBank].ZeroFlag[SrcBRow][k] || (B & 0x3ffff) == 0 || (B & 0x7ffff) == One)) {
      NonContractualBehavior(); // Scales the key of SrcA row k by the exponent of B
    }
  }

  // Row 0 of the block, from its old value: a Dst row that DstRowValid marks undefined reads as minus
  // infinity (with INT8_math_enabled, the INT32 -127 for INT8 and 0 for UINT8) unless
  // Zero_Flag_disabled_dst is set.
  for (unsigned j = 0; j < 16; ++j) {
    QuasarPair p[16];
    for (unsigned k = 0; k < 16; ++k) {
      uint20_t A = SrcA[MatrixUnit.SrcABank][SrcARow + k][j];
      bool AZero = FlushSrcA && SrcA[MatrixUnit.SrcABank].ZeroFlag[SrcARow + k][j];
      uint20_t B = SrcB[MatrixUnit.SrcBBank][SrcBRow][k];
      bool BZero = SrcB[MatrixUnit.SrcBBank].ZeroFlag[SrcBRow][k];
      if (BZero && !FlushSrcA) {
        UndefinedBehavior(); // The lanes get bits an earlier SrcB read left
      }
      p[k] = QuasarPairOf(c, A, AZero, B, BZero);
    }
    uint10_t HiRow = UseDst32b ? Adj32(Row) : Row;
    uint16_t Hi = DstBits[HiRow][j];
    uint16_t Lo = UseDst32b ? DstBits[Adj32Low(Row)][j] : 0;
    if (!DstRowValid[HiRow] && !ConfigState.ALU_ACC_CTRL_Zero_Flag_disabled_dst) {
      if (INT8MathEnabled) {
        Hi = SrcAFmt == INT8 ? 0x8000 : 0;
        Lo = SrcAFmt == INT8 ? 0x7f : 0;
      } else {
        Hi = (SrcAFmt == FP16 && !Fp32Enabled) ? 0x801f : 0x80ff;
        Lo = 0;
      }
    }
    QuasarDst d;
    d.Sign = Hi >> 15;
    d.Exp = UseDst32b ? Hi & 0xff : (Exp8 ? Hi & 0xe0 : 0) | (Hi & 0x1f);
    d.Man = (((Hi >> 8) & 0x7f) << 3) | (UseDst32b ? Lo >> 13 : Man10 ? (Hi >> 5) & 7 : 0);
    d.Lo = Lo & 0x1fff;
    uint32_t v = QuasarMaxPoolDatum(c, SrcAFmt == TF32, p, d, MatrixUnit.Fp32LowBits);
    if (UseDst32b) {
      DstBits[HiRow][j] = ((v >> 31) << 15) | (((v >> 16) & 0x7f) << 8) | ((v >> 23) & 0xff);
      DstBits[Adj32Low(Row)][j] = v & 0xffff;
    } else {
      uint3_t Shared = (Exp8 ? (v >> 28) & 7 : 0) | (Man10 ? (v >> 13) & 7 : 0);
      DstBits[HiRow][j] = ((v >> 31) << 15) | (((v >> 16) & 0x7f) << 8) | (Shared << 5) | ((v >> 23) & 0x1f);
    }
  }

  // Zero to the other seven rows, and mark all eight rows as valid.
  for (unsigned i = 1; i < 8; ++i) {
    for (unsigned j = 0; j < 16; ++j) {
      DstBits[UseDst32b ? Adj32(Row + i) : Row + i][j] = 0;
      if (UseDst32b) {
        DstBits[Adj32Low(Row + i)][j] = 0;
      }
    }
  }
  for (unsigned i = 0; i < 8; ++i) {
    DstRowValid[UseDst32b ? Adj32(Row + i) : Row + i] = true;
  }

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
