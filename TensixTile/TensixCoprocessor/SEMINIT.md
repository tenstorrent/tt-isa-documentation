# `SEMINIT` (Set the `Value` and `Max` of some semaphores)

**Summary:** Various semaphores are selected using a bitmask, and the selected semaphores have their `Value` and `Max` set to the provided values. `Max` is subsequently used by [`SEMWAIT`](SEMWAIT.md). Software should not [`SEMPOST`](SEMPOST.md) a semaphore whose `Value` is at or above its `Max`, nor set a `Value` above the `Max`.

**Backend execution unit:** [Sync Unit](SyncUnit.md)

## Syntax

```c
TT_SEMINIT(/* u4 */ NewMax, /* u4 */ NewValue, /* u8 */ SemaphoreMask)
```

On Quasar, the syntax is instead:

```c
TT_SEMINIT(/* u4 */ NewMax, /* u4 */ NewValue, /* u2 */ SemaphoreBank, /* u8 */ SemaphoreMask)
```

## Encoding

![](../../Diagrams/Out/Bits32_SEMINIT.svg)

On Quasar, `SemaphoreMask` is bits 7 through 0, `SemaphoreBank` bits 9 and 8, `NewValue` bits 19 through 16 and `NewMax` bits 23 through 20. Setting any of bits 15 through 10 is `UnsupportedFunctionality`.

## Functional model

```c
if (TTArchitecture == Quasar) {
  uint32_t Selected = SemaphoreMask << (8 * SemaphoreBank);
  if (Selected == 0) {
    NonContractualBehavior(); // Selects no semaphore: changes nothing
  }
  if (NewValue > NewMax) {
    NonContractualBehavior();
    // Current silicon stores both as given, as below (not architecturally guaranteed)
  }
  for (unsigned i = 0; i < 32; ++i) {
    if ((Selected >> i) & 1) {
      Semaphores[i].Value = NewValue;
      Semaphores[i].Max = NewMax;
      Semaphores[i].Initialized = true;
    }
  }
  if (SemaphoreError.Valid && SemaphoreError.Which == Selected) {
    SemaphoreError.Valid = false;
  }
  return;
}
atomic {
  for (unsigned i = 0; i < 8; ++i) {
    if (SemaphoreMask.Bit[i]) {
      if (NewValue > NewMax) {
        NonContractualBehavior();
        // Current silicon stores both as given, as below (not architecturally guaranteed)
      }
      Semaphores[i].Value = NewValue;
      Semaphores[i].Max = NewMax;
    }
  }
}
```

## Instruction scheduling

See [`SEMWAIT`'s instruction scheduling](SEMWAIT.md#instruction-scheduling) for how a semaphore change interacts with a latched `SEMWAIT`, and for when to insert a [`STALLWAIT`](STALLWAIT.md) before this instruction.
