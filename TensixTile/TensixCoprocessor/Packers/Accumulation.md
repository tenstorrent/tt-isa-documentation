# Accumulation

This document describes Wormhole and Blackhole, but for its [Quasar](#quasar) section.

If a packer's `Pack_L1_Acc` configuration field is set, then rather than overwriting L1, the packer performs `L1 += Datum` for each datum it writes, using the [near-memory accumulate](../../L1.md) functionality of L1. The addition happens in L1's access port, after all of the packer's [format conversions](FormatConversion.md), and so it operates on datums in the final L1 output format.

When a packer [pads](OutputAddressGenerator.md#output-alignment) its final 16 bytes with zeroes, the padding is accumulated as well: every L1 datum covered by the padding has +0 added to it. This leaves most values as they were, but the rules below still apply to them (for example, -0 becomes +0, and denormals become zero). The zeros a `PACR` with `ZeroWrite` packs are accumulated the same way.

The output format (`Out_data_format`) selects the addition: FP32 datums are added as FP32, FP16 datums as FP16, BF16 datums as BF16, and INT32 datums as sign-magnitude INT32. On Blackhole, INT8 datums are added as sign-magnitude INT8, or as UINT8 when `Read_unsigned` is set. Every other output format is added as though each aligned group of 4 bytes of the packer's output were one FP32 value, which does not sum the datums: this includes FP8, INT16, INT8 on Wormhole, and the BFP formats. On Blackhole, `Pack_L1_Acc` with a BFP output format is `UndefinedBehavior`. The exponent section of a BFP output is not accumulated; it is written as usual.

On Blackhole, each configuration context has its own `Pack_L1_Acc` (word 3 of `THCON_SEC0_REG1`, `THCON_SEC0_REG8`, `THCON_SEC1_REG1` or `THCON_SEC1_REG8`), and a `PACR` uses the one of the context it reads; on Wormhole, each packer has its own.

## Accumulating into the same 16 bytes again

On Wormhole, L1 performs a packer's accumulate as a read followed a few cycles later by a write of the sum, and doesn't hold back other requests for the same 16 bytes in between (unless bit 5 of `RISCV_DEBUG_REG_DBG_FEATURE_DISABLE` is set). So if a packer write reaches a 16-byte L1 word while an earlier accumulate into that word is still in progress, one of the two is lost, so the word's contents are `UnpredictableValue`: in practice a second accumulate adds its datums to the old value, so the earlier accumulate's datums disappear, and a plain write is overwritten by the earlier accumulate's sum.

With one packer, this happens when a `PACR` writes a word that the end of that packer's previous `PACR` also wrote. For example, back-to-back `PACR`s with `Last` set, each packing one row of 16 BF16 datums (two 16-byte words) to the same address, lose every other accumulation, and a `PACR` without `Pack_L1_Acc` right behind them can be overwritten by the last one's sum. If the previous `PACR` wrote at least four 16-byte words, or a [`STALLWAIT`](../STALLWAIT.md) for the packers separates the two `PACR`s, the earlier accumulate has finished. With several packers, two packers writing the same words at the same time lose accumulations however many words each writes, and a `STALLWAIT` can't separate them within one `PACR`.

A whole tile's `PACR`s write each word once, so packing one tile after another into the same L1 address with accumulation is safe unless each packer writes fewer than four 16-byte words per tile (as with tiles of one or two rows).

On Blackhole, a later request for the same 16 bytes waits until the accumulate has written its sum, so accumulates into the same words can follow each other freely.

## Functional model

For the floating-point output formats, the addition is:

```c
uint32_t FlushDenormal(uint32_t x) {
  // Denormals become zero, keeping their sign
  return (x & 0x7f800000) ? x : (x & 0x80000000);
}

uint32_t L1AccumulateFP32(uint32_t L1, uint32_t Datum) {
  float Sum = std::bit_cast<float>(FlushDenormal(L1)) + std::bit_cast<float>(FlushDenormal(Datum)); // IEEE754 addition, rounding to nearest with ties to even
  if (isnan(Sum)) { return 0x7fc00000; }
  return FlushDenormal(std::bit_cast<uint32_t>(Sum));
}

double BF16ToReal(uint16_t x) {
  bool Sign = x >> 15;
  uint32_t Exp = (x >> 7) & 0xff;
  uint32_t Man = x & 0x7f;
  double Mag;
  if (Exp == 0) { Mag = 0; } // Denormals are treated as zero
  else if (Exp == 255 && Man == 0) { Mag = INFINITY; }
  else { Mag = ldexp(128 + Man, Exp - 134); } // NB: NaN is treated as a finite value with exponent 255
  return Sign ? -Mag : Mag;
}

uint16_t L1AccumulateBF16(uint16_t L1, uint16_t Datum) {
  if ((L1 == 0x7f80 && Datum == 0xff80) || (L1 == 0xff80 && Datum == 0x7f80)) {
    return 0x7fc0; // +Infinity plus -Infinity gives NaN
  }
  bool L1IsNaN = (L1 & 0x7fff) > 0x7f80;
  if (L1IsNaN) {
    // NaN in L1 behaves as a value larger in magnitude than any Datum other than Infinity
    bool DatumIsInf = (Datum & 0x7fff) == 0x7f80;
    return DatumIsInf ? Datum : ((L1 & 0x8000) | 0x7f80);
  }
  double Sum = BF16ToReal(L1) + BF16ToReal(Datum); // Precise enough that only the rounding below matters
  uint16_t Sign = signbit(Sum) << 15;
  if (fabs(Sum) < 0x1p-126) { return Sign; } // Flushed to zero before rounding, not after
  if (isinf(Sum)) { return Sign | 0x7f80; }
  int32_t Exp;
  double Frac = frexp(fabs(Sum), &Exp); // fabs(Sum) == Frac * 2^Exp, 0.5 <= Frac < 1
  uint32_t Man = nearbyint(ldexp(Frac, 8)); // 128 through 256, ties to even
  uint32_t Bits = ((Exp + 126) << 7) + (Man - 128);
  return Sign | (Bits < 0x7f80 ? Bits : 0x7f80);
}

double FP16ToReal(uint16_t x) {
  bool Sign = x >> 15;
  uint32_t Exp = (x >> 10) & 0x1f;
  uint32_t Man = x & 0x3ff;
  double Mag = Exp ? ldexp(1024 + Man, Exp - 25) : 0; // Denormals are treated as zero
  return Sign ? -Mag : Mag;
}

uint16_t L1AccumulateFP16(uint16_t L1, uint16_t Datum) {
  double Sum = FP16ToReal(L1) + FP16ToReal(Datum); // Exact
  uint16_t Sign = signbit(Sum) << 15;
  if (Sum == 0) { return (((L1 >> 10) & 0x1f) >= 30) ? 0x7fff : Sign; }
  if (fabs(Sum) < 0x1p-15) { return Sign | 0x7fff; }
  if (fabs(Sum) < 0x1p-14) { return Sign; }
  int32_t Exp;
  double Frac = frexp(fabs(Sum), &Exp); // fabs(Sum) == Frac * 2^Exp, 0.5 <= Frac < 1
  uint32_t Man = nearbyint(ldexp(Frac, 11)); // 1024 through 2048, ties to even
  uint32_t Bits = ((Exp + 14) << 10) + (Man - 1024);
  return Sign | (Bits < 0x8000 ? Bits : 0x7fff); // Saturate rather than overflow
}
```

Each datum is accumulated independently of its neighbors. For FP16, every bit pattern with a non-zero exponent is a normal value (there are no bit patterns meaning infinity or NaN; see [FP16 bit patterns](../FloatBitPatterns.md#fp16)).

For the integer output formats, the addition is:

```c
int64_t SignMagnitudeToInt(uint32_t x, uint32_t MagnitudeBits) {
  int64_t Mag = x & ((1u << MagnitudeBits) - 1);
  return (x >> MagnitudeBits) & 1 ? -Mag : Mag; // -0 is 0
}

uint32_t L1AccumulateINT32(uint32_t L1, uint32_t Datum) {
  if (TTArchitecture == Blackhole) {
    // A term at the largest magnitude saturates the result, with its sign (the datum's when both are)
    if ((Datum & 0x7fffffff) == 0x7fffffff) { return Datum; }
    if ((L1 & 0x7fffffff) == 0x7fffffff) { return L1; }
  } else if (SignMagnitudeToInt(L1, 31) + SignMagnitudeToInt(Datum, 31) == -0x80000000LL) {
    return 0; // Wormhole: the magnitude 2^31 wraps to zero
  }
  int64_t Sum = SignMagnitudeToInt(L1, 31) + SignMagnitudeToInt(Datum, 31);
  if (Sum > 0x7fffffff) { return 0x7fffffff; } // Saturate to the largest magnitude
  if (Sum < -0x7fffffff) { return 0xffffffff; }
  return Sum < 0 ? 0x80000000 | (uint32_t)-Sum : (uint32_t)Sum; // A zero result is +0
}

// Blackhole only; each byte is accumulated independently of its neighbors
uint8_t L1AccumulateINT8(uint8_t L1, uint8_t Datum) {
  if ((Datum & 0x7f) == 0x7f) { return Datum; } // As for INT32 on Blackhole
  if ((L1 & 0x7f) == 0x7f) { return L1; }
  int64_t Sum = SignMagnitudeToInt(L1, 7) + SignMagnitudeToInt(Datum, 7);
  if (Sum > 0x7f) { return 0x7f; }
  if (Sum < -0x7f) { return 0xff; }
  return Sum < 0 ? 0x80 | (uint8_t)-Sum : (uint8_t)Sum;
}

uint8_t L1AccumulateUINT8(uint8_t L1, uint8_t Datum) {
  uint32_t Sum = L1 + Datum;
  return Sum > 0xff ? 0xff : Sum;
}
```

On Blackhole, a value at the largest magnitude therefore acts like an infinity: once an INT32 or INT8 datum in L1 has saturated, later accumulations into it leave it saturated, whatever they add.

## Quasar

On Quasar, if a packer's `THCON_PACKER<p>_REG0_L1_ACC` is set, each 16-byte word the pack writes is added into the word L1 holds, lane by lane, in the format the buffer descriptor's `Format` selects:

|L1 format|Addition|Lanes per 16 bytes|
|---|---|---|
|`FP32`, `TF32`|`L1AccumulateFP32` (as on Wormhole and Blackhole)|4|
|`FP16`|`QuasarL1Accumulate16(true, ...)`|8|
|`BF16`|`QuasarL1Accumulate16(false, ...)`|8|
|`INT32`|`QuasarL1AccumulateINT32`|4|
|`INT8`|`QuasarL1AccumulateINT8`|16|
|`UINT8`|`L1AccumulateUINT8` (as on Blackhole)|16|
|`FP8_E5M2`, `FP8_E4M3`, `INT16`|`L1AccumulateFP32`, which does not sum the datums|4|

`L1_ACC` with an MX format is `UnsupportedFunctionality`, as is `L1_ACC` with `PACR_UNTILIZE`.

Unlike Wormhole's and Blackhole's, Quasar's FP16 has infinities and NaNs, and its FP16 and BF16 additions are IEEE 754 additions rounding to nearest with ties to even, but for denormals: a denormal term is zero of its sign, and a sum below the format's smallest normal number (before rounding) is zero of its sign. A NaN term, or infinities of opposite signs, give the positive quiet NaN, and a sum of zero is -0 only when both terms are -0. The integer additions saturate at the largest magnitude of the sum's sign and never give -0.

```c
uint16_t QuasarL1Accumulate16(bool IsFP16, uint16_t L1, uint16_t Datum) {
  uint32_t ManBits = IsFP16 ? 10 : 7;
  uint32_t ExpOnes = IsFP16 ? 0x1f : 0xff;
  uint16_t Inf = ExpOnes << ManBits;
  bool L1IsNaN = (L1 & 0x7fff) > Inf;
  bool DatumIsNaN = (Datum & 0x7fff) > Inf;
  bool L1IsInf = (L1 & 0x7fff) == Inf;
  bool DatumIsInf = (Datum & 0x7fff) == Inf;
  if (L1IsNaN || DatumIsNaN || (L1IsInf && DatumIsInf && (L1 >> 15) != (Datum >> 15))) {
    return IsFP16 ? 0x7e00 : 0x7fc0;
  }
  if (L1IsInf) { return L1; }
  if (DatumIsInf) { return Datum; }

  // Each term as a sign, an exponent field and a significand with its implicit bit; a denormal is zero
  uint1_t SignA = L1 >> 15;
  uint1_t SignB = Datum >> 15;
  uint32_t ExpA = (L1 >> ManBits) & ExpOnes;
  uint32_t ExpB = (Datum >> ManBits) & ExpOnes;
  uint32_t SigA = ExpA == 0 ? 0 : (1u << ManBits) | (L1 & ((1u << ManBits) - 1));
  uint32_t SigB = ExpB == 0 ? 0 : (1u << ManBits) | (Datum & ((1u << ManBits) - 1));
  if (ExpB > ExpA) {
    // Make A the term with the larger exponent field
    uint1_t s = SignA; SignA = SignB; SignB = s;
    uint32_t e = ExpA; ExpA = ExpB; ExpB = e;
    uint32_t g = SigA; SigA = SigB; SigB = g;
  }
  if (ExpA - ExpB > ManBits + 3) {
    // B is below a quarter of A's last place: the sum rounds to A
    return ((uint16_t)SignA << 15) | (ExpA << ManBits) | (SigA & ((1u << ManBits) - 1));
  }

  // The exact sum, in units of B's last place
  uint32_t MagA = SigA << (ExpA - ExpB);
  uint1_t Sign;
  uint32_t Mag;
  if (SignA == SignB) {
    Sign = SignA;
    Mag = MagA + SigB;
  } else if (MagA > SigB) {
    Sign = SignA;
    Mag = MagA - SigB;
  } else if (SigB > MagA) {
    Sign = SignB;
    Mag = SigB - MagA;
  } else {
    Sign = 0;
    Mag = 0;
  }
  uint32_t Top = 0;
  for (unsigned i = 0; i < 32; ++i) {
    if ((Mag >> i) & 1) { Top = i; }
  }
  if (Mag == 0 || ExpB + Top < ManBits + 1) { return (uint16_t)Sign << 15; } // Below the smallest normal number

  // Rounded to ManBits + 1 significant bits
  uint32_t Exp = ExpB + Top - ManBits;
  uint32_t Sig;
  if (Top <= ManBits) {
    Sig = Mag << (ManBits - Top);
  } else {
    uint32_t Shift = Top - ManBits;
    uint32_t Rest = Mag & ((1u << Shift) - 1);
    uint32_t Half = 1u << (Shift - 1);
    Sig = Mag >> Shift;
    if (Rest > Half || (Rest == Half && (Sig & 1))) { Sig += 1; }
    if (Sig >> (ManBits + 1)) {
      Sig >>= 1;
      Exp += 1;
    }
  }
  if (Exp >= ExpOnes) { return ((uint16_t)Sign << 15) | Inf; }
  return ((uint16_t)Sign << 15) | (Exp << ManBits) | (Sig & ((1u << ManBits) - 1));
}

uint32_t QuasarL1AccumulateINT32(uint32_t L1, uint32_t Datum) {
  int64_t Sum = SignMagnitudeToInt(L1, 31) + SignMagnitudeToInt(Datum, 31);
  if (Sum > 0x7fffffff) { return 0x7fffffff; }
  if (Sum < -0x7fffffff) { return 0xffffffff; }
  return Sum < 0 ? 0x80000000 | (uint32_t)-Sum : (uint32_t)Sum;
}

uint8_t QuasarL1AccumulateINT8(uint8_t L1, uint8_t Datum) {
  int64_t Sum = SignMagnitudeToInt(L1, 7) + SignMagnitudeToInt(Datum, 7);
  if (Sum > 0x7f) { return 0x7f; }
  if (Sum < -0x7f) { return 0xff; }
  return Sum < 0 ? 0x80 | (uint8_t)-Sum : (uint8_t)Sum;
}
```

Each accumulate into an L1 word is a read, an addition and a write of the sum a few cycles later, and L1 holds back another accumulate into the same word until the sum is written, so accumulates into the same words can follow each other freely.
