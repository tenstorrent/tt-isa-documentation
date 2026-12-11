# `SFPCOMPC` (Conditionally invert vector conditional execution state)

**Summary:** Used to implement `else` when a compiler maps SIMT `if` / `else` onto the vector conditional execution stack.

**Backend execution unit:** [Vector Unit (SFPU)](VectorUnit.md), simple sub-unit

This document also describes Quasar.

## Syntax

```c
TT_SFPCOMPC(0, 0, /* u4 */ VD, 0)
```

On Quasar, the syntax is instead:

```c
TTI_SFPCOMPC
```

## Encoding

![](../../../Diagrams/Out/Bits32_SFPCOMPC.svg)

On Quasar, bits 23 through 0 are reserved, `VD` included.

## Functional model

```c
if (TTArchitecture == Quasar && VD != 0) { // Reserved field
  NonContractualBehavior();
  // Current silicon behavior (not architecturally guaranteed): only the VD < 12 test below reads VD.
}
lanewise {
  if (VD < 12 || LaneConfig.DISABLE_BACKDOOR_LOAD) {
    if (FlagStack.Size() > 8) {
      NonContractualBehavior();
      // Only reached after a push onto a full stack or a pop from an empty one; see FlagStack.
    }
    // Peek at stack top.
    FlagStackEntry Top;
    if (FlagStack.IsEmpty()) {
      Top.UseLaneFlagsForLaneEnable = true;
      Top.LaneFlags = true;
    } else {
      Top = FlagStack.Top();
    }

    // Invert LaneFlags, subject to Top.
    if (Top.UseLaneFlagsForLaneEnable && UseLaneFlagsForLaneEnable) {
      LaneFlags = Top.LaneFlags && !LaneFlags;
    } else {
      LaneFlags = false;
    }
  }
}
```
