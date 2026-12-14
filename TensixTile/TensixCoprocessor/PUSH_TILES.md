# `PUSH_TILES` (Post tiles to a tile counter)

**Summary:** Adds `NumTiles` to the `Posted` count of [tile counter](SyncUnit.md#tile-counters) `TileCounter`, once every L1 write that the packers selected by `PackerMask` had been given before it has finished. It waits for those writes in a queue, not in the thread: the issuing thread goes on at once. A producer issues it after the packs that write the tiles, having waited for space with [`WAIT_FREE`](WAIT_FREE.md); [`POP_TILES`](POP_TILES.md) is the consumer's side.

Wormhole and Blackhole do not have this instruction.

**Backend execution unit:** [Sync Unit](SyncUnit.md) (its tile counters)

## Syntax

```c
TT_PUSH_TILES(/* u2 */ PackerMask, /* u10 */ NumTiles, /* u5 */ TileCounter)
```

## Encoding

![](../../Diagrams/Out/Bits32_PUSH_TILES.svg)

Setting any of bits 23 through 17 is `UnsupportedFunctionality`.

## Functional model

```c
// First waits, holding every later instruction of the thread, while PushQueue is full (PushQueue[1].InUse)
unsigned k = PushQueue[0].InUse ? 1 : 0;
PushQueue[k].InUse = true;
PushQueue[k].TileCounter = TileCounter;
PushQueue[k].NumTiles = NumTiles;
PushQueue[k].WaitMask = PackerMask; // Bit p is packer p
```

The new entry also notes how many L1 writes each packer in `PackerMask` has been given so far, by any thread. It leaves the queue, and calls `UpdateTileCounter(TileCounter, 2, NumTiles)`, once it is at the head and those writes have finished ([tile counters](SyncUnit.md#tile-counters)). Once the post is seen, everything those packers wrote before the `PUSH_TILES` is in L1. With `PackerMask` clear, the post can land before the packs before it have written L1.

## Instruction scheduling

No block mask holds `PUSH_TILES`: it leaves the thread without passing the [Wait Gate](WaitGate.md), so only an earlier instruction of the same thread that is still held keeps it back. A `PUSH_TILES` right behind a [`WAIT_FREE`](WAIT_FREE.md) of the same counter in the same thread, with no instruction the wait holds between them, can post before the wait is met; this is `UndefinedBehavior`, as the outcome depends on timing. An instruction the wait holds, such as the pack that writes the tiles, removes the hazard.

A post past the counter's free space is `UndefinedBehavior` (`UpdateTileCounter`). So are the queue hazards listed under [tile counters](SyncUnit.md#tile-counters): 256 or more of a waited packer's writes outstanding, a cycle through the queue, which the four threads share, and posts that race RISCV stores to the counter.

If `PackerMask` selects packer 1 while it holds instructions waiting for a `SrcS` bank, the behavior is `UnsupportedFunctionality`.
