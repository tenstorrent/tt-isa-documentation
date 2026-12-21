# `SFPIADD` (Vectorized integer addition or subtraction)

**Summary:** Performs lanewise addition or subtraction between two vectors of 32-bit unsigned integers or 32-bit signed two's complement integers, or adds a signed 12-bit immediate to all lanes of such a vector. On Quasar, the immediate is subtracted instead when `SFPIADD_MOD1_ARG_2SCOMP_LREG_DST` is also set. Lane flags can also be set from the sign of the result.

**Backend execution unit:** [Vector Unit (SFPU)](VectorUnit.md), simple sub-unit

## Syntax

```c
TT_SFPIADD(/* i12 */ (Imm12 & 0xfff), /* u4 */ VC, /* u4 */ VD, /* u4 */ Mod1)
```

## Encoding

![](../../Diagrams/Out/Bits32_SFPIADD.svg)

## Functional model

```c
uint32_t VB = VD;
if (VD < 8 || VD == 16) {
  lanewise {
    if (LaneEnabled) {
      if ((Mod1 & SFPIADD_MOD1_ARG_IMM) != 0) {
        if (TTArchitecture == Quasar && (Mod1 & SFPIADD_MOD1_ARG_2SCOMP_LREG_DST) != 0) {
          LReg[VD].u32 = LReg[VC].u32 - Imm12; // Imm12 is signed
        } else {
          LReg[VD].u32 = LReg[VC].u32 + Imm12; // Imm12 is signed
        }
      } else if ((Mod1 & SFPIADD_MOD1_ARG_2SCOMP_LREG_DST) != 0) {
        LReg[VD].u32 = LReg[VC].u32 - LReg[VB].u32;
      } else {
        LReg[VD].u32 = LReg[VC].u32 + LReg[VB].u32;
      }
      if (VD < 8) {
        if ((Mod1 & SFPIADD_MOD1_CC_NONE) != 0) {
          // Leave LaneFlags as-is.
        } else {
          LaneFlags = LReg[VD].i32 < 0;
        }
        if ((Mod1 & SFPIADD_MOD1_CC_GTE0) != 0) {
          LaneFlags = !LaneFlags;
        }
      }
      if (TTArchitecture == Blackhole && VD < 8 && (Mod1 & SFPIADD_MOD1_ARG_IMM) == 0 && LateWritten.Bit[VB]) {
        // Hardware bug: the automatic stalling misses this read of VB; see "Instruction scheduling" in SFPMAD.md
        LReg[VD].u32 = UnpredictableValue();
        if ((Mod1 & SFPIADD_MOD1_CC_NONE) == 0) {
          LaneFlags = UnpredictableValue();
        }
      }
    }
  }
}
```

Supporting definitions:
```c
#define SFPIADD_MOD1_ARG_LREG_DST        0
#define SFPIADD_MOD1_ARG_IMM             1
#define SFPIADD_MOD1_ARG_2SCOMP_LREG_DST 2
#define SFPIADD_MOD1_CC_LT0  0
#define SFPIADD_MOD1_CC_NONE 4
#define SFPIADD_MOD1_CC_GTE0 8
```
