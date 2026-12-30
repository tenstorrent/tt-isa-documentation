# `ZEROSRC` (Set `SrcA` and/or `SrcB` to zero)

**Summary:** Set either all or half of `SrcA` or `SrcB` (or both) to `0`, or to floating-point negative infinity (`SrcA` only on Wormhole, either on Quasar, neither on Blackhole).

On Wormhole and Blackhole, only two forms are supported: clearing both banks of both `SrcA` and `SrcB` (`BothBanks` alone), and clearing the Matrix Unit's current bank of `SrcA` and/or `SrcB` (`SingleBankMatrixUnit` alone). Every other form, including `NegativeInfSrcA`, is `NonContractualBehavior`.

On Quasar, both `SrcA` and `SrcB` can be set to negative infinity in five formats, clearing to zero also sets the zero flags, and every form is supported except those its functional model marks `NonContractualBehavior` (clearing nothing, `BothBanks` with `SingleBankMatrixUnit`, a format bit without `NegativeInf`) or `UndefinedBehavior` (`PackedFmt` with `IntFmt`).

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

On Quasar, `ZEROSRC` takes effect in order with the thread's Matrix Unit (FPU) instructions: a read before it gets the old data, a read after it the cleared data. On Wormhole and Blackhole, if clearing just a single bank, software may wish to use [`STALLWAIT`](STALLWAIT.md) (with block bit B6 and some of condition codes C8 through C11) prior to using `ZEROSRC`.

`ZEROSRC` does not wait for unpack instructions that are still writing to `SrcA` or `SrcB`:

| Situation | Chips | Result | Avoided by |
|---|---|---|---|
| A `ZEROSRC` with `NegativeInf` set when the Unpacker's last `UNPACR_NOP` that cleared or gave a bank gave it to the Matrix Unit | Quasar | `UndefinedBehavior`: the `ZEROSRC` gives the Unpackers' bank to the Matrix Unit again | No `NegativeInf` after such an `UNPACR_NOP` |
| A `ZEROSRC` of a bank that an [`UNPACR_NOP`](UNPACR_NOP.md#clearing-srca-or-srcb) clear may still be clearing | Wormhole, Blackhole | Each datum of that bank is `UnpredictableValue` (the clear's value or zero) | An ordering instruction between them (below) |
| An `UNPACR_NOP` clear in the same cycle as a `ZEROSRC` with `SingleBankMatrixUnit` or `BothBanks` set | Wormhole | The clear takes the `ZEROSRC`'s choice of bank (the Matrix Unit's, or both), even when the `ZEROSRC` clears the other register, and the two share the `SrcA` clear value | See [`UNPACR_NOP`](UNPACR_NOP.md#instruction-scheduling) |

On Wormhole and Blackhole, an instruction between the two orders them as `UnpackerWaitedFor` ([`SrcA` and `SrcB`](SrcASrcB.md#instruction-scheduling)) says: `STALLWAIT` with block bit B6 and condition codes C1 and/or C2 (the Unpackers that may still be writing), or an instruction that waits for the Matrix Unit to have the bank an `UNPACR` with `FlipSrc` gave, such as [`MOVA2D`](MOVA2D.md), [`MOVB2D`](MOVB2D.md) or [`ELWADD`](ELWADD.md), or one held by a `STALLWAIT` on C10 (`SrcA`) or C11 (`SrcB`), C7 or C8 on Blackhole. A `ZEROSRC` with `SingleBankMatrixUnit` clears the Matrix Unit's bank, which no unpacker writes while the Matrix Unit has it: once its thread holds that bank of each register it clears (`BankHeldSince`, [as for `MOVD2A`](SrcASrcB.md#instruction-scheduling)), it races no `UNPACR`, of any thread. On Quasar, where the race is `UndefinedBehavior`, an `UNPACR_NOP` clear or hand-over counts as such an `UNPACR`, and only a `STALLWAIT` on that Unpacker's condition (C1 or C2) that holds the `ZEROSRC` orders the two, or, from another thread, a hand-over behind such a wait (`WaitedFor`). For a `ZEROSRC` (`Later`) of a register that an `UNPACR`, or on Wormhole and Blackhole an `UNPACR_NOP` clear (`ClearsSrc`), (`Earlier`) may still be writing, that is `ZEROSRCAfterUnpack`:

```c
SrcRace ZEROSRCAfterUnpack(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  if (TTArchitecture == Quasar) {
    if (BlockMaskBits(Earlier.Opcode) == 0x009 && (Earlier.Srcs & Later.Srcs) != 0 &&
        !WaitedFor(Earlier, Earlier.Srcs.Bit[1] ? 2 : 1, Later)) {
      return RaceUndefined;
    }
    return InOrder;
  }
  if ((Earlier.Opcode == UNPACR || Earlier.ClearsSrc) && (Earlier.Srcs & Later.Srcs) != 0 &&
      !UnpackerWaitedFor(Earlier, Later) &&
      !(Later.SingleBankSrc && All(IterSetBits(Later.Srcs), U => Any(Before(Later), I => BankHeldSince(I, U, Later))))) {
    return EarlierUnpredictable;
  }
  return InOrder;
}
```
