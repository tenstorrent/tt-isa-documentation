# `SETDMAREG` (Set 16 bits of one GPR)

**Summary:** Write 16 bits to one half of a Tensix GPR, leaving the other half as-is. Note that all 32 bits of a GPR can be set by using two `SETDMAREG` instructions.

**Backend execution unit:** [Scalar Unit (ThCon)](ScalarUnit.md)

This document also describes Quasar. On Quasar, this instruction is called `SETGPR`.

## Syntax

```c
TT_SETDMAREG(0, /* u16 */ NewValue, 0, /* u7 */ ResultHalfReg)
```

On Quasar, the syntax is the same, with `TT_SETGPR` in place of `TT_SETDMAREG`.

## Encoding

![](../../../Diagrams/Out/Bits32_SETDMAREG_Immediate.svg)

## Functional model

```c
uint32_t OldValue = GPRs[CurrentThread][ResultHalfReg >> 1];
uint32_t NewValue32 = NewValue;
if (ResultHalfReg & 1) {
  // High 16 bits of the GPR
  GPRs[CurrentThread][ResultHalfReg >> 1] = (NewValue32 << 16) | (OldValue & 0xFFFF);
} else {
  // Low 16 bits of the GPR
  GPRs[CurrentThread][ResultHalfReg >> 1] = (OldValue & 0xFFFF0000) | NewValue32;
}
```

## Performance

This section describes Wormhole and Blackhole.

This instruction executes in a single cycle, though if the Scalar Unit is busy with other instructions, it might have to wait at the Wait Gate until the Scalar Unit can accept it.

## Instruction scheduling

This section describes Wormhole and Blackhole.

On Blackhole, if an instruction executing at a unit other than the Scalar Unit (for example [`WRCFG`](WRCFG.md)) wants to consume the GPR written by `SETDMAREG`, then software must place a [`STALLWAIT`](STALLWAIT.md) with condition C0 between the two; see [Scalar Unit (ThCon)](ScalarUnit.md). This is not required on Wormhole.
