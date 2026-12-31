# `REG2FLOP` (Move from GPRs to ADCs or THCON configuration)

**Summary:** Move a value from GPRs to one of two places, depending on the mode:
* Bit 21 `1`: [move between 8 and 32 bits of a GPR to an ADC value](#moving-to-adcs), where it can subsequently be used for unpacker or packer address computations.
* Bits 21:20 `0b00`: [write to thread-agnostic backend configuration](#moving-to-thcon-configuration), but only for fields whose name starts with `THCON_`.

Quasar does not have this instruction.

**Backend execution unit:** [Scalar Unit (ThCon)](ScalarUnit.md)

## Syntax

```c
// Move to ADCs
TT_REG2FLOP(/* u2 */ SizeSel,
            2 + /* bool */ OverrideThread,
            /* u2 */ Shift8,
            /* u2 */ ThreadSel,
          ((/* u1 */ Channel) << 5) +
          ((/* u2 */ ADCSel) << 3) +
          ((/* bool */ Cr) << 2) +
            /* u2 */ XYZW,
            /* u6 */ InputReg)

// Move to THCON configuration
TT_REG2FLOP(/* u2 */ SizeSel, 0, 0, 0, /* u7 */ ThConCfgIndex, /* u6 */ InputReg)
```

## Encoding

Moving to ADCs; moving to THCON configuration:

![](../../Diagrams/Out/Bits32_REG2FLOP_ADC.svg)
![](../../Diagrams/Out/Bits32_REG2FLOP_Configuration.svg)

## Moving to ADCs

To instead move a constant to an ADC value, see `SETADC` or `SETADCXX` or `SETADCXY` or `SETADCZW`. This mode is `NonContractualBehavior`.

### Functional model

```c
NonContractualBehavior(); // No known usage
uint32_t Value = GPRs[CurrentThread][InputReg];
switch (SizeSel) {
case 0: // 128 bit (not valid)
  Value = 0;
  break;
case 1: // 32 bit
  if (Shift8 != 0) { Value = 0; }
  break;
case 2: // 16 bit
  if (Shift8 == 0) { Value &= 0xffff; }
  else if (Shift8 == 2) { Value >>= 16; }
  else { Value = 0; }
  break;
case 3: // 8 bit
  Value = Value.Bits(Shift8 * 8, 8);
  break;
}

uint2_t WhichThread = CurrentThread;
if (OverrideThread) {
  WhichThread = ThreadSel;
  if (WhichThread >= 3) { return; }
}
switch (ADCSel) {
case 0: ApplyTo(ADCs[WhichThread].Unpacker[0]); break;
case 1: ApplyTo(ADCs[WhichThread].Unpacker[1]); break;
case 2: ApplyTo(ADCs[WhichThread].Packers); break;
case 3: return;
}

void ApplyTo(ADC& ADC_) {
  auto& Ch = ADC_.Channel[Channel];
  switch (XYZW) {
  case 0: if (Cr) { Ch.X_Cr = Value; } else { Ch.X = Value; } break;
  case 1: if (Cr) { Ch.Y_Cr = Value; } else { Ch.Y = Value; } break;
  case 2: if (Cr) { Ch.Z_Cr = Value; } else { Ch.Z = Value; } break;
  case 3: if (Cr) { Ch.W_Cr = Value; } else { Ch.W = Value; } break;
  }
}
```

### Performance

This instruction usually takes two cycles, though on Wormhole it will take longer if [Configuration Unit](ConfigurationUnit.md) instructions (from any Tensix thread or any baby RISCV) are writing to THCON configuration. This is not a typo; it applies _even though_ this variant of `REG2FLOP` does not touch THCON configuration. The instruction occupies the [Scalar Unit (ThCon)](ScalarUnit.md) for the entire duration, and on Wormhole the issuing thread will be blocked from issuing subsequent instructions for the entire duration.

## Moving to THCON configuration

In most cases, the [`WRCFG`](WRCFG.md) instruction should be used instead, unless explicitly trying to avoid contention around the [Configuration Unit](ConfigurationUnit.md).

### Functional model

```c
if (TTArchitecture == Blackhole) {
  NonContractualBehavior(); // No known usage
}
if (ThConCfgIndex >= (GLOBAL_CFGREG_BASE_ADDR32 - THCON_CFGREG_BASE_ADDR32)) {
  // Can only write to backend configuration whose field name starts with THCON_.
  // See WRCFG for a similar instruction without this limitation.
  UndefinedBehavior();
}

uint1_t StateID = ThreadConfig[CurrentThread].CFG_STATE_ID_StateID;

if (SizeSel == 0) {
  NonContractualBehavior(); // No known usage
  // Four consecutive GPRs to four consecutive words
  for (unsigned i = 0; i < 4; ++i) {
    Config[StateID][THCON_CFGREG_BASE_ADDR32 + (ThConCfgIndex & ~3) + i] = GPRs[CurrentThread][(InputReg & ~3) + i];
  }
} else {
  if (SizeSel == 3) {
    NonContractualBehavior(); // No known usage
  }
  Config[StateID][THCON_CFGREG_BASE_ADDR32 + ThConCfgIndex] = GPRs[CurrentThread][InputReg];
}
```

### Performance

This instruction usually takes two cycles, though on Wormhole it will take longer if [Configuration Unit](ConfigurationUnit.md) instructions (from any Tensix thread or any baby RISCV) are contending for write bandwidth to THCON configuration. The instruction occupies the [Scalar Unit (ThCon)](ScalarUnit.md) for the entire duration, and on Wormhole the issuing thread will be blocked from issuing subsequent instructions for the entire duration.

### Instruction scheduling

Any kind of Tensix NOP instruction can fill a gap that a row below asks for, though plain `NOP` is conventional.

| Situation | Chips | Result | Avoided by |
|---|---|---|---|
| The instruction immediately after `REG2FLOP` consumes the configuration written by the `REG2FLOP` instruction, unless it is a `PACR` (below) | Wormhole | It reads either the old value or the new value of each configuration word it consumes: `UnpredictableValue` | A NOP instruction between them |
| An instruction after `REG2FLOP` consumes the configuration written by the `REG2FLOP` instruction, and no [`STALLWAIT`](STALLWAIT.md) with condition C0 between them holds it (`REG2FLOP` does not hold its thread: see [Scalar Unit](ScalarUnit.md)) | Blackhole | As above (e.g. an [`RDCFG`](RDCFG.md) of the word with one NOP between reads the old value) | A `STALLWAIT` with condition C0 and a block mask that holds the consuming instruction, between them; NOPs are not a reliable alternative |

On Wormhole, [`PACR`](PACR.md) is an exception: a `PACR` immediately after `REG2FLOP`, with or without `Flush`, sees the new value of any packer configuration the `REG2FLOP` wrote (e.g. `L1_Dest_addr`), as the `REG2FLOP` holds its thread until its write is done, and the packers read no configuration for a `PACR` before they accept it. In the other direction, a `PACR` before a `REG2FLOP` sees the old value even when the packers are still busy with earlier work, as the `REG2FLOP` can't start until the packers have accepted that `PACR`. So the usual way of moving the packers to their next tile, a `REG2FLOP` of `L1_Dest_addr` followed at once by a `PACR` with `Flush` and then the tile's `PACR`s, needs no NOP.

`ConfigUseAfterREG2FLOP` is the two rows as a function over the Wait Gate's instruction history, in the terms of the [Configuration Unit](ConfigurationUnit.md#instruction-scheduling): `Earlier` is the `REG2FLOP`, and `Later` an instruction issued after it, by the same thread or another, that consumes what it wrote. On Wormhole an instruction of another thread is after it as for [`WRCFG`](WRCFG.md#instruction-scheduling); on Blackhole a `STALLWAIT` on C0 in the `REG2FLOP`'s thread must hold the [`SEMPOST`](SEMPOST.md) or [`SEMGET`](SEMGET.md) that hands over to it.

```c
ConfigRace ConfigUseAfterREG2FLOP(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  if (TTArchitecture == Wormhole && Earlier.Opcode == REG2FLOP && Later.Opcode != PACR &&
      ConsumesConfig(Earlier, Later) && !InstructionsSinceAtLeast(Earlier, 1, Later)) {
    return LaterUnpredictable;
  }
  if (TTArchitecture == Blackhole && Earlier.Opcode == REG2FLOP && ConsumesConfig(Earlier, Later) &&
      !WaitedFor(Earlier, 0, Later)) {
    return LaterUnpredictable;
  }
  return InOrder;
}
```
