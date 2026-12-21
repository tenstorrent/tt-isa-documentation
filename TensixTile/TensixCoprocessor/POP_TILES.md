# `POP_TILES` (Acknowledge tiles of a tile counter)

**Summary:** Adds `NumTiles` to the `Acked` count of [tile counter](SyncUnit.md#tile-counters) `TileCounter`, freeing their space, once every L1 read that the unpackers selected by `UnpackerMask` had been given before it has finished. It waits for those reads in a queue, not in the thread: the issuing thread goes on at once. A consumer issues it after the unpacks that read the tiles, having waited for them with [`WAIT_TILES`](WAIT_TILES.md); [`PUSH_TILES`](PUSH_TILES.md) is the producer's side.

Wormhole and Blackhole do not have this instruction.

**Backend execution unit:** [Sync Unit](SyncUnit.md) (its tile counters)

## Syntax

```c
TT_POP_TILES(/* u3 */ UnpackerMask, /* u10 */ NumTiles, /* u5 */ TileCounter)
```

## Encoding

![](../../Diagrams/Out/Bits32_POP_TILES.svg)

Setting any of bits 23 through 18 is `UnsupportedFunctionality`.

## Functional model

```c
// First waits, holding every later instruction of the thread, while PopQueue is full (PopQueue[1].InUse)
uint32_t k = PopQueue[0].InUse ? 1 : 0;
PopQueue[k].InUse = true;
PopQueue[k].TileCounter = TileCounter;
PopQueue[k].NumTiles = NumTiles;
PopQueue[k].WaitMask = UnpackerMask; // Bit u is unpacker u
```

The new entry also notes how many L1 reads each unpacker in `UnpackerMask` has been given so far, by any thread. It leaves the queue, and calls `UpdateTileCounter(TileCounter, 3, NumTiles)`, once it is at the head and those reads have finished ([tile counters](SyncUnit.md#tile-counters)). Once the acknowledgement is seen, those unpackers have finished reading what they read before the `POP_TILES`, so a producer may overwrite it. With `UnpackerMask` clear, the acknowledgement can land before the unpacks before it have read L1.

## Instruction scheduling

No block mask holds `POP_TILES`: it leaves the thread without passing the [Wait Gate](WaitGate.md), so only an earlier instruction of the same thread that is still held keeps it back. A `POP_TILES` right behind a [`WAIT_TILES`](WAIT_TILES.md) of the same counter in the same thread, with no instruction the wait holds between them, can acknowledge tiles before the wait is met; this is `UndefinedBehavior`, as the outcome depends on timing. An instruction the wait holds, such as the unpack that reads the tiles, removes the hazard.

An acknowledgement of tiles not yet posted is `UndefinedBehavior` (`UpdateTileCounter`). So are the queue hazards listed under [tile counters](SyncUnit.md#tile-counters): 256 or more of a waited unpacker's reads outstanding, a cycle through the queue, which the four threads share (a `POP_TILES` waiting on an unpack that needs another thread's work behind a later `POP_TILES` stops both threads for good), and acknowledgements that race posts or RISCV stores to the counter.

If `UnpackerMask` selects unpacker 2 while it holds instructions waiting for a `SrcS` bank, the behavior is `UnsupportedFunctionality`.
