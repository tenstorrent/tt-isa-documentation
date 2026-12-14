# Sync Unit

The Sync Unit contains mutexes and semaphores to help coordinate the three Tensix threads (four on Quasar). The instructions executed by the Sync Unit are:

<table><thead><tr><th>Instruction(s)</th><th>Latency</th><th>Throughput</th></tr></thead>
<tr><td><code><a href="ATGETM.md">ATGETM</a></code>, <code><a href="ATRELM.md">ATRELM</a></code></td><td>1 cycle</td><td>Issue up to three per cycle, provided they refer to different mutexes</td></tr>
<tr><td><code><a href="SEMINIT.md">SEMINIT</a></code>, <code><a href="SEMPOST.md">SEMPOST</a></code>, <code><a href="SEMGET.md">SEMGET</a></code></td><td>1 cycle</td><td rowspan="3">Issue at most one of these per cycle</td></tr>
<tr><td><code><a href="STALLWAIT.md">STALLWAIT</a></code>, <code><a href="SEMWAIT.md">SEMWAIT</a></code>, <code><a href="../../BlackholeA0/TensixTile/TensixCoprocessor/STREAMWAIT.md">STREAMWAIT</a></code> (Blackhole only)</td><td>1 cycle</td></tr>
<tr><td>RISCV semaphore write-request</td><td>1 cycle</td></tr>
<tr><td>RISCV semaphore read-request</td><td>1 cycle</td><td>Issue one per RISCV per cycle</td></tr>
</table>

Multiple instructions can be accepted per cycle, subject to the limitations in the "Throughput" column above. RISCV read-requests and write-requests against Tensix semaphores end up at the Sync Unit: reads are effectively free, whereas writes contest for throughput with Tensix semaphore instructions.

The `STALLWAIT` and `SEMWAIT` instructions (and on Blackhole, `STREAMWAIT`) technically execute in the Sync Unit, though their execution consists purely of passing them over to the Wait Gate (of whichever thread issued the instruction), where they sit as the Wait Gate's latched wait instruction. The Wait Gate will then re-evaluate the instruction's wait condition every cycle until it is met.

The `ATGETM` instruction executes in a single cycle, but it cannot pass through the Wait Gate if some other thread is holding the mutex in question.

> [!TIP]
> Compared to Wormhole, the Sync Unit in Blackhole gains a new `STREAMWAIT` instruction, changes the encoding of `STALLWAIT`'s condition mask, and reduces the number of mutexes from seven to four.

## Mutexes

There are seven mutexes on Wormhole (index 0, and then indices 2 through 7), four on Blackhole (index 0, and then indices 2 through 4), and six on Quasar (indices 0 through 5). On Wormhole and Blackhole, each mutex can be in one of four states:
* Not held by any thread
* Held by Tensix T0
* Held by Tensix T1
* Held by Tensix T2

Instruction descriptions assume the presence of the following global variable:

```c
const uint2_t Nobody = 3; // Not a thread number: the mutex is not held

struct {
  uint2_t HeldBy = Nobody; // The Tensix thread holding the mutex (0, 1 or 2), or Nobody
  if (TTArchitecture == Quasar) {
    bool Held = false; // Whether thread HeldBy holds the mutex
  }
} Mutex[8]; // Index 1 is not a mutex, nor (on Blackhole) are indices 5 to 7, nor (on Quasar) are indices 6 and 7
```

Quasar has four threads, so there `HeldBy` can name any of them, and `Held` says whether the mutex is held at all.

The [`ATGETM`](ATGETM.md) and [`ATRELM`](ATRELM.md) instructions manipulate these mutexes: `ATGETM` is a combined wait and acquire of a single mutex, whereas `ATRELM` releases a mutex.

## Semaphores

Instruction descriptions assume the presence of the following global variable:
```c
struct {
  uint4_t Value = 0;
  uint4_t Max = 15;
  if (TTArchitecture == Quasar) {
    bool Initialized = false; // Whether a SEMINIT has selected it since reset
  }
} Semaphores[TTArchitecture == Quasar ? 32 : 8];
```

On Quasar, there are 32 semaphores, in four banks of eight: an instruction's `SemaphoreBank` and `SemaphoreMask` select semaphores `8 * SemaphoreBank + i` for each set bit `i` of the mask. Quasar also records semaphore errors, each one replacing the one before:

```c
struct {
  if (TTArchitecture == Quasar) {
    bool Valid = false;
    uint3_t Kind;   // 1: SEMWAIT, 2: SEMPOST, 3: SEMGET of a semaphore not initialized; 4: post at Max; 5: get at 0
    uint32_t Which; // The semaphores concerned, one bit each
  }
} SemaphoreError;
```

On Quasar, `SEMPOST` and `SEMGET` wait: the instruction waits at the Wait Gate, holding every later instruction of its thread, while any semaphore it selects is at or above its `Max` (`SEMPOST`) or at zero (`SEMGET`). Setting `CHICKEN_BITS.allow_unsafe_sempost_semget` to lift this is `UnsupportedFunctionality`.

The [`SEMINIT`](SEMINIT.md), [`SEMPOST`](SEMPOST.md), and [`SEMGET`](SEMGET.md) instructions atomically manipulate the `Value` and `Max` fields of these semaphores, and then the [`SEMWAIT`](SEMWAIT.md) instruction can be used to wait based on either `Value == 0` or `Value >= Max`. Note that there are no combined wait-then-manipulate instructions. In addition to the Tensix instructions, RISCV T0 / T1 / T2 can query the value of any semaphore by using `lw` instructions against particular addresses, and can atomically increment or decrement any semaphore by using `sw` instructions against particular addresses. This provides a mechanism to synchronize Tensix execution with RISCV execution:
* Tensix thread can issue `SEMWAIT`, which will prevent further execution of that Tensix thread until some RISCV performs an `sw` to atomically increment or decrement the semaphore being waited upon (or until some other Tensix thread performs an appropriate `SEMINIT`, `SEMPOST`, or `SEMGET` to modify the semaphore).
* RISCV core can perform `lw` instructions in a polling loop, waiting for some Tensix thread to execute an appropriate `SEMINIT`, `SEMPOST`, or `SEMGET`. Note that in many cases, that Tensix thread will want to use a `STALLWAIT` instruction prior to `SEMINIT` / `SEMPOST` / `SEMGET`, in order to ensure that the semaphore manipulation only happens once the conditions specified by the `STALLWAIT` have been met.

## RISCV access to semaphores

The following exists in the RISCV T0 / T1 / T2 address space, starting at address `PC_BUF_BASE`:
```c
uint32_t Padding[PC_BUF_SEMAPHORE_BASE];
uint32_t SemaphoreAccess[8]; // Not a plain variable; has exotic read/write behaviors (see below).
```

Reads from `SemaphoreAccess[i]` behave as:
```c
return Semaphores[i].Value;
```

Due to a hardware bug, if RISCV T<sub>i</sub> _starts_ executing a load from `SemaphoreAccess[i]`, it must not _start_ executing another load from `SemaphoreAccess[j]` (for any `j`, including `j == i`) until the original load has _finished_ executing. Failure to comply with this constraint is `UndefinedBehavior`: it can cause the second load to never finish, so that RISCV T<sub>i</sub> hangs; two such loads back to back, the second not using the first's result, are enough. Compliance is possible by having an instruction after the load (and before the next load from `SemaphoreAccess`) which consumes the result of the load, as a polling loop that branches on each value it reads does.

Writes to `SemaphoreAccess[i] = new_val` behave as follows (on Blackhole, provided that the Tensix instruction frontend's clock gater, if enabled, has a hysteresis of at least 1; see [clock gating](../../BlackholeA0/TensixTile/ClockGating.md#hysteresis-of-the-tensix-instruction-frontend)):
```c
atomic {
  if (new_val & 1) {
    // This is like a SEMGET instruction.
    if (Semaphores[i].Value == 0) {
      NonContractualBehavior();
      // Current silicon leaves the Value at zero (not architecturally guaranteed)
    } else {
      Semaphores[i].Value -= 1;
    }
  } else {
    // This is like a SEMPOST instruction.
    if (Semaphores[i].Value >= Semaphores[i].Max) {
      NonContractualBehavior();
      // Current silicon ignores Max, and stops at 15 (not architecturally guaranteed)
      if (Semaphores[i].Value < 15) {
        Semaphores[i].Value += 1;
      }
    } else {
      Semaphores[i].Value += 1;
    }
  }
}
```

If a RISCV core is incrementing or decrementing semaphores through this memory-mapped interface, the [RISCV memory ordering](../../WormholeB0/TensixTile/BabyRISCV/MemoryOrdering.md) rules should be consulted to ensure correct ordering of the semaphore store relative to any other nearby loads and stores.

In particular, a write to `SemaphoreAccess[i]` is not ordered against Tensix instructions which the same RISCV pushes after it. RISCV T<sub>j</sub>'s write-request waits in the PC buffer until the Sync Unit takes it, and the Sync Unit takes it only in a cycle where its round robin over the three threads picks Tensix T<sub>j</sub> and Tensix T<sub>j</sub> has no `SEMINIT`, `SEMPOST`, `SEMGET`, or not yet latched `STALLWAIT` / `SEMWAIT` (or on Blackhole `STREAMWAIT`) ready to issue: the thread's own instruction wins. If Tensix T<sub>j</sub> has a run of those instructions queued and another thread is issuing them too, the write-request can wait until the run is over, and an instruction pushed after the write can join the run and execute first. For example, writing 0 to `SemaphoreAccess[i]` while `Semaphores[i].Value` is 0, then pushing `SEMGET` of semaphore `i`, can leave `Value` at 1: the `SEMGET` finds 0 and leaves it, then the write increments it. A `STALLWAIT` in between is one of those instructions, so it doesn't prevent this by itself. Either of the following does:
* Read `SemaphoreAccess[i]` back after the write, and consume the value before pushing (a read-request from that RISCV isn't accepted while its write-request is waiting).
* Push at least three instructions other than `SEMINIT`, `SEMPOST`, `SEMGET`, `STALLWAIT` and `SEMWAIT` (and on Blackhole `STREAMWAIT`) between the write and the instruction which depends on it, or one instruction which is held at the head of the thread for at least three cycles (for example an [`UNPACR`](../../WormholeB0/TensixTile/TensixCoprocessor/UNPACR_Regular.md) held by a `STALLWAIT` which has to wait).
