# `STOREIND` (Write from GPRs to L1, an MMIO register, or `SrcA` or `SrcB`)

**Summary:** Write data from Tensix GPR(s) to one of three destinations, depending on the mode: L1, a small window of the MMIO address space, or (on Wormhole and Blackhole) [`SrcA` or `SrcB`](SrcASrcB.md). The address is formed using a pair of GPRs, one of which can be incremented as part of the instruction. An L1 or MMIO write completes execution as soon as the write-request has been sent, at which point the thread's next instruction can execute; until the write-request reaches L1 or the MMIO device, clients other than the Scalar Unit will not observe the write.

On Wormhole and Blackhole, this instruction (in all three of its modes) is `UnsupportedFunctionality` and its use is strongly discouraged: it has no known usage.

**Backend execution unit:** [Scalar Unit (ThCon)](ScalarUnit.md)

## Modes

On Wormhole and Blackhole, bits 23:21 select the mode:
* Bit 23 `1`: [write between 8 and 128 bits to L1](#l1-write).
* `0b010`: [write 32 bits to an MMIO register](#mmio-register-write).
* Bits 23:22 `0b00`: [write four BF16 values to `SrcA` or `SrcB`](#srca-or-srcb-write), bit 21 choosing which.

On Quasar, bit 21 `1` is the [L1 write](#l1-write), and bit 21 `0` with bits 23:22 `1` the [MMIO register write](#mmio-register-write), which on Quasar writes the local registers. Other values of bits 23:22 with bit 21 `0` are `UnsupportedFunctionality`.

## Syntax

```c
// L1 write
TT_STOREIND(1, 0, /* u2 */ Size, /* u7 */ OffsetHalfReg, /* u2 */ OffsetIncrement, /* u6 */ DataReg, /* u6 */ AddrReg)

// MMIO register write
TT_STOREIND(0, 1, 0, /* u7 */ OffsetHalfReg, /* u2 */ OffsetIncrement, /* u6 */ DataReg, /* u6 */ AddrReg)

// SrcA or SrcB write
TT_STOREIND(0,
            0,
            /* bool */ StoreToSrcB,
            /* u7 */ OffsetHalfReg,
            /* u2 */ OffsetIncrement,
            /* u6 */ DataReg,
            /* u6 */ AddrReg)
```

On Quasar, the syntax is instead:

```c
// L1 write
TT_STOREIND(/* u2 */ Size, 1, /* u7 */ OffsetHalfReg, /* u2 */ OffsetIncrement, /* u6 */ DataReg, /* u6 */ AddrReg)

// MMIO register write
TT_STOREIND(1, 0, /* u7 */ OffsetHalfReg, /* u2 */ OffsetIncrement, /* u6 */ DataReg, /* u6 */ AddrReg)
```

## Encoding

L1 write; MMIO register write; `SrcA` or `SrcB` write:

![](../../Diagrams/Out/Bits32_STOREIND_L1.svg)
![](../../Diagrams/Out/Bits32_STOREIND_MMIO.svg)
![](../../Diagrams/Out/Bits32_STOREIND_Src.svg)

On Quasar, the L1 write's `Size` is bits 23 through 22 and bit 21 is `1`; the MMIO register write has bits 23 through 22 `1` and bit 21 `0`.

## L1 write

Write between 8 and 128 bits from Tensix GPR(s) to L1.

### Functional model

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
case 2: *(uint16_t*)(L1Address & ~1) = uint16_t(Data[0]); break; // Low 16 bits of GPR
case 3: *(uint8_t*)L1Address = uint8_t(Data[0]); break; // Low 8 bits of GPR
}
```

## MMIO register write

Write 32 bits to a small window of the MMIO address space, with the value coming from a Tensix GPR. See also [`STOREREG`](STOREREG.md) for a similar instruction with a different addressing mode.

On Quasar, the window is the local registers, as RISCV T0 through T3 see them (see the [memory map](../BabyRISCV/README.md#quasar)).

### Functional model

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
  if (Addr < 0x00800000 || Addr > 0x0080b3ff || (Addr >= 0x00802000 && Addr <= 0x00809fff)) {
    UnsupportedFunctionality(); // Outside the local registers, or a local data RAM window
  }
  if ((Addr & 3) != 0) {
    UndefinedBehavior();
  }
} else {
  Addr = 0xffb00000 + (Addr & 0x000ffffc);
  if (Addr < 0xffb11000) {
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

## `SrcA` or `SrcB` write

This section describes Wormhole and Blackhole; Quasar does not have this mode.

Write four BF16 values to either [`SrcA` or `SrcB`](SrcASrcB.md), with the values coming from a pair of Tensix GPRs. Various pieces of Unpacker state are also used as part of forming the index into `SrcA` or `SrcB`.

### Functional model

```c
UnsupportedFunctionality(); // No known usage
uint19_t Datum[4];
Datum[0] = ReadBF16Lo(GPRs[CurrentThread][DataReg & 0x3c]);
Datum[1] = ReadBF16Hi(GPRs[CurrentThread][DataReg & 0x3c]);
Datum[2] = ReadBF16Lo(GPRs[CurrentThread][(DataReg & 0x3c) + 1]);
Datum[3] = ReadBF16Hi(GPRs[CurrentThread][(DataReg & 0x3c) + 1]);

uint16_t* Offset = (uint16_t*)&GPRs[CurrentThread][0] + OffsetHalfReg;
uint20_t Addr = GPRs[CurrentThread][AddrReg] + (*Offset >> 4);
switch (OffsetIncrement) {
case 0: *Offset += 0; break;
case 1: *Offset += 2; break;
case 2: *Offset += 4; break;
case 3: *Offset += 16; break;
}
if ((Addr & 0xf0000) != 0) {
  UndefinedBehavior();
}

uint32_t Column0 = (Addr & 3) * 4;
if (StoreToSrcB) {
  uint1_t Bank = Unpackers[1].SrcBank;
  while (SrcB[Bank].AllowedClient != SrcClient::Unpackers) {
    wait;
  }
  uint32_t Row = Addr >> 2;
  if (Row >= 16) {
    UndefinedBehavior();
  }
  Row += Unpackers[1].SrcRow[CurrentThread]; // Will add 0 / 16 / 32 / 48.
  for (unsigned i = 0; i < 4; ++i) {
    SrcB[Bank][Row][Column0 + i] = Datum[i];
  }
} else {
  uint1_t Bank = Unpackers[0].SrcBank;
  while (SrcA[Bank].AllowedClient != SrcClient::Unpackers) {
    wait;
  }
  int32_t Row = int32_t(Addr >> 2) - 4;
  if (Row >= 0) {
    if (ThreadConfig[CurrentThread].SRCA_SET_SetOvrdWithAddr) {
      if (Row >= 64) {
        UndefinedBehavior();
      }
    } else {
      if (Row >= 16) {
        UndefinedBehavior();
      }
      Row += Unpackers[0].SrcRow[CurrentThread]; // Will add 0 / 16 / 32 / 48.
    }
    for (unsigned i = 0; i < 4; ++i) {
      SrcA[Bank][Row][Column0 + i] = Datum[i];
    }
  }
}
```

Supporting definitions:
```c
uint19_t ReadBF16Lo(uint32_t x) {
  // Low 16 bits contain Sign(1b),Man(7b),Exp(8b)
  // Src holds BF16 as Sign(1b),Man(10b),Exp(8b)
  uint32_t Sign = x & 0x8000;
  uint32_t Man  = x & 0x7f00;
  uint32_t Exp  = x & 0x00ff;
  return (Sign << 3) | (Man << 3) | Exp;
}

uint19_t ReadBF16Hi(uint32_t x) {
  // High 16 bits contain Sign(1b),Exp(8b),Man(7b)
  // Src holds BF16 as Sign(1b),Man(10b),Exp(8b)
  uint32_t Sign = x >> 31;
  uint32_t Exp  = x.Bits[30:23];
  uint32_t Man  = x.Bits[22:16];
  return (Sign << 18) | (Man << 11) | Exp;
}
```

## Performance

This section describes Wormhole and Blackhole.

The instruction occupies the Scalar Unit (ThCon) for at least three cycles, possibly longer if the memory subsystem is busy (L1 and MMIO writes) or if waiting for `AllowedClient` to change (`SrcA` and `SrcB` writes).
