# `INCRWC` (Increment RWC SrcA / SrcB / Dst counters)

**Summary:**

**Backend execution unit:** [Matrix Unit (FPU)](MatrixUnit.md). On Quasar, `INCRWC` executes as the thread issues it, in program order with the thread's Matrix Unit (FPU) and Vector Unit (SFPU) instructions.

This document also describes Quasar.

## Syntax

```c
TT_INCRWC(((/* bool */ DstCr) << 2) +
          ((/* bool */ SrcBCr) << 1) +
            /* bool */ SrcACr,
            /* u4 */ DstInc,
            /* u4 */ SrcBInc,
            /* u4 */ SrcAInc)
```

On Quasar, the syntax is instead:

```c
TT_INCRWC(((/* bool */ DstCr) << 2) +
          ((/* bool */ SrcBCr) << 1) +
            /* bool */ SrcACr,
            /* u5 */ SrcAInc,
            /* u5 */ SrcBInc,
            /* u8 */ DstInc)
```

## Encoding

![](../../../Diagrams/Out/Bits32_INCRWC.svg)

On Quasar, `DstInc` is bits 7 through 0, `SrcBInc` bits 12 through 8 and `SrcAInc` bits 17 through 13; `SrcACr`, `SrcBCr` and `DstCr` are bits 18, 19 and 20 as above. Bits 23 through 21 are reserved: setting any of them is `NonContractualBehavior`, and current hardware ignores them.

## Functional model

```c
auto& RWC = RWCs[CurrentThread];
if (SrcACr) {
  RWC.SrcA_Cr += SrcAInc;
  RWC.SrcA = RWC.SrcA_Cr;
} else {
  RWC.SrcA += SrcAInc;
}
if (SrcBCr) {
  RWC.SrcB_Cr += SrcBInc;
  RWC.SrcB = RWC.SrcB_Cr;
} else {
  RWC.SrcB += SrcBInc;
}
if (DstCr) {
  RWC.Dst_Cr += DstInc;
  RWC.Dst = RWC.Dst_Cr;
} else {
  RWC.Dst += DstInc;
}
```
