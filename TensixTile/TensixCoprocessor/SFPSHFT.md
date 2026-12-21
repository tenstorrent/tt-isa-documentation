# `SFPSHFT` (Vectorized bitwise shift)

**Summary:** Performs lanewise bitwise shift left or arithmetic shift right or bitwise shift right on a vector of 32-bit integers. On Wormhole there is no arithmetic right shift: the instruction shifts 32-bit unsigned integers left or right, and software needs to construct an arithmetic right shift from a sequence of instructions if it requires it.

**Backend execution unit:** [Vector Unit (SFPU)](VectorUnit.md), simple sub-unit

> [!TIP]
> Compared to Wormhole, the major upgrades to `SFPSHFT` in Blackhole are the `SFPSHFT_MOD1_ARITHMETIC` and `SFPSHFT_MOD1_ARG_IMM_USE_VC` modifiers.

On Quasar, a shift by 32 or more places in either direction gives 0, or all ones for an arithmetic right shift of a negative value, where Wormhole and Blackhole take the shift amount modulo 32.

## Syntax

```c
TT_SFPSHFT(/* i12 */ (Imm12 & 0xfff), /* u4 */ VC, /* u4 */ VD, /* u4 */ Mod1)
```

## Encoding

![](../../Diagrams/Out/Bits32_SFPSHFT.svg)

## Functional model

```c
if (TTArchitecture == Wormhole ? Mod1 > 1 : (Mod1 > 7 || (TTArchitecture == Blackhole && (Mod1 == 4 || Mod1 == 6)))) { // Reserved instruction modifiers
  NonContractualBehavior();
  if (TTArchitecture == Wormhole) {
    Mod1 &= 1; // Current silicon behavior (not architecturally guaranteed)
  } else if ((Mod1 == 4) || (Mod1 == 6)) {
    Mod1 &= ~4; // Current silicon behavior (not architecturally guaranteed)
  } else {
    Mod1 &= 7; // Current silicon behavior (not architecturally guaranteed)
  }
}
uint32_t VB = VD;
if (VD < 8 || VD == 16) {
  lanewise {
    if (LaneEnabled) {
      uint32_t x = LReg[VB].u32;
      int32_t ShiftAmount = LReg[VC].i32;
      if ((Mod1 & SFPSHFT_MOD1_ARG_IMM) != 0) {
        if ((Mod1 & SFPSHFT_MOD1_ARG_IMM_USE_VC) != 0) { // Never set on Wormhole
          x = uint32_t(ShiftAmount);
        }
        ShiftAmount = Imm12;
      }
      if (ShiftAmount >= 0) {
        if (TTArchitecture == Quasar && ShiftAmount >= 32) {
          LReg[VD].u32 = 0;
        } else {
          LReg[VD].u32 = x << (ShiftAmount & 31);
        }
      } else if (TTArchitecture == Quasar && ShiftAmount <= -32) {
        LReg[VD].u32 = ((Mod1 & SFPSHFT_MOD1_ARITHMETIC) != 0 && int32_t(x) < 0) ? 0xffffffffu : 0;
      } else if ((Mod1 & SFPSHFT_MOD1_ARITHMETIC) != 0) { // Never set on Wormhole
        LReg[VD].i32 = int32_t(x) >> ((-ShiftAmount) & 31);
      } else {
        LReg[VD].u32 = x >> ((-ShiftAmount) & 31);
      }
      bool ReadsVB = !((Mod1 & SFPSHFT_MOD1_ARG_IMM) != 0 && (Mod1 & SFPSHFT_MOD1_ARG_IMM_USE_VC) != 0);
      if (TTArchitecture == Blackhole && VD < 8 && ReadsVB && LateWritten.Bit[VB]) {
        // Hardware bug: the automatic stalling misses this read of VB; see "Instruction scheduling" in SFPMAD.md
        LReg[VD].u32 = UnpredictableValue();
      }
    }
  }
}
```

Supporting definitions:
```c
#define SFPSHFT_MOD1_ARG_IMM        1
#define SFPSHFT_MOD1_ARITHMETIC     2 // Blackhole and Quasar only
#define SFPSHFT_MOD1_ARG_IMM_USE_VC 4 // Blackhole and Quasar only
```
