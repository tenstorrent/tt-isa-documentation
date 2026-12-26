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

On Wormhole, due to a hardware bug, if multiple threads issue `RDCFG` instructions on the same cycle, then one of those instructions will execute but the others will be silently dropped, leaving their `ResultReg` unchanged, so the `ResultReg` of each such `RDCFG` is `UnpredictableValue`. Accordingly, if software uses `RDCFG`, it must ensure that it does not do so from multiple threads simultaneously.

On Blackhole, software must ensure that the instruction(s) immediately after `RDCFG` are not trying to consume the GPR written by the `RDCFG` instruction. In _most_ cases, this applies to the one instruction after `RDCFG`, but it can apply to more than one instruction if there is contention for the GPR write. Such an instruction reads either the GPR's old value or the new one, so what it reads is `UnpredictableValue`. After issuing one or more `RDCFG` instructions, software is encouraged to use `STALLWAIT` to wait for the Configuration Unit to no longer be busy.

On Blackhole, software must also ensure that no [Scalar Unit (ThCon)](ScalarUnit.md) instruction which writes the same GPR is still executing when `RDCFG` starts, for example by placing a `STALLWAIT` with condition C0 and block mask B7 between the two. The thread can start `RDCFG` while an earlier `ADDDMAREG`, `SUBDMAREG`, `MULDMAREG`, `BITWOPDMAREG`, `SHIFTDMAREG` or `CMPDMAREG` is still executing, and the Scalar Unit's write to the GPR can then land after `RDCFG`'s, so the GPR ends up holding either the configuration value or the Scalar Unit's result: an `UnpredictableValue`. Inserting NOPs is not a reliable alternative.

On Quasar, the Configuration Unit and the Scalar Unit (ThCon) run side by side: if the thread's instruction right before `RDCFG` is an [`ADDDMAREG`](ADDDMAREG.md), [`SUBDMAREG`](SUBDMAREG.md), [`MULDMAREG`](MULDMAREG.md), [`BITWOPDMAREG`](BITWOPDMAREG.md), [`SHIFTDMAREG`](SHIFTDMAREG.md) or [`CMPDMAREG`](CMPDMAREG.md) writing the GPR that `RDCFG` writes, then that GPR ends up an `UnpredictableValue()`. A [`STALLWAIT`](STALLWAIT.md) that waits for the Scalar Unit and blocks every unit, placed between the two, avoids this.
