# `UNPACR_NOP` (MMIO register write sequenced with UNPACR)

**Summary:** Once previous `UNPACR` instructions have finished their L1 reads, perform a 32-bit memory write within a small window of the MMIO address space. This mode is `NonContractualBehavior`; it has no known usage, the address window is selected by state (`SetRegBase`) which is not part of the regular backend configuration, and the write is ordered against nothing other than the unpacker's own L1 reads.

This document describes Wormhole.

**Backend execution unit:** [Unpackers](Unpackers/README.md)

## Syntax

```c
TT_UNPACR_NOP(/* u1 */ WhichUnpacker,
            ((/* u1 */ AddrSel) << 22) +
            ((/* u6 */ AddrMid) << 16) +
            ((/* u11 */ Value11) << 4) +
            ((/* bool */ Accumulate) << 3) +
             0x4)
```

## Encoding

![](../../Diagrams/Out/Bits32_UNPACR_NOP_SETREG.svg)

## Functional model

Once all previous `UNPACR` instructions with the same value for `WhichUnpacker` have finished their L1 reads, the following happens:

```c
NonContractualBehavior(); // No known usage

uint32_t Addr = 0xFFB00000 + Unpackers.SetRegBase[AddrSel] + (AddrMid << 12);

if (Accumulate) {
  uint32_t AccValue = Unpackers[WhichUnpacker].SetRegAcc;
  if (Value11 == 0) {
    AccValue = 0;
  } else {
    AccValue = (AccValue + Value11) & 0x1ffff;
    *(uint32_t*)Addr = AccValue;
  }
  Unpackers[WhichUnpacker].SetRegAcc = AccValue;
} else {
  *(uint32_t*)Addr = Value11;
}
```

The `SetRegBase` field is set via TDMA-RISC, rather than being traditional backend configuration. TDMA-RISC can also be used to sample the value of `SetRegAcc`.

The write goes into a queue of four per unpacker on its way to the register. Five or more of these instructions issued back to back to one unpacker can hang that unpacker, so this is `UndefinedBehavior`: software using this mode should let earlier ones drain (for example with a `STALLWAIT` on the unpacker) before issuing a fifth.

The bits of `Addr` will consist of 12 fixed bits (`0xFFB`), two bits from `SetRegBase`, six bits from `AddrMid`, ten more bits from `SetRegBase`, then two fixed bits (`0b00`). See the [memory map](../../WormholeB0/TensixTile/BabyRISCV/README.md#memory-map) for details of what exists within this range.
