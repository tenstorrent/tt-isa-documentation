# `SEMWAIT` (Limit thread execution until semaphore conditions met)

**Summary:** One or more semaphore conditions are selected using a bitmask, and one or more blocked instructions are selected using another bitmask. The issuing thread can continue execution until one of the blocked instructions is reached, at which point execution of the thread is paused until all of the selected conditions are simultaneously met.

**Backend execution unit:** [Sync Unit](SyncUnit.md)

## Syntax

```c
TT_SEMWAIT(/* u9 */ BlockMask, /* u8 */ SemaphoreMask, /* u2 */ ConditionMask)
```

## Encoding

![](../../../Diagrams/Out/Bits32_SEMWAIT.svg)

## Functional model

The instruction is considered complete once the following happens:
```c
if (ConditionMask) {
  WaitGate[CurrentThread].LatchedWaitInstruction.Opcode = SEMWAIT;
  WaitGate[CurrentThread].LatchedWaitInstruction.ConditionMask = ConditionMask;
  WaitGate[CurrentThread].LatchedWaitInstruction.SemaphoreMask = SemaphoreMask;
} else {
  NonContractualBehavior {
    // Current silicon waits as STALLWAIT with ConditionMask 0 does (not architecturally guaranteed)
    WaitGate[CurrentThread].LatchedWaitInstruction.Opcode = STALLWAIT;
    WaitGate[CurrentThread].LatchedWaitInstruction.ConditionMask = TTArchitecture == Blackhole ? 0x0F : 0x7F;
    WaitGate[CurrentThread].LatchedWaitInstruction.SemaphoreMask = 0;
  }
}
WaitGate[CurrentThread].LatchedWaitInstruction.BlockMask = BlockMask ? BlockMask : (1u << 6);
```

The Wait Gate then evaluates the latched wait instruction every cycle, forgetting it once its conditions are met (on Wormhole, the [Wait Gate](WaitGate.md)'s functional model has the details). The new latched wait instruction takes effect immediately, so the instruction immediately after `SEMWAIT` is always subject to the block mask for at least one cycle, even if the condition(s) are met immediately.

On Wormhole, a `SEMWAIT` (one with `ConditionMask` of zero included) can replace a latched wait instruction; see "Block mask" below. On Blackhole, if a thread presents a `SEMWAIT` instruction whilst it already has a latched wait instruction, then `SEMWAIT` does not execute until the previously latched wait instruction has been forgotten. This applies equally to [`STALLWAIT`](../../../BlackholeA0/TensixTile/TensixCoprocessor/STALLWAIT.md), `SEMWAIT`, and [`STREAMWAIT`](../../../BlackholeA0/TensixTile/TensixCoprocessor/STREAMWAIT.md), so on Blackhole a new wait instruction never replaces a latched wait instruction. Instructions after the new wait instruction wait behind it.

## Block mask

The block mask consists of nine bits, named B0 (least significant bit) through B8 (most significant bit). Their meaning is exactly the same as for `STALLWAIT` ([Wormhole](STALLWAIT.md#block-mask), [Blackhole](../../../BlackholeA0/TensixTile/TensixCoprocessor/STALLWAIT.md#block-mask)).

On Wormhole, if _any_ `SEMWAIT` instructions are used, it is highly recommended that _all_ `STALLWAIT` and `SEMWAIT` instructions include bit B1 ("Block thread from starting new Sync Unit instructions") in their block mask. Otherwise, a `SEMWAIT` instruction can execute whilst there is still a latched wait instruction in place, and latching of the new `SEMWAIT` will cause the previous wait to be forgotten. Whether the previous wait is still latched at that point depends on timing, so issuing a `SEMWAIT` after a wait instruction whose block mask does not include B1, with no instruction blocked by that mask in between, is UndefinedBehavior, unless the new `SEMWAIT` is identical to that wait instruction (replacing a wait with an identical one loses nothing). A RISCV wait for the thread to go idle in between also suffices when that wait instruction is a `STALLWAIT` whose conditions all concern the thread's own instructions, as such a `STALLWAIT` has been forgotten once the thread is idle. This applies only to `SEMWAIT`: a [`STALLWAIT`](STALLWAIT.md) does not execute until any previously latched wait instruction has been forgotten.

## Condition mask

The condition mask consists of 2 bits, named C0 (least significant bit) and C1 (most significant bit). The meaning of each bit is:

||Keep on waiting and blocking if...|
|---|---|
|**C0**|Any of the semaphores selected by `SemaphoreMask` have `Value == 0`.|
|**C1**|Any of the semaphores selected by `SemaphoreMask` have `Value >= Max`.|
