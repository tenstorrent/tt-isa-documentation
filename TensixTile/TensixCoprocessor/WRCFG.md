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

Any kind of Tensix NOP instruction can fill a gap of instructions that a row below asks for, though plain `NOP` is conventional.

| Situation | Chips | Result | Avoided by |
|---|---|---|---|
| The instruction immediately after `WRCFG` consumes the configuration written by the `WRCFG` instruction | Wormhole, Blackhole | It reads either the old value or the new value of each configuration word it consumes: `UnpredictableValue` | A NOP instruction between them |
| An unpacker instruction (e.g. `UNPACR`) consumes configuration that `WRCFG` writes (such as the `THCON_` fields), with only one instruction between them | Wormhole | As above | At least _two_ instructions between `WRCFG` and the consuming instruction |
| An unpacker instruction (e.g. [`UNPACR_TILE`](UNPACR_TILE.md)) right after `WRCFG` consumes configuration that the `WRCFG` writes (such as a word of a [buffer descriptor](BufferDescriptors.md)) | Quasar | As in the first row | A NOP instruction between them |
| `WRCFG` changes the configuration a Matrix Unit (FPU) instruction reads when it starts executing (the `SrcA` and `SrcB` data formats and the other fields listed in [`RMWCIB`](RMWCIB.md#instruction-scheduling)) and reaches a Matrix Unit instruction issued before it that is still waiting behind earlier Matrix Unit work | Wormhole | As for an `RMWCIB` | `STALLWAIT` with block B7 and conditions C7 and C14 first, as for `RMWCIB` |
| Either of the thread's two instructions before `WRCFG` (only the one right before, for `RDCFG`) writes a GPR that `WRCFG` reads, with nothing in between that waits for the Scalar Unit: [`ADDDMAREG`](ADDDMAREG.md), [`SUBDMAREG`](SUBDMAREG.md), [`MULDMAREG`](MULDMAREG.md), [`BITWOPDMAREG`](BITWOPDMAREG.md), [`SHIFTDMAREG`](SHIFTDMAREG.md), [`CMPDMAREG`](CMPDMAREG.md) or [`RDCFG`](RDCFG.md) | Quasar | The Configuration Unit and the Scalar Unit (ThCon) run side by side, and the GPR write can land after `WRCFG` has read that GPR: the configuration words `WRCFG` writes are an `UnpredictableValue()` | A [`STALLWAIT`](STALLWAIT.md) that waits for the Scalar Unit and blocks every unit, placed between the two; [`SETDMAREG`](SETDMAREG.md#setting-16-bits-of-one-gpr) has no such window |

`ConfigUseAfterWRCFG` is the first two rows on Wormhole and Blackhole, and the third on Quasar, as a function over the Wait Gate's instruction history, in the terms of the [Configuration Unit](ConfigurationUnit.md#instruction-scheduling): `Earlier` is the `WRCFG`, and `Later` an instruction issued after it, by the same thread or another, that consumes what it wrote. An instruction of another thread is after it only once a [`SEMWAIT`](SEMWAIT.md) that holds the instruction has seen a [`SEMPOST`](SEMPOST.md) (or, waiting at the semaphore's maximum, a [`SEMGET`](SEMGET.md)) issued after the `WRCFG` by its thread; that thread's instructions up to and including that `SEMPOST` or `SEMGET` count as the gap. The fourth row is [`ConfigWriteAfterMatrixUnit`](RMWCIB.md#instruction-scheduling).

```c
ConfigRace ConfigUseAfterWRCFG(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  if (TTArchitecture == Quasar) {
    if (Earlier.Opcode == WRCFG && BlockMaskBits(Later.Opcode) == 0x009 && ConsumesConfig(Earlier, Later) &&
        !InstructionsSinceAtLeast(Earlier, 1, Later)) {
      return LaterUnpredictable;
    }
    return InOrder;
  }
  if (Earlier.Opcode == WRCFG && ConsumesConfig(Earlier, Later) && !InstructionsSinceAtLeast(Earlier, 1, Later)) {
    return LaterUnpredictable;
  }
  if (TTArchitecture == Wormhole && Earlier.Opcode == WRCFG && BlockMaskBits(Later.Opcode) == 0x009 &&
      ConsumesConfig(Earlier, Later) && !InstructionsSinceAtLeast(Earlier, 2, Later)) {
    return LaterUnpredictable;
  }
  return InOrder;
}
```

On Quasar, `WRCFGAfterGPRWrite` is the fifth row as a function over the Wait Gate's instruction history: `Earlier` writes a GPR, `Later` is the `WRCFG`.

```c
ConfigRace WRCFGAfterGPRWrite(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  if (TTArchitecture == Quasar) {
    if (Earlier.Opcode in {ADDDMAREG, SUBDMAREG, MULDMAREG, BITWOPDMAREG, SHIFTDMAREG, CMPDMAREG} &&
        ReadsGprOf(Earlier, Later) && InstructionsBetween(Earlier, Later) < 2 &&
        !StallWaitBlockingAllBetween(Earlier, 0, Later)) {
      return LaterUnpredictable;
    }
    if (Earlier.Opcode == RDCFG && ReadsGprOf(Earlier, Later) && RightBehind(Earlier, Later)) {
      return LaterUnpredictable;
    }
  }
  return InOrder;
}
```
