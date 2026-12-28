# `SHIFTXB` (Shift or rotate one row of `SrcB` left by one lane)

**Summary:** One row of `SrcB` is either rotated left by one lane, or shifted left by one lane and the rightmost lane set to zero.

This instruction is `NonContractualBehavior`; its only known usage is debug code that dumps `SrcB`.

**Backend execution unit:** [Matrix Unit (FPU)](MatrixUnit.md)

## Syntax

```c
TT_SHIFTXB(/* u2 */ AddrMod,
           /* bool */ ShiftInZero,
           /* u6 */ SrcRow)
```

## Encoding

![](../../Diagrams/Out/Bits32_SHIFTXB.svg)

On Blackhole, `AddrMod` is a `u3` rather than a `u2`, giving this encoding:

![](../../Diagrams/Out/Bits32_SHIFTXB_BH.svg)

On Quasar, the encoding is Blackhole's, except that `SrcRow` is bits 6 through 0.

## Cross-lane data movement pattern

When `ShiftInZero==false`:

![](../../Diagrams/Out/CrossLane_SHIFTXB0.svg)

When `ShiftInZero==true`:

![](../../Diagrams/Out/CrossLane_SHIFTXB1.svg)

## Functional model

This instruction will, if necessary, spend time waiting at the Wait Gate before being dispatched to the Matrix Unit (FPU):

```c
while (SrcB[MatrixUnit.SrcBBank].AllowedClient != MatrixUnit) {
  wait;
}
```

Once dispatched to the Matrix Unit (FPU):
```c
NonContractualBehavior(); // Only known usage is debug dumps of SrcB
if (TTArchitecture == Quasar) {
  if (Insn.Bits[9:7] != 0 || Insn.Bits[13:11] != 0 || Insn.Bits[23:17] != 0) {
    UnsupportedFunctionality();
  }
  if (Config[0].SRC_ACCESS_CFG_math_view_srcb_as_one_bank) {
    UnsupportedFunctionality();
  }
  if (SrcB[MatrixUnit.SrcBBank].Packed) {
    UnsupportedFunctionality(); // A bank of packed MXFP4_2x data
  }
  SrcRow = (SrcRow + RWCs[CurrentThread].SrcB) & 0x3f;

  // Each cell moves whole, a zero-flagged one as +0, and no datum of the row is zero-flagged afterwards.
  uint20_t Old[16];
  for (unsigned Column = 0; Column < 16; ++Column) {
    Old[Column] = SrcB[MatrixUnit.SrcBBank].ZeroFlag[SrcRow][Column] ? 0 : SrcB[MatrixUnit.SrcBBank][SrcRow][Column];
  }
  for (unsigned Column = 0; Column < 16; ++Column) {
    SrcB[MatrixUnit.SrcBBank][SrcRow][Column] = Column < 15 ? Old[Column + 1] : ShiftInZero ? 0 : Old[0];
    SrcB[MatrixUnit.SrcBBank].ZeroFlag[SrcRow][Column] = false;
  }

  ApplyAddrMod(AddrMod);
  return;
}
SrcRow = (SrcRow + RWCs[CurrentThread].SrcB) & 0x3f;

uint19_t Column0 = SrcB[MatrixUnit.SrcBBank][SrcRow][0];
for (unsigned Column = 0; Column < 15; ++Column) {
  SrcB[MatrixUnit.SrcBBank][SrcRow][Column] = SrcB[MatrixUnit.SrcBBank][SrcRow][Column + 1];
}
SrcB[MatrixUnit.SrcBBank][SrcRow][15] = ShiftInZero ? 0 : Column0;

ApplyAddrMod(AddrMod);
```

On Quasar, as for [`MOVB2A`](MOVB2A.md), software uses [`STALLWAIT`](STALLWAIT.md) on the `SrcB`-valid condition with block bit B6 before a `SHIFTXB` that is the first read of a `SrcB` bank that an unpack has just filled (a [hardware bug](SrcASrcB.md#hardware-bug-the-first-srcb-read-after-an-unpack-on-quasar)).

## Instruction scheduling

This section describes Wormhole and Blackhole, but for the last paragraph.

If `SHIFTXB` is used, then on the next cycle, the Matrix Unit (FPU) is not able to accept any instruction. If a thread presents any Matrix Unit (FPU) instruction, then hardware will automatically stall the thread for one cycle.

On Quasar, due to a hardware bug, a `SHIFTXB` held at the Matrix Unit while a [`ZEROSRC`](ZEROSRC.md) is still clearing moves its row once more for each cycle it is held, so with fewer than two instructions between a `ZEROSRC` and a `SHIFTXB` on the same thread, the row can be rotated or shifted twice; a `SHIFTXB` on another thread can be held in the same way. Software puts at least two instructions (`NOP`s will do) between a `ZEROSRC` and a `SHIFTXB` on one thread, and does not issue a `SHIFTXB` on one thread while another thread can be issuing a `ZEROSRC`.

`SHIFTXBAfterZEROSRC` is that paragraph as a function over the Wait Gate's [instruction history](WaitGate.md#instruction-history), returning a [`SrcRace`](SrcASrcB.md#instruction-scheduling), with `Earlier` the `ZEROSRC` and `Later` the `SHIFTXB`; another thread's `ZEROSRC` is ordered before it only by a hand-over after a `STALLWAIT` on the Matrix Unit (C6):

```c
SrcRace SHIFTXBAfterZEROSRC(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  if (TTArchitecture == Quasar) {
    if (Earlier.Opcode == ZEROSRC && InstructionsBetween(Earlier, Later) < 2 &&
        !(WaitedFor(Earlier, 6, Later) && Earlier.Thread != Later.Thread)) {
      return LaterUnpredictable;
    }
  }
  return InOrder;
}
```
