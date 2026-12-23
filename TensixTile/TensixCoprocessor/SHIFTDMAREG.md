# `SHIFTDMAREG` (Perform bitwise shift on GPRs)

**Summary:** Performs an unsigned bitwise shift (left or right) of one Tensix GPR by another, or of one Tensix GPR by a 5-bit immediate.

On Wormhole and Blackhole, this instruction is `NonContractualBehavior`; it has no known usage.

**Backend execution unit:** [Scalar Unit (ThCon)](ScalarUnit.md)

On Quasar, this instruction is called `SHIFTGPR`.

## Syntax

```c
TT_SHIFTDMAREG(0, /* u3 */ Mode, /* u6 */ ResultReg, /* u6 */ RightReg , /* u6 */ LeftReg)
TT_SHIFTDMAREG(1, /* u3 */ Mode, /* u6 */ ResultReg, /* u5 */ RightImm5, /* u6 */ LeftReg)
```

On Quasar, the syntax is the same, with `TT_SHIFTGPR` in place of `TT_SHIFTDMAREG`.

## Encoding

![](../../Diagrams/Out/Bits32_SHIFTDMAREG.svg)
![](../../Diagrams/Out/Bits32_SHIFTDMAREGi.svg)

Bit 23, `OpBisConst`, selects the form: `0` for `RightReg`, `1` for `RightImm5`.

## Functional model

```c
if (TTArchitecture == Quasar && Insn.Bits[22:21] != 0) {
  NonContractualBehavior(); // Bits that current hardware ignores
}
if (OpBisConst && Insn.Bit[11]) {
  NonContractualBehavior(); // A bit that current hardware ignores
}
if (TTArchitecture <= Blackhole) {
  NonContractualBehavior(); // No known usage
}
uint32_t LeftVal = GPRs[CurrentThread][LeftReg];
uint32_t RightVal;
if (OpBisConst) {
  RightVal = RightImm5;
} else {
  RightVal = GPRs[CurrentThread][RightReg] & 0x1f;
}
uint32_t ResultVal;
switch (Mode) {
default: NonContractualBehavior(); // Current silicon shifts left
case SHIFTDMAREG_MODE_LEFT:  ResultVal = LeftVal << RightVal; break;
case SHIFTDMAREG_MODE_RIGHT: ResultVal = LeftVal >> RightVal; break;
}
GPRs[CurrentThread][ResultReg] = ResultVal;
```

Supporting definitions:
```c
#define SHIFTDMAREG_MODE_LEFT  0
#define SHIFTDMAREG_MODE_RIGHT 1
```

## Performance

On Wormhole and Blackhole, the `RightImm5` variant takes three cycles; the `RightReg` variant's cycle counts are as for [`ADDDMAREG`](ADDDMAREG.md#performance).
