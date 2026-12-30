# `REPLAY` (Record or replay sequence of instructions)

**Summary:** Causes the next several Tensix instructions to be stored to the replay buffer instead of (or as well as) being executed, or expands to several Tensix instructions previously stored in the replay buffer. On Quasar, the replay buffer can be split into two banks, each with a mutex for handing the bank over to RISCV, and RISCV can also access the replay buffer directly.

**Frontend execution unit:** Replay Expander

## Syntax

```c
TT_REPLAY(/* u5 */ Index, /* u6 */ Count, /* u1 */ Exec, /* u1 */ Load)
```

On Quasar, the syntax is instead:

```c
TT_REPLAY(/* u10 */ Index, /* u10 */ Count, /* u1 */ Last, /* u1 */ SetMutex, /* u1 */ Exec, /* u1 */ Load)
```

## Encoding

![](../../Diagrams/Out/Bits32_REPLAY.svg)

On Quasar, `Index` and `Count` are wider, and `Last` and `SetMutex` are added, giving this encoding:

![](../../Diagrams/Out/Bits32_REPLAY_Quasar.svg)

## Functional model

The Replay Expander sits in the frontend of the Tensix coprocessor, after the MOP Expander and before the Wait Gate. It is the sole place where `REPLAY` instructions are handled, and the only thing it handles is `REPLAY` instructions. The behavior of the Replay Expander can be described as a loop that takes each incoming instruction with `GetNextIncomingInstruction()` and passes instructions on to the Wait Gate with `Emit()`:

```c
// [Tensix thread][entry]: there's an expander per thread. Blackhole sets every entry of ReplayBuffer to zero at reset;
// Wormhole and Quasar do not reset them. Wormhole and Blackhole have 32 entries per thread; Quasar has ReplayDepth(Thread).
Instruction ReplayBuffer[TTArchitecture == Quasar ? 4 : 3][64];
bool Recorded[TTArchitecture == Quasar ? 4 : 3][64]; // Whether each entry has been written since reset; false at reset

void ReplayExpander() {
  for (;;) {
    Instruction Insn = GetNextIncomingInstruction();
    if (Insn.Opcode != REPLAY) {
      Emit(Insn);
      continue;
    }
    if (TTArchitecture == Quasar) {
      QuasarReplay(Insn.Index, Insn.Count, Insn.Last, Insn.SetMutex, Insn.Exec, Insn.Load);
    } else {
      WormholeBlackholeReplay(Insn.Bits, Insn.Index, Insn.Count, Insn.Exec, Insn.Load);
    }
  }
}

void WormholeBlackholeReplay(uint32_t Bits, uint5_t Index, uint6_t CountField, bool Exec, bool Load) {
  if ((Bits & 0x00F83C0C) != 0 || (Exec && !Load)) {
    // Current silicon ignores bits 2-3, 10-13 and 19-23, and Exec without Load (not architecturally guaranteed)
    NonContractualBehavior();
  }
  uint32_t Count = CountField;
  if (Count == 0) {
    // Current silicon treats a Count of 0 as 32 on Wormhole and as 64 on Blackhole (not architecturally guaranteed)
    NonContractualBehavior();
    Count = TTArchitecture == Wormhole ? 32 : 64;
  }
  if (TTArchitecture == Wormhole && Count > 32) {
    if (Count == 33 && !Load) {
      UndefinedBehavior(); // Current silicon emits either 33 instructions or 1, depending on timing
    }
    NonContractualBehavior(); // Current silicon uses only the low 5 bits of Count (not architecturally guaranteed)
    Count -= 32;
  }
  if (Index + Count > 32) {
    NonContractualBehavior(); // Current silicon wraps Index + i around modulo 32 (not architecturally guaranteed)
  }
  if (Load) {
    for (unsigned i = 0; i < Count; ++i) {
      Instruction Loaded = GetNextIncomingInstruction();
      if (Loaded.Opcode == REPLAY) {
        UndefinedBehavior(); // A REPLAY cannot be one of the instructions loaded
      }
      ReplayBuffer[CurrentThread][(Index + i) % 32] = Loaded;
      Recorded[CurrentThread][(Index + i) % 32] = true;
      if (Exec) {
        Emit(Loaded);
      }
    }
  } else {
    for (unsigned i = 0; i < Count; ++i) {
      if (!Recorded[CurrentThread][(Index + i) % 32]) {
        UndefinedBehavior(); // The entry holds zero (Blackhole), which is not an instruction, or an arbitrary value (Wormhole)
      }
      Emit(ReplayBuffer[CurrentThread][(Index + i) % 32]);
    }
  }
}
```

On Quasar, each `REPLAY` is handled by `QuasarReplay`:

```c
struct ReplayBankState {
  bool    Banked;     // Whether the buffer is split into two banks; true at reset, except false for thread T0
  uint1_t WriteBank;  // The bank that a REPLAY with Load set records into; 0 at reset
  uint1_t ReadBank;   // The bank that a REPLAY with Load clear replays from; 0 at reset
  uint1_t MmioBank;   // The bank that RISCV's accesses to entries reach; 0 at reset
  bool    Mutex[2];   // Whether each bank has been handed over to RISCV; false at reset
  bool    Enabled;    // Whether replay execution is enabled; false at reset (see below)
};
ReplayBankState ReplayBanks[4]; // [Tensix thread]; Quasar only. WriteBank, ReadBank, MmioBank and Mutex[1] stay 0 while unbanked
// RISCV T<i>'s soft reset leaves ReplayBuffer[i], Recorded[i] and ReplayBanks[i] as they were

uint32_t ReplayDepth(uint32_t Thread) {
  return Thread.Bit[0] ? 64 : 32; // T0 and T2 have 32 entries, T1 and T3 have 64
}

void QuasarReplay(uint10_t Index, uint10_t Count, bool Last, bool SetMutex, bool Exec, bool Load) {
  auto& State = ReplayBanks[CurrentThread];
  uint32_t Depth = ReplayDepth(CurrentThread);
  uint32_t Start = Index & (Depth - 1);
  uint32_t Length = Count & (2 * Depth - 1);
  if ((Index & ~(Depth - 1)) != 0 || (Count & ~(2 * Depth - 1)) != 0 || (Exec && !Load) || (Last && !State.Banked)) {
    NonContractualBehavior(); // Current silicon ignores these bits
  }
  uint32_t BankSize = State.Banked ? Depth / 2 : Depth;
  if (State.Banked && Start >= BankSize) {
    NonContractualBehavior(); // Current silicon ignores the top bit of Start, as the bank replaces it
  }
  uint32_t Offset = Start % BankSize;
  if (Length == 0 || Offset + Length > BankSize) {
    UndefinedBehavior(); // Current silicon continues into the next bank, or wraps around the buffer
  }
  uint32_t Bank = !State.Banked ? 0 : Load ? State.WriteBank : State.ReadBank;
  uint32_t First = Bank * BankSize + Offset;
  if (!Load && !State.Enabled) {
    UndefinedBehavior(); // Current silicon passes the REPLAY itself on, and the thread executes nothing more
  }
  // Unbanked, Mutex[0] guards only REPLAYs that start in the lower half of the buffer
  while (State.Mutex[Bank] && (State.Banked || Offset < Depth / 2)) {
    wait;
  }
  if (Load) {
    for (unsigned i = 0; i < Length; ++i) {
      Instruction Loaded = GetNextIncomingInstruction();
      if (Loaded.Opcode == REPLAY) {
        UndefinedBehavior(); // A REPLAY cannot be one of the instructions loaded
      }
      ReplayBuffer[CurrentThread][First + i] = Loaded;
      Recorded[CurrentThread][First + i] = true;
      if (Exec) {
        Emit(Loaded);
      }
    }
    State.Enabled = true;
  } else {
    for (unsigned i = 0; i < Length; ++i) {
      if (!Recorded[CurrentThread][First + i]) {
        UndefinedBehavior(); // The entry holds an arbitrary value
      }
      Emit(ReplayBuffer[CurrentThread][First + i]);
    }
  }
  if (SetMutex) {
    State.Mutex[Bank] = true; // Hand the bank over to RISCV
  }
  if (Last && State.Banked) {
    if (Load) {
      State.WriteBank ^= 1;
    } else {
      State.ReadBank ^= 1;
    }
  }
}
```

Replay execution is enabled, and stays enabled until reset, once either a `REPLAY` with `Load` set has completed, or RISCV has stored a value with bit 0 clear to any of the thread's mutex words, even one that changes nothing, such as mutex 1 of an unbanked buffer (see [RISCV access on Quasar](#riscv-access-on-quasar)). So software can fill the buffer with stores and enable it with such a store, without a `REPLAY` with `Load` set. A `REPLAY` with `Load` clear that reaches the Replay Expander before then is `UndefinedBehavior`: on current hardware the thread executes nothing more, even once replay is enabled.

A bank whose `Mutex` is set belongs to RISCV until RISCV clears the mutex (see [RISCV access on Quasar](#riscv-access-on-quasar)); nothing else clears it. While it is set, a `REPLAY` that starts in that bank waits, and every later instruction of the thread waits behind it, so a thread that never gets its mutex cleared never moves again.

On Blackhole, a `REPLAY` with `Load` set and `Exec` clear is further restricted by the tracking of in-flight instructions pushed by RISCV T0 / T1 / T2; see [Push Tensix Instruction](../BabyRISCV/PushTensixInstruction.md).

## Instruction scheduling

This section describes Quasar.

The functional model's order is what software sees, except in the cases below, each `UndefinedBehavior` because the hardware's timing decides the outcome. In each, "while a `REPLAY` with `Load` clear may still be running" means from that `REPLAY` through any `REPLAY`s with `Load` set and `Exec` clear that follow it and the instructions they load, with no other instruction between them reaching the Replay Expander, and until the thread's RISCV learns through [`CoprocessorDoneCheck`](../BabyRISCV/TTSync.md) that every instruction it pushed before had drained:
* A `REPLAY` with `Load` set and `Exec` clear, starting in the bank that a `REPLAY` with `Load` clear and `SetMutex` set hands over, while that `REPLAY` may still be running: it records into the bank at once if it arrives before that `REPLAY` has finished, and waits for the mutex if after.
* A `REPLAY` with `Load` set and `Exec` set while a `REPLAY` with `Load` clear may still be running: if it arrives before that `REPLAY` has finished, that `REPLAY` does not emit the rest of its instructions (a hardware bug).

`ReplayAfterReplay` is these two cases as a function over the Replay Expander's input, `ExpanderInput`, returning a `ReplayRace`, with `StartsInHandedOverBank` saying whether a `REPLAY` with `Load` set starts in the bank that an earlier `REPLAY` hands over:

```c
struct ExpanderInstruction {
  uint2_t Thread;
  uint32_t Index;  // ExpanderInput[Thread][Index] is this entry
  uint8_t Opcode;
  bool Load;       // A REPLAY's Load
  bool Exec;       // A REPLAY's Exec
  bool SetMutex;   // A REPLAY's SetMutex
  bool Loaded;     // One of the Count instructions that a REPLAY with Load set takes
  bool AfterDrain; // Between the previous entry and this one, the thread's RISCV learned through CoprocessorDoneCheck
                   // that every earlier entry had drained: set on the first entry after such a drain only
  uint1_t Bank;    // A REPLAY's Bank in QuasarReplay: the bank it uses, and the mutex it waits on or sets
  bool Guarded;    // A REPLAY that waits on Mutex[Bank]: any when banked, one starting in the lower half when unbanked
};

// Per thread, every instruction in the order it reached the thread's Replay Expander, oldest first
ExpanderInstruction ExpanderInput[4][];

// Whether the REPLAY Later, with Load set, starts in the bank that the REPLAY Earlier hands over. Unbanked, Earlier
// hands over the lower half, wherever it starts, and a REPLAY that starts in the upper half never waits.
bool StartsInHandedOverBank(const ExpanderInstruction& Earlier, const ExpanderInstruction& Later) {
  return Earlier.Opcode == REPLAY && Later.Load && Later.Guarded && Later.Bank == Earlier.Bank;
}

// Between(A, B) is ExpanderInput[A.Thread][A.Index + 1] to ExpanderInput[A.Thread][B.Index - 1], empty across threads.
auto Between(const ExpanderInstruction& A, const ExpanderInstruction& B);

// Whether the REPLAY Earlier, with Load clear, may still be running when Later reaches the Replay Expander:
// every instruction between them is a REPLAY with Load set and Exec clear, or one that such a REPLAY loads, and
// RISCV learned of no drain after Earlier.
bool ReplayMayStillBeRunning(const ExpanderInstruction& Earlier, const ExpanderInstruction& Later) {
  return Earlier.Thread == Later.Thread && Earlier.Opcode == REPLAY && !Earlier.Load && Earlier.Index < Later.Index &&
         !Later.AfterDrain &&
         All(Between(Earlier, Later), x => !x.AfterDrain && (x.Loaded || (x.Opcode == REPLAY && x.Load && !x.Exec)));
}

enum ReplayRace : uint1_t {
  InOrder,       // As if Earlier finished before Later started
  RaceUndefined, // UndefinedBehavior: the hardware's timing decides the outcome
};

ReplayRace ReplayAfterReplay(const ExpanderInstruction& Earlier, const ExpanderInstruction& Later) {
  if (TTArchitecture == Quasar) {
    if (Earlier.Opcode == REPLAY && !Earlier.Load && Earlier.SetMutex && Later.Opcode == REPLAY && Later.Load &&
        !Later.Exec && StartsInHandedOverBank(Earlier, Later) && ReplayMayStillBeRunning(Earlier, Later)) {
      return RaceUndefined;
    }
    if (Earlier.Opcode == REPLAY && !Earlier.Load && Later.Opcode == REPLAY && Later.Load && Later.Exec &&
        ReplayMayStillBeRunning(Earlier, Later)) {
      return RaceUndefined;
    }
  }
  return InOrder;
}
```

RISCV keeps track of the Tensix instructions it pushes, so that its own accesses to Tensix state can wait for older instructions that use the same state. A `MOP`, or a `REPLAY` with `Load` clear, is tracked until the last instruction it expands to leaves the frontend; a `REPLAY` with `Load` set and `Exec` clear, and the `Count` instructions pushed after it, are not tracked. The following are therefore also `UndefinedBehavior`:
* A `REPLAY` with `Load` set and `Exec` set pushed by RISCV: the RISCV keeps track of it forever (a hardware bug), and enough of them stop it from pushing instructions at all.
* A `MOP` or `MOP_CFG` pushed by RISCV among the `Count` instructions after a `REPLAY` with `Load` set and `Exec` clear: RISCV counts the instructions it pushes, whereas the Replay Expander counts the instructions that the MOP Expander emits.
* On T0 and T2, a `REPLAY` with `Load` set and `Exec` clear whose `Count` has bit 6 set: the Replay Expander ignores that bit, but RISCV counts it.
* A `MOP` whose last emitted instruction is a `REPLAY` with `Load` set, or is loaded by a `REPLAY` with `Load` set and `Exec` clear: the `MOP` is never seen to finish.

## RISCV access on Quasar

On Quasar, RISCV T<sub>i</sub> can access the replay buffer and mutexes of Tensix thread T<sub>i</sub> with 32-bit loads and stores at `INSTRN_BUF_BASE + 0x400 + Offset`, or at `INSTRN_BUF_BASE + 0xC00 + Offset`, which is the same. Offsets `0x000` through `0x0FC` address entries and `0x100` through `0x1FF` the mutexes; accesses of other sizes are `UnsupportedFunctionality`. A load from the [push window](../BabyRISCV/PushTensixInstruction.md#quasar)'s other two quarters, `INSTRN_BUF_BASE + Offset` and `INSTRN_BUF_BASE + 0x800 + Offset`, reads the same as one here, whereas a store there is a [push](../BabyRISCV/PushTensixInstruction.md#quasar). Entries ignore the offset's bits above the buffer's (or bank's) index, so on T0 and T2, for example, offset `0x080` addresses entry 0, and the mutex words ignore bits 5 to 7:

```c
uint32_t ReplayMmioEntry(uint32_t Offset) {
  auto& State = ReplayBanks[CurrentThread];
  uint32_t BankSize = State.Banked ? ReplayDepth(CurrentThread) / 2 : ReplayDepth(CurrentThread);
  return (State.Banked ? State.MmioBank * BankSize : 0) + (Offset >> 2) % BankSize;
}

void ReplayMmioStore(uint32_t Offset, uint32_t Value) {
  auto& State = ReplayBanks[CurrentThread];
  if ((Offset & 3) != 0 || Offset >= 0x200) {
    UnsupportedFunctionality(); // Not a word offset, or outside the entries and the mutexes (current silicon ignores a
                                // store to 0x200 through 0x3FF)
  }
  if (Offset < 0x100) {
    ReplayBuffer[CurrentThread][ReplayMmioEntry(Offset)] = Value;
    Recorded[CurrentThread][ReplayMmioEntry(Offset)] = true;
  } else {
    uint32_t Which = (!State.Banked || Offset.Bit[3]) ? Offset.Bit[2] : State.MmioBank;
    if (Which == 0 || State.Banked) {
      State.Mutex[Which] = Value & 1;
    }
    if ((Value & 1) == 0) {
      if (State.Banked) {
        State.MmioBank ^= 1;
      }
      State.Enabled = true;
    }
  }
}

uint32_t ReplayMmioLoad(uint32_t Offset) {
  auto& State = ReplayBanks[CurrentThread];
  if ((Offset & 3) != 0 || Offset >= 0x200) {
    UnsupportedFunctionality(); // Not a word offset, or outside the entries and the mutexes (current silicon reads
                                // 0x200 through 0x3FF as the mutex word at 0x100 | (Offset & 0x1F))
  }
  uint32_t Value = 0;
  if (Offset < 0x100) {
    if (!Recorded[CurrentThread][ReplayMmioEntry(Offset)]) {
      Value = UnpredictableValue();
    } else {
      Value = ReplayBuffer[CurrentThread][ReplayMmioEntry(Offset)];
    }
  } else {
    uint32_t Which = (!State.Banked || Offset.Bit[3]) ? Offset.Bit[2] : State.MmioBank;
    switch (Offset.Bits[4:2]) {
    case 0: Value = State.Mutex[Which]; break;
    case 1: Value = State.Mutex[1 - Which]; break;
    case 2: Value = State.Mutex[0]; break;
    case 3: Value = State.Mutex[1]; break;
    case 4: Value = State.WriteBank; break;
    case 5: Value = State.ReadBank; break;
    case 6: Value = State.MmioBank; break;
    default: break;
    }
  }
  return Value;
}
```

An access to the replay buffer or mutexes, or a change to `Banked`, while an instruction pushed before it may still reach the Replay Expander, or while a `REPLAY` is running, races the instruction stream (a `REPLAY` with `Load` set and `Exec` clear runs until it has taken its `Count` instructions, even after a load of [`CoprocessorDoneCheck`](../BabyRISCV/TTSync.md#quasar) has returned while it waits for them); the one safe exception is while the thread waits behind a `REPLAY` on a mutex that is still set. Such a store, or a load from an entry, is `UndefinedBehavior` (an entry load can take the buffer's read port from a running `REPLAY`, which then emits the loaded entry in place of its own), and such a load from the mutexes returns an `UnpredictableValue`. Software waits for the thread's `REPLAY`s to drain, or holds the bank's mutex, first. Once a store clears the mutex that a `REPLAY` waits on, that `REPLAY` starts as soon as the Replay Expander sees the clear, so a later access races it. The aliases are different addresses to the RISCV, so a load through one can return the value from before a store through another.

## Performance

This section describes Wormhole and Blackhole.

While not processing `REPLAY` instructions, or processing a `REPLAY` instruction with both `Load` and `Exec` set, each Replay Expander can ingest one instruction per cycle and emit one instruction per cycle.

Upon receiving a `REPLAY` instruction with `Load = false`, a Replay Expander will ingest the `REPLAY` instruction and emit a different instruction from its `ReplayBuffer`. For the next `Count - 1` cycles (or longer, if backpressured from downstream), it will not ingest anything (any incoming instructions will instead accumulate in the FIFO sitting before the expander), but it will emit one instruction per cycle from its `ReplayBuffer`.

Upon receiving a `REPLAY` instruction with `Load = true` and `Exec = false`, a Replay Expander will ingest the `REPLAY` instruction and emit nothing. For the next `Count` cycles (or longer, if there are gaps in the incoming instruction stream), it will ingest one instruction per cycle and emit nothing.

There are no transition penalties when switching between the various modes.
