# `SFPPUSHC` (Push onto vector conditional execution stack)

**Summary:** In its simplest mode, `SFPPUSHC` pushes a copy of the current lane predication masks (per-lane `LaneFlags` and `UseLaneFlagsForLaneEnable`) onto the vector conditional execution stack. The stack has a maximum capacity of eight elements, and the simple mode must not be used if the stack is already full. On Blackhole and Quasar, its other modes replace or mutate the top of the stack instead, and these must not be used if the stack is empty. What current hardware does in either case is a `NonContractualBehavior`; see [the flag stack](VectorUnit.md#lane-predication-masks).

> [!TIP]
> Compared to Wormhole, the major upgrade to `SFPPUSHC` in Blackhole is `Mod1`: the value of `0` (plain push) corresponds to the Wormhole behavior, whereas all the non-zero values are new and perform replacements or modifications of the stack top rather than pushing.

**Backend execution unit:** [Vector Unit (SFPU)](VectorUnit.md), simple sub-unit

This document also describes Quasar.

## Syntax

```c
TT_SFPPUSHC(0, 0, /* u4 */ VD, /* u4 */ Mod1)
```

On Quasar, the syntax is instead:

```c
TT_SFPPUSHC(/* u4 */ Mod1)
```

## Encoding

![](../../../Diagrams/Out/Bits32_SFPPUSHC.svg)

On Blackhole and Quasar, `Mod1` is a field of its own, giving this encoding:

![](../../../Diagrams/Out/Bits32_SFPPUSHC_BH.svg)

On Quasar, bits 23 through 4 are reserved, `VD` included.

## Functional model

```c
if (TTArchitecture == Quasar && VD != 0) { // Reserved field
  NonContractualBehavior();
  // Current silicon behavior (not architecturally guaranteed): only the VD < 12 test below reads VD.
}
lanewise {
  if (VD < 12 || LaneConfig.DISABLE_BACKDOOR_LOAD) {
    if (Mod1 == 0) {
      // Plain push to stack.
      if (FlagStack.Size() >= 8) {
        // Software should avoid using `Mod1 == 0` when the stack is full.
        NonContractualBehavior();
        // The push below overwrites entry Size() % 8 and leaves Size() above 8.
      }
      FlagStack.Push({LaneFlags, UseLaneFlagsForLaneEnable});
    } else if (TTArchitecture == Wormhole) { // Reserved instruction modifiers
      NonContractualBehavior();
      // Current silicon behavior (not architecturally guaranteed): nothing is pushed and FlagStack.Size() is
      // unchanged, but the entry at index FlagStack.Size() % 8 is overwritten (the bottom entry if the stack is full;
      // otherwise an entry above the top, which nothing reads before a push overwrites it again).
      FlagStackEntry Top = FlagStack.Top();
      FlagStackEntry Written;
      if (Mod1 == 13) {
        Written.LaneFlags = !LaneFlags;
      } else if (Mod1 == 14) {
        Written.LaneFlags = true;
      } else if (Mod1 == 15) {
        Written.LaneFlags = false;
      } else {
        Written.LaneFlags = BooleanOp(Mod1, Top.LaneFlags, LaneFlags);
      }
      Written.UseLaneFlagsForLaneEnable = Mod1 >= 14 ? true : UseLaneFlagsForLaneEnable;
      FlagStack.Entries[FlagStack.Size() % 8] = Written;
      if (Mod1 == 13) {
        LaneFlags = !LaneFlags;
      }
    } else { // Blackhole and Quasar
      // Replace or mutate top of stack.
      if (FlagStack.IsEmpty() || FlagStack.Size() > 8) {
        // Software should avoid using `Mod1 != 0` when the stack is empty.
        // (Size() above 8 is only reached after an earlier NonContractualBehavior.)
        NonContractualBehavior();
        // An empty stack's Top() reads as false, and the replacement below writes entry 7.
      }
      FlagStackEntry Top = FlagStack.Top();
      if (Mod1 <= 12) {
        // Replace stack top UseLaneFlagsForLaneEnable with current state,
        // and mutate stack top LaneFlags using current state.
        Top.UseLaneFlagsForLaneEnable = UseLaneFlagsForLaneEnable;
        Top.LaneFlags = BooleanOp(Mod1, Top.LaneFlags, LaneFlags);
      } else if (Mod1 == 13) {
        // Invert LaneFlags, then replace stack top with revised current state.
        LaneFlags = !LaneFlags;
        Top.UseLaneFlagsForLaneEnable = UseLaneFlagsForLaneEnable;
        Top.LaneFlags = LaneFlags;
      } else if (Mod1 == 14) {
        // Replace stack top with constants.
        Top.UseLaneFlagsForLaneEnable = true;
        Top.LaneFlags = true;
      } else if (Mod1 == 15) {
        // Replace stack top with constants.
        Top.UseLaneFlagsForLaneEnable = true;
        Top.LaneFlags = false;
      }
      FlagStack.ReplaceTop(Top);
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
