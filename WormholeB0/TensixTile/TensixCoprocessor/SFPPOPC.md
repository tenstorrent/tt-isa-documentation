# `SFPPOPC` (Pop or peek vector conditional execution stack)

**Summary:** In its simplest mode, `SFPPOPC` pops from the vector conditional execution stack, replacing `LaneFlags` and `UseLaneFlagsForLaneEnable` with values popped from the stack. In its more complex modes, `SFPPOPC` peeks from the vector conditional execution stack, mutating `LaneFlags` and `UseLaneFlagsForLaneEnable` in various ways based on the contents of the top of the stack. The simple mode must not be used when the stack is empty (what current hardware then does is a `NonContractualBehavior`; see [the flag stack](VectorUnit.md#lane-predication-masks)). On Wormhole, due to a hardware bug, the complex modes should not be used when the stack is full. On Quasar, the modes that combine the top of the stack with the current state (`Mod1` 1 through 12) must not be used when the stack is empty.

> [!TIP]
> Compared to Wormhole, `SFPPOPC` in Blackhole fixes the hardware bug which occurred when `Mod1 != 0 && FlagStack.Size() == 8`.
>
> Compared to Blackhole, `SFPPOPC` in Quasar leaves `UseLaneFlagsForLaneEnable` unchanged when `Mod1` is 3 through 12, and sets both `LaneFlags` and `UseLaneFlagsForLaneEnable` to `false` when `Mod1 == 13`.

**Backend execution unit:** [Vector Unit (SFPU)](VectorUnit.md), simple sub-unit

This document also describes Quasar.

## Syntax

```c
TT_SFPPOPC(0, 0, /* u4 */ VD, /* u4 */ Mod1)
```

On Quasar, the syntax is instead:

```c
TT_SFPPOPC(/* u4 */ Mod1)
```

## Encoding

![](../../../Diagrams/Out/Bits32_SFPPOPC.svg)

On Quasar, bits 23 through 4 are reserved, `VD` included.

## Functional model

```c
if (TTArchitecture == Quasar && VD != 0) { // Reserved field
  NonContractualBehavior();
  // Current silicon behavior (not architecturally guaranteed): only the VD < 12 test below reads VD.
}
lanewise {
  if (VD < 12 || LaneConfig.DISABLE_BACKDOOR_LOAD) {
    // Peek at stack top (false and false when the stack is empty).
    if (FlagStack.Size() > 8) {
      NonContractualBehavior();
      // Only reached after a push onto a full stack or a pop from an empty one; see FlagStack.
    }
    FlagStackEntry Top = FlagStack.Top();

    if (Mod1 == 0) {
      // Plain pop from stack.
      if (FlagStack.IsEmpty()) {
        // Software should avoid using `Mod1 == 0` when the stack is empty.
        NonContractualBehavior();
        // The pop below leaves Size() at 15.
      }
      FlagStack.Pop();
    } else if (TTArchitecture == Wormhole) {
      // When the stack is full, this assignment overwrites the bottom entry, which is a hardware
      // bug; to avoid hitting it, software should not use `Mod1 != 0` when the stack is full.
      // Otherwise it writes an entry above the top, which nothing reads before a push overwrites it
      // (unless the stack is later popped whilst empty).
      FlagStack.Entries[FlagStack.Size() % 8] = Top;
    } else if (TTArchitecture == Quasar && Mod1 <= 12 && FlagStack.IsEmpty()) {
      // Software should avoid using `Mod1` 1 through 12 when the stack is empty.
      NonContractualBehavior();
      // Top is false and false, as above.
    }

    if (Mod1 == 0) {
      // Set LaneFlags and UseLaneFlagsForLaneEnable to Top.
      UseLaneFlagsForLaneEnable = Top.UseLaneFlagsForLaneEnable;
      LaneFlags = Top.LaneFlags;
    } else if (Mod1 <= 12) {
      // Mutate LaneFlags based on Top, and (except on Quasar with `Mod1 >= 3`) set
      // UseLaneFlagsForLaneEnable to Top.
      if (TTArchitecture < Quasar || Mod1 <= 2) {
        UseLaneFlagsForLaneEnable = Top.UseLaneFlagsForLaneEnable;
      }
      LaneFlags = BooleanOp(Mod1, LaneFlags, Top.LaneFlags);
    } else if (Mod1 == 13) {
      if (TTArchitecture == Quasar) {
        // Set LaneFlags and UseLaneFlagsForLaneEnable to constants.
        UseLaneFlagsForLaneEnable = false;
        LaneFlags = false;
      } else {
        // Just invert LaneFlags.
        LaneFlags = !LaneFlags;
      }
    } else if (Mod1 == 14) {
      // Set LaneFlags and UseLaneFlagsForLaneEnable to constants.
      UseLaneFlagsForLaneEnable = true;
      LaneFlags = true;
    } else if (Mod1 == 15) {
      // Set LaneFlags and UseLaneFlagsForLaneEnable to constants.
      UseLaneFlagsForLaneEnable = true;
      LaneFlags = false;
    }
  }
}
```

Supporting definitions:
```c
bool BooleanOp(uint4_t Mod1, bool A, bool B) {
  switch (Mod1) {
  case  1: return        B;
  case  2: return       !B;
  case  3: return  A &&  B;
  case  4: return  A ||  B;
  case  5: return  A && !B;
  case  6: return  A || !B;
  case  7: return !A &&  B;
  case  8: return !A ||  B;
  case  9: return !A && !B;
  case 10: return !A || !B;
  case 11: return  A !=  B;
  case 12: return  A ==  B;
  }
}
```
