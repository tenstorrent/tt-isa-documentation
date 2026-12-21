# `SETDMAREG` (Read packer configuration or state into GPRs)

**Summary:** Read 128 bits of packer configuration or state, and write between 16 and 128 bits of that to GPRs. Can also be used to set four consecutive GPRs to zero.

On Quasar, where `SETDMAREG` is called `SETGPR`, this mode reads one of the packers' [exponent statistics](#exponent-statistics-on-quasar) instead, chosen by `InputHalfReg`; `InputSource` and `WhichPackers` are not used.

**Backend execution unit:** [Scalar Unit (ThCon)](ScalarUnit.md)

## Syntax

```c
TT_SETDMAREG(/* u2 */ ResultSize,
           ((/* u4 */ WhichPackers) << 7) +
           ((/* u4 */ InputSource ) << 3) +
             /* u3 */ InputHalfReg,
             1,
             /* u7 */ ResultHalfReg)
```

## Encoding

![](../../Diagrams/Out/Bits32_SETDMAREG_Special.svg)

## Functional model

```c
typedef struct {
  // First 32 bits:
  uint16_t TileSize;
  uint16_t Reserved0;
  // Next 32 bits: (in order, from least significant bits)
  uint16_t Reserved1;
  uint4_t DataFormat;
  uint1_t DisableZeroCompression;
  uint3_t SpareBits;
  uint8_t Reserved2;
  // Next 32 bits:
  uint32_t AllZeroFlags;
  // Final 32 bits:
  uint32_t Reserved3;
} TileHeader; // No padding: the fields fill 128 bits in the order shown

// Various 128 bit values, chosen using InputSource field (on Quasar, using InputHalfReg).
uint32_t Values[4] = {0};
if (TTArchitecture == Quasar) {
  if (InputSource != 0 || WhichPackers != 0 || ResultSize == 3) {
    NonContractualBehavior(); // Current hardware ignores InputSource and WhichPackers, and treats ResultSize 3 as 0
  }
  if (ResultSize == 3) { ResultSize = 0; }
  uint32_t p = (InputHalfReg >> 1) & 1;
  Values[0] = (InputHalfReg & 1) ? Packers[p].MinExponent : Packers[p].MaxExponent;
  // So a 16-bit result is nonzero only for InputHalfReg 0, and a 32-bit one only for InputHalfReg 0 to 3.
} else switch (InputSource) {
case 0:
  for (unsigned i = 0; i < 4; ++i) {
    uint16_t hi = Packers[i].AccTileSize[CurrentThread];
    uint16_t lo = Packers[i].LastThread == CurrentThread ? Packers[i].LastTileSize : 0;
    Values[i] = (uint32_t(hi) << 16) + lo;
  }
  break;
case 1:
  for (unsigned i = 0; i < 4; ++i) {
    Values[i] = Packers[i].AllZeroFlags;
  }
  break;
case 2: case 3: case 4: case 5: {
  uint32_t i = InputSource - 2;
  uint1_t StateID = ThreadConfig[CurrentThread].CFG_STATE_ID_StateID;
  TileHeader* ValuesTH = (TileHeader*)&Values;
  ValuesTH->TileSize = (Packers[i].LastThread == CurrentThread ? Packers[i].LastTileSize : 0) + 1;
  ValuesTH->DataFormat = Packers[i].Config[StateID].Out_data_format;
  if (Config[StateID].THCON_SEC0_REG1_All_pack_disable_zero_compress_ovrd) {
    ValuesTH->DisableZeroCompression = Config[StateID].THCON_SEC0_REG1_All_pack_disable_zero_compress.Bit[i];
  } else {
    ValuesTH->DisableZeroCompression = Config[StateID].Packers[i].Disable_zero_compress;
  }
  ValuesTH->AllZeroFlags = Packers[i].AllZeroFlags;
  break;
}
case 6: case 7:
  // Here WhichPackers is used as an index.
  memcpy(&Values[0], &Packers[WhichPackers & 3].ExponentHistogram[(InputSource - 6) * 16], 16);
  // ExponentHistogram is an array of 32 bytes, where each byte is a saturating counter, serving as a histogram
  // of observed exponent values. For FP formats with 8 bits of exponent, the low five bits serve as a
  // histogram bin index, so this is only really useful for FP formats with 5 bits of exponent.
  break;
case 8:
  for (unsigned i = 0; i < 4; ++i) {
    Values[0].Bit[i] = Packers[i].AllZeroFlags.Bit[0];
    // Here WhichPackers is used as a mask.
    if (WhichPackers.Bit[i]) {
      Packers[i].ResetAccTileSize();
    }
  }
  break;
case 9:
  Values[0] = Packers[0].ExponentHistogramMaxExponent;
  break;
}

// Write between 16 and 128 bits to GPRs.
switch (ResultSize) {
case 0: // 16-bit (any half of any value written to any half of any GPR)
  ((uint16_t*)&GPRs[CurrentThread][0])[ResultHalfReg] = ((uint16_t*)&Values[0])[InputHalfReg];
  break;
case 1: // 32-bit (one value written to one GPR)
  GPRs[CurrentThread][ResultHalfReg >> 1] = Values[InputHalfReg >> 1];
  break;
case 2: // 128-bit (write values to four consecutive GPRs)
  memcpy(&GPRs[CurrentThread][(ResultHalfReg >> 1) & 0x3c], Values, 16);
  break;
case 3: { // 128-bit, but leaving reserved fields of tile header unchanged
  TileHeader* ResultTH = (TileHeader*)&GPRs[CurrentThread][(ResultHalfReg >> 1) & 0x3c];
  TileHeader* ValuesTH = (TileHeader*)&Values;
  ResultTH->TileSize = ValuesTH->TileSize;
  ResultTH->DataFormat = ValuesTH->DataFormat;
  ResultTH->DisableZeroCompression = ValuesTH->DisableZeroCompression;
  ResultTH->SpareBits = ValuesTH->SpareBits;
  ResultTH->AllZeroFlags = ValuesTH->AllZeroFlags;
  break;
}
}
```

On Quasar, the value read is `UnpredictableValue()` if a `PACR` on packer `p`, issued by any thread, may still be running: the thread must first wait for the packer with a [`STALLWAIT`](STALLWAIT.md) on condition C4 (packer 0) or C5 (packer 1) whose block mask covers `SETGPR`. It is also `UnpredictableValue()` after a configuration write that may have reset the statistics (see [below](#exponent-statistics-on-quasar)).

### Exponent statistics on Quasar

Each of Quasar's two [packers](Packers/README.md#quasar) keeps two statistics of the exponents of the datums it reads:

```c
uint8_t MaxExponent = 0;    // Packers[p].MaxExponent: the largest exponent read since the tile's reset
uint8_t MinExponent = 0xFF; // Packers[p].MinExponent: the smallest
```

A pack whose register format (`THCON_PACKER<p>_REG0_IN_DATA_FORMAT`, or `RV_PACR`'s) is FP32, FP16 or BF16 updates them with every datum of every register row it reads, after the exponent threshold, ReLU and edge mask: the datum's exponent field as an 8-bit biased exponent (an FP16 exponent `e` other than 0 counts as `e + 112`), except that a datum whose exponent field is 0 counts as 0, and an infinity or NaN (including the -∞ that edge masking writes) as `0xFF`, or as 0 when the pack's L1 format is an MX format. Packs with another register format leave them unchanged. The packer reads `Dst` or `SrcS` in groups of four rows, and every row of a group it reads counts, so a pack of fewer rows than its last group holds (a row form, or a tile or face of one or two rows) counts the other rows of that group too. Each statistic only ever grows (`MaxExponent`) or shrinks (`MinExponent`); in particular, `MinExponent` is 0 once any datum read was zero.

The configuration fields `FMT_CTRL_RESET_PACKER0_EXP_STATS` and `FMT_CTRL_RESET_PACKER1_EXP_STATS` were intended to reset these, but due to a hardware bug, a write to them does not reset anything (see [`BackendConfiguration`](BackendConfiguration.md#special-cases)), so software should treat the statistics as running since the tile's reset, and should not set them (a write that sets one is `NonContractualBehavior`).

## Performance

This section describes Wormhole and Blackhole.

This instruction executes in a single cycle, though if the Scalar Unit is busy with other instructions, it might have to wait at the Wait Gate until the Scalar Unit can accept it.
