# `SFPENCC` (Enable or disable vector conditional execution)

**Summary:** Used to set `UseLaneFlagsForLaneEnable`. When `UseLaneFlagsForLaneEnable` is `true`, the per-lane `LaneFlags` boolean acts as a predication mask on Vector Unit (SFPU) instructions, allowing some lanes to be active whilst others are not.

**Backend execution unit:** [Vector Unit (SFPU)](VectorUnit.md), simple sub-unit

## Syntax

```c
TT_SFPENCC(/* u2 */ Imm2, 0, /* u4 */ VD, /* u4 */ Mod1)
```

On Quasar, the syntax is instead:

```c
TT_SFPENCC(/* u12 */ Imm12, /* u4 */ Mod1)
```

## Encoding

![](../../Diagrams/Out/Bits32_SFPENCC.svg)

On Quasar, bits 23 through 12 are `Imm12`, whose low two bits are `Imm2`.

## Functional model

```c
if (TTArchitecture == Quasar && Insn.Bits[11:8] != 0) {
  UnsupportedFunctionality();
}
if (TTArchitecture == Quasar && Insn.Bits[23:14] != 0) {
  NonContractualBehavior(); // Bits that nothing reads
}
if (Mod1.Bit[2] || (TTArchitecture == Quasar && ((Mod1 & 3) == 3 || VD != 0))) { // Reserved instruction modifiers or fields
  NonContractualBehavior();
  Mod1 &= ~4; // Current silicon behavior (not architecturally guaranteed)
}
lanewise {
  if (VD < 12 || LaneConfig.DISABLE_BACKDOOR_LOAD) {
    if ((Mod1 & SFPENCC_MOD1_EI) != 0) {
      UseLaneFlagsForLaneEnable = (Imm2 & SFPENCC_IMM2_E) != 0;
    } else if ((Mod1 & SFPENCC_MOD1_EC) != 0) {
      UseLaneFlagsForLaneEnable = !UseLaneFlagsForLaneEnable;
    } else {
      // UseLaneFlagsForLaneEnable left as-is.
    }

    if ((Mod1 & SFPENCC_MOD1_RI) != 0) {
      LaneFlags = (Imm2 & SFPENCC_IMM2_R) != 0;
    } else {
      LaneFlags = true;
    }
  }
}
```

Supporting definitions:
```c
#define SFPENCC_MOD1_EC 1 // Invert UseLaneFlagsForLaneEnable
#define SFPENCC_MOD1_EI 2 // Set UseLaneFlagsForLaneEnable from SFPENCC_IMM2_E
#define SFPENCC_MOD1_RI 8 // Set LaneFlags from SFPENCC_IMM2_R

#define SFPENCC_IMM2_E 1 // Immediate bit for UseLaneFlagsForLaneEnable
#define SFPENCC_IMM2_R 2 // Immediate bit for LaneFlags
```
