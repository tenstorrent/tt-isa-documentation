# `WRCFG` (Move from GPRs to thread-agnostic backend configuration)

**Summary:** Move either 32 or 128 bits from Tensix GPRs to thread-agnostic backend configuration. The current thread's `CFG_STATE_ID_StateID` determines which configuration bank is written to. This instruction cannot be used to write to `ThreadConfig` (see [`SETC16`](SETC16.md) for that).

**Backend execution unit:** [Configuration Unit](ConfigurationUnit.md)

On Quasar, there is a single configuration state, so `WRCFG` always writes `Config[0]`.

## Syntax

```c
TT_WRCFG(/* u6 */ InputReg, /* bool */ Is128Bit, /* u11 */ CfgIndex)
```

## Encoding

![](../../Diagrams/Out/Bits32_WRCFG.svg)

## Functional model

```c
if (CfgIndex >= (CFG_STATE_SIZE * 4)) {
  NonContractualBehavior();
  return; // Current silicon writes nothing and has no other effect (not architecturally guaranteed)
}

uint1_t StateID = 0; // Quasar has a single configuration state
if (TTArchitecture <= Blackhole) {
  StateID = ThreadConfig[CurrentThread].CFG_STATE_ID_StateID;
}

if (Is128Bit) {
  if ((CfgIndex & 3) != 0 || (InputReg & 3) != 0) {
    NonContractualBehavior(); // Current silicon ignores the low two bits of each (not architecturally guaranteed)
  }
  // Four consecutive GPRs to four consecutive words
  for (unsigned i = 0; i < 4; ++i) {
    Config[StateID][(CfgIndex & ~3) + i] = GPRs[CurrentThread][(InputReg & ~3) + i];
  }
} else {
  Config[StateID][CfgIndex] = GPRs[CurrentThread][InputReg];
}
```

Note that `CfgIndex` values line up exactly with the `Name_ADDR32` constants in `cfg_defines.h`, though be aware that the `// Registers for THREAD` section of `cfg_defines.h` is for indexing into `ThreadConfig` rather than `Config` (see [`SETC16`](SETC16.md) for that).

## Performance

This section describes Wormhole and Blackhole.

This instruction requires two cycles to execute, but is fully pipelined, so a `WRCFG` instruction can be started every cycle. The issuing thread is not blocked, so it can potentially start its next instruction (of any kind) during `WRCFG`'s 2nd cycle.

## Instruction scheduling

This section describes Wormhole and Blackhole, but for the last paragraph.

Software must ensure that the instruction immediately after `WRCFG` is not trying to consume the configuration written by the `WRCFG` instruction. A NOP instruction can be inserted to ensure this (any kind of Tensix NOP suffices, though plain `NOP` is conventional). An instruction right after `WRCFG` that does consume it reads either the old value or the new value of each configuration word it consumes, so what it reads is `UnpredictableValue`.

On Wormhole, if the consuming instruction is an unpacker instruction (e.g. `UNPACR`) and the configuration is one of the `THCON_` fields, then there need to be at least _two_ instructions between `WRCFG` and the consuming instruction; with only one between, it likewise reads either value.

On Wormhole, a `WRCFG` that changes the configuration a Matrix Unit (FPU) instruction reads when it starts executing (the `SrcA` and `SrcB` data formats and the other fields listed in [`RMWCIB`](RMWCIB.md#instruction-scheduling)) can reach a Matrix Unit instruction issued before it that is still waiting behind earlier Matrix Unit work, just as an `RMWCIB` can, so it needs the same `STALLWAIT` with block B7 and conditions C7 and C14 first.

On Quasar, the Configuration Unit and the Scalar Unit (ThCon) run side by side, and a GPR write by [`ADDDMAREG`](ADDDMAREG.md), [`SUBDMAREG`](SUBDMAREG.md), [`MULDMAREG`](MULDMAREG.md), [`BITWOPDMAREG`](BITWOPDMAREG.md), [`SHIFTDMAREG`](SHIFTDMAREG.md), [`CMPDMAREG`](CMPDMAREG.md) or [`RDCFG`](RDCFG.md) can land after a `WRCFG` right behind it has read that GPR: if either of the thread's two instructions before `WRCFG` writes a GPR that `WRCFG` reads (only the one right before, for `RDCFG`), with nothing in between that waits for the Scalar Unit, then the configuration words `WRCFG` writes are an `UnpredictableValue()`. A [`STALLWAIT`](STALLWAIT.md) that waits for the Scalar Unit and blocks every unit, placed between the two, avoids this; [`SETDMAREG`](SETDMAREG.md#setting-16-bits-of-one-gpr) has no such window.
