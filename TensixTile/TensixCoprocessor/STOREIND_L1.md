# `STOREIND` (L1 write from GPR)

**Summary:** Write between 8 and 128 bits from Tensix GPR(s) to L1. The instruction completes execution as soon as the write-request has been sent towards L1, at which point the thread's next instruction can execute. Note that until the write-request subsequently reaches L1, clients other than the Scalar Unit will not observe the write.

The L1 address is formed using a pair of GPRs, one of which can be incremented as part of the instruction.

On Wormhole and Blackhole, this instruction (in all three of its modes) is `UnsupportedFunctionality` and its use is strongly discouraged: it has no known usage.

**Backend execution unit:** [Scalar Unit (ThCon)](ScalarUnit.md)

## Syntax

```c
TT_STOREIND(1, 0, /* u2 */ Size, /* u7 */ OffsetHalfReg, /* u2 */ OffsetIncrement, /* u6 */ DataReg, /* u6 */ AddrReg)
```

On Quasar, the syntax is instead:

```c
TT_STOREIND(/* u2 */ Size, 1, /* u7 */ OffsetHalfReg, /* u2 */ OffsetIncrement, /* u6 */ DataReg, /* u6 */ AddrReg)
```

## Encoding

![](../../Diagrams/Out/Bits32_STOREIND_L1.svg)

On Quasar, `Size` is bits 23 through 22, and bit 21 is `1` (bit 21 `0` selects the [local register](STOREIND_MMIO.md) mode).

## Functional model

```c
if (TTArchitecture <= Blackhole) {
  UnsupportedFunctionality(); // No known usage
}
uint32_t* GPR = &GPRs[CurrentThread][DataReg & (Size ? 0x3f : 0x3c)];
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

uint32_t Data[4];
if (TTArchitecture == Quasar) {
  memcpy(Data, GPR, Size ? 4 : 16); // On Quasar, the data is read before the increment below
}

switch (OffsetIncrement) {
case 0: *Offset = OffsetVal + 0; break;
case 1: *Offset = OffsetVal + 2; break;
case 2: *Offset = OffsetVal + 4; break;
case 3: *Offset = OffsetVal + 16; break;
}

if (TTArchitecture != Quasar) {
  memcpy(Data, GPR, Size ? 4 : 16);
}

switch (Size) {
case 0: memcpy((void*)(L1Address & ~15), Data, 16); break; // Four consecutive GPRs
case 1: *(uint32_t*)(L1Address & ~3) = Data[0]; break;
case 2: *(uint16_t*)(L1Address & ~1) = (uint16_t)Data[0]; break; // Low 16 bits of GPR
case 3: *(uint8_t*)L1Address = (uint8_t)Data[0]; break; // Low 8 bits of GPR
}
```

## Performance

This section describes Wormhole and Blackhole.

The instruction occupies the Scalar Unit (ThCon) for at least three cycles, possibly longer if the memory subsystem is busy.
