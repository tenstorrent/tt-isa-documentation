# Format Conversion

This page describes Wormhole and Blackhole, but for its [Quasar](#quasar) section.

Two data format conversions happen during the pipeline of each packer: an early conversion just after reading datums from `Dst`, and a late conversion just before writing datums to `L1`. To avoid double rounding, software should ensure that at least one conversion is an identity conversion, or ensure that both conversions are truncating. In general, the early format conversion should be used to make types narrower using rounding, and the late format conversion should be used to make types wider. To make types narrower using truncation, it is sometimes the case that either conversion could be used, in which case the early conversion should be preferred.

## Early format conversion

If fetching datums from `Dst` (as is usually the case), the early format conversion will take datums in one of the five formats supported by `Dst` and convert them to one of the supported intermediate floating-point or integer formats:

||From FP32 (e8m23)|From BF16 (e8m7)|From FP16 (e5m10)|From INT32 (e0m31)|From INT16 (e0m15)|
|:-:|---|---|---|---|---|
|**To FP32 (e8m23)**|Identity|No (keep as BF16 then use late conversion, or go via TF32; an FP32 intermediate is `NonContractualBehavior`, see `Widened` below)|No (keep as FP16 then use late conversion)|Bitcast|No|
|**To TF32 (e8m10)**|Rounding|Rounding (though more efficient to keep as BF16 then use late conversion)|No (keep as FP16 then use late conversion)|Bitcast to FP32 then rounding|No|
|**To BF16 (e8m7)**|Rounding or truncation|Rounding or identity|No (keep as FP16 then use late conversion)|Bitcast of top 16 bits|No|
|**To E8M6**|Rounding|Rounding|No|No|No|
|**To FP16 (e5m10)**|Rounding or truncation to TF32 then exponent narrowing on Blackhole; on Wormhole, no (keep as FP32 then use late conversion, or round to TF32 then use late conversion)|Exponent narrowing on Blackhole; on Wormhole, no (keep as BF16 then use late conversion)|Rounding or identity|No|No|
|**To E5M7**|No|No|Truncation|No|No|
|**To E5M6**|No|No|Rounding|No|No|
|**To FP8 (e5m2)**|No (keep as FP32 then use late conversion)|No (keep as BF16 then use late conversion)|Truncation|No|No|
|**To INT32 (e0m31)**|Bitcast|No|No|Identity|No|
|**To INT16 (e0m15)**|Top 16 bits|No|No|Top 16 bits|Identity|
|**To INT8 (e0m7)**|Sign bit and low 7 bits of mantissa|Sign bit only, other bits zero|Sign bit only, other bits zero|Shift then round then saturate (-127 to +127), or sign bit and low 7 bits of magnitude|No|
|**To UINT8**|Low 8 bits of mantissa|No|No|Shift then round then saturate (0 to 255), or low 8 bits of magnitude|No|

Where rounding is supported, it is deterministic round-to-nearest with ties away from zero, or stochastic if `ALU_ROUNDING_MODE_Gasket_srnd_en` is set. Stochastic rounding is `NonContractualBehavior`. Either way, the rounding compares the eight bits just below the kept mantissa bits, as an unsigned number, with a rounding count `Count`, and rounds the magnitude up if they are at least `Count`; bits below those eight are not looked at. Each datum's early conversion takes `Count = EarlyCount()` (see [configuring the conversions](#configuring-the-conversions)): `0x80` for deterministic rounding, which rounds half up, and for stochastic rounding a pseudo-random number from generators not described here, so an `UnpredictableValue()` for each datum; each datum then becomes one of its two neighbors. Due to a hardware bug (the comparison is `>=` rather than `>`), stochastic rounding has a slight bias towards increasing the magnitude rather than being 50:50, and a `Count` of zero increases the magnitude of a datum that needs no rounding (one whose eight bits are all zero), including a `Rounding` that drops no bits, such as BF16 to BF16.

Handling of denormals and NaNs in the early format conversion depends on the nature of the early format conversion:
* **Identity / bitcast:** Denormals preserved. NaN preserved.
* **Rounding:** Denormals flushed to zero. Minus zero converted to positive zero. If the exponent is 8 bits wide, NaN becomes infinity (this is a potentially surprising behavior). The flush happens _after_ rounding: the bit pattern is rounded (which can carry from the mantissa into the exponent), and then the result is flushed to positive zero if its exponent is zero. Rounding to an 8-bit exponent (BF16, E8M6 or TF32) is:

  ```c
  uint32_t RoundExp8(uint32_t x, uint32_t ManBits, uint8_t Count) { // x is FP32, or BF16 in the high 16 bits; ManBits is 7 (BF16), 6 (E8M6) or 10 (TF32)
    uint32_t Sign = x & 0x80000000;
    uint32_t Drop = 23 - ManBits;
    uint32_t Mag = x & 0x7fffffff & ~((1u << Drop) - 1);
    if (x.Bits(Drop - 8, 8) >= Count) { Mag += 1u << Drop; } // Round up; with Count = 0x80, to nearest, ties away from zero; can carry into the exponent
    if (Mag >= 0x7f800000) { return Sign | 0x7f800000; }      // Exponent 255: infinity, including from NaN
    if (Mag < 0x00800000) { return 0; }                       // Exponent 0: positive zero, including from denormals and minus zero
    return Sign | Mag;                                    // The result is in the high 1 + 8 + ManBits bits
  }
  ```

  Consequently, with deterministic rounding, FP32 denormals with a mantissa of at least `0x7F8000` become the smallest BF16 normal of the same sign (`0x0080` or `0x8080`), whereas all other FP32 denormals become positive zero; and to E8M6, FP32 denormals with a mantissa of at least `0x7F0000` and BF16 denormals with a mantissa of `0x7F` become the smallest E8M6 normal of the same sign, whereas all other denormals become positive zero.

  And rounding FP16 to a 5-bit exponent (FP16 itself, or E5M6) is the same, except that NaN and infinity are not special and a carry out of exponent 31 saturates to the largest magnitude:

  ```c
  uint16_t RoundExp5(uint16_t x, uint32_t ManBits, uint8_t Count) { // x is FP16; ManBits is 10 (FP16) or 6 (E5M6)
    uint16_t Sign = x & 0x8000;
    uint32_t Drop = 10 - ManBits;
    uint32_t Mag = x & 0x7fff & ~((1u << Drop) - 1);
    if (((uint32_t(x) << 8 >> Drop) & 0xff) >= Count) { Mag += 1u << Drop; } // The eight bits below the kept ones end in zeros; with Count = 0x80, to nearest, ties away from zero
    if (Mag >= 0x8000) { return Sign | (0x7fff & ~((1u << Drop) - 1)); }   // Carried out of exponent 31: the largest magnitude
    if (Mag < 0x0400) { return 0; }                                         // Exponent 0: positive zero
    return Sign | Mag;                                                  // The result is in the high 1 + 5 + ManBits bits
  }
  ```
* **Truncation:** Denormals can become zero, if that is the outcome of truncating mantissa bits. NaN can become infinity, if that is the outcome of truncating mantissa bits.
* **Exponent narrowing (Blackhole only):** The datum has an 8-bit exponent and a 10-bit mantissa: from FP32, the TF32 result of the rounding (which flushes denormals and minus zero to positive zero and turns NaN into infinity) or of the truncation (which keeps them); from BF16, the BF16 datum with three zero bits appended to its mantissa. Its exponent is then narrowed to 5 bits without rounding:

```c
uint16_t NarrowToFP16(uint19_t x) { // Sign, 8-bit exponent, 10-bit mantissa
  uint1_t Sign = x >> 18;
  int32_t Exp = x.Bits[17:10] - 112;
  uint10_t Man = x & 0x3ff;
  if (Exp < 0) { return Sign << 15; }              // Zero, keeping the sign
  if (Exp > 31) { return (Sign << 15) | 0x7fff; }  // Saturate, including infinity and NaN
  return (Sign << 15) | (Exp << 10) | Man;
}
```

  An input in range <code>2<sup>-15</sup> ≤ |x| &lt; 2<sup>-14</sup></code> thus keeps its mantissa bits under an exponent field of zero, losing its implicit leading one, as the late conversion from FP32 to FP16 does.

-----

If Packer 0 is fetching datums from L1 rather than from `Dst`, then the early format conversion does not happen, and the datums from L1 need to occupy a whole number of bytes:
||From 32b in L1|From 16b in L1|From 8b in L1|
|:-:|---|---|---|
|**To FP32 (e8m23)**|Identity|No|No|
|**To TF32 (e8m10)**|No|No|No|
|**To BF16 (e8m7)**|No|Identity|Sign and mantissa from 8b, exponent zero|
|**To E8M6**|No|No|No|
|**To FP16 (e5m10)**|No|Identity|No|
|**To E5M7**|No|No|Sign and mantissa from 8b, exponent zero|
|**To E5M6**|No|No|No|
|**To FP8 (e5m2)**|No|No|Identity|
|**To INT32**|Identity|Shifted left by 16 bits; bottom bits filled with zero|Shifted left by 24 bits; bottom bits filled with zero|
|**To INT16**|Uses top 16 bits; bottom 16 discarded|Identity|Shifted left by 8 bits; bottom bits filled with zero|
|**To INT8<br/>or UINT8**|No|Uses top 8 bits; bottom 8 discarded|Identity|

## Late format conversion

The late format conversion takes one of the supported intermediate formats, and converts it to a format supported by L1:

<table><tr><th/><th>From FP32</th><th>From TF32 or BF16 or E8M6 or FP16 or E5M7 or E5M6 or FP8</th><th>From INT32</th><th>From INT16</th><th>From INT8 or UINT8</th></tr>
<tr><th>To FP32 or BF16</th><td colspan="2">Truncate if there is narrowing of mantissa</td><td colspan="3">No</td></tr>
<tr><th>To TF32</th><td>No (use early conversion)</td><td>Yes (all bits preserved; no rounding or truncation or saturation ever required)</td><td colspan="3">No</td></tr>
<tr><th>To FP16<br/>or FP8</th><td colspan="2">Saturate if there is narrowing of exponent, then truncate if there is narrowing of mantissa</td><td colspan="3">No</td></tr>
<tr><th>To BFP8</th><td colspan="2">Converted to BF16 (as per first row), then round to BFP8 with one shared 8b exponent per 16 datums</td><td colspan="3">No</td></tr>
<tr><th>To BFP4<br/>or BFP2</th><td colspan="2">Converted to BFP8 (as per the above row), then truncate to BFP4 or BFP2</td><td colspan="3">No</td></tr>
<tr><th>To BFP8a</th><td colspan="2">Converted to E5M7 (saturate if there is narrowing of exponent, then truncate if there is narrowing of mantissa), then round to BFP8a with one shared 5b exponent per 16 datums</td><td colspan="3">No</td></tr>
<tr><th>To BFP4a<br/>or BFP2a</th><td colspan="2">Converted to BFP8a (as per the above row), then truncate to BFP4a or BFP2a</td><td colspan="3">No</td></tr>
<tr><th>To INT32</th><td colspan="2">No</td><td>Identity</td><td>No</td><td>No</td></tr>
<tr><th>To INT16</th><td colspan="2">No</td><td>No</td><td>Identity</td><td>No</td></tr>
<tr><th>To INT8<br/>or UINT8</th><td colspan="2">No</td><td>No</td><td>No</td><td>Identity or bitcast</td></tr>
</table>

On Blackhole, the width of the shared exponent in a late conversion from FP32, TF32, BF16 or FP16 to a BFP format comes from `LateFromFormat`, not from `LateToFormat`. From FP32, TF32 or BF16, `LateToFormat` of BFP8a, BFP4a or BFP2a gives exactly the BFP8, BFP4 or BFP2 result (as per the "To BFP8" row: an 8-bit shared exponent), and from FP16, `LateToFormat` of BFP8, BFP4 or BFP2 gives exactly the BFP8a, BFP4a or BFP2a result (a 5-bit shared exponent); the data written to L1 is then not in the format `LateToFormat` names. To get BFP8a, BFP4a or BFP2a from FP32 or BF16 datums in `Dst` on Blackhole, use `IntermediateFormat = FP16` with `Round_10b_mant = true` (the exponent narrowing of the early conversion), so that the late conversion is from FP16. On Wormhole, the shared exponent's width follows `LateToFormat`, as the table says.

Where rounding happens in BFP conversions, it is deterministic round-to-nearest with ties away from zero, or stochastic if `ALU_ROUNDING_MODE_Packer_srnd_en` is set. Stochastic rounding is `NonContractualBehavior`. As in the early conversion, each datum is rounded by comparing the eight bits below its kept magnitude bits with a count, `BFPCount()` for each datum: `0x80` for deterministic rounding, and for stochastic rounding an `UnpredictableValue()` for each datum, with the same bias and the same increase of a magnitude that needs no rounding when the count is zero. Stochastic rounding can also turn a datum into zero: where deterministic rounding clamps a magnitude of 128 to 127, stochastic rounding can instead carry out of the magnitude, so a datum whose exponent equals the shared exponent and whose mantissa is `0x7E` or `0x7F` can become +0. Stochastic rounding of a conversion to BFP8a, BFP4a or BFP2a is `UnsupportedFunctionality`.

Each group of 16 datums is converted from BF16 to BFP8, and then possibly truncated to BFP4 or BFP2, using the following logic, where `Counts[i]` is datum `i`'s count:

```c
void BF16ToBFP8(const uint16_t Datums[16], const uint8_t Counts[16], uint8_t* SharedExp, uint8_t BFP8[16]) {
  uint8_t MaxExp = 0;
  for (unsigned i = 0; i < 16; ++i) {
    uint8_t Exp = Datums[i].Bits[14:7];
    if (Exp > MaxExp) { MaxExp = Exp; } // NB: Exp == 255 is not special
  }
  *SharedExp = MaxExp;
  for (unsigned i = 0; i < 16; ++i) {
    uint8_t Sign = Datums[i] >> 15;
    uint8_t Exp = Datums[i].Bits[14:7];
    uint8_t Man = (Datums[i] & 0x7f) | (Exp ? 0x80 : 0);
    uint32_t Shift = MaxExp - Exp;
    uint32_t Bits = Shift < 24 ? (uint32_t(Man) << 16) >> Shift : 0; // The magnitude in bits 23:17, the bits below it in 16:0
    if (Shift == 0 && (Bits >> 17) == 0x7f) { Bits &= ~0x10000u; } // Clamp 128 to 127 rather than renormalize; a count below 0x80 can still carry out
    uint8_t Mag = 0;
    if (Bits != 0) {
      Mag = Bits >> 17;
      if (Bits.Bits[16:9] >= Counts[i]) { Mag = (Mag + 1) & 0x7f; } // Round up; with Count = 0x80, to nearest, ties away from zero
    }
    BFP8[i] = Mag ? ((Sign << 7) | Mag) : 0; // Never 0x80
  }
}

uint4_t BFP8ToBFP4(uint8_t BFP8) {
  uint8_t Mag = (BFP8 & 0x7f) >> 4;
  return Mag ? (((BFP8 >> 7) << 3) | Mag) : 0;
}

uint2_t BFP8ToBFP2(uint8_t BFP8) {
  uint8_t Mag = (BFP8 & 0x7f) >> 6;
  return Mag ? (((BFP8 >> 7) << 1) | Mag) : 0;
}
```

The shared exponent is the largest exponent in the group, with infinity and NaN treated as normal values with exponent 255, so +∞ and -∞ become `0x40` and `0xC0` with a shared exponent of 255 (which [convert back](../FloatBitPatterns.md#conversion-routines) to +∞ and -∞). A negative datum whose magnitude rounds or truncates to zero becomes +0. The above assumes that the only datum with an exponent of zero is +0, as is the case after any rounding early format conversion; other datums with an exponent of zero are not yet documented here.

The late format conversion sometimes preserves denormals, and sometimes flushes them, depending on the nature of the late format conversion:

<table><thead><tr><th/><th>Mantissa widens</th><th>Mantissa stays same width</th><th>Mantissa narrows</th></tr></thead>
<tr><th align="left">Exponent widens</th><td colspan="2">Denormals mishandled; software should either ensure inputs are not denormal, or ensure that the subsequent consumer of FP32 data treats FP32 denormals as zero. An FP16 denormal converted to FP32 keeps its mantissa bits (as the top ten bits of the FP32 mantissa) under an exponent field of zero, without rebiasing, so <code>m × 2<sup>-24</sup></code> becomes <code>m × 2<sup>-136</sup></code></td><td>Denormals flushed to zero, keeping their sign (a BFP output makes them +0)</td></tr>
<tr><th align="left">Exponent&nbsp;stays&nbsp;same&nbsp;width</th><td colspan="2">Denormals preserved</td><td>Denormals flushed to zero, keeping their sign (a BFP output makes them +0)</td></tr>
<tr><th align="left">Exponent narrows</th><td colspan="3">Denormal inputs flushed to zero, as are inputs in range <code>|x| &lt; 2<sup>-15</sup></code>, but inputs in range <code>2<sup>-15</sup> ≤ |x| &lt; 2<sup>-14</sup></code> are mishandled; software should either ensure inputs are not in this range, or ensure that the subsequent consumer of FP16 data treats FP16 denormals as zero. Converting FP32 to FP16, the flushed inputs become zero with the sign kept, and an input <code>(1 + f) × 2<sup>-15</sup></code> in the mishandled range keeps the top ten bits of <code>f</code> under an exponent field of zero, losing its implicit leading one, i.e. it becomes <code>f × 2<sup>-14</sup></code> truncated</td></tr>
</table>

On Blackhole, setting `Pac_LF8_4b_exp = true` makes FP8 in `LateToFormat` mean e4m3 (1 sign bit, 4 bit exponent with a bias of 7, 3 bit mantissa) rather than e5m2. The late conversion from FP16 to e4m3 is then:

```c
uint8_t FP16ToE4M3(uint16_t x) {
  uint1_t Sign = x >> 15;
  uint5_t Exp = x.Bits[14:10];
  uint10_t Man = x & 0x3ff;
  if (Exp < 8) { return Sign << 7; }                         // Zero, keeping the sign
  if (Exp >= 24) { return (Sign << 7) | 0x7f; }              // Saturate
  return (Sign << 7) | ((Exp - 8) << 3) | (Man >> 7);    // Truncate
}
```

An input in range <code>2<sup>-7</sup> ≤ |x| &lt; 2<sup>-6</sup></code> keeps the top three bits of its mantissa under an exponent field of zero, losing its implicit leading one. An exponent field of 15 is an ordinary exponent: e4m3 as packed has no infinity or NaN.

In some cases, the early format conversion will already have flushed the problematic ranges to zero. To cover the remaining cases, the [exponent thresholding](ExponentThresholding.md) feature of the packer can be used to ensure that problematic ranges have been flushed to zero long before reaching the late format conversion.

The late format conversion sometimes preserves NaNs, and sometimes replaces them with infinity, depending on the nature of the late format conversion:

<table><thead><tr><th/><th>Mantissa widens</th><th>Mantissa stays same width</th><th>Mantissa narrows</th></tr></thead>
<tr><th align="left">Input exponent is 5 bits</th><td colspan="3">Input is never NaN, as types with a 5-bit exponent are treated as not having NaN; see <a href="../FloatBitPatterns.md#fp16">FP16 bit patterns</a> for details</td></tr>
<tr><th align="left">Input&nbsp;and&nbsp;output&nbsp;exponent&nbsp;both&nbsp;8&nbsp;bits</th><td colspan="2">NaN preserved</td><td>NaN can become infinity, if that is the outcome of truncating mantissa bits</td></tr>
<tr><th align="left">Exponent&nbsp;narrows&nbsp;from&nbsp;8&nbsp;bits&nbsp;to&nbsp;5&nbsp;bits</th><td colspan="3">NaN becomes infinity, as types with a 5-bit exponent are treated as not having NaN; see <a href="../FloatBitPatterns.md#fp16">FP16 bit patterns</a> for details</td></tr>
</table>

## Final L1 output format

The final L1 output format will be one of:
* **FP32:** Regular IEEE754 FP32. 32 bits per datum.
* **TF32:** Like regular IEEE754 FP32, but with mantissa reduced to just 10 bits. 32 bits per datum, of which the top 19 bits are meaningful, and the low 13 bits are always zero.
* **BF16:** Like regular IEEE754 FP32, but with mantissa reduced to just 7 bits. 16 bits per datum.
* **FP16:** Like IEEE754 FP16 for normal values, but different bit pattern for infinity, and no bit patterns meaning NaN. See [FP16 bit patterns](../FloatBitPatterns.md#fp16) for details. 16 bits per datum.
* **FP8:** For normal values, like IEEE754 FP16, but with mantissa reduced to just 2 bits (i.e. e5m2). Different bit pattern for infinity, and no bit patterns meaning NaN. Encoding follows the [FP16 bit patterns](../FloatBitPatterns.md#fp16), but with mantissa reduced to just 2 bits. 8 bits per datum. On Blackhole with `Pac_LF8_4b_exp = true`, e4m3 instead, as described above.
* **BFP8 / BFP4 / BFP2:** Either 8 or 4 or 2 bits per datum, of which the high bit is a sign bit and the remaining bits are magnitude (not mantissa, because there's no implicit `1` bit). Each group of 16 datums then shares a single 8-bit exponent, which is interpreted similar to FP32.
* **BFP8a / BFP4a / BFP2a:** Either 8 or 4 or 2 bits per datum, of which the high bit is a sign bit and the remaining bits are magnitude (not mantissa, because there's no implicit `1` bit). Each group of 16 datums then shares a single 5-bit exponent, which is interpreted similar to FP16, and is zero-extended to 8 bits for storage in memory.
* **INT32:** This is a sign-magnitude format (not a two's complement format) with one sign bit and 31 magnitude bits.
* **INT16:** This is a sign-magnitude format (not a two's complement format) with one sign bit and 15 magnitude bits, though it is often used to transport opaque 16-bit data, in which case software is free to decide on any interpretation of the 16 bits.
* **INT8:** This is a sign-magnitude format (not a two's complement format) with one sign bit and 7 magnitude bits.
* **UINT8:** Regular `uint8_t` for integers in the range 0 through 255. 8 bits per datum.

For all BFP formats, there is a separate output stream in L1 for the exponents, consisting of one byte per 16 datums.

For all BFP4 formats, two datums are packed into each byte of L1. For all BFP2 formats, four datums are packed into each byte of L1.

## Configuring the conversions

The early format conversion is configured by these variables, set from configuration fields as:

```c
uint1_t StateID = ThreadConfig[CurrentThread].CFG_STATE_ID_StateID;
auto& ConfigState = Config[StateID];

bool Read_32b_data  = ConfigState.PCK_DEST_RD_CTRL_Read_32b_data;
bool Round_10b_mant = ConfigState.PCK_DEST_RD_CTRL_Round_10b_mant;
bool Read_raw       = ConfigState.PCK_DEST_RD_CTRL_Read_int8;
bool Read_unsigned  = ConfigState.PCK_DEST_RD_CTRL_Read_unsigned;

uint4_t IntermediateFormat;

if (ConfigState.ALU_FORMAT_SPEC_REG_Dstacc_override) {
  NonContractualBehavior(); // No known usage
  if (TTArchitecture == Blackhole && ConfigState.ALU_FORMAT_SPEC_REG_Dstacc_val != CurrentPacker.Config[StateID].In_data_format) {
    UnsupportedFunctionality(); // Not described here: the late conversion is still from In_data_format
  }
  IntermediateFormat = ConfigState.ALU_FORMAT_SPEC_REG_Dstacc_val;
} else if (TTArchitecture == Blackhole) {
  IntermediateFormat = CurrentPacker.Config[StateID].In_data_format; // ALU_FORMAT_SPEC_REG2_Dstacc has no effect on Blackhole
} else {
  IntermediateFormat = ConfigState.ALU_FORMAT_SPEC_REG2_Dstacc;
}

uint32_t ShiftAmount;
if (ConfigState.INT_DESCALE_Enable) {
  if (ConfigState.INT_DESCALE_Mode) {
    ShiftAmount = Config.INT_DESCALE_VALUES_SEC[(z & 63) >> 2].Value >> ((z & 3) * 8); // z is the packer's Z position (see below)
  } else {
    ShiftAmount = Config.INT_DESCALE_VALUES_SEC0_Value;
  }
} else {
  ShiftAmount = 0;
}

// The rounding counts (see "Rounding" in the early format conversion, and the BFP conversions), for each datum.
uint8_t EarlyCount() {
  if (!ConfigState.ALU_ROUNDING_MODE_Gasket_srnd_en) { return 0x80; }
  NonContractualBehavior(); // Stochastic rounding
  return UnpredictableValue();
}
uint8_t BFPCount() {
  if (!ConfigState.ALU_ROUNDING_MODE_Packer_srnd_en) { return 0x80; }
  NonContractualBehavior(); // Stochastic rounding
  return UnpredictableValue();
}
```

In `INT_DESCALE_Mode`, `z` is the Z position of the packer's tile position generator (see [edge masking](EdgeMasking.md)) plus the packer's `DEST_TARGET_REG_CFG_PACK_SEC[i].ZOffset`, so each XY plane of `pack_reads_per_xy_plane` rows can have its own shift amount. Only the low five bits of the selected byte are used, in either mode. It does not affect conversions to INT32.

The conversion these variables select is a cell of the tables above: a row (the format converted to) and how. `Read_32b_data` decides whether `Dst` is read as 32-bit or 16-bit datums, but no variable says which format the datums in `Dst` are, so each 16-bit case below names the `Dst` format it is described for. Combinations for which `SelectEarlyConversion` gives `NotDescribed` are not described here:

```c
enum Conversion : uint4_t { Identity, Bitcast, Rounding, Truncation, ExponentNarrowing,
                            RoundingToTF32ThenExponentNarrowing, TruncationToTF32ThenExponentNarrowing, Top16Bits,
                            SignBitOnly, ViaPackInt8, Widened };
struct EarlyConversion {
  Format To;      // A row of the tables above: a data format, or E8M6, E5M7 or E5M6
  Conversion How;
};
constexpr std::nullopt_t NotDescribed = std::nullopt;

std::optional<EarlyConversion> SelectEarlyConversion() {
  if (Read_32b_data) { // Dst holds FP32 or INT32 datums
    switch (IntermediateFormat) {
    case INT32: return {FP32, Identity}; // Or {INT32, Bitcast}: the bits pass unchanged either way
    case FP32:
      if (Read_raw || !Round_10b_mant) { return {FP32, Identity}; } // Or {INT32, Bitcast}: the bits pass unchanged either way
      else { return {TF32, Rounding}; }
    case TF32:
      if (Read_raw) { return {FP32, Identity}; } // Or {INT32, Bitcast}: the bits pass unchanged either way
      else { return {TF32, Rounding}; }
    case BF16:
      if (Read_raw) { return {BF16, Truncation}; }
      else if (Round_10b_mant) { // Can only be used if the late conversion is from TF32 to FP16
        return {TF32, Rounding};
      } else {
        return {BF16, Rounding};
      }
    case BFP8:
      if (Read_raw) { return {BF16, Truncation}; }
      else { return {E8M6, Rounding}; }
    case FP16:
      if (TTArchitecture == Blackhole && Round_10b_mant) {
        if (Read_raw) { return {FP16, TruncationToTF32ThenExponentNarrowing}; }
        else { return {FP16, RoundingToTF32ThenExponentNarrowing}; }
      }
      // On Wormhole, Round_10b_mant has no effect here, and the exponent is not narrowed: the datum keeps only the low
      // five bits of its 8-bit exponent field, so this does not give FP16 values. Keep the datum as FP32 instead (or
      // round it to TF32), and let the late conversion narrow it.
      return NotDescribed;
    case INT16: return {INT16, Top16Bits}; // Opaque data: no conversion, rounding or saturation
    case INT8: return {Read_unsigned ? UINT8 : INT8, ViaPackInt8}; // PackInt8 is below
    default: return NotDescribed;
    }
  } else { // Dst holds BF16, FP16 or INT16 datums
    switch (IntermediateFormat) {
    case TF32: // From BF16
      if (!Read_raw) { return {TF32, Rounding}; }
      return NotDescribed;
    case FP32: // From BF16
      if (!Read_raw && Round_10b_mant) { return {TF32, Rounding}; }
      if (Round_10b_mant) {
        UnsupportedFunctionality();
        return NotDescribed;
      }
      // Each BF16 datum lands in the high 16 bits, but the low 16 bits are not zero; they come from other data in Dst
      // (see Widened below). To get FP32, keep the datum as BF16 instead, and let the late conversion widen it.
      NonContractualBehavior();
      return {FP32, Widened};
    case INT32: // From BF16, FP16 or INT16
      if (Round_10b_mant) { return NotDescribed; }
      NonContractualBehavior(); // As for FP32 above
      return {FP32, Widened}; // Or {INT32, Widened}: the bits pass unchanged either way
    case BF16: // From BF16
      if (Read_raw) { return {BF16, Identity}; }
      else if (Round_10b_mant) { return {TF32, Rounding}; } // Can only be used if the late conversion is from TF32 to FP16, and if available, is the preferred choice for efficiency reasons
      else { return {BF16, Rounding}; }
    case BFP8: // From BF16
      if (Read_raw) { return {BF16, Identity}; } // Except that it turns -0 into -infinity, so not actually an identity
      else { return {E8M6, Rounding}; }
    case FP16:
      if (TTArchitecture == Blackhole && Round_10b_mant) { return {FP16, ExponentNarrowing}; } // From BF16, with no rounding
      else if (Read_raw) { return {FP16, Identity}; } // From FP16
      else { return {FP16, Rounding}; } // From FP16
    case BFP8a: // From FP16
      if (Read_raw) { return {E5M7, Truncation}; }
      else { return {E5M6, Rounding}; }
    case FP8: // From FP16
      if (Read_raw) { return {FP8, Truncation}; }
      return NotDescribed;
    case INT8: // From BF16 or FP16
      if (Read_raw && !Read_unsigned) { return {INT8, SignBitOnly}; }
      return NotDescribed;
    case INT16: return {INT16, Identity}; // From INT16
    default: return NotDescribed;
    }
  }
}
```

`Widened` reads `Dst` as 16-bit datums but passes on 32-bit ones, as `Identity` does for a 32-bit read: the datum read from `Dst16b[Row][Column]` becomes the high 16 bits, and the low 16 bits are the raw bits `DstBits[Adj16(Row | 4)][Column]` of the same column of another row (rows 0 to 3 of each group of eight take the low halves from rows 4 to 7, and rows 4 to 7 from themselves), unconverted. On Wormhole, `ALU_ACC_CTRL_Fp32_enabled` makes no difference to it.

On Wormhole, if the late conversion is from BF16 to FP16, `Round_10b_mant` should be `true` wherever `IntermediateFormat = BF16` and `Read_32b_data = true`: the early conversion then rounds each FP32 datum to ten mantissa bits and passes the three below BF16's seven to the late conversion beside the datum, which uses all ten, so the FP16 result is the datum rounded to nearest (ties away from zero) before the exponent is narrowed. With `Round_10b_mant = false`, the FP16 result has only BF16's seven mantissa bits, the rest zero. The late conversions to other formats ignore the three extra bits, so with `Round_10b_mant = true` they see each datum rounded to ten mantissa bits then truncated to seven. From BF16 datums in `Dst` (`Read_32b_data = false`) there is nothing below the seventh bit, and `Round_10b_mant` changes nothing. Elsewhere, if the late conversion is from BF16 to FP16, `Round_10b_mant` should be `false` wherever `IntermediateFormat = BF16`.

For `IntermediateFormat = INT8` with `Read_32b_data = true`, each 32-bit datum `x` becomes `PackInt8(x, EarlyCount())`:

```c
uint8_t PackInt8(uint32_t x, uint8_t Count) { // x is a sign-magnitude INT32 datum, or the bits of an FP32 datum; Count is EarlyCount()
  if (Read_raw) {
    if (Read_unsigned) { return x & 0xff; }         // Low 8 bits (of the magnitude, or of the mantissa)
    else { return ((x >> 31) << 7) | (x & 0x7f); }
  }
  // From INT32 only:
  uint1_t Sign = x >> 31;
  uint32_t Mag = x & 0x7fffffff;
  uint5_t Shift = ShiftAmount & 0x1f;
  if (Shift) {
    if (ConfigState.ALU_ROUNDING_MODE_Gasket_srnd_en) { UnsupportedFunctionality(); } // Stochastic rounding with a shift is not described here
    Mag = (Mag + (1u << (Shift - 1))) >> Shift; // Round to nearest, ties away from zero
  } else if (Count == 0 && x != 0) {
    Mag += 1; // No bits below the magnitude, so only a count of zero rounds up, even -0
  }
  if (Read_unsigned) { return min(Mag, 255u); }   // The sign is dropped: e.g. -5 becomes 5
  Mag = min(Mag, 127u);
  return Mag ? ((Sign << 7) | Mag) : 0;       // A zero magnitude is +0, even if the input was negative
}
```

The late format conversion is configured using the `LateFromFormat` and `LateToFormat` variables, which map to concrete configuration fields as:
```c
uint1_t StateID = ThreadConfig[CurrentThread].CFG_STATE_ID_StateID;

uint4_t LateFromFormat = CurrentPacker.Config[StateID].In_data_format;
uint4_t LateToFormat   = CurrentPacker.Config[StateID].Out_data_format;
bool    Pac_LF8_4b_exp = CurrentPacker.Config[StateID].Pac_LF8_4b_exp; // Blackhole only
```

It is usually the case that `IntermediateFormat` and `LateFromFormat` should be set to the same value (on Blackhole, both come from `In_data_format`). All three of `IntermediateFormat` and `LateFromFormat` and `LateToFormat` are 4-bit fields with the same encoding, but some values mean different things in different fields:

|Value|Name|In `IntermediateFormat` or `LateFromFormat`|In `LateToFormat` (the format written to L1)|
|---|---|---|---|
|`0b0000`|`FP32`|FP32|FP32|
|`0b0001`|`FP16`|FP16|FP16|
|`0b0010`|`BFP8a`|A per-datum format with a 5-bit exponent: E5M7 (early conversion with `Read_raw = true`) or E5M6 (with `Read_raw = false`)|BFP8a|
|`0b0011`|`BFP4a`|Not valid|BFP4a|
|`0b0100`|`TF32`|TF32|TF32|
|`0b0101`|`BF16`|BF16|BF16|
|`0b0110`|`BFP8`|A per-datum format with an 8-bit exponent: BF16 (early conversion with `Read_raw = true`) or E8M6 (with `Read_raw = false`)|BFP8|
|`0b0111`|`BFP4`|Not valid|BFP4|
|`0b1000`|`INT32`|INT32|INT32|
|`0b1001`|`INT16`|INT16|INT16|
|`0b1010`|`FP8`|FP8 (e5m2)|FP8 (e5m2; e4m3 on Blackhole with `Pac_LF8_4b_exp = true`)|
|`0b1011`|`BFP2a`|Not valid|BFP2a|
|`0b1110`|`INT8`|INT8, or UINT8 with `Read_unsigned = true`|INT8 or UINT8 (the late conversion passes the 8 bits through)|
|`0b1111`|`BFP2`|Not valid|BFP2|

`0b1100` and `0b1101` have no name. The BFP formats are only actually BFP in `LateToFormat`, where each group of 16 datums gets one shared exponent; in the other two fields, `BFP8a` and `BFP8` name a type with the exponent width of the BFP format but one exponent per datum, which in the case of `BFP8` gives a type almost identical to BF16.

## Quasar

On Quasar, there is one conversion, not an early and a late one: a pack converts each datum from its packer's register format (`THCON_PACKER<p>_REG0_IN_DATA_FORMAT`) to its buffer descriptor's `Format`, both [format codes](../BufferDescriptors.md#format-codes). The pairs it can convert are these; any other pair is `UndefinedBehavior`:

|Register format|→|L1 format|
|---|---|---|
|`FP32`|→|`FP32`, `TF32`, `FP16`, `BF16`, `FP8_E5M2`, `FP8_E4M3`, or any MX format|
|`FP16` or `BF16`|→|`FP16`, `BF16`, `FP8_E5M2`, `FP8_E4M3`, or any MX format|
|`INT32`|→|`INT32`, `INT8` or `UINT8`|
|`INT16`, `INT8` or `UINT8`|→|The same format|

```c
bool QuasarPackPairIsLegal(uint8_t InFormat, uint8_t OutFormat) {
  bool Small = OutFormat in {FP16, BF16, FP8_E5M2, FP8_E4M3} || IsMXFormat(OutFormat);
  return (InFormat == FP32 && (OutFormat in {FP32, TF32} || Small))
      || (InFormat in {FP16, BF16} && Small)
      || (InFormat == INT32 && OutFormat in {INT32, INT8, UINT8})
      || (InFormat in {INT16, INT8, UINT8} && OutFormat == InFormat);
}
```

A pack converts its datums in blocks of 32, two 16-datum rows at a time, as an MX format shares one scale among them. Each datum is read from its two cells, `Hi` and `Lo` (`Lo` only for a 32-bit register format), by `QuasarPackRead`; goes through the exponent threshold, ReLU and edge mask ([`QuasarPackOps`](ReLU.md#quasar)); and is taken apart by `QuasarPackFront`, where `Masked` is true for a datum the edge mask replaced in edge mask mode 1. The block's exponent and scale come from all 32 datums (`QuasarPackBlockExp`, `QuasarPackScale`), and then each datum becomes its L1 bits (`QuasarPackElement`, `QuasarPackL1Bits`), which the pack writes as [its layout in L1](../BufferDescriptors.md#layout-in-l1) says; an MX block's scale goes to its byte of the tile's scale section. `FP8OverflowEn` is `FMT_CTRL_FP8_OVF_EN`, `NegZeroInf` is `FMT_CTRL_MXINT_NEGZERO_EQ_NEGINF` and `RoundToInf` is `FMT_CTRL_MX_BLOCK_EXP_RND_TO_INF`. `Descale` is the datum's integer descale shift (`QuasarPackDescale`, below). Rounding is to nearest, ties to even, and for a datum below the normal range of an MX float element it follows the shift to the subnormal place, which drops the bits shifted out: a value just above a tie there rounds as the tie. With `Stochastic`, rounding is instead [stochastic](#stochastic-rounding), against `Count`.

```c
// A datum as read: its sign, its exponent field (FP16's 5 bits in the low bits), its mantissa field left-aligned
// in 23 bits (an INT8 or UINT8 magnitude in bits 19 through 13 or 20 through 13), and the integer word of INT32 (Word).
struct QuasarPackValue {
  uint1_t Sign;
  uint8_t Exp;
  uint23_t Man;
  uint32_t Word;
};

QuasarPackValue QuasarPackRead(uint8_t InFormat, uint16_t Hi, uint16_t Lo) {
  QuasarPackValue v;
  bool Exp8 = InFormat in {FP32, BF16, INT32, INT16};
  v.Sign = Hi.Bit[15];
  v.Exp = Exp8 ? Hi.Bits[7:0] : Hi.Bits[4:0];
  if (InFormat == FP32) {
    v.Man = (Hi.Bits[14:8] << 16) | Lo;
  } else {
    v.Man = (Hi.Bits[14:8] << 16) | (Exp8 ? 0 : Hi.Bits[7:5] << 13);
  }
  v.Word = (uint32_t(Hi.Bit[15]) << 31) | (uint32_t(Hi.Bits[7:0]) << 23) | (Hi.Bits[14:8] << 16) | Lo;
  return v;
}

// A datum as the converter takes it: Exp is its exponent rebiased to 127 (0 stays 0), or 0 where it must not take
// part in the block's exponent: an infinity or NaN for an MX format, or a datum masked in edge mask mode 1 for an
// MX integer format.
struct QuasarPackIn {
  uint1_t Sign;
  uint23_t Man;
  uint32_t Word;
  uint8_t Exp;
  bool Zero;
  bool Inf;
  bool NaN;
  bool Masked;
};

QuasarPackIn QuasarPackFront(uint8_t InFormat, uint8_t OutFormat, QuasarPackValue v, bool Masked) {
  QuasarPackIn d;
  bool Float = InFormat in {FP32, FP16, BF16};
  uint8_t Ones = InFormat == FP16 ? 0x1f : 0xff;
  uint8_t Bias = InFormat == FP16 ? 15 : Float ? 127 : 0;
  bool MXInt = OutFormat in {MXINT8, MXINT4, MXINT2};
  d.Sign = v.Sign;
  d.Man = v.Man;
  d.Word = v.Word;
  d.Zero = v.Exp == 0 && v.Man == 0;
  d.Inf = Float && v.Exp == Ones && v.Man == 0;
  d.NaN = Float && v.Exp == Ones && v.Man != 0;
  d.Masked = Masked;
  uint8_t Rebiased = (d.Inf || d.NaN) ? 0xff : v.Exp == 0 ? 0 : v.Exp - Bias + 127;
  bool Aside = ((d.Inf || d.NaN) && IsMXFormat(OutFormat)) || (Masked && MXInt);
  d.Exp = Aside ? 0 : Rebiased;
  return d;
}

// Whether a datum's mantissa is flushed as a subnormal of its register format.
bool QuasarPackFlushes(uint8_t InFormat, uint8_t OutFormat, QuasarPackIn d) {
  return d.Exp == 0 && InFormat in {FP32, FP16, BF16} && InFormat != OutFormat;
}

// The block's exponent: the largest of its 32 datums' Exp, plus one with RoundToInf unless it is 0, 254 or 255.
uint8_t QuasarPackBlockExp(uint8_t Exp[32], bool RoundToInf) {
  uint8_t Largest = 0;
  for (unsigned i = 0; i < 32; ++i) {
    if (Exp[i] > Largest) { Largest = Exp[i]; }
  }
  return RoundToInf && Largest != 0 && Largest < 254 ? Largest + 1 : Largest;
}

// What the converter knows of a format.
struct QuasarPackFormat {
  uint8_t Bias;
  uint8_t MaxExp;   // The largest normal exponent, biased to 127
  uint23_t MaxMan;  // An MX integer's largest magnitude
  uint8_t SatExp;   // What an overflow saturates to
  uint23_t SatMan;
  uint8_t InfExp;   // Infinity's exponent field (its mantissa field is 0)
  uint8_t NaNExp;
  uint23_t NaNMan;
  bool HasSat;
  bool HasInf;
  bool HasNaN;
  bool HasSubnormal;
  bool MXInt;
  bool MXFloat;
  bool Integer;
  bool Signed8;
  uint32_t Prec;    // Mantissa bits kept below the leading one (an MX integer's magnitude bits)
};

QuasarPackFormat QuasarPackFormatOf(uint8_t Format) {
  QuasarPackFormat f;
  f.Bias = 0;
  f.MaxExp = 0;
  f.MaxMan = 0;
  f.SatExp = 0;
  f.SatMan = 0;
  f.InfExp = 0;
  f.NaNExp = 0;
  f.NaNMan = 0;
  f.HasSat = false;
  f.HasInf = false;
  f.HasNaN = false;
  f.HasSubnormal = false;
  f.MXInt = false;
  f.MXFloat = false;
  f.Integer = false;
  f.Signed8 = false;
  f.Prec = 10;
  if (Format in {FP32, TF32, BF16, FP16}) {
    f.Bias = Format == FP16 ? 15 : 127;
    f.MaxExp = Format == FP16 ? 143 : 254;
    f.SatExp = Format == FP16 ? 0x1f : 0xff;
    f.SatMan = Format == FP32 ? 0x7fffff : Format == BF16 ? 0x7f0000 : 0x7fe000;
    f.InfExp = f.SatExp;
    f.NaNExp = f.SatExp;
    f.NaNMan = 0x400000;
    f.HasInf = true;
    f.HasNaN = true;
    f.Prec = Format == BF16 ? 7 : 10;
  } else if (Format in {FP8_E5M2, MXFP8_E5M2, FP8_E4M3, MXFP8_E4M3, MXFP6_E3M2, MXFP6_E2M3, MXFP4}) {
    bool E5M2 = Format in {FP8_E5M2, MXFP8_E5M2};
    bool E4M3 = Format in {FP8_E4M3, MXFP8_E4M3};
    f.Bias = E5M2 ? 15 : E4M3 ? 7 : Format == MXFP6_E3M2 ? 3 : 1;
    f.SatExp = E5M2 ? 0x1e : E4M3 ? 0xf : Format == MXFP6_E3M2 ? 7 : 3;
    f.SatMan = Format == MXFP6_E2M3 ? 0x700000 : Format == MXFP4 ? 0x400000 : 0x600000;
    f.MaxExp = f.SatExp - f.Bias + 127;
    f.HasSat = !E5M2;
    f.HasInf = E5M2;
    f.HasNaN = E5M2 || E4M3;
    f.InfExp = E5M2 ? 0x1f : 0;
    f.NaNExp = E5M2 ? 0x1f : E4M3 ? 0xf : 0;
    f.NaNMan = E5M2 ? 0x400000 : E4M3 ? 0x700000 : 0;
    f.HasSubnormal = true;
    f.MXFloat = IsMXFormat(Format);
    f.Prec = E5M2 || Format == MXFP6_E3M2 ? 2 : Format == MXFP4 ? 1 : 3;
  } else if (Format in {MXINT8, MXINT4, MXINT2}) {
    f.Prec = Format == MXINT8 ? 7 : Format == MXINT4 ? 3 : 1;
    f.MaxMan = (0x7fffff << (23 - f.Prec)) & 0x7fffff;
    f.SatMan = f.MaxMan;
    f.HasSat = true;
    f.MXInt = true;
  } else if (Format in {INT32, INT16, INT8, UINT8}) {
    f.Integer = true;
    f.Signed8 = Format == INT8;
  }
  return f;
}

// The block's scale, from its exponent and, per datum (bit i), whether it is a NaN, an infinity, and a zero or
// flushed: 255 when all 32 are NaN, 254 when one is an infinity and the rest are infinities, NaNs, zeros or
// flushed; else an MX integer format's block exponent, an MX float format's block exponent less its largest
// exponent (both biased to 127), floored at 0. Only an MX format reads it.
uint8_t QuasarPackScale(uint8_t OutFormat, uint8_t BlockExp, uint32_t NaN, uint32_t Inf, uint32_t ZeroOrFlushed) {
  QuasarPackFormat f = QuasarPackFormatOf(OutFormat);
  uint8_t Floor = f.MaxExp - 127;
  if (NaN == 0xffffffff) { return 255; }
  if (Inf != 0 && (Inf | NaN | ZeroOrFlushed) == 0xffffffff) { return 254; }
  if (f.MXInt) { return BlockExp; }
  if (BlockExp > Floor) { return BlockExp - f.MaxExp + 127; }
  return 0;
}

struct QuasarPackParts {
  uint1_t Sign;
  uint8_t Exp;
  uint23_t Man;
};

// Rounds mantissa Man (its leading one at bit 23, or an MX integer's magnitude from bit 23 down) with exponent Exp
// (bit 8 set for an exponent below zero) to the format's precision, to nearest, ties to even, or with Stochastic up
// when the bits below those kept, left-aligned, exceed Count's top bits as many (two fewer for MXINT4 and MXINT2). A
// carry out of a subnormal gives exponent 128, the mark of a datum rounded up to the smallest normal.
QuasarPackParts QuasarPackRound(QuasarPackFormat f, uint1_t Sign, uint9_t Exp, uint24_t Man, bool Stochastic,
                                uint32_t Count) {
  QuasarPackParts r;
  uint32_t Keep = f.MXInt ? f.Prec : f.Prec + 1;
  uint32_t Trunc = 24 - Keep;
  bool Lsb = Man.Bit[Trunc];
  bool Guard = Man.Bit[Trunc - 1];
  bool Sticky = (Man & ((1u << (Trunc - 1)) - 1)) != 0;
  uint64_t x = (uint64_t(Exp) << 24) | (Man & (0xffffff << Trunc) & 0xffffff);
  bool Up = Guard && (Lsb || Sticky);
  if (Stochastic) {
    uint32_t Width = f.MXInt && f.Prec != 7 ? Trunc - 2 : Trunc;
    uint32_t Below = (Man & ((1u << Trunc) - 1)) << (32 - Trunc);
    Up = Below > (Count & (0xffffffff << (32 - Width)));
  }
  uint64_t y = Up ? x + (1u << Trunc) : x;
  bool ToNormal = x.Bit[23] == 0 && y.Bit[23] == 1 && !f.MXInt;
  uint32_t p = (Man == 0 || (y >> 33) != 0) ? 0 : (y >> 32) != 0 ? 0xffffffff : uint32_t(y);
  r.Exp = ToNormal ? 128 : p.Bits[31:24];
  uint23_t m = f.MXInt ? p.Bits[23:1] : p.Bits[22:0];
  bool Inf = !f.MXInt && r.Exp == 255;
  r.Man = (Inf ? 0 : m) & (0x7fffff << (23 - f.Prec));
  r.Sign = f.MXInt && r.Man == 0 && (r.Exp == Exp || r.Exp == 0) ? 0 : Sign;
  return r;
}

// An INT32 datum (sign and magnitude) to INT8 or UINT8: the magnitude shifted right by Descale, rounded to
// nearest with ties to even (with Stochastic, up when the bits shifted out, left-aligned, exceed Count with its low
// nine bits clear), saturated at 127 or 255; the sign kept, also on a zero result. At a Descale of 31, the bit that
// decides a tie is the sign bit (Lsb is Word.Bit[31]), so 0xC0000000 (-0.5) rounds to a magnitude of 1 and
// 0x40000000 (+0.5) to 0.
QuasarPackParts QuasarPackRoundInt(bool Signed8, uint32_t Word, uint5_t Descale, bool Stochastic, uint32_t Count) {
  QuasarPackParts r;
  bool Lsb = Word.Bit[Descale];
  bool Guard = Descale > 0 && Word.Bit[Descale - 1];
  bool Sticky = Descale > 1 && (Word & ((1u << (Descale - 1)) - 1)) != 0;
  uint31_t q = Word.Bits[30:0] >> Descale;
  bool Up = Guard && (Lsb || Sticky);
  if (Stochastic) {
    Up = Descale > 0 && ((Word & ((1u << Descale) - 1)) << (32 - Descale)) > (Count & 0xfffffe00);
  }
  uint9_t q9 = q.Bits[7:0] + (Up ? 1 : 0);
  bool Overflow = q.Bits[30:8] != 0 || q9.Bit[8] || (Signed8 && q9.Bit[7]);
  uint8_t u = Word == 0 ? 0 : Overflow ? (Signed8 ? 0x7f : 0xff) : q9.Bits[7:0];
  r.Sign = Word.Bit[31];
  r.Exp = 0;
  r.Man = u << 13;
  return r;
}

// One datum of the block to its L1 element: aligned to the scale (an MX integer's magnitude shifted right by the
// block exponent less its own; an MX float, FP8, FP16 or TF32 datum below the normal range shifted to its subnormal
// place), rounded, then the special cases: NaN to the format's NaN (or +0 where it has none); infinity, and
// overflow, to the format's infinity where it has one (FP8_E5M2 only with FP8OverflowEn), FP8_E4M3's NaN with
// FP8OverflowEn, and the largest finite value otherwise; a subnormal to zero where the format has none; and an MX
// integer in two's complement. Equal formats are not rounded.
QuasarPackParts QuasarPackElement(uint8_t InFormat, uint8_t OutFormat, bool FP8OverflowEn, bool NegZeroInf,
                                  uint8_t BlockExp, uint8_t Scale, uint5_t Descale, QuasarPackIn d,
                                  bool Stochastic, uint32_t Count) {
  QuasarPackFormat fi = QuasarPackFormatOf(InFormat);
  QuasarPackFormat fo = QuasarPackFormatOf(OutFormat);
  bool Same = InFormat == OutFormat;
  bool MX = fo.MXInt || fo.MXFloat;
  bool IntPath = InFormat in {INT32, INT16};
  uint8_t DatumExp = fo.MXInt ? 1 : d.Exp;
  uint9_t Rel = (fo.MXFloat ? Scale : 127) - DatumExp - fo.Bias;
  bool Under = (DatumExp == 0 || Rel.Bit[8] == 0) && !fo.Integer && !fo.MXInt && !d.Inf && !d.NaN;
  uint9_t Shamt = !Same && Under && !d.Zero ? Rel + 1 : 0;
  uint8_t Shift = fo.MXInt ? BlockExp - d.Exp : Shamt.Bits[7:0];
  uint24_t Man;
  if (QuasarPackFlushes(InFormat, OutFormat, d) || (fo.MXInt && d.Man == 0 && d.Exp == 0)) {
    Man = 0;
  } else {
    Man = ((1u << 23) | d.Man) >> (Shift > 31 ? 31 : Shift);
  }
  uint1_t Sign0 = IntPath ? d.Word.Bit[31] : d.Sign;
  uint8_t Exp0 = IntPath ? d.Word.Bits[30:23] : DatumExp;
  uint24_t Man0 = IntPath ? d.Word.Bits[23:0] : Man;
  uint8_t Rescaled = Under ? 0 : MX ? Exp0 - Scale + 127 : Exp0;
  QuasarPackParts r;
  if (Same) {
    r.Sign = Sign0;
    r.Exp = IntPath ? Exp0 : Rescaled;
    r.Man = Man0.Bits[22:0];
  } else if (IntPath) {
    r = QuasarPackRoundInt(fo.Signed8, d.Word, Descale, Stochastic, Count);
  } else {
    r = QuasarPackRound(fo, Sign0, Rescaled, Man0, Stochastic, Count);
  }
  int9_t Exp9 = IntPath ? r.Exp : (fo.MXInt || r.Exp == 0) ? 0 : Rescaled == 0 ? r.Exp - 127 : r.Exp - 127 + fo.Bias;
  bool FP8 = OutFormat in {FP8_E5M2, MXFP8_E5M2, FP8_E4M3, MXFP8_E4M3};
  bool HasSat = FP8 ? !FP8OverflowEn : fo.HasSat;
  bool OverflowNaN = OutFormat in {FP8_E4M3, MXFP8_E4M3} && FP8OverflowEn;
  bool HasInf = OutFormat in {FP8_E5M2, MXFP8_E5M2} ? FP8OverflowEn : fo.HasInf;
  QuasarPackParts o;
  o.Sign = r.Sign;
  o.Exp = Exp9.Bits[7:0];
  o.Man = r.Man;
  if (fi.HasNaN && d.NaN) {
    if (fo.HasNaN) {
      o.Exp = fo.NaNExp;
      o.Man = fo.NaNMan;
    } else {
      o.Sign = 0;
      o.Exp = 0;
      o.Man = 0;
    }
  }
  if (fi.HasInf && d.Inf) {
    if (HasInf) {
      o.Sign = Sign0;
      o.Exp = fo.InfExp;
      o.Man = 0;
    } else if (OverflowNaN) {
      o.Exp = fo.NaNExp;
      o.Man = fo.NaNMan;
    } else {
      o.Sign = Sign0;
      o.Exp = fo.SatExp;
      o.Man = fo.SatMan;
    }
  }
  bool AboveSat = Exp9 > fo.SatExp || (Exp9 == fo.SatExp && r.Man >= fo.SatMan);
  bool AboveMax = Exp9 > fo.SatExp || (Exp9 == fo.SatExp && r.Man > fo.SatMan);
  if (HasSat && !d.NaN && AboveSat) {
    o.Sign = Sign0;
    o.Exp = fo.SatExp;
    o.Man = fo.SatMan;
  }
  if (HasInf && !d.NaN && Exp9 >= fo.InfExp) {
    o.Sign = Sign0;
    o.Exp = fo.InfExp;
    o.Man = 0;
  }
  if (OverflowNaN && !d.NaN && AboveMax) {
    o.Exp = fo.NaNExp;
    o.Man = fo.NaNMan;
  }
  if (!fo.HasSubnormal && Under && !Same && !(r.Exp != 0 && Rescaled == 0)) {
    o.Exp = 0;
    o.Man = 0;
  }
  if (fo.MXInt && NegZeroInf && (d.Masked || (d.Inf && Sign0))) {
    o.Sign = 1;
    o.Man = 0;
  }
  if (fo.MXInt) {
    if (DatumExp == Scale && !d.NaN && !d.Inf) {
      o.Man = r.Man;
    } else if (r.Exp > Rescaled && !d.NaN && !d.Inf) {
      o.Man = fo.MaxMan;
    }
    if (o.Sign) {
      o.Man = (uint8_t(~o.Man.Bits[22:15] + 1) << 15) | o.Man.Bits[14:0];
    }
  }
  return o;
}

// The bits the pack writes for a datum of L1 format Format, in the low bits of the result: an MXFP6 element in the
// high six bits of its byte, INT8 as a sign and magnitude.
uint32_t QuasarPackL1Bits(uint8_t Format, QuasarPackParts p) {
  if (Format in {FP32, TF32, INT32}) { return (uint32_t(p.Sign) << 31) | (uint32_t(p.Exp) << 23) | p.Man; }
  if (Format == BF16) { return (p.Sign << 15) | (p.Exp << 7) | p.Man.Bits[22:16]; }
  if (Format == FP16) { return (p.Sign << 15) | (p.Exp.Bits[4:0] << 10) | p.Man.Bits[22:13]; }
  if (Format == INT16) { return p.Man.Bits[15:0]; }
  if (Format in {INT8, MXINT8}) { return (p.Sign << 7) | (Format == INT8 ? p.Man.Bits[19:13] : p.Man.Bits[22:16]); }
  if (Format == UINT8) { return p.Man.Bits[20:13]; }
  if (Format == MXINT4) { return (p.Sign << 3) | p.Man.Bits[22:20]; }
  if (Format == MXINT2) { return (p.Sign << 1) | p.Man.Bit[22]; }
  if (Format in {FP8_E5M2, MXFP8_E5M2}) { return (p.Sign << 7) | (p.Exp.Bits[4:0] << 2) | p.Man.Bits[22:21]; }
  if (Format in {FP8_E4M3, MXFP8_E4M3}) { return (p.Sign << 7) | (p.Exp.Bits[3:0] << 3) | p.Man.Bits[22:20]; }
  if (Format == MXFP6_E3M2) { return (p.Sign << 7) | (p.Exp.Bits[2:0] << 4) | p.Man.Bits[22:19]; }
  if (Format == MXFP6_E2M3) { return (p.Sign << 7) | (p.Exp.Bits[1:0] << 5) | p.Man.Bits[22:18]; }
  if (Format == MXFP4) { return (p.Sign << 3) | (p.Exp.Bits[1:0] << 1) | p.Man.Bit[22]; }
  return 0;
}
```

An INT32 datum packed to INT8 or UINT8 can first be shifted right (`Descale`), by an amount from a table of 64 bytes that both packers share, `INT_DESCALE_VALUES_SEC0_V` through `INT_DESCALE_VALUES_SEC15_V` (`Values` below: byte `k` is bits `8 * (k % 4)` through `8 * (k % 4) + 7` of `INT_DESCALE_VALUES_SEC<k / 4>_V`). `Enable` is `THCON_PACKER<p>_REG0_INT_DESCALE_ENABLE` and `Mode` is `THCON_PACKER<p>_REG0_INT_DESCALE_MODE`. The shift is the low five bits of a byte chosen by the datum's register row `Row` (as the [edge mask](EdgeMasking.md#quasar) takes it) and its column `Col`; in mode 1, by the row's tile (for a 16x16x4 tile, the row's face), from the buffer descriptor's tile shape (`TileY` and `TileZ`).

```c
uint5_t QuasarPackDescale(bool Enable, uint3_t Mode, uint8_t Values[64], uint8_t TileY, uint8_t TileZ, uint10_t Row,
                          uint4_t Col) {
  if (!Enable) { return 0; }
  uint32_t k = 0;
  if (Mode == 1) {
    uint32_t Shift = (TileZ == 4 || TileY == 16) ? 4 : TileY == 8 ? 3 : TileY == 4 ? 2 : TileY == 2 ? 1 : 0;
    k = Row.Bits(Shift, 6);
  } else if (Mode == 2) {
    k = Row & 63;
  } else if (Mode == 3) {
    k = (Row & 0x30) + Col;
  } else if (Mode >= 4) {
    k = Col;
  }
  return Values[k] & 0x1f;
}
```

Put together, with what the conversion reads of the packer's configuration (`QuasarPackSettings`): `QuasarPackBlockScales` gives a block's exponent and scale from its 32 datums' cells, `Hi` and `Lo`, and whether the edge mask selects each (`EdgeMasked`); an MX format writes the scale to the block's byte of the scale section. `QuasarPackDatumBits` then gives each datum's L1 bits, with its integer descale shift `Descale` and its [stochastic rounding](#stochastic-rounding) (`Stochastic`, `Count`).

```c
struct QuasarPackSettings {
  uint8_t InFormat;
  uint8_t OutFormat;
  uint2_t ReluMode;
  uint32_t ReluThreshold;
  bool ExpThresholdEn;
  uint8_t ExpThreshold;
  bool EdgeMaskMode;
  bool FP8OverflowEn;
  bool NegZeroInf;
  bool RoundToInf;
};

// One datum read from its cells, through the exponent threshold, ReLU and edge mask, as the converter takes it.
QuasarPackIn QuasarPackPrepare(QuasarPackSettings s, uint16_t Hi, uint16_t Lo, bool EdgeMasked) {
  QuasarPackValue v = QuasarPackRead(s.InFormat, Hi, Lo);
  v = QuasarPackOps(s.InFormat, s.ReluMode, s.ReluThreshold, s.ExpThresholdEn, s.ExpThreshold, s.EdgeMaskMode,
                    EdgeMasked, v);
  return QuasarPackFront(s.InFormat, s.OutFormat, v, s.EdgeMaskMode && EdgeMasked);
}

struct QuasarPackScales {
  uint8_t BlockExp;
  uint8_t Scale;
};

QuasarPackScales QuasarPackBlockScales(QuasarPackSettings s, uint16_t Hi[32], uint16_t Lo[32], bool EdgeMasked[32]) {
  uint8_t Exp[32];
  uint32_t NaN = 0;
  uint32_t Inf = 0;
  uint32_t ZeroOrFlushed = 0;
  for (unsigned k = 0; k < 32; ++k) {
    QuasarPackIn d = QuasarPackPrepare(s, Hi[k], Lo[k], EdgeMasked[k]);
    Exp[k] = d.Exp;
    NaN |= uint32_t(d.NaN) << k;
    Inf |= uint32_t(d.Inf) << k;
    ZeroOrFlushed |= uint32_t(d.Zero || QuasarPackFlushes(s.InFormat, s.OutFormat, d)) << k;
  }
  QuasarPackScales r;
  r.BlockExp = QuasarPackBlockExp(Exp, s.RoundToInf);
  r.Scale = QuasarPackScale(s.OutFormat, r.BlockExp, NaN, Inf, ZeroOrFlushed);
  return r;
}

// The L1 bits of a datum of the block, given the block's exponent and scale.
uint32_t QuasarPackDatumBits(QuasarPackSettings s, QuasarPackScales b, uint16_t Hi, uint16_t Lo, bool EdgeMasked,
                             uint5_t Descale, bool Stochastic, uint32_t Count) {
  QuasarPackIn d = QuasarPackPrepare(s, Hi, Lo, EdgeMasked);
  QuasarPackParts p = QuasarPackElement(s.InFormat, s.OutFormat, s.FP8OverflowEn, s.NegZeroInf, b.BlockExp, b.Scale,
                                        Descale, d, Stochastic, Count);
  return QuasarPackL1Bits(s.OutFormat, p);
}
```

### Stochastic rounding

With `THCON_PACKER0_REG0_STOCH_RND_EN` set, packer 0 rounds each datum stochastically (`Stochastic` true), against a `Count` from one of 64 generators, one per datum its converter takes at once. Each generator is a 32-bit LFSR that steps as the [Vector Unit's PRNG](../VectorUnit.md#prng) does on Quasar (`StepPRNG`). A pack reads `Dst` in requests of four rows (see [Packers](README.md#functional-model-of-a-pack-on-quasar)), and each request's four rows go to the converter together, the row on read port `q` to generators `32 * (q / 2) + 16 * (q % 2) + Col` for its columns `Col`: `q` is the register row's place in its aligned group of four, or for a strided read (`READ_MODE` bit 0, and [`PACR_UNTILIZE`](../PACR_UNTILIZE.md)) the place of its group of 16 rows in their aligned 64 (`QuasarPackRounder`). Every generator steps each time the converter takes a request, whether or not its row is one the pack writes, and a datum's `Count` is its generator's new state: request `k` of a pack (from 0) rounds with the state `k + 1` steps on from where the pack found it, and the pack steps every generator once per request at its end (`QuasarPackStepRounders`). With a 32-bit L1 format (`FP32`, `TF32`, `INT32`) the converter takes each request twice, columns 0 through 7 then 8 through 15, so request `k`'s columns 0 through 7 round with the state `2 * k + 1` steps on, columns 8 through 15 with `2 * k + 2`, and the pack steps every generator twice per request. The generators are 0 at reset. Writing `PRNG_SEED_Seed_Val` (see [the Vector Unit's PRNG](../VectorUnit.md#prng)) seeds generator `g` with the seed stepped `128 - g` times by `StepSeederPRNG`. A pack after the seed override has named one of them (`prng_id` from 192 to 255 with `override_en` set), before the next seeding, is `UnsupportedFunctionality`. Stochastic rounding is `NonContractualBehavior`; packer 1's (`THCON_PACKER1_REG0_STOCH_RND_EN`) is `UnsupportedFunctionality`.

```c
uint32_t QuasarPackRounders[64]; // Packer 0's generators

// The generator that column Col of register row Row takes, from a strided read or not
uint32_t QuasarPackRounder(uint32_t Row, bool Strided, uint32_t Col) {
  uint32_t q = Strided ? Row % 64 / 16 : Row % 4;
  return 32 * (q / 2) + 16 * (q % 2) + Col;
}

// A generator's state stepped n times
uint32_t QuasarPackRoundCount(uint32_t State, uint32_t n) {
  for (unsigned s = 0; s < n; ++s) {
    State = StepPRNG(State);
  }
  return State;
}

// Every generator stepped n times
void QuasarPackStepRounders(uint32_t n) {
  for (unsigned g = 0; g < 64; ++g) {
    QuasarPackRounders[g] = QuasarPackRoundCount(QuasarPackRounders[g], n);
  }
}
```
