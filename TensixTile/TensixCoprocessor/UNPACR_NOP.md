# `UNPACR_NOP`

**Summary:** An instruction for one of the Unpackers, sequenced after previous instructions to the same unpacker. Depending on its mode, it sets that unpacker's `SrcA` or `SrcB` bank to a constant (like a [`ZEROSRC`](ZEROSRC.md) instruction), gives that bank to the Matrix Unit (like a [`SETDVALID`](SETDVALID.md) instruction), or does nothing but occupy the unpacker; on Wormhole, two more modes write a register.

**Backend execution unit:** [Unpackers](Unpackers/README.md)

## Modes

Bits 1:0 of the instruction select its mode on every chip, but the rest of the encoding differs from chip to chip throughout.

On Wormhole, the mode is bits 2:0, but for the clear, where only bits 1:0 are the mode:
* `0x1` (bits 1:0): [set `SrcA` or `SrcB` to zero](#clearing-srca-or-srcb).
* `0x7`: [give the unpacker's `SrcA` or `SrcB` bank to the Matrix Unit](#giving-a-bank-to-the-matrix-unit).
* `0x4`: [an MMIO register write](#mmio-register-write) (`NonContractualBehavior`).
* `0x0` and `0x3`: [an MMIO register write to the NoC Overlay's `STREAM_MSG_DATA_CLEAR_REG_INDEX`](#overlay-message-clear) (`NonContractualBehavior`).
* `0x2`: [occupy the unpacker for one cycle](#occupying-the-unpacker).

On Blackhole, the mode is bits 1:0, `Mode`:
* 1: [set `SrcA` or `SrcB` to a constant](#clearing-srca-or-srcb), and optionally give the bank to the Matrix Unit.
* 0 and 3 free buffer space in the NoC overlay, and 2 is a delay between unpacks. These are `UnsupportedFunctionality` (no known usage).

On Quasar, the mode is bits 1:0, `Mode`, as described [below](#quasar):
* 0: set `SrcA` or `SrcB` to zero or negative infinity, and optionally give the bank to the Matrix Unit.
* 1: do nothing but take a place in the unpacker's sequence of instructions.
* 2: give the unpacker's `SrcA` or `SrcB` bank to the Matrix Unit.

## Syntax

On Wormhole, each mode has a syntax of its own:

```c
// Set SrcA or SrcB to zero
TT_UNPACR_NOP(/* u1 */ WhichUnpacker,
            ((/* bool */ WaitLikeUnpacr) << 4) +
            ((/* bool */ BothBanks) << 3) +
            ((/* bool */ NegativeInfSrcA) << 2) +
             0x1)

// Give the bank to the Matrix Unit
TT_UNPACR_NOP(/* u1 */ WhichUnpacker, 0x7)

// MMIO register write
TT_UNPACR_NOP(/* u1 */ WhichUnpacker,
            ((/* u1 */ AddrSel) << 22) +
            ((/* u6 */ AddrMid) << 16) +
            ((/* u11 */ Value11) << 4) +
            ((/* bool */ Accumulate) << 3) +
             0x4)

// MMIO register write to the NoC Overlay's STREAM_MSG_DATA_CLEAR_REG_INDEX
TT_UNPACR_NOP(/* u1 */ WhichUnpacker, 0x0)
TT_UNPACR_NOP(/* u1 */ WhichUnpacker,
            ((/* u6 */ WhichStream) << 16) +
            ((/* u11 */ ClearCount) << 4) +
             0x3)

// Occupy the unpacker for one cycle
TT_UNPACR_NOP(/* u1 */ WhichUnpacker, 0x2)
```

On Blackhole, the syntax is instead:

```c
TT_UNPACR_NOP(/* u1 */ WhichUnpacker,
              /* u6 */ StreamId,
              /* u11 */ MsgClrCnt,
              /* bool */ SetDvalid,
              /* u2 */ ClrTo1FmtCtrl,
              /* bool */ WaitLikeUnpacr,
              /* bool */ BothBanks,
              /* u2 */ ClearValue,
              /* u2 */ Mode)
```

On Quasar, the syntax is instead:

```c
TT_UNPACR_NOP(/* u2 */ WhichUnpacker,
              /* bool */ SetDvalid,
              /* bool */ WaitLikeUnpacr,
              /* bool */ BothBanks,
              /* u2 */ ClearValue,
              /* u2 */ Mode)
```

## Encoding

On Wormhole, by mode (set `SrcA` or `SrcB` to zero; give the bank to the Matrix Unit; MMIO register write; the two overlay message clears; occupy the unpacker):

![](../../Diagrams/Out/Bits32_UNPACR_NOP_ZEROSRC.svg)
![](../../Diagrams/Out/Bits32_UNPACR_NOP_SETDVALID.svg)
![](../../Diagrams/Out/Bits32_UNPACR_NOP_SETREG.svg)
![](../../Diagrams/Out/Bits32_UNPACR_NOP_OverlayClear0.svg)
![](../../Diagrams/Out/Bits32_UNPACR_NOP_OverlayClear3.svg)
![](../../Diagrams/Out/Bits32_UNPACR_NOP_Nop.svg)

On Blackhole, `Mode` is bits 1:0, `ClearValue` bits 3:2, `BothBanks` bit 4, `WaitLikeUnpacr` bit 5, `ClrTo1FmtCtrl` bits 7:6, `SetDvalid` bit 8 and `WhichUnpacker` bit 23; `StreamId` is placed from bit 16 and `MsgClrCnt` from bit 12, and only the other modes would read them.

On Quasar, `Mode` is bits 1:0, `ClearValue` bits 3:2, `BothBanks` bit 4, `WaitLikeUnpacr` bit 5, `SetDvalid` bit 7 and `WhichUnpacker` bits 9:8.

## Clearing `SrcA` or `SrcB`

This section describes Wormhole and Blackhole; Quasar's clear is described [below](#quasar).

Similar to a [`ZEROSRC`](ZEROSRC.md) instruction, but sequenced after previous instructions to the same unpacker. On Blackhole, it can also give the bank to the Matrix Unit afterwards; on Wormhole, that is a [mode of its own](#giving-a-bank-to-the-matrix-unit).

### Functional model (Wormhole)

```c
if (BothBanks) {
  UnsupportedFunctionality(); // No known usage; the wait below covers just one bank, so clearing the other races against the Matrix Unit
}

uint1_t UnpackBank = Unpackers[WhichUnpacker].SrcBank;

if (WhichUnpacker == 0) {
  while (SrcA[WaitLikeUnpacr ? UnpackBank : MatrixUnit.SrcABank].AllowedClient != SrcClient::Unpackers) {
    wait;
  }
} else {
  while (SrcB[WaitLikeUnpacr ? UnpackBank : MatrixUnit.SrcBBank].AllowedClient != SrcClient::Unpackers) {
    wait;
  }
}

for (unsigned Bank = 0; Bank < 2; ++Bank) {
  if (BothBanks || Bank == UnpackBank) {
    uint19_t ClearVal = NegativeInfSrcA ? ~0u : 0u;
    if (WhichUnpacker == 0) {
      for (unsigned i = 0; i < 64; ++i) {
        for (unsigned j = 0; j < 16; ++j) {
          SrcA[Bank][i][j] = ClearVal;
        }
      }
    } else {
      if (NegativeInfSrcA) {
        NonContractualBehavior();
        ClearVal = 0u; // NegativeInfSrcA has no effect on SrcB on Wormhole
      }
      for (unsigned i = 0; i < 64; ++i) {
        for (unsigned j = 0; j < 16; ++j) {
          SrcB[Bank][i][j] = ClearVal;
        }
      }
    }
  }
}
```

### Functional model (Blackhole)

```c
if (Mode != 1) {
  UnsupportedFunctionality(); // 0 and 3 free buffer space in the NoC overlay, 2 is a delay between unpacks; no known usage
}
if (StreamId != 0 || MsgClrCnt != 0) {
  UnsupportedFunctionality(); // Only meaningful with other modes; no known usage
}
if (ClearValue == 2 && ClrTo1FmtCtrl == 3) {
  UnsupportedFunctionality(); // Not a clear; see below
}
if (ClearValue >= 2 || ClrTo1FmtCtrl != 0) {
  NonContractualBehavior(); // 2 clears to one, 3 to a value held in a register; see below
}
if (WhichUnpacker == 1 && ClearValue == 1) {
  UnsupportedFunctionality(); // Clearing SrcB to negative infinity; no known usage
}
if (BothBanks) {
  UnsupportedFunctionality(); // Races against the other unpacker, and the wait below covers just one bank; see below
}

uint1_t UnpackBank = Unpackers[WhichUnpacker].SrcBank;
auto& Src = WhichUnpacker == 0 ? SrcA : SrcB;
uint1_t MatrixBank = WhichUnpacker == 0 ? MatrixUnit.SrcABank : MatrixUnit.SrcBBank;

while (Src[WaitLikeUnpacr ? UnpackBank : MatrixBank].AllowedClient != SrcClient::Unpackers) {
  wait;
}

uint19_t ClearVal = ClearValue == 1 ? ~0u : 0u; // Negative infinity, or zero
for (unsigned i = 0; i < 64; ++i) {
  for (unsigned j = 0; j < 16; ++j) {
    Src[UnpackBank][i][j] = ClearVal;
  }
}

if (SetDvalid) {
  if (Src[UnpackBank].AllowedClient != SrcClient::Unpackers) {
    NonContractualBehavior(); // Only possible with WaitLikeUnpacr false, which waited for the Matrix Unit's bank instead
  }
  if (WhichUnpacker == 0 && ThreadConfig[CurrentThread].SRCA_SET_Base != 0) {
    UnsupportedFunctionality(); // No known usage
  }
  // As UNPACR with FlipSrc set: the bank goes to the Matrix Unit, with the unpacker's output format as its implied format,
  // except that a BFP4 or BFP2 input format (BFP4, BFP4a, BFP2, BFP2a) is recorded instead.
  // Unlike FlipSrc, it leaves Unpackers[WhichUnpacker].SrcRow[CurrentThread] as it is.
  Src[UnpackBank].AllowedClient = SrcClient::MatrixUnit;
  uint4_t InFmt = ConfigState.THCON_SEC[WhichUnpacker].REG0_TileDescriptor.InDataFormat;
  (WhichUnpacker ? ImpliedSrcBFmt : ImpliedSrcAFmt)[UnpackBank] = (InFmt & 3) == 3 ? InFmt : ConfigState.THCON_SEC[WhichUnpacker].REG2_Out_data_format;
  Unpackers[WhichUnpacker].SrcBank ^= 1;
}
```

On Blackhole, the clear covers the whole bank, whatever the unpacker's X counter range (`SETADCXX`): it doesn't narrow to the span the next `UNPACR` reads.

### Clearing to one or to a register value

This section describes Blackhole.

`ClearValue` values of 2 and 3, and a nonzero `ClrTo1FmtCtrl`, are `NonContractualBehavior`. The hardware's behavior is as follows. The value is written in one of four formats, picked by `ClearFmt`:

```c
uint4_t InFmt = ConfigState.THCON_SEC[WhichUnpacker].REG0_TileDescriptor.InDataFormat;
uint4_t ClearFmt = (InFmt & 3) == 3 ? InFmt : ConfigState.THCON_SEC[WhichUnpacker].REG2_Out_data_format; // As the implied format above
bool Unsigned = WhichUnpacker == 0 ? ConfigState.ALU_FORMAT_SPEC_REG0_SrcAUnsigned : ConfigState.ALU_FORMAT_SPEC_REG0_SrcBUnsigned;
uint32_t Reg = WhichUnpacker == 0 ? ConfigState.UNP0_NOP_REG_CLR_VAL : ConfigState.UNP1_NOP_REG_CLR_VAL;

uint19_t ClearVal;
if (ClearFmt == INT8) {
  ClearVal = ClearValue == 2 ? WriteSrcInt8(1, Unsigned) : WriteSrcInt8(Reg & 0xff, Unsigned);
} else if (ClearFmt == FP16 || ClearFmt == BFP8a || ClearFmt == BFP4a || ClearFmt == BFP2a || ClearFmt == FP8) {
  ClearVal = WriteSrcFP16(ClearValue == 2 ? 0x3c00 : Reg & 0xffff);
} else if (ClearFmt == TF32 && ClearValue == 3) {
  ClearVal = WriteSrcTF32(Reg & 0x7ffff);
} else {
  ClearVal = WriteSrcBF16(ClearValue == 2 ? 0x3f80 : Reg & 0xffff);
}

uint19_t WriteSrcInt8(uint8_t x, bool Unsigned) {
  // Sign and magnitude (or, when Unsigned, an 8-bit magnitude) in the low mantissa bits,
  // with exponent 16 when the magnitude is nonzero
  uint19_t Sign = Unsigned ? 0 : x >> 7;
  uint8_t Mag = Unsigned ? x : x & 0x7f;
  return (Sign << 18) | (Mag << 8) | (Mag ? 16 : 0);
}
```

`WriteSrcTF32`, `WriteSrcFP16` and `WriteSrcBF16` are as in [`UNPACR`](UNPACR_Regular.md). `Reg` and `Unsigned` are read when the clear happens, after its wait; the formats when the unpacker accepts the instruction.

`ClrTo1FmtCtrl` has no effect on the value. The value 3 together with `ClearValue` 2 turns the instruction into something other than a clear, which is `UnsupportedFunctionality`: with `SetDvalid`, it writes no datum and gives the unpacker's bank to the Matrix Unit, with the unpacker's `LastOutDataFormat` as the bank's [implied format](SrcASrcB.md#implied-data-format), and the hazard described under [`Unpackers[0].WroteDst`](SrcASrcB.md) applies to it; the rest of its behavior is not described here. `ClearValue` 2 and 3 on unpacker 0 also leave the hazard described under "Clearing both banks" armed.

### Clearing both banks

This section describes Blackhole.

`BothBanks` is `UnsupportedFunctionality`, but the hardware's behavior is as follows. After the same wait as above, every datum of both banks of the selected register is set to `ClearVal`; bank ownership, the unpacker's bank, and implied formats are unchanged. Nothing waits for the bank that the wait didn't cover, so if the Matrix Unit has that bank, it can be cleared while being read.

The two unpackers share the hardware signal that selects both banks, so a `BothBanks` clear on one unpacker can disturb what the other unpacker is doing at the same time:
* Any `UNPACR_NOP` clear by the other unpacker that overlaps it can clear both banks of its register too, and if that clear has `SetDvalid`, the bank change can be lost.
* While unpacker 1 clears both banks of `SrcB`, an `UNPACR` on unpacker 0 at the same time can lose some of its writes to `SrcA` (or `Dst`). This depends on `ClearValue` from unpacker 0's most recent clear, which nothing resets: it happens if that was 2 or 3, or if unpacker 0 hasn't done a clear since reset.
* An `UNPACR` on unpacker 1 is unaffected by a `BothBanks` clear on unpacker 0.

Software that uses `BothBanks` anyway should order it against the other unpacker with [`STALLWAIT`](STALLWAIT.md): wait for both unpackers to be idle before the clear, and for the clearing unpacker to be idle before the other unpacker's next instruction.

(The datum layout is that of [`SrcA`](SrcASrcB.md): sign in bit 18, mantissa in bits 17 through 8, exponent in bits 7 through 0.)

### Instruction scheduling

On Blackhole, a clear, with or without `SetDvalid`, comes after every write of the unpacker's earlier `UNPACR`s: none of their datums lands after the clear or in the other bank. That is all it orders: for the rules that need the unpacker's earlier `UNPACR`s to have finished (such as [`UNPACR`](UNPACR_Regular.md#instruction-scheduling)'s `AllDatumsAreZero` rule and the switch between `Dst` and `SrcA`), a clear between counts for nothing, and neither does a Matrix Unit instruction that waits for the bank a clear's `SetDvalid` gave. A clear and a [`ZEROSRC`](ZEROSRC.md) don't share a bank or a clear value either: each clears the bank it chooses, with its own value. But a `ZEROSRC` of the bank a clear writes can take effect before the clear does: see [`ZEROSRC`](ZEROSRC.md#instruction-scheduling).

The rest of this section describes Wormhole.

A clear comes after every write of the unpacker's earlier `UNPACR`s: none of their datums lands after the clear or in the other bank, so a [hand-over](#giving-a-bank-to-the-matrix-unit) behind the clear doesn't race them (a [`SETDVALID`](SETDVALID.md), which doesn't wait for the unpacker, still can). That is all it orders: for [`UNPACR`](UNPACR_Regular.md#instruction-scheduling)'s `AllDatumsAreZero` rule a clear between counts for nothing.

If this instruction does its clearing in the same cycle as the Matrix Unit executes a [`ZEROSRC`](ZEROSRC.md) with `SingleBankMatrixUnit` or `BothBanks` set, it takes that `ZEROSRC`'s choice of bank: it clears `MatrixUnit.SrcABank` / `MatrixUnit.SrcBBank` (or, for `BothBanks`, both banks) rather than `UnpackBank`, and `UnpackBank` is left as it was. This happens whichever of `SrcA` / `SrcB` the `ZEROSRC` itself clears.

Whatever the `ZEROSRC`'s choice of bank, the two instructions also share the `SrcA` clear value in that cycle: if the `ZEROSRC` has `NegativeInfSrcA` set (even if it only clears `SrcB`), or this instruction clears `SrcA` with `NegativeInfSrcA` set, every `SrcA` bank cleared in that cycle is set to negative infinity.

With `WaitLikeUnpacr` false, this instruction waits until the Matrix Unit's current bank belongs to the Unpackers, so it does not overlap a `ZEROSRC` that the Matrix Unit issues while still using that bank. With `WaitLikeUnpacr` true it waits only for `UnpackBank`, so it can execute while the Matrix Unit is using the other bank; software must not let it race with any `ZEROSRC` that has `SingleBankMatrixUnit` or `BothBanks` set. Whether the two clear in the same cycle depends on timing (e.g. when the two are issued by different threads with nothing ordering them), so if they can, every datum in both banks of the register this instruction clears, and in every bank the `ZEROSRC` clears, is `UnpredictableValue`. A clear and a `ZEROSRC` that one thread issues never clear in the same cycle, in either order, though a `ZEROSRC` of the bank the clear writes can take effect before the clear does: see [`ZEROSRC`](ZEROSRC.md#instruction-scheduling).

`ClearBesideZEROSRC` is the same-cycle rule as a function over the Wait Gate's [instruction history](WaitGate.md#instruction-history), returning a [`SrcRace`](SrcASrcB.md#instruction-scheduling), with either instruction as `Earlier`. It takes every `ZEROSRC` and every clear, whatever `SingleBankMatrixUnit`, `BothBanks` and `WaitLikeUnpacr` are. Two threads' clear and `ZEROSRC` are ordered by a hand-over behind a `STALLWAIT` on the Unpacker (C1 or C2) when the clear comes first, or on the Matrix Unit (C7) when the `ZEROSRC` does:

```c
SrcRace ClearBesideZEROSRC(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  if (TTArchitecture == Wormhole && Earlier.ClearsSrc && Later.Opcode == ZEROSRC && Earlier.Thread != Later.Thread &&
      !UnpackerWaitedFor(Earlier, Later)) {
    return BanksUnpredictable;
  }
  if (TTArchitecture == Wormhole && Earlier.Opcode == ZEROSRC && Later.ClearsSrc && Earlier.Thread != Later.Thread &&
      !WaitedFor(Earlier, 7, Later)) {
    return BanksUnpredictable;
  }
  return InOrder;
}
```

## Giving a bank to the Matrix Unit

This section describes Wormhole. On Blackhole, a clear's `SetDvalid` gives the bank instead ([above](#functional-model-blackhole)).

Similar to a [`SETDVALID`](SETDVALID.md) instruction, but sequenced after previous instructions to the same unpacker.

### Functional model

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

### Instruction scheduling

This mode does not automatically wait at the Wait Gate to ensure that `AllowedClient == SrcClient::Unpackers`, so unless sequenced after an [`UNPACR` (Move datums from L1 to `SrcA` or `SrcB` or `Dst`)](UNPACR_Regular.md) or an `UNPACR_NOP` [clear](#clearing-srca-or-srcb) which performs the desired wait, software may wish to use [`STALLWAIT`](STALLWAIT.md) (with block bit B3 and condition code C8 or C9) prior to `UNPACR_NOP`.

The bank switch is sequenced after previous instructions to the same unpacker, but not after all of their writes to `SrcA` or `SrcB`: if an [`UNPACR`](UNPACR_Regular.md) to the same unpacker is still writing when this instruction executes, the last datums of that `UNPACR` (for example the last 8 or 16 of a 256-datum unpack) can be missing from the bank given to the Matrix Unit, and are then written to the other bank once that bank is the Unpackers' (at the rows the hand-over's reset of the row pointer gives), so every datum that `UNPACR` writes is `UnpredictableValue` in both banks from the hand-over on: the hazard is this hand-over's, and a later instruction that gives either bank on or back adds none. This holds for an `UNPACR` with `FlipSrc` too: its last datums can miss the bank its own `FlipSrc` gives and land in the bank this instruction gives. Whether this happens depends on how long the `UNPACR` takes (its datum count, formats and `Throttle_mode`); a few instructions between the two can be enough, but not always. To be safe, software should use [`STALLWAIT`](STALLWAIT.md) (with block bit B3 and condition code C1 for unpacker 0, or C2 for unpacker 1) between such an `UNPACR` and `UNPACR_NOP`, or give the bank to the Matrix Unit with the `UNPACR`'s own `FlipSrc` instead.

`GiveAfterUNPACR` is this rule as a function over the Wait Gate's [instruction history](WaitGate.md#instruction-history), returning a [`SrcRace`](SrcASrcB.md#instruction-scheduling), with `Later` the `UNPACR_NOP` that gives the bank, `UnpackerWaitedFor` saying when the `UNPACR` has finished, and `ClearBetween` ([`SrcA` and `SrcB`](SrcASrcB.md#instruction-scheduling)) a clear between them, which comes after the `UNPACR`'s writes:

```c
SrcRace GiveAfterUNPACR(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  if (TTArchitecture == Wormhole && Earlier.Opcode == UNPACR && Later.GivesSrc && (Earlier.Srcs & Later.Srcs) != 0 &&
      !UnpackerWaitedFor(Earlier, Later) && !ClearBetween(Earlier, Later)) {
    return EarlierUnpredictable;
  }
  return InOrder;
}
```

## MMIO register write

This section describes Wormhole.

Once previous `UNPACR` instructions have finished their L1 reads, perform a 32-bit memory write within a small window of the MMIO address space. This mode is `NonContractualBehavior`; it has no known usage, the address window is selected by state (`SetRegBase`) which is not part of the regular backend configuration, and the write is ordered against nothing other than the unpacker's own L1 reads.

### Functional model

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

The bits of `Addr` will consist of 12 fixed bits (`0xFFB`), two bits from `SetRegBase`, six bits from `AddrMid`, ten more bits from `SetRegBase`, then two fixed bits (`0b00`). See the [memory map](../BabyRISCV/README.md#memory-map) for details of what exists within this range.

## Overlay message clear

This section describes Wormhole.

Like the [MMIO register write](#mmio-register-write), but for writing to very specific NoC Overlay registers. This mode is `NonContractualBehavior`; it has no known usage, and the write is ordered against nothing other than the unpacker's own L1 reads.

### Functional model

```c
NonContractualBehavior(); // No known usage

uint6_t StreamId;
if (ClearCount >= 256) {
  StreamId = WhichStream;
} else {
  StreamId = ThreadConfig[CurrentThread].NOC_OVERLAY_MSG_CLEAR_StreamId[WhichUnpacker];
}
NOC_STREAM_WRITE_REG(StreamId, STREAM_MSG_DATA_CLEAR_REG_INDEX, 1);
```

Only the high three bits of `ClearCount` are looked at, and only to choose the stream: every form clears one message, whatever `ClearCount` and `ThreadConfig[CurrentThread].NOC_OVERLAY_MSG_CLEAR_MsgNum[WhichUnpacker]` hold.

See [Overlay streams transmitting to software](../../WormholeB0/NoC/Overlay/TransmitToSoftware.md) for context around `STREAM_MSG_DATA_CLEAR_REG_INDEX`.

## Occupying the unpacker

This section describes Wormhole.

Does nothing other than occupying an unpacker for one cycle.

### Functional model

```c
// Causes no effects
```

## Quasar

On Quasar, `UNPACR_NOP` is for unpackers 0 (`SrcA`) and 1 (`SrcB`), and runs `QuasarUnpackNop` in sequence with that unpacker's other instructions. Mode 0 clears the unpacker's bank, or with `BothBanks` both banks, to zero, setting both zero flags of every datum unless `ALU_ACC_CTRL_Zero_Flag_disabled_src` is set, or with `ClearValue` 1 to negative infinity in the unpacker's register format, with the zero flags clear; with `SetDvalid` it then records that format as the implied format of both banks, and gives the bank to the Matrix Unit. Mode 2 gives the bank to the Matrix Unit without clearing it or recording a format. Either mode first waits for a bank to be the Unpackers': the unpacker's own with `WaitLikeUnpacr`, else the Matrix Unit's current bank. Giving with `BothBanks` gives both banks of `SrcB` to the Matrix Unit and leaves `Unpackers[1].SrcBank` as it was. Modes 0 and 2 of unpacker 0 also record `ALU_ACC_CTRL_Zero_Flag_disabled_src`, which a later [`ZEROSRC`](ZEROSRC.md) of `SrcA` reads. Mode 1 changes nothing.

```c
void QuasarUnpackNop(uint2_t WhichUnpacker, bool SetDvalid, bool WaitLikeUnpacr, bool BothBanks, uint2_t ClearValue,
                     uint2_t Mode) {
  if (TTArchitecture != Quasar) {
    return;
  }
  // Quasar has a single configuration state.
  auto& ConfigState = Config[0];
  if (Mode == 3) {
    UndefinedBehavior(); // Runs as an unpack of the buffer descriptor that bits 6:2 select; see below
  }
  if (WhichUnpacker == 3) {
    UndefinedBehavior(); // Reaches no unpacker; see below
  }
  if (WhichUnpacker == 2 && Mode != 1) {
    UndefinedBehavior(); // Unpacker 2 has no SrcS clear or hand-over; see below
  }
  if (WhichUnpacker == 2 || ClearValue >= 2) {
    NonContractualBehavior(); // A reserved unpacker; ClearValue bit 1 is read by nothing, so 2 clears as 0 and 3 as 1
  }
  if (Insn.Bit[6] || Insn.Bits[23:10] != 0) {
    NonContractualBehavior(); // Bits that current hardware ignores
  }

  if (WhichUnpacker < 2 && Mode != 1) {
    uint1_t UnpackBank = WhichUnpacker == 0 ? Unpackers[0].SrcBank : Unpackers[1].SrcBank;

    if (WhichUnpacker == 0) {
      while (SrcA[WaitLikeUnpacr ? UnpackBank : MatrixUnit.SrcABank].AllowedClient != SrcClient::Unpackers) {
        wait;
      }
    } else {
      while (SrcB[WaitLikeUnpacr ? UnpackBank : MatrixUnit.SrcBBank].AllowedClient != SrcClient::Unpackers) {
        wait;
      }
    }

    bool GivesBank = Mode == 2 || SetDvalid;
    if (BothBanks && GivesBank) {
      if (WhichUnpacker == 0) {
        UndefinedBehavior(); // See below
      }
      if (SrcB[0].AllowedClient == SrcClient::MatrixUnit || SrcB[1].AllowedClient == SrcClient::MatrixUnit) {
        UndefinedBehavior(); // See below
      }
    }

    uint8_t OutFormat = ConfigState.THCON_UNPACKER[WhichUnpacker].OUT_DATA_FORMAT;
    if (Mode == 0) {
      bool NegativeInf = ClearValue & 1;
      if (NegativeInf && QuasarNegativeInfinity(OutFormat) == 0) {
        UnsupportedFunctionality(); // Negative infinity in another register format is not described here
      }
      uint20_t Val = NegativeInf ? QuasarNegativeInfinity(OutFormat) : 0;
      bool Flag = !NegativeInf && !ConfigState.ALU_ACC_CTRL_Zero_Flag_disabled_src;
      for (unsigned Bank = 0; Bank < 2; ++Bank) {
        for (unsigned i = 0; i < 64; ++i) {
          for (unsigned j = 0; j < 16; ++j) {
            if ((BothBanks || Bank == UnpackBank) && WhichUnpacker == 0) {
              SrcA[Bank][i][j] = Val;
              SrcA[Bank].ZeroFlag[i][j] = Flag;
              SrcA[Bank].UpperZeroFlag[i][j] = Flag;
            }
            if ((BothBanks || Bank == UnpackBank) && WhichUnpacker == 1) {
              SrcB[Bank][i][j] = Val;
              SrcB[Bank].ZeroFlag[i][j] = Flag;
              SrcB[Bank].UpperZeroFlag[i][j] = Flag;
            }
          }
        }
      }
      if (SetDvalid && WhichUnpacker == 0) {
        ImpliedSrcAFmt[0] = OutFormat;
        ImpliedSrcAFmt[1] = OutFormat;
      }
      if (SetDvalid && WhichUnpacker == 1) {
        ImpliedSrcBFmt[0] = OutFormat;
        ImpliedSrcBFmt[1] = OutFormat;
      }
    }

    if (GivesBank && WhichUnpacker == 0) {
      SrcA[UnpackBank].AllowedClient = SrcClient::MatrixUnit;
      Unpackers[0].SrcBank ^= 1;
    }
    if (GivesBank && WhichUnpacker == 1 && BothBanks) {
      SrcB[0].AllowedClient = SrcClient::MatrixUnit;
      SrcB[1].AllowedClient = SrcClient::MatrixUnit;
    }
    if (GivesBank && WhichUnpacker == 1 && !BothBanks) {
      SrcB[UnpackBank].AllowedClient = SrcClient::MatrixUnit;
      Unpackers[1].SrcBank ^= 1;
    }

    // What a later ZEROSRC of SrcA reads for its zero flags.
    if (WhichUnpacker == 0) {
      Unpackers[0].ClearZeroFlagsDisabled = ConfigState.ALU_ACC_CTRL_Zero_Flag_disabled_src;
    }
  }
}

// The datum a clear to negative infinity writes in register format Format, or 0 for a format not described here.
uint20_t QuasarNegativeInfinity(uint8_t Format) {
  return Format == MXFP4_2x_A ? 0x87e1f // Both halves of a packed datum
       : Format == MXFP4_2x_B ? 0xbfeff
       : Format == BF16 || Format == TF32 ? 0x400ff
       : Format == FP16 || Format == FP32 || Format == INT16 || Format == INT32 ? 0x4001f
       : Format == INT8 || Format == UINT8 ? 0x47f10 // -127
       : 0;
}
```

`OUT_DATA_FORMAT` is the unpacker's register format, as for its [unpacks](Unpackers/README.md#quasar). The datums are as in [`SrcA` and `SrcB`](SrcASrcB.md): negative infinity is FP16's for the 16-bit and 32-bit formats with a 5-bit exponent, BF16's for BF16 and TF32, -127 for INT8 and UINT8, and in both halves of a packed MXFP4_2x datum.

The cases above that are `UndefinedBehavior` do the following:
* `Mode` 3 runs as an unpack of the buffer descriptor that bits 6:2 select, with its argument cleared and the format and tile shape checks skipped.
* `WhichUnpacker` 3 reaches no unpacker, so nothing accepts the instruction and the issuing thread stalls.
* `WhichUnpacker` 2 with `Mode` 0 or 2 reaches unpacker 2, which has no `SrcS` clear: it never completes the instruction, and runs nothing after it until reset. With `SetDvalid` (always, with `Mode` 2), [`SrcS`](SrcS.md)'s data-valid scheme takes a hand-over from unpacker 2 in every cycle from then on, so both `SrcS` banks stay valid and the Vector Unit's `SrcS` loads no longer wait. With `Mode` 1 it is an ordering no-op on unpacker 2 (`NonContractualBehavior`: a reserved select).
* `BothBanks` while giving `SrcA`'s banks: the copy of `SrcA`'s data-valid scheme that the issue stage waits on takes it for a one-bank hand-over that moves the bank pointer, while the Matrix Unit's own copy takes both banks, so the two disagree (a later `SrcA` read can stall the thread for good).
* `BothBanks` while giving `SrcB`'s banks when the Matrix Unit has one of them: that bank can be given over again after the Matrix Unit gives it back, so the data-valid bits and bank pointers no longer pair up.

### Instruction scheduling

This section describes Quasar.

A bank `UNPACR_NOP` gives to the Matrix Unit is given a few cycles after the instruction executes, while the unpacker moves on to its other bank at once: see [`CLEARDVALID`](CLEARDVALID.md#ordering-after-an-unpacr-that-gives-the-same-bank) for the releases that must wait for it. [`ZEROSRC`](ZEROSRC.md#instruction-scheduling) describes how a `ZEROSRC` must be ordered after an `UNPACR_NOP` of the same register.

With clock gating enabled and a hysteresis below its reset value, a `STALLWAIT` for a `SrcA` bank an `UNPACR_NOP` gives over can wait for good, and an unpack right behind a clear of `SrcA` can lose its first rows: see [clock gating](../ClockGating.md#quasar).
