# `SEMGET` (Decrement the `Value` of some semaphores)

**Summary:** Various semaphores are selected using a bitmask, and the selected semaphores have their `Value` decremented. Software should not decrement a semaphore whose `Value` is already zero.

**Backend execution unit:** [Sync Unit](SyncUnit.md)

## Syntax

```c
TT_SEMGET(/* u8 */ SemaphoreMask)
```

On Quasar, the syntax is instead:

```c
TT_SEMGET(/* u2 */ SemaphoreBank, /* u8 */ SemaphoreMask)
```

## Encoding

![](../../Diagrams/Out/Bits32_SEMGET.svg)

On Quasar, `SemaphoreMask` is bits 7 through 0 and `SemaphoreBank` bits 9 and 8. Setting any of bits 23 through 10 is `UnsupportedFunctionality`.

## Functional model

```c
if (TTArchitecture == Quasar) {
  // First waits at the Wait Gate while any selected semaphore is at zero (see the Sync Unit)
  uint32_t Selected = SemaphoreMask << (8 * SemaphoreBank);
  if (Selected == 0) {
    NonContractualBehavior(); // Selects no semaphore: changes nothing
  }
  uint32_t Uninitialized = 0;
  for (unsigned i = 0; i < 32; ++i) {
    if (((Selected >> i) & 1) && !Semaphores[i].Initialized) {
      Uninitialized |= 1u << i;
    }
  }
  if (Uninitialized != 0) {
    NonContractualBehavior(); // Used before SEMINIT; current silicon reports it and goes on
    SemaphoreError.Valid = true;
    SemaphoreError.Kind = 3;
    SemaphoreError.Which = Uninitialized;
  }
  for (unsigned j = 0; j < 32; ++j) {
    if ((Selected >> j) & 1) {
      Semaphores[j].Value -= 1;
    }
  }
  return;
}
atomic {
  for (unsigned i = 0; i < 8; ++i) {
    if (SemaphoreMask.Bit[i]) {
      if (Semaphores[i].Value == 0) {
        NonContractualBehavior();
        // Current silicon leaves the Value at zero (not architecturally guaranteed)
      } else {
        Semaphores[i].Value -= 1;
      }
    }
  }
}
```

## Instruction scheduling

See [`SEMWAIT`'s instruction scheduling](SEMWAIT.md#instruction-scheduling) for how a semaphore change interacts with a latched `SEMWAIT`, and for when to insert a [`STALLWAIT`](STALLWAIT.md) before this instruction.
