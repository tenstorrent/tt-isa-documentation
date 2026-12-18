# `CLEARDVALID` (Give `SrcA` / `SrcB` banks to Unpackers)

**Summary:** The `SrcA` and/or `SrcB` banks currently being used by the [Matrix Unit (FPU)](MatrixUnit.md) are given to the Unpackers, and then the Matrix Unit (FPU) is optionally flipped to using the other `SrcA` and/or `SrcB` bank.

Can also be used to completely reset the `SrcA` / `SrcB` synchronization mechanism, giving all banks to the Unpackers, setting the Unpackers to write to bank 0, and setting the Matrix Unit (FPU) to use bank 0 (though Matrix Unit (FPU) instructions which wait for bank validity will not be able to read from here until the bank is given back to the Matrix Unit). This mode is `UnsupportedFunctionality` and its use is strongly discouraged, as it will typically result in nondeterministic hangs.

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

On Quasar, `Reset` is bit 0, `KeepReadingSameSrc` bit 1, `DestPulseLast` bits 5 through 2, `DestClientBankReset` bits 9 through 6, `DestDvalidReset` bits 13 through 10, `ClearSrcS` bits 21 and 20, `FlipSrcA` bit 22 and `FlipSrcB` bit 23; bits 19 through 14 are 0.

## Functional model

```c
if (TTArchitecture == Quasar) {
  // Quasar has a single configuration state.
  auto& ConfigState = Config[0];
  if (Reset) {
    UnsupportedFunctionality();
  }
  // ClearSrcS bit 0 drops the SrcS bank Unpacker 2 handed over last, which the Vector Unit has not read, and
  // puts every SrcS client on that bank, so the next hand-over fills it again (SrcS.md).
  if (ClearSrcS & 1) {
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
    if ((DestPulseLast >> c) & 1) {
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
    if ((DestClientBankReset >> Client) & 1) {
      DstClients[Client].Bank = 0;
    }
  }

  // ClearSrcS bit 1 gives Packer 1's SrcS bank back to the Vector Unit, as Packer 1's own hand-off does.
  if (ClearSrcS & 2) {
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


`CLEARDVALID` does not wait for anything: it acts on `MatrixUnit.SrcABank` / `MatrixUnit.SrcBBank` as soon as the Matrix Unit (FPU) executes it, whoever owns that bank. On Blackhole, if the issuing thread has just given that bank to the Matrix Unit (FPU) with an [`UNPACR`](UNPACR_Regular.md) with `FlipSrc` or with [`UNPACR_NOP`](UNPACR_NOP.md), `CLEARDVALID` can execute before the Unpacker has finished and given the bank over. The bank is then still the Unpackers', so `CLEARDVALID` leaves it as it is but still moves `MatrixUnit.SrcABank` / `MatrixUnit.SrcBBank` past it, and when the hand-over then lands the bank belongs to the Matrix Unit (FPU) out of turn: from then on the Matrix Unit (FPU) and the Unpackers use the two banks out of step, and later Matrix Unit (FPU) instructions can read stale data. The flip bits of [`SETRWC`](SETRWC.md) behave the same way. Whether the release runs first depends on timing, and the banks then stay out of step until reset, so such a release is `UndefinedBehavior`.

To order them, put a [`STALLWAIT`](STALLWAIT.md) between the two whose block mask includes B6 (Matrix Unit instructions) and whose condition mask includes the Unpacker that gives the bank (C1 for `SrcA`, C2 for `SrcB`), or a Matrix Unit (FPU) instruction that reads the bank, such as [`MOVA2D`](MOVA2D.md) or [`MOVB2D`](MOVB2D.md), which waits until the bank has been given to it.

On Quasar, an [`UNPACR_NOP`](UNPACR_NOP.md) that gives a bank to the Matrix Unit (FPU) does so a few cycles after it executes, while the Unpacker moves on to its other bank at once. A `CLEARDVALID` that gives that bank back before any wait has seen it given over is `UndefinedBehavior`, and so are the flip bits of [`SETRWC`](SETRWC.md): if the release runs first, the bank is not yet the Matrix Unit's, so the release gives nothing back but still moves `MatrixUnit.SrcABank` / `MatrixUnit.SrcBBank` past it, and the hand-over then lands on a bank the Matrix Unit (FPU) has passed. A later Matrix Unit (FPU) instruction can then read that bank without waiting for its own unpack, or later Unpacker instructions and releases can wait for it forever. To order them, put a [`STALLWAIT`](STALLWAIT.md) between the two whose block mask includes B6 and whose conditions include C13 (for `SrcA`) or C14 (for `SrcB`), or a Matrix Unit (FPU) instruction that reads the bank.

On Quasar, a release can also race an unpack with `SetDatValid`: a `CLEARDVALID`, or the flip bits of [`SETRWC`](SETRWC.md), giving back the bank that an unpack into the same `Src` is filling, with no wait on that Unpacker between them, is `UndefinedBehavior`. Which of the two lands first depends on timing: if the release runs first, it acts as in [giving back a bank the Matrix Unit does not hold](#giving-back-a-bank-the-matrix-unit-does-not-hold); if the hand-over lands first, the release gives back the bank just filled, and a later Matrix Unit (FPU) instruction can wait for it forever. To order them, put a [`STALLWAIT`](STALLWAIT.md) between the two whose block mask includes B6 and whose conditions include the Unpacker (C1 for `SrcA`, C2 for `SrcB`).

## Giving back a bank the Matrix Unit does not hold

On Quasar, giving back a `SrcA` or `SrcB` bank that the Matrix Unit (FPU) does not hold, with no unpack into that `Src` still running, does not wait: the bank stays the Unpackers' (for `SrcB`, its `MetadataValid` is still cleared), and `MatrixUnit.SrcABank` / `MatrixUnit.SrcBBank` still moves past it unless `KeepReadingSameSrc` is set. The Unpackers' next hand-over then lands on the bank the Matrix Unit (FPU) has passed, so the Matrix Unit (FPU) receives the next two banks in swapped order. The flip bits of [`SETRWC`](SETRWC.md) behave the same way. This is `NonContractualBehavior`.
