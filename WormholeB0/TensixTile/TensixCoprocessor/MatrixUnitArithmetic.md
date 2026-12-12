# Matrix Unit (FPU) floating-point arithmetic, exactly

The functional models of [`ELWADD`](ELWADD.md), [`ELWSUB`](ELWSUB.md), [`ELWMUL`](ELWMUL.md), [`MVMUL`](MVMUL.md), [`DOTPV`](DOTPV.md) and [`GAPOOL`](GAPOOL.md) describe their floating-point arithmetic with C `float` operations, which is only a rough guide. This page gives the exact arithmetic for one output datum, bit for bit, for Blackhole, for Wormhole with the differences listed after it, and for Quasar, whose lanes differ, in a section of its own. It covers the floating-point cases only (`SrcAStyle` is `BF16`, `FP16` or `TF32`); integer arithmetic (`ALU_ACC_CTRL_INT8_math_enabled`) is as the instruction pages describe it.

The model assumes the configuration the instruction pages require: no fidelity phase other than 0 for `ELWADD` / `ELWSUB`. It covers `ALU_ACC_CTRL_Zero_Flag_disabled_src`, which the pages make `NonContractualBehavior`. `FP16A_FORCE_Enable` needs no separate treatment: the instruction pages turn it into FP16 formats with `ALU_ACC_CTRL_Fp32_enabled` clear. It covers `ALU_ROUNDING_MODE_Fpu_srnd_en` (stochastic rounding), which is `NonContractualBehavior`. It assumes `ALU_ROUNDING_MODE_GS_LF` is clear, which this page does not describe; setting it is `UnsupportedFunctionality`. When `SrcAStyle` is `FP16`, a `Src` datum whose exponent field is above 31 is `NonContractualBehavior`; Wormhole's `TruncateSrc` clears those bits, while on Blackhole they reach the arithmetic, and the model gives what Blackhole does with them.

## Overview

Each datum position of an 8x16 block of `Dst` is computed by a pair of lanes, `r0` and `r1`, each with eight multipliers. A lane forms the sum of its eight products in fixed point, aligned to the largest of their exponents; `r0` then aligns its own sum, `r1`'s sum and the `Dst` datum to their common exponent, adds them, and rounds the result once to the `Dst` format. In detail:

* `MVMUL`, `DOTPV` and `GAPOOL` (sums of products): output `(i, j)` is `Dst[i][j]` plus the sum over `k` of `SrcB[i][k] * SrcA[k][j]`. Lane `r0` computes the products for `k` in 0 through 7, and lane `r1` those for `k` in 8 through 15. Each instruction rounds into `Dst` once; a matrix multiply that needs several fidelity phases, or a reduction dimension longer than 16, is several instructions, each rounding into `Dst`, in the order software issues them.
* `ELWMUL`: `r0`'s first multiplier computes `SrcA * SrcB`, and its result is added to `Dst`.
* `ELWADD` and `ELWSUB`: `SrcA` and `SrcB` bypass the multipliers (they are presented as `SrcA * 1` and `1 * SrcB`, but at full precision), and their sum is added to `Dst` (or to zero, without `AddDst`). `ELWSUB` is `ELWADD` with the sign of the `SrcB` datum flipped as it is read.

Notable properties, all visible in the model below:

* Products are exact, but each product is rounded as it is aligned to its lane's largest exponent, and a lane keeps only 10 fractional bits relative to that exponent. Then each lane's sum is rounded again as it is aligned to the common exponent, as is the `Dst` datum, and the final sum is rounded once more to the output format. Two `BF16` values that differ in exponent can therefore sum to a result one unit in the last place away from the correctly rounded sum.
* Without `ALU_ACC_CTRL_Fp32_enabled`, every term is rounded to 10 fractional bits of the common exponent before the addition, whether `Dst` holds `BF16` or `FP16`; with it, or with stochastic rounding, to 23.
* Rounding is to nearest. Ties go away from zero, except when a lane's sum is aligned to the common exponent: there, ties go towards positive infinity.
* With stochastic rounding (`ALU_ROUNDING_MODE_Fpu_srnd_en`), the final rounding to the output format instead rounds the magnitude up when the dropped bits, as an unsigned number, are at least a pseudo-random count from the lane's generator (which this page does not describe), and down otherwise. So a result that needs rounding becomes one of its two neighbors, and, as the comparison is `>=`, a result that needs no rounding gains one unit in the last place when the count is zero.
* There are no denormals: a `Src` datum whose exponent field is 0 is zero (but for a `SrcB` datum when `ALU_ACC_CTRL_Zero_Flag_disabled_src` is set, which takes part as a nonzero datum with exponent 0), and a result whose exponent would be 0 or less is `+0`. A zero result is always `+0`.
* Infinities and NaNs have no special handling: an exponent field of 255 is an ordinary (large) exponent, the mantissa of a NaN takes part in the arithmetic like any other, and a result whose exponent would be 255 or more is an infinity of the result's sign. For an `FP16` result in 16-bit `Dst`, an exponent of 31 is an ordinary exponent, and a result whose exponent would be 32 through 63 becomes the largest `FP16` magnitude (exponent 31, mantissa all ones). Only an exponent field above 31 in an `FP16` `Src` datum gives a larger one, and then the hardware keeps only the exponent's low bits, as the model shows.

## Functional model

```c
// What the instruction tells the lanes.
struct LaneControl {
  bool SumOfProducts;    // MVMUL, DOTPV, GAPOOL
  bool Add;              // ELWADD, ELWSUB (ELWMUL is neither)
  bool AddDst;           // ELWADD, ELWSUB: the instruction's AddDst. Others: true
  bool Fp32;             // UseDst32b, i.e. ALU_ACC_CTRL_Fp32_enabled
  bool Exp8;             // SrcAStyle is BF16 or TF32 (an 8-bit exponent), not FP16
  uint2_t FidelityPhase;
  bool SrcBZeroFlagDisabled; // ALU_ACC_CTRL_Zero_Flag_disabled_src
  bool StochasticRounding;   // ALU_ROUNDING_MODE_Fpu_srnd_en
};

// A Src datum, Sign(1),Man(10),Exp(8), after TruncateSrc (which only Wormhole applies).
// Every mantissa and exponent bit is used, whatever the data type; the datum is zero
// exactly when its exponent field is zero, except that a SrcB datum is never zero when
// ALU_ACC_CTRL_Zero_Flag_disabled_src is set (CanBeZero false).
struct Operand {
  uint1_t Sign;
  uint8_t Exp;
  uint10_t Man;
  bool Zero;
};

Operand ReadOperand(uint19_t x, bool CanBeZero = true) {
  return {x >> 18, x & 0xff, (x >> 8) & 0x3ff, CanBeZero && (x & 0xff) == 0};
}

// The multiplier inputs (see "Fidelity phases" in SrcASrcB.md): 5 bits of SrcA,
// read as a fixed-point number with 4 fractional bits, and 7 bits of SrcB, with 6.
uint5_t SrcAMultiplierBits(Operand a, uint2_t FidelityPhase) {
  if (FidelityPhase & 1) return (a.Man >> 1) & 0x1f; // Mantissa bits 5 through 1.
  else return 0x10 | (a.Man >> 6); // Implicit 1, then mantissa bits 9 through 6.
}

uint7_t SrcBMultiplierBits(Operand b, uint2_t FidelityPhase) {
  if (FidelityPhase & 2) return (b.Man & 0xf) << 3; // Mantissa bits 3 through 0, then three 0s.
  else return 0x40 | (b.Man >> 4); // Implicit 1, then mantissa bits 9 through 4.
}

// One lane's sum of products: a fixed-point number with 10 fractional bits, scaled by
// 2 to the power of (Exp - Dst's exponent bias). A lane whose exponent underflows has
// Exp == 0 and Sum == 0.
struct LaneSum {
  uint9_t Exp;
  int32_t Sum;
};

LaneSum LaneSumOfProducts(LaneControl c, Operand a[8], Operand b[8]) {
  // The exponent of each product (as the sum of two biased exponents), and their maximum.
  uint9_t ExpSum[8], MaxExpSum = 0;
  for (unsigned i = 0; i < 8; ++i) {
    ExpSum[i] = (a[i].Zero || b[i].Zero) ? 0 : a[i].Exp + b[i].Exp;
    if (ExpSum[i] > MaxExpSum) MaxExpSum = ExpSum[i];
  }

  // Each product, aligned to the maximum exponent and rounded to 10 fractional bits
  // (to nearest, ties away from zero), then summed.
  int32_t Sum = 0;
  for (unsigned i = 0; i < 8; ++i) {
    uint12_t Product; // 10 fractional bits
    if (c.Add) {
      // Pair 0 is (SrcA, 1) and pair 1 is (1, SrcB): the full significands, unrounded.
      if (i == 0) Product = a[0].Zero ? 0 : 0x400 | a[0].Man;
      else if (i == 1) Product = b[1].Zero ? 0 : 0x400 | b[1].Man;
      else Product = 0;
    } else if (a[i].Zero || b[i].Zero) {
      Product = 0;
    } else {
      Product = SrcAMultiplierBits(a[i], c.FidelityPhase) * SrcBMultiplierBits(b[i], c.FidelityPhase);
    }
    unsigned Shift = MaxExpSum - ExpSum[i];
    uint32_t Aligned = Shift >= 16 ? 0 : (((Product << 1) >> Shift) + 1) >> 1;
    if (a[i].Sign != b[i].Sign) Sum -= Aligned;
    else Sum += Aligned;
  }

  // Rebias the exponent for Dst: a sum of two biased exponents carries the bias twice, so
  // subtract it once (for FP16 operands into a 32-bit Dst, convert from twice FP16's bias
  // to FP32's bias instead), and account for the fidelity phase's scaling of the multiplier
  // bits. This is computed modulo 2**10, and a result of 0 or of 512 or more underflows.
  int Bias = c.Exp8 ? -127 : c.Fp32 ? 127 - 30 : -15;
  int PhaseAdjust = ((c.FidelityPhase & 1) ? 5 : 0) + ((c.FidelityPhase & 2) ? 7 : 0);
  uint10_t Exp = (MaxExpSum + Bias - PhaseAdjust) & 0x3ff;
  if (Exp == 0 || Exp >= 512) return {0, 0};
  return {Exp, Sum};
}

// The Dst datum, in FP32 layout (Sign, Exp, Man), as read from Dst32b or widened from
// Dst16b: from BF16, Man is the 7 stored mantissa bits followed by 16 zeros; from FP16,
// Exp is the stored 5-bit exponent (not rebiased) and Man is the 10 stored mantissa bits
// followed by 13 zeros. ELWADD and ELWSUB without AddDst do not read Dst.
struct DstOperand {
  uint1_t Sign;
  uint8_t Exp;
  uint23_t Man;
};

// x / 2**n rounded to an integer, to nearest with ties towards positive infinity.
int64_t ShiftRound(int64_t x, unsigned n) {
  if (n == 0) return x;
  if (n >= 63) return 0;
  return (x + (int64_t(1) << (n - 1))) >> n; // Arithmetic shift, i.e. rounding down.
}

// The output datum, in FP32 layout: for a 16-bit Dst, the BF16 or FP16 value is the top
// 7 or 10 mantissa bits of the result (the rest are 0), with an FP16 result's 5-bit
// exponent in the exponent field, ready for the narrowing to Dst16b's layout.
// DstLow is described below the code.
uint32_t LanePairResult(LaneControl c, LaneSum r0, LaneSum r1, DstOperand d, uint13_t DstLow) {
  if (c.StochasticRounding) NonContractualBehavior();

  // The Dst term: 24 significant bits, 23 of them fractional. In a 16-bit Dst, the low
  // 13 bits are DstLow.
  bool DstIsZero = d.Exp == 0 || (c.Add && !c.AddDst);
  uint8_t DstExp = (c.Add && !c.AddDst) ? 0 : d.Exp;
  uint1_t DstSign = DstIsZero ? 0 : d.Sign;
  uint24_t DstMan = DstIsZero ? 0 : 0x800000 | d.Man;
  if (!c.Fp32 && !c.StochasticRounding) DstMan |= DstLow;

  // The common exponent.
  uint9_t Exp = r0.Exp;
  if (c.SumOfProducts && r1.Exp > Exp) Exp = r1.Exp;
  if (DstExp > Exp) Exp = DstExp;

  // Align every term to the common exponent, as a fixed-point number with 23 fractional
  // bits, rounding as it is aligned: to a multiple of 2**13 (i.e. to 10 fractional bits)
  // unless c.Fp32 or c.StochasticRounding. Lane sums round with ties towards positive infinity; the Dst term
  // rounds its magnitude, with ties away from zero. An alignment shift is at most 31.
  unsigned Low = (c.Fp32 || c.StochasticRounding) ? 0 : 13;
  int64_t Acc = ShiftRound(int64_t(r0.Sum) << (13 - Low), min(Exp - r0.Exp, 31)) << Low;
  if (c.SumOfProducts) {
    Acc += ShiftRound(int64_t(r1.Sum) << (13 - Low), min(Exp - r1.Exp, 31)) << Low;
  }
  int64_t DstTerm = ShiftRound(DstMan, min(Exp - DstExp, 31) + Low) << Low;
  Acc += DstSign ? -DstTerm : DstTerm;

  // Normalize (|Acc| is always less than 2**29).
  uint1_t Sign = Acc < 0;
  uint32_t Mag = Sign ? -Acc : Acc;
  if (Exp == 0 || Mag == 0) return 0; // +0
  unsigned Top = std::bit_width(Mag) - 1; // The position of the most significant 1 bit of Mag.
  int ResultExp = Exp + Top - 23;
  uint29_t Normalized = Mag << (28 - Top); // Implicit 1 at bit 28.
  if (TTArchitecture == Wormhole && Acc == -1) {
    // Wormhole erratum: -1 normalizes as if it were -16, with the implicit 1 lost.
    ResultExp = Exp + 4;
    Normalized = 0;
  }

  // Round to 23 (FP32), 7 (BF16) or 10 (FP16) fractional bits, to nearest, ties away from zero;
  // with stochastic rounding, up when the dropped bits are at least the count, else down.
  unsigned Dropped = c.Fp32 ? 5 : c.Exp8 ? 21 : 18;
  bool RoundUp = (Normalized >> (Dropped - 1)) & 1;
  if (c.StochasticRounding) {
    uint32_t Count = UnpredictableValue() & ((1u << Dropped) - 1); // The top Dropped of 21 pseudo-random bits from the lane's generator
    RoundUp = (Normalized & ((1u << Dropped) - 1)) >= Count;
  }
  uint32_t Rounded = (Normalized >> Dropped) + RoundUp;
  if (Rounded >> (29 - Dropped)) { // Rounded up to the next power of two.
    Rounded >>= 1;
    ResultExp += 1;
  }
  uint23_t Man = (Rounded << (Dropped - 5)) & 0x7fffff;

  if (c.Fp32 || c.Exp8) {
    if (ResultExp <= 0 || ResultExp >= 512) return 0; // +0 (512 or more: only from FP16 exponent fields above 31)
    if (ResultExp >= 255) return (Sign << 31) | (255 << 23); // Infinity
    return (Sign << 31) | (ResultExp << 23) | Man;
  } else {
    // FP16 result in a 16-bit Dst. With FP16 operands (exponent fields 0 through 31),
    // ResultExp is always less than 64; only exponent fields above 31 give more, and then
    // only bits 6:0 of ResultExp count.
    if (ResultExp <= 0 || ResultExp >= 512) return 0; // +0
    if (((ResultExp >> 5) & 3) == 1) return (Sign << 31) | (31 << 23) | (0x3ff << 13); // Largest magnitude
    if ((ResultExp & 31) == 0) return 0; // +0
    return (Sign << 31) | ((ResultExp & 31) << 23) | Man;
  }
}

// ELWMUL, ELWADD, ELWSUB: one output datum (SrcBVal's sign already flipped for ELWSUB).
uint32_t ElementwiseDatum(LaneControl c, uint19_t SrcAVal, uint19_t SrcBVal, DstOperand d, uint13_t DstLow) {
  const Operand One = {0, c.Exp8 ? 127 : 15, 0, false};
  const Operand Zero = {0, 0, 0, true};
  Operand a[8] = {Zero, Zero, Zero, Zero, Zero, Zero, Zero, Zero};
  Operand b[8] = {Zero, Zero, Zero, Zero, Zero, Zero, Zero, Zero};
  a[0] = ReadOperand(SrcAVal);
  if (c.Add) {
    b[0] = One;
    a[1] = One;
    b[1] = ReadOperand(SrcBVal, !c.SrcBZeroFlagDisabled);
  } else {
    b[0] = ReadOperand(SrcBVal, !c.SrcBZeroFlagDisabled);
  }
  LaneSum r0 = LaneSumOfProducts(c, a, b);
  return LanePairResult(c, r0, r0, d, DstLow);
}

// MVMUL, DOTPV, GAPOOL: one output datum, from row i of SrcB (SrcBRow[k] = SrcB[i][k])
// and column j of SrcA (SrcACol[k] = SrcA[k][j]).
uint32_t SumOfProductsDatum(LaneControl c, uint19_t SrcACol[16], uint19_t SrcBRow[16], DstOperand d, uint13_t DstLow) {
  Operand a[2][8], b[2][8];
  for (unsigned k = 0; k < 16; ++k) {
    a[k / 8][k % 8] = ReadOperand(SrcACol[k]);
    b[k / 8][k % 8] = ReadOperand(SrcBRow[k], !c.SrcBZeroFlagDisabled);
  }
  LaneSum r0 = LaneSumOfProducts(c, a[0], b[0]);
  LaneSum r1 = LaneSumOfProducts(c, a[1], b[1]);
  return LanePairResult(c, r0, r1, d, DstLow);
}
```

`DstLow` is 0 when `Dst` is 32 bits wide or with stochastic rounding (it is not used). When `Dst` is 16 bits wide, the lane uses 13 bits it holds from earlier instructions as the low 13 bits of the `Dst` term's mantissa. They are 0 until the first `ELWADD`, `ELWSUB`, `ELWMUL`, `MVMUL`, `DOTPV`, `GAPOOL` or `GMPOOL` with a 32-bit `Dst` (`ALU_ACC_CTRL_Fp32_enabled` or `ALU_ACC_CTRL_INT8_math_enabled`) after reset. After one, bit 12 of `DstLow` is an `UnpredictableValue()`, separately for every datum, and bits 11 through 0 are 0. Bit 12 matters only when the `Dst` term is not shifted (its exponent is the common exponent), where it can round the term up. Software that mixes 32-bit and 16-bit `Dst` accumulation should expect 16-bit results that occasionally differ by one unit in the last place of the 10-bit accumulator. This holds on both Wormhole and Blackhole, whose lanes keep these bits the same way.

## Differences on Wormhole

The same model describes Wormhole, with these differences:

* Every `Src` datum first goes through `TruncateSrc`, as the instruction pages show.
* The normalization of an accumulator value of exactly -1 (one unit in the 23rd fractional place, possible only with `ALU_ACC_CTRL_Fp32_enabled`) is wrong, as shown in the model: the result is -2<sup>4</sup> times 2 to the power of (the common exponent - 127), not -2<sup>-23</sup> times that.
* `ALU_ROUNDING_MODE_GS_LF` changes the multiplier inputs, and is not described here; the model assumes it is clear (setting it is `UnsupportedFunctionality` on both chips).

## Quasar

On Quasar, the lanes work differently: each product is rounded half up as it is aligned to its lane's largest exponent, each lane's sum and the `Dst` datum are rounded to nearest even as they are aligned to the common exponent, and the final sum is rounded to nearest even once more. The functions below are the steps, as the Quasar instruction pages use them, and `QuasarMatrixDatum` at the end puts them together for one output datum; they cover `ALU_ACC_CTRL_INT8_math_enabled` and `MXFP4_2x` as well. Exponent codes 0x1FD, 0x1FE and 0x1FF stand for negative infinity, positive infinity and NaN past the 8-bit range.

```c
// The 8-bit multiplier slice of a 10-bit mantissa: the hidden bit and the top seven bits, or with Low
// (the low-slice fidelity phases) the low three bits at the top of the slice.
uint8_t QuasarMulSlice(uint10_t Man, bool Low) {
  return Low ? (Man & 7) << 5 : 0x80 | (Man >> 3);
}

// Max - Exp as a shift, capped at 31 (or 15 for the MXFP4_2x products).
uint5_t QuasarCapShift(uint9_t Max, uint9_t Exp, bool Mx) {
  uint9_t d = Max - Exp;
  if (Mx) {
    return (d >> 4) ? 15 : d & 15;
  }
  return (d >> 5) ? 31 : d & 31;
}

// A product's exponent: the sum of the operands' biased exponents, 0 if either is 0 (or zero-flagged).
// An operand whose exponent is all ones (0x1F, or 0xFF with 8-bit exponents) is an infinity or NaN, and
// the product's exponent becomes the code 0x1FC | (BSpecial << 1) | ASpecial instead.
struct QuasarProductExponent {
  uint9_t Sum;
  uint9_t Code;
  bool InfTimesZero;
};
QuasarProductExponent QuasarProductExp(uint8_t ExpA, uint8_t ExpB, bool ZeroA, bool ZeroB, bool Exp8) {
  uint8_t a = ZeroA ? 0 : ExpA;
  uint8_t b = ZeroB ? 0 : ExpB;
  uint8_t AllOnes = Exp8 ? 0xff : 0x1f;
  bool ASpecial = a == AllOnes;
  bool BSpecial = b == AllOnes;
  QuasarProductExponent r;
  r.Sum = (a == 0 || b == 0) ? 0 : a + b;
  r.Code = (ASpecial || BSpecial) ? 0x1fc | (BSpecial << 1) | ASpecial : r.Sum;
  r.InfTimesZero = (ASpecial && b == 0) || (BSpecial && a == 0);
  return r;
}

// The leading-sign count of a 31-bit two's complement value, less one (0 for a value that needs every bit).
unsigned QuasarLeadingSignsLessOne(uint31_t v) {
  uint32_t x = ((v >> 1) ^ v) & 0x3fffffff;
  unsigned z = std::countl_zero(x) - 2;
  if (v == 0x7fffffff) return 29;
  return (z <= 1 || z >= 30) ? 0 : z - 1;
}

// What the instruction tells the lanes: MVMUL, GAPOOL and GMPOOL are sums of products; ELWADD and
// ELWSUB add; ELWMUL is neither. Exp8: the operands have 8-bit exponents (SrcA BF16, TF32 or
// MXFP4_2x_B); Fp32 and Int8: ALU_ACC_CTRL_Fp32_enabled and ALU_ACC_CTRL_INT8_math_enabled; Mx:
// MXFP4_2x, where each lane also multiplies eight pairs of halves; Accum: an elementwise instruction's
// AddDst.
struct QuasarLaneControl {
  bool SumOfProducts;
  bool Add;
  bool Exp8;
  bool Fp32;
  bool Int8;
  bool Mx;
  uint2_t FidelityPhase;
  bool Accum;
};

// A Dst datum on its way into the lanes, in FP32 layout (a 16-bit Dst gives no low mantissa bits).
struct QuasarDst {
  uint1_t Sign;
  uint8_t Exp;
  uint10_t Man;
  uint13_t Lo;
};

// One lane's sum of products before the lanes and Dst agree on an exponent: its largest product
// exponent rebiased to the result's bias (or a special code), whether that fell below the range (the
// sum is then dropped), the sum in 21 bits of two's complement, and whether every product (and on r0
// the Dst datum) is -0.
struct QuasarLaneFront {
  uint9_t Exp;
  bool Underflow;
  uint21_t Sum;
  bool NegZero;
};

// One multiplier pair as a lane sees it: each operand's exponent, the 8-bit slice of its mantissa that
// the fidelity phase multiplies (QuasarMulSlice), its whole 10-bit mantissa, its sign, and its zero
// flags. A lane takes an operand's zero flag twice: on the exponent side (ExpZeroA, ExpZeroB: the
// exponent reads as 0) and on the mantissa side (ZeroA, ZeroB: the mantissa and sign read as 0, and the
// product is zero). A Src datum's flag is the same on both sides; they differ only for an MXFP4_2x SrcA
// with a SrcB that is not MXFP4_2x. A zero-flagged operand's other fields are whatever the register held.
struct QuasarPair {
  uint8_t ExpA, ExpB;
  uint8_t SliceA, SliceB;
  uint10_t ManA, ManB;
  uint1_t SignA, SignB;
  bool ZeroA, ZeroB;
  bool ExpZeroA, ExpZeroB;
};

// One pair of MXFP4_2x halves: as QuasarPair, with a 1-bit mantissa (the multiplier takes it whole).
struct QuasarFp4Pair {
  uint8_t ExpA, ExpB;
  uint1_t ManA, ManB;
  uint1_t SignA, SignB;
  bool ZeroA, ZeroB;
  bool ExpZeroA, ExpZeroB;
};

// One lane's eight pairs p (and with Mx, eight pairs of halves q), and the Dst datum d it accumulates
// into, to the lane's sum. R1 says the lane is r1, which takes pairs 8 through 15. ELWADD and ELWSUB
// present SrcA as pair 0 and SrcB as pair 1, and add them instead of multiplying.
QuasarLaneFront QuasarLaneFrontOf(QuasarLaneControl c, bool R1, QuasarPair p[8], QuasarFp4Pair q[8],
                                  QuasarDst d) {
  bool Elw = !c.SumOfProducts;
  bool Int8Mul = c.Int8 && !c.Add;
  // The products' exponents, their maximum, and inf * 0. An Int8 multiply's maximum is fixed at 32.
  uint9_t EMax = 0;
  uint9_t MxEMax = 0;
  bool InfTimesZero = false;
  for (unsigned i = 0; i < 8; ++i) {
    QuasarProductExponent e = QuasarProductExp(p[i].ExpA, p[i].ExpB, p[i].ExpZeroA, p[i].ExpZeroB, c.Exp8);
    if (!p[i].ZeroA && !p[i].ZeroB && (p[i].ExpZeroA || p[i].ExpZeroB) && !Int8Mul && !(c.Add && i < 2)) {
      // The lane keeps its previous product exponent for this pair
      UnsupportedFunctionality();
    }
    if (e.Sum > EMax) EMax = e.Sum;
    InfTimesZero = InfTimesZero || e.InfTimesZero;
    QuasarProductExponent m = QuasarProductExp(q[i].ExpA, q[i].ExpB, q[i].ExpZeroA, q[i].ExpZeroB, c.Exp8);
    if (c.Mx) {
      if (m.Sum > MxEMax) MxEMax = m.Sum;
      InfTimesZero = InfTimesZero || m.InfTimesZero;
    }
  }
  if (c.Mx && MxEMax >= EMax) EMax = MxEMax;
  if (InfTimesZero) EMax = 0x1ff;
  if (Int8Mul) EMax = 32;

  // Each product (or ELWADD addend, as 2.14), shifted to the lane's maximum with one bit below, rounded
  // half up, and added with its sign. A product is zero if its exponent is 0 or an operand is
  // zero-flagged, and -0 if it is zero and the operands' signs differ.
  uint21_t Sum = 0;
  bool AnyNan = false, AnyNanWhole = false;
  bool SomePos = false, SomeNeg = false, SomePosWhole = false, SomeNegWhole = false;
  bool AllNegZero = true, AllFlagged = true;
  bool NegZero0 = false, NegZero1 = false;
  for (unsigned i = 0; i < 8; ++i) {
    QuasarProductExponent e = QuasarProductExp(p[i].ExpA, p[i].ExpB, p[i].ExpZeroA, p[i].ExpZeroB, c.Exp8);
    bool Flagged = p[i].ZeroA || p[i].ZeroB;
    uint9_t Code = Flagged ? 0 : e.Code;
    bool Zero = Code == 0;
    uint8_t SliceA = p[i].ZeroA ? 0 : p[i].SliceA;
    uint8_t SliceB = p[i].ZeroB ? 0 : p[i].SliceB;
    uint10_t ManA = p[i].ZeroA ? 0 : p[i].ManA;
    uint10_t ManB = p[i].ZeroB ? 0 : p[i].ManB;
    bool SignA = !p[i].ZeroA && p[i].SignA;
    bool SignB = !p[i].ZeroB && p[i].SignB;
    bool InfNanA = (Code >> 2) == 0x7f && (Code & 1);
    bool InfNanB = (Code >> 2) == 0x7f && ((Code >> 1) & 1);
    bool Negative = SignA != SignB && !Zero;
    bool NegZero = Zero && SignA != SignB;
    // A NaN: for a product, by the slice the phase multiplies; for an ELWADD addend, by the whole mantissa
    AnyNan = AnyNan || (InfNanA && (SliceA & 0x7f)) || (InfNanB && (SliceB & 0x7f));
    AnyNanWhole = AnyNanWhole || (InfNanA && ManA) || (InfNanB && ManB);
    if (InfNanA || InfNanB) {
      if (Negative) SomeNeg = true; else SomePos = true;
      if (SignA != SignB) SomeNegWhole = true; else SomePosWhole = true;
    }
    AllNegZero = AllNegZero && NegZero;
    AllFlagged = AllFlagged && Flagged;
    if (i == 0) NegZero0 = NegZero;
    if (i == 1) NegZero1 = NegZero;
    uint16_t m;
    if (c.Add && !c.Int8) {
      m = (Zero || i >= 2) ? 0 : 0x4000 | ((i == 0 ? ManA : ManB) << 4);
    } else {
      m = Zero ? 0 : SliceA * SliceB;
    }
    uint17_t x = ((uint17_t)m << 1) >> QuasarCapShift(EMax, Code, false);
    uint17_t r = (x + 1) >> 1;
    Sum = Negative ? Sum - r : Sum + r;
  }

  // With Mx, the products of the halves' 2-bit significands at bits 8 through 5, aligned to the lane's
  // maximum (the shift capped at 15) with one bit below, rounded half up, summed in 14 bits, and added to
  // the lane's sum at bit 7.
  uint14_t MxSum = 0;
  if (c.Mx) {
    for (unsigned i = 0; i < 8; ++i) {
      uint9_t Code = QuasarProductExp(q[i].ExpA, q[i].ExpB, q[i].ExpZeroA, q[i].ExpZeroB, c.Exp8).Code;
      bool Zero = Code == 0;
      uint2_t ManA = q[i].ZeroA ? 0 : 2 | q[i].ManA;
      uint2_t ManB = q[i].ZeroB ? 0 : 2 | q[i].ManB;
      bool SignA = !q[i].ZeroA && q[i].SignA;
      bool SignB = !q[i].ZeroB && q[i].SignB;
      bool InfNanA = (Code >> 2) == 0x7f && (Code & 1);
      bool InfNanB = (Code >> 2) == 0x7f && ((Code >> 1) & 1);
      bool Negative = SignA != SignB && !Zero;
      AnyNan = AnyNan || (InfNanA && (ManA & 1)) || (InfNanB && (ManB & 1));
      if (InfNanA || InfNanB) {
        if (Negative) SomeNeg = true; else SomePos = true;
      }
      AllNegZero = AllNegZero && Zero && SignA != SignB;
      uint9_t m = Zero ? 0 : (ManA * ManB) << 5;
      uint10_t x = ((uint10_t)m << 1) >> QuasarCapShift(EMax, Code, true);
      uint10_t r = (x + 1) >> 1;
      MxSum = Negative ? MxSum - r : MxSum + r;
    }
  }
  if (AllFlagged) Sum = 0;
  if (c.Mx) Sum += MxSum << 7;

  // Infinities and NaN. ELWADD and ELWSUB: inf - inf, or a NaN by its whole mantissa. Otherwise: a NaN
  // by the multiplied slice, inf * 0, or infinite products of both signs.
  bool Nan = c.Add ? (SomePosWhole && SomeNegWhole) || AnyNanWhole
                   : AnyNan || (SomePos && SomeNeg) || EMax == 0x1ff;
  bool Inf = !Nan && (SomePos || SomeNeg);
  // The rebias, to the result's bias, less 8 or 16 for the low-slice fidelity phases. Below 0 is an
  // underflow.
  uint2_t Phase = c.Int8 ? 0 : c.FidelityPhase;
  int Bias = (c.Fp32 && !c.Exp8) ? 97 : (c.Fp32 || c.Exp8) ? -127 : -15;
  int Fidelity = Phase == 3 ? 16 : Phase != 0 ? 8 : 0;
  uint10_t EAdj = Nan ? 0x1ff : Inf ? (SomePos ? 0x1fe : 0x1fd) : EMax + Bias - Fidelity;
  QuasarLaneFront f;
  f.Exp = ((EAdj >> 9) || EMax == 0) ? 0 : EAdj;
  f.Underflow = (EAdj >> 9) && EMax != 0;
  f.Sum = Sum;
  // A zero Dst: exponent 0 (but for Int8), or an elementwise instruction that does not accumulate. The
  // result can be -0 only if every product (of both lanes) is -0, and so is Dst.
  bool DstZero = (!c.Int8 && d.Exp == 0) || (Elw && !c.Accum);
  bool DstNegZero = DstZero && d.Sign;
  if (c.Int8 || !DstZero) {
    f.NegZero = false;
  } else if (c.SumOfProducts) {
    f.NegZero = AllNegZero && (R1 || DstNegZero);
  } else {
    f.NegZero = !R1 && NegZero0 && (!c.Add || NegZero1) && (!c.Accum || DstNegZero);
  }
  return f;
}

// Dst as the lanes add it: sign, exponent and a 24-bit significand (hidden bit, ten mantissa bits and,
// with Fp32 or Int8, the low 13). A zero Dst (exponent 0, or an elementwise instruction that does not
// accumulate) is +0 here; its sign reaches the result only through the lanes' NegZero. Int8 reads Dst
// as sign-magnitude, its magnitude in the exponent and mantissa fields.
struct QuasarDstTerm {
  uint1_t Sign;
  uint8_t Exp;
  uint24_t Man;
};
QuasarDstTerm QuasarDstOperand(QuasarLaneControl c, QuasarDst d) {
  bool Zero = (!c.Int8 && d.Exp == 0) || (!c.SumOfProducts && !c.Accum);
  uint13_t Lo = (c.Fp32 || c.Int8) ? d.Lo : 0;
  QuasarDstTerm r;
  r.Sign = Zero ? 0 : d.Sign;
  r.Exp = Zero ? 0 : d.Exp;
  r.Man = Zero ? 0 : (!c.Int8 << 23) | (d.Man << 13) | Lo;
  return r;
}

// The exponent the lanes and Dst align to (the largest of the three), and the result's exponent: that
// one, or a special code. Infinities of both signs, or a NaN anywhere, give NaN.
struct QuasarExponents {
  uint9_t Common;
  uint9_t Result;
};
QuasarExponents QuasarCommonExponent(QuasarLaneControl c, uint9_t E0, uint9_t E1, QuasarDst d) {
  QuasarDstTerm t = QuasarDstOperand(c, d);
  uint9_t DExp = t.Exp;
  bool DstSpecial = (c.Fp32 || c.Exp8) ? t.Exp == 0xff : t.Exp == 0x1f;
  bool DstNan = DstSpecial && (t.Man & 0x7fffff) != 0;
  bool DstInf = DstSpecial && (t.Man & 0x7fffff) == 0;
  bool PosInf = E0 == 0x1fe || E1 == 0x1fe || (DstInf && t.Sign == 0);
  bool NegInf = E0 == 0x1fd || E1 == 0x1fd || (DstInf && t.Sign == 1);
  bool Nan = E0 == 0x1ff || E1 == 0x1ff || DstNan || (PosInf && NegInf);
  QuasarExponents r;
  r.Common = (E1 > E0 && E1 > DExp) ? E1 : (E0 > DExp) ? E0 : DExp;
  r.Result = Nan ? 0x1ff : NegInf ? 0x1fd : PosInf ? 0x1fe : r.Common;
  return r;
}

// A lane's sum shifted to the common exponent in a 30-bit field. The bits below the result's
// precision are cut (16-bit Dst: everything below bit 9), and only the round-to-nearest-even increment
// is kept, to be added in the final sum. An underflowed lane gives 0; Int8 sums are not shifted.
struct QuasarAligned {
  uint30_t Sum;
  bool RoundUp;
};
QuasarAligned QuasarAlignLaneSum(QuasarLaneControl c, QuasarLaneFront f, uint9_t Common) {
  bool KeepLow = c.Fp32 || c.Int8;
  uint42_t Wide = (f.Underflow || c.Int8) ? 0 : (uint42_t)f.Sum << 21;
  unsigned n = QuasarCapShift(Common, f.Exp, false);
  uint42_t x = (Wide >> 41) ? ~(~Wide >> n) : Wide >> n; // Arithmetic shift
  QuasarAligned r;
  r.RoundUp = KeepLow ? ((x >> 11) & 1) && ((x & 0x7ff) || ((x >> 12) & 1))
                      : ((x >> 20) & 1) && ((x & 0xfffff) || ((x >> 21) & 1));
  r.Sum = c.Int8 ? ((f.Sum >> 20) ? f.Sum | 0x3fe00000 : f.Sum)
                 : ((x >> 21) << 9) | (KeepLow ? (x >> 12) & 0x1ff : 0);
  return r;
}

// The final sum on r0: its own sum, r1's, and Dst aligned to the common exponent (rounded to nearest
// even on its magnitude), added once in 33 bits with the three rounding increments. r1 marks "all my
// products are -0" by sending a sum of 1 at exponent 0, which r0 cannot tell from a real sum of 1
// there. The top bit of the result is its sign, set for a -0.
uint33_t QuasarAccumulate(QuasarLaneControl c, QuasarLaneFront f0, QuasarLaneFront f1, QuasarDst d,
                          uint9_t Common, uint9_t ResultExp) {
  bool Sop = c.SumOfProducts;
  bool KeepLow = c.Fp32 || c.Int8;
  QuasarDstTerm t = QuasarDstOperand(c, d);
  QuasarAligned a0 = QuasarAlignLaneSum(c, f0, Common);
  QuasarAligned a1 = QuasarAlignLaneSum(c, f1, Common);
  uint30_t S1 = !Sop ? 0 : f1.NegZero ? 1 : a1.Sum;
  bool S1NegZero = Sop && f1.Exp == 0 && S1 == 1;
  bool NegZero = f0.NegZero && (S1NegZero || !Sop) && ResultExp == 0;
  uint50_t Dx = c.Int8 ? 0 : ((uint50_t)t.Man << 25) >> QuasarCapShift(Common, t.Exp, false);
  uint26_t Dg = ((Dx >> 25) << 1) | (((Dx >> 24) & 1) && (((Dx >> 25) & 1) || (Dx & 0xffffff)));
  bool DRound = KeepLow ? Dg & 1 : ((Dg >> 9) & 1) && (((Dg >> 10) & 1) || (Dg & 0x1ff));
  uint33_t DMag = c.Int8 ? ((uint33_t)t.Exp << 23) | (t.Man & 0x7fffff) : (Dg >> 1) & 0xffffff;
  uint33_t DOnes = t.Sign ? ~DMag : DMag;
  uint33_t DTerm = KeepLow ? DOnes : DOnes & 0x1fffffe00;
  unsigned Inc = (t.Sign != DRound) + a0.RoundUp + (Sop && a1.RoundUp);
  uint33_t RoundIn = KeepLow ? Inc : Inc << 9;
  uint30_t S1Term = (S1 & 0x3ffffffe) | ((S1 & 1) != S1NegZero);
  uint33_t A0 = (a0.Sum >> 29) ? a0.Sum | 0x1c0000000 : a0.Sum;
  uint33_t A1 = (S1Term >> 29) ? S1Term | 0x1c0000000 : S1Term;
  uint33_t Sum = A0 + A1 + DTerm + RoundIn;
  return ((NegZero || (Sum >> 32)) ? 0x100000000 : 0) | (Sum & 0xffffffff);
}

// The last step: normalize the 33-bit sum (sign at the top) and round it once to nearest even, to 23,
// 10 (FP16) or 7 (BF16) mantissa bits; E is the result's exponent or a special code. A result exponent
// of 0 or below is a zero of the sum's sign, one that reaches 255 (31 for FP16) an infinity; a special
// code becomes an infinity or the one NaN, +0x7FFFFFFF. With INT8_math_enabled the sum is instead given
// as sign-magnitude int32, saturated. The result is in FP32 layout.
uint32_t QuasarNormalize(bool Fp32, bool Exp8Operands, bool Int8, uint33_t Sum, uint9_t E) {
  bool Exp8 = Fp32 || Exp8Operands;
  uint1_t Sign = Sum >> 32;
  uint32_t Mag = Sign ? 0 - (uint32_t)Sum : (uint32_t)Sum;
  if (Int8) {
    return (Sign << 31) | ((Mag >> 31) ? 0x7fffffff : Mag & 0x7fffffff);
  }
  bool HasExp = E != 0;
  unsigned Ls = HasExp ? QuasarLeadingSignsLessOne(Sum & 0x7fffffff) : 0;
  uint30_t Sm = (HasExp ? Mag & 0x3fffffff : 0) << Ls;
  bool Short = HasExp && !(Sm >> 29);
  if (Short) Sm <<= 1;
  int Eadj = 6 - Ls - Short;
  unsigned Pos = Fp32 ? 6 : Exp8 ? 22 : 19;
  uint30_t One = 1 << Pos;
  bool RoundUp = ((Sm >> (Pos - 1)) & 1) && (((Sm >> Pos) & 1) || (Sm & ((One >> 1) - 1)));
  uint40_t Kept = ((uint40_t)E << 30) | (Sm & ~(One - 1));
  uint40_t R = Kept + (RoundUp ? One : 0) + ((uint40_t)Eadj << 30);
  uint10_t Top = R >> 30;
  bool Overflow = Exp8 ? ((Top >> 8) & 3) == 1 : ((Top >> 5) & 3) == 1;
  bool Nonzero = Sm != 0 && !(Top >> 9) && (Exp8 ? (Top & 0x1ff) != 0 : (Top & 0x3f) != 0);
  uint32_t Packed = !Nonzero ? 0 : Overflow ? 0xffffffff : (uint32_t)(R >> 6);
  uint8_t RExp = (!((Kept >> 29) & 1) && ((R >> 29) & 1)) ? 0x80 : Packed >> 24;
  bool ToInf = Exp8 ? RExp == 0xff : RExp >= 31;
  bool IsNan = E == 0x1ff;
  bool IsInf = E == 0x1fe || E == 0x1fd;
  uint8_t AllOnes = Exp8 ? 0xff : 0x1f;
  uint1_t RSign = IsNan ? 0 : IsInf ? E == 0x1fd : Sign;
  uint8_t RExp2 = (IsNan || IsInf) ? AllOnes : (ToInf ? 0xff : RExp) & AllOnes;
  uint23_t ManMask = Fp32 ? 0x7fffff : Exp8 ? 0x7f0000 : 0x7fe000;
  uint23_t RMan = IsNan ? 0x7fffff : (IsInf || ToInf) ? 0 : Packed & ManMask;
  return RExp2 == 0 ? RSign << 31 : (RSign << 31) | (RExp2 << 23) | RMan;
}

// One output datum, in FP32 layout, from its 16 multiplier pairs p (and with Mx, 16 pairs of halves q)
// and the Dst datum d it accumulates into. Lane r0 takes pairs 0 through 7 and r1 pairs 8 through 15;
// an elementwise instruction uses r0's first two pairs only. Each lane aligns its products to its own
// largest exponent, rounding each half up, and sums them; the lanes and Dst agree on one exponent; r0
// adds both lanes' sums and Dst, each aligned to it and rounded to nearest even; and the sum is
// normalized and rounded to nearest even once more. So a sum of products is rounded in three places,
// and the result depends on how the products split between the lanes.
uint32_t QuasarMatrixDatum(QuasarLaneControl c, QuasarPair p[16], QuasarFp4Pair q[16], QuasarDst d) {
  QuasarPair p0[8], p1[8];
  QuasarFp4Pair q0[8], q1[8];
  for (unsigned i = 0; i < 8; ++i) {
    p0[i] = p[i];
    p1[i] = p[8 + i];
    q0[i] = q[i];
    q1[i] = q[8 + i];
  }
  QuasarLaneFront f0 = QuasarLaneFrontOf(c, false, p0, q0, d);
  QuasarLaneFront f1 = {0, false, 0, false};
  if (c.SumOfProducts) {
    f1 = QuasarLaneFrontOf(c, true, p1, q1, d);
  }
  QuasarExponents e = QuasarCommonExponent(c, f0.Exp, f1.Exp, d);
  uint33_t Sum = QuasarAccumulate(c, f0, f1, d, e.Common, e.Result);
  return QuasarNormalize(c.Fp32, c.Exp8, c.Int8, Sum, e.Result);
}
```
