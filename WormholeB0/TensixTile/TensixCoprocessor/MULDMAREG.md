# `MULDMAREG` (Perform 16b↦32b unsigned multiplication on GPRs)

**Summary:** Performs unsigned multiplication between two Tensix GPRs, or between a Tensix GPR and an unsigned 6-bit immediate. Only the low 16 bits of each input are used, and then the result is the full 32-bit unsigned product.

The `RightImm6` variant is `NonContractualBehavior` on Wormhole and Blackhole; it has no known usage.

**Backend execution unit:** [Scalar Unit (ThCon)](ScalarUnit.md)

This document also describes Quasar. On Quasar, this instruction is called `MULGPR`.

## Syntax

```c
TT_MULDMAREG(0, /* u6 */ ResultReg, /* u6 */ RightReg , /* u6 */ LeftReg)
TT_MULDMAREG(1, /* u6 */ ResultReg, /* u6 */ RightImm6, /* u6 */ LeftReg)
```

On Quasar, the syntax is the same, with `TT_MULGPR` in place of `TT_MULDMAREG`.

## Encoding

![](../../../Diagrams/Out/Bits32_MULDMAREG.svg)
![](../../../Diagrams/Out/Bits32_MULDMAREGi.svg)

Bit 23, `OpBisConst`, selects the form: `0` for `RightReg`, `1` for `RightImm6`.

On Quasar, bits 22 through 18 are reserved: setting any of them is `NonContractualBehavior`, and current hardware ignores them.

## Functional model

```c
uint32_t LeftVal = GPRs[CurrentThread][LeftReg];
uint32_t RightVal;
if (OpBisConst) {
  if (TTArchitecture <= Blackhole) {
    NonContractualBehavior(); // No known usage
  }
  RightVal = RightImm6;
} else {
  RightVal = GPRs[CurrentThread][RightReg];
}
uint32_t ResultVal = (LeftVal & 0xFFFFu) * (RightVal & 0xFFFFu);
GPRs[CurrentThread][ResultReg] = ResultVal;
```

## Performance

This section describes Wormhole and Blackhole.

The `RightImm6` variant takes three cycles. The `RightReg` variant takes three cycles if `LeftReg` and `RightReg` come from the same aligned group of four GPRs, or four cycles otherwise.
