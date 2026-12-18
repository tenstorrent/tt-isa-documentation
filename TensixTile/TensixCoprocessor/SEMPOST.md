# `SEMPOST` (Increment the `Value` of some semaphores)

**Summary:** Various semaphores are selected using a bitmask, and the selected semaphores have their `Value` incremented. Software should not increment a semaphore whose `Value` is already at or above its `Max`; what current hardware then does (increment, unless the `Value` is 15, in which case it remains at 15) is a `NonContractualBehavior`.

**Backend execution unit:** [Sync Unit](SyncUnit.md)

## Syntax

```c
TT_SEMPOST(/* u8 */ SemaphoreMask)
```

On Quasar, the syntax is instead:

```c
TT_SEMPOST(/* u2 */ SemaphoreBank, /* u8 */ SemaphoreMask)
```

## Encoding

![](../../Diagrams/Out/Bits32_SEMPOST.svg)

On Quasar, `SemaphoreMask` is bits 7 through 0 and `SemaphoreBank` bits 9 and 8. Setting any of bits 23 through 10 is `UnsupportedFunctionality`.

## Functional model

```c
if (TTArchitecture == Quasar) {
  // First waits at the Wait Gate while any selected semaphore is at or above its Max (see the Sync Unit)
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
    SemaphoreError.Kind = 2;
    SemaphoreError.Which = Uninitialized;
  }
  for (unsigned j = 0; j < 32; ++j) {
    if ((Selected >> j) & 1) {
      Semaphores[j].Value += 1;
    }
  }
  return;
}
atomic {
  for (unsigned i = 0; i < 8; ++i) {
    if (SemaphoreMask.Bit[i]) {
      if (Semaphores[i].Value >= Semaphores[i].Max) {
        NonContractualBehavior();
        // Current silicon ignores Max, and stops at 15 (not architecturally guaranteed)
        if (Semaphores[i].Value < 15) {
          Semaphores[i].Value += 1;
        }
      } else {
        Semaphores[i].Value += 1;
      }
    }
  }
}
```

## Instruction scheduling

On Quasar, the paragraph about a `SEMWAIT` still latched does not apply: there, an instruction that changes a semaphore its thread's latched `SEMWAIT` selects, the `SEMWAIT`'s block mask not including B1, is `UndefinedBehavior`.

If the programmer intent is for the semaphore increment to happen after some earlier Tensix instruction has _finished_ execution, it may be necessary to insert a [`STALLWAIT`](STALLWAIT.md) instruction (with block bit B1) somewhere between that earlier instruction and the `SEMPOST` instruction.

If the issuing thread's most recent [`SEMWAIT`](SEMWAIT.md) selects a semaphore that this instruction changes, its block mask does not include B1, and no instruction blocked by that mask has been issued by the thread since, then the `SEMWAIT` might still be latched when this instruction executes, and whether it is depends on timing, but the outcome does not, and is NonContractualBehavior: the `SEMWAIT` is evaluated against the semaphores as they were before this instruction, and is forgotten if that evaluation finds its conditions met, else stays latched and sees this instruction's change, as executing the two in program order would (what other threads and RISCV cores do to the semaphores in between still matters, as for any `SEMWAIT`). Software should not rely on this: include B1 in the `SEMWAIT`'s block mask.
