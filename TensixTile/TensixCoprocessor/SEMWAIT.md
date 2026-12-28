# `SEMWAIT` (Limit thread execution until semaphore conditions met)

**Summary:** One or more semaphore conditions are selected using a bitmask, and one or more blocked instructions are selected using another bitmask. The issuing thread can continue execution until one of the blocked instructions is reached, at which point execution of the thread is paused until all of the selected conditions are simultaneously met.

**Backend execution unit:** [Sync Unit](SyncUnit.md)

## Syntax

```c
TT_SEMWAIT(/* u9 */ BlockMask, /* u8 */ SemaphoreMask, /* u2 */ ConditionMask)
```

On Quasar, the syntax is instead:

```c
TT_SEMWAIT(/* u9 */ BlockMask, /* u2 */ ConditionMask, /* u2 */ SemaphoreBank, /* u8 */ SemaphoreMask)
```

## Encoding

![](../../Diagrams/Out/Bits32_SEMWAIT.svg)

On Quasar, `SemaphoreMask` is bits 7 through 0, `SemaphoreBank` bits 9 and 8, `ConditionMask` bits 14 and 13 and `BlockMask` bits 23 through 15.

## Functional model

The instruction is considered complete once the following happens:
```c
if (TTArchitecture == Quasar) {
  if (Insn.Bits[12:10] != 0) {
    UnsupportedFunctionality();
  }
  while (WaitGate[CurrentThread].LatchedWaitInstruction.Opcode != NOP) {
    wait;
  }
  uint32_t Selected = SemaphoreMask << (8 * SemaphoreBank);
  if (Selected == 0) {
    NonContractualBehavior(); // Selects no semaphore: changes nothing
  }
  uint32_t Uninitialized = 0;
  for (unsigned i = 0; i < 32; ++i) {
    if (Selected.Bit[i] && !Semaphores[i].Initialized) {
      Uninitialized |= 1u << i;
    }
  }
  if (Uninitialized != 0) {
    NonContractualBehavior(); // Used before SEMINIT; current silicon reports it and goes on
    SemaphoreError.Valid = true;
    SemaphoreError.Kind = 1;
    SemaphoreError.Which = Uninitialized;
  }
  if (ConditionMask) {
    WaitGate[CurrentThread].LatchedWaitInstruction.Opcode = SEMWAIT;
    WaitGate[CurrentThread].LatchedWaitInstruction.ConditionMask = ConditionMask << 7;
  } else {
    NonContractualBehavior();
    // Current silicon waits as STALLWAIT with no conditions selected does (not architecturally guaranteed)
    WaitGate[CurrentThread].LatchedWaitInstruction.Opcode = STALLWAIT;
    WaitGate[CurrentThread].LatchedWaitInstruction.ConditionMask = 0x3F;
  }
  WaitGate[CurrentThread].LatchedWaitInstruction.SemaphoreMask = Selected;
  WaitGate[CurrentThread].LatchedWaitInstruction.BlockMask = BlockMask ? BlockMask : (1u << 6);
  return;
}
if (TTArchitecture == Blackhole) {
  while (WaitGate[CurrentThread].LatchedWaitInstruction.Opcode != NOP) {
    wait;
  }
}
if (ConditionMask) {
  WaitGate[CurrentThread].LatchedWaitInstruction.Opcode = SEMWAIT;
  WaitGate[CurrentThread].LatchedWaitInstruction.ConditionMask = ConditionMask;
  WaitGate[CurrentThread].LatchedWaitInstruction.SemaphoreMask = SemaphoreMask;
} else {
  NonContractualBehavior();
  // Current silicon waits as STALLWAIT with ConditionMask 0 does (not architecturally guaranteed)
  WaitGate[CurrentThread].LatchedWaitInstruction.Opcode = STALLWAIT;
  WaitGate[CurrentThread].LatchedWaitInstruction.ConditionMask = TTArchitecture == Blackhole ? 0x0F : 0x7F;
  WaitGate[CurrentThread].LatchedWaitInstruction.SemaphoreMask = 0;
}
WaitGate[CurrentThread].LatchedWaitInstruction.BlockMask = BlockMask ? BlockMask : (1u << 6);
```

The Wait Gate then evaluates the latched wait instruction every cycle, forgetting it once its conditions are met; instructions it blocks can pass from the next cycle on (on Wormhole, the [Wait Gate](WaitGate.md)'s functional model has the details). The new latched wait instruction takes effect immediately, so the instruction immediately after `SEMWAIT` is always subject to the block mask for at least one cycle, even if the condition(s) are met immediately.

On Wormhole, a `SEMWAIT` (one with `ConditionMask` of zero included) can replace a latched wait instruction; see "Block mask" below. On Blackhole and Quasar, if a thread presents a `SEMWAIT` instruction whilst it already has a latched wait instruction, then `SEMWAIT` does not execute until the previously latched wait instruction has been forgotten. This applies equally to [`STALLWAIT`](STALLWAIT.md), `SEMWAIT`, and [`STREAMWAIT`](STREAMWAIT.md), so on Blackhole and Quasar a new wait instruction never replaces a latched wait instruction. Instructions after the new wait instruction wait behind it.

## Block mask

The block mask consists of nine bits, named B0 (least significant bit) through B8 (most significant bit). Their meaning is exactly the same [as for `STALLWAIT`](STALLWAIT.md#block-mask).

On Wormhole, if _any_ `SEMWAIT` instructions are used, it is highly recommended that _all_ `STALLWAIT` and `SEMWAIT` instructions include bit B1 ("Block thread from starting new Sync Unit instructions") in their block mask. Otherwise, a `SEMWAIT` instruction can execute whilst there is still a latched wait instruction in place, and latching of the new `SEMWAIT` will cause the previous wait to be forgotten. Whether the previous wait is still latched at that point depends on timing, so issuing a `SEMWAIT` after a wait instruction whose block mask does not include B1, with no instruction blocked by that mask in between, is UndefinedBehavior, unless the new `SEMWAIT` is identical to that wait instruction (replacing a wait with an identical one loses nothing). A RISCV wait for the thread to go idle in between also suffices when that wait instruction is a `STALLWAIT` whose conditions all concern the thread's own instructions, as such a `STALLWAIT` has been forgotten once the thread is idle. This applies only to `SEMWAIT`: a [`STALLWAIT`](STALLWAIT.md) does not execute until any previously latched wait instruction has been forgotten.

## Condition mask

The condition mask consists of 2 bits, named C0 (least significant bit) and C1 (most significant bit). The meaning of each bit is:

||Keep on waiting and blocking if...|
|---|---|
|**C0**|Any of the semaphores selected by `SemaphoreMask` have `Value == 0`.|
|**C1**|Any of the semaphores selected by `SemaphoreMask` have `Value >= Max`.|

## Instruction scheduling

If the programmer intent is for a [`SEMINIT`](SEMINIT.md), [`SEMPOST`](SEMPOST.md), or [`SEMGET`](SEMGET.md) instruction to happen after some earlier Tensix instruction has _finished_ execution, it may be necessary to insert a [`STALLWAIT`](STALLWAIT.md) instruction (with block bit B1) somewhere between that earlier instruction and the semaphore instruction.

On Wormhole and Blackhole, if the issuing thread's most recent `SEMWAIT` selects a semaphore that such an instruction changes, its block mask does not include B1, and no instruction blocked by that mask has been issued by the thread since, then the `SEMWAIT` might still be latched when the semaphore instruction executes, and whether it is depends on timing, but the outcome does not, and is NonContractualBehavior: the `SEMWAIT` is evaluated against the semaphores as they were before the change, and is forgotten if that evaluation finds its conditions met, else stays latched and sees the change, as executing the two in program order would (what other threads and RISCV cores do to the semaphores in between still matters, as for any `SEMWAIT`). Software should not rely on this: include B1 in the `SEMWAIT`'s block mask.

On Quasar, the paragraph above does not apply: there, a `SEMINIT`, `SEMPOST`, or `SEMGET` that changes a semaphore its thread's latched `SEMWAIT` selects, the `SEMWAIT`'s block mask not including B1, is `UndefinedBehavior`.

`SemaphoreChangeAfterSEMWAIT` is the Quasar paragraph as a function over the Wait Gate's [instruction history](WaitGate.md#instruction-history), with `Earlier` the `SEMWAIT` and `SameSemaphore` saying whether `Later` changes a semaphore it selects; the `SEMWAIT` counts as latched until it holds `Later` or an instruction of its thread issued before `Later`:

```c
enum SemaphoreRace : uint1_t {
  InOrder,       // As if Earlier finished before Later started
  RaceUndefined, // UndefinedBehavior: whether the SEMWAIT is still latched then depends on timing
};

// Whether Later changes (SEMINIT, SEMPOST or SEMGET) a semaphore that the SEMWAIT Earlier selects.
bool SameSemaphore(const IssuedInstruction& Earlier, const IssuedInstruction& Later);

SemaphoreRace SemaphoreChangeAfterSEMWAIT(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  if (TTArchitecture == Quasar) {
    if (Earlier.Opcode == SEMWAIT && Later.Opcode in {SEMGET, SEMINIT, SEMPOST} && SameSemaphore(Earlier, Later) &&
        Earlier.Thread == Later.Thread && !WaitMetBefore(Earlier, Later)) {
      return RaceUndefined;
    }
  }
  return InOrder;
}
```
