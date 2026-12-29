# `LOADREG` (MMIO register read to GPR)

**Summary:** Read 32 bits from a small window of the MMIO address space, placing the result into a Tensix GPR. The instruction completes execution as soon as the read-request has been sent towards the MMIO device, at which point the thread's next instruction can execute.

On Wormhole and Blackhole, this instruction is `UnsupportedFunctionality` and its use is strongly discouraged: it has no known usage.

On Quasar, the window is the coprocessor's [local registers](LocalRegisters.md), as RISCV T0 through T3 see them (see the [memory map](../BabyRISCV/README.md#quasar)).

**Backend execution unit:** [Scalar Unit (ThCon)](ScalarUnit.md)

## Syntax

```c
TT_LOADREG(/* u6 */ ResultReg, /* u18 */ AddrLo)
```

## Encoding

![](../../Diagrams/Out/Bits32_LOADREG.svg)

## Functional model

The instruction is considered complete once the following happens:

```c
uint32_t* GPR = &GPRs[CurrentThread][ResultReg];
uint32_t Addr;
if (TTArchitecture == Quasar) {
  Addr = 0x00800000 + (AddrLo << 2);
  if (Addr > 0x0080B3FF || (Addr >= 0x00802000 && Addr <= 0x00809FFF)) {
    UnsupportedFunctionality(); // Outside the local registers, or a local data RAM window
  }
} else {
  UnsupportedFunctionality(); // No known usage
  Addr = 0xFFB00000 + (AddrLo << 2);
  if (Addr < 0xFFB11000) {
    UndefinedBehavior();
  }
}
```

See the [memory map](../BabyRISCV/README.md#memory-map) for details of what exists within the `0xFFB_____` range. On Quasar, the read does what a 32-bit load by a RISCV T<sub>i</sub> from `Addr` does, its side effects included; a read of an address in the local registers that no register occupies is `UnsupportedFunctionality`, as is a read that is never answered. The values from the above are captured, and then at some later point in time, the following happens:

```c
*GPR = *(uint32_t*)Addr;
```

## Instruction scheduling

Various mechanisms exist to wait for the read to have completed, including [`STALLWAIT`](STALLWAIT.md) (with condition bit C0), [`FLUSHDMA`](FLUSHDMA.md) (with condition bit C0), and [RISCV TTSync](../BabyRISCV/TTSync.md). In _most_ cases it also suffices to just let some cycles elapse, for example by issuing seven [`DMANOP`](DMANOP.md) instructions after `LOADREG`, though such an approach is inherently racy.

On Quasar, which has no `FLUSHDMA`, an instruction of the same thread that reads or writes `GPRs[CurrentThread][ResultReg]` before the thread has waited for the read (with `STALLWAIT` on condition bit C0, or by a RISCV T<sub>i</sub> learning that its pushed instructions have drained) is `UndefinedBehavior`.

`GPRAccessAfterLoad` is that rule, for `LOADREG`, [`LOADIND`](LOADIND.md), [`ATINCGET`](ATINCGET.md) and [`ATINCGETPTR`](ATINCGETPTR.md), as a function over the Wait Gate's [instruction history](WaitGate.md#instruction-history) returning a [`ConfigRace`](ConfigurationUnit.md#instruction-scheduling); the GPRs it compares on `Earlier`'s side are those the read writes when its data returns, not `LOADIND`'s offset half, which the Scalar Unit writes as it executes the `LOADIND`; on Quasar a `STALLWAIT`'s B5 and B7 hold nothing, as [`Holds`](WaitGate.md#instruction-history) says; and a drain counts only between the two (`DrainedBetween`): a wait latched before the drain may still be latched after it:

```c
ConfigRace GPRAccessAfterLoad(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  if (TTArchitecture == Quasar) {
    if (Earlier.Opcode in {LOADREG, LOADIND, ATINCGET, ATINCGETPTR} &&
        (ReadsGprOf(Earlier, Later) || WritesGprOf(Earlier, Later)) && !StallWaitBetween(Earlier, 0, Later) &&
        !DrainedBetween(Earlier, Later)) {
      return RaceUndefined;
    }
  }
  return InOrder;
}
```

## Performance

This section describes Wormhole and Blackhole.

The instruction occupies the Scalar Unit (ThCon) for at least three cycles, possibly longer if the memory subsystem is busy.
