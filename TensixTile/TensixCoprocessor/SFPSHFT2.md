# `SFPSHFT2` (Vector shuffle or vector bitwise shift)

**Summary:** Performs some kind of bitwise shift within vector lanes, or some kind of shuffle of vector lanes. The exact behavior is determined by the `Mod1` field; see the functional model for descriptions of each mode.

> [!TIP]
> Compared to Wormhole, the major upgrades to `SFPSHFT2` in Blackhole are fixing the hardware bug in `SFPSHFT2_MOD1_SUBVEC_SHFLSHR1` and automatic instruction scheduling.

> [!TIP]
> Compared to Blackhole, the two shift modes of `SFPSHFT2` in Quasar shift `LReg[VD]` itself (there is no `VB`), a shift amount outside the range -31 to 31 gives zero, and `SFPSHFT2_MOD1_SHFT_IMM` is an ordinary mode.

**Backend execution unit:** [Vector Unit (SFPU)](VectorUnit.md), round sub-unit

## Syntax

```c
TT_SFPSHFT2(/*  u4 */ VB,    /* u4 */ VC, /* u4 */ VD, /* u4 */ Mod1)
TT_SFPSHFT2(/* i12 */ (Imm12 & 0xfff), 0, /* u4 */ VD, /* u4 */ Mod1)
```

On Quasar, the syntax is instead:

```c
TT_SFPSHFT2(/* i12 */ (Imm12 & 0xfff), /* u4 */ VC, /* u4 */ VD, /* u4 */ Mod1)
```

## Encoding

![](../../Diagrams/Out/Bits32_SFPSHFT2.svg)

![](../../Diagrams/Out/Bits32_SFPSHFT2b.svg)

On Quasar, bits 23 through 12 are `Imm12` in every mode, and only `SFPSHFT2_MOD1_SHFT_IMM` reads them.

## Cross-lane data movement pattern

Some modes of this instruction involve cross-lane data movement. Assuming all 32 lanes active:

### `SFPSHFT2_MOD1_COPY4`

This mode does not actually involve any cross-lane data movement (merely lanewise movement between registers), but the diagram is included here for reference.

![](../../Diagrams/Out/CrossLane_COPY4.svg)

### `SFPSHFT2_MOD1_SUBVEC_CHAINED_COPY4`

![](../../Diagrams/Out/CrossLane_CHAINED_COPY4.svg)

### `SFPSHFT2_MOD1_SUBVEC_SHFLROR1_AND_COPY4`

![](../../Diagrams/Out/CrossLane_SHFLROR1_AND_COPY4.svg)

### `SFPSHFT2_MOD1_SUBVEC_SHFLROR1`

![](../../Diagrams/Out/CrossLane_SHFLROR1.svg)

### `SFPSHFT2_MOD1_SUBVEC_SHFLSHR1`

On Wormhole (see the functional model for details of the bug in this mode):

![](../../Diagrams/Out/CrossLane_SHFLSHR1.svg)

On Blackhole and Quasar:

![](../../Diagrams/Out/CrossLane_SHFLSHR1_BH.svg)

## Functional model

```c
if (Mod1 > SFPSHFT2_MOD1_SHFT_IMM) { // Mod1 7 - 15
  NonContractualBehavior();
  Mod1 = SFPSHFT2_MOD1_SHFT_LREG; // Current silicon behavior (not architecturally guaranteed)
}
switch (Mod1) {
case SFPSHFT2_MOD1_COPY4: // (Mod1 == 0)
  // Within each lane, move LReg[1..3] into LReg[0..2] and set LReg[3] to 0.
  lanewise {
    if (VD < 12 || LaneConfig.DISABLE_BACKDOOR_LOAD) {
      if (LaneEnabled) {
        LReg[0] = LReg[1];
        LReg[1] = LReg[2];
        LReg[2] = LReg[3];
        LReg[3].u32 = 0;
      }
    }
  }
  break;
case SFPSHFT2_MOD1_SUBVEC_CHAINED_COPY4: {
  // Within each lane, move LReg[1..3] into LReg[0..2], then set LReg[3] from the
  // original LReg[0] eight lanes later, or to 0 in the last eight lanes.
  uint32_t v0[32];
  for (unsigned Lane = 0; Lane < 32; ++Lane) { v0[Lane] = LReg[0][Lane].u32; }
  for (unsigned Lane = 0; Lane < 32; ++Lane) {
    if (VD < 12 || LaneConfig[Lane].DISABLE_BACKDOOR_LOAD) {
      if (LaneEnabled[Lane]) {
        LReg[0][Lane] = LReg[1][Lane];
        LReg[1][Lane] = LReg[2][Lane];
        LReg[2][Lane] = LReg[3][Lane];
        LReg[3][Lane].u32 = Lane < 24 ? v0[Lane + 8] : 0;
      }
    }
  }
  break; }
case SFPSHFT2_MOD1_SUBVEC_SHFLROR1_AND_COPY4: {
  // Within each lane, move LReg[1..3] into LReg[0..2], then within each group of
  // eight lanes of the original VC, rotate lanes right by one lane and assign to L3.
  if (TTArchitecture == Wormhole) {
    for (unsigned Group = 0; Group < 4; ++Group) { RingStage[Group] = LReg[VC][Group * 8 + 7].u32; }
  }
  uint32_t vc[32];
  for (unsigned Lane = 0; Lane < 32; ++Lane) { vc[Lane] = LReg[VC][Lane].u32; }
  for (unsigned Lane = 0; Lane < 32; ++Lane) {
    if (VD < 12 || LaneConfig[Lane].DISABLE_BACKDOOR_LOAD) {
      if (LaneEnabled[Lane]) {
        LReg[0][Lane] = LReg[1][Lane];
        LReg[1][Lane] = LReg[2][Lane];
        LReg[2][Lane] = LReg[3][Lane];
        LReg[3][Lane].u32 = (Lane & 7) != 0 ? vc[Lane - 1] : vc[Lane + 7];
      }
    }
  }
  break; }
case SFPSHFT2_MOD1_SUBVEC_SHFLROR1:
  // Write LReg[VD] from LReg[VC] rotated right by one lane within each group of eight lanes.
  if (TTArchitecture == Wormhole) {
    for (unsigned Group = 0; Group < 4; ++Group) { RingStage[Group] = LReg[VC][Group * 8 + 7].u32; }
  }
  if (VD < 8 || VD == 16) {
    uint32_t vc[32];
    for (unsigned Lane = 0; Lane < 32; ++Lane) { vc[Lane] = LReg[VC][Lane].u32; }
    for (unsigned Lane = 0; Lane < 32; ++Lane) {
      if (LaneEnabled[Lane]) {
        LReg[VD][Lane].u32 = (Lane & 7) != 0 ? vc[Lane - 1] : vc[Lane + 7];
      }
    }
  }
  break;
case SFPSHFT2_MOD1_SUBVEC_SHFLSHR1:
  if (TTArchitecture == Wormhole) {
    // This mode should not be used on Wormhole due to a hardware bug. SFPSHFT2_MOD1_SUBVEC_SHFLROR1 should always be
    // used instead, as the only difference is the first lane of each group, which here takes a value left behind by an
    // earlier instruction (RingStage), and there takes the group's last lane, which is typically the one wanted anyway
    // for butterfly reductions.
    NonContractualBehavior(); // No plausible utility
  }
  // Within each group of eight lanes, shift lanes right by one lane, with the first lane replaced by 0 (on Wormhole,
  // by RingStage).
  if (VD < 8 || VD == 16) {
    uint32_t vc[32];
    for (unsigned Lane = 0; Lane < 32; ++Lane) { vc[Lane] = LReg[VC][Lane].u32; }
    for (unsigned Lane = 0; Lane < 32; ++Lane) {
      if (LaneEnabled[Lane]) {
        LReg[VD][Lane].u32 = (Lane & 7) != 0 ? vc[Lane - 1] : (TTArchitecture == Wormhole ? RingStage[Lane >> 3] : 0);
      }
    }
  }
  break;
case SFPSHFT2_MOD1_SHFT_LREG:
  // Within each lane, shift LReg[VB] left or right by LReg[VC] (on Quasar, shift LReg[VD] by LReg[VC]).
  if (VD < 8 || VD == 16) {
    lanewise {
      if (LaneEnabled) {
        uint32_t x = TTArchitecture == Quasar ? LReg[VD].u32 : LReg[VB].u32;
        LReg[VD].u32 = ShiftByAmount(x, LReg[VC].i32);
      }
    }
  }
  break;
case SFPSHFT2_MOD1_SHFT_IMM:
  // Within each lane, shift LReg[Imm12 & 15] left or right by Imm12 (on Quasar, shift LReg[VD] by Imm12). On Wormhole
  // this mode has limited use (see SFPSHFT for a more general alternative); on Blackhole it is only for SFPLOADMACRO
  // (see below), and issued directly it is NonContractualBehavior; on Quasar it is an ordinary mode.
  if ((TTArchitecture == Wormhole) && ((Imm12 < -31) || (Imm12 > 31))) {
    NonContractualBehavior(); // Use canonical encodings in the [-31,31] range instead
  }
  if ((TTArchitecture == Blackhole) && !ScheduledBySFPLOADMACRO) {
    NonContractualBehavior(); // Issued directly: use SFPSHFT with SFPSHFT_MOD1_ARG_IMM_USE_VC instead
  }
  if (VD < 8 || VD == 16) {
    lanewise {
      if (LaneEnabled) {
        uint32_t x = TTArchitecture == Quasar ? LReg[VD].u32 : LReg[Imm12 & 15].u32;
        LReg[VD].u32 = ShiftByAmount(x, Imm12);
      }
    }
  }
  break;
}

uint32_t ShiftByAmount(uint32_t x, int32_t Amount) {
  if (TTArchitecture == Quasar && (Amount < -31 || Amount > 31)) {
    return 0;
  }
  return Amount >= 0 ? x << (Amount & 31) : x >> ((-Amount) & 31);
}
```

On Wormhole, the Vector Unit (SFPU) also has `RingStage`, the last stage of the ring that carries values from the last lane of each group of eight lanes to the first:

```c
uint32_t RingStage[4] = {0, 0, 0, 0}; // Wormhole only; one per group of eight lanes
```

`SFPSHFT2_MOD1_SUBVEC_SHFLROR1_AND_COPY4` and `SFPSHFT2_MOD1_SUBVEC_SHFLROR1` set it whichever lanes are enabled, even when written to `LoadMacroConfig.InstructionTemplate` rather than executed, and nothing else changes it. `SFPSHFT2_MOD1_SUBVEC_SHFLSHR1` was meant to shift `0` into the first lane of each group, but shifts in `RingStage` instead, so what it writes there is the last lane of each group of `vc` of the most recent of those two modes.

Supporting definitions:
```c
#define SFPSHFT2_MOD1_COPY4 0
#define SFPSHFT2_MOD1_SUBVEC_CHAINED_COPY4 1
#define SFPSHFT2_MOD1_SUBVEC_SHFLROR1_AND_COPY4 2
#define SFPSHFT2_MOD1_SUBVEC_SHFLROR1 3
#define SFPSHFT2_MOD1_SUBVEC_SHFLSHR1 4
#define SFPSHFT2_MOD1_SHFT_LREG 5
#define SFPSHFT2_MOD1_SHFT_IMM 6
```

On Blackhole, `SFPSHFT2_MOD1_SHFT_IMM` is supported in instructions that [`SFPLOADMACRO`](SFPLOADMACRO.md) schedules (`ScheduledBySFPLOADMACRO` is `true` for those, and `false` for an instruction a thread issues), where it gives the round sub-unit a shift by an immediate amount (and `SFPLOADMACRO` can substitute its own `VD` for `VB`). Software should use [`SFPSHFT`](SFPSHFT.md) with `SFPSHFT_MOD1_ARG_IMM_USE_VC` instead of issuing this mode directly. Writing it to `LoadMacroConfig.InstructionTemplate[VD - 12]` (`VD` of 12 to 15 while `LaneConfig.DISABLE_BACKDOOR_LOAD` is clear) executes nothing, as for every other instruction.

## Instruction scheduling

On Wormhole:

If `SFPSHFT2_MOD1_SUBVEC_SHFLROR1_AND_COPY4` is used, software must ensure that on the next cycle, the Vector Unit (SFPU) does not execute an instruction which reads from `LReg[0]` or `LReg[1]` or `LReg[2]` or `LReg[3]`. An [`SFPNOP`](SFPNOP.md) instruction can be inserted to ensure this.

If `SFPSHFT2_MOD1_SUBVEC_SHFLROR1_AND_COPY4` is used, software must ensure that on the next cycle, the Vector Unit (SFPU) does not execute an instruction which writes to `LReg[0]` or `LReg[1]` or `LReg[2]` or `LReg[3]`. An [`SFPNOP`](SFPNOP.md) instruction can be inserted to ensure this.

If `SFPSHFT2_MOD1_SUBVEC_SHFLROR1` or `SFPSHFT2_MOD1_SUBVEC_SHFLSHR1` are used with `VD < 8`, software must ensure that on the next cycle, the Vector Unit (SFPU) does not execute an instruction which reads from `LReg[VD]`. An [`SFPNOP`](SFPNOP.md) instruction can be inserted to ensure this.

If `SFPSHFT2_MOD1_SUBVEC_SHFLROR1_AND_COPY4` or `SFPSHFT2_MOD1_SUBVEC_SHFLROR1` or `SFPSHFT2_MOD1_SUBVEC_SHFLSHR1` are used, software must ensure that on the next cycle, the Vector Unit (SFPU) does not execute an instruction from the following list. An [`SFPNOP`](SFPNOP.md) instruction can be inserted to ensure this.
* `SFPABS`
* `SFPAND`
* `SFPCAST`
* `SFPDIVP2`
* `SFPEXEXP`
* `SFPEXMAN`
* `SFPIADD`
* `SFPLZ`
* `SFPMOV`
* `SFPNOT`
* `SFPOR`
* `SFPSETEXP`
* `SFPSETMAN`
* `SFPSETSGN`
* `SFPSHFT`
* `SFPSHFT2` with `Mod1` being any of `SFPSHFT2_MOD1_COPY4`, `SFPSHFT2_MOD1_SUBVEC_CHAINED_COPY4`, `SFPSHFT2_MOD1_SHFT_LREG`, `SFPSHFT2_MOD1_SHFT_IMM`, or 7 - 15.
* `SFPSTOCHRND`
* `SFPXOR`

One simple way to comply with all of the above requirements is to always insert an `SFPNOP` instruction after any use of `SFPSHFT2_MOD1_SUBVEC_SHFLROR1_AND_COPY4` or `SFPSHFT2_MOD1_SUBVEC_SHFLROR1` or `SFPSHFT2_MOD1_SUBVEC_SHFLSHR1`.

Violations of these scheduling restrictions leave `UnpredictableValue()`s, in every lane, in the `LReg`s involved, and nowhere else:
* An instruction which reads an `LReg` in violation of the first or third restriction writes an `UnpredictableValue()` wherever it writes.
* After `SFPSHFT2_MOD1_SUBVEC_SHFLROR1_AND_COPY4`, a violation of the second or fourth restriction leaves an `UnpredictableValue()` in each of `LReg[0]` through `LReg[3]`.
* After `SFPSHFT2_MOD1_SUBVEC_SHFLROR1` or `SFPSHFT2_MOD1_SUBVEC_SHFLSHR1`, an instruction from the list leaves an `UnpredictableValue()` in its own `LReg[VD]`, and in `LReg[VD & 3]` and `LReg[(VD & 3) + 4]` for the `VD` of the `SFPSHFT2`.

On Blackhole, if `SFPSHFT2_MOD1_SUBVEC_SHFLROR1_AND_COPY4` or `SFPSHFT2_MOD1_SUBVEC_SHFLROR1` or `SFPSHFT2_MOD1_SUBVEC_SHFLSHR1` are used, then on the next cycle, the only instruction that the Vector Unit (SFPU) can accept is `SFPNOP`. If a thread presents any other Vector Unit (SFPU) instruction, then hardware will automatically stall the thread for one cycle. As such, software does not _need_ to insert an `SFPNOP` instruction after these modes of `SFPSHFT2`, but if it does regardless, the sequence of `SFPSHFT2` and `SFPNOP` only requires two cycles rather than three. The reads of `LReg[VC]` by these three modes are not seen by the automatic stalling that follows [`SFPMAD`](SFPMAD.md#instruction-scheduling) and the other instructions which write their result a cycle late, and nor is the read of `VB` by `SFPSHFT2_MOD1_SHFT_LREG` and `SFPSHFT2_MOD1_SHFT_IMM`: if the Vector Unit (SFPU) instruction right before `SFPSHFT2` is such an instruction and writes an `LReg` that `SFPSHFT2` reads in this way, what `SFPSHFT2` computes from it is `UnpredictableValue()`. The reads of `LReg[1]` through `LReg[3]` by `SFPSHFT2_MOD1_SUBVEC_SHFLROR1_AND_COPY4` are not seen either, but they get the late write's value. An [`SFPNOP`](SFPNOP.md) or any unrelated Vector Unit (SFPU) instruction in between is sufficient.

On Quasar, likewise, the only instruction that the Vector Unit (SFPU) can accept on the cycle after these three modes is `SFPNOP`, and hardware stalls the thread automatically. But the reads of `LReg[VC]` by these three modes, and of `LReg[1]` through `LReg[3]` by `SFPSHFT2_MOD1_SUBVEC_SHFLROR1_AND_COPY4`, are not seen by the automatic stalling that follows [`SFPMAD`](SFPMAD.md#instruction-scheduling) and the other instructions which write their result a cycle late: if the Vector Unit (SFPU) instruction right before `SFPSHFT2` is such an instruction and writes one of those `LReg`s, that `LReg` is `UnpredictableValue()` in every lane when `SFPSHFT2` executes. An [`SFPNOP`](SFPNOP.md) or any unrelated Vector Unit (SFPU) instruction in between is sufficient.

> [!CAUTION]
> On Blackhole, automatic stalling does not apply to `SFPSHFT2` instructions executed as part of an [`SFPLOADMACRO`](SFPLOADMACRO.md) sequence. When constructing such sequences, software should ensure at least one idle cycle occurs after an `SFPSHFT2` instruction with `SFPSHFT2_MOD1_SUBVEC_SHFLROR1_AND_COPY4` or `SFPSHFT2_MOD1_SUBVEC_SHFLROR1` or `SFPSHFT2_MOD1_SUBVEC_SHFLSHR1`. Violations of this restriction result in `UndefinedBehavior`.
