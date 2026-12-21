# `SFPAND` (Vectorized bitwise-and)

**Summary:** Performs lanewise bitwise-and between two vectors of 32-bit unsigned integers.

**Backend execution unit:** [Vector Unit (SFPU)](VectorUnit.md), simple sub-unit

> [!TIP]
> Compared to Wormhole, the major upgrade to `SFPAND` in Blackhole is the `SFPAND_MOD1_USE_VB` modifier.

## Syntax

```c
TT_SFPAND(/* u4 */ VB, /* u4 */ VC, /* u4 */ VD, /* u4 */ Mod1)
```

On Wormhole and Quasar, the instruction has no `VB` or `Mod1` field, and the syntax is `TT_SFPAND(0, /* u4 */ VC, /* u4 */ VD, 0)`.

## Encoding

![](../../Diagrams/Out/Bits32_SFPAND.svg)

On Blackhole, the encoding has `VB` and `Mod1` fields:

![](../../Diagrams/Out/Bits32_SFPAND_BH.svg)

On Quasar, the encoding is the Wormhole one, and the bits that Blackhole uses for `VB` and `Mod1` are reserved.

## Functional model

```c
if (TTArchitecture == Quasar && (VB != 0 || Mod1 != 0)) { // Reserved fields
  NonContractualBehavior();
  Mod1 &= 1; // Current silicon behavior (not architecturally guaranteed)
}
if (TTArchitecture == Blackhole && Mod1 > 1) { // Reserved instruction modifiers
  NonContractualBehavior();
  Mod1 &= 1; // Current silicon behavior (not architecturally guaranteed)
}
uint32_t vb = (TTArchitecture >= Blackhole && (Mod1 & SFPAND_MOD1_USE_VB) != 0) ? VB : VD;
if (VD < 8 || VD == 16) {
  lanewise {
    if (LaneEnabled) {
      LReg[VD].u32 = LReg[vb].u32 & LReg[VC].u32;
      if (TTArchitecture == Blackhole && VD < 8 && (Mod1 & SFPAND_MOD1_USE_VB) != 0 && vb < 8) {
        if (LateWritten.Bit[vb]) {
          // Hardware bug: the automatic stalling misses this read of VB; see "Instruction scheduling" in SFPMAD.md
          LReg[VD].u32 = UnpredictableValue();
        }
      }
    }
  }
}
```

Supporting definitions:

```c
#define SFPAND_MOD1_USE_VB 1 // Blackhole only
```
