# `SFPLUTFP32` (Vectorized evaluate piecewise linear floating-point function)

**Summary:** Operating lanewise, performs one of the FP32 multiply then add variants from one of the following tables. After the computation, the sign bit of the result can optionally be replaced with the original sign bit of `LReg[3]`.

On Quasar, the tables read [`LutCoefficients[Lane][0]`](VectorUnit.md#lut-coefficients), `LutCoefficients[Lane][1]` and `LReg[11]` in place of `LReg[0]`, `LReg[1]` and `LReg[2]`, and `LReg[12]`, `LReg[13]` and `LReg[14]` in place of `LReg[4]`, `LReg[5]` and `LReg[6]`.

### `SFPLUTFP32_MOD1_FP32_3ENTRY_TABLE`

|Input Range|Computation|
|---|---|
|0.0 ≤ `Abs(LReg[3])` < 1.0|`VD = LReg[0] * Abs(LReg[3]) + LReg[4]`|
|1.0 ≤ `Abs(LReg[3])` < 2.0|`VD = LReg[1] * Abs(LReg[3]) + LReg[5]`|
|2.0 ≤ `Abs(LReg[3])`      |`VD = LReg[2] * Abs(LReg[3]) + LReg[6]`|

### `SFPLUTFP32_MOD1_FP16_3ENTRY_TABLE`

Due to a hardware bug, this mode writes to `LReg[LReg[7] & 15]` rather than to `LReg[VD]`. To work around this, software should ensure that the low four bits of `LReg[7]` contains the four bits which would appear as `VD`.

|Input Range|Computation|
|---|---|
|0.0 ≤ `Abs(LReg[3])` < 1.0|`LReg[LReg[7] & 15] = Lut16ToFp32(LReg[0] >> 16) * Abs(LReg[3]) + Lut16ToFp32(LReg[0])`|
|1.0 ≤ `Abs(LReg[3])` < 2.0|`LReg[LReg[7] & 15] = Lut16ToFp32(LReg[1] >> 16) * Abs(LReg[3]) + Lut16ToFp32(LReg[1])`|
|2.0 ≤ `Abs(LReg[3])`      |`LReg[LReg[7] & 15] = Lut16ToFp32(LReg[2] >> 16) * Abs(LReg[3]) + Lut16ToFp32(LReg[2])`|

### `SFPLUTFP32_MOD1_FP16_6ENTRY_TABLE1`

|Input Range|Computation|
|---|---|
|0.0 ≤ `Abs(LReg[3])` < 0.5|`VD = Lut16ToFp32(LReg[0]      ) * Abs(LReg[3]) + Lut16ToFp32(LReg[4]      )`|
|0.5 ≤ `Abs(LReg[3])` < 1.0|`VD = Lut16ToFp32(LReg[0] >> 16) * Abs(LReg[3]) + Lut16ToFp32(LReg[4] >> 16)`|
|1.0 ≤ `Abs(LReg[3])` < 1.5|`VD = Lut16ToFp32(LReg[1]      ) * Abs(LReg[3]) + Lut16ToFp32(LReg[5]      )`|
|1.5 ≤ `Abs(LReg[3])` < 2.0|`VD = Lut16ToFp32(LReg[1] >> 16) * Abs(LReg[3]) + Lut16ToFp32(LReg[5] >> 16)`|
|2.0 ≤ `Abs(LReg[3])` < 3.0|`VD = Lut16ToFp32(LReg[2]      ) * Abs(LReg[3]) + Lut16ToFp32(LReg[6]      )`|
|3.0 ≤ `Abs(LReg[3])`      |`VD = Lut16ToFp32(LReg[2] >> 16) * Abs(LReg[3]) + Lut16ToFp32(LReg[6] >> 16)`|

### `SFPLUTFP32_MOD1_FP16_6ENTRY_TABLE2`

This is almost identical to `SFPLUTFP32_MOD1_FP16_6ENTRY_TABLE1`, except that the final non-linear split happens at `4.0` rather than `3.0`.

|Input Range|Computation|
|---|---|
|0.0 ≤ `Abs(LReg[3])` < 0.5|`VD = Lut16ToFp32(LReg[0]      ) * Abs(LReg[3]) + Lut16ToFp32(LReg[4]      )`|
|0.5 ≤ `Abs(LReg[3])` < 1.0|`VD = Lut16ToFp32(LReg[0] >> 16) * Abs(LReg[3]) + Lut16ToFp32(LReg[4] >> 16)`|
|1.0 ≤ `Abs(LReg[3])` < 1.5|`VD = Lut16ToFp32(LReg[1]      ) * Abs(LReg[3]) + Lut16ToFp32(LReg[5]      )`|
|1.5 ≤ `Abs(LReg[3])` < 2.0|`VD = Lut16ToFp32(LReg[1] >> 16) * Abs(LReg[3]) + Lut16ToFp32(LReg[5] >> 16)`|
|2.0 ≤ `Abs(LReg[3])` < 4.0|`VD = Lut16ToFp32(LReg[2]      ) * Abs(LReg[3]) + Lut16ToFp32(LReg[6]      )`|
|4.0 ≤ `Abs(LReg[3])`      |`VD = Lut16ToFp32(LReg[2] >> 16) * Abs(LReg[3]) + Lut16ToFp32(LReg[6] >> 16)`|

On Wormhole and Blackhole, only `SFPLUTFP32_MOD1_FP16_6ENTRY_TABLE1`, with or without `SFPLUTFP32_MOD1_SGN_RETAIN` (so `Mod1` equal to 2 or 6), with `VD` below 8, is supported. Any other `Mod1` or `VD` is `NonContractualBehavior`; it has no known usage.

**Backend execution unit:** [Vector Unit (SFPU)](VectorUnit.md), MAD sub-unit

This document also describes Quasar.

## Syntax

```c
TT_SFPLUTFP32(/* u4 */ VD, /* u4 */ Mod1)
```

On Blackhole, there is no syntax to specify `/* u4 */ Mod1Mirror`; if a non-zero value is desired for this field (see [instruction scheduling](#instruction-scheduling)), the raw encoding must be used.

## Encoding

![](../../../Diagrams/Out/Bits32_SFPLUTFP32.svg)

On Blackhole, bits 19:16 hold `Mod1Mirror`, giving this encoding:

![](../../../Diagrams/Out/Bits32_SFPLUTFP32_BH.svg)

## Functional model

```c
if (TTArchitecture != Quasar &&
    ((Mod1 != SFPLUTFP32_MOD1_FP16_6ENTRY_TABLE1 &&
      Mod1 != (SFPLUTFP32_MOD1_FP16_6ENTRY_TABLE1 | SFPLUTFP32_MOD1_SGN_RETAIN)) || VD >= 8)) {
  NonContractualBehavior(); // No known usage
}
if (TTArchitecture == Quasar) {
  if ((Mod1 & SFPLUTFP32_MOD1_FP16_3ENTRY_TABLE) == SFPLUTFP32_MOD1_INDIRECT_VD) {
    UnsupportedFunctionality(); // Mod1 equal to 8, 9, 12 or 13
  }
  if ((Mod1 & 1) && (Mod1 & SFPLUTFP32_MOD1_FP16_3ENTRY_TABLE) != SFPLUTFP32_MOD1_FP16_6ENTRY_TABLE1) {
    // Only the six-entry tables read Mod1 bit 0
    NonContractualBehavior();
  }
}
lanewise {
  if (VD < 12 || LaneConfig[Lane].DISABLE_BACKDOOR_LOAD) {
    if (LaneEnabled) {
      uint32_t l3 = LReg[3].u32;
      uint32_t b = l3 & 0x7fffffff; // absolute value
      uint32_t a, c;
      uint32_t i = b < 0x3f800000 ? 0  // b < 1.0f
                 : b < 0x40000000 ? 1  // b < 2.0f
                 :                  2;
      uint32_t ka, kc; // The coefficient words of entry i
      if (TTArchitecture == Quasar) {
        if (i < 2) {
          ka = LutCoefficients[Lane][i];
        } else {
          ka = LReg[11].u32;
        }
        kc = LReg[12 + i].u32;
      } else {
        ka = LReg[0 + i].u32;
        kc = LReg[4 + i].u32;
      }
      if (Mod1 & SFPLUTFP32_MOD1_FP16_6ENTRY_TABLE1) {
        if ((Mod1 & SFPLUTFP32_MOD1_FP16_3ENTRY_TABLE) == SFPLUTFP32_MOD1_FP16_3ENTRY_TABLE) {
          a = Lut16ToFp32((ka >> 16) & 0xffff);
          c = Lut16ToFp32( ka        & 0xffff);
        } else {
          uint32_t cut = ((Mod1 & SFPLUTFP32_MOD1_FP16_6ENTRY_TABLE2) == SFPLUTFP32_MOD1_FP16_6ENTRY_TABLE2)
                       ? 0x40800000  // 4.0f
                       : 0x40400000; // 3.0f
          uint32_t j = b < 0x3f000000 ?  0 // b < 0.5f
                     : b < 0x3f800000 ? 16 // b < 1.0f
                     : b < 0x3fc00000 ?  0 // b < 1.5f
                     : b < 0x40000000 ? 16 // b < 2.0f
                     : b < cut        ?  0
                     :                  16;
          a = Lut16ToFp32((ka >> j) & 0xffff);
          c = Lut16ToFp32((kc >> j) & 0xffff);
        }
      } else {
        a = ka;
        c = kc;
      }
      uint32_t d = TTArchitecture == Wormhole ? fma_model_wh(a, b, c) : fma_model_bh(a, b, c); // compute a * b + c
      if (TTArchitecture == Quasar && ProductOverflowMeetsOppositeInfinity(a, b, c)) { // See SFPMAD
        d = 0x7fc00000;
      }
      if (Mod1 & SFPLUTFP32_MOD1_SGN_RETAIN) {
        d = (d & 0x7FFFFFFF) | (l3 & 0x80000000); // copy sign bit from l3
      }
      unsigned vd;
      if ((Mod1 & SFPLUTFP32_MOD1_INDIRECT_VD) && VD != 16) {
        vd = LReg[7].u32 & 15;
      } else {
        vd = VD;
      }
      if (vd < 8 || vd == 16) {
        LReg[vd].u32 = d;
      }
    }
  }
}
```

Supporting definitions:
```c
#define SFPLUTFP32_MOD1_FP32_3ENTRY_TABLE  0
#define SFPLUTFP32_MOD1_FP16_3ENTRY_TABLE 10 // Overlaps with SFPLUTFP32_MOD1_INDIRECT_VD!
#define SFPLUTFP32_MOD1_FP16_6ENTRY_TABLE1 2
#define SFPLUTFP32_MOD1_FP16_6ENTRY_TABLE2 3

#define SFPLUTFP32_MOD1_SGN_RETAIN 4

#define SFPLUTFP32_MOD1_INDIRECT_VD 8 // Overlaps with SFPLUTFP32_MOD1_FP16_3ENTRY_TABLE!

uint32_t Lut16ToFp32(uint16_t x) {
  uint32_t Sign = x >> 15;
  uint32_t Exp  = (x >> 10) & 0x1f;
  uint32_t Man  = x & 0x3ff;
  return (Sign << 31) | ((Exp == 0x1f ? 0 : 112 + Exp) << 23) | (Man << 13);
}
```

Note that `Lut16ToFp32` interprets some bit patterns in a way which matches IEEE754 FP16, but others are interpreted differently:

<table><thead><tr><th>Sign</th><th>Exp&nbsp;(5b)</th><th>Mant&nbsp;(10b)</th><th>IEEE 754 FP16</th><th><code>SFPLUTFP32</code>'s <code>Lut16ToFp32</code></th></tr></thead>
<tr><td>0</td><td>31</td><td>Non-zero</td><td>+NaN</td><td>+0</td></tr>
<tr><td>0</td><td>31</td><td>0</td><td>+Infinity</td><td>+0</td></tr>
<tr><td>0</td><td>1 - 30</td><td>Any</td><td colspan="2">(1 + Mant/2<sup>10</sup>) * 2<sup>Exp-15</sup></td></tr>
<tr><td>0</td><td>0</td><td>Non-zero</td><td>(0 + Mant/2<sup>10</sup>) * 2<sup>-14</sup></td><td>(1 + Mant/2<sup>10</sup>) * 2<sup>Exp-15</sup></td></tr>
<tr><td>0</td><td>0</td><td>0</td><td>+0</td><td>(1 + Mant/2<sup>10</sup>) * 2<sup>Exp-15</sup></td></tr>
<tr><td>1</td><td>0</td><td>0</td><td>-0</td><td>-(1 + Mant/2<sup>10</sup>) * 2<sup>Exp-15</sup></td></tr>
<tr><td>1</td><td>0</td><td>Non-zero</td><td>-(0 + Mant/2<sup>10</sup>) * 2<sup>-14</sup></td><td>-(1 + Mant/2<sup>10</sup>) * 2<sup>Exp-15</sup></td></tr>
<tr><td>1</td><td>1 - 30</td><td>Any</td><td colspan="2">-(1 + Mant/2<sup>10</sup>) * 2<sup>Exp-15</sup></td></tr>
<tr><td>1</td><td>31</td><td>0</td><td>-Infinity</td><td>-0</td></tr>
<tr><td>1</td><td>31</td><td>Non-zero</td><td>-NaN</td><td>-0</td></tr></table>

## IEEE754 conformance / divergence

As per [`SFPMAD`](SFPMAD.md#ieee754-conformance--divergence).

## Instruction scheduling

On Wormhole, if `SFPLUTFP32` is used, software must ensure that on the next cycle, the Vector Unit (SFPU) does not execute an instruction which reads from any location written to by the `SFPLUTFP32`. An [`SFPNOP`](SFPNOP.md) instruction can be inserted to ensure this.

On Blackhole, as per [`SFPMAD`](SFPMAD.md#instruction-scheduling).

On Blackhole, for the purpose of computing the result, the `Mod1` field from the instruction encoding is used. However, for the purpose of automatic instruction scheduling, the `Mod1Mirror` field from the instruction encoding is used, and furthermore only the `SFPLUTFP32_MOD1_INDIRECT_VD` bit therein is used. The implications for the automatic stalling logic are:
* When `SFPLUTFP32_MOD1_INDIRECT_VD` is set in `Mod1Mirror`: the stalling logic conservatively assumes that `SFPLUTFP32` reads from every `LReg` and writes to every `LReg`.
* When `SFPLUTFP32_MOD1_INDIRECT_VD` is clear in `Mod1Mirror`: the stalling logic assumes that `SFPLUTFP32` reads from every `LReg` other than `LReg[7]`, and writes to `VD`.

> [!CAUTION]
> On Blackhole, if `SFPLUTFP32_MOD1_INDIRECT_VD` is set in `Mod1` (as it is in `SFPLUTFP32_MOD1_FP16_3ENTRY_TABLE`) but clear in `Mod1Mirror`, the stalling logic misses two things:
> * The read of `LReg[7]`: if the previous instruction was a two-cycle instruction (e.g. `SFPMAD`) writing `LReg[7]`, then `SFPLUTFP32` uses the old value of `LReg[7] & 15` as its destination, so the `LReg`s that the old and the new `LReg[7] & 15` name are `UnpredictableValue`.
> * The write to `LReg[LReg[7] & 15]`, unless `LReg[7] & 15` equals `VD`: an instruction issued right after `SFPLUTFP32` which reads that `LReg` gets its old value, so what that instruction computes from it is `UnpredictableValue`.
>
> Software should either set `SFPLUTFP32_MOD1_INDIRECT_VD` in `Mod1Mirror` whenever it's set in `Mod1`, or ensure a gap of at least one cycle on both sides of the `SFPLUTFP32`. An [`SFPNOP`](SFPNOP.md) instruction can be inserted to ensure this. The `SFPLUTFP32_MOD1_FP16_3ENTRY_TABLE` workaround above (`LReg[7] & 15` equal to `VD`, written by an instruction that isn't two-cycle) avoids both.

On Blackhole, when using `SFPLUTFP32_MOD1_FP16_3ENTRY_TABLE`, the stalling logic is conservative: it assumes that `LReg[4]`, `LReg[5]`, and `LReg[6]` are read, even though `SFPLUTFP32_MOD1_FP16_3ENTRY_TABLE` doesn't depend on any of these. This can have negative effects on performance. Software can work around this by entirely disabling the automatic stalling logic, with the tradeoff that software then becomes responsible for correct instruction scheduling.
