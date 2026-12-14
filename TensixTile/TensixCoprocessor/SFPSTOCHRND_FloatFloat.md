# `SFPSTOCHRND` (Vectorized reduce floating-point precision)

**Summary:** Operating lanewise, reduces mantissa precision of an FP32 value down from 23 bits to either 7 bits or 10 bits. The discarded mantissa bits are used for rounding, which can be:
* Stochastic rounding (†).
* Round to nearest with ties away from zero.
* Round to zero (†), on Blackhole and Quasar only.

Various extreme floating-point values are also normalized away:
* Denormals become positive zero.
* Negative zero becomes positive zero.
* -NaN becomes negative infinity.
* +NaN becomes positive infinity.

This flavour of `SFPSTOCHRND` is intended to be used prior to an [`SFPSTORE`](../../WormholeB0/TensixTile/TensixCoprocessor/SFPSTORE.md) instruction:
* `SFPSTORE` with `MOD0_FMT_BF16`: If the mantissa precision is reduced to 7 bits, a store with `MOD0_FMT_BF16` will be exact.
* `SFPSTORE` with `MOD0_FMT_FP16`: If the mantissa precision is reduced to either 7 or 10 bits, a store with `MOD0_FMT_FP16` will suffer no loss of mantissa precision (though there will be loss of exponent range: magnitudes below 2<sup>-14</sup> become zero, and magnitudes of 2<sup>17</sup> or more saturate to exponent 31 with an all-ones mantissa, as `SFPSTORE` describes).
* `SFPSTORE` with `MOD0_FMT_FP32`: If the mantissa precision is reduced to either 7 or 10 bits, a store with `MOD0_FMT_FP32` will be exact, and any subsequent conversion to TF32 will also be exact.

(†) Due to a hardware bug, stochastic rounding has a slight bias towards increasing the magnitude rather than being 50:50, and can even sometimes increase the magnitude of values which do not require rounding. On Blackhole, due to another hardware bug, rounding toward zero sometimes incorrectly rounds away from zero. The functional model faithfully describes all the buggy behaviors; the corrected logic would have `>` instead of `>=` when comparing `DiscardedBits` and `PRNGBits` (and thus also initialize `PRNGBits` with `0x3fffff` rather than `0x400000` for the `SFPSTOCHRND_RND_NEAREST` case).

> [!TIP]
> The round to zero mode is new in Blackhole, though a hardware bug means that it rounds away from zero, by one unit in the last place kept, whenever the discarded mantissa bits are all ones: `(x & 0x1fff) == 0x1fff` for `SFPSTOCHRND_MOD1_FP32_TO_FP16A`, `(x & 0xffff) == 0xffff` for `SFPSTOCHRND_MOD1_FP32_TO_FP16B`. The carry can reach the exponent, and ±`0x7f7fffff` becomes ±infinity. Software that needs exact round to zero can clear the two lowest bits of the input first, e.g. `SFPAND` with `SFPAND_MOD1_USE_VB` and an `LReg` holding `0xfffffffc` into a temporary: those bits are always discarded, so the result is otherwise unchanged and the discarded bits are never all ones.

> [!TIP]
> Quasar has none of these bugs: round to nearest has ties to even, round to zero is exact, and stochastic rounding rounds up only when the discarded bits exceed the PRNG's, so a value that needs no rounding is never changed. A `RoundingMode` of 3 rounds stochastically there (`NonContractualBehavior`). Quasar also handles the extreme values differently: a denormal or zero becomes a zero of its own sign (or the smallest normal number, if rounding carries into the hidden bit), and NaN becomes a NaN of its own sign with only the top mantissa bit set.

**Backend execution unit:** [Vector Unit (SFPU)](VectorUnit.md), round sub-unit

This document also describes Quasar.

## Syntax

```c
TT_SFP_STOCH_RND(/* u2 */ RoundingMode, 0, 9,
                 /* u4 */ VC, /* u4 */ VD, /* u3 */ Mod1)
```

> [!NOTE]
> `VB` is not used by this flavor of `SFPSTOCHRND`, but on Blackhole the automatic stalling logic treats it as an input, as it is for the [integer flavor](SFPSTOCHRND_IntInt.md) without `UseImm5`. If `VB` names an `LReg` that the previous instruction is still writing (e.g. the result of an [`SFPMAD`](SFPMAD.md)), the instruction stalls for a cycle for no reason. Software should set `VB` to 9: the stalling logic never stalls on `LReg[8]` through `LReg[15]`, which no instruction writes late. Setting `VB` equal to `VC` also avoids the false stall, since the stall then coincides with the real dependency on `VC`, but 9 is the canonical choice. Wormhole does not stall on `LReg` dependencies (software spaces an [`SFPMAD`](SFPMAD.md) and a reader of its result itself), so on Wormhole the value of `VB` has no effect; 9 keeps one rule across chips.

## Encoding

![](../../Diagrams/Out/Bits32_SFPSTOCHRND.svg)

On Wormhole, `RoundingMode` is a single bit (bit 21), so it is either `SFPSTOCHRND_RND_NEAREST` or `SFPSTOCHRND_RND_STOCH`. On Blackhole and Quasar it is two bits wide, giving this encoding:

![](../../Diagrams/Out/Bits32_SFPSTOCHRND_BH.svg)

On Quasar, bit 23 is reserved: setting it is `NonContractualBehavior`, and nothing reads it.

## Functional model

```c
if (Mod1 != SFPSTOCHRND_MOD1_FP32_TO_FP16A
 && Mod1 != SFPSTOCHRND_MOD1_FP32_TO_FP16B) {
  // Is some other flavour of SFPSTOCHRND; see other pages for details.
  return;
}
if (TTArchitecture == Quasar && RoundingMode == 3) {
  NonContractualBehavior(); // Rounds as SFPSTOCHRND_RND_STOCH does
}

lanewise {
  if (VD < 12 || LaneConfig.DISABLE_BACKDOOR_LOAD) {
    if (LaneEnabled) {
      uint32_t PRNGBits = AdvancePRNG() & 0x7fffff; // 23 bits
      uint32_t x = LReg[VC].u32; // FP32.
      if (TTArchitecture == Quasar) {
        uint32_t Sign = x & 0x80000000u;
        uint32_t Exp = (x >> 23) & 0xff;
        uint32_t Man = x & 0x7fffff;
        if (Exp == 255) {
          // Infinity stays infinity; NaN becomes a NaN with only the top mantissa bit set. Both keep their sign.
          x = Sign | 0x7f800000u;
          if (Man != 0) x |= 0x400000;
        } else {
          // Keep 10 (FP16A) or 7 (FP16B) bits of mantissa precision; a denormal or zero has no hidden bit.
          uint32_t Discard = Mod1 == SFPSTOCHRND_MOD1_FP32_TO_FP16A ? 13 : 16;
          uint32_t Mag = Man;
          if (Exp != 0) Mag |= 0x800000;
          uint32_t DiscardedBits = Mag & ((1u << Discard) - 1);
          uint32_t Half = 1u << (Discard - 1);
          bool RoundUp;
          if (RoundingMode & 1) { // Stochastic (3 behaves as SFPSTOCHRND_RND_STOCH)
            RoundUp = DiscardedBits > (PRNGBits >> (23 - Discard));
          } else if (RoundingMode == SFPSTOCHRND_RND_ZERO) {
            RoundUp = false;
          } else { // To nearest, ties to even
            RoundUp = DiscardedBits > Half || (DiscardedBits == Half && ((Mag >> Discard) & 1));
          }
          uint32_t Kept = ((Exp << 24) | Mag) - DiscardedBits;
          if (RoundUp) Kept += 1u << Discard;
          if (Exp == 0) {
            // Zero of the same sign, or the smallest normal number if rounding carried into the hidden bit.
            x = Sign | (Kept & 0x800000);
          } else if ((Kept >> 24) == 255) {
            x = Sign | 0x7f800000u; // Rounding carried into an exponent of 255: infinity.
          } else {
            x = Sign | ((Kept >> 24) << 23) | (Kept & 0x7fffff);
          }
        }
      } else {
        switch (RoundingMode) {
        case SFPSTOCHRND_RND_NEAREST: PRNGBits = 0x400000; break;
        case SFPSTOCHRND_RND_ZERO:    PRNGBits = 0x7fffff; break; // Blackhole
        }
        uint32_t Exp = (x >> 23) & 0xff;
        if (Exp == 0) {
          // Denormal or zero? Becomes zero.
          x = 0;
        } else if (Exp == 255) {
          // +Infinity or +NaN? Becomes +Infinity.
          // -Infinity or -NaN? Becomes -Infinity.
          x &= 0xff800000u;
        } else if (Mod1 == SFPSTOCHRND_MOD1_FP32_TO_FP16A) {
          // Keep 10 bits of mantissa precision, discard 13 bits (use them for rounding).
          uint32_t DiscardedBits = x & 0x1fff;
          x -= DiscardedBits;
          if (DiscardedBits >= (PRNGBits >> 10)) x += 0x2000;
        } else /* Mod1 == SFPSTOCHRND_MOD1_FP32_TO_FP16B */ {
          // Keep 7 bits of mantissa precision, discard 16 bits (use them for rounding).
          uint32_t DiscardedBits = x & 0xffff;
          x -= DiscardedBits;
          if (DiscardedBits >= (PRNGBits >> 7)) x += 0x10000;
        }
      }
      if (VD < 8 || VD == 16) {
        LReg[VD].u32 = x; // FP32.
      }
    }
  }
}
```

Supporting definitions:
```c
#define SFPSTOCHRND_MOD1_FP32_TO_FP16A  0
#define SFPSTOCHRND_MOD1_FP32_TO_FP16B  1

#define SFPSTOCHRND_RND_NEAREST 0
#define SFPSTOCHRND_RND_STOCH 1
#define SFPSTOCHRND_RND_ZERO 2  // Blackhole and Quasar only
```
