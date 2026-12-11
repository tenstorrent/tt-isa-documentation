# `SFPSETCC` (Vectorized compare against zero)

**Summary:** Operating lanewise, performs a comparison `VC < 0` or `VC != 0` or `VC >= 0` or `VC == 0`, and writes the result of the comparison to `LaneFlags`. The elements of the input vector can be any type of 32-bit data, though software should ensure that sign-magnitude integers and FP32 have had negative zero flushed to positive zero. On Quasar, bit 11 of `Imm12` can instead make `VC != 0` and `VC == 0` treat negative zero as zero.

**Backend execution unit:** [Vector Unit (SFPU)](VectorUnit.md), simple sub-unit

This document also describes Quasar.

## Syntax

```c
TT_SFPSETCC(/* u1 */ Imm1, /* u4 */ VC, /* u4 */ VD, /* u4 */ Mod1)
```

On Quasar, the syntax is instead:

```c
TT_SFPSETCC(/* u12 */ Imm12, /* u4 */ VC, /* u4 */ Mod1)
```

## Encoding

![](../../../Diagrams/Out/Bits32_SFPSETCC.svg)

On Quasar, bits 23 through 12 are `Imm12`, whose bit 0 is `Imm1` and whose bit 11 makes negative zero compare equal to zero; bits 7 through 4 are reserved, `VD` included.

## Functional model

```c
if (TTArchitecture == Quasar && (VD != 0 || !(Mod1 in {SFPSETCC_MOD1_LREG_LT0, SFPSETCC_MOD1_IMM_BIT0,
                                                     SFPSETCC_MOD1_LREG_NE0, SFPSETCC_MOD1_LREG_GTE0,
                                                     SFPSETCC_MOD1_LREG_EQ0, SFPSETCC_MOD1_CLEAR}))) {
  // Reserved field, or a Mod1 not listed below
  NonContractualBehavior();
  // Current silicon behavior (not architecturally guaranteed): only the VD < 12 test below reads VD, and
  // Mod1 is decoded as below.
}
lanewise {
  if (VD < 12 || LaneConfig.DISABLE_BACKDOOR_LOAD) {
    if (LaneEnabled) {
      if (!UseLaneFlagsForLaneEnable) {
        LaneFlags = false;
      } else if (Mod1 & SFPSETCC_MOD1_CLEAR) {
        LaneFlags = false;
      } else if (Mod1 & SFPSETCC_MOD1_IMM_BIT0) {
        LaneFlags = (Imm1 != 0);
      } else {
        int32_t c = LReg[VC].i32;
        bool IsZero = (c == 0);
        if (TTArchitecture == Quasar && (Imm12 & 0x800) && LReg[VC].u32 == 0x80000000) {
          IsZero = true; // Negative zero
        }
        switch (Mod1) {
        case SFPSETCC_MOD1_LREG_LT0:  LaneFlags = (c <  0); break;
        case SFPSETCC_MOD1_LREG_NE0:  LaneFlags = !IsZero; break;
        case SFPSETCC_MOD1_LREG_GTE0: LaneFlags = (c >= 0); break;
        case SFPSETCC_MOD1_LREG_EQ0:  LaneFlags = IsZero; break;
        }
      }
    }
  }
}
```

Supporting definitions:
```c
#define SFPSETCC_MOD1_IMM_BIT0  1
#define SFPSETCC_MOD1_CLEAR     8

#define SFPSETCC_MOD1_LREG_LT0  0
#define SFPSETCC_MOD1_LREG_NE0  2
#define SFPSETCC_MOD1_LREG_GTE0 4
#define SFPSETCC_MOD1_LREG_EQ0  6
```
