# `SFPCAST` (Vectorized convert sign-magnitude integer to floating-point)

**Summary:** Performs lanewise conversion of 32-bit sign-magnitude integers to FP32. The conversion is exact for inputs <code>|x| ≤ 2<sup>24</sup></code>. Larger inputs can require rounding, which can either be stochastic or round to nearest with ties to even.

**Backend execution unit:** [Vector Unit (SFPU)](VectorUnit.md), simple sub-unit

On Wormhole, `Mod1` values above 1 are reserved, so it has neither of the two other operations. On Blackhole, `Mod1` values 2 and 3 select those two operations, each on a page of its own: [two's complement integer absolute value](SFPCAST_IntAbs.md) and [conversion between two's complement and sign-magnitude integers](SFPCAST_IntInt.md).

On Quasar, `Mod1` also selects conversions between sign-magnitude and two's complement integers, and from FP32 to sign-magnitude integers (rounding to nearest with ties to even or stochastically).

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
  if (Mod1 & 8) { // Reserved instruction modifier
    NonContractualBehavior();
    Mod1 &= 7; // Current silicon behavior (not architecturally guaranteed)
  }
} else if (TTArchitecture == Blackhole) {
  if (Mod1 > 3) { // Reserved instruction modifiers
    NonContractualBehavior();
    Mod1 &= 3; // Current silicon behavior (not architecturally guaranteed)
  }
  if (Mod1 > SFPCAST_MOD1_RND_STOCH) {
    // Is some other flavor of SFPCAST; see SFPCAST_IntAbs and SFPCAST_IntInt.
    return;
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
        if (Mod1 & SFPCAST_MOD1_RND_STOCH) {
          // Stochastic rounding using seven bits of PRNG.
          if ((Norm & 0xfe) > ((AdvancePRNG() >> 9) & 0xfe)) { d += 1; }
        } else {
          // Round to nearest, ties to even.
          if ((Norm & 0x80) && (Norm & 0x17f)) { d += 1; }
        }
      } else if (Mod1 == SFPCAST_MOD1_SM32_TO_INT32) { // Quasar
        d = Sign ? -Mag : Mag; // -0 becomes 0
      } else if (Mod1 == SFPCAST_MOD1_INT32_TO_SM32) { // Quasar
        d = c == 0x80000000u ? 0xffffffffu : Sign | (Sign ? -c : c); // -2^31 becomes -(2^31 - 1)
      } else if (Mod1 <= SFPCAST_MOD1_FP32_TO_SM32_STOCH) { // Quasar: FP32 to sign-magnitude integer
        uint32_t PRNGBits = 0;
        if (Mod1 == SFPCAST_MOD1_FP32_TO_SM32_STOCH) { PRNGBits = AdvancePRNG(); }
        uint32_t Exp = (c >> 23) & 0xff;
        if (Exp > 157) {
          Mag = 0x7fffffff; // Saturates, infinities and NaNs included
        } else if (Exp < 120) {
          Mag = 0;
        } else {
          // The magnitude as 31.8 fixed point, rounded to an integer.
          uint64_t Fix = ((uint64_t)(0x800000 | (c & 0x7fffff)) << (Exp - 120)) >> 22;
          bool RoundUp;
          if (Mod1 == SFPCAST_MOD1_FP32_TO_SM32_STOCH) {
            RoundUp = (Fix & 0xfe) > ((PRNGBits >> 9) & 0xfe);
          } else {
            RoundUp = (Fix & 0x80) && (Fix & 0x17f);
          }
          Mag = (uint32_t)(Fix >> 8) + RoundUp;
        }
        d = Sign | Mag; // The sign is kept, zero included.
      } else { // Quasar Mod1 6 or 7
        d = 0;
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
#define SFPCAST_MOD1_SM32_TO_INT32 2 // Quasar
#define SFPCAST_MOD1_INT32_TO_SM32 3 // Quasar
#define SFPCAST_MOD1_FP32_TO_SM32_RNE 4 // Quasar
#define SFPCAST_MOD1_FP32_TO_SM32_STOCH 5 // Quasar
```
