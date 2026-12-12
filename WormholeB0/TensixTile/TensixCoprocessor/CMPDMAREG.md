# `CMPDMAREG` (Perform comparison on GPRs)

**Summary:** Performs an unsigned comparison (less than, greater than, or equal) between two Tensix GPRs, or between a Tensix GPR and an unsigned 6-bit immediate. The result is a single bit (true or false).

On Wormhole and Blackhole, this instruction is `NonContractualBehavior`; it has no known usage.

**Backend execution unit:** [Scalar Unit (ThCon)](ScalarUnit.md)

This document also describes Quasar. On Quasar, this instruction is called `CMPGPR`.

## Syntax

```c
TT_CMPDMAREG(0, /* u3 */ Mode, /* u6 */ ResultReg, /* u6 */ RightReg , /* u6 */ LeftReg)
TT_CMPDMAREG(1, /* u3 */ Mode, /* u6 */ ResultReg, /* u6 */ RightImm6, /* u6 */ LeftReg)
```

On Quasar, the syntax is the same, with `TT_CMPGPR` in place of `TT_CMPDMAREG`.

## Encoding

![](../../../Diagrams/Out/Bits32_CMPDMAREG.svg)
![](../../../Diagrams/Out/Bits32_CMPDMAREGi.svg)

Bit 23, `OpBisConst`, selects the form: `0` for `RightReg`, `1` for `RightImm6`.

On Quasar, bits 22 and 21 are reserved: setting either of them is `NonContractualBehavior`, and current hardware ignores them.

## Functional model

```c
if (TTArchitecture <= Blackhole) {
  NonContractualBehavior(); // No known usage
}
uint32_t LeftVal = GPRs[CurrentThread][LeftReg];
uint32_t RightVal;
if (OpBisConst) {
  RightVal = RightImm6;
} else {
  RightVal = GPRs[CurrentThread][RightReg];
}
bool ResultVal;
switch (Mode) {
case CMPDMAREG_MODE_GT: ResultVal = LeftVal  > RightVal; break;
case CMPDMAREG_MODE_LT: ResultVal = LeftVal <  RightVal; break;
case CMPDMAREG_MODE_EQ: ResultVal = LeftVal == RightVal; break;
default: NonContractualBehavior(); ResultVal = LeftVal > RightVal; break; // Current silicon compares greater than (not architecturally guaranteed)
}
GPRs[CurrentThread][ResultReg] = ResultVal ? 1 : 0;
```

Supporting definitions:
```c
#define CMPDMAREG_MODE_GT 0
#define CMPDMAREG_MODE_LT 1
#define CMPDMAREG_MODE_EQ 2
```

## Performance

This section describes Wormhole and Blackhole.

The `RightImm6` variant takes three cycles. The `RightReg` variant takes three cycles if `LeftReg` and `RightReg` come from the same aligned group of four GPRs, or four cycles otherwise.
