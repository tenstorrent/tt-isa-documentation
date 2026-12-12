# MOP Expander

The Tensix frontend contains one so-called MOP Expander per Tensix thread. Once appropriately configured, a MOP expander allows a single incoming `MOP` (macro-op) instruction to be expanded out to a long sequence of instructions (up to 32639 on Wormhole, and more on Blackhole, which uses wider iteration counts), though typical configuration might result in something more like 10 to 100 instructions.

The frontend _also_ contains a [Replay Expander](REPLAY.md) per Tensix thread, which serves a similar role to the MOP Expander, though the MOP Expander is typically used for repetitive looping instruction sequences, whereas the Replay Expander is typically used for linear non-looping sequences. The Replay Expander sits _after_ the MOP Expander in the frontend, so the MOP Expander can output [`REPLAY`](REPLAY.md) instructions as part of its looping sequence, and those `REPLAY` instructions will subsequently be expanded by the Replay Expander (the converse is not true; the expansion of a `REPLAY` instruction cannot contain `MOP` instructions). In either case, the expanders allow a RISCV core to push instructions at a rate of less than one instruction per cycle, but the Tensix backend to still receive one instruction per cycle per thread. This frees up the RISCV cores to perform other tasks, rather than having to spend every single cycle pushing a Tensix instruction.

## Instructions

The [`MOP`](MOP.md) and [`MOP_CFG`](MOP_CFG.md) instructions execute at the MOP Expander.

## Functional model

The MOP Expander sits at the start of the frontend of the Tensix coprocessor, before the Replay Expander. It is the sole place where `MOP` and `MOP_CFG` instructions are handled, and the only things it handles are `MOP` and `MOP_CFG` instructions. The behavior of the MOP Expander can be described as a loop that takes each incoming instruction with `GetNextIncomingInstruction()` and passes instructions on to the Replay Expander with `Emit()`:

```c
void MOPExpander(uint32_t MopCfg[9]) { // MopCfg is per-thread state
  uint16_t MaskHi = 0; // This is per-thread state, as there's an expander per thread
  for (;;) {
    Instruction Insn = GetNextIncomingInstruction();
    if (Insn.Opcode == MOP_CFG) {
      MaskHi = Insn.MaskHi;
    } else if (Insn.Opcode == MOP) {
      if (Insn.Template == 0) {
        ExpandTemplate0((uint32_t(MaskHi) << 16) + Insn.MaskLo, Insn.Count1, MopCfg);
      } else {
        ExpandTemplate1(Insn, MopCfg);
      }
    } else {
      Emit(Insn); // Just pass through everything other than MOP and MOP_CFG
    }
  }
}

void ExpandTemplate0(uint32_t Mask, unsigned Count1, uint32_t MopCfg[9]) {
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
  for (unsigned i = 0; i < Count1 + 1; ++i) {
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

void ExpandTemplate1(Instruction Insn, uint32_t MopCfg[9]) {
  unsigned OuterCount, InnerCount;
  if (TTArchitecture == Blackhole) {
    OuterCount = MopCfg[0] & 1023;
    InnerCount = MopCfg[1] & 1023;
    if (uint10_t OuterOverride = (Insn.Bits >> 10) & 1023) { // instruction bits [19:10]
      NonContractualBehavior(); // No known usage
      OuterCount = OuterOverride;
    }
    if (uint10_t InnerOverride = Insn.Bits & 1023) { // instruction bits [9:0]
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
  if (IsNop(StartOp) && InnerCount == 0 && OuterCount != 0 && !(IsNop(EndOp0) && IsNop(EndOp1))) {
    NonContractualBehavior(); // No plausible utility
    // Hardware bugs: the expansion depends on FollowsMOP (see below), and the counts wrap.
    unsigned Wrap = (TTArchitecture == Blackhole ? 1024 : 128);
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
  return (Insn >> 24) == 0x02;
}
```

`FollowsMOP` is `true` when this `MOP` reached the MOP Expander while the expansion of the previous `MOP` instruction (of either template) was still emitting instructions, so that its expansion starts straight after the last instruction of that one (see [Performance](#performance)), and `false` when it reached an idle MOP Expander. It only makes a difference to `MOP` instructions which are `NonContractualBehavior`.

## Configuration

There is one instance of `MopCfg` per Tensix thread:

```c
uint32_t MopCfg[3][9]; // [Tensix thread][entry]; every entry is zero at reset
```

RISCV T<sub>i</sub>'s [soft reset](../SoftReset.md#riscv-soft-reset) also sets every entry of `MopCfg[i]` back to zero, and thread i's `MaskHi` (from [`MOP_CFG`](MOP_CFG.md)). Software resets RISCV T0, T1 and T2 together; a soft reset of only some of them, leaving the others' `MopCfg` and `MaskHi` as they were, is `NonContractualBehavior`; it has no known usage.

Each instance of `MopCfg` is mapped into the address space of one RISCV core as if it were `uint32_t[9]`, starting at address `TENSIX_MOP_CFG_BASE`, though the address range is **write-only**: attempting to read it from RISCV triggers `UndefinedBehavior`. RISCV T0 gets `MopCfg` for Tensix thread T0, RISCV T1 gets `MopCfg` for Tensix thread T1, and RISCV T2 gets `MopCfg` for Tensix thread T2. As per the above functional model, the meaning of each entry in `MopCfg` varies based on which template a `MOP` instruction requests:
||Template 0 usage|Template 1 usage|
|---|---|---|
|**`MopCfg[0]`**|Not used for anything|`OuterCount` (low seven bits on Wormhole; low ten bits on Blackhole)|
|**`MopCfg[1]`**|`Flags` (low two bits only; `HasB` and `HasA123`)|`InnerCount` (low seven bits on Wormhole; low ten bits on Blackhole)|
|**`MopCfg[2]`**|`InsnB` (only used if `HasB`)|`StartOp` (not used if it's a `NOP`)|
|**`MopCfg[3]`**|`InsnA0`|`EndOp0` (not used if it's a `NOP`)|
|**`MopCfg[4]`**|`InsnA1` (only used if `HasA123`)|`EndOp1` (not used if it's a `NOP` nor if `EndOp0` is a `NOP`)|
|**`MopCfg[5]`**|`InsnA2` (only used if `HasA123`)|`LoopOp`|
|**`MopCfg[6]`**|`InsnA3` (only used if `HasA123`)|`LoopOp1` (not used if it's a `NOP`)|
|**`MopCfg[7]`**|`SkipA0`|`Loop0Last`|
|**`MopCfg[8]`**|`SkipB` (only used if `HasB`)|`Loop1Last`|

On Blackhole, a template 1 `MOP` instruction can additionally override the `MopCfg`-sourced `OuterCount` and `InnerCount` using instruction bits [19:10] and [9:0] respectively (a non-zero field overrides the corresponding count); see the functional model. These override fields have no known usage, and are therefore `NonContractualBehavior`.

Though the functional model shows `MopCfg` being sampled at the start of `ExpandTemplate0` / `ExpandTemplate1`, actual hardware (mostly) samples the values as required during the expansion process. As such, software should not change `MopCfg` while an expansion is in progress. [RISCV TTSync](../BabyRISCV/TTSync.md) can be used to wait for expansions to finish, and software is strongly encouraged to use it prior to writing new MOP Expander configuration.

## Performance

While not processing `MOP` or `MOP_CFG` instructions, each MOP Expander can ingest one instruction per cycle and emit one instruction per cycle. When emitting instructions, the MOP Expander will resolve as much control flow as necessary to find the next `Emit` call, so the control flow is effectively free.

Upon receiving a `MOP` instruction, a MOP Expander will ingest the `MOP` instruction and then emit a different sequence of instructions, at a rate of one instruction per cycle, only slowing down if backpressured from downstream.

After expanding a `MOP` instruction, if the next instruction is _not_ a `MOP` instruction, there is a one cycle transition penalty during which the MOP Expander neither ingests nor emits anything. To ensure that the Tensix backend receives one instruction per cycle regardless of this penalty, at least one of the instructions emitted by the expander should be a `REPLAY` instruction which in turn needs to expand to at least two instructions.
