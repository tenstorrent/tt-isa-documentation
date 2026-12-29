# `WAIT_TILES` (Limit thread execution until a tile counter has tiles available)

**Summary:** Latches a wait, as [`STALLWAIT`](STALLWAIT.md) does: the issuing thread can continue execution until one of the instructions selected by `BlockMask` is reached, and that instruction waits until [tile counter](SyncUnit.md#tile-counters) `TileCounter` has at least `NumTiles` tiles available. A consumer issues it before the unpacks that read the tiles, and [`POP_TILES`](POP_TILES.md) after them. [`WAIT_FREE`](WAIT_FREE.md) waits for space instead.

Wormhole and Blackhole do not have this instruction.

**Backend execution unit:** [Sync Unit](SyncUnit.md)

## Syntax

```c
TT_WAIT_TILES(/* u9 */ BlockMask, /* u10 */ NumTiles, /* u5 */ TileCounter)
```

## Encoding

![](../../Diagrams/Out/Bits32_WAIT_TILES.svg)

## Functional model

The instruction is considered complete once the following happens:
```c
// First waits at the Wait Gate while the thread has a latched wait instruction
WaitGate[CurrentThread].LatchedWaitInstruction.Opcode = WAIT_TILES;
WaitGate[CurrentThread].LatchedWaitInstruction.ConditionMask = 1u << 20;
WaitGate[CurrentThread].LatchedWaitInstruction.SemaphoreMask = 0;
WaitGate[CurrentThread].LatchedWaitInstruction.TileCounter = TileCounter;
WaitGate[CurrentThread].LatchedWaitInstruction.NumTiles = NumTiles;
WaitGate[CurrentThread].LatchedWaitInstruction.BlockMask = BlockMask ? BlockMask : (1u << 6);
```

The [Wait Gate](WaitGate.md) then evaluates the latched wait instruction every cycle, forgetting it once `NumTiles` is zero or `TileCountForWait(TileCounter, true) >= NumTiles`: tiles available, less what the [`POP_TILES`](POP_TILES.md) already queued for the counter (by any thread) will acknowledge. Instructions it blocks can pass from the next cycle on. As for `STALLWAIT`, the new latched wait takes effect immediately, so the instruction after `WAIT_TILES` is always subject to the block mask for at least one cycle, and a new wait instruction never replaces a latched one: it waits until the latched one has been forgotten.

## Block mask

The block mask is [`STALLWAIT`'s](STALLWAIT.md#block-mask). Unpacks need B3 (or B0) in it to be held: an unpack the latched wait does not hold leaves the thread at once, and reads L1 before the tiles may have been posted. `UNPACR_NOP` reads no L1.

## Instruction scheduling

An unpack that the wait does not hold, issued after `WAIT_TILES` while the wait may still be unresolved, is `UndefinedBehavior`, as whether the tiles have been posted when it reads L1 depends on timing. So is a [`POP_TILES`](POP_TILES.md) of the same counter right behind `WAIT_TILES` in the same thread, with no instruction the wait holds between them: no block mask holds `POP_TILES`, so it can acknowledge tiles before the wait is met. An instruction the wait holds, such as the unpack that reads the tiles, removes both hazards. Both rules apply whatever `NumTiles` is, 0 included, though a wait with a `NumTiles` of 0 is met without counting anything: they ask for that sequence, not only for the tiles to have been posted.

`WaitTilesRace` is these rules as a function over the Wait Gate's [instruction history](WaitGate.md#instruction-history), with `Earlier` the `WAIT_TILES` and `SameTileCounter` saying whether `Later` reads the tiles of, or acknowledges, its `TileCounter`; an unpack of that counter on another thread races unless a hand-over shows the wait met (a `POP_TILES` races only on the wait's own thread):

```c
enum TileRace : uint1_t {
  InOrder,       // As if Earlier finished before Later started
  RaceUndefined, // UndefinedBehavior: whether the wait was met when Later took effect depends on timing
};

// Whether Later reads (an unpack) or writes (a pack) the tiles of the tile counter Earlier waits on, or acknowledges
// (POP_TILES) or posts (PUSH_TILES) tiles on it.
bool SameTileCounter(const IssuedInstruction& Earlier, const IssuedInstruction& Later);

TileRace WaitTilesRace(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  if (TTArchitecture == Quasar) {
    if (Earlier.Opcode == WAIT_TILES && Later.Opcode != UNPACR_NOP && BlockMaskBits(Later.Opcode) == 0x009 &&
        SameTileCounter(Earlier, Later) && !WaitMetBefore(Earlier, Later)) {
      return RaceUndefined;
    }
    if (Earlier.Opcode == WAIT_TILES && Later.Opcode == POP_TILES && SameTileCounter(Earlier, Later) &&
        Earlier.Thread == Later.Thread && !WaitMetBefore(Earlier, Later)) {
      return RaceUndefined;
    }
  }
  return InOrder;
}
```
