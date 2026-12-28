# `ATINCGET` (Atomically increment an integer in L1)

**Summary:** Atomically increments an integer in L1, whose width is between 1 and 32 bits, by an arbitrary amount. The original value of the integer (from before the increment) is returned to a Tensix GPR. The instruction completes execution as soon as the atomic-request has been sent towards L1, at which point the thread's next instruction can execute. Note that until the atomic-request subsequently reaches L1, clients other than the Scalar Unit will not observe the change to memory.

On Wormhole and Blackhole, this instruction is `UnsupportedFunctionality` and its use is strongly discouraged: it has no known usage.

**Backend execution unit:** [Scalar Unit (ThCon)](ScalarUnit.md)

## Syntax

```c
TT_ATINCGET(0, /* u5 */ IntWidth, /* u2 */ Ofs, /* u6 */ InOutReg, /* u6 */ AddrReg)
```

On Quasar, the syntax is instead:

```c
TT_ATINCGET(/* u5 */ IntWidth, /* u2 */ Ofs, /* u6 */ InOutReg, /* u6 */ AddrReg)
```

## Encoding

![](../../Diagrams/Out/Bits32_ATINCGET.svg)

## Functional model

The instruction is considered complete once the following happens:

```c
if (TTArchitecture <= Blackhole) {
  UnsupportedFunctionality(); // No known usage
}
if (TTArchitecture == Quasar && Insn.Bits[23:19] != 0) {
  UnsupportedFunctionality();
}
uint32_t Addr = GPRs[CurrentThread][AddrReg] * 16 + Ofs * 4;
if (Addr >= TENSIX_SRAM_SIZE) { UndefinedBehavior(); } // Address must be in L1 (4 MiB on Quasar)
if (TTArchitecture == Quasar && GPRs[CurrentThread][AddrReg] >= TENSIX_SRAM_SIZE / 16) { UndefinedBehavior(); }
uint32_t* L1Address = (uint32_t*)Addr;
uint32_t* GPR = &GPRs[CurrentThread][InOutReg];
uint32_t IncrementBy = *GPR;
uint32_t IntMask = (2u << IntWidth) - 1u;
```

The values from the above are captured, and then at some later point in time, the following happens:

```c
uint32_t OriginalValue;
atomic {
  OriginalValue = *L1Address;
  uint32_t Incremented = OriginalValue + IncrementBy;
  *L1Address = (Incremented & IntMask) | (OriginalValue & ~IntMask);
}
```

The values from the above are captured, and then at some even later point in time, the following happens:

```c
*GPR = OriginalValue;
```

## Instruction scheduling

Various mechanisms exist to wait for the original value to be written to the GPR, including [`STALLWAIT`](STALLWAIT.md) (with condition bit C0), [`FLUSHDMA`](FLUSHDMA.md) (with condition bit C0), and [RISCV TTSync](../BabyRISCV/TTSync.md). In _most_ cases it also suffices to just let some cycles elapse, for example by issuing 24 [`DMANOP`](DMANOP.md) instructions after `ATINCGET`, though such an approach is inherently racy.

On Quasar, which has no `FLUSHDMA`, an instruction of the same thread that reads or writes `GPRs[CurrentThread][InOutReg]` before the thread has waited for the atomic (with `STALLWAIT` on condition bit C0, or by a RISCV T<sub>i</sub> learning that its pushed instructions have drained) is `UndefinedBehavior`. [`LOADREG`'s `GPRAccessAfterLoad`](LOADREG.md#instruction-scheduling) is that rule as a function.

## Performance

This section describes Wormhole and Blackhole.

The instruction occupies the Scalar Unit (ThCon) for at least three cycles, possibly longer in the case of contention for GPR reads. However, due to limits on the number of in-flight L1 requests from the Scalar Unit, sustained throughput is (at best) one `ATINCGET` instruction every 12 cycles.