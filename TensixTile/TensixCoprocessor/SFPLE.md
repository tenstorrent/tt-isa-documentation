# `SFPLE` (Vectorized sign-magnitude integer comparison)

**Summary:** Operating lanewise on 32-bit integers, performs a comparison `VD <= VC`, and writes the result of the comparison to `VD` and/or `LaneFlags` and/or the top of the vector conditional execution stack. On Blackhole, the integers are sign-magnitude; it can instead operate on FP32 values, using the total order where -NaN < -Inf < ... < -0 < +0 < ... < +Inf < +NaN. On Quasar, the integers are two's complement, or with `Fp32` set it compares FP32 values in which -0 equals +0 and a NaN is unordered, so that every comparison with a NaN is false.

Wormhole does not have this instruction.

**Backend execution unit:** [Vector Unit (SFPU)](VectorUnit.md), simple sub-unit

> [!TIP]
> This instruction is new in Blackhole, as is its inverse, [`SFPGT`](SFPGT.md).

## Syntax

```c
TT_SFPLE(0, /* u4 */ VC, /* u4 */ VD, /* u4 */ Mod1)
```

On Quasar, the syntax is instead:

```c
TT_SFPLE(/* u1 */ Fp32, /* u4 */ VC, /* u4 */ VD, /* u4 */ Mod1)
```

## Encoding

![](../../Diagrams/Out/Bits32_SFPLE.svg)

On Quasar, bit 12 is `Fp32`.

## Functional model

```c
if (TTArchitecture == Quasar && Insn.Bits[23:13] != 0) {
  UnsupportedFunctionality();
}
uint32_t VB = VD;
lanewise {
  if (VD < 12 || LaneConfig.DISABLE_BACKDOOR_LOAD) {
    bool IsVcGreaterEqual;
    if (TTArchitecture == Quasar) {
      uint32_t c = LReg[VC].u32, b = LReg[VB].u32;
      bool AnyNaN = (c & 0x7fffffff) > 0x7f800000 || (b & 0x7fffffff) > 0x7f800000;
      IsVcGreaterEqual = !QuasarIsSmaller(c, b, Fp32) && !(Fp32 && AnyNaN);
    } else {
      IsVcGreaterEqual = !SignMagIsSmaller(LReg[VC].u32, LReg[VB].u32);
    }
    if (LaneEnabled) {
      if ((Mod1 & SFPLE_MOD1_SET_VD) != 0) {
        if (VD < 8 || VD == 16) { LReg[VD].i32 = IsVcGreaterEqual ? -1 : 0; }
      }
      if ((Mod1 & SFPLE_MOD1_SET_CC) != 0) {
        LaneFlags = IsVcGreaterEqual;
      }
    }
    if ((Mod1 & SFPLE_MOD1_MUTATE_STACK) != 0) {
      // On an empty stack, this writes Entries[7] (as ReplaceTop does), which only a stack moved past its ends reads.
      if (FlagStack.Size() > 8) {
        NonContractualBehavior(); // Only reached after a push onto a full stack or a pop from an empty one
      } else if (TTArchitecture == Quasar && FlagStack.IsEmpty()) {
        NonContractualBehavior(); // Software should avoid mutating an empty stack
      }
      FlagStackEntry Top = FlagStack.Top();
      if ((Mod1 & SFPLE_MOD1_MUTATE_OR) != 0) {
        Top.LaneFlags |= IsVcGreaterEqual;
      } else {
        Top.LaneFlags &= IsVcGreaterEqual;
      }
      FlagStack.ReplaceTop(Top);
    }
  }
}
```

Supporting definitions:
```c
#define SFPLE_MOD1_SET_CC       1
#define SFPLE_MOD1_MUTATE_STACK 2
#define SFPLE_MOD1_MUTATE_OR    4
#define SFPLE_MOD1_SET_VD       8

bool SignMagIsSmaller(uint32_t C, uint32_t D) {
  // This treats C and D as sign-magnitude integers and determines
  // whether C is less than D. If C and D are instead FP32, this
  // still determines whether C is less than D, using the total
  // order where -NaN < -Inf < ... < -0 < +0 < ... < +Inf < +NaN.

  // For purposes of exposition, remap sign-mag -0 ... -(2^31-1)
  // to two's-comp -1 ... -2^31, then perform two's-comp comparison.
  if (C.Bit[31]) { C ^= 0x7fffffff; }
  if (D.Bit[31]) { D ^= 0x7fffffff; }
  return int32_t(C) < int32_t(D);
}

bool QuasarIsSmaller(uint32_t C, uint32_t D, bool Fp32) {
  if (!Fp32) {
    return int32_t(C) < int32_t(D); // Two's complement integers
  }
  // FP32, where a NaN is unordered (neither smaller nor larger than anything),
  // and -0 equals +0.
  if ((C & 0x7fffffff) > 0x7f800000 || (D & 0x7fffffff) > 0x7f800000) {
    return false;
  }
  if (((C | D) & 0x7fffffff) == 0) {
    return false;
  }
  return SignMagIsSmaller(C, D);
}
```
