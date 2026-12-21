# `SFPLZ` (Vectorized count leading zeroes)

**Summary:** Performs lanewise count leading zeroes (`lzcnt`) on a vector of 32-bit unsigned integers or on the magnitudes of a vector of sign-magnitude integers. Inputs equal to zero are considered to have 32 leading zeroes. Lane flags can also be set to whether the value being counted is nonzero, and can be inverted.

**Backend execution unit:** [Vector Unit (SFPU)](VectorUnit.md), simple sub-unit

## Syntax

```c
TT_SFPLZ(0, /* u4 */ VC, /* u4 */ VD, /* u4 */ Mod1)
```

## Encoding

![](../../Diagrams/Out/Bits32_SFPLZ.svg)

## Functional model

```c
if (Mod1.Bit[0]) { // Reserved instruction modifier
  NonContractualBehavior();
  Mod1 &= ~1; // Current silicon behavior (not architecturally guaranteed)
}
if (VD < 8 || VD == 16) {
  lanewise {
    if (LaneEnabled) {
      uint32_t c = LReg[VC].u32; // Unsigned integer or sign-magnitude integer.
      if ((Mod1 & SFPLZ_MOD1_NOSGN_MASK) != 0) {
        // Mask off top bit (i.e. sign bit) of c.
        c &= 0x7fffffffu;
      }
      LReg[VD].u32 = std::countl_zero(c); // Any kind of integer; 32 when c is 0.
      if (VD < 8) {
        if ((Mod1 & SFPLZ_MOD1_CC_NE0) != 0) {
          LaneFlags = (c != 0);
        }
        if ((Mod1 & SFPLZ_MOD1_CC_COMP) != 0) {
          LaneFlags = !LaneFlags;
        }
      }
    }
  }
}
```

Supporting definitions:
```c
#define SFPLZ_MOD1_CC_NE0     2
#define SFPLZ_MOD1_NOSGN_MASK 4
#define SFPLZ_MOD1_CC_COMP    8
```
