# `SFPSTOCHRND` (Vectorized reduce floating-point precision)

**Summary:** Operating lanewise, reduces mantissa precision of an FP32 value down from 23 bits to either 7 bits or 10 bits. The discarded mantissa bits are used for rounding, which can be:
* Stochastic rounding (†).
* Round to nearest with ties away from zero.
* Round to zero (†), on Blackhole only.

Various extreme floating-point values are also normalized away:
* Denormals become positive zero.
* Negative zero becomes positive zero.
* -NaN becomes negative infinity.
* +NaN becomes positive infinity.

This flavour of `SFPSTOCHRND` is intended to be used prior to an [`SFPSTORE`](SFPSTORE.md) instruction:
* `SFPSTORE` with `MOD0_FMT_BF16`: If the mantissa precision is reduced to 7 bits, a store with `MOD0_FMT_BF16` will be exact.
* `SFPSTORE` with `MOD0_FMT_FP16`: If the mantissa precision is reduced to either 7 or 10 bits, a store with `MOD0_FMT_FP16` will suffer no loss of mantissa precision (though there will be loss of exponent range: magnitudes below 2<sup>-14</sup> become zero, and magnitudes of 2<sup>17</sup> or more saturate to exponent 31 with an all-ones mantissa, as `SFPSTORE` describes).
* `SFPSTORE` with `MOD0_FMT_FP32`: If the mantissa precision is reduced to either 7 or 10 bits, a store with `MOD0_FMT_FP32` will be exact, and any subsequent conversion to TF32 will also be exact.

(†) Due to a hardware bug, stochastic rounding has a slight bias towards increasing the magnitude rather than being 50:50, and can even sometimes increase the magnitude of values which do not require rounding. On Blackhole, due to another hardware bug, rounding toward zero sometimes incorrectly rounds away from zero. The functional model faithfully describes all the buggy behaviors; the corrected logic would have `>` instead of `>=` when comparing `DiscardedBits` and `PRNGBits` (and thus also initialize `PRNGBits` with `0x3fffff` rather than `0x400000` for the `SFPSTOCHRND_RND_NEAREST` case).

> [!TIP]
> The round to zero mode is new in Blackhole, though a hardware bug means that it rounds away from zero, by one unit in the last place kept, whenever the discarded mantissa bits are all ones: `(x & 0x1fff) == 0x1fff` for `SFPSTOCHRND_MOD1_FP32_TO_FP16A`, `(x & 0xffff) == 0xffff` for `SFPSTOCHRND_MOD1_FP32_TO_FP16B`. The carry can reach the exponent, and ±`0x7f7fffff` becomes ±infinity. Software that needs exact round to zero can clear the two lowest bits of the input first, e.g. `SFPAND` with `SFPAND_MOD1_USE_VB` and an `LReg` holding `0xfffffffc` into a temporary: those bits are always discarded, so the result is otherwise unchanged and the discarded bits are never all ones.

**Backend execution unit:** [Vector Unit (SFPU)](VectorUnit.md), round sub-unit

## Syntax

```c
TT_SFP_STOCH_RND(/* u2 */ RoundingMode, 0, 9,
                 /* u4 */ VC, /* u4 */ VD, /* u3 */ Mod1)
```

> [!NOTE]
> `VB` is not used by this flavor of `SFPSTOCHRND`, but on Blackhole the automatic stalling logic treats it as an input, as it is for the [integer flavor](SFPSTOCHRND_IntInt.md) without `UseImm5`. If `VB` names an `LReg` that the previous instruction is still writing (e.g. the result of an [`SFPMAD`](../../../BlackholeA0/TensixTile/TensixCoprocessor/SFPMAD.md)), the instruction stalls for a cycle for no reason. Software should set `VB` to 9: the stalling logic never stalls on `LReg[8]` through `LReg[15]`, which no instruction writes late. Setting `VB` equal to `VC` also avoids the false stall, since the stall then coincides with the real dependency on `VC`, but 9 is the canonical choice. Wormhole does not stall on `LReg` dependencies (software spaces an [`SFPMAD`](SFPMAD.md) and a reader of its result itself), so on Wormhole the value of `VB` has no effect; 9 keeps one rule across chips.

## Encoding

![](../../../Diagrams/Out/Bits32_SFPSTOCHRND.svg)

On Wormhole, `RoundingMode` is a single bit (bit 21), so it is either `SFPSTOCHRND_RND_NEAREST` or `SFPSTOCHRND_RND_STOCH`. On Blackhole it is two bits wide, giving this encoding:

![](../../../Diagrams/Out/Bits32_SFPSTOCHRND_BH.svg)

## Functional model

```c
if (Mod1 != SFPSTOCHRND_MOD1_FP32_TO_FP16A
 && Mod1 != SFPSTOCHRND_MOD1_FP32_TO_FP16B) {
  // Is some other flavour of SFPSTOCHRND; see other pages for details.
  return;
}

lanewise {
  if (VD < 12 || LaneConfig.DISABLE_BACKDOOR_LOAD) {
    if (LaneEnabled) {
      uint32_t PRNGBits = AdvancePRNG() & 0x7fffff; // 23 bits
      switch (RoundingMode) {
      case SFPSTOCHRND_RND_NEAREST: PRNGBits = 0x400000; break;
      case SFPSTOCHRND_RND_ZERO:    PRNGBits = 0x7fffff; break; // Blackhole only
      }
      uint32_t x = LReg[VC].u32; // FP32.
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
#define SFPSTOCHRND_RND_ZERO 2  // Blackhole only
```
