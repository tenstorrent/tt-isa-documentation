# `STOREREG` (MMIO register write from GPR)

**Summary:** Write 32 bits to a small window of the MMIO address space, with the value coming from a Tensix GPR. The instruction completes execution as soon as the write-request has been sent towards the MMIO device, at which point the thread's next instruction can execute. Note that until the write-request subsequently reaches the MMIO device, clients other than the Scalar Unit will not observe the write.

See also [`STOREIND`](STOREIND.md#mmio-register-write) for a similar instruction with a different addressing mode.

On Wormhole and Blackhole, writes to addresses outside the NoC overlay's stream registers (`0xFFB40000` through `0xFFB7FFFF`) are `UnsupportedFunctionality`, and their use is strongly discouraged: they have no known usage.

On Quasar, the window is the coprocessor's [local registers](LocalRegisters.md), as RISCV T0 through T3 see them (see the [memory map](../BabyRISCV/README.md#quasar)).

**Backend execution unit:** [Scalar Unit (ThCon)](ScalarUnit.md)

## Syntax

```c
TT_STOREREG(/* u6 */ DataReg, /* u18 */ AddrLo)
```

## Encoding

![](../../Diagrams/Out/Bits32_STOREREG.svg)

## Functional model

```c
uint32_t Addr;
if (TTArchitecture == Quasar) {
  Addr = 0x00800000 + (AddrLo << 2);
  if (Addr > 0x0080B3FF || (Addr >= 0x00802000 && Addr <= 0x00809FFF)) {
    UnsupportedFunctionality(); // Outside the local registers, or a local data RAM window
  }
} else {
  Addr = 0xFFB00000 + (AddrLo << 2);
  if (Addr < 0xFFB11000) {
    UndefinedBehavior();
  }
  if (Addr < 0xFFB40000 || Addr >= 0xFFB80000) {
    UnsupportedFunctionality(); // No known usage outside the NoC overlay
    // The model continues to describe these writes
  }
}

*(uint32_t*)Addr = GPRs[CurrentThread][DataReg];
```

See the [memory map](../BabyRISCV/README.md#memory-map) for details of what exists within the `0xFFB_____` range. On Quasar, the write does what a 32-bit store by a RISCV T<sub>i</sub> to `Addr` does; a write to an address in the local registers that no register occupies is `UnsupportedFunctionality`, as is a write to a `TRISC_MAILBOX` register that has to wait for space in its [mailbox](../BabyRISCV/Mailboxes.md).

## Performance

This section describes Wormhole and Blackhole.

The instruction occupies the Scalar Unit (ThCon) for at least three cycles, possibly longer if the memory subsystem is busy.
