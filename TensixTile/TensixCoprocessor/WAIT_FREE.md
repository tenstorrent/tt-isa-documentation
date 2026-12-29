# `WAIT_FREE` (Limit thread execution until a tile counter has space available)

**Summary:** Latches a wait, as [`STALLWAIT`](STALLWAIT.md) does: the issuing thread can continue execution until one of the instructions selected by `BlockMask` is reached, and that instruction waits until [tile counter](SyncUnit.md#tile-counters) `TileCounter` has space for at least `NumTiles` more tiles. A producer issues it before the packs that write the tiles, and [`PUSH_TILES`](PUSH_TILES.md) after them. [`WAIT_TILES`](WAIT_TILES.md) waits for tiles instead.

Wormhole and Blackhole do not have this instruction.

**Backend execution unit:** [Sync Unit](SyncUnit.md)

## Syntax

```c
TT_WAIT_FREE(/* u9 */ BlockMask, /* u10 */ NumTiles, /* u5 */ TileCounter)
```

## Encoding

![](../../Diagrams/Out/Bits32_WAIT_FREE.svg)

## Functional model

The instruction is considered complete once the following happens:
```c
// First waits at the Wait Gate while the thread has a latched wait instruction
WaitGate[CurrentThread].LatchedWaitInstruction.Opcode = WAIT_FREE;
WaitGate[CurrentThread].LatchedWaitInstruction.ConditionMask = 1u << 20;
WaitGate[CurrentThread].LatchedWaitInstruction.SemaphoreMask = 0;
WaitGate[CurrentThread].LatchedWaitInstruction.TileCounter = TileCounter;
WaitGate[CurrentThread].LatchedWaitInstruction.NumTiles = NumTiles;
WaitGate[CurrentThread].LatchedWaitInstruction.BlockMask = BlockMask ? BlockMask : (1u << 6);
```

The [Wait Gate](WaitGate.md) then evaluates the latched wait instruction every cycle, forgetting it once `NumTiles` is zero or `TileCountForWait(TileCounter, false) >= NumTiles`: space available, less what the [`PUSH_TILES`](PUSH_TILES.md) already queued for the counter (by any thread) will post. Instructions it blocks can pass from the next cycle on. As for `STALLWAIT`, the new latched wait takes effect immediately, so the instruction after `WAIT_FREE` is always subject to the block mask for at least one cycle, and a new wait instruction never replaces a latched one: it waits until the latched one has been forgotten.

## Block mask

The block mask is [`STALLWAIT`'s](STALLWAIT.md#block-mask). Packs need B2 (or B0) in it to be held: a pack the latched wait does not hold leaves the thread at once, and writes the buffer before its space may have been freed.

## Instruction scheduling

A pack that the wait does not hold, issued after `WAIT_FREE` while the wait may still be unresolved, is `UndefinedBehavior`, as whether the space has been freed when it writes L1 depends on timing. So is a [`PUSH_TILES`](PUSH_TILES.md) of the same counter right behind `WAIT_FREE` in the same thread, with no instruction the wait holds between them: no block mask holds `PUSH_TILES`, so it can post tiles before the wait is met. An instruction the wait holds, such as the pack that writes the tiles, removes both hazards. Both rules apply whatever `NumTiles` is, 0 included, though a wait with a `NumTiles` of 0 is met without counting anything: they ask for that sequence, not only for the space to have been freed.

`WaitFreeRace` is these rules as a function, in the terms of [`WAIT_TILES`'s](WAIT_TILES.md#instruction-scheduling), with `Earlier` the `WAIT_FREE`:

```c
TileRace WaitFreeRace(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  if (TTArchitecture == Quasar) {
    if (Earlier.Opcode == WAIT_FREE && BlockMaskBits(Later.Opcode) == 0x005 && SameTileCounter(Earlier, Later) &&
        !WaitMetBefore(Earlier, Later)) {
      return RaceUndefined;
    }
    if (Earlier.Opcode == WAIT_FREE && Later.Opcode == PUSH_TILES && SameTileCounter(Earlier, Later) &&
        Earlier.Thread == Later.Thread && !WaitMetBefore(Earlier, Later)) {
      return RaceUndefined;
    }
  }
  return InOrder;
}
```
