# MOP Expander

The Tensix frontend contains one so-called MOP Expander per Tensix thread (three on Wormhole and Blackhole, four on Quasar). Once appropriately configured, a MOP expander allows a single incoming `MOP` (macro-op) instruction to be expanded out to a long sequence of instructions (up to 32639 on Wormhole, and more on Blackhole and Quasar, which use wider iteration counts), though typical configuration might result in something more like 10 to 100 instructions.

The frontend _also_ contains a [Replay Expander](REPLAY.md) per Tensix thread, which serves a similar role to the MOP Expander, though the MOP Expander is typically used for repetitive looping instruction sequences, whereas the Replay Expander is typically used for linear non-looping sequences. The Replay Expander sits _after_ the MOP Expander in the frontend, so the MOP Expander can output [`REPLAY`](REPLAY.md) instructions as part of its looping sequence, and those `REPLAY` instructions will subsequently be expanded by the Replay Expander (the converse is not true; the expansion of a `REPLAY` instruction cannot contain `MOP` instructions). In either case, the expanders allow a RISCV core to push instructions at a rate of less than one instruction per cycle, but the Tensix backend to still receive one instruction per cycle per thread. This frees up the RISCV cores to perform other tasks, rather than having to spend every single cycle pushing a Tensix instruction.

## Instructions

The [`MOP`](MOP.md) and [`MOP_CFG`](MOP_CFG.md) instructions execute at the MOP Expander.

## Functional model

The MOP Expander sits at the start of the frontend of the Tensix coprocessor, before the Replay Expander. It is the sole place where `MOP` and `MOP_CFG` instructions are handled, and the only things it handles are `MOP` and `MOP_CFG` instructions. The behavior of the MOP Expander of Tensix thread `CurrentThread` can be described as a loop that takes each incoming instruction with `GetNextIncomingInstruction()` and passes instructions on to the Replay Expander with `Emit()`, using the state declared under [Configuration](#configuration):

```c
void MOPExpander() {
  for (;;) {
    Instruction Insn = GetNextIncomingInstruction();
    if (Insn.Opcode == MOP_CFG) {
      MaskHi[CurrentThread] = Insn.MaskHi;
    } else if (Insn.Opcode == MOP) {
      uint32_t Bank = 0;
      if (TTArchitecture == Quasar) {
        auto& Control = MopBankControl[CurrentThread];
        if (Control.SwControl) {
          Bank = Insn.Done;
        } else {
          Bank = Control.TensixBank;
          while (!Control.ReadReady[Bank]) {
            wait;
          }
        }
      }
      ExpandMOP(Insn.Bits, MaskHi[CurrentThread], MopCfg[CurrentThread][Bank]);
      if (TTArchitecture == Quasar && !MopBankControl[CurrentThread].SwControl && Insn.Done) {
        // Hand the bank back to RISCV
        auto& Control = MopBankControl[CurrentThread];
        Control.WriteReady[Bank] = true;
        Control.ReadReady[Bank] = false;
        Control.TensixBank = Bank ^ 1;
      }
    } else {
      Emit(Insn); // Just pass through everything other than MOP and MOP_CFG
    }
  }
}

void ExpandMOP(uint32_t Bits, uint32_t MaskHi, uint32_t MopCfg[9]) {
  if (Bits.Bit[23]) { // Template 1
    if (TTArchitecture == Quasar && Bits.Bits[21:19] != 0) {
      UnsupportedFunctionality(); // Bits 21 through 19 are not used by template 1
    }
    ExpandTemplate1(Bits, MopCfg);
  } else if (TTArchitecture == Quasar) {
    if (Bits.Bits[14:8] != 0) {
      UnsupportedFunctionality(); // Bits 14 through 8 are not used by template 0
    }
    ExpandTemplate0((MaskHi << 8) | (Bits & 0xFF), Bits.Bits[21:15], MopCfg);
  } else {
    ExpandTemplate0((MaskHi << 16) | (Bits & 0xFFFF), Bits.Bits[22:16], MopCfg);
  }
}

void ExpandTemplate0(uint32_t Mask, uint32_t Count1, uint32_t MopCfg[9]) {
  uint32_t Flags  = MopCfg[1];
  uint32_t InsnB  = MopCfg[2];
  uint32_t InsnA0 = MopCfg[3];
  uint32_t InsnA1 = MopCfg[4];
  uint32_t InsnA2 = MopCfg[5];
  uint32_t InsnA3 = MopCfg[6];
  uint32_t SkipA0 = MopCfg[7];
  uint32_t SkipB  = MopCfg[8];
  bool HasB    = Flags & 1;
  bool HasA123 = Flags & 2;
  uint32_t Iterations = Count1 + 1;
  for (unsigned i = 0; i < Iterations; ++i) {
    if ((Mask & 1) == 0) {
      Emit(InsnA0);
      if (HasA123) {
        Emit(InsnA1);
        Emit(InsnA2);
        Emit(InsnA3);
      }
      if (HasB) {
        Emit(InsnB);
      }
    } else {
      Emit(SkipA0);
      if (HasB) {
        Emit(SkipB);
      }
    }
    Mask >>= 1;
  }
}

void ExpandTemplate1(uint32_t Bits, uint32_t MopCfg[9]) {
  uint32_t OuterCount, InnerCount;
  if (TTArchitecture == Quasar) {
    OuterCount = MopCfg[0];
    InnerCount = MopCfg[1];
    uint10_t OuterOverride = (Bits.Bits[18:15] << 6) | Bits.Bits[14:9]; // instruction bits [18:15] and [14:9]
    if (OuterOverride) {
      OuterCount = OuterOverride;
    }
    uint9_t InnerOverride = Bits & 511; // instruction bits [8:0]
    if (InnerOverride) {
      InnerCount = InnerOverride;
    }
    if (OuterCount >= 1024 || InnerCount >= 1024) {
      NonContractualBehavior(); // Current silicon uses only the low 10 bits of each count
      OuterCount &= 1023;
      InnerCount &= 1023;
    }
  } else if (TTArchitecture == Blackhole) {
    if (MopCfg[0] >= 1024 || MopCfg[1] >= 1024) {
      NonContractualBehavior(); // Current silicon uses only the low 10 bits of each count
    }
    OuterCount = MopCfg[0] & 1023;
    InnerCount = MopCfg[1] & 1023;
    uint10_t OuterOverride = Bits.Bits[19:10]; // instruction bits [19:10]
    if (OuterOverride) {
      NonContractualBehavior(); // No known usage
      OuterCount = OuterOverride;
    }
    uint10_t InnerOverride = Bits & 1023; // instruction bits [9:0]
    if (InnerOverride) {
      NonContractualBehavior(); // No known usage
      InnerCount = InnerOverride;
    }
  } else {
    OuterCount = MopCfg[0] & 127;
    InnerCount = MopCfg[1] & 127;
  }
  uint32_t StartOp   = MopCfg[2];
  uint32_t EndOp0    = MopCfg[3];
  uint32_t EndOp1    = MopCfg[4];
  uint32_t LoopOp    = MopCfg[5];
  uint32_t LoopOp1   = MopCfg[6];
  uint32_t Loop0Last = MopCfg[7]; // Overrides LoopOp or LoopOp1 on last iteration of inner loop, if also last iteration of outer loop
  uint32_t Loop1Last = MopCfg[8]; // Overrides LoopOp or LoopOp1 on last iteration of inner loop, if not last iteration of outer loop
  uint32_t LoopOpFlip;
  if (IsNop(LoopOp1)) {
    LoopOpFlip = 0;
  } else {
    LoopOpFlip = LoopOp ^ LoopOp1; // Inner loop will alternate between the two instructions and will
    InnerCount *= 2;               // execute for twice as many iterations. It is expressed like this
                                   // because Loop0Last / Loop1Last override the last iteration.
  }
  if (TTArchitecture == Quasar) {
    if (IsNop(StartOp) && InnerCount == 0 && !IsNop(EndOp0)) {
      UnsupportedFunctionality(); // Hardware emits extra iterations here, much as on Blackhole
    }
    if (OuterCount == 0 || (IsNop(StartOp) && InnerCount == 0)) {
      UndefinedBehavior(); // The expansion is empty, so the MOP never retires (see RISCV TTSync)
    }
  } else if (IsNop(StartOp) && InnerCount == 0 && OuterCount != 0 && !(IsNop(EndOp0) && IsNop(EndOp1))) {
    NonContractualBehavior(); // No plausible utility
    // Hardware bugs: the expansion depends on FollowsMOP (see below), and the counts wrap.
    uint32_t Wrap = (TTArchitecture == Blackhole ? 1024 : 128);
    if (FollowsMOP) {
      // The inner loop runs Wrap times rather than zero times.
      InnerCount = IsNop(LoopOp1) ? Wrap : Wrap * 2;
      if (!IsNop(EndOp0) && OuterCount != 1) {
        // ...but only in the first iteration of the outer loop, which also skips EndOp0 and EndOp1.
        for (unsigned i = 0; i < InnerCount; ++i) {
          Emit(i != InnerCount - 1 ? LoopOp : Loop1Last);
          LoopOp ^= LoopOpFlip;
        }
        OuterCount -= 1;
        InnerCount = 0;
        FollowsMOP = false; // The remaining iterations are as if this MOP did not follow another.
      }
    }
    if (!FollowsMOP) {
      if (IsNop(EndOp0)) {
        OuterCount = 0; // Expands to nothing
      } else if (IsNop(EndOp1)) {
        OuterCount += 1;
      } else if (OuterCount == 1) {
        OuterCount += Wrap;
      }
    }
  }
  for (unsigned j = 0; j < OuterCount; ++j) {
    if (!IsNop(StartOp)) {
      Emit(StartOp);
    }
    for (unsigned i = 0; i < InnerCount; ++i) {
      if (i != InnerCount - 1) {
        Emit(LoopOp);
      } else if (j != OuterCount - 1) {
        Emit(Loop1Last);
      } else {
        Emit(Loop0Last);
      }
      LoopOp ^= LoopOpFlip;
    }
    if (!IsNop(EndOp0)) {
      Emit(EndOp0);
      if (!IsNop(EndOp1)) {
        Emit(EndOp1);
      }
    }
  }
}

bool IsNop(uint32_t Insn) {
  // This only recognizes plain NOP (opcode 0x02), not DMANOP nor SFPNOP.
  return Insn.Bits[31:24] == 0x02;
}
```

On Wormhole and Blackhole, `FollowsMOP` is `true` when this `MOP` reached the MOP Expander while the expansion of the previous `MOP` instruction (of either template) was still emitting instructions, so that its expansion starts straight after the last instruction of that one (see [Performance](#performance)), and `false` when it reached an idle MOP Expander. It only makes a difference to `MOP` instructions which are `NonContractualBehavior`.

For example, a template 0 `MOP` with `Count1` of 3, both `HasB` and `HasA123` set, and a `Mask` whose low four bits are `0b0100` emits, left to right and then top to bottom:

![](../../Diagrams/Out/MOP_Template0.svg)

A template 1 `MOP` with an `OuterCount` of 2 and an `InnerCount` of 3, `LoopOp1` a `NOP`, and none of `StartOp`, `EndOp0` and `EndOp1` a `NOP`, emits:

![](../../Diagrams/Out/MOP_Template1.svg)

## Configuration

There is one instance of `MopCfg` per Tensix thread (two on Quasar, called banks), and one `MaskHi` per Tensix thread:

```c
uint32_t MopCfg[TTArchitecture == Quasar ? 4 : 3][TTArchitecture == Quasar ? 2 : 1][9]; // [Tensix thread][bank][entry]; every entry is zero at reset
uint_t<TTArchitecture == Quasar ? 24 : 16> MaskHi[TTArchitecture == Quasar ? 4 : 3]; // Set by MOP_CFG; zero at reset
```

On Wormhole and Blackhole, RISCV T<sub>i</sub>'s [soft reset](../SoftReset.md#riscv-soft-reset) also sets every entry of `MopCfg[i]` back to zero, and `MaskHi[i]`, and nothing else of the expanders (thread i's Replay Expander is not reset; see [`REPLAY`](REPLAY.md)). This resets thread i alone, so software can reset some threads and not others: the other threads keep their `MopCfg` and `MaskHi`. A soft reset while thread i's MOP Expander is expanding a `MOP` is `NonContractualBehavior`; it has no known usage.

On Wormhole and Blackhole, each instance of `MopCfg` is mapped into the address space of one RISCV core as if it were `uint32_t[9]`, starting at address `TENSIX_MOP_CFG_BASE`, though the address range is **write-only**: attempting to read it from RISCV triggers `UndefinedBehavior`. RISCV T0 gets `MopCfg` for Tensix thread T0, RISCV T1 gets `MopCfg` for Tensix thread T1, and RISCV T2 gets `MopCfg` for Tensix thread T2. Quasar maps both banks; see [Configuration banks on Quasar](#configuration-banks-on-quasar). As per the above functional model, the meaning of each entry in `MopCfg` varies based on which template a `MOP` instruction requests:
||Template 0 usage|Template 1 usage|
|---|---|---|
|**`MopCfg[0]`**|Not used for anything|`OuterCount` (low seven bits on Wormhole; low ten bits on Blackhole and Quasar)|
|**`MopCfg[1]`**|`Flags` (low two bits only; `HasB` and `HasA123`)|`InnerCount` (low seven bits on Wormhole; low ten bits on Blackhole and Quasar)|
|**`MopCfg[2]`**|`InsnB` (only used if `HasB`)|`StartOp` (not used if it's a `NOP`)|
|**`MopCfg[3]`**|`InsnA0`|`EndOp0` (not used if it's a `NOP`)|
|**`MopCfg[4]`**|`InsnA1` (only used if `HasA123`)|`EndOp1` (not used if it's a `NOP` nor if `EndOp0` is a `NOP`)|
|**`MopCfg[5]`**|`InsnA2` (only used if `HasA123`)|`LoopOp`|
|**`MopCfg[6]`**|`InsnA3` (only used if `HasA123`)|`LoopOp1` (not used if it's a `NOP`)|
|**`MopCfg[7]`**|`SkipA0`|`Loop0Last`|
|**`MopCfg[8]`**|`SkipB` (only used if `HasB`)|`Loop1Last`|

Though the functional model shows `MopCfg` being sampled at the start of `ExpandTemplate0` / `ExpandTemplate1`, actual hardware (mostly) samples the values as required during the expansion process. On Wormhole and Blackhole, a write to `MopCfg[i]` while thread i's MOP Expander is expanding a `MOP` instruction, or has one queued before it, is therefore `UndefinedBehavior`: in practice the rest of that expansion, and the expansions of the queued `MOP` instructions, use the new instructions from wherever the write lands. [RISCV TTSync](../BabyRISCV/TTSync.md) can be used to wait for expansions to finish, and software is strongly encouraged to use it prior to writing new MOP Expander configuration.

A `MOP` or `MOP_CFG` instruction as one of the instructions in `MopCfg` (so that the MOP Expander emits it) is `UnsupportedFunctionality` on Quasar.

### Configuration banks on Quasar

On Quasar, RISCV T<sub>i</sub> has the MOP Expander configuration of Tensix thread T<sub>i</sub> at `MOP_CFG_BASE` (`0x0080E000`) in its own address space: the nine entries of `MopCfg[i][0]` at offsets `0x00` through `0x20`, those of `MopCfg[i][1]` at `0x30` through `0x50`, and `MOP_CONFIG` at `0x80`. The range is **write-only**, as on Wormhole and Blackhole: attempting to read it from RISCV triggers `UndefinedBehavior`. Which bank a store reaches and which bank a `MOP` reads are governed by per-thread state:

```c
struct MopBankControlState {
  bool    SwControl;     // MOP_CONFIG bit 1; false at reset: hardware bank control
  uint1_t TriscBank;     // The bank that RISCV stores reach under hardware bank control; 0 at reset
  uint1_t TensixBank;    // The bank that the next MOP reads under hardware bank control; 0 at reset
  bool    WriteReady[2]; // Whether RISCV can store to each bank; true at reset
  bool    ReadReady[2];  // Whether a MOP can read each bank; false at reset
};
MopBankControlState MopBankControl[4]; // [Tensix thread]; Quasar only
```

A store of `Value` by RISCV T<sub>i</sub> to `MOP_CFG_BASE + Offset` does:

```c
void MopCfgStore(uint32_t Thread, uint32_t Offset, uint32_t Value) {
  auto& Control = MopBankControl[Thread];
  while (!Control.SwControl && !Control.WriteReady[Control.TriscBank]) {
    wait; // The bank is still the MOP Expander's
  }
  if (Offset == 0x80) { // MOP_CONFIG
    if (Value.Bits[31:2] != 0) {
      UnsupportedFunctionality();
    }
    Control.SwControl = Value.Bit[1];
    if (Value.Bit[0] && !Control.SwControl) { // cfg_done: hand TriscBank over to the MOP Expander
      Control.WriteReady[Control.TriscBank] = false;
      Control.ReadReady[Control.TriscBank] = true;
      Control.TriscBank ^= 1;
    }
  } else if ((Offset & 3) == 0 && (Offset <= 0x20 || (Offset >= 0x30 && Offset <= 0x50))) {
    uint32_t Bank = Offset >= 0x30;
    uint32_t Index = (Offset - 0x30 * Bank) / 4;
    if (!Control.SwControl) {
      if (Bank == 1) {
        UndefinedBehavior(); // Under hardware bank control, software uses the bank 0 offsets
      }
      Bank = Control.TriscBank;
    }
    MopCfg[Thread][Bank][Index] = Value;
  } else {
    UnsupportedFunctionality();
  }
}
```

With hardware bank control (the reset state), software programs a bank through the bank 0 offsets, stores 1 to `MOP_CONFIG` (`cfg_done`) to hand that bank to the MOP Expander, and sets `Done` in the last `MOP` that uses it; the next store to the range then waits until that `MOP` has finished. A `MOP` with `Done` clear keeps its bank, so after two `cfg_done` stores with no `MOP` with `Done` set between them, both banks are the MOP Expander's, and the next store to the range waits forever. A `MOP` pushed before any `cfg_done` likewise waits forever. With software bank control, stores go to the bank their offset names and never wait, a `MOP` reads the bank its `Done` selects and never waits, and `cfg_done` does nothing.

On Quasar, RISCV T<sub>i</sub>'s soft reset, or a soft reset of only Tensix thread i's MOP Expander, discards the `MOP` instructions queued before thread i's MOP Expander and puts its configuration and bank control back as at reset:

```c
void MopSoftReset(uint32_t Thread) {
  auto& Control = MopBankControl[Thread];
  for (unsigned Bank = 0; Bank < 2; ++Bank) {
    for (unsigned i = 0; i < 9; ++i) {
      MopCfg[Thread][Bank][i] = 0;
    }
  }
  Control.SwControl = false;
  Control.TriscBank = 0;
  Control.TensixBank = 0;
  Control.WriteReady[0] = true;
  Control.WriteReady[1] = true;
  Control.ReadReady[0] = false;
  Control.ReadReady[1] = false;
  MaskHi[Thread] = 0;
}
```

This resets thread i alone, so software can reset some threads and not others. A soft reset while thread i's MOP Expander is expanding a `MOP` is `NonContractualBehavior`; it has no known usage. Thread i's Replay Expander is not reset (see [`REPLAY`](REPLAY.md)).

The following are `UndefinedBehavior` on Quasar, each because the hardware's timing decides what happens:
* A store to the range within two instructions after a store to `MOP_CONFIG`: it can act under the previous setting (right behind a `cfg_done`, reaching the bank just handed over without waiting). Software keeps at least two instructions between the two stores.
* Changing `SwControl` while the thread has a `MOP` that has been pushed but has not finished expanding.
* With software bank control, a store to a bank that a `MOP` which has been pushed but has not finished expanding reads.
* With hardware bank control, a `MOP` straight behind a `MOP` with `Done` set (no other instruction between the two in the instruction stream), pushed before the `cfg_done` that hands over its bank: if it is already queued before the MOP Expander when the first one finishes, it starts at once on the other bank, whether or not that bank was handed over, else it waits for the bank. Waiting for the MOP Expander to finish between the two pushes avoids this.
* With software bank control, a template 1 `MOP` straight behind a `MOP` that reads the other bank: if it is already queued before the MOP Expander when the first one finishes, it takes the loop counts it does not override, and whether `StartOp` is a `NOP`, from the other bank. This is defined only where the two banks agree on those (`MopCfg[0]` where the outer count isn't overridden, `MopCfg[1]` where the inner count isn't, and whether `MopCfg[2]` is a `NOP`), or where waiting for the MOP Expander to finish separates the two pushes.

A template 1 `MOP` whose expansion is empty is `UndefinedBehavior` on Quasar (see the functional model): the thread's RISCV keeps track of the `MOP` until the last instruction of its expansion, which never comes, and enough such `MOP`s stop the RISCV from pushing instructions at all.

## Performance

This section describes Wormhole and Blackhole.

While not processing `MOP` or `MOP_CFG` instructions, each MOP Expander can ingest one instruction per cycle and emit one instruction per cycle. When emitting instructions, the MOP Expander will resolve as much control flow as necessary to find the next `Emit` call, so the control flow is effectively free.

Upon receiving a `MOP` instruction, a MOP Expander will ingest the `MOP` instruction and then emit a different sequence of instructions, at a rate of one instruction per cycle, only slowing down if backpressured from downstream.

After expanding a `MOP` instruction, if the next instruction is _not_ a `MOP` instruction, there is a one cycle transition penalty during which the MOP Expander neither ingests nor emits anything. To ensure that the Tensix backend receives one instruction per cycle regardless of this penalty, at least one of the instructions emitted by the expander should be a `REPLAY` instruction which in turn needs to expand to at least two instructions.
