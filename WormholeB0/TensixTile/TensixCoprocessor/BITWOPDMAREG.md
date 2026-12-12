# `BITWOPDMAREG` (Perform bitwise and/or/xor on GPRs)

**Summary:** Performs a bitwise and/or/xor operation between two Tensix GPRs, or between a Tensix GPR and an unsigned 6-bit immediate.

On Wormhole and Blackhole, this instruction is `NonContractualBehavior`; it has no known usage.

**Backend execution unit:** [Scalar Unit (ThCon)](ScalarUnit.md)

This document also describes Quasar. On Quasar, this instruction is called `BITWOPGPR`.

## Syntax

```c
TT_BITWOPDMAREG(0, /* u3 */ Mode, /* u6 */ ResultReg, /* u6 */ RightReg , /* u6 */ LeftReg)
TT_BITWOPDMAREG(1, /* u3 */ Mode, /* u6 */ ResultReg, /* u6 */ RightImm6, /* u6 */ LeftReg)
```

On Quasar, the syntax is the same, with `TT_BITWOPGPR` in place of `TT_BITWOPDMAREG`.

## Encoding

![](../../../Diagrams/Out/Bits32_BITWOPDMAREG.svg)
![](../../../Diagrams/Out/Bits32_BITWOPDMAREGi.svg)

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
uint32_t ResultVal;
switch (Mode) {
case BITWOPDMAREG_MODE_AND: ResultVal = LeftVal & RightVal; break;
case BITWOPDMAREG_MODE_OR : ResultVal = LeftVal | RightVal; break;
case BITWOPDMAREG_MODE_XOR: ResultVal = LeftVal ^ RightVal; break;
default: NonContractualBehavior(); ResultVal = LeftVal & RightVal; break; // Current silicon does AND (not architecturally guaranteed)
}
GPRs[CurrentThread][ResultReg] = ResultVal;
```

Supporting definitions:
```c
#define BITWOPDMAREG_MODE_AND 0
#define BITWOPDMAREG_MODE_OR  1
#define BITWOPDMAREG_MODE_XOR 2
```

## Performance

This section describes Wormhole and Blackhole.

The `RightImm6` variant takes three cycles. The `RightReg` variant takes three cycles if `LeftReg` and `RightReg` come from the same aligned group of four GPRs, or four cycles otherwise.
