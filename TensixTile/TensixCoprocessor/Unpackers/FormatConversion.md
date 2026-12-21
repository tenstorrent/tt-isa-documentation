# Format Conversion

This page describes Wormhole and Blackhole, but for its [Quasar](#quasar) section. The available unpacker format conversions vary slightly based on whether unpacking to [`SrcA` or `SrcB`](../SrcASrcB.md) or unpacking to [`Dst`](../Dst.md):

<table><thead><tr><th>L1 data type</th><th>→</th><th><a href="../SrcASrcB.md#data-types"><code>SrcA</code> data type</a></th><th><a href="../SrcASrcB.md#data-types"><code>SrcB</code> data type</a></th><th><a href="../Dst.md#data-types"><code>Dst</code> data type</a></th></tr></thead>
<tr><td>FP32 or TF32</td><td>→</td><td colspan="2">TF32 or BF16 or FP16</td><td>FP32 or BF16 or FP16</td></tr>
<tr><td>BF16</td><td>→</td><td colspan="2">TF32 or BF16</td><td>BF16</td></tr>
<tr><td><a href="../FloatBitPatterns.md#bfp">BFP8 or BFP4 or BFP2</a> (†) or INT8 (sign-magnitude)</td><td>→</td><td colspan="2">TF32 or BF16</td><td>BF16</td></tr>
<tr><td><a href="../FloatBitPatterns.md#bfp">BFP8a or BFP4a or BFP2a</a> (†)</td><td>→</td><td colspan="3">FP16</td></tr>
<tr><td>FP16 or FP8 (e5m2) (‡)</td><td>→</td><td colspan="3">FP16</td></tr>
<tr><td>INT32 (sign-magnitude)</td><td>→</td><td colspan="2">Not possible</td><td>Integer "32"</td></tr>
<tr><td>INT16 (opaque data)</td><td>→</td><td colspan="3">Integer "16" (opaque data)</td></tr>
<tr><td>INT8 (sign-magnitude)</td><td>→</td><td colspan="3">Integer "8" (in range ±127)</td></tr>
<tr><td>UINT8 (unsigned)</td><td>→</td><td colspan="3">Integer "8" (in range 0 - 255)</td></tr>
</table>

> (†) Each datum is either 8 or 4 or 2 bits in L1. Exponents usually come from a separate array in L1 containing one exponent value per 16 datums, though the unpack instruction can instead opt to provide a fixed exponent for all datums.
>
> (‡) Like IEEE754 for normal values, but different bit pattern for infinity, and no bit patterns meaning NaN. See [FP16 bit patterns](../FloatBitPatterns.md#fp16) for details.
>
> On Blackhole, FP8 can instead mean e4m3 (1 sign bit, 4 bit exponent, 3 bit mantissa), selected per unpacker by `THCON_SEC0.REG1_Unp_LF8_4b_exp` or `THCON_SEC1.REG1_Unp_LF8_4b_exp`. In either form, Blackhole converts an FP8 datum whose exponent and mantissa bits are all ones to FP16 with a mantissa of all ones. The exact conversion is in [`UNPACR`'s functional model](../UNPACR_Regular.md#functional-model).

## Configuring the conversion

The below table shows how to configure the conversion when unpacking to [`SrcA` or `SrcB`](../SrcASrcB.md): `F`→`G` means that `InDataFormat` should be set to `F` and `OutDataFormat` should be set to `G`, whereas just `F` means that both of `InDataFormat` and `OutDataFormat` should be set to `F`:

||To TF32|To BF16|To FP16|To Integer "16"|To Integer "8"|
|:-:|:-:|:-:|:-:|:-:|:-:|
|**From FP32**|`FP32`→`TF32`|`FP32`→`BF16`|`FP32`→`FP16`|❌|❌|
|**From TF32**|`FP32`→`TF32`|`FP32`→`BF16`|`FP32`→`FP16`|❌|❌|
|**From BF16**|`BF16`|`BF16`|❌|❌|❌|
|**From BFP8**|`BFP8`|`BFP8`|❌|❌|❌|
|**From BFP4**|`BFP4`|`BFP4`|❌|❌|❌|
|**From BFP2**|`BFP2`|`BFP2`|❌|❌|❌|
|**From FP16**|❌|❌|`FP16`|❌|❌|
|**From BFP8a**|❌|❌|`BFP8a`|❌|❌|
|**From BFP4a**|❌|❌|`BFP4a`|❌|❌|
|**From BFP2a**|❌|❌|`BFP2a`|❌|❌|
|**From FP8**|❌|❌|`FP8`|❌|❌|
|**From INT16**|❌|❌|❌|`INT16`|❌|
|**From INT8**|`BFP8` (†)|`BFP8` (†)|❌|❌|`INT8` (‡)|
|**From UINT8**|❌|❌|❌|❌|`INT8` (‡)|

The below table shows the same, but for when unpacking to [`Dst`](../Dst.md):

||To FP32|To BF16|To FP16|To Integer "32"|To Integer "16"|To Integer "8"|
|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
|**From FP32**|`FP32`|`FP32`→`BF16`|`FP32`→`FP16`|❌|❌|❌|
|**From TF32**|`FP32`|`FP32`→`BF16`|`FP32`→`FP16`|❌|❌|❌|
|**From BF16**|❌|`BF16`|❌|❌|❌|❌|
|**From BFP8**|❌|`BFP8`|❌|❌|❌|❌|
|**From BFP4**|❌|`BFP4`|❌|❌|❌|❌|
|**From BFP2**|❌|`BFP2`|❌|❌|❌|❌|
|**From FP16**|❌|❌|`FP16`|❌|❌|❌|
|**From BFP8a**|❌|❌|`BFP8a`|❌|❌|❌|
|**From BFP4a**|❌|❌|`BFP4a`|❌|❌|❌|
|**From BFP2a**|❌|❌|`BFP2a`|❌|❌|❌|
|**From FP8**|❌|❌|`FP8`|❌|❌|❌|
|**From INT32**|❌|❌|❌|`INT32`|❌|❌|
|**From INT16**|❌|❌|❌|❌|`INT16`|❌|
|**From INT8**|❌|`BFP8` (†)|❌|❌|❌|`INT8` (‡)|
|**From UINT8**|❌|❌|❌|❌|❌|`INT8` (‡)|

> (†) The `REG2_Force_shared_exp` configuration field needs to be set, and then a fixed exponent is supplied via the `FORCED_SHARED_EXP_shared_exp` configuration field. Setting `REG2_Force_shared_exp` is `NonContractualBehavior`, and so is this conversion.
>
> (‡) Additional `ALU_FORMAT_SPEC_REG0_SrcAUnsigned` or `ALU_FORMAT_SPEC_REG0_SrcBUnsigned` configuration required to specify type. Unlike other configuration registers which influence the behavior of unpack instructions, these `Src?Unsigned` configuration registers need to be held constant for the entire duration of the unpack operation.

On Blackhole, a few pairs outside the first table run into `SrcA` or `SrcB` as if `OutDataFormat` were `InDataFormat`, or for `InDataFormat` TF32 as if it were FP32; this is not architecturally guaranteed, and the exact list is in [`UNPACR`'s functional model](../UNPACR_Regular.md#functional-model).

The exact location of `InDataFormat` and `OutDataFormat` varies based on how the [`UNPACR`](../UNPACR_Regular.md) instruction was configured and invoked. Full details can be found within [`UNPACR`'s functional model](../UNPACR_Regular.md#functional-model); the abridged summary is:

||Unpacking to `SrcA` or `Dst` (`i < 8`)|Unpacking to `SrcB` (`i < 2`)|
|---|---|---|
|**`InDataFormat`**|`THCON_SEC0.TileDescriptor.InDataFormat`&nbsp;or<br/>`THCON_SEC0.Unpack_data_format_cntx[i]`|`THCON_SEC1.TileDescriptor.InDataFormat`&nbsp;or<br/>`THCON_SEC1.Unpack_data_format_cntx[i]`|
|**`OutDataFormat`**|`THCON_SEC0.REG2_Out_data_format`&nbsp;or<br/>`THCON_SEC0.Unpack_out_data_format_cntx[i]`|`THCON_SEC1.REG2_Out_data_format`&nbsp;or<br/>`THCON_SEC1.Unpack_out_data_format_cntx[i]`|

The encoding of type names in these two fields is:

||`0b??11`|`0b??10`|`0b??01`|`0b??00`|
|---|---|---|---|---|
|**`0b00??`**|`BFP4a`|`BFP8a`|`FP16`|`FP32`|
|**`0b01??`**|`BFP4`|`BFP8`|`BF16`|`TF32`|
|**`0b10??`**|`BFP2a`|`FP8`|`INT16`|`INT32`|
|**`0b11??`**|`BFP2`|`INT8`|||

## Quasar

On Quasar, an unpack converts each datum from its buffer descriptor's `Format` to its unpacker's register format (`THCON_UNPACKER<u>_REG0_OUT_DATA_FORMAT`), both [format codes](../BufferDescriptors.md#format-codes). The pairs it can convert are these; any other pair is `UndefinedBehavior`:

|L1 format|→|`SrcA` or `SrcB`|`Dst` or `SrcS`|
|---|---|---|---|
|`FP32` or `TF32`|→|`TF32` or `BF16` or `FP16`|`FP32` (only from `FP32`) or `TF32` or `BF16` or `FP16`|
|`FP16`, `BF16`, `FP8_E5M2`, `FP8_E4M3`, `MXFP8_E5M2`, `MXFP8_E4M3`, `MXFP6_E3M2`, `MXFP6_E2M3`, `MXINT8`, `MXINT4` or `MXINT2`|→|`TF32` or `BF16` or `FP16`|`BF16` or `FP16`|
|`MXFP4`|→|`TF32` or `BF16` or `FP16` or `MXFP4_2x_A` or `MXFP4_2x_B`|`BF16` or `FP16`|
|`INT32`|→|Not possible|`INT32`|
|`INT16`|→|`INT16`|`INT16`|
|`INT8` or `INT4`|→|`INT8`|`INT8`|
|`UINT8`|→|`UINT8`|`UINT8`|
|`UINT4`|→|`INT8` or `UINT8`|`INT8` or `UINT8`|

```c
bool QuasarUnpackPairIsLegal(uint8_t InFormat, uint8_t OutFormat, bool ToDstOrSrcS) {
  bool To16 = OutFormat in {FP16, BF16};
  bool Narrow = InFormat in {FP16, BF16, FP8_E5M2, FP8_E4M3, MXFP8_E5M2, MXFP8_E4M3, MXFP6_E3M2, MXFP6_E2M3,
                             MXINT8, MXINT4, MXINT2};
  return ((InFormat in {FP32, TF32}) && (To16 || OutFormat == TF32))
      || (InFormat == FP32 && OutFormat == FP32 && ToDstOrSrcS)
      || (Narrow && (To16 || (OutFormat == TF32 && !ToDstOrSrcS)))
      || (InFormat == MXFP4 && (To16 || (!ToDstOrSrcS && OutFormat in {TF32, MXFP4_2x_A, MXFP4_2x_B})))
      || (InFormat == INT32 && OutFormat == INT32 && ToDstOrSrcS)
      || (InFormat in {INT8, INT4, UINT4} && OutFormat == INT8)
      || (InFormat in {UINT8, UINT4} && OutFormat == UINT8)
      || (InFormat == INT16 && OutFormat == INT16);
}
```

A 32-bit register format (`FP32` or `INT32`, and `TF32` from `FP32` or `TF32` into `Dst` or `SrcS`) takes the L1 word unchanged. `INT4` and `UINT4` datums are first widened to `INT8` (a sign and a 3-bit magnitude) and `UINT8`. Every other datum goes through `QuasarUnpackDatum`, whose result has the layout of a `SrcA` or `SrcB` datum (the sign, the 10-bit mantissa, then the 8-bit exponent); `Dst` and `SrcS` take the corresponding 16-bit layout. `d` is the datum's byte (an element of fewer than eight bits in its high bits), `h` its 16 bits and `w` its 32 bits, `Scale` its MX block's scale, and `NegZeroInf` is `FMT_CTRL_MXINT_NEGZERO_EQ_NEGINF`. The conversion truncates: nothing is rounded.

```c
// What the converter makes of one datum before the register format has a say.
struct QuasarUnpackParts {
  uint1_t Sign;
  uint10_t Man;          // The mantissa, left-aligned in 10 bits
  uint10_t SubnormMan;   // A denormal's mantissa, renormalized, for an FP16 result
  uint10_t SubnormMan32; // The same, for a result with an 8-bit exponent
  int10_t Exp16;         // The exponent, rebiased for FP16
  int10_t Exp32;         // The exponent, rebiased for an 8-bit exponent
  bool ManIsZero;
  bool ManAllOnes;
  bool ExpAllOnes;       // The datum's own exponent field is all ones
  bool ScaleAllOnes;     // Its MX block's scale is 255
  bool Subnormal;
  bool Zero;
  bool Inf;
  bool NaN;
  bool MXIntNegZero;     // An MX integer's sign with zero magnitude, read as -Infinity
};

// A float element: ExpBits of exponent, ManBits of mantissa, the format's Bias, and for an MX
// format its block's Scale, which multiplies it by 2^(Scale - 127).
QuasarUnpackParts QuasarUnpackFloat(uint1_t Sign, uint8_t Exp, uint32_t ExpBits, uint10_t Mant, uint32_t ManBits,
                                    uint10_t Bias, uint8_t Scale, bool MX) {
  QuasarUnpackParts r;
  uint10_t Man = Mant << (10 - ManBits);
  uint32_t Lz = std::countl_zero(Man);
  r.Sign = Sign;
  r.Man = Man;
  r.ManIsZero = Mant == 0;
  r.Subnormal = Exp == 0 && !r.ManIsZero;
  uint10_t Shift = r.Subnormal ? Lz : 0;
  int10_t Base = Exp - Bias + (MX ? Scale - 127 : 0);
  r.SubnormMan = Man << (Lz + 1);
  r.SubnormMan32 = Man << (Lz + 1);
  r.Exp16 = Base + 15 - Shift;
  r.Exp32 = Base + 127 - Shift;
  r.ManAllOnes = Mant == (1u << ManBits) - 1;
  r.ExpAllOnes = Exp == (1u << ExpBits) - 1;
  r.ScaleAllOnes = MX && Scale == 255;
  r.Zero = (Exp == 0 && r.ManIsZero) || (MX && r.Exp32 <= 0);
  r.Inf = MX && r.Exp32 >= 255;
  r.NaN = false;
  r.MXIntNegZero = false;
  return r;
}

// MXINT8 (Four false) or MXINT4 (Four true): a two's complement element in the high bits of d, whose
// magnitude is normalized by its leading zeros, which come out of the scale.
QuasarUnpackParts QuasarUnpackMXInt(uint8_t d, uint8_t Scale, bool Four, bool NegZeroInf) {
  QuasarUnpackParts r;
  uint1_t Sign = d >> 7;
  uint7_t Raw = Four ? ((d >> 4) & 7) << 4 : d & 0x7f;
  uint7_t Neg = Four ? (((~d >> 4) + 1) & 7) << 4 : (~d + 1) & 0x7f;
  uint10_t M0 = (Sign ? Neg : Raw) << 3;
  uint32_t Lz = std::countl_zero(M0);
  uint8_t Be = Scale - Lz;
  r.Sign = Sign;
  r.Man = M0 << (Lz + 1);
  r.SubnormMan = r.Man;
  r.SubnormMan32 = r.Man;
  r.Exp16 = Be - 112;
  r.Exp32 = Be;
  r.ManIsZero = Raw == 0;
  r.ManAllOnes = Raw == (Four ? 0x70 : 0x7f);
  r.ExpAllOnes = false;
  r.ScaleAllOnes = Scale == 255;
  r.Subnormal = false;
  r.MXIntNegZero = NegZeroInf && Sign && r.ManIsZero;
  r.Zero = ((r.ManIsZero || Be == 0) && !r.MXIntNegZero) || Scale <= Lz;
  r.Inf = false;
  r.NaN = Scale == 255;
  return r;
}

// MXINT2: a sign (bit 7 of d) and one magnitude bit (bit 6), so ±1 times the scale, or a zero of its sign.
QuasarUnpackParts QuasarUnpackMXInt2(uint8_t d, uint8_t Scale, bool NegZeroInf) {
  QuasarUnpackParts r;
  r.Sign = d >> 7;
  r.Man = 0;
  r.SubnormMan = 0;
  r.SubnormMan32 = 0;
  r.Exp16 = Scale - 112;
  r.Exp32 = Scale;
  r.ManIsZero = ((d >> 6) & 1) == 0;
  r.ManAllOnes = !r.ManIsZero;
  r.ExpAllOnes = false;
  r.ScaleAllOnes = Scale == 255;
  r.Subnormal = false;
  r.MXIntNegZero = NegZeroInf && r.Sign && r.ManIsZero;
  r.Zero = (r.ManIsZero || Scale == 0) && !r.MXIntNegZero;
  r.Inf = false;
  r.NaN = Scale == 255;
  return r;
}

QuasarUnpackParts QuasarUnpackDecode(uint8_t Format, uint8_t d, uint8_t Scale, uint16_t h, uint32_t w,
                                     bool NegZeroInf) {
  QuasarUnpackParts r;
  if (Format == MXINT8 || Format == MXINT4) {
    r = QuasarUnpackMXInt(d, Scale, Format == MXINT4, NegZeroInf);
  } else if (Format == MXINT2) {
    r = QuasarUnpackMXInt2(d, Scale, NegZeroInf);
  } else if (Format == MXFP8_E5M2) {
    r = QuasarUnpackFloat(d >> 7, (d >> 2) & 0x1f, 5, d & 3, 2, 15, Scale, true);
    r.Inf = r.Inf || (r.ExpAllOnes && r.ManIsZero);
    r.NaN = r.ExpAllOnes && !r.ManIsZero;
  } else if (Format == MXFP8_E4M3) {
    r = QuasarUnpackFloat(d >> 7, (d >> 3) & 0xf, 4, d & 7, 3, 7, Scale, true);
    r.NaN = r.ExpAllOnes && r.ManAllOnes;
  } else if (Format == MXFP6_E3M2) {
    r = QuasarUnpackFloat(d >> 7, (d >> 4) & 7, 3, (d >> 2) & 3, 2, 3, Scale, true);
  } else if (Format == MXFP6_E2M3) {
    r = QuasarUnpackFloat(d >> 7, (d >> 5) & 3, 2, (d >> 2) & 7, 3, 1, Scale, true);
  } else if (Format == MXFP4) {
    r = QuasarUnpackFloat(d >> 7, (d >> 5) & 3, 2, (d >> 4) & 1, 1, 1, Scale, true);
  } else if (Format == FP8_E5M2) {
    r = QuasarUnpackFloat(d >> 7, (d >> 2) & 0x1f, 5, d & 3, 2, 15, 127, false);
    r.SubnormMan = 0;
    r.Inf = r.ExpAllOnes && r.ManIsZero;
    r.NaN = r.ExpAllOnes && !r.Inf;
  } else if (Format == FP8_E4M3) {
    r = QuasarUnpackFloat(d >> 7, (d >> 3) & 0xf, 4, d & 7, 3, 7, 127, false);
    r.NaN = r.ExpAllOnes && r.ManAllOnes;
  } else if (Format == FP16) {
    r = QuasarUnpackFloat(h >> 15, (h >> 10) & 0x1f, 5, h & 0x3ff, 10, 15, 127, false);
    r.Exp16 = (h >> 10) & 0x1f; // The datum's own exponent: an FP16 result keeps the datum as it is
    r.Inf = r.ExpAllOnes && r.ManIsZero;
    r.NaN = r.ExpAllOnes && !r.Inf;
  } else {
    // BF16; and FP32, and TF32, which is read as FP32: the top 7 or 10 bits of the mantissa
    bool Is16 = Format == BF16;
    uint8_t e = Is16 ? h >> 7 : w >> 23;
    uint23_t m = Is16 ? (h & 0x7f) << 16 : w & 0x7fffff;
    r.Sign = Is16 ? h >> 15 : w >> 31;
    r.Man = m >> 13;
    r.SubnormMan = 0;
    r.SubnormMan32 = 0;
    r.Exp16 = e - 112;
    r.Exp32 = e;
    r.ManIsZero = m == 0;
    r.ManAllOnes = m == (Is16 ? 0x7f0000 : 0x7fffff);
    r.ExpAllOnes = e == 0xff;
    r.ScaleAllOnes = false;
    r.Subnormal = false;
    r.Zero = e == 0;
    r.Inf = e == 0xff && r.ManIsZero;
    r.NaN = e == 0xff && !r.ManIsZero;
    r.MXIntNegZero = false;
  }
  return r;
}

// The register datum, {Sign, Man[9:0], Exp[7:0]}, for an FP16 result (To16) or one with an 8-bit
// exponent. KeepSubnormal: BF16 to BF16 keeps a zero exponent's mantissa.
uint19_t QuasarUnpackEncode(uint8_t Format, QuasarUnpackParts p, bool To16, bool KeepSubnormal) {
  bool Ge31 = p.Exp16 >= 31 && !p.Zero;
  bool Neg16 = p.Exp16 <= 0 && !p.MXIntNegZero;
  bool Ieee = Format in {FP8_E5M2, MXFP8_E5M2, BF16, FP32};
  bool NaN = false, Inf = false;
  if (p.ScaleAllOnes) {
    NaN = true;
  } else if (p.ExpAllOnes) {
    if (Ieee) {
      NaN = p.ManAllOnes || !p.ManIsZero;
      Inf = !p.ManAllOnes && p.ManIsZero;
    } else if (Format == FP8_E4M3) {
      NaN = p.ManAllOnes;
    } else if (Format == MXFP8_E4M3) {
      NaN = To16 && p.ManAllOnes;
      Inf = To16 && !p.ManAllOnes && Ge31;
    } else if (Format in {MXFP6_E3M2, MXFP6_E2M3, MXFP4}) {
      Inf = To16 && Ge31;
    }
  } else {
    Inf = To16 && Ge31;
  }
  NaN = NaN || p.NaN;
  Inf = Inf || p.Inf || p.MXIntNegZero;
  uint8_t Exp;
  uint10_t Man;
  if (To16) {
    bool Flush = p.Zero || p.Exp16 == 0 || Neg16;
    Exp = (NaN || Inf) ? 0x1f : Flush ? 0 : p.Exp16 & 0xff;
    Man = NaN ? 0x3ff : (Inf || Flush) ? 0 : p.Subnormal ? p.SubnormMan : p.Man;
  } else {
    bool Flush = p.Zero || p.Exp32 == 0;
    Exp = (NaN || Inf) ? 0xff : Flush ? 0 : p.Exp32 & 0xff;
    Man = NaN ? 0x3ff : Inf ? 0 : (Flush && !KeepSubnormal) ? 0 : (p.Subnormal && !KeepSubnormal) ? p.SubnormMan32 : p.Man;
  }
  return (p.Sign << 18) | (Man << 8) | Exp;
}

uint19_t QuasarUnpackDatum(uint8_t InFormat, uint8_t OutFormat, uint8_t d, uint8_t Scale, uint16_t h, uint32_t w,
                           bool NegZeroInf) {
  uint8_t In = InFormat == TF32 ? FP32 : InFormat;
  bool To16 = OutFormat in {FP16, MXFP4_2x_A};
  bool To8e = OutFormat in {BF16, TF32, MXFP4_2x_B};
  if ((To16 && In != FP16) || (To8e && In != TF32)) {
    return QuasarUnpackEncode(In, QuasarUnpackDecode(In, d, Scale, h, w, NegZeroInf), To16,
                              In == BF16 && OutFormat == BF16);
  } else if (OutFormat == FP16) {
    return ((h >> 15) << 18) | ((h & 0x3ff) << 8) | ((h >> 10) & 0x1f); // FP16 to FP16 moves raw
  } else if (OutFormat == INT16) {
    return ((h >> 15) << 18) | (((h >> 8) & 0x7f) << 11) | (h & 0xff);
  } else if (OutFormat == INT8) {
    return ((d >> 7) << 18) | ((d & 0x7f) << 8) | ((d & 0x7f) == 0 ? 0 : 16);
  } else { // UINT8
    return (d << 8) | (d == 0 ? 0 : 16);
  }
}
```

An `MXFP4_2x_A` or `MXFP4_2x_B` result fills one half of a packed `SrcA` or `SrcB` cell: its sign, the high bit of its mantissa and its exponent, as [`QuasarUnpackStore`](README.md#functional-model-of-an-unpack-on-quasar) writes them.
