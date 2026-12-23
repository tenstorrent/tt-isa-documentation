# `ZEROSRC` (Set `SrcA` and/or `SrcB` to zero)

**Summary:** Set either all or half of `SrcA` or `SrcB` (or both) to `0` or floating-point negative infinity (`SrcA` only, and Wormhole only).

Only two forms are supported: clearing both banks of both `SrcA` and `SrcB` (`BothBanks` alone), and clearing the Matrix Unit's current bank of `SrcA` and/or `SrcB` (`SingleBankMatrixUnit` alone). Every other form, including `NegativeInfSrcA`, is `NonContractualBehavior`.

On Quasar, every form is supported, both `SrcA` and `SrcB` can be set to negative infinity in five formats, and clearing to zero also sets the zero flags.

**Backend execution unit:** [Matrix Unit (FPU)](MatrixUnit.md)

## Syntax

```c
TT_ZEROSRC(/* bool */ NegativeInfSrcA,
           /* bool */ SingleBankMatrixUnit,
           /* bool */ BothBanks,
         ((/* bool */ ClearSrcB) << 1) +
           /* bool */ ClearSrcA)
```

On Quasar, the syntax is instead:

```c
TT_ZEROSRC(/* bool */ PackedFmt,
           /* bool */ IntFmt,
           /* bool */ ExpBias,
           /* bool */ NegativeInf,
           /* bool */ SingleBankMatrixUnit,
           /* bool */ BothBanks,
         ((/* bool */ ClearSrcB) << 1) +
           /* bool */ ClearSrcA)
```

## Encoding

![](../../Diagrams/Out/Bits32_ZEROSRC.svg)

On Quasar, `ClearSrcA` is bit 0, `ClearSrcB` bit 1, `BothBanks` bit 2, `SingleBankMatrixUnit` bit 3, `NegativeInf` bit 4, `ExpBias` bit 5, `IntFmt` bit 6 and `PackedFmt` bit 7.

## Functional model

```c
if (TTArchitecture == Quasar) {
  // Quasar has a single configuration state.
  auto& ConfigState = Config[0];

  if (!ClearSrcA && !ClearSrcB) { NonContractualBehavior(); } // Clears nothing: most likely a software bug
  if (BothBanks && SingleBankMatrixUnit) { NonContractualBehavior(); } // Contradictory: both banks are cleared
  if (!NegativeInf && (PackedFmt || IntFmt || ExpBias)) { NonContractualBehavior(); } // Read only with NegativeInf

  // The value written: zero, or negative infinity in the format PackedFmt, IntFmt and ExpBias name.
  uint20_t Val = 0;
  if (NegativeInf) {
    if (PackedFmt && IntFmt) {
      UndefinedBehavior(); // Names no format
    }
    if (IntFmt) {
      Val = 0x47f10; // -127 as an integer "8"
    } else if (PackedFmt) {
      Val = ExpBias ? 0xbfeff : 0x87e1f; // Both halves of an MXFP4_2x_B or MXFP4_2x_A datum
    } else {
      Val = ExpBias ? 0x400ff : 0x4001f; // BF16 or FP16
    }
  }
  // Clearing to zero sets the datums' zero flags (both halves), unless zero flags are disabled: for SrcA, as
  // ALU_ACC_CTRL_Zero_Flag_disabled_src was at unpacker 0's last UNPACR_NOP clear or hand-over.
  if (ClearSrcA && !NegativeInf
      && Unpackers[0].ClearZeroFlagsDisabled != ConfigState.ALU_ACC_CTRL_Zero_Flag_disabled_src) {
    NonContractualBehavior(); // SrcA's zero flags follow the old setting
  }
  bool FlagA = !NegativeInf && !Unpackers[0].ClearZeroFlagsDisabled;
  bool FlagB = !NegativeInf && !ConfigState.ALU_ACC_CTRL_Zero_Flag_disabled_src;

  // Determine what to clear: both banks, or the Matrix Unit's bank, or the Unpackers' bank.
  uint1_t SrcABank = SingleBankMatrixUnit ? MatrixUnit.SrcABank : Unpackers[0].SrcBank;
  uint1_t SrcBBank = SingleBankMatrixUnit ? MatrixUnit.SrcBBank : Unpackers[1].SrcBank;

  // Do the clearing.
  for (unsigned Bank = 0; Bank < 2; ++Bank) {
    for (unsigned i = 0; i < 64; ++i) {
      for (unsigned j = 0; j < 16; ++j) {
        if (ClearSrcA && (BothBanks || Bank == SrcABank)) {
          SrcA[Bank][i][j] = Val;
          SrcA[Bank].ZeroFlag[i][j] = FlagA;
          SrcA[Bank].UpperZeroFlag[i][j] = FlagA;
        }
        if (ClearSrcB && (BothBanks || Bank == SrcBBank)) {
          SrcB[Bank][i][j] = Val;
          SrcB[Bank].ZeroFlag[i][j] = FlagB;
          SrcB[Bank].UpperZeroFlag[i][j] = FlagB;
        }
      }
    }
  }
  return;
}
if (NegativeInfSrcA) { NonContractualBehavior(); } // No known usage
if (!ClearSrcA && !ClearSrcB) { NonContractualBehavior(); } // Clears nothing: most likely a software bug
if (BothBanks && (SingleBankMatrixUnit || !ClearSrcA || !ClearSrcB)) { NonContractualBehavior(); } // No known usage
if (!BothBanks && !SingleBankMatrixUnit) { NonContractualBehavior(); } // No known usage

// Determine what to clear: both banks, or the Matrix Unit's bank, or the Unpackers' bank.
uint1_t SrcABank = SingleBankMatrixUnit ? MatrixUnit.SrcABank : Unpackers[0].SrcBank;
uint1_t SrcBBank = SingleBankMatrixUnit ? MatrixUnit.SrcBBank : Unpackers[1].SrcBank;

// Do the clearing.
for (unsigned Bank = 0; Bank < 2; ++Bank) {
  for (unsigned i = 0; i < 64; ++i) {
    for (unsigned j = 0; j < 16; ++j) {
      if (ClearSrcA && (BothBanks || Bank == SrcABank)) {
        SrcA[Bank][i][j] = (NegativeInfSrcA && TTArchitecture != Blackhole) ? ~0u : 0u;
      }
      if (ClearSrcB && (BothBanks || Bank == SrcBBank)) { SrcB[Bank][i][j] = 0u; }
    }
  }
}

// On Blackhole, ImpliedSrcAFmt and ImpliedSrcBFmt are left unchanged, for every bank.
```

## Instruction scheduling

On Quasar, `ZEROSRC` takes effect in order with the thread's Matrix Unit (FPU) instructions: a read before it gets the old data, a read after it the cleared data. A `ZEROSRC` of `SrcA` (`SrcB`) while an [`UNPACR`](UNPACR_Regular.md) or [`UNPACR_NOP`](UNPACR_NOP.md#clearing-srca-or-srcb) clear or hand-over that the same thread issued to unpacker 0 (1) may still be in progress is `UndefinedBehavior`, unless the thread first waits for that Unpacker to finish (with [`STALLWAIT`](STALLWAIT.md) blocking B6 on its condition). A `ZEROSRC` with `NegativeInf` set is also `UndefinedBehavior` when the last `UNPACR_NOP` of the same Unpacker that cleared or gave a bank gave it to the Matrix Unit: the `ZEROSRC` gives the Unpackers' bank to the Matrix Unit again. The rest of this section describes Wormhole and Blackhole.

If clearing just a single bank, software may wish to use [`STALLWAIT`](STALLWAIT.md) (with block bit B6 and some of condition codes C8 through C11) prior to using `ZEROSRC`.

`ZEROSRC` does not wait for unpack instructions that are still writing to `SrcA` or `SrcB`. If an [`UNPACR`](UNPACR.md) that writes a bank this `ZEROSRC` clears may still be in progress, some of its datums can land after the clear, leaving that data in the bank instead of zeros, whether `ZEROSRC` clears one bank or both: each datum that `UNPACR` writes to the cleared bank is `UnpredictableValue` after the `ZEROSRC`. An instruction between them that waits for the Matrix Unit to have that bank orders them too: a Matrix Unit instruction that reads it, such as [`MOVA2D`](MOVA2D.md), [`MOVB2D`](MOVB2D.md) or [`ELWADD`](ELWADD.md), or an instruction held by a `STALLWAIT` on C10 (`SrcA`) or C11 (`SrcB`), C7 or C8 on Blackhole, whose wait ended with the Matrix Unit on that bank. Otherwise use `STALLWAIT` with block bit B6 and condition codes C1 and/or C2 (the Unpackers that may still be writing) before such a `ZEROSRC`. The same holds, with the same orderings, for an [`UNPACR_NOP`](UNPACR_NOP.md#clearing-srca-or-srcb) clear of a bank this `ZEROSRC` clears: if that clear may still be in progress, each datum of that bank is `UnpredictableValue` after the `ZEROSRC` (the clear's value or zero).

On Wormhole, if an Unpacker's [`UNPACR_NOP`](UNPACR_NOP.md#clearing-srca-or-srcb) clears a bank in the same cycle as a `ZEROSRC` with `SingleBankMatrixUnit` or `BothBanks` set, the `UNPACR_NOP` clears the Matrix Unit's current bank of its register (or both banks, for `BothBanks`) rather than the Unpacker's own bank, even if this `ZEROSRC` does not clear that register. The two also share the `SrcA` clear value whenever they coincide; see [`UNPACR_NOP`'s instruction scheduling](UNPACR_NOP.md#instruction-scheduling).
