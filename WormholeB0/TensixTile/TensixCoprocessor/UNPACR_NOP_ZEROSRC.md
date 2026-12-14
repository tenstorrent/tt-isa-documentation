# `UNPACR_NOP` (Set `SrcA` or `SrcB` to zero, sequenced with UNPACR)

**Summary:** Similar to a [`ZEROSRC`](../../../TensixTile/TensixCoprocessor/ZEROSRC.md) instruction, but sequenced after previous instructions to the same unpacker.

**Backend execution unit:** [Unpackers](../../../TensixTile/TensixCoprocessor/Unpackers/README.md)

## Syntax

```c
TT_UNPACR_NOP(/* u1 */ WhichUnpacker,
            ((/* bool */ WaitLikeUnpacr) << 4) +
            ((/* bool */ BothBanks) << 3) +
            ((/* bool */ NegativeInfSrcA) << 2) +
             0x1)
```

## Encoding

![](../../../Diagrams/Out/Bits32_UNPACR_NOP_ZEROSRC.svg)

## Functional model

```c
if (BothBanks) {
  UnsupportedFunctionality(); // No known usage; the wait below covers just one bank, so clearing the other races against the Matrix Unit
}

uint1_t UnpackBank = Unpackers[WhichUnpacker].SrcBank;

// Wait for bank access.
if (WhichUnpacker == 0) {
  while (SrcA[WaitLikeUnpacr ? UnpackBank : MatrixUnit.SrcABank].AllowedClient != SrcClient::Unpackers) {
    wait;
  }
} else {
  while (SrcB[WaitLikeUnpacr ? UnpackBank : MatrixUnit.SrcBBank].AllowedClient != SrcClient::Unpackers) {
    wait;
  }
}

// Do the clearing.
for (unsigned Bank = 0; Bank < 2; ++Bank) {
  if (BothBanks || Bank == UnpackBank) {
    uint19_t ClearVal = NegativeInfSrcA ? ~0u : 0u;
    if (WhichUnpacker == 0) {
      for (unsigned i = 0; i < 64; ++i) {
        for (unsigned j = 0; j < 16; ++j) {
          SrcA[Bank][i][j] = ClearVal;
        }
      }
    } else {
      if ((TTArchitecture == Wormhole) && NegativeInfSrcA) {
        NonContractualBehavior();
        ClearVal = 0u; // `NegativeInfSrcA` has no effect on `SrcB` on Wormhole; on Blackhole this bit is part of a wider clear-value field which does affect `SrcB`
      }
      for (unsigned i = 0; i < 64; ++i) {
        for (unsigned j = 0; j < 16; ++j) {
          SrcB[Bank][i][j] = ClearVal;
        }
      }
    }
  }
}
```

## Instruction scheduling

If this instruction does its clearing in the same cycle as the Matrix Unit executes a [`ZEROSRC`](../../../TensixTile/TensixCoprocessor/ZEROSRC.md) with `SingleBankMatrixUnit` or `BothBanks` set, it takes that `ZEROSRC`'s choice of bank: it clears `MatrixUnit.SrcABank` / `MatrixUnit.SrcBBank` (or, for `BothBanks`, both banks) rather than `UnpackBank`, and `UnpackBank` is left as it was. This happens whichever of `SrcA` / `SrcB` the `ZEROSRC` itself clears.

Whatever the `ZEROSRC`'s choice of bank, the two instructions also share the `SrcA` clear value in that cycle: if the `ZEROSRC` has `NegativeInfSrcA` set (even if it only clears `SrcB`), or this instruction clears `SrcA` with `NegativeInfSrcA` set, every `SrcA` bank cleared in that cycle is set to negative infinity.

With `WaitLikeUnpacr` false, this instruction waits until the Matrix Unit's current bank belongs to the Unpackers, so it does not overlap a `ZEROSRC` that the Matrix Unit issues while still using that bank. With `WaitLikeUnpacr` true it waits only for `UnpackBank`, so it can execute while the Matrix Unit is using the other bank; software must not let it race with any `ZEROSRC` that has `SingleBankMatrixUnit` or `BothBanks` set. Whether the two clear in the same cycle depends on timing (e.g. when the two are issued by different threads with nothing ordering them), so if they can, every datum in both banks of the register this instruction clears, and in every bank the `ZEROSRC` clears, is `UnpredictableValue`.
