# Sync Unit

The Sync Unit contains mutexes and semaphores to help coordinate the three Tensix threads (four on Quasar). The instructions executed by the Sync Unit are:

<table><thead><tr><th>Instruction(s)</th><th>Latency</th><th>Throughput</th></tr></thead>
<tr><td><code><a href="ATGETM.md">ATGETM</a></code>, <code><a href="ATRELM.md">ATRELM</a></code></td><td>1 cycle</td><td>Issue up to three per cycle, provided they refer to different mutexes</td></tr>
<tr><td><code><a href="SEMINIT.md">SEMINIT</a></code>, <code><a href="SEMPOST.md">SEMPOST</a></code>, <code><a href="SEMGET.md">SEMGET</a></code></td><td>1 cycle</td><td rowspan="3">Issue at most one of these per cycle</td></tr>
<tr><td><code><a href="STALLWAIT.md">STALLWAIT</a></code>, <code><a href="SEMWAIT.md">SEMWAIT</a></code>, <code><a href="STREAMWAIT.md">STREAMWAIT</a></code> (Blackhole only)</td><td>1 cycle</td></tr>
<tr><td>RISCV semaphore write-request</td><td>1 cycle</td></tr>
<tr><td>RISCV semaphore read-request</td><td>1 cycle</td><td>Issue one per RISCV per cycle</td></tr>
</table>

On Quasar, the Sync Unit also has 32 [tile counters](#tile-counters): it executes [`WAIT_TILES`](WAIT_TILES.md) and [`WAIT_FREE`](WAIT_FREE.md), which wait on them as `STALLWAIT` waits, and the counters take the updates of [`PUSH_TILES`](PUSH_TILES.md) and [`POP_TILES`](POP_TILES.md).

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
} Mutex[8]; // Not mutexes: index 1 on Wormhole, 1 and 5 to 7 on Blackhole, 6 and 7 on Quasar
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

Writes to `SemaphoreAccess[i] = new_val` behave as follows (on Blackhole, provided that the Tensix instruction frontend's clock gater, if enabled, has a hysteresis of at least 1; see [clock gating](../ClockGating.md#hysteresis-of-the-tensix-instruction-frontend)):
```c
atomic {
  if (new_val.Bit[0]) {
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

If a RISCV core is incrementing or decrementing semaphores through this memory-mapped interface, the [RISCV memory ordering](../BabyRISCV/MemoryOrdering.md) rules should be consulted to ensure correct ordering of the semaphore store relative to any other nearby loads and stores.

In particular, a write to `SemaphoreAccess[i]` is not ordered against Tensix instructions which the same RISCV pushes after it. RISCV T<sub>j</sub>'s write-request waits in the PC buffer until the Sync Unit takes it, and the Sync Unit takes it only in a cycle where its round robin over the three threads picks Tensix T<sub>j</sub> and Tensix T<sub>j</sub> has no `SEMINIT`, `SEMPOST`, `SEMGET`, or not yet latched `STALLWAIT` / `SEMWAIT` (or on Blackhole `STREAMWAIT`) ready to issue: the thread's own instruction wins. If Tensix T<sub>j</sub> has a run of those instructions queued and another thread is issuing them too, the write-request can wait until the run is over, and an instruction pushed after the write can join the run and execute first. For example, writing 0 to `SemaphoreAccess[i]` while `Semaphores[i].Value` is 0, then pushing `SEMGET` of semaphore `i`, can leave `Value` at 1: the `SEMGET` finds 0 and leaves it, then the write increments it. A `STALLWAIT` in between is one of those instructions, so it doesn't prevent this by itself. Either of the following does:
* Read `SemaphoreAccess[i]` back after the write, and consume the value before pushing (a read-request from that RISCV isn't accepted while its write-request is waiting).
* Push at least three instructions other than `SEMINIT`, `SEMPOST`, `SEMGET`, `STALLWAIT` and `SEMWAIT` (and on Blackhole `STREAMWAIT`) between the write and the instruction which depends on it, or one instruction which is held at the head of the thread for at least three cycles (for example an [`UNPACR`](UNPACR_Regular.md) held by a `STALLWAIT` which has to wait).

On Quasar, each RISCV T<sub>i</sub> (i from 0 to 3) reaches all 32 semaphores through its own PC buffer window, semaphore `s` at address `0x00810080 + 4 * s`. A load returns `Semaphores[s].Value`, with the same restriction on back-to-back loads as above. A store with bit 0 set is a get and one with bit 0 clear a post; like [`SEMGET`](SEMGET.md) and [`SEMPOST`](SEMPOST.md) on Quasar, it waits while the semaphore is at zero (a get) or at or above its `Max` (a post), and is then applied atomically. The store itself does not wait: RISCV T<sub>i</sub> runs on, and its later stores and the instructions it pushes can take effect before the get or post, up to its next access to the PC buffer window (for example a load of the same semaphore), which waits until the get or post has been applied. As for those instructions, a get or post of a semaphore no `SEMINIT` has initialized is `NonContractualBehavior`.

## Tile counters

Quasar has 32 tile counters, which let a producer and a consumer share a buffer of tiles in L1 by counting tiles rather than handing over a register bank. The four threads share them. Each counts the tiles produced (`Posted`) and consumed (`Acked`), modulo 2<sup>16</sup>, against the buffer's `Capacity`:

```c
struct {
  uint16_t Posted = 0;   // Tiles produced, a running count
  uint16_t Acked = 0;    // Tiles consumed, a running count
  uint16_t Capacity = 0; // The buffer's size in tiles, set by software
} TileCounters[TTArchitecture == Quasar ? 32 : 0];

uint16_t TilesAvailable(uint5_t i) {
  return TileCounters[i].Posted - TileCounters[i].Acked;
}

uint16_t SpaceAvailable(uint5_t i) {
  return TileCounters[i].Capacity - TilesAvailable(i);
}
```

Every change to a counter is one update, which `Update` selects:
```c
void UpdateTileCounter(uint5_t i, uint3_t Update, uint16_t Data) {
  if ((Update == 2 && Data > SpaceAvailable(i)) || (Update == 3 && Data > TilesAvailable(i))) {
    // A post past the free space, or an acknowledgement of tiles not yet posted
    UndefinedBehavior(); // Current hardware detects it only when the count left, modulo 2^16, exceeds the capacity
  }
  switch (Update) {
  case 1: TileCounters[i].Posted = 0; TileCounters[i].Acked = 0; break; // Reset; Capacity is kept
  case 2: TileCounters[i].Posted += Data; break;
  case 3: TileCounters[i].Acked += Data; break;
  case 4: TileCounters[i].Capacity = Data; break;
  default: break;
  }
  uint16_t Available = TileCounters[i].Posted - TileCounters[i].Acked; // TilesAvailable(i)
  if (Available > TileCounters[i].Capacity) {
    // A capacity below what is available (and the cases above where the count does not wrap)
    UndefinedBehavior(); // Current hardware sets the counter's sticky error bit and reports an error
  }
}
```

[`PUSH_TILES`](PUSH_TILES.md) posts tiles and [`POP_TILES`](POP_TILES.md) acknowledges them, but neither updates its counter as it issues. Each enters a queue, one for `PUSH_TILES` and one for `POP_TILES`, each two entries deep and shared by the four threads, and the issuing thread goes on:
```c
struct TileCounterQueueEntry {
  bool InUse = false;
  uint5_t TileCounter;
  uint10_t NumTiles;
  uint3_t WaitMask; // PUSH_TILES: bit p is packer p; POP_TILES: bit u is unpacker u
};
TileCounterQueueEntry PushQueue[TTArchitecture == Quasar ? 2 : 0]; // Entry 0 is the head
TileCounterQueueEntry PopQueue[TTArchitecture == Quasar ? 2 : 0];  // Entry 0 is the head
```

An entry also notes, for each unit in its `WaitMask`, how many L1 accesses had been issued to that unit (by any thread) when it entered the queue: L1 writes for a packer, L1 reads for an unpacker, each run of an auto-loop instruction being one access. Entries leave a queue in order, and only the head waits: it leaves once every one of those accesses has finished, and an entry behind it waits for it even when its own `WaitMask` is clear. When the head of `PushQueue` leaves, it calls `UpdateTileCounter(Head.TileCounter, 2, Head.NumTiles)`, adding `NumTiles` to `Posted`; when the head of `PopQueue` leaves, `UpdateTileCounter(Head.TileCounter, 3, Head.NumTiles)`, adding to `Acked`. So once a post is seen, what the packers in its `WaitMask` wrote before it is in L1 for the tile's readers (the unpackers and the NoC), and once an acknowledgement is seen, the unpackers in its `WaitMask` have finished reading what they read before it. With a clear `WaitMask` the update can land before the packs or unpacks that came before it have touched L1.

[`WAIT_TILES`](WAIT_TILES.md) and [`WAIT_FREE`](WAIT_FREE.md) compare a counter against `NumTiles` with what the queued updates of that counter will take already taken off, whichever thread queued them, so a wait never passes on tiles or space that an earlier `POP_TILES` or `PUSH_TILES` is about to remove:
```c
uint16_t TileCountForWait(uint5_t i, bool Tiles) {
  // Tiles: WAIT_TILES, which compares tiles available; otherwise WAIT_FREE, which compares space available
  uint32_t Queued = 0;
  for (unsigned k = 0; k < 2; ++k) {
    if (Tiles && PopQueue[k].InUse && PopQueue[k].TileCounter == i) { Queued += PopQueue[k].NumTiles; }
    if (!Tiles && PushQueue[k].InUse && PushQueue[k].TileCounter == i) { Queued += PushQueue[k].NumTiles; }
  }
  uint16_t Count = Tiles ? TilesAvailable(i) : SpaceAvailable(i);
  if (Queued >= 1024 || Queued > Count) {
    UndefinedBehavior(); // Current hardware sums Queued in 10 bits and subtracts it modulo 2^16, so the wait can pass
  }
  return Count - Queued;
}
```

Between a thread that produces tiles and a thread that consumes them, these pieces fit together as follows:

![](../../Diagrams/Out/TileCounters.svg)

The following are `UndefinedBehavior`, as the outcome depends on timing:
* A queue entry that, when it enters, has 256 or more of a waited unit's L1 accesses still outstanding (an auto-loop instruction of 256 runs is enough), or that becomes the head after more than 256 later accesses of that unit have finished. Current hardware keeps these counts in 9 bits: the first leaves at once, and the second waits for further, unrelated accesses.
* Using a counter from both a queue and a RISCV store without ordering them: the queues are not ordered against RISCV stores to the counters (nor against each other), so a `POP_TILES` of tiles whose post is still queued, or still on its way from a RISCV core, can land first and acknowledge tiles not yet posted.
* A cycle through a queue: since the threads share each queue in order, if a queued `POP_TILES` waits on an unpack that cannot finish until another thread does something it only does after a `POP_TILES` of its own that is behind it in the queue (or waiting to enter it), the threads stop for good. Likewise for `PUSH_TILES`. Keeping a Tensix's `POP_TILES` on one thread (and its `PUSH_TILES` on one thread) makes each queue's order that thread's program order, so no such cycle can form.

If a queue entry waits on packer 1 or unpacker 2 while that unit holds instructions waiting for a `SrcS` bank, the behavior is `UnsupportedFunctionality`.

The tile's data-movement cores also see counters 0 to 15 of each Tensix coprocessor, through [copies in the overlay](../DataMovement/TileCounters.md); every update of a counter also goes through the [tile counter remapper](../TileCounterRemapper.md), which keeps the two copies in step or sends the update elsewhere.

### RISCV access to tile counters

Each RISCV T<sub>i</sub> (i from 0 to 3) has the tile counters mapped into its address space, starting at address `0x0080C000`: register `r` of counter `i` is at `0x0080C000 + 32 * i + 4 * r`, and bits 1 and 0 of the address are ignored. A store of `Data` there is `TileCounterStore(i, r, Data)`, and a load returns `TileCounterLoad(i, r)`:

```c
void TileCounterStore(uint5_t i, uint3_t r, uint32_t Data) {
  if (r in {0, 5, 6, 7}) {
    NonContractualBehavior(); // Current hardware changes nothing
  }
  UpdateTileCounter(i, r, Data & 0xffff);
}

uint32_t TileCounterLoad(uint5_t i, uint3_t r) {
  if (r in {0, 1}) {
    NonContractualBehavior(); // Current hardware returns 0
  }
  uint16_t Value = 0;
  switch (r) {
  case 2: Value = TilesAvailable(i); break;
  case 3: Value = SpaceAvailable(i); break;
  case 4: Value = TileCounters[i].Capacity; break;
  case 5: Value = TileCounters[i].Posted; break;
  case 6: Value = TileCounters[i].Acked; break;
  case 7: Value = 0; break; // The counter's error bit: 0 unless an update was UndefinedBehavior
  default: break;
  }
  return Value;
}
```
