# `LOADIND` (L1 read to GPR)

**Summary:** Read between 8 and 128 bits from L1 to Tensix GPR(s). The instruction completes execution as soon as the read-request has been sent towards L1, at which point the thread's next instruction can execute.

If reading 8 bits, then the high 24 bits of the result GPR are left unchanged. If reading 16 bits, then the high 16 bits of the result GPR are left unchanged.

The L1 address is formed using a pair of GPRs, one of which can be incremented as part of the instruction.

On Wormhole and Blackhole, this instruction is `UnsupportedFunctionality` and its use is strongly discouraged: it has no known usage.

**Backend execution unit:** [Scalar Unit (ThCon)](ScalarUnit.md)

## Syntax

```c
TT_LOADIND(/* u2 */ Size, /* u7 */ OffsetHalfReg, /* u2 */ OffsetIncrement, /* u6 */ ResultReg, /* u6 */ AddrReg)
```

## Encoding

![](../../Diagrams/Out/Bits32_LOADIND.svg)

## Functional model

The instruction is considered complete once the following happens:

```c
if (TTArchitecture == Quasar && Insn.Bit[21]) {
  NonContractualBehavior(); // A bit that current hardware ignores
}
if (TTArchitecture <= Blackhole) {
  UnsupportedFunctionality(); // No known usage
}
uint32_t* GPR = &GPRs[CurrentThread][ResultReg & (Size ? 0x3f : 0x3c)];
uint16_t* Offset = (uint16_t*)&GPRs[CurrentThread][0] + OffsetHalfReg;
uint16_t OffsetVal = *Offset;
if (TTArchitecture == Quasar && OffsetHalfReg == 0) {
  OffsetVal = 0; // On Quasar, OffsetHalfReg 0 means no offset
  if (OffsetIncrement != 0) {
    NonContractualBehavior(); // The increment is still written to *Offset, as below
  }
}
uint32_t L1Address = (GPRs[CurrentThread][AddrReg] * 16) + OffsetVal;
if (L1Address >= TENSIX_SRAM_SIZE) { UndefinedBehavior(); } // Address must be in L1 (4 MiB on Quasar)
if (TTArchitecture == Quasar && GPRs[CurrentThread][AddrReg] >= TENSIX_SRAM_SIZE / 16) { UndefinedBehavior(); }

switch (OffsetIncrement) {
case 0: break;
case 1: *Offset = OffsetVal + 2; break;
case 2: *Offset = OffsetVal + 4; break;
case 3: *Offset = OffsetVal + 16; break;
}
```

The values from the above are captured, and then at some later point in time, the following happens:

```c
switch (Size) {
case 0: memcpy(GPR, (void*)(L1Address & ~15), 16); break; // Four consecutive GPRs
case 1: *GPR = *(uint32_t*)(L1Address & ~3); break;
case 2: *(uint16_t*)GPR = *(uint16_t*)(L1Address & ~1); break;
case 3: *(uint8_t*)GPR = *(uint8_t*)L1Address; break;
}
```

## Instruction scheduling

Various mechanisms exist to wait for the read to have completed, including [`STALLWAIT`](STALLWAIT.md) (with condition bit C0), [`FLUSHDMA`](FLUSHDMA.md) (with condition bit C0), and [RISCV TTSync](../BabyRISCV/TTSync.md). In _most_ cases it also suffices to just let some cycles elapse, for example by issuing seven [`DMANOP`](DMANOP.md) instructions after `LOADIND`, though such an approach is inherently racy.

On Quasar, which has no `FLUSHDMA`, an instruction of the same thread that reads or writes a GPR the read writes, before the thread has waited for it (with `STALLWAIT` on condition bit C0, or by a RISCV T<sub>i</sub> learning that its pushed instructions have drained), is `UndefinedBehavior`. [`LOADREG`'s `GPRAccessAfterLoad`](LOADREG.md#instruction-scheduling) is that rule as a function. The offset half is not one of those GPRs: the Scalar Unit writes the incremented offset as it executes the `LOADIND`, so the thread's next Scalar Unit instruction reads it, and two `LOADIND`s that increment the same offset half can follow each other without a wait.

## Performance

This section describes Wormhole and Blackhole.

The instruction occupies the Scalar Unit (ThCon) for at least three cycles, possibly longer if the memory subsystem is busy.
