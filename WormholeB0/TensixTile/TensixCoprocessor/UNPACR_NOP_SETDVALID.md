# `UNPACR_NOP` (Give `SrcA` or `SrcB` banks to Matrix Unit, sequenced with UNPACR)

**Summary:** Similar to a [`SETDVALID`](../../../TensixTile/TensixCoprocessor/SETDVALID.md) instruction, but sequenced after previous instructions to the same unpacker.

This form of `UNPACR_NOP` is Wormhole's: Blackhole's [`UNPACR_NOP`](../../../BlackholeA0/TensixTile/TensixCoprocessor/UNPACR_NOP.md) has an encoding of its own.

**Backend execution unit:** [Unpackers](../../../TensixTile/TensixCoprocessor/Unpackers/README.md)

## Syntax

```c
TT_UNPACR_NOP(/* u1 */ WhichUnpacker, 0x7)
```

## Encoding

![](../../../Diagrams/Out/Bits32_UNPACR_NOP_SETDVALID.svg)

## Functional model

```c
if (WhichUnpacker == 0) {
  if (Unpackers[0].WroteDst) {
    UndefinedBehavior(); // Hardware bug; see Unpackers[0].WroteDst in SrcASrcB.md
  }
  SrcA[Unpackers[0].SrcBank].AllowedClient = SrcClient::MatrixUnit;
  Unpackers[0].SrcBank ^= 1;
  uint2_t T = Unpackers[0].WriteThread; // See SrcASrcB.md
  Unpackers[0].SrcRow[T] = ThreadConfig[T].SRCA_SET_Base << 4;
} else {
  SrcB[Unpackers[1].SrcBank].AllowedClient = SrcClient::MatrixUnit;
  Unpackers[1].SrcBank ^= 1;
  uint2_t T = Unpackers[1].WriteThread; // See SrcASrcB.md
  Unpackers[1].SrcRow[T] = ThreadConfig[T].SRCB_SET_Base << 4;
}
```

## Instruction scheduling

This instruction does not automatically wait at the Wait Gate to ensure that `AllowedClient == SrcClient::Unpackers`, so unless sequenced after an [`UNPACR` (Move datums from L1 to `SrcA` or `SrcB` or `Dst`)](../../../TensixTile/TensixCoprocessor/UNPACR_Regular.md) or [`UNPACR_NOP` (Set `SrcA` or `SrcB` to zero, sequenced with UNPACR)](UNPACR_NOP_ZEROSRC.md) instruction which performs the desired wait, software may wish to use [`STALLWAIT`](../../../TensixTile/TensixCoprocessor/STALLWAIT.md) (with block bit B3 and condition code C10 or C11) prior to `UNPACR_NOP`.

The bank switch is sequenced after previous instructions to the same unpacker, but not after all of their writes to `SrcA` or `SrcB`: if an [`UNPACR`](../../../TensixTile/TensixCoprocessor/UNPACR_Regular.md) to the same unpacker is still writing when this instruction executes, the last datums of that `UNPACR` (for example the last 8 or 16 of a 256-datum unpack) can be missing from the bank given to the Matrix Unit, and are then written to the other bank once that bank is the Unpackers' (at the rows the hand-over's reset of the row pointer gives), so every datum that `UNPACR` writes is `UnpredictableValue` in both banks. Whether this happens depends on how long the `UNPACR` takes (its datum count, formats and `Throttle_mode`); a few instructions between the two can be enough, but not always. To be safe, software should use [`STALLWAIT`](../../../TensixTile/TensixCoprocessor/STALLWAIT.md) (with block bit B3 and condition code C1 for unpacker 0, or C2 for unpacker 1) between such an `UNPACR` and `UNPACR_NOP`, or give the bank to the Matrix Unit with the `UNPACR`'s own `FlipSrc` instead.
