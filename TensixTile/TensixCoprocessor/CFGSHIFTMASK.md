# `CFGSHIFTMASK` (Mutate thread-agnostic backend configuration)

**Summary:** Mutate 32 bits of thread-agnostic backend configuration using one of the `SCRATCH_SEC[].val` configuration registers. The current thread's `CFG_STATE_ID_StateID` determines which configuration bank is written to. This instruction cannot be used to write to `ThreadConfig` (see [`SETC16`](SETC16.md) for that).

On Blackhole, only one form is supported: `MaskMode` 1, `AluMode` 3, `MaskWidth` 31 and `RotateAmt` 0, which adds a whole `SCRATCH_SEC[].val` to the configuration word. Any other value of these fields is `NonContractualBehavior`; it has no known usage. On Quasar, every form is supported, and there is a single configuration state, so `CFGSHIFTMASK` always writes `Config[0]`.

Wormhole does not have this instruction.

**Backend execution unit:** [Configuration Unit](ConfigurationUnit.md)

## Syntax

```c
TT_CFGSHIFTMASK(/* u1 */ MaskMode,
                /* u3 */ AluMode,
                /* u5 */ MaskWidth,
                /* u5 */ RotateAmt,
                /* u2 */ ScratchIndex,
                /* u8 */ CfgIndex)
```

On Quasar, the syntax is instead the following, with `CfgIndex` either `CfgIndexLow` (first form) or `256 + CfgIndexLow` (second form):

```c
TT_CFGSHIFTMASK(/* u8 */ CfgIndexLow, /* u1 */ MaskMode, /* u3 */ AluMode, /* u5 */ MaskWidth, /* u5 */ RotateAmt, /* u2 */ ScratchIndex)
TT_CFGSHIFTMASK_BUT_ALIAS_BIT_8_OF_CFG_REG_ADDR_WITH_LSB_OF_OPCODE(/* u8 */ CfgIndexLow, /* u1 */ MaskMode, /* u3 */ AluMode, /* u5 */ MaskWidth, /* u5 */ RotateAmt, /* u2 */ ScratchIndex)
```

## Encoding

![](../../Diagrams/Out/Bits32_CFGSHIFTMASK.svg)

On Quasar, the encoding differs: `ScratchIndex` is bits 1 and 0, `RotateAmt` bits 6 through 2, `MaskWidth` bits 11 through 7, `AluMode` bits 14 through 12, `MaskMode` bit 15 and `CfgIndexLow` bits 23 through 16, and the opcode in bits 31 through 24 is `0xBA`, or `0xBB` for the second form (whose opcode's lowest bit is bit 8 of `CfgIndex`).

## Functional model

```c
if (CfgIndex >= (CFG_STATE_SIZE * 4)) {
  NonContractualBehavior();
  return; // Current silicon writes nothing and has no other effect (not architecturally guaranteed)
}

if (TTArchitecture == Blackhole && (MaskMode != 1 || AluMode != 3 || MaskWidth != 31 || RotateAmt != 0)) {
  NonContractualBehavior(); // No known usage
}

uint32_t ScratchValue = Config.SCRATCH_SEC[ScratchIndex < 3 ? ScratchIndex : CurrentThread].val;
uint32_t MaskValue = (2u << MaskWidth) - 1u;
ScratchValue = std::rotr(ScratchValue & MaskValue, RotateAmt);

uint1_t StateID = 0; // Quasar has a single configuration state
if (TTArchitecture <= Blackhole) {
  StateID = ThreadConfig[CurrentThread].CFG_STATE_ID_StateID;
}
uint32_t CfgValue = Config[StateID][CfgIndex];
if (MaskMode == 0) { CfgValue &= ~std::rotr(MaskValue, RotateAmt); }
switch (AluMode) {
case 0: CfgValue |=  ScratchValue; break;
case 1: CfgValue &=  ScratchValue; break;
case 2: CfgValue ^=  ScratchValue; break;
case 3: CfgValue +=  ScratchValue; break;
case 4: CfgValue |= ~ScratchValue; break;
case 5: CfgValue &= ~ScratchValue; break;
case 6: CfgValue ^= ~ScratchValue; break;
case 7: CfgValue -=  ScratchValue; break;
}
Config[StateID][CfgIndex] = CfgValue;
```

Note that `CfgIndex` values line up exactly with the `Name_ADDR32` constants in `cfg_defines.h`, though be aware that the `// Registers for THREAD` section of `cfg_defines.h` is for indexing into `ThreadConfig` rather than `Config` (see [`SETC16`](SETC16.md) for that).

## Performance

This section describes Blackhole.

This instruction requires two cycles to execute, and is not pipelined, so a `CFGSHIFTMASK` instruction can only be started every other cycle. The issuing thread is not blocked, so it can potentially start its next instruction (of any kind) during `CFGSHIFTMASK`'s 2nd cycle.

## Instruction scheduling

This section describes Blackhole.

| Situation | Chips | Result | Avoided by |
|---|---|---|---|
| The instruction immediately after `CFGSHIFTMASK` consumes the configuration written by the `CFGSHIFTMASK` instruction, and is not a Configuration Unit instruction (the Configuration Unit inserts an idle cycle before one, which then reads the new value) | Blackhole | It reads either the old value or the new value of each configuration word it consumes: `UnpredictableValue` | A NOP instruction between them (any kind of Tensix NOP, though plain `NOP` is conventional) |

`ConfigUseAfterCFGSHIFTMASK` is the row as a function over the Wait Gate's instruction history, in the terms of the [Configuration Unit](ConfigurationUnit.md#instruction-scheduling): `Earlier` is the `CFGSHIFTMASK`, and `Later` an instruction issued after it, by the same thread or another, that consumes what it wrote; an instruction of another thread is after it as for [`WRCFG`](WRCFG.md#instruction-scheduling).

```c
ConfigRace ConfigUseAfterCFGSHIFTMASK(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  if (TTArchitecture == Blackhole && Earlier.Opcode == CFGSHIFTMASK && BlockMaskBits(Later.Opcode) != 0x080 &&
      ConsumesConfig(Earlier, Later) && !InstructionsSinceAtLeast(Earlier, 1, Later)) {
    return LaterUnpredictable;
  }
  return InOrder;
}
```
