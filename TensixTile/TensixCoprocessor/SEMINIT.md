# `SEMINIT` (Set the `Value` and `Max` of some semaphores)

**Summary:** Various semaphores are selected using a bitmask, and the selected semaphores have their `Value` and `Max` set to the provided values. `Max` is subsequently used by [`SEMWAIT`](SEMWAIT.md), and software should not [`SEMPOST`](SEMPOST.md) a semaphore whose `Value` is at or above its `Max` (current hardware ignores `Max` in `SEMPOST`; this is a `NonContractualBehavior`). Software should also not set a `Value` above the `Max` (current hardware stores both as given; this is a `NonContractualBehavior`).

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

On Quasar, the paragraph about a `SEMWAIT` still latched does not apply: there, an instruction that changes a semaphore its thread's latched `SEMWAIT` selects, the `SEMWAIT`'s block mask not including B1, is `UndefinedBehavior`.

If the programmer intent is for the semaphore manipulation to happen after some earlier Tensix instruction has _finished_ execution, it may be necessary to insert a [`STALLWAIT`](STALLWAIT.md) instruction (with block bit B1) somewhere between that earlier instruction and the `SEMINIT` instruction.

If the issuing thread's most recent [`SEMWAIT`](SEMWAIT.md) selects a semaphore that this instruction changes, its block mask does not include B1, and no instruction blocked by that mask has been issued by the thread since, then the `SEMWAIT` might still be latched when this instruction executes, and whether it is depends on timing, but the outcome does not, and is NonContractualBehavior: the `SEMWAIT` is evaluated against the semaphores as they were before this instruction, and is forgotten if that evaluation finds its conditions met, else stays latched and sees this instruction's change, as executing the two in program order would (what other threads and RISCV cores do to the semaphores in between still matters, as for any `SEMWAIT`). Software should not rely on this: include B1 in the `SEMWAIT`'s block mask.
