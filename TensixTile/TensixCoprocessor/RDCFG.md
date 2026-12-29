# `RDCFG` (Move from thread-agnostic backend configuration to GPRs)

**Summary:** Move 32 bits from thread-agnostic backend configuration to a Tensix GPR. The current thread's `CFG_STATE_ID_StateID` determines which configuration bank is read from. This instruction cannot be used to read from `ThreadConfig`.

**Backend execution unit:** [Configuration Unit](ConfigurationUnit.md)

On Quasar, there is a single configuration state, so `RDCFG` always reads `Config[0]`.

## Syntax

```c
TT_RDCFG(/* u6 */ ResultReg, /* u11 */ CfgIndex)
```

## Encoding

![](../../Diagrams/Out/Bits32_RDCFG.svg)

## Functional model

```c
uint1_t StateID = 0; // Quasar has a single configuration state
if (TTArchitecture <= Blackhole) {
  StateID = ThreadConfig[CurrentThread].CFG_STATE_ID_StateID;
}
if (CfgIndex >= (CFG_STATE_SIZE * 4)) {
  NonContractualBehavior();
  if (TTArchitecture == Blackhole) {
    // Current silicon uses only the low 8 bits of CfgIndex, and reads 0 where that is still
    // out of bounds (not architecturally guaranteed)
    CfgIndex &= 0xFF;
    GPRs[CurrentThread][ResultReg] = CfgIndex < (CFG_STATE_SIZE * 4) ? Config[StateID][CfgIndex] : 0;
  } else {
    GPRs[CurrentThread][ResultReg] = 0; // Current silicon reads 0 (not architecturally guaranteed)
  }
  return;
}
GPRs[CurrentThread][ResultReg] = Config[StateID][CfgIndex];
```

Note that `CfgIndex` values line up exactly with the `Name_ADDR32` constants in `cfg_defines.h`, though be aware that the `// Registers for THREAD` section of `cfg_defines.h` is for indexing into `ThreadConfig` rather than `Config`.

## Performance

This section describes Wormhole and Blackhole.

This instruction requires at least two cycles to execute, and then additional cycles if there is contention for GPR writes.

On Wormhole, the issuing thread is blocked for the entire duration, though there is pipelining within the Configuration Unit allowing _other_ threads to start other Configuration Unit instructions during `RDCFG`'s subsequent cycles.

On Blackhole, assuming no contention, it is fully pipelined, so an `RDCFG` instruction can be started every cycle. The issuing thread is not blocked, so it can potentially start its next instructions (of any kind) during `RDCFG`'s subsequent cycles.

## Instruction scheduling

| Situation | Chips | Result | Avoided by |
|---|---|---|---|
| `RDCFG` instructions issued by multiple threads on the same cycle | Wormhole | One of them executes and the others are silently dropped, leaving their `ResultReg` unchanged, so the `ResultReg` of each is `UnpredictableValue` (a hardware bug) | Not using `RDCFG` from multiple threads simultaneously |
| An instruction right after `RDCFG` consuming the GPR it writes; in _most_ cases only the one instruction after `RDCFG`, but more than one if there is contention for the GPR write | Blackhole | It reads either the GPR's old value or the new one: `UnpredictableValue` | A [`STALLWAIT`](STALLWAIT.md) with condition C12 (the Configuration Unit) whose block mask holds the consuming instruction, between them: NOPs are not a reliable alternative, as how many instructions can read the old value depends on contention |
| `RDCFG` starting while a [Scalar Unit (ThCon)](ScalarUnit.md) instruction which writes the same GPR is still executing (the thread can start it while an earlier `ADDDMAREG`, `SUBDMAREG`, `MULDMAREG`, `BITWOPDMAREG`, `SHIFTDMAREG` or `CMPDMAREG` is) | Blackhole | The Scalar Unit's write can land after `RDCFG`'s, so the GPR holds either the configuration value or the Scalar Unit's result: `UnpredictableValue` | A `STALLWAIT` with condition C0 and block mask B7 between the two; inserting NOPs is not a reliable alternative |
| The thread's instruction right before `RDCFG` is an [`ADDDMAREG`](ADDDMAREG.md), [`SUBDMAREG`](SUBDMAREG.md), [`MULDMAREG`](MULDMAREG.md), [`BITWOPDMAREG`](BITWOPDMAREG.md), [`SHIFTDMAREG`](SHIFTDMAREG.md) or [`CMPDMAREG`](CMPDMAREG.md) writing the GPR that `RDCFG` writes | Quasar | The Configuration Unit and the Scalar Unit (ThCon) run side by side, so that GPR ends up an `UnpredictableValue()` | A [`STALLWAIT`](STALLWAIT.md) that waits for the Scalar Unit and blocks every unit, placed between the two |

`RDCFGRace` is the rows as a function over the Wait Gate's instruction history, in the terms of the [Configuration Unit](ConfigurationUnit.md#instruction-scheduling), with `Earlier` issued before `Later`. Two threads' `RDCFG`s can be issued on the same cycle unless the second is issued after a hand-over: a [`SEMWAIT`](SEMWAIT.md) that holds it saw a [`SEMPOST`](SEMPOST.md) (or, waiting at the semaphore's maximum, a [`SEMGET`](SEMGET.md)) issued after the first by its thread.

```c
ConfigRace RDCFGRace(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  if (TTArchitecture == Quasar) {
    if (Earlier.Opcode in {ADDDMAREG, SUBDMAREG, MULDMAREG, BITWOPDMAREG, SHIFTDMAREG, CMPDMAREG} &&
        Later.Opcode == RDCFG && WritesGprOf(Earlier, Later) && InstructionsBetween(Earlier, Later) < 1) {
      return LastWriteUnpredictable;
    }
    return InOrder;
  }
  if (TTArchitecture == Wormhole && Earlier.Opcode == RDCFG && Later.Opcode == RDCFG &&
      Earlier.Thread != Later.Thread && !InstructionsSinceAtLeast(Earlier, 1, Later)) {
    return BothUnpredictable;
  }
  if (TTArchitecture == Blackhole && Earlier.Opcode == RDCFG && ReadsGprOf(Earlier, Later) &&
      !StallWaitBetween(Earlier, 12, Later)) {
    return LaterUnpredictable;
  }
  if (TTArchitecture == Blackhole &&
      Earlier.Opcode in {ADDDMAREG, SUBDMAREG, MULDMAREG, BITWOPDMAREG, SHIFTDMAREG, CMPDMAREG} &&
      Later.Opcode == RDCFG && WritesGprOf(Earlier, Later) && !StallWaitBetween(Earlier, 0, Later)) {
    return LastWriteUnpredictable;
  }
  return InOrder;
}
```
