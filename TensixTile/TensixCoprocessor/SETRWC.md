# `SETRWC` (Set RWC SrcA / SrcB / Dst / Fidelity counters)

**Summary:**

**Backend execution unit:** [Matrix Unit (FPU)](MatrixUnit.md). On Quasar, `SETRWC` executes as the thread issues it, in program order with the thread's Matrix Unit (FPU) and Vector Unit (SFPU) instructions.

## Syntax

```c
TT_SETRWC(((/* bool */ FlipSrcB) << 1) +
            /* bool */ FlipSrcA,
          ((/* bool */ DstCtoCr) << 3) +
          ((/* bool */ DstCr) << 2) +
          ((/* bool */ SrcBCr) << 1) +
            /* bool */ SrcACr,
            /* u4 */ DstVal,
            /* u4 */ SrcBVal,
            /* u4 */ SrcAVal,
          ((/* bool */ Sp) << 4) + // Blackhole only
          ((/* bool */ Fidelity) << 3) +
          ((/* bool */ Dst) << 2) +
          ((/* bool */ SrcB) << 1) +
            /* bool */ SrcA)
```

On Quasar, the syntax is instead the following, with one value, `Val`, for every counter in place of `DstVal`, `SrcBVal` and `SrcAVal`:

```c
TT_SETRWC(((/* bool */ FlipSrcB) << 1) +
            /* bool */ FlipSrcA,
          ((/* bool */ DstCtoCr) << 3) +
          ((/* bool */ DstCr) << 2) +
          ((/* bool */ SrcBCr) << 1) +
            /* bool */ SrcACr,
            /* u10 */ Val,
          ((/* bool */ Sp) << 4) +
          ((/* bool */ Fidelity) << 3) +
          ((/* bool */ Dst) << 2) +
          ((/* bool */ SrcB) << 1) +
            /* bool */ SrcA)
```

## Encoding

![](../../Diagrams/Out/Bits32_SETRWC.svg)

On Quasar, `Val` is bits 15 through 6 (the bits `Sp` takes on Blackhole), bit 4 is `Sp`, and the other fields are where the diagram shows them. Bits 17, 16 and 5 are reserved: setting any of them is `NonContractualBehavior`, and current hardware ignores them. With `DstCtoCr` set, any of them set is `UndefinedBehavior`, as is any of the fields the model lists.

## Functional model

```c
auto& RWC = RWCs[CurrentThread];
if (TTArchitecture == Quasar) {
  if (DstCtoCr && (Val || Sp || Fidelity || Dst || SrcB || SrcA)) {
    UndefinedBehavior();
  }
  if (SrcA) {
    RWC.SrcA = SrcACr ? RWC.SrcA_Cr + Val : Val;
    RWC.SrcA_Cr = RWC.SrcA;
  }
  if (SrcB) {
    RWC.SrcB = SrcBCr ? RWC.SrcB_Cr + Val : Val;
    RWC.SrcB_Cr = RWC.SrcB;
  }
  if (DstCtoCr) {
    RWC.Dst_Cr = RWC.Dst;
  } else if (Dst) {
    RWC.Dst = DstCr ? RWC.Dst_Cr + Val : Val;
    RWC.Dst_Cr = RWC.Dst;
  }
  if (Sp) {
    RWC.Sp = Val;
  }
  if (Fidelity) {
    RWC.FidelityPhase = 0;
  }

  // The source banks are given back to the Unpackers whatever CLR_DVALID_SrcA_Disable and
  // CLR_DVALID_SrcB_Disable say, a SrcB bank with its sparsity metadata. A bank the Matrix Unit
  // does not hold stays the Unpackers', and the Matrix Unit still moves past it.
  if (FlipSrcA) {
    if (SrcA[MatrixUnit.SrcABank].AllowedClient != SrcClient::MatrixUnit) {
      NonContractualBehavior();
    }
    SrcA[MatrixUnit.SrcABank].AllowedClient = SrcClient::Unpackers;
    MatrixUnit.SrcABank ^= 1;
  }
  if (FlipSrcB) {
    if (SrcB[MatrixUnit.SrcBBank].AllowedClient != SrcClient::MatrixUnit) {
      NonContractualBehavior();
    }
    SrcB[MatrixUnit.SrcBBank].AllowedClient = SrcClient::Unpackers;
    SrcB[MatrixUnit.SrcBBank].MetadataValid = false;
    MatrixUnit.SrcBBank ^= 1;
  }
  return;
}
if (SrcA) {
  RWC.SrcA = SrcACr ? RWC.SrcA_Cr + SrcAVal : SrcAVal;
  RWC.SrcA_Cr = RWC.SrcA;
}
if (SrcB) {
  RWC.SrcB = SrcBCr ? RWC.SrcB_Cr + SrcBVal : SrcBVal;
  RWC.SrcB_Cr = RWC.SrcB;
}
if (DstCtoCr) {
  RWC.Dst += DstVal;
  RWC.Dst_Cr = RWC.Dst;
} else if (Dst) {
  RWC.Dst = DstCr ? RWC.Dst_Cr + DstVal : DstVal;
  RWC.Dst_Cr = RWC.Dst;
}
if (Fidelity) {
  RWC.FidelityPhase = 0;
}

if (FlipSrcA) {
  if (!ThreadConfig[CurrentThread].CLR_DVALID_SrcA_Disable) {
    SrcA[MatrixUnit.SrcABank].AllowedClient = SrcClient::Unpackers;
  }
  MatrixUnit.SrcABank ^= 1;
}
if (FlipSrcB) {
  if (!ThreadConfig[CurrentThread].CLR_DVALID_SrcB_Disable) {
    SrcB[MatrixUnit.SrcBBank].AllowedClient = SrcClient::Unpackers;
  }
  MatrixUnit.SrcBBank ^= 1;
}
```

On Quasar, a `FlipSrcA` or `FlipSrcB` that gives back a bank an [`UNPACR_NOP`](UNPACR_NOP.md) has given to the Matrix Unit (FPU), before any wait has seen it given over, or a bank an unpack is still filling, is `UndefinedBehavior`; see [`CLEARDVALID`](CLEARDVALID.md#ordering-after-an-unpacr-that-gives-the-same-bank). Giving back a bank the Matrix Unit (FPU) does not hold otherwise is `NonContractualBehavior`; see [`CLEARDVALID`](CLEARDVALID.md#giving-back-a-bank-the-matrix-unit-does-not-hold).

On Blackhole, bit 4 of the last operand, `Sp`, is also meaningful. When it is set, `RWCs[CurrentThread].Sp` (the stack pointer used by [`SFPLOAD`](SFPLOAD.md) and [`SFPSTORE`](SFPSTORE.md) with `MOD0_FMT_INT32_ALL`) is set to the 10-bit value formed by the low two bits of `DstVal` followed by `SrcBVal` and `SrcAVal`, whatever the other mask bits:

```c
if (TTArchitecture == Blackhole && Sp) {
  RWC.Sp = ((DstVal & 3) << 8) | (SrcBVal << 4) | SrcAVal;
}
```
