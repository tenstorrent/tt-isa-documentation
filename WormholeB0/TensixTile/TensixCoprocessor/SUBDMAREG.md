# `SUBDMAREG` (Perform subtraction on GPRs)

**Summary:** Performs subtraction between two Tensix GPRs, or between a Tensix GPR and an unsigned 6-bit immediate.

This instruction is `UnsupportedFunctionality` and its use is strongly discouraged: it has no known usage.

**Backend execution unit:** [Scalar Unit (ThCon)](ScalarUnit.md)

## Syntax

```c
TT_SUBDMAREG(0, /* u6 */ ResultReg, /* u6 */ RightReg , /* u6 */ LeftReg)
TT_SUBDMAREG(1, /* u6 */ ResultReg, /* u6 */ RightImm6, /* u6 */ LeftReg)
```

## Encoding

![](../../../Diagrams/Out/Bits32_SUBDMAREG.svg)
![](../../../Diagrams/Out/Bits32_SUBDMAREGi.svg)

Bit 23, `OpBisConst`, selects the form: `0` for `RightReg`, `1` for `RightImm6`.

## Functional model

```c
UnsupportedFunctionality(); // No known usage
uint32_t LeftVal = GPRs[CurrentThread][LeftReg];
uint32_t RightVal;
if (OpBisConst) {
  RightVal = RightImm6;
} else {
  RightVal = GPRs[CurrentThread][RightReg];
}
uint32_t ResultVal = LeftVal - RightVal;
GPRs[CurrentThread][ResultReg] = ResultVal;
```

## Performance

The `RightImm6` variant takes three cycles. The `RightReg` variant takes three cycles if `LeftReg` and `RightReg` come from the same aligned group of four GPRs, or four cycles otherwise.
