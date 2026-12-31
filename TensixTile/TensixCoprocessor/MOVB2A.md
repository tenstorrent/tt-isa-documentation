# `MOVB2A` (Move one row or four rows from `SrcB` to `SrcA`)

**Summary:** Move one row of datums from `SrcB` to `SrcA`, or move an aligned block of four rows of datums from `SrcB` to `SrcA`. On Quasar, an aligned block of eight rows can also be moved.

**Backend execution unit:** [Matrix Unit (FPU)](MatrixUnit.md)

## Syntax

```c
TT_MOVB2A(/* u6 */ SrcARow,
          /* u2 */ AddrMod,
         (/* bool */ Move4Rows) << 1,
          /* u6 */ SrcBRow)
```

On Quasar, the syntax is instead:

```c
TT_MOVB2A(/* u7 */ SrcARow,
          /* u3 */ AddrMod,
          /* u2 */ Rows,
          /* u12 */ SrcBRow)
```

## Encoding

![](../../Diagrams/Out/Bits32_MOVB2A.svg)

On Blackhole, `AddrMod` is a `u3` rather than a `u2`, giving this encoding:

![](../../Diagrams/Out/Bits32_MOVB2A_BH.svg)

On Quasar, `SrcBRow` is bits 11 through 0, `Rows` bits 13 and 12, `AddrMod` bits 16 through 14 and `SrcARow` bits 23 through 17. `Rows` is 0 for one row, 1 for four rows and 2 for eight rows. Only the low six bits of `SrcARow` plus `RWCs[CurrentThread].SrcA`, and of `SrcBRow` plus `RWCs[CurrentThread].SrcB`, select a row.

## Functional model

This instruction will, if necessary, spend time waiting at the Wait Gate before being dispatched to the Matrix Unit (FPU):

```c
while (SrcB[MatrixUnit.SrcBBank].AllowedClient != MatrixUnit) {
  wait;
}
```

Once dispatched to the Matrix Unit (FPU):
```c
if (TTArchitecture == Quasar) {
  // Quasar has a single configuration state.
  auto& ConfigState = Config[0];
  uint8_t SrcAFmt = ConfigState.ALU_FORMAT_SPEC_REG_SrcA_override ? ConfigState.ALU_FORMAT_SPEC_REG_SrcA_val
                                                                  : ConfigState.ALU_FORMAT_SPEC_REG0_SrcA;
  if (!ThreadConfig[CurrentThread].DISABLE_IMPLIED_SRCA_FMT_Base) {
    SrcAFmt = ImpliedSrcAFmt[MatrixUnit.SrcABank];
  }
  uint8_t SrcBFmt = ConfigState.ALU_FORMAT_SPEC_REG_SrcB_override ? ConfigState.ALU_FORMAT_SPEC_REG_SrcB_val
                                                                  : ConfigState.ALU_FORMAT_SPEC_REG1_SrcB;
  if (!ThreadConfig[CurrentThread].DISABLE_IMPLIED_SRCB_FMT_Base) {
    SrcBFmt = ImpliedSrcBFmt[MatrixUnit.SrcBBank];
  }
  bool Packed = SrcAFmt in {MXFP4_2x_A, MXFP4_2x_B};
  bool INT8MathEnabled = ConfigState.ALU_ACC_CTRL_INT8_math_enabled;
  uint2_t FidelityPhase = RWCs[CurrentThread].FidelityPhase + ThreadConfig[CurrentThread].FIDELITY_BASE_Phase;
  if (ThreadConfig[CurrentThread].FP16A_FORCE_Enable
   || SrcBFmt in {MXFP4_2x_A, MXFP4_2x_B}
   || (Packed && FidelityPhase != 0)
   || ConfigState.SRC_ACCESS_CFG_math_view_srca_as_one_bank
   || ConfigState.SRC_ACCESS_CFG_math_view_srcb_as_one_bank
   || Rows == 3
   || (!Packed && Unpackers[0].MoveStride == 2)
   || (Packed && (INT8MathEnabled || Unpackers[0].MoveStride != 0 || Unpackers[0].MoveHalf == 2))) {
    UnsupportedFunctionality();
  }

  // Determine the row range.
  uint32_t NumRows = Rows == 0 ? 1 : Rows == 1 ? 4 : 8;
  SrcARow = (SrcARow + RWCs[CurrentThread].SrcA) & 0x3f;
  SrcBRow = (SrcBRow + RWCs[CurrentThread].SrcB) & 0x3f;
  if ((SrcARow & (NumRows - 1)) != 0 || (SrcBRow & (NumRows - 1)) != 0) {
    UnsupportedFunctionality(); // Misaligned
  }
  if (SrcA[MatrixUnit.SrcABank].AllowedClient != SrcClient::MatrixUnit) {
    UndefinedBehavior();
  }
  if (SrcB[MatrixUnit.SrcBBank].Packed) {
    UndefinedBehavior(); // Reading whole datums from a bank of packed MXFP4_2x data
  }
  if (!Packed && Unpackers[0].MoveStride == 1) {
    // After a 16-bit tilize into SrcA, the move writes row 16 * (Row % 4) + Row / 4 for each row it names.
    NonContractualBehavior();
  }
  if (Packed) {
    // The half written is the one unpacker 0's last write into SrcA used, not one the move's rows name.
    NonContractualBehavior();
  }
  SrcA[MatrixUnit.SrcABank].Packed = Packed;

  // Copy the rows: each datum bit for bit, a zero-flagged one as +0; with INT8_math_enabled, bits 17
  // and 16 (the top two magnitude bits of an integer "8") become 0.
  for (unsigned i = 0; i < NumRows; ++i) {
    for (unsigned Column = 0; Column < 16; ++Column) {
      uint19_t Val = SrcB[MatrixUnit.SrcBBank][SrcBRow + i][Column] & 0x7ffff;
      if (SrcB[MatrixUnit.SrcBBank].ZeroFlag[SrcBRow + i][Column]) { Val = 0; }
      if (INT8MathEnabled) {
        Val.Bits[17:16] = 0;
      } else if (FidelityPhase.Bit[1]) {
        // SrcB reaches the move through the multipliers' SrcB path, which takes the mantissa slice of the phase:
        // mantissa bits 1 and 0 become bits 9 and 8, bits 7 to 3 become 0.
        Val.Bits[17:16] = Val.Bits[9:8];
        Val.Bits[15:11] = 0;
      }
      uint6_t Row = SrcARow + i;
      if (Packed) {
        // One half of a cell: sign, top mantissa bit and exponent.
        uint10_t Half = (Val.Bits[18:17] << 8) | Val.Bits[7:0];
        Row &= 31;
        if (Unpackers[0].MoveHalf == 1) {
          SrcA[MatrixUnit.SrcABank][Row][Column] = (SrcA[MatrixUnit.SrcABank][Row][Column] & 0x3ff) | (Half << 10);
          SrcA[MatrixUnit.SrcABank].UpperZeroFlag[Row][Column] = false;
        } else {
          SrcA[MatrixUnit.SrcABank][Row][Column] = (SrcA[MatrixUnit.SrcABank][Row][Column] & 0xffc00) | Half;
          SrcA[MatrixUnit.SrcABank].ZeroFlag[Row][Column] = false;
        }
      } else {
        if (Unpackers[0].MoveStride == 1) { Row = 16 * (Row % 4) + Row / 4; }
        SrcA[MatrixUnit.SrcABank][Row][Column] = Val;
        SrcA[MatrixUnit.SrcABank].ZeroFlag[Row][Column] = false;
      }
    }
  }

  // Advance the RWCs.
  ApplyAddrMod(AddrMod);
  return;
}
uint1_t StateID = ThreadConfig[CurrentThread].CFG_STATE_ID_StateID;
auto& ConfigState = Config[StateID];
uint4_t SrcBFmt = ConfigState.ALU_FORMAT_SPEC_REG_SrcB_override ? ConfigState.ALU_FORMAT_SPEC_REG_SrcB_val
                                                                : ConfigState.ALU_FORMAT_SPEC_REG1_SrcB;
if ((TTArchitecture == Blackhole) && !ThreadConfig[CurrentThread].DISABLE_IMPLIED_SRCB_FMT_Base) {
  SrcBFmt = ImpliedSrcBFmt[MatrixUnit.SrcBBank];
}
if (ThreadConfig[CurrentThread].FP16A_FORCE_Enable) {
  NonContractualBehavior(); // No known usage
  // The move runs as if SrcBFmt were FP16.
  SrcBFmt = FP16;
}
bool FlushDenormals = !ConfigState.ALU_ACC_CTRL_Zero_Flag_disabled_src;

// Determine the row range.
uint32_t NumRows;
SrcARow += RWCs[CurrentThread].SrcA;
SrcBRow += RWCs[CurrentThread].SrcB;
if (Move4Rows) {
  if ((SrcARow & 3) != 0) {
    // The SrcA rows are not aligned down (the SrcB rows still are); no known usage
    NonContractualBehavior();
  }
  NumRows = 4;
  SrcARow &= 0x3f;
  SrcBRow &= 0x3c;
} else {
  NumRows = 1;
  SrcARow &= 0x3f;
  SrcBRow &= 0x3f;
}

// Actually copy the row(s): none past the aligned group of 16 SrcA rows that contains the first.
for (unsigned i = 0; i < NumRows; ++i) {
  if (((SrcARow + i) & ~15) != (SrcARow & ~15)) { continue; }
  for (unsigned Column = 0; Column < 16; ++Column) {
    if (LaneConfig[Column / 2].BLOCK_DEST_MOV.Bit[Column & 1]) { continue; }
    uint19_t SrcVal = SrcB[MatrixUnit.SrcBBank][SrcBRow + i][Column];
    if (FlushDenormals && (SrcVal & 0xff) == 0) { SrcVal = 0; }
    SrcVal = TruncateSrc(SrcVal, SrcBFmt);
    SrcA[MatrixUnit.SrcABank][SrcARow + i][Column] = SrcVal;
  }
}
if (TTArchitecture == Blackhole) {
  // Blackhole erratum: SrcA rows SrcARow + 4 through SrcARow + 7 that are in the same
  // aligned group of 16 rows as SrcARow can also become zero, for one-row and four-row moves
  // alike (so none when SrcARow % 16 == 12). In practice, they become zero when the last
  // Matrix Unit (FPU) instruction to read Dst read eight rows of it at once (MVMUL, DOTPV, ELWMUL,
  // or ELWADD / ELWSUB accumulating onto Dst), or when no such instruction has read Dst since reset;
  // they keep their contents when it was MOVD2A, MOVD2B, GAPOOL or GMPOOL. Instructions that
  // don't read Dst (e.g. ELWADD without accumulation, MOVA2D, MOVB2D, MOVB2A, TRNSPSRCB, ZEROACC)
  // don't change which.
  for (unsigned i = 4; i < 8; ++i) {
    if (((SrcARow + i) & ~15) != (SrcARow & ~15)) { continue; }
    for (unsigned Column = 0; Column < 16; ++Column) {
      if (LaneConfig[Column / 2].BLOCK_DEST_MOV.Bit[Column & 1]) { continue; }
      if (UnpredictableValue()) { SrcA[MatrixUnit.SrcABank][SrcARow + i][Column] = 0; }
    }
  }
}

// Advance the RWCs.
ApplyAddrMod(AddrMod);
```

On Quasar, the first `MOVB2A` (or other Matrix Unit (FPU) instruction reading `SrcB`) to read a `SrcB` bank that an unpack has just filled can read some of that unpack's datums with the bank's old exponents (a [hardware bug](SrcASrcB.md#hardware-bug-the-first-srcb-read-after-an-unpack-on-quasar)): software uses [`STALLWAIT`](STALLWAIT.md#quasar) on the `SrcB`-valid condition with block bit B6 before that first read.

On Blackhole, to keep SrcA rows `SrcARow + 4` through `SrcARow + 7` intact, software should issue a `MOVD2A`, `MOVD2B`, `GAPOOL` or `GMPOOL` after the last `MVMUL`, `DOTPV`, `ELWMUL`, or accumulating `ELWADD` / `ELWSUB` (or after reset, if there was none), and before the `MOVB2A`.

## Instruction scheduling

This section describes Wormhole and Blackhole.

`MOVB2A` does not wait at the Wait Gate for `SrcA[MatrixUnit.SrcABank].AllowedClient == SrcClient::MatrixUnit`: it writes the bank that `MatrixUnit.SrcABank` selects even while the Unpackers own it, which is the bank unpacker 0 writes next. So it can race an [`UNPACR`](UNPACR_Regular.md) into that bank or an [`UNPACR_NOP`](UNPACR_NOP.md#clearing-srca-or-srcb) that clears it, issued before or after it, by the same thread or another: [`SrcMoveAfterUnpack` and `UnpackAfterSrcMove`](SrcASrcB.md#instruction-scheduling) say when the two are ordered. Software should first make sure the Matrix Unit has the bank: with a [`STALLWAIT`](STALLWAIT.md) with block bit B6 and condition code C10 (C7 on Blackhole) before `MOVB2A`, or an earlier instruction from the same thread that waits for it (e.g. `MOVA2D` or `ELWADD`), with no instruction of any thread giving a `SrcA` bank back between that wait and `MOVB2A`. If the Unpackers give the bank without writing it ([`SETDVALID`](SETDVALID.md), or on Wormhole the [`UNPACR_NOP`](UNPACR_NOP.md#giving-a-bank-to-the-matrix-unit) that only gives it), what `MOVB2A` wrote is still there once the Matrix Unit has the bank.

If `MOVB2A` is used, then on the next cycle, the only instructions that the Matrix Unit (FPU) can accept are `MOVD2A` and `MOVB2A`. If a thread presents any other Matrix Unit (FPU) instruction, then hardware will automatically stall the thread for one cycle. On Blackhole, this restriction instead applies for the next two cycles, and the automatic stall is for up to two cycles.

`MOVB2A` must not start exactly three cycles after the Matrix Unit (FPU) starts an `MVMUL`, `DOTPV`, `ELWADD`, `ELWSUB`, `ELWMUL`, `GAPOOL` or `GMPOOL`; doing so is `UndefinedBehavior`. In practice, one entry of an internal queue is lost for good, after which the `Dst` writes of later instructions from that list can go to the wrong rows or be dropped. As the Matrix Unit (FPU) can start an instruction later than the thread issues it, counting instructions (or `NOP`s) between the two is not a reliable way to avoid this; one reliable way is to use [`STALLWAIT`](STALLWAIT.md) (with block bit B6 and condition code C7, or C4 on Blackhole) prior to `MOVB2A`.

`MOVB2AAfterMatrixUnit` is that paragraph as a function over the Wait Gate's [instruction history](WaitGate.md#instruction-history), returning a [`DstRace`](Dst.md#instruction-scheduling), with `Later` the `MOVB2A`; the arithmetic counts at any distance unless a `STALLWAIT` on the Matrix Unit holds the `MOVB2A`, and on another thread unless its thread waited so before signalling the `MOVB2A`'s thread:

```c
DstRace MOVB2AAfterMatrixUnit(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  if (Earlier.Opcode in {MVMUL, DOTPV, ELWADD, ELWSUB, ELWMUL, GAPOOL, GMPOOL} &&
      !WaitedFor(Earlier, TTArchitecture == Wormhole ? 7 : 4, Later)) {
    return RaceUndefined;
  }
  return InOrder;
}
```
