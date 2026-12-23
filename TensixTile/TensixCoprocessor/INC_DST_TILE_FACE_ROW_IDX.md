# `INC_DST_TILE_FACE_ROW_IDX` (Increment unpacker and packer `Dst` address counters)

**Summary:** Adds to the `Tile` `Dst` [address counter](ADCs.md#quasars-address-counters) of the unpackers and packers that `EngineSel` selects: `Dst` is the side each engine writes (the register file for an unpacker; L1 for a packer). [`INC_SRC_TILE_FACE_ROW_IDX`](INC_SRC_TILE_FACE_ROW_IDX.md) does the same for the `Src` counters. Software should use [`SET_DST_TILE_FACE_ROW_IDX`](SET_DST_TILE_FACE_ROW_IDX.md) for the `Face` and `Row` counters: with `TileFaceRowSel` other than 0, this instruction is `NonContractualBehavior`, as current hardware adds the `Face` and `Row` steps to all five engines whatever `EngineSel` says.

Wormhole and Blackhole do not have this instruction; their unpackers and packers use [ADCs](ADCs.md) instead.

**Backend execution unit:** the unpackers and packers (their address counters)

## Syntax

```c
TT_INC_DST_TILE_FACE_ROW_IDX(/* u2 */ TileFaceRowSel, /* u3 */ EngineSel, /* u18 */ Value)
```

## Encoding

![](../../Diagrams/Out/Bits32_INC_DST_TILE_FACE_ROW_IDX.svg)

## Functional model

```c
if (Insn.Bit[23]) {
  UnsupportedFunctionality();
}
if (TileFaceRowSel != 0) {
  NonContractualBehavior();
  // Current silicon steps Face and Row as below, of all five engines whatever EngineSel says
}
bool Tile = TileFaceRowSel == 0 || TileFaceRowSel == 3;
bool Face = TileFaceRowSel == 1 || TileFaceRowSel == 3;
bool Row = TileFaceRowSel == 2 || TileFaceRowSel == 3;
for (unsigned e = 0; e < 5; ++e) {
  bool Selected = EngineSel == e || (EngineSel == 5 && e <= 2) || (EngineSel == 6 && e >= 3) || EngineSel == 7;
  if (Tile && Selected) { AddressCounters[e].Dst.Tile += Value; }
  uint7_t Step = (1 << (Value & 7)) >> 1; // 0, 1, 2, 4, 8, 16, 32 or 64
  if (Face) { AddressCounters[e].Dst.Face += Step; }
  if (Row) { AddressCounters[e].Dst.Row += Step; }
}
```

The additions are modulo 2<sup>18</sup> (`Tile`, `Face`) or 2<sup>11</sup> (`Row`). An increment of `Tile` is not wrapped at the tile count that bounds an unpack's own `Tile` steps.

## Instruction scheduling

Within one thread, this instruction takes effect in program order with the thread's unpacks and packs: it waits until each engine it selects has taken its counters for every earlier unpack or pack of the thread, and a later unpack or pack sees the new counters. No [`STALLWAIT`](STALLWAIT.md) is needed between them. An `INC_` with `TileFaceRowSel` other than 0 changes all five engines' counters, so it is ordered in this way against unpacks and packs on engines it does not select, too.

The counters are shared by all threads, and nothing orders one thread's instructions against another's: if two threads use one engine (its unpacks or packs, or instructions like this one that change its counters) without making sure one has finished before the other starts, the behavior is `UndefinedBehavior`.

If `EngineSel` selects unpacker 2 (`EngineSel` 2, 5 or 7) or packer 1 (4, 6 or 7) while that engine's auto-loop (which captures a group of the engine's instructions to run several times) is capturing a group, the behavior is `UndefinedBehavior`: from the thread that is capturing the group, the instruction waits for the loop, which waits for the rest of the group, which the thread holds back behind the instruction, so the thread stops for good. Before a group's first instruction or after its last, it is fine. If it selects one of those two engines while the engine holds instructions waiting for a `SrcS` bank, the behavior is `UnsupportedFunctionality`.
