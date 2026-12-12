# `ADDDMAREG` (Perform addition on GPRs)

**Summary:** Performs addition between two Tensix GPRs, or between a Tensix GPR and an unsigned 6-bit immediate.

The `RightImm6` variant is `NonContractualBehavior` on Wormhole and Blackhole; it has no known usage.

**Backend execution unit:** [Scalar Unit (ThCon)](ScalarUnit.md)

This document also describes Quasar. On Quasar, this instruction is called `ADDGPR`.

## Syntax

```c
TT_ADDDMAREG(0, /* u6 */ ResultReg, /* u6 */ RightReg , /* u6 */ LeftReg)
TT_ADDDMAREG(1, /* u6 */ ResultReg, /* u6 */ RightImm6, /* u6 */ LeftReg)
```

On Quasar, the syntax is the same, with `TT_ADDGPR` in place of `TT_ADDDMAREG`.

## Encoding

![](../../../Diagrams/Out/Bits32_ADDDMAREG.svg)
![](../../../Diagrams/Out/Bits32_ADDDMAREGi.svg)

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
uint32_t ResultVal = LeftVal + RightVal;
GPRs[CurrentThread][ResultReg] = ResultVal;
```

## Performance

This section describes Wormhole and Blackhole.

The `RightImm6` variant takes three cycles. The `RightReg` variant takes three cycles if `LeftReg` and `RightReg` come from the same aligned group of four GPRs, or four cycles otherwise.
