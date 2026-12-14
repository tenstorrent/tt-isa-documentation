# Wait Gate

The Tensix frontend contains one so-called Wait Gate per Tensix thread. It is the final stage of the frontend; once an instruction has passed through the Wait Gate, it is considered to be in the backend rather than the frontend. The entire frontend, up to and including the Wait Gate, is strictly in order: instructions leave the Wait Gate in the exact same order as [baby RISCV cores push them](../../WormholeB0/TensixTile/BabyRISCV/PushTensixInstruction.md). The sole purpose of the Wait Gate is to control the flow of instructions into the backend, meaning that an instruction will wait at the Wait Gate until the backend is ready to accept it. Reasons that an instruction might be held at its thread's Wait Gate include:
* The backend execution unit required by the instruction is busy executing a previous instruction.
* Multiple threads are wanting to dispatch an instruction to the same backend execution unit, but the unit can only accept one instruction per cycle (so one thread will dispatch, and the others will wait).
* The previous instruction issued by the thread was a [Scalar Unit (ThCon)](ScalarUnit.md) instruction, and that instruction is still executing in the Scalar Unit (ThCon).
* [`ATGETM`](ATGETM.md): The instruction is wanting to acquire a mutex held by some other thread.
* Many [Matrix Unit (FPU)](MatrixUnit.md) instructions: The instruction consumes data from [`SrcA` or `SrcB`](SrcASrcB.md), but the `AllowedClient` setting of the relevant bank isn't `SrcClient::MatrixUnit` (†).
* The thread recently executed a [`STALLWAIT`](STALLWAIT.md) or [`SEMWAIT`](SEMWAIT.md) instruction (or on Quasar, [`WAIT_TILES`](WAIT_TILES.md) or [`WAIT_FREE`](WAIT_FREE.md)), the condition specified by that instruction hasn't yet been met, and the block mask specified by that instruction catches the instruction at the Wait Gate.

> (†) The other side of [`SrcA` and `SrcB`](SrcASrcB.md) `AllowedClient` is [Unpackers](../../WormholeB0/TensixTile/TensixCoprocessor/Unpackers/README.md): unlike Matrix Unit (FPU) instructions, [`UNPACR`](UNPACR.md) can _start_ executing regardless of `AllowedClient`, but then waits mid way through execution for `AllowedClient` to be appropriate.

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
  if (Wait.BlockMask == 0x1FF || (BlockMaskBits(Instruction.Opcode) & Wait.BlockMask)) {
    // Instruction waits at the gate for this cycle.
  }
  if (WaitConditionsMet(Wait)) {
    Wait.Opcode = NOP; // Instructions are no longer held, from the next cycle on.
  }
}
```

Supporting definitions:
```c
uint9_t BlockMaskBits(uint8_t Opcode) {
  // The bits marked in Opcode's row of STALLWAIT's block mask table (none for NOP, all nine for STALLWAIT); on Quasar,
  // those of the row naming Opcode in STALLWAIT's Quasar table (B1 for STALLWAIT).
}

bool WaitConditionsMet(const LatchedWaitInstruction& Wait) {
  if (TTArchitecture == Quasar) {
    for (unsigned i = 0; i < 32; ++i) {
      if (!Wait.SemaphoreMask.Bit[i]) continue;
      if (Wait.ConditionMask.Bit[7] && Semaphores[i].Value == 0) return false;
      if (Wait.ConditionMask.Bit[8] && Semaphores[i].Value >= Semaphores[i].Max) return false;
    }
    for (unsigned c = 0; c < 21; ++c) {
      if (c == 7 || c == 8) continue;
      // KeepWaiting(c) is row Cc of STALLWAIT's Quasar condition table.
      if (Wait.ConditionMask.Bit[c] && KeepWaiting(c)) return false;
    }
    return true;
  }
  if (Wait.Opcode == SEMWAIT) {
    for (unsigned i = 0; i < 8; ++i) {
      if (!Wait.SemaphoreMask.Bit[i]) continue;
      if (Wait.ConditionMask.Bit[0] && Semaphores[i].Value == 0) return false;
      if (Wait.ConditionMask.Bit[1] && Semaphores[i].Value >= Semaphores[i].Max) return false;
    }
  } else {
    for (unsigned c = 0; c < 15; ++c) {
      // KeepWaiting(c) is row Cc of STALLWAIT's condition mask table.
      if (Wait.ConditionMask.Bit[c] && KeepWaiting(c)) return false;
    }
  }
  return true;
}
```
