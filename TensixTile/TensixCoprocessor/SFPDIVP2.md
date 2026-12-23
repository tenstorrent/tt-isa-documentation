# `SFPDIVP2` (Vectorized adjust floating-point exponent)

**Summary:** Performs lanewise adjustment of FP32 exponent bits. The exponent bits are either set to the provided immediate, or the provided immediate is added to the exponent bits. In the latter case, no addition is performed if the starting value is infinity or NaN, and the result of the addition can wrap around. If software wishes to have exponent saturation rather than exponent wrapping, [`SFPMULI`](SFPMULI.md) can be used instead. On Quasar, infinity and NaN are left unchanged in both modes, the addition takes a 9-bit signed immediate and clamps rather than wraps, and the mantissa is cleared whenever the resulting exponent is 0 or 255 or the addition clamped.

**Backend execution unit:** [Vector Unit (SFPU)](VectorUnit.md), simple sub-unit

## Syntax

```c
TT_SFPDIVP2(/* u8 */ Imm8, /* u4 */ VC, /* u4 */ VD, /* u4 */ Mod1)
```

On Quasar, the syntax is instead:

```c
TT_SFPDIVP2(/* u12 */ Imm12, /* u4 */ VC, /* u4 */ VD, /* u4 */ Mod1)
```

## Encoding

![](../../Diagrams/Out/Bits32_SFPDIVP2.svg)

On Wormhole and Blackhole, bits 23 through 20 are read by nothing; setting them to anything other than four copies of bit 19 (the top bit of `Imm8`) is `NonContractualBehavior`.

On Quasar, bits 23 through 12 are `Imm12`, whose low eight bits are `Imm8`; bits 23 through 21 are read by nothing.

## Functional model

```c
if (Mod1 > 1) { // Reserved instruction modifiers
  NonContractualBehavior();
  Mod1 &= 1; // Current silicon behavior (not architecturally guaranteed)
}
if (TTArchitecture == Quasar) {
  uint4_t High = Imm12 >> 8;
  if ((Mod1 & SFPDIVP2_MOD1_ADD) != 0 ? (High != 0 && High != 15) : High != 0) {
    // Bits that current silicon ignores: Imm12 should be a sign-extended 9-bit value with SFPDIVP2_MOD1_ADD,
    // else an 8-bit value
    NonContractualBehavior();
  }
}
if (VD < 8 || VD == 16) {
  lanewise {
    if (LaneEnabled) {
      uint32_t c = LReg[VC].u32;
      uint32_t Sign = c >> 31;
      uint32_t Exp = c.Bits[30:23];
      uint32_t Man = c & 0x7fffff;
      if (TTArchitecture == Quasar) {
        if (Exp != 255) { // Infinity and NaN left unchanged
          bool Clamped = false;
          if ((Mod1 & SFPDIVP2_MOD1_ADD) != 0) {
            // Add a 9-bit signed immediate, clamping the result to 0 through 255.
            int32_t Offset = Imm12 & 0x1ff;
            if (Offset >= 256) {
              Offset -= 512;
            }
            int32_t Sum = int32_t(Exp) + Offset;
            if (Sum < 0) {
              Exp = 0;
              Clamped = true;
            } else if (Sum > 255) {
              Exp = 255;
              Clamped = true;
            } else {
              Exp = Sum;
            }
          } else {
            // The low 8 bits of the immediate become the exponent.
            Exp = Imm12 & 0xff;
          }
          if (Clamped || Exp == 0 || Exp == 255) {
            Man = 0;
          }
        }
      } else if ((Mod1 & SFPDIVP2_MOD1_ADD) != 0) {
        if (Exp == 255) {
          // Infinity and NaN left unchanged.
        } else {
          // Perform wrapping addition of 8-bit exponent and 8-bit immediate.
          Exp = (Exp + Imm8) & 0xff;
        }
      } else {
        // The 8-bit immediate becomes the exponent.
        Exp = Imm8;
      }
      LReg[VD].u32 = (Sign << 31) | (Exp << 23) | Man;
    }
  }
}
```

Supporting definitions:
```c
#define SFPDIVP2_MOD1_ADD 1
```
