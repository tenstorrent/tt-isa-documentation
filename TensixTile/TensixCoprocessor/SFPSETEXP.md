# `SFPSETEXP` (Vectorized set FP32 exponent bits)

**Summary:** Operating lanewise, combines the FP32 exponent bits from one place (either an immediate, or part of the destination register) with the FP32 sign and mantissa bits from somewhere else.

**Backend execution unit:** [Vector Unit (SFPU)](VectorUnit.md), simple sub-unit

## Syntax

```c
TT_SFPSETEXP(/* u8 */ Imm8, /* u4 */ VC, /* u4 */ VD, /* u4 */ Mod1)
```

## Encoding

![](../../Diagrams/Out/Bits32_SFPSETEXP.svg)

## Functional model

```c
if (Mod1 > 3) { // Reserved instruction modifiers
  NonContractualBehavior();
  Mod1 &= 3; // Current silicon behavior (not architecturally guaranteed)
}
uint32_t VB = VD;
if (VD < 8 || VD == 16) {
  lanewise {
    if (LaneEnabled) {
      uint32_t c = LReg[VC].u32; // FP32.
      uint32_t Sign = c >> 31;
      uint32_t Exp;
      uint32_t Man = c.Bits[22:0];
      if ((Mod1 & SFPSETEXP_MOD1_ARG_IMM) != 0) {
        // New exponent bits come from Imm8.
        Exp = Imm8;
      } else {
        uint32_t b = LReg[VB].u32;
        if ((Mod1 & SFPSETEXP_MOD1_ARG_EXPONENT) != 0) {
          // New exponent bits come from existing FP32 exponent bits.
          Exp = b.Bits[30:23];
        } else {
          // New exponent bits come from low bits of existing integer.
          Exp = b.Bits[7:0];
        }
      }
      LReg[VD].u32 = (Sign << 31) | (Exp << 23) | Man; // FP32.
      if (TTArchitecture == Blackhole && VD < 8 && (Mod1 & SFPSETEXP_MOD1_ARG_IMM) == 0 && LateWritten.Bit[VB]) {
        // Hardware bug: the automatic stalling misses this read of VB; see "Instruction scheduling" in SFPMAD.md
        LReg[VD].u32 = UnpredictableValue();
      }
    }
  }
}
```

Supporting definitions:
```c
#define SFPSETEXP_MOD1_ARG_IMM      1
#define SFPSETEXP_MOD1_ARG_EXPONENT 2
```
