# `SFPCAST` (Vectorized convert between integer and floating-point formats)

**Summary:** Performs a lanewise conversion of 32-bit values, selected by `Mod1`:

|`Mod1`|Wormhole|Blackhole|Quasar|
|---|---|---|---|
|0|Sign-magnitude integer to FP32, round to nearest with ties to even|As Wormhole|As Wormhole|
|1 (`SFPCAST_MOD1_RND_STOCH`)|Sign-magnitude integer to FP32, stochastic rounding|As Wormhole|As Wormhole|
|2|Reserved|Two's complement integer absolute value (†)|Sign-magnitude integer to two's complement integer|
|3|Reserved|Between two's complement and sign-magnitude integers, either direction (‡)|Two's complement integer to sign-magnitude integer|
|4|Reserved|Reserved|FP32 to sign-magnitude integer, round to nearest with ties to even after truncation to 8 fraction bits|
|5|Reserved|Reserved|FP32 to sign-magnitude integer, stochastic rounding|
|6, 7|Reserved|Reserved|`UnsupportedFunctionality`|

Values of `Mod1` above 7 are reserved; on Quasar, 14 and 15 are `UnsupportedFunctionality`, as 6 and 7 are. Conversion from a sign-magnitude integer to FP32 is exact for inputs <code>|x| ≤ 2<sup>24</sup></code>; larger inputs can require rounding. On Quasar, `Mod1` 4 drops the bits below 2<sup>-8</sup> before it rounds, so for example `0x3F000001` (just above 0.5) gives 0, and `0x40200001` (just above 2.5) gives 2.

(†) Two's complement absolute value, except that <code>-2<sup>31</sup></code> is left unchanged. This encoding was intended to do something else, but due to a hardware bug, it ends up computing the absolute value. It is documented merely so that all encodings of `SFPCAST` have defined behavior; software is strongly encouraged to use [`SFPABS`](SFPABS.md) instead.

(‡) The two conversions have identical implementations, so software does not indicate which one it wants. Each format has one value not representable in the other, and the conversion maps these values to each other:

|Input [`LReg` data type](LReg.md#data-types)|→|Output [`LReg` data type](LReg.md#data-types)|Notes|
|---|---|---|---|
|Sign-magnitude integer|→|Two's complement integer|`-0` becomes <code>-2<sup>31</sup></code>|
|Two's complement integer|→|Sign-magnitude integer|<code>-2<sup>31</sup></code> becomes `-0`|

To avoid surprises, software is encouraged to avoid input values which are not representable in the output format.

**Backend execution unit:** [Vector Unit (SFPU)](VectorUnit.md), simple sub-unit

## Syntax

```c
TT_SFPCAST(/* u4 */ VC, /* u4 */ VD, /* u4 */ Mod1)
```

## Encoding

![](../../Diagrams/Out/Bits32_SFPCAST.svg)

## Functional model

```c
if (TTArchitecture == Quasar) {
  if ((Mod1 & 6) == 6) { // Mod1 6, 7, 14 or 15
    UnsupportedFunctionality();
  }
  if (Mod1.Bit[3]) { // Reserved instruction modifier
    NonContractualBehavior();
    Mod1 &= 7; // Current silicon behavior (not architecturally guaranteed)
  }
} else if (TTArchitecture == Blackhole) {
  if (Mod1 > 3) { // Reserved instruction modifiers
    NonContractualBehavior();
    Mod1 &= 3; // Current silicon behavior (not architecturally guaranteed)
  }
} else if (Mod1 > 1) { // Reserved instruction modifiers
  NonContractualBehavior();
  Mod1 &= 1; // Current silicon behavior (not architecturally guaranteed)
}
lanewise {
  if (VD < 12 || LaneConfig.DISABLE_BACKDOOR_LOAD) {
    if (LaneEnabled) {
      uint32_t c = LReg[VC].u32;
      uint32_t Sign = c & 0x80000000u;
      uint32_t Mag  = c & 0x7fffffffu;
      uint32_t d;
      if (Mod1 <= SFPCAST_MOD1_RND_STOCH) {
        // Sign-magnitude integer to FP32.
        uint32_t LZ = Mag ? std::countl_zero(Mag) : 157;
        uint32_t Norm = Mag << (LZ & 31);
        d = Sign + ((157 - LZ) << 23) + (Norm >> 8); // FP32.
        if ((Mod1 & SFPCAST_MOD1_RND_STOCH) != 0) {
          // Stochastic rounding using seven bits of PRNG.
          if ((Norm & 0xfe) > ((AdvancePRNG() >> 9) & 0xfe)) { d += 1; }
        } else {
          // Round to nearest, ties to even.
          if (Norm.Bit[7] && (Norm & 0x17f) != 0) { d += 1; }
        }
      } else if (TTArchitecture == Blackhole) {
        if (Mod1 == SFPCAST_MOD1_INT32_ABS) {
          d = Sign ? -c : c; // -2^31 remains -2^31
        } else { // SFPCAST_MOD1_INT32_SM32
          d = Sign | (Sign ? -c : c);
        }
      } else if (Mod1 == SFPCAST_MOD1_SM32_TO_INT32) { // Quasar
        d = Sign ? -Mag : Mag; // -0 becomes 0
      } else if (Mod1 == SFPCAST_MOD1_INT32_TO_SM32) { // Quasar
        d = c == 0x80000000u ? 0xffffffffu : Sign | (Sign ? -c : c); // -2^31 becomes -(2^31 - 1)
      } else { // Quasar: FP32 to sign-magnitude integer
        uint32_t PRNGBits = 0;
        if (Mod1 == SFPCAST_MOD1_FP32_TO_SM32_STOCH) { PRNGBits = AdvancePRNG(); }
        uint32_t Exp = c.Bits[30:23];
        if (Exp > 157) {
          Mag = 0x7fffffff; // Saturates, infinities and NaNs included
        } else if (Exp < 120) {
          Mag = 0;
        } else {
          // The magnitude truncated to 31.8 fixed point (the bits below 2^-8 dropped), then rounded to an integer.
          uint64_t Fix = (uint64_t(0x800000 | c.Bits[22:0]) << (Exp - 120)) >> 22;
          bool RoundUp;
          if (Mod1 == SFPCAST_MOD1_FP32_TO_SM32_STOCH) {
            RoundUp = (Fix & 0xfe) > ((PRNGBits >> 9) & 0xfe);
          } else {
            RoundUp = Fix.Bit[7] && (Fix & 0x17f) != 0;
          }
          Mag = uint32_t(Fix >> 8) + RoundUp;
        }
        d = Sign | Mag; // The sign is kept, zero included.
      }
      if (VD < 8 || VD == 16) {
        LReg[VD].u32 = d;
      }
    }
  }
}
```

Supporting definitions:
```c
#define SFPCAST_MOD1_RND_STOCH 1
#define SFPCAST_MOD1_INT32_ABS 2 // Blackhole
#define SFPCAST_MOD1_INT32_SM32 3 // Blackhole
#define SFPCAST_MOD1_SM32_TO_INT32 2 // Quasar
#define SFPCAST_MOD1_INT32_TO_SM32 3 // Quasar
#define SFPCAST_MOD1_FP32_TO_SM32_RNE 4 // Quasar
#define SFPCAST_MOD1_FP32_TO_SM32_STOCH 5 // Quasar
```
