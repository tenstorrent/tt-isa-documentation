# `CLEARDVALID` (Give `SrcA` / `SrcB` banks to Unpackers)

**Summary:** The `SrcA` and/or `SrcB` banks held by the [Matrix Unit (FPU)](MatrixUnit.md) are given to the Unpackers, and the Matrix Unit (FPU) is optionally flipped to using the other `SrcA` and/or `SrcB` bank.

The `Reset` bit is `UnsupportedFunctionality` and its use is strongly discouraged, as it will typically result in nondeterministic hangs.

See also [`SETDVALID`](SETDVALID.md). It is also possible to use [`SETRWC`](SETRWC.md) to perform a slightly different flavour of flip.

**Backend execution unit:** [Matrix Unit (FPU)](MatrixUnit.md)

On Quasar, `CLEARDVALID` can also act on `Dst`'s data-valid bits and bank pointers (see [`Dst`](Dst.md)), and on [`SrcS`](SrcS.md).

## Syntax

```c
TT_CLEARDVALID(((/* bool */ FlipSrcB) << 1) +
                 /* bool */ FlipSrcA,
               ((/* bool */ KeepReadingSameSrc) << 1) +
                 /* bool */ Reset)
```

On Quasar, the syntax is instead:

```c
TT_CLEARDVALID(((/* bool */ FlipSrcB) << 1) +
                 /* bool */ FlipSrcA,
                 /* u2 */ ClearSrcS,
                 /* u4 */ DestDvalidReset,
                 /* u4 */ DestClientBankReset,
                 /* u4 */ DestPulseLast,
               ((/* bool */ KeepReadingSameSrc) << 1) +
                 /* bool */ Reset)
```

## Encoding

![](../../Diagrams/Out/Bits32_CLEARDVALID.svg)

On Quasar, `Reset` is bit 0, `KeepReadingSameSrc` bit 1, `DestPulseLast` bits 5 through 2, `DestClientBankReset` bits 9 through 6, `DestDvalidReset` bits 13 through 10, `ClearSrcS` bits 21 and 20, `FlipSrcA` bit 22 and `FlipSrcB` bit 23.

## Functional model

```c
if (TTArchitecture == Quasar) {
  if (Insn.Bits[19:14] != 0) {
    UnsupportedFunctionality();
  }
  // Quasar has a single configuration state.
  auto& ConfigState = Config[0];
  if (Reset) {
    UnsupportedFunctionality();
  }
  // ClearSrcS bit 0 drops the SrcS bank Unpacker 2 handed over last, which the Vector Unit has not read, and
  // puts every SrcS client on that bank, so the next hand-over fills it again (SrcS.md).
  if (ClearSrcS.Bit[0]) {
    uint1_t r = SrcSClients[1].Bank;
    if (SrcSClients[0].Bank == r || SrcSClients[2].Bank != r || SrcSClients[3].Bank != r
     || !SrcSBanks[r].DataValid || SrcSBanks[r ^ 1].DataValid
     || SrcSBanks[0].PackReady || SrcSBanks[1].PackReady
     || !SrcSBanks[0].VectorWriteReady || !SrcSBanks[1].VectorWriteReady) {
      UndefinedBehavior(); // Defined only one hand-over ahead of the Vector Unit, with Packer 1 holding no bank
    }
    SrcSBanks[r].DataValid = false;
    SrcSClients[0].Bank = r;
  }


  // A "last" of each client DestPulseLast names, on the bank its pointer names (Dst.md), then the
  // data-valid bits DestDvalidReset names cleared in both banks, then the bank pointers
  // DestClientBankReset names set to bank 0.
  for (unsigned c = 0; c < 4; ++c) {
    if (DestPulseLast.Bit[c]) {
      uint4_t ToggleMask = c == 0 ? ConfigState.UNPACK_TO_DEST_DVALID_CTRL_toggle_mask
                         : c == 1 ? ConfigState.MATH_DEST_DVALID_CTRL_toggle_mask
                         : c == 2 ? ConfigState.SFPU_DEST_DVALID_CTRL_toggle_mask
                         : ConfigState.PACK_DEST_DVALID_CTRL_toggle_mask;
      bool NoAutoToggle = c == 0 ? ConfigState.UNPACK_TO_DEST_DVALID_CTRL_disable_auto_bank_id_toggle
                        : c == 1 ? ConfigState.MATH_DEST_DVALID_CTRL_disable_auto_bank_id_toggle
                        : c == 2 ? ConfigState.SFPU_DEST_DVALID_CTRL_disable_auto_bank_id_toggle
                        : ConfigState.PACK_DEST_DVALID_CTRL_disable_auto_bank_id_toggle;
      DstLast(c, DstClients[c].Bank, ToggleMask, NoAutoToggle);
    }
  }
  for (unsigned b = 0; b < 2; ++b) {
    DstBanks[b].DataValid &= ~DestDvalidReset;
  }
  for (unsigned Client = 0; Client < 4; ++Client) {
    if (DestClientBankReset.Bit[Client]) {
      DstClients[Client].Bank = 0;
    }
  }

  // ClearSrcS bit 1 gives Packer 1's SrcS bank back to the Vector Unit, as Packer 1's own hand-off does.
  if (ClearSrcS.Bit[1]) {
    SrcSPackerDone();
  }

  // Give SrcA and/or SrcB banks back to the Unpackers, as on Wormhole and Blackhole, a SrcB bank with
  // its sparsity metadata. A bank the Matrix Unit does not hold stays the Unpackers', and the Matrix
  // Unit still moves past it (see below).
  if (FlipSrcA) {
    if (SrcA[MatrixUnit.SrcABank].AllowedClient != SrcClient::MatrixUnit) {
      NonContractualBehavior();
    }
    SrcA[MatrixUnit.SrcABank].AllowedClient = SrcClient::Unpackers;
    if (!KeepReadingSameSrc) {
      MatrixUnit.SrcABank ^= 1;
    }
  }
  if (FlipSrcB) {
    if (SrcB[MatrixUnit.SrcBBank].AllowedClient != SrcClient::MatrixUnit) {
      NonContractualBehavior();
    }
    SrcB[MatrixUnit.SrcBBank].AllowedClient = SrcClient::Unpackers;
    SrcB[MatrixUnit.SrcBBank].MetadataValid = false;
    if (!KeepReadingSameSrc) {
      MatrixUnit.SrcBBank ^= 1;
    }
  }
  return;
}
if (Reset) {
  UnsupportedFunctionality(); // Reset is unsafe and drops SrcA/B banks: see https://github.com/tenstorrent/tt-metal/issues/22383
  MatrixUnit.SrcABank = 0;
  MatrixUnit.SrcBBank = 0;
  Unpackers[0].SrcBank = 0;
  Unpackers[1].SrcBank = 0;
  SrcA[0].AllowedClient = SrcA[1].AllowedClient = SrcClient::Unpackers;
  SrcB[0].AllowedClient = SrcB[1].AllowedClient = SrcClient::Unpackers;
  if (TTArchitecture == Blackhole) {
    ImpliedSrcAFmt[0] = ImpliedSrcAFmt[1] = 0;
    ImpliedSrcBFmt[0] = ImpliedSrcBFmt[1] = 0;
  }
} else {
  if (FlipSrcA) {
    SrcA[MatrixUnit.SrcABank].AllowedClient = SrcClient::Unpackers;
    if (!KeepReadingSameSrc) {
      MatrixUnit.SrcABank ^= 1;
    }
  }
  if (FlipSrcB) {
    SrcB[MatrixUnit.SrcBBank].AllowedClient = SrcClient::Unpackers;
    if (!KeepReadingSameSrc) {
      MatrixUnit.SrcBBank ^= 1;
    }
  }
}
```

## Ordering after an `UNPACR` that gives the same bank

This section describes Wormhole, Blackhole and Quasar.


`CLEARDVALID` does not wait for anything: it acts on `MatrixUnit.SrcABank` / `MatrixUnit.SrcBBank` as soon as the Matrix Unit (FPU) executes it, whoever owns that bank. On Wormhole and Blackhole, if the issuing thread or another has just given that bank to the Matrix Unit (FPU) with an [`UNPACR`](UNPACR_Regular.md) with `FlipSrc` or with [`UNPACR_NOP`](UNPACR_NOP.md), `CLEARDVALID` can execute before the Unpacker has finished and given the bank over. The bank is then still the Unpackers', so `CLEARDVALID` leaves it as it is but still moves `MatrixUnit.SrcABank` / `MatrixUnit.SrcBBank` past it, and when the hand-over then lands the bank belongs to the Matrix Unit (FPU) out of turn: from then on the Matrix Unit (FPU) and the Unpackers use the two banks out of step, and later Matrix Unit (FPU) instructions can read stale data. The flip bits of [`SETRWC`](SETRWC.md) behave the same way. Whether the release runs first depends on timing, and the banks then stay out of step until reset, so such a release is `UndefinedBehavior`.

`ReleaseAfterGive` says when the release (`Later`) is ordered after the give (`Earlier`), in the terms of [`SrcA` and `SrcB`](SrcASrcB.md#instruction-scheduling): e.g. with a [`STALLWAIT`](STALLWAIT.md) between the two whose block mask includes B6 (Matrix Unit instructions) and whose condition mask includes the Unpacker that gives the bank (C1 for `SrcA`, C2 for `SrcB`), or a Matrix Unit (FPU) instruction that reads the bank, such as [`MOVA2D`](MOVA2D.md) or [`MOVB2D`](MOVB2D.md), which waits until the bank has been given to it. A `STALLWAIT` on C10 or C11 (C7 or C8 on Blackhole) without C1 or C2 doesn't order them.

```c
SrcRace ReleaseAfterGive(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  if ((Earlier.FlipSrc || Earlier.GivesSrc) && Later.Opcode in {CLEARDVALID, SETRWC} &&
      (Earlier.Srcs & Later.GivesBack) != 0 && !GiveWaitedFor(Earlier, Later)) {
    return RaceUndefined;
  }
  return InOrder;
}
```

On Quasar, an [`UNPACR_NOP`](UNPACR_NOP.md) that gives a bank to the Matrix Unit (FPU) does so a few cycles after it executes, while the Unpacker moves on to its other bank at once. A `CLEARDVALID` that gives that bank back before any wait has seen it given over is `UndefinedBehavior`, and so are the flip bits of [`SETRWC`](SETRWC.md): if the release runs first, the bank is not yet the Matrix Unit's, so the release gives nothing back but still moves `MatrixUnit.SrcABank` / `MatrixUnit.SrcBBank` past it, and the hand-over then lands on a bank the Matrix Unit (FPU) has passed. A later Matrix Unit (FPU) instruction can then read that bank without waiting for its own unpack, or later Unpacker instructions and releases can wait for it forever. To order them, put a [`STALLWAIT`](STALLWAIT.md) between the two whose block mask includes B6 and whose conditions include C13 (for `SrcA`) or C14 (for `SrcB`), or a Matrix Unit (FPU) instruction that reads the bank.

On Quasar, a release can also race an unpack with `SetDatValid`: a `CLEARDVALID`, or the flip bits of [`SETRWC`](SETRWC.md), giving back the bank that an unpack into the same `Src` is filling, with no wait on that Unpacker between them, is `UndefinedBehavior`. Which of the two lands first depends on timing: if the release runs first, it acts as in [giving back a bank the Matrix Unit does not hold](#giving-back-a-bank-the-matrix-unit-does-not-hold); if the hand-over lands first, the release gives back the bank just filled, and a later Matrix Unit (FPU) instruction can wait for it forever. To order them, put a [`STALLWAIT`](STALLWAIT.md) between the two whose block mask includes B6 and whose conditions include the Unpacker (C1 for `SrcA`, C2 for `SrcB`).

## Giving back a bank the Matrix Unit does not hold

On Quasar, giving back a `SrcA` or `SrcB` bank that the Matrix Unit (FPU) does not hold, with no unpack into that `Src` still running, does not wait: the bank stays the Unpackers' (for `SrcB`, its `MetadataValid` is still cleared), and `MatrixUnit.SrcABank` / `MatrixUnit.SrcBBank` still moves past it unless `KeepReadingSameSrc` is set. The Unpackers' next hand-over then lands on the bank the Matrix Unit (FPU) has passed, so the Matrix Unit (FPU) receives the next two banks in swapped order. The flip bits of [`SETRWC`](SETRWC.md) behave the same way. This is `NonContractualBehavior`.

## `DestPulseLast` while `Dst` is in use

On Quasar, a `CLEARDVALID` with bit 0 of `DestPulseLast` set while an unpack to `Dst` may still be writing, or with bit 3 set while a [`PACR`](PACR.md) on packer 0 may still be reading `Dst`, is `UndefinedBehavior`: the "last" moves that client's data-valid bits and bank pointer ([`Dst`](Dst.md)) under the access, which then waits in, or writes to, a bank the program did not mean, and the chain of clients can stop for good. A [`STALLWAIT`](STALLWAIT.md#quasar) with block bit B6 and condition C1 (for bit 0) or C4 (for bit 3) before the `CLEARDVALID` orders it after every such access of its thread.

`PulseLastAfterDstAccess` is this rule as a function over the Wait Gate's [instruction history](WaitGate.md#instruction-history), returning a [`DstRace`](Dst.md#instruction-scheduling), with `Later` the `CLEARDVALID`; an unpack or `PACR` of another thread is ordered before it only by a hand-over behind such a `STALLWAIT` by that thread:

```c
DstRace PulseLastAfterDstAccess(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  if (TTArchitecture == Quasar) {
    if (Earlier.Client == Unpacker && Later.DestPulseLast.Bit[0] && !WaitedFor(Earlier, 1, Later)) {
      return RaceUndefined;
    }
    if (Earlier.Client == Packer && Later.DestPulseLast.Bit[3] && !WaitedFor(Earlier, 4, Later)) {
      return RaceUndefined;
    }
  }
  return InOrder;
}
```
