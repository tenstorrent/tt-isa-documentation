# Vector Unit MAD arithmetic

The MAD sub-unit of the [Vector Unit (SFPU)](VectorUnit.md) computes FP32 `a * b + c` for [`SFPMAD`](SFPMAD.md) (and so `SFPADD` and `SFPMUL`), [`SFPADDI`](SFPADDI.md), [`SFPMULI`](SFPMULI.md), [`SFPLUT`](SFPLUT.md) and [`SFPLUTFP32`](SFPLUTFP32.md). On Blackhole, the Baby RISCV [`fmadd.s` family](../BabyRISCV/InstructionSet.md) computes the same way. Blackhole and Quasar have the same design; Wormhole has its own.

The result is not `a * b + c` rounded once. The product is exact, then cut to 27 bits and a sticky bit, so a sum that cancels the product's top bits sees the bits cut from it only as that sticky bit, and a `c` far below the product is dropped rather than rounded. The two terms are aligned to the larger exponent and added once, and the sum is rounded once, to nearest with ties to even. Beyond that:

* Denormal inputs are zero.
* If `a * b` on its own would overflow, it is infinity, even if `a * b + c` would be finite. On Wormhole and Quasar, such a product added to an infinity of the opposite sign gives NaN; on Blackhole, it gives that infinity.
* If `a * b` on its own would underflow, it is exactly zero.
* On Blackhole and Quasar, a result below the normal range is a zero of its sign, and every NaN is `0x7fc00000`. On Wormhole, a result below the normal range is `+0`, as is every zero result, and a NaN has the least significant bit of its mantissa set. The model also gives a Wormhole NaN's other bits and sign as the hardware computes them, but software must not rely on those.

## Functional model

```c
uint32_t MAD(uint32_t a, uint32_t b, uint32_t c, bool SignOfProduct) {
  // Operand classes: an exponent of 0 is zero (so a denormal is zero), an exponent of 255 an infinity or a NaN
  uint8_t ExpA = (a >> 23) & 0xff;
  uint8_t ExpB = (b >> 23) & 0xff;
  uint8_t ExpC = (c >> 23) & 0xff;
  bool AZero = ExpA == 0;
  bool BZero = ExpB == 0;
  bool CZero = ExpC == 0;
  bool AInf = (a & 0x7fffffff) == 0x7f800000;
  bool BInf = (b & 0x7fffffff) == 0x7f800000;
  bool CInf = (c & 0x7fffffff) == 0x7f800000;
  bool ANaN = (a & 0x7fffffff) > 0x7f800000;
  bool BNaN = (b & 0x7fffffff) > 0x7f800000;
  bool CNaN = (c & 0x7fffffff) > 0x7f800000;
  uint1_t MulSign = (a ^ b) >> 31;
  uint1_t CSign = c >> 31;

  // The product's exponent: below 0, the product is zero; 255 or more, it saturates at 255
  int32_t MulExpRaw = ExpA + ExpB - 127;
  bool MulZero = AZero || BZero || MulExpRaw < 0;
  uint8_t MulExp = MulZero ? 0 : MulExpRaw > 255 ? 255 : MulExpRaw;

  // Specials. A product that saturated counts as an infinity, but on Blackhole not against an infinity c.
  bool MulNaN = ANaN || BNaN || (AZero && BInf) || (AInf && BZero);
  bool MulInf = AInf || BInf || MulExp == 255;
  bool OppositeInf = (AInf || BInf || (MulExp == 255 && TTArchitecture != Blackhole)) && CInf && MulSign != CSign;
  bool MadNaN = MulNaN || CNaN || OppositeInf;
  bool MadInf = ((MulInf && !MulNaN) || CInf) && !MadNaN;
  uint1_t InfSign = CInf ? CSign : MulSign;
  bool ZeroRes = MulZero && CZero;

  // Alignment to the larger exponent. The product is kept to 27 bits and a sticky bit, c gets three more bits, and
  // a shift of 32 or more is 31. The sticky bit of a shifted value is set only if the bits shifted out and the bits
  // kept are both nonzero.
  uint8_t MaxExp = MulExp > ExpC ? MulExp : ExpC;
  uint8_t ShiftMul = MaxExp - MulExp;
  uint8_t ShiftC = MaxExp - ExpC;
  uint32_t MulShift = (MulZero || ShiftMul >= 32) ? 31 : ShiftMul;
  uint32_t CShift = ShiftC >= 32 ? 31 : ShiftC;
  uint24_t ManA = AZero ? 0 : 0x800000 | (a & 0x7fffff);
  uint24_t ManB = BZero ? 0 : 0x800000 | (b & 0x7fffff);
  uint24_t ManC = CZero ? 0 : 0x800000 | (c & 0x7fffff);
  uint48_t Prod = uint64_t(ManA) * ManB;
  uint28_t ProdCut = ((Prod >> 21) << 1) | ((Prod & 0x1fffff) != 0);
  uint27_t PaddedC = ManC << 3;
  uint28_t AlignedMul = ProdCut >> MulShift;
  uint27_t AlignedC = PaddedC >> CShift;
  if ((ProdCut & ((1u << MulShift) - 1)) != 0 && AlignedMul != 0) AlignedMul |= 1;
  if ((PaddedC & ((1u << CShift) - 1)) != 0 && AlignedC != 0) AlignedC |= 1;

  // One addition
  int32_t SignedMul = MulSign ? -int32_t(AlignedMul) : int32_t(AlignedMul);
  int32_t SignedC = CSign ? -int32_t(AlignedC) : int32_t(AlignedC);
  int32_t Sum = SignedMul + SignedC;
  bool Negative = Sum < 0;
  uint29_t Magnitude = Negative ? -Sum : Sum;

  // Normalize, then round to nearest even
  uint25_t Rounded = 0;
  int32_t ExpCorr = 0;
  if (TTArchitecture == Wormhole) {
    // A sum that carried one or two places is shifted right with a sticky bit that misses the higher of two dropped
    // bits when the sum carried two places but not one (a design bug); otherwise it is shifted left.
    int32_t ShiftR = (Magnitude >> 28) ? 2 : (Magnitude >> 27) ? 1 : 0;
    int32_t ShiftL = (Magnitude >> 27) ? 0 : std::countl_zero(uint32_t(Magnitude)) - 5;
    bool StickyR = (Magnitude & 1) || ((Magnitude >> 27) & (Magnitude >> 1) & 1) ||
                   ((Magnitude >> 28) & (Magnitude >> 2) & 1);
    uint29_t Norm = (Magnitude >> 26) ? (((Magnitude >> 1) >> ShiftR) << 1) | StickyR : Magnitude << ShiftL;
    bool RoundUp = ((Norm >> 2) & 1) && (Norm & 0xb);
    Rounded = (Norm >> 3) + RoundUp;
    ExpCorr = MaxExp + ShiftR - ShiftL + (Rounded >> 24);
  } else {
    // A result below the normal range stops one place short of normal
    int32_t ShiftL = Magnitude == 0 ? 0 : std::countl_zero(uint32_t(Magnitude)) - 3;
    bool Subnormal = MaxExp + 2 == ShiftL;
    uint29_t Norm = Magnitude << (Subnormal ? ShiftL - 1 : ShiftL);
    bool RoundUp = ((Norm >> 4) & 1) && (Norm & 0x2f);
    Rounded = (Norm >> 5) + RoundUp;
    ExpCorr = MaxExp + 2 - ShiftL + ((Rounded >> (Subnormal ? 23 : 24)) & 1);
  }

  // The result
  bool AddZero = Magnitude == 0;
  bool Overflow = ExpCorr >= 255 && !AddZero && !ZeroRes;
  uint8_t FinalExp = (ExpCorr < 0 || AddZero || ZeroRes) ? 0 : ExpCorr > 255 ? 255 : ExpCorr;
  uint8_t Exp = (MadNaN || MadInf) ? 255 : FinalExp;
  uint32_t Man = (FinalExp == 0 || MadInf || Overflow) ? 0 : Rounded & 0x7fffff;
  uint1_t Sign;
  if (TTArchitecture == Wormhole) {
    // A NaN has bit 0 set and the rest as computed, and the sign of c if only c is NaN. A zero is +0, and so is a
    // result below the normal range.
    Man |= MadNaN;
    uint1_t NaNSign = (CNaN && !MulNaN) ? CSign : MulSign;
    Sign = MadNaN ? NaNSign : MadInf ? InfSign : Negative && FinalExp != 0;
  } else {
    // A NaN is 0x7fc00000. A zero is -0 only if the product and c are both negative, and a result below the normal
    // range is a zero of its sign. With SignOfProduct, the result has the product's sign.
    if (MadNaN) Man = 0x400000;
    Sign = MadNaN ? 0 : MadInf ? InfSign : SignOfProduct ? MulSign : AddZero ? MulSign & CSign : Negative;
  }
  return (uint32_t(Sign) << 31) | (uint32_t(Exp) << 23) | Man;
}
```

`SignOfProduct` is set only by Quasar's `SFPMULI`.

## Sticky flags

On Quasar, each `MAD` also reports to the Vector Unit's [sticky flags](VectorUnit.md#sticky-flags), in terms of the functional model's values:

* NaN: `MadNaN`, so the result is NaN.
* Infinity: the result is infinite (`MadInf`, or `Overflow` without `MadNaN`).
* Overflow: the result is infinite and none of `a`, `b` and `c` is (`AInf`, `BInf` and `CInf` all `false`). This covers a product whose exponent saturated as well as a sum that overflowed.
* Denormal: `Exp` is 0 and either `Rounded` is nonzero or the product of two nonzero operands fell just below the normal range: `!AZero && !BZero && ExpA + ExpB` between 105 and 126. Either way the result is a zero, of the sign the model gives.
