# `SFPSTOCHRND` (Vectorized reduce range of sign-magnitude integer)

**Summary:** Operating lanewise, starts with a 32-bit sign-magnitude integer, shifts the magnitude right by some number of bits (the discarded bits are used for rounding, which can be stochastic or round to nearest with ties away from zero, or on Blackhole round to zero †), then either clamps to the range -127 through +127 or takes the absolute value and then clamps to the range 0 through 255. The result remains a 32-bit sign-magnitude integer, though if the absolute value was taken, the result can be interpreted as any kind of integer.

This flavour of `SFPSTOCHRND` is intended to be used prior to an [`SFPSTORE`](SFPSTORE.md) instruction with `MOD0_FMT_INT8`.

(†) Due to a hardware bug, stochastic rounding has a slight bias towards increasing the magnitude rather than being 50:50, and can even sometimes increase the magnitude of values which do not require rounding. On Blackhole, the same bug also means that round to zero does not always round to zero. The functional model faithfully describes the buggy behavior; the corrected logic would have `> PRNGBits` instead of `>= PRNGBits`.

> [!TIP]
> The round to zero mode is new in Blackhole, though a hardware bug causes it to sometimes be incorrect when the descaling involves a shift right by more than 22 bits.

**Backend execution unit:** [Vector Unit (SFPU)](VectorUnit.md), round sub-unit

## Syntax

```c
TT_SFP_STOCH_RND(/* u2 */ RoundingMode,
                 /* u5 */ Imm5,
                 /* u4 */ VB,
                 /* u4 */ VC,
                 /* u4 */ VD,
               ((/* bool */ UseImm5) << 3) +
                 /* u3 */ Mod1)
```

> [!NOTE]
> When `UseImm5` is `true`, `VB` is not used, and software should set it to 9, as for the [floating-point flavors](SFPSTOCHRND_FloatFloat.md). No false stall arises in this flavor either way: with `UseImm5` Blackhole's automatic stalling logic does not look at `VB`, and without it `VB` is a real input.

## Encoding

![](../../../Diagrams/Out/Bits32_SFPSTOCHRNDi.svg)

On Wormhole, `RoundingMode` is a single bit (bit 21), so it is either `SFPSTOCHRND_RND_NEAREST` or `SFPSTOCHRND_RND_STOCH`. On Blackhole it is two bits wide, giving this encoding:

![](../../../Diagrams/Out/Bits32_SFPSTOCHRNDi_BH.svg)

## Functional model

```c
if (Mod1 != SFPSTOCHRND_MOD1_INT32_TO_UINT8
 && Mod1 != SFPSTOCHRND_MOD1_INT32_TO_INT8) {
  // Is some other flavour of SFPSTOCHRND; see other pages for details.
  return;
}

lanewise {
  if (VD < 12 || LaneConfig.DISABLE_BACKDOOR_LOAD) {
    if (LaneEnabled) {
      uint32_t PRNGBits = AdvancePRNG() & 0x7fffff;
      switch (RoundingMode) {
      case SFPSTOCHRND_RND_NEAREST: PRNGBits = 0x400000; break;
      case SFPSTOCHRND_RND_ZERO:    PRNGBits = 0x7fffff; break; // Blackhole only
      }
      uint32_t c = LReg[VC].u32; // Sign-magnitude integer.
      uint32_t Sign = c & 0x80000000u;
      uint64_t Mag  = c & 0x7fffffffu;
      Mag <<= 23;
      Mag >>= UseImm5 ? Imm5 : (LReg[VB].u32 & 31);
      if (c != 0) { // +0 is never rounded up, even when PRNGBits is 0 (-0 can be)
        Mag = (Mag >> 23) + ((Mag & 0x7fffff) >= PRNGBits);
      }
      if (Mod1 == SFPSTOCHRND_MOD1_INT32_TO_UINT8) {
        if (Mag > 255) Mag = 255;
        Sign = 0;
      } else /* Mod1 == SFPSTOCHRND_MOD1_INT32_TO_INT8 */ {
        if (Mag > 127) Mag = 127;
        if (Mag == 0) Sign = 0;
      }
      if (VD < 8 || VD == 16) {
        LReg[VD].u32 = Sign + Mag; // Sign-magnitude integer.
      }
    }
  }
}
```

Supporting definitions:
```c
#define SFPSTOCHRND_MOD1_INT32_TO_UINT8 4
#define SFPSTOCHRND_MOD1_INT32_TO_INT8  5

#define SFPSTOCHRND_RND_NEAREST 0
#define SFPSTOCHRND_RND_STOCH 1
#define SFPSTOCHRND_RND_ZERO 2  // Blackhole only
```
