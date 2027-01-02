# Wait Gate

The Tensix frontend contains one so-called Wait Gate per Tensix thread. It is the final stage of the frontend; once an instruction has passed through the Wait Gate, it is considered to be in the backend rather than the frontend. The entire frontend, up to and including the Wait Gate, is strictly in order: instructions leave the Wait Gate in the exact same order as [baby RISCV cores push them](../BabyRISCV/PushTensixInstruction.md). The sole purpose of the Wait Gate is to control the flow of instructions into the backend, meaning that an instruction will wait at the Wait Gate until the backend is ready to accept it. Reasons that an instruction might be held at its thread's Wait Gate include:
* The backend execution unit required by the instruction is busy executing a previous instruction.
* Multiple threads are wanting to dispatch an instruction to the same backend execution unit, but the unit can only accept one instruction per cycle (so one thread will dispatch, and the others will wait).
* The previous instruction issued by the thread was a [Scalar Unit (ThCon)](ScalarUnit.md) instruction, and that instruction is still executing in the Scalar Unit (ThCon).
* [`ATGETM`](ATGETM.md): The instruction is wanting to acquire a mutex held by some other thread.
* Many [Matrix Unit (FPU)](MatrixUnit.md) instructions: The instruction consumes data from [`SrcA` or `SrcB`](SrcASrcB.md), but the `AllowedClient` setting of the relevant bank isn't `SrcClient::MatrixUnit` (†).
* The thread recently executed a [`STALLWAIT`](STALLWAIT.md) or [`SEMWAIT`](SEMWAIT.md) instruction (or on Quasar, [`WAIT_TILES`](WAIT_TILES.md) or [`WAIT_FREE`](WAIT_FREE.md)), the condition specified by that instruction hasn't yet been met, and the block mask specified by that instruction catches the instruction at the Wait Gate.

> (†) The other side of [`SrcA` and `SrcB`](SrcASrcB.md) `AllowedClient` is [Unpackers](Unpackers/README.md): unlike Matrix Unit (FPU) instructions, [`UNPACR`](UNPACR.md) can _start_ executing regardless of `AllowedClient`, but then waits mid way through execution for `AllowedClient` to be appropriate.

Most of these reasons are fairly self-explanatory, with the exception being [`STALLWAIT`](STALLWAIT.md) and [`SEMWAIT`](SEMWAIT.md). The functional model for these instructions assigns to `WaitGate[CurrentThread].LatchedWaitInstruction`, which holds the fields of the wait instruction:
```c
struct LatchedWaitInstruction {
  uint8_t Opcode = NOP;   // STALLWAIT, SEMWAIT, (Blackhole) STREAMWAIT or (Quasar) WAIT_TILES or WAIT_FREE, or NOP when no wait is latched
  uint9_t BlockMask;
  uint_t<TTArchitecture == Quasar ? 21 : 15> ConditionMask; // On Blackhole, STALLWAIT's condition mask is 13 bits
  uint_t<TTArchitecture == Quasar ? 32 : 8> SemaphoreMask;  // SEMWAIT
  uint32_t TargetValue;   // Blackhole STREAMWAIT
  uint2_t StreamSelect;   // Blackhole STREAMWAIT
  uint5_t TileCounter;    // Quasar WAIT_TILES and WAIT_FREE
  uint10_t NumTiles;      // Quasar WAIT_TILES and WAIT_FREE
};

struct {
  struct LatchedWaitInstruction LatchedWaitInstruction;
} WaitGate[TTArchitecture == Quasar ? 4 : 3]; // Indexed by thread
```

On Quasar, `ConditionMask` holds every wait instruction's conditions in one set of 21 ([`STALLWAIT`](STALLWAIT.md)'s Quasar condition table): C0 the Scalar Unit, C1 to C3 unpackers 0 to 2, C4 and C5 packers 0 and 1 (C0 to C5 are the default set), and C7 and C8 `SEMWAIT`'s two semaphore conditions (`Value == 0` and `Value >= Max` of a semaphore `SemaphoreMask` selects), so a `SEMWAIT` latches its condition mask shifted left by 7, and C20 the tile counter condition of [`WAIT_TILES`](WAIT_TILES.md) and [`WAIT_FREE`](WAIT_FREE.md).

Logic within the Wait Gate then inspects this state every cycle, where `Instruction` is the instruction wanting to pass through `WaitGate[CurrentThread]`:
```c
auto& Wait = WaitGate[CurrentThread].LatchedWaitInstruction;
if (Wait.Opcode != NOP) {
  // On Quasar, B5 and B7 can drop out of Wait.BlockMask for a cycle (STALLWAIT's Quasar block mask notes)
  if (Wait.BlockMask == 0x1FF || (BlockMaskBits(Instruction.Opcode) & Wait.BlockMask) != 0 ||
      (TTArchitecture == Quasar && Instruction.Opcode in {STALLWAIT, SEMWAIT, WAIT_TILES, WAIT_FREE})) {
    // Instruction waits at the gate for this cycle.
  }
  if (WaitConditionsMet(Wait)) {
    Wait.Opcode = NOP; // Instructions are no longer held, from the next cycle on.
  }
}
```

Supporting definitions (`BlockMaskBits` is in [`STALLWAIT`](STALLWAIT.md#block-mask); on Quasar, it gives the bits of the row naming the opcode in STALLWAIT's Quasar table):
```c
bool WaitConditionsMet(const LatchedWaitInstruction& Wait) {
  if (TTArchitecture == Quasar) {
    for (unsigned i = 0; i < 32; ++i) {
      if (!Wait.SemaphoreMask.Bit[i]) { continue; }
      if (Wait.ConditionMask.Bit[7] && Semaphores[i].Value == 0) { return false; }
      if (Wait.ConditionMask.Bit[8] && Semaphores[i].Value >= Semaphores[i].Max) { return false; }
    }
    for (unsigned c = 0; c < 21; ++c) {
      if (c == 7 || c == 8) { continue; }
      // KeepWaiting(c) is row Cc of STALLWAIT's Quasar condition table.
      if (Wait.ConditionMask.Bit[c] && KeepWaiting(c)) { return false; }
    }
    return true;
  }
  if (Wait.Opcode == STREAMWAIT) {
    // Blackhole: the row of STREAMWAIT's condition table that ConditionMask selects
    uint32_t StreamIndex = ThreadConfig[CurrentThread].STREAM_ID_SYNC_SEC[Wait.StreamSelect].BankSel;
    uint32_t RegIndex = Wait.ConditionMask.Bit[0] ? STREAM_CURR_PHASE_REG_INDEX : STREAM_NUM_MSGS_RECEIVED_REG_INDEX;
    return NOC_STREAM_READ_REG(StreamIndex, RegIndex) >= Wait.TargetValue;
  }
  if (Wait.Opcode == SEMWAIT) {
    for (unsigned i = 0; i < 8; ++i) {
      if (!Wait.SemaphoreMask.Bit[i]) { continue; }
      if (Wait.ConditionMask.Bit[0] && Semaphores[i].Value == 0) { return false; }
      if (Wait.ConditionMask.Bit[1] && Semaphores[i].Value >= Semaphores[i].Max) { return false; }
    }
  } else {
    for (unsigned c = 0; c < 15; ++c) {
      // KeepWaiting(c) is row Cc of STALLWAIT's condition mask table.
      if (Wait.ConditionMask.Bit[c] && KeepWaiting(c)) { return false; }
    }
  }
  return true;
}
```

## Instruction history

Some scheduling rules ([`Dst`'s](Dst.md#instruction-scheduling), for one) are functions of the instructions that have passed the Wait Gates: they ask about `Later` and every `Earlier` with `IssuedBefore(Earlier, Later)`. Instructions of two threads are only ordered by a [`SEMWAIT`](SEMWAIT.md) seeing a [`SEMPOST`](SEMPOST.md) (or, for one waiting while the semaphore is at its maximum, a [`SEMGET`](SEMGET.md)), from the first instruction the `SEMWAIT` holds on, or, on Wormhole and Blackhole, by a hand-over through RISCV B, from the first instruction pushed after it.

A hand-over through RISCV B is a load of RISCV B that tells it how far thread `i` has got, followed by a push to thread `j` (`j` may be `i`). The load is either a load from `PCBuf[i]` ([PCBufs.md](../BabyRISCV/PCBufs.md#memory-map)), which returns once thread `i` has no instruction in flight, or a load of one of thread `i`'s GPRs (RISCV B's window at `REGFILE_BASE` holds every thread's) that returns the value an instruction of thread `i` wrote, not a value a RISCV store left. The push is an instruction RISCV B pushes to thread `j` after it has the load's result, or the first instruction RISCV T<sub>j</sub> pushes after it reads from its `PCBuf` a value that RISCV B pushed after it had the load's result (RISCV B gets the result before a later request only by waiting for it: [memory ordering](../BabyRISCV/MemoryOrdering.md#enforcing-stronger-ordering), such as an instruction that uses the load's result, or on Blackhole a `fence` after the load). `BHandOvers` records each one. Nothing else RISCV B sees, such as an L1 word a RISCV T writes after its own `CoprocessorDoneCheck`, is a hand-over.

In these functions an instruction is issued when it passes its thread's Wait Gate (`POP_TILES` and `PUSH_TILES` when they leave the thread); its unit can start it later than that, and it accesses a register while it reads or writes it, until its unit has finished with it. Two instructions are ordered when the earlier one's accesses are done before the later one's begin, which a wait instruction or a hand-over between them gives; a number of instructions issued between two, where a rule counts them, stands in for elapsed cycles, and orders nothing by itself. A rule's result is the hazard the architecture has (`UndefinedBehavior`, an `UnpredictableValue()`); where the history doesn't show that a pair is ordered, a function returns the hazard even if the hardware keeps that pair in order. So the functions are conservative in places: a `SEMWAIT` on several semaphores passes only once each is nonzero, so it is behind a post of every one of them, but `PostSeenBy` names one post; and `WaitedFor`, `WaitMetBefore` and `InstructionsSinceAtLeast` look through one hand-over, not a chain of them (thread 0 posting to thread 1, which then posts to thread 2), though `IssuedAfter` follows chains, as does `WaitedFor` through `Dst`'s data-valid bits on Quasar; and a drain (`DrainedBetween`: a RISCV learning that every instruction issued before some point has finished) orders only the GPR accesses of [`GPRAccessAfterLoad`](LOADREG.md#instruction-scheduling), though it finishes everything issued before it.

The functions are over the whole history since reset, not a window of it. An instruction stays a possible `Earlier` until a wait or a hand-over orders it before `Later`, however many instructions come between; `OnGivenBank` and `NoOtherThreadGaveBack` look at every give and give-back of a `Src` in the history, on other threads before and after `Later`; `MatrixUnitBusyAt` and `StartsLate` look at all of a thread's earlier Matrix Unit work; and `IssuedAfter` follows hand-overs back any distance. A checker that keeps only part of the history must keep every entry these can still reach: dropping one can hide a hazard. The history ends at a point where every thread is drained at once: each thread's RISCV has had a `CoprocessorDoneCheck` load find its thread with no instruction in flight, no thread issued an instruction from the first of these loads to the last (as before a kernel is launched through memory), and each thread's last wait instruction, if any, holds an instruction issued after it (a wait still latched is not in flight, so the loads don't wait for it). Every instruction issued before that point has finished, so the functions start over from it with `Issued`, `Drains` and `BHandOvers` empty, and a semaphore value left by an instruction issued before it counts as one `SEMINIT` left, except that for `OnGivenBank`, `AllIssued` and `Before` still reach back to reset, as a drain gives no bank back.

```c
struct IssuedInstruction {
  uint2_t Thread;
  uint64_t Index;         // Issued[Thread][Index] is this entry
  uint8_t Opcode;
  uint9_t BlockMask;      // STALLWAIT and SEMWAIT
  uint_t<TTArchitecture == Quasar ? 21 : 15> ConditionMask; // STALLWAIT
  // For an access to Dst (DstClient is in Dst.md):
  DstClient Client;       // MatrixUnit: other than ZEROACC; Unpacker: an UNPACR to Dst
  bool Reads;             // E.g. MOVD2A, MOVD2B, an accumulating ELWADD, SFPLOAD, PACR
  bool Writes;            // ZEROACC writes valid bits
  bool SingleRow;         // A ZEROACC of one row
  bool ScheduledStore;    // An SFPSTORE scheduled via SFPLOADMACRO: the SFPLOADMACRO's entry
  bool HeldStore;         // An SFPSTORE held back by SFPMAD's automatic stall (Blackhole), or by the LReg interlock as
                          // it stores an LReg the Vector Unit instruction before it writes a cycle late (Quasar)
  uint4_t Packers;        // PACR: the packers it issues work to
  // For an instruction that writes, gives, gives back or reads SrcA or SrcB:
  uint2_t Srcs;           // Bit 0 SrcA (Unpacker 0), bit 1 SrcB (Unpacker 1): what an UNPACR, UNPACR_NOP, SETDVALID or
                          // ZEROSRC writes, clears or gives, or what a Matrix Unit instruction reads
  bool FlipSrc;           // An UNPACR with FlipSrc (on Quasar, an unpack with SetDatValid)
  bool GivesSrc;          // An UNPACR_NOP that gives its bank to the Matrix Unit (on Blackhole, a clear with SetDvalid)
  bool ClearsSrc;         // An UNPACR_NOP that clears its bank (on Blackhole, a give included)
  bool SingleBankSrc;     // A ZEROSRC with SingleBankMatrixUnit (Wormhole, Blackhole)
  uint2_t MoveSrcs;       // MOVD2A and MOVB2A 1 (SrcA), MOVD2B 2 (SrcB): the Src whose Matrix Unit bank it writes
  uint2_t GivesBack;      // Bit 0 SrcA, bit 1 SrcB: whose Matrix Unit bank it gives back to the Unpackers (FlipSrcA and
                          // FlipSrcB of CLEARDVALID, SETRWC or a Matrix Unit instruction)
  bool MatrixUnitConfig;  // Wormhole: a WRCFG, RMWCIB or SETC16 that writes configuration Matrix Unit instructions read
                          // when they start executing (RMWCIB.md's list)
  uint4_t DestPulseLast;  // CLEARDVALID on Quasar: its DestPulseLast, else 0
};

// Per thread, every instruction that has passed its Wait Gate (and every POP_TILES and PUSH_TILES, which leave the
// thread without passing it), oldest first
IssuedInstruction Issued[TTArchitecture == Quasar ? 4 : 3][];

// Sequences of entries of Issued, for Any and All (Glossary.md), each entry itself, not a copy:
// Before(I) is I's thread's entries before I, oldest first: Issued[I.Thread][0] to Issued[I.Thread][I.Index - 1].
auto Before(const IssuedInstruction& I);
// Between(A, B) is A's thread's entries after A and before B, oldest first: Issued[A.Thread][A.Index + 1] to
// Issued[A.Thread][B.Index - 1]. It is empty when A and B are on different threads, so a function that asks that
// nothing between them does something first checks that they are on one thread.
auto Between(const IssuedInstruction& A, const IssuedInstruction& B);
// AllIssued is every entry of every thread's Issued, in no order: it orders nothing across threads.
auto AllIssued();

// Per thread, for each CoprocessorDoneCheck load of its RISCV that returned, oldest first: the Index of the first
// instruction of that thread issued after the load found the thread with no instruction in flight, so that every
// instruction issued before it had finished (a drain is not an instruction and has no entry in Issued). RISCV can push
// more while the load is outstanding; one issued after that point, even before RISCV has the load's result, is not
// covered.
uint64_t Drains[TTArchitecture == Quasar ? 4 : 3][];

// Per thread j, a hand-over through RISCV B to it for each load of RISCV B that RISCV B or RISCV Tj pushed to thread j
// after, as described above, oldest first. A load from PCBuf[i] gives From i, Seen the number of instructions thread i
// had issued when the load found it with no instruction in flight, and Drained true; a load of thread i's GPR gives
// From i, Seen the Index of the instruction whose value it returned plus 1, and Drained false.
struct BHandOver {
  uint2_t From;   // The thread the load told RISCV B about
  uint64_t Seen;  // Issued[From][0] to Issued[From][Seen - 1] had passed the Wait Gate when the load returned
  bool Drained;   // And had finished
  uint64_t To;    // The Index of the first instruction of thread j pushed after the hand-over
};
BHandOver BHandOvers[TTArchitecture == Quasar ? 4 : 3][]; // Every sequence empty on Quasar

// Whether the hand-over H, from BHandOvers[Later.Thread], is behind Earlier and before Later: Earlier, or an
// instruction issued after it, had passed the Wait Gate when RISCV B's load returned, and Later was pushed after it.
bool HandedOver(const BHandOver& H, const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  return H.To <= Later.Index && H.Seen > 0 &&
         (&Issued[H.From][H.Seen - 1] == &Earlier || IssuedAfter(Issued[H.From][H.Seen - 1], Earlier));
}

// Whether, after Earlier was issued and before Later was, a CoprocessorDoneCheck load of the thread's RISCV found the
// thread with no instruction in flight, so that Earlier had finished (BabyRISCV/TTSync.md).
bool DrainedBetween(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  return Earlier.Thread == Later.Thread &&
         Any(Drains[Later.Thread], Index => Index > Earlier.Index && Index <= Later.Index);
}

// Whether Wait is a SEMWAIT that passed on a semaphore value a SEMPOST's increment left, whether the SEMPOST came
// before or after the SEMWAIT, or one waiting while its semaphore is at its maximum that a SEMGET's decrement let pass.
// A SEMWAIT that passed on a value left by SEMINIT, a SEMGET (not at its maximum) or a RISCV store saw no post, and
// orders nothing below.
bool SawPost(const IssuedInstruction& Wait);

// The SEMPOST whose increment left the value the SEMWAIT Wait passed on, or the SEMGET whose decrement let it pass
// (for a SEMWAIT waiting while its semaphore is at its maximum), when SawPost(Wait). Where more than one qualifies (a
// SEMWAIT on several semaphores, or a value that two posts left), the rules must hold whichever one it names.
const IssuedInstruction& PostSeenBy(const IssuedInstruction& Wait);

// Whether Later was issued after Earlier: later in Earlier's thread, or behind a SEMWAIT of its thread that saw
// Earlier or a SEMPOST or SEMGET issued after Earlier and holds Later or an instruction between them, or pushed after
// a hand-over through RISCV B behind Earlier.
bool IssuedAfter(const IssuedInstruction& Later, const IssuedInstruction& Earlier) {
  if (Later.Thread == Earlier.Thread) {
    return Later.Index > Earlier.Index;
  }
  for (const IssuedInstruction& Wait : Issued[Later.Thread]) {
    if (SawPost(Wait) && WaitMetBefore(Wait, Later)) {
      const IssuedInstruction& Post = PostSeenBy(Wait);
      if (&Post == &Earlier || IssuedAfter(Post, Earlier)) {
        return true;
      }
    }
  }
  return Any(BHandOvers[Later.Thread], H => HandedOver(H, Earlier, Later));
}

// Whether Earlier can reach Dst ahead of Later: its thread issued it first, or it is on another thread and wasn't
// issued after Later, nor (on Quasar) held behind Later by a hand-over through Dst's data-valid bits.
bool IssuedBefore(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  if (Earlier.Thread == Later.Thread) {
    return Earlier.Index < Later.Index;
  }
  if (TTArchitecture == Quasar && (Later.Reads || Later.Writes) &&
      DstHandOver(Later, DstUnitCondition(Later), Earlier)) {
    return false;
  }
  return !IssuedAfter(Earlier, Later);
}

int64_t InstructionsBetween(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  if (Earlier.Thread != Later.Thread || Earlier.Index >= Later.Index) {
    return -1; // Counts never carry across threads
  }
  return Later.Index - Earlier.Index - 1; // POP_TILES and PUSH_TILES count like any other entry
}

// Whether Later is pushed right after Earlier, with no instruction between them.
bool RightBehind(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  return InstructionsBetween(Earlier, Later) == 0;
}

// Whether N or more instructions were issued after Earlier and before Later: of Earlier's thread, or, when Later is on
// another thread, of Earlier's thread up to and including a SEMPOST or SEMGET that a SEMWAIT holding Later saw.
bool InstructionsSinceAtLeast(const IssuedInstruction& Earlier, int64_t N, const IssuedInstruction& Later) {
  if (Earlier.Thread == Later.Thread) {
    return InstructionsBetween(Earlier, Later) >= N;
  }
  return Any(Before(Later), Wait =>
               SawPost(Wait) && Holds(Wait, Later) &&
               PostSeenBy(Wait).Thread == Earlier.Thread && PostSeenBy(Wait).Index >= Earlier.Index + N);
}

// Whether Wait is known to be met before Later leaves its thread: Wait holds Later, or an instruction of its thread
// issued before Later on that thread, or, with Later on another thread, one at or before a SEMPOST or SEMGET that a
// SEMWAIT holding Later saw. A later wait instruction counts like any other instruction: only if Wait holds it.
bool WaitMetBefore(const IssuedInstruction& Wait, const IssuedInstruction& Later) {
  if (Wait.Opcode != STALLWAIT && Wait.Opcode != SEMWAIT && Wait.Opcode != WAIT_TILES && Wait.Opcode != WAIT_FREE) {
    return false;
  }
  if (Wait.Thread == Later.Thread) {
    return (Wait.Index < Later.Index && Holds(Wait, Later)) ||
           Any(Between(Wait, Later), Insn => HoldsDirectly(Wait, Insn));
  }
  return Any(Before(Later), Semwait =>
               SawPost(Semwait) && Holds(Semwait, Later) && PostSeenBy(Semwait).Thread == Wait.Thread &&
               WaitMetBefore(Wait, PostSeenBy(Semwait)));
}

// Whether the wait instruction Wait holds Insn at the Wait Gate by its own block mask, not behind another held
// instruction: on Quasar, any of the four wait instructions whatever the mask.
bool HoldsDirectly(const IssuedInstruction& Wait, const IssuedInstruction& Insn) {
  if (Insn.Opcode == MOP_CFG || Insn.Opcode == POP_TILES || Insn.Opcode == PUSH_TILES) {
    return false; // No block mask holds MOP_CFG; POP_TILES and PUSH_TILES are never held directly (STALLWAIT.md)
  }
  uint9_t Counted = TTArchitecture == Quasar ? 0x15f : 0x1ff; // B5 and B7 can hold nothing on Quasar (STALLWAIT.md)
  return (TTArchitecture == Quasar && Insn.Opcode in {STALLWAIT, SEMWAIT, WAIT_TILES, WAIT_FREE}) ||
         Wait.BlockMask == 0x1ff || (BlockMaskBits(Insn.Opcode) & Wait.BlockMask & Counted) != 0;
}

// Whether the wait instruction Wait (STALLWAIT, SEMWAIT, WAIT_TILES or WAIT_FREE) holds Later at the Wait Gate: it
// holds Later directly (HoldsDirectly), or, for a STALLWAIT or SEMWAIT on every chip, an instruction of its thread
// issued between them is held directly (the Wait Gate passes a thread's instructions in order). MOP_CFG as Later
// is never held; POP_TILES and PUSH_TILES as Later are never held directly, but are held behind a held instruction
// (STALLWAIT.md: "only an earlier instruction of the same thread that is still held keeps them back").
bool Holds(const IssuedInstruction& Wait, const IssuedInstruction& Later) {
  return Later.Opcode != MOP_CFG &&
         (HoldsDirectly(Wait, Later) ||
          (Wait.Opcode in {STALLWAIT, SEMWAIT} && Any(Between(Wait, Later), Insn => HoldsDirectly(Wait, Insn))));
}

// Whether, after Earlier, its thread issued a STALLWAIT on condition C<Cond> that holds Later.
bool StallWaitBetween(const IssuedInstruction& Earlier, uint5_t Cond, const IssuedInstruction& Later) {
  return Earlier.Thread == Later.Thread &&
         Any(Between(Earlier, Later), Wait =>
               Wait.Opcode == STALLWAIT && Wait.ConditionMask.Bit[Cond] && Holds(Wait, Later));
}

// Whether, after Earlier, its thread issued a STALLWAIT on condition C<Cond> with all nine block bits that holds Later.
bool StallWaitBlockingAllBetween(const IssuedInstruction& Earlier, uint5_t Cond, const IssuedInstruction& Later) {
  return Earlier.Thread == Later.Thread &&
         Any(Between(Earlier, Later), Wait =>
               Wait.Opcode == STALLWAIT && Wait.ConditionMask.Bit[Cond] && Wait.BlockMask == 0x1ff);
}

// Whether, after Earlier, its thread issued a STALLWAIT on condition C<Cond> that holds Later, or, when Later is on
// another thread, that holds a SEMPOST or SEMGET which a SEMWAIT holding Later saw; or Later was pushed after a
// hand-over through RISCV B from Earlier's thread that saw Earlier finished, or saw an instruction after Earlier that
// such a STALLWAIT holds; or, on Quasar, a hand-over through Dst's data-valid bits holds Later.
bool WaitedFor(const IssuedInstruction& Earlier, uint5_t Cond, const IssuedInstruction& Later) {
  if (TTArchitecture == Quasar && DstHandOver(Earlier, Cond, Later)) {
    return true; // A hand-over through Dst's data-valid bits (Dst.md)
  }
  if (Any(BHandOvers[Later.Thread], H =>
            H.To <= Later.Index && H.From == Earlier.Thread && Earlier.Index < H.Seen &&
            (H.Drained || StallWaitBetween(Earlier, Cond, Issued[H.From][H.Seen - 1])))) {
    return true; // A hand-over through RISCV B
  }
  if (Later.Thread == Earlier.Thread) {
    return StallWaitBetween(Earlier, Cond, Later);
  }
  return Any(Before(Later), Wait =>
               SawPost(Wait) && Holds(Wait, Later) &&
               StallWaitBetween(Earlier, Cond, PostSeenBy(Wait)));
}

// Whether Matrix Unit instruction Insn can be issued while the Matrix Unit still has earlier work from its thread:
// work not waited for by a STALLWAIT on the Matrix Unit (C7 on Wormhole, C4 on Blackhole) which holds Insn.
bool MatrixUnitBusyAt(const IssuedInstruction& Insn) {
  if (BlockMaskBits(Insn.Opcode) != 0x040) {
    return false; // Not a Matrix Unit instruction
  }
  for (const IssuedInstruction& Earlier : Issued[Insn.Thread]) {
    if (Earlier.Index < Insn.Index && BlockMaskBits(Earlier.Opcode) == 0x040 &&
        !StallWaitBetween(Earlier, TTArchitecture == Wormhole ? 7 : 4, Insn)) {
      return true;
    }
  }
  return false;
}

// Whether the MOVA2D or MOVB2D Move starts later than it is issued: the Matrix Unit can still be working on earlier
// arithmetic from its thread.
bool StartsLate(const IssuedInstruction& Move) {
  if (!(Move.Opcode in {MOVA2D, MOVB2D})) {
    return false;
  }
  for (const IssuedInstruction& Earlier : Issued[Move.Thread]) {
    if (Earlier.Index < Move.Index && Earlier.Opcode in {MVMUL, DOTPV, ELWADD, ELWSUB, ELWMUL, GAPOOL, GMPOOL} &&
        !StallWaitBetween(Earlier, TTArchitecture == Wormhole ? 7 : 4, Move)) {
      return true;
    }
  }
  return false;
}
```
