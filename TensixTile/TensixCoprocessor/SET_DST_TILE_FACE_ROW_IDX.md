# `SET_DST_TILE_FACE_ROW_IDX` (Set unpacker and packer `Dst` address counters)

**Summary:** Sets the `Tile`, `Face` or `Row` `Dst` [address counter](ADCs.md#quasars-address-counters), or all three, of the unpackers and packers that `EngineSel` selects: `Dst` is the side each engine writes (the register file for an unpacker; L1 for a packer). [`SET_SRC_TILE_FACE_ROW_IDX`](SET_SRC_TILE_FACE_ROW_IDX.md) does the same for the `Src` counters, and [`INC_DST_TILE_FACE_ROW_IDX`](INC_DST_TILE_FACE_ROW_IDX.md) adds to the counters instead.

Wormhole and Blackhole do not have this instruction; their unpackers and packers use [ADCs](ADCs.md) instead.

**Backend execution unit:** the unpackers and packers (their address counters)

## Syntax

```c
TT_SET_DST_TILE_FACE_ROW_IDX(/* u2 */ TileFaceRowSel, /* u3 */ EngineSel, /* u18 */ Value)
```

## Encoding

![](../../Diagrams/Out/Bits32_SET_DST_TILE_FACE_ROW_IDX.svg)

## Functional model

```c
if (Insn.Bit[23]) {
  UnsupportedFunctionality();
}
if (TileFaceRowSel != 0 && Value > 0x7FF) {
  NonContractualBehavior();
  // Current silicon takes only the low 11 bits of Value for Face and Row, as below
}
bool Tile = TileFaceRowSel == 0 || TileFaceRowSel == 3;
bool Face = TileFaceRowSel == 1 || TileFaceRowSel == 3;
bool Row = TileFaceRowSel == 2 || TileFaceRowSel == 3;
for (unsigned e = 0; e < 5; ++e) {
  bool Selected = EngineSel == e || (EngineSel == 5 && e <= 2) || (EngineSel == 6 && e >= 3) || EngineSel == 7;
  if (Selected) {
    if (Tile) { AddressCounters[e].Dst.Tile = Value; }
    if (Face) { AddressCounters[e].Dst.Face = Value & 0x7FF; }
    if (Row) { AddressCounters[e].Dst.Row = Value & 0x7FF; }
  }
}
```

Software should not set `Face` or `Row` with a `Value` above 0x7FF; current hardware takes only its low 11 bits, zero-extended for `Face`, which has 18 bits.

## Instruction scheduling

Within one thread, this instruction takes effect in program order with the thread's unpacks and packs: it waits until each engine it selects has taken its counters for every earlier unpack or pack of the thread, and a later unpack or pack sees the new counters. No [`STALLWAIT`](STALLWAIT.md) is needed between them.

The counters are shared by all threads, and nothing orders one thread's instructions against another's: if two threads use one engine (its unpacks or packs, or instructions like this one that change its counters) without making sure one has finished before the other starts, the behavior is `UndefinedBehavior`.

If `EngineSel` selects unpacker 2 (`EngineSel` 2, 5 or 7) or packer 1 (4, 6 or 7) while that engine's auto-loop (which captures a group of the engine's instructions to run several times) is capturing a group, the behavior is `UndefinedBehavior`: from the thread that is capturing the group, the instruction waits for the loop, which waits for the rest of the group, which the thread holds back behind the instruction, so the thread stops for good. Before a group's first instruction or after its last, it is fine. If it selects one of those two engines while the engine holds instructions waiting for a `SrcS` bank, the behavior is `UnsupportedFunctionality`.
