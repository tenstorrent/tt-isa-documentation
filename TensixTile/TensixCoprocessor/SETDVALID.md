# `SETDVALID` (Give `SrcA` / `SrcB` banks to Matrix Unit)

**Summary:** The `SrcA` and/or `SrcB` banks currently being used by the Unpackers are given to the [Matrix Unit (FPU)](MatrixUnit.md), and then the relevant Unpacker(s) are prepared for writing to the other `SrcA` and/or `SrcB` bank.

On Blackhole, this instruction is `NonContractualBehavior`: the implied data format it gives each bank is not tied to the bank's data. It is the output data format of the most recent `UNPACR` the bank's unpacker executed, which may have written the other bank or `Dst` (see [implied data format](SrcASrcB.md#implied-data-format)). [`UNPACR_NOP`](UNPACR_NOP.md) is the alternative.

On Quasar, it can also hand over Unpacker 2's [`SrcS`](SrcS.md) bank, and give Packer 1 its `SrcS` bank.

See also [`CLEARDVALID`](CLEARDVALID.md).

**Backend execution unit:** [Miscellaneous Unit](MiscellaneousUnit.md) (Quasar has none; see [below](#quasar))

## Syntax

```c
TT_SETDVALID(((/* bool */ FlipSrcB) << 1) +
               /* bool */ FlipSrcA)
```

On Quasar, the syntax is instead:

```c
TT_SETDVALID(((/* bool */ PackerSrcS) << 4) +
             ((/* bool */ SrcBMetadata) << 3) +
             ((/* bool */ UnpackerSrcS) << 2) +
             ((/* bool */ FlipSrcB) << 1) +
               /* bool */ FlipSrcA)
```

## Encoding

![](../../Diagrams/Out/Bits32_SETDVALID.svg)

On Quasar, `UnpackerSrcS` is bit 2, `SrcBMetadata` bit 3 and `PackerSrcS` bit 4.

## Functional model

```c
if (TTArchitecture == Quasar) {
  // As an unpack with SetDatValid hands its bank over, without writing data or recording a format, and without
  // waiting for the bank: one its reader already has stays so, and the unpacker still moves to its other bank.
  if (FlipSrcA) {
    if (Unpackers[0].WroteDst) {
      UndefinedBehavior(); // See below
    }
    if (SrcA[Unpackers[0].SrcBank].AllowedClient != SrcClient::Unpackers) {
      NonContractualBehavior(); // See below
    }
    SrcA[Unpackers[0].SrcBank].AllowedClient = SrcClient::MatrixUnit;
    Unpackers[0].SrcBank ^= 1;
  }
  if (FlipSrcB) {
    if (SrcB[Unpackers[1].SrcBank].AllowedClient != SrcClient::Unpackers) {
      NonContractualBehavior(); // See below
    }
    SrcB[Unpackers[1].SrcBank].AllowedClient = SrcClient::MatrixUnit;
    Unpackers[1].SrcBank ^= 1;
  }
  if (UnpackerSrcS) {
    if (SrcSBanks[SrcSClients[0].Bank].DataValid) {
      NonContractualBehavior(); // See below
    }
    SrcSUnpackerDone();
  }
  if (PackerSrcS) {
    // Packer 1's bank becomes ready for it, as if the Vector Unit had finished writing it, but no client
    // moves to its other bank.
    SrcSBanks[SrcSClients[3].Bank].PackReady = true;
    SrcSBanks[SrcSClients[3].Bank].VectorWriteReady = false;
  }
  if (SrcBMetadata) {
    NonContractualBehavior(); // Hardware bug; see below
    // As an unpack of sparsity metadata with SetDatValid hands its bank over, without waiting, but the bank
    // that unpack writes does not move with it; see below.
    SrcB[Unpackers[0].MetadataBank].MetadataValid = true;
    Unpackers[0].MetadataBank ^= 1;
  }
  return;
}
if (TTArchitecture == Blackhole) {
  NonContractualBehavior(); // No known usage; UNPACR_NOP is recommended as an alternative
}
if (FlipSrcA) {
  if (Unpackers[0].WroteDst) {
    UndefinedBehavior(); // Hardware bug; see Unpackers[0].WroteDst in SrcASrcB.md
  }
  SrcA[Unpackers[0].SrcBank].AllowedClient = SrcClient::MatrixUnit;
  if (TTArchitecture == Blackhole) {
    // If an UNPACR on unpacker 0 is still running (see below), this is instead UnpredictableValue():
    // that UNPACR's output data format or the one before it, depending on timing.
    ImpliedSrcAFmt[Unpackers[0].SrcBank] = Unpackers[0].LastOutDataFormat;
  }
  Unpackers[0].SrcBank ^= 1;
  uint2_t T = TTArchitecture == Wormhole ? Unpackers[0].WriteThread : CurrentThread; // See SrcASrcB.md
  Unpackers[0].SrcRow[T] = ThreadConfig[T].SRCA_SET_Base << 4;
}
if (FlipSrcB) {
  SrcB[Unpackers[1].SrcBank].AllowedClient = SrcClient::MatrixUnit;
  if (TTArchitecture == Blackhole) {
    // If an UNPACR on unpacker 1 is still running (see below), this is instead UnpredictableValue():
    // that UNPACR's output data format or the one before it, depending on timing.
    ImpliedSrcBFmt[Unpackers[1].SrcBank] = Unpackers[1].LastOutDataFormat;
  }
  Unpackers[1].SrcBank ^= 1;
  uint2_t T = TTArchitecture == Wormhole ? Unpackers[1].WriteThread : CurrentThread; // See SrcASrcB.md
  Unpackers[1].SrcRow[T] = ThreadConfig[T].SRCB_SET_Base << 4;
}
```

## Instruction scheduling

This section describes Wormhole and Blackhole.

`SETDVALID` doesn't wait for anything: not at the Wait Gate for `AllowedClient == SrcClient::Unpackers`, and not for earlier [`UNPACR`](UNPACR_Regular.md) instructions to finish writing, not even the issuing thread's own. If an `UNPACR` to the same unpacker is still writing when `SETDVALID` executes, the bank is given to the Matrix Unit with only the datums written so far, and the rest are written to the other bank once that bank is the Unpackers' (at the rows the hand-over's reset of the row pointer gives), so every datum that `UNPACR` writes is `UnpredictableValue` in both banks from the hand-over on: the hazard is this hand-over's, and a later instruction that gives either bank on or back adds none. On Wormhole this holds for an `UNPACR` with `FlipSrc` too: `SETDVALID` can give the bank before that `UNPACR`'s own `FlipSrc` does, and its datums can land in either bank. `SETDVALIDAfterUnpack` says when a `SETDVALID` (`Later`) is ordered after an `UNPACR` (`Earlier`, issued before it by the same thread or another), in the terms of [`SrcA` and `SrcB`](SrcASrcB.md#instruction-scheduling): e.g. with a [`STALLWAIT`](STALLWAIT.md) with block bit B0 and condition C1 (for `SrcA`) or C2 (for `SrcB`) between them, or, when another thread does the unpacking, that thread's wait before it hands over.

```c
SrcRace SETDVALIDAfterUnpack(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  if (Earlier.Opcode == UNPACR && (Earlier.Srcs & Later.Srcs) != 0 && !UnpackerWaitedFor(Earlier, Later)) {
    return EarlierUnpredictable;
  }
  return InOrder;
}
```

## Quasar

On Quasar, each bit hands a bank on as an unpack with `SetDatValid` would ([`SrcA` and `SrcB`](SrcASrcB.md), [`SrcS`](SrcS.md)), writing no data and recording no format; `PackerSrcS` gives Packer 1 its bank. Unlike an unpack, `SETDVALID` does not wait for the bank: if the Matrix Unit (for `SrcS`, the Vector Unit) already has it, it keeps it, and the unpacker still moves to its other bank, so the unpacker's next unpack waits for that other bank, and the reader can then receive later unpacks' banks in a different order from the one they were written in. Software should not rely on this: it is `NonContractualBehavior`. `SrcSUnpackerDone` is with [`SrcS`](SrcS.md#hand-off). `UnpackerSrcS` or `PackerSrcS` while Unpacker 2 or Packer 1 holds instructions waiting for a `SrcS` bank is `UnsupportedFunctionality`, as for every instruction acting on the `SrcS` scheme directly.

On Quasar, `SrcBMetadata` hands over the bank of `SrcB`'s sparsity metadata as an [`UNPACR_TILE_MISC`](UNPACR_TILE_MISC.md) that writes sparsity metadata with `SetDatValid` does, without waiting, even if the Matrix Unit already has that bank's metadata. It is a hardware bug that it moves only `Unpackers[0].MetadataBank` and not `Unpackers[0].MetadataStoreBank` (see [`SrcA` and `SrcB`](SrcASrcB.md)): after it, each such unpack writes one bank and hands over the other, so sparse [`MVMUL`](MVMUL.md#quasar) reads metadata that unpack did not write, until another `SrcBMetadata` brings the two back together. Software should hand the metadata over with the unpack's own `SetDatValid` instead: `SrcBMetadata` is `NonContractualBehavior`. A `SrcBMetadata` while such an unpack may still be running is `UndefinedBehavior`: it can hand over a bank the unpack is still writing, and when it meets the unpack's own hand-over, one of the two is lost. A [`STALLWAIT`](STALLWAIT.md) with block bit B0 and condition C1, in the thread that issued the unpack, orders them.

On Quasar, `Unpackers[0].WroteDst` is whether unpacker 0's last unpack was to `Dst`. While it is `true`, a `FlipSrcA` is `UndefinedBehavior`: it also counts as the "last" of an unpack to `Dst`, handing on a `Dst` bank the instruction does not name.
