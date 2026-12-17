# `STOREIND` (MMIO register write from GPR)

**Summary:** Write 32 bits to a small window of the MMIO address space, with the value coming from a Tensix GPR. The instruction completes execution as soon as the write-request has been sent towards the MMIO device, at which point the thread's next instruction can execute. Note that until the write-request subsequently reaches the MMIO device, clients other than the Scalar Unit will not observe the write.

The MMIO address is formed using a pair of GPRs, one of which can be incremented as part of the instruction.

See also [`STOREREG`](STOREREG.md) for a similar instruction with a different addressing mode.

On Wormhole and Blackhole, this instruction (in all three of its modes) is `UnsupportedFunctionality` and its use is strongly discouraged: it has no known usage.

On Quasar, the window is the local registers, as RISCV T0 through T3 see them (see the [memory map](../BabyRISCV/README.md#quasar)).

**Backend execution unit:** [Scalar Unit (ThCon)](ScalarUnit.md)

## Syntax

```c
TT_STOREIND(0, 1, 0, /* u7 */ OffsetHalfReg, /* u2 */ OffsetIncrement, /* u6 */ DataReg, /* u6 */ AddrReg)
```

On Quasar, the syntax is instead:

```c
TT_STOREIND(1, 0, /* u7 */ OffsetHalfReg, /* u2 */ OffsetIncrement, /* u6 */ DataReg, /* u6 */ AddrReg)
```

## Encoding

![](../../Diagrams/Out/Bits32_STOREIND_MMIO.svg)

On Quasar, bits 23 through 22 are `1` and bit 21 is `0`. Other values of bits 23 through 22 with bit 21 `0` are `UnsupportedFunctionality`.

## Functional model

```c
if (TTArchitecture <= Blackhole) {
  UnsupportedFunctionality(); // No known usage
}
uint16_t* Offset = (uint16_t*)&GPRs[CurrentThread][0] + OffsetHalfReg;
uint16_t OffsetVal = *Offset;
if (TTArchitecture == Quasar && OffsetHalfReg == 0) {
  OffsetVal = 0; // On Quasar, OffsetHalfReg 0 means no offset
  if (OffsetIncrement != 0) {
    NonContractualBehavior(); // The increment is still written to *Offset, as below
  }
}
uint32_t Addr = GPRs[CurrentThread][AddrReg] + (OffsetVal >> 4);
if (TTArchitecture == Quasar) {
  if (Addr < 0x00800000 || Addr > 0x0080B3FF || (Addr >= 0x00802000 && Addr <= 0x00809FFF)) {
    UnsupportedFunctionality(); // Outside the local registers, or a local data RAM window
  }
  if (Addr & 3) {
    UndefinedBehavior();
  }
} else {
  Addr = 0xFFB00000 + (Addr & 0x000FFFFC);
  if (Addr < 0xFFB11000) {
    UndefinedBehavior();
  }
}

*(uint32_t*)Addr = GPRs[CurrentThread][DataReg];

switch (OffsetIncrement) {
case 0: *Offset = OffsetVal + 0; break;
case 1: *Offset = OffsetVal + 2; break;
case 2: *Offset = OffsetVal + 4; break;
case 3: *Offset = OffsetVal + 16; break;
}
```

See the [memory map](../BabyRISCV/README.md#memory-map) for details of what exists within the `0xFFB_____` range. On Quasar, the write does what a 32-bit store by a RISCV T<sub>i</sub> to `Addr` does; a write to an address in the local registers that no register occupies is `UnsupportedFunctionality`, as is a write to a `TRISC_MAILBOX` register that has to wait for space in its [mailbox](../BabyRISCV/Mailboxes.md).

## Performance

This section describes Wormhole and Blackhole.

The instruction occupies the Scalar Unit (ThCon) for at least three cycles, possibly longer if the memory subsystem is busy.
