# `MVMUL` (`Dst += SrcB @ SrcA` matrix multiply)

**Summary:** An aligned 8x16 matrix from [`SrcB`](SrcASrcB.md) is multiplied with an aligned 16x16 matrix from [`SrcA`](SrcASrcB.md), and the resultant 8x16 matrix added element-wise to an aligned 8x16 block of [`Dst`](Dst.md). The hardware multipliers consume at most 5 bits of `SrcA` magnitude/mantissa and at most 7 bits of `SrcB` magnitude/mantissa, so software may wish to execute up to four separate fidelity phases, subject to the precision of the input data and the desired output precision. To get the effect of `Dst = SrcB @ SrcA` (i.e. `=` rather than `+=`), [`ZEROACC`](ZEROACC.md) can be used prior to `MVMUL`, as `MVMUL` reads undefined rows as zero.

The supported data type combinations are:

|[`Dst` data type](Dst.md#data-types)|+=|[`SrcB` data type](SrcASrcB.md#data-types)|@|[`SrcA` data type](SrcASrcB.md#data-types)|
|---|---|---|---|---|
|8x16 matrix of either FP32 or BF16|+=|8x16 matrix of either TF32 or BF16|@|16x16 matrix of either TF32 (†) or BF16|
|8x16 matrix of either FP32 or FP16|+=|8x16 matrix of FP16|@|16x16 matrix of FP16 (†)|
|8x16 matrix of integer "32"|+=|8x16 matrix of integer "8"|@|16x16 matrix of integer "8" (‡)|

(†) For `SrcA`, the least significant bit of the FP16 or TF32 mantissa is ignored in multiplication operations.

(‡) For `SrcA`, the most significant two bits of the integer "8" magnitude are ignored in multiplication operations, leaving just the low eight bits of magnitude. The usable values are therefore -255 through +255.

There is also support for broadcasting a 1x16 row of `SrcB`, albeit in a slightly odd way: it'll be broadcasted up to a 7x16 matrix, and then half the rows set to zero, multiplied with a 16x16 matrix from `SrcA` as per usual, and added to a 7x16 matrix in `Dst`. Equivalently, this can be seen as starting with a 1x16 row, multiplying it with a 16x16 matrix, then doing the exotic broadcast and zeroing, then adding to `Dst`. If this mode is used, the data movement pattern is:

![](../../Diagrams/Out/CrossLane_MVMUL.svg)

The broadcast mode also has an unusual interaction with the `Dst` valid bits (see [`ZEROACC`](ZEROACC.md)): the set of rows whose valid bit is updated is _not_ the set of rows written. Hardware marks the whole upper half of the aligned 8x16 block of `Dst` as valid, plus the single row `DstRow`. The consequences are:
* `DstRow + 2` is written, but its valid bit is not updated, so it continues to read as zero if it was undefined beforehand.
* The two rows of the upper half which are _not_ written become defined, so they read back whatever they happened to contain beforehand, which is `UnpredictableValue()` if they have never been written.

Software which wants a single well-defined result row should therefore read it from `DstRow`, `DstRow + 4`, or `DstRow + 6`, and should not assume anything about the contents of the other rows of the block. Unlike the data path, this valid bit update is sensitive to bits 2 and 1 of `DstRow`, so a `DstRow` with either of those bits set is `UnsupportedFunctionality`.

**Backend execution unit:** [Matrix Unit (FPU)](MatrixUnit.md)

On Quasar, `MVMUL` has no `BroadcastSrcBRow` but can compute one row, or take `SrcA` rows from sparsity metadata; see [Quasar](#quasar). Quasar also has [`MVMULDI`](#mvmuldi), which is `MVMUL` with the `SrcA`, `SrcB` and `Dst` row offsets in the instruction.

## Syntax

```c
TT_MVMUL(((/* bool */ FlipSrcB) << 1) +
           /* bool */ FlipSrcA,
           /* bool */ BroadcastSrcBRow,
           /* u2 */ AddrMod,
           /* u10 */ DstRow)
```

On Quasar, the syntax is instead:

```c
TT_MVMUL(((/* bool */ FlipSrcB) << 1) +
           /* bool */ FlipSrcA,
           /* u3 */ Mode,
           /* u3 */ AddrMod,
           /* u11 */ DstRow)
```

## Encoding

![](../../Diagrams/Out/Bits32_MVMUL.svg)

On Blackhole, `AddrMod` is a `u3` rather than a `u2`, giving this encoding:

![](../../Diagrams/Out/Bits32_MVMUL_BH.svg)

On Quasar, `DstRow` is bits 10 through 0, `AddrMod` bits 16 through 14, `Mode` bits 21 through 19, `FlipSrcA` bit 22 and `FlipSrcB` bit 23. `Mode` 0 computes eight rows, 1 and 3 one row (`OneRow`), and 2 is sparse (`Sparse`); its bit 2, bits 18 and 17 and bit 11 are read by nothing, and setting any of them is `NonContractualBehavior`. Bits 13 and 12 are reserved; setting either is `UnsupportedFunctionality`.

## Functional model

This instruction will, if necessary, spend time waiting at the Wait Gate before being dispatched to the Matrix Unit (FPU):

```c
while (SrcA[MatrixUnit.SrcABank].AllowedClient != MatrixUnit
    || SrcB[MatrixUnit.SrcBBank].AllowedClient != MatrixUnit) {
  wait;
}
```

On Quasar, it also waits for the data-valid condition of the `Dst` bank it writes, as the Matrix Unit's [`Dst`](Dst.md) client: `DstWait(Bank, ConfigState.MATH_DEST_DVALID_CTRL_wait_mask, ConfigState.MATH_DEST_DVALID_CTRL_wait_polarity)`, with `Bank` and `ConfigState` as in its [Quasar model](#quasar). In sparse mode (`Sparse`) it also waits for the sparsity metadata of its `SrcB` bank, until `SrcB[MatrixUnit.SrcBBank].MetadataValid` (see [`SrcA` and `SrcB`](SrcASrcB.md)). As the first Matrix Unit instruction to read its `SrcB` bank after an unpack gives the bank over, it can read some of that unpack's datums with their old exponents; see the [hardware bug](SrcASrcB.md#hardware-bug-the-first-srcb-read-after-an-unpack-on-quasar).

Once dispatched to the Matrix Unit (FPU):
```c
if (TTArchitecture == Quasar) {
  QuasarMatrixMultiply(FlipSrcA, FlipSrcB, Mode & 1, (Mode & 3) == 2, AddrMod, DstRow, 0, 0, false);
  return;
}
uint1_t StateID = ThreadConfig[CurrentThread].CFG_STATE_ID_StateID;
auto& ConfigState = Config[StateID];

// Determine the data formats.
uint4_t SrcAStyle;
bool UseDst32b;
uint4_t SrcAFmt = ConfigState.ALU_FORMAT_SPEC_REG_SrcA_override ? ConfigState.ALU_FORMAT_SPEC_REG_SrcA_val : ConfigState.ALU_FORMAT_SPEC_REG0_SrcA;
uint4_t SrcBFmt = ConfigState.ALU_FORMAT_SPEC_REG_SrcB_override ? ConfigState.ALU_FORMAT_SPEC_REG_SrcB_val : ConfigState.ALU_FORMAT_SPEC_REG1_SrcB; // Read only by TruncateSrc, which only Wormhole applies
if ((TTArchitecture == Blackhole) && !ThreadConfig[CurrentThread].DISABLE_IMPLIED_SRCA_FMT_Base) {
  SrcAFmt = ImpliedSrcAFmt[MatrixUnit.SrcABank];
}
bool Fp32Enabled = ConfigState.ALU_ACC_CTRL_Fp32_enabled;
bool INT8MathEnabled = ConfigState.ALU_ACC_CTRL_INT8_math_enabled;
if (ThreadConfig[CurrentThread].FP16A_FORCE_Enable) {
  NonContractualBehavior(); // No known usage
  // The instruction runs as if SrcAFmt and SrcBFmt were FP16 and neither Fp32_enabled nor INT8_math_enabled were set.
  SrcAFmt = FP16;
  SrcBFmt = FP16;
  Fp32Enabled = false;
  INT8MathEnabled = false;
}
if (INT8MathEnabled) {
  SrcAStyle = INT8;
  UseDst32b = true;
} else {
  if (SrcAFmt in {FP32, BF16, BFP8, BFP4, BFP2, INT32, INT16}) {
    SrcAStyle = BF16;
  } else if (SrcAFmt in {FP16, FP8, BFP8a, BFP4a, BFP2a, INT8}) {
    SrcAStyle = FP16;
  } else if (SrcAFmt == TF32) {
    SrcAStyle = TF32;
  } else {
    UnsupportedFunctionality(); // SrcAFmt is not a data format
  }
  UseDst32b = Fp32Enabled;
}
bool FlushDenormals = !ConfigState.ALU_ACC_CTRL_Zero_Flag_disabled_src;
if (!FlushDenormals) {
  NonContractualBehavior(); // Asymmetric "keep SrcB denormals" mode, which cannot represent 0.0
  // No SrcB datum is then zero: one whose exponent field is 0 takes part as a nonzero datum (see
  // MatrixUnitArithmetic.md). SrcA datums whose exponent field is 0 are still zero.
}

// Determine the row range.
uint32_t NumRows = BroadcastSrcBRow ? 7 : 8;
uint6_t SrcARow = RWCs[CurrentThread].SrcA & 0x30;
uint6_t SrcBRow = RWCs[CurrentThread].SrcB & (BroadcastSrcBRow ? 0x3f : 0x38);
DstRow += ThreadConfig[CurrentThread].DEST_TARGET_REG_CFG_MATH_Offset;
DstRow += RWCs[CurrentThread].Dst + ConfigState.DEST_REGW_BASE_Base;
if (BroadcastSrcBRow && (DstRow & 6)) {
  // The data path masks bits 2 and 1 of DstRow away, but the DstRowValid update below does not:
  // it instead marks row (DstRow & 0x3f8) + (DstRow & 3) as valid, or, if bit 2 of DstRow is set,
  // marks no row of the lower half of the block as valid at all.
  UnsupportedFunctionality();
}
bool DstRowBit2 = DstRow & 4; // Before DstRow is aligned down
DstRow &= (0x400 - NumRows);

// Determine the fidelity phase.
uint2_t FidelityPhase = RWCs[CurrentThread].FidelityPhase;
FidelityPhase += ThreadConfig[CurrentThread].FIDELITY_BASE_Phase;
FidelityPhase &= 3;

// Extract the input matrices and compute their matrix product.
union {int32_t i; float f;} SrcBMatrix[NumRows][16], SrcAMatrix[16][16], Multiplied[NumRows][16];

for (unsigned i = 0; i < NumRows; ++i) {
  for (unsigned j = 0; j < 16; ++j) {
    uint19_t SrcBVal = TruncateSrc(SrcB[MatrixUnit.SrcBBank][SrcBRow + (BroadcastSrcBRow ? 0 : i)][j], SrcBFmt);
    switch (SrcAStyle) {
    case INT8: SrcBMatrix[i][j].i = ReadSrcInt8(SrcBVal & (FidelityPhase & 2 ? 0x40fff : 0x7f0ff), FlushDenormals); break;
    case BF16: SrcBMatrix[i][j].f = SrcBFidelityBits(SrcDecodeBF16(SrcBVal), FidelityPhase); break;
    case FP16: SrcBMatrix[i][j].f = SrcBFidelityBits(SrcDecodeFP16(SrcBVal), FidelityPhase); break;
    case TF32: SrcBMatrix[i][j].f = SrcBFidelityBits(SrcDecodeTF32(SrcBVal), FidelityPhase); break;
    }
  }
}

for (unsigned i = 0; i < 16; ++i) {
  for (unsigned j = 0; j < 16; ++j) {
    uint19_t SrcAVal = TruncateSrc(SrcA[MatrixUnit.SrcABank][SrcARow + i][j], SrcAFmt);
    switch (SrcAStyle) {
    case INT8: SrcAMatrix[i][j].i = ReadSrcInt8(SrcAVal & (FidelityPhase & 1 ? 0x41fff : 0x4e0ff), true); break;
    case BF16: SrcAMatrix[i][j].f = SrcAFidelityBits(SrcDecodeBF16(SrcAVal), FidelityPhase); break;
    case FP16: SrcAMatrix[i][j].f = SrcAFidelityBits(SrcDecodeFP16(SrcAVal), FidelityPhase); break;
    case TF32: SrcAMatrix[i][j].f = SrcAFidelityBits(SrcDecodeTF32(SrcAVal), FidelityPhase); break;
    }
  }
}

for (unsigned i = 0; i < NumRows; ++i) {
  for (unsigned j = 0; j < 16; ++j) {
    if (SrcAStyle == INT8) {
      int32_t x = 0;
      for (unsigned k = 0; k < 16; ++k) {
        x += SrcBMatrix[i][k].i * SrcAMatrix[k][j].i;
      }
      Multiplied[i][j].i = x;
    } else {
      float x = 0;
      for (unsigned k = 0; k < 16; ++k) {
        x += SrcBMatrix[i][k].f * SrcAMatrix[k][j].f;
      }
      Multiplied[i][j].f = x;
    }
  }
}

// Add the matrix product to Dst. Note that, unusually, these writes do not themselves update
// DstRowValid; that is done as a separate step below.
for (unsigned i = 0; i < NumRows; i += BroadcastSrcBRow ? 2 : 1) {
  for (unsigned j = 0; j < 16; ++j) {
    if (SrcAStyle == INT8) {
      int32_t x = Multiplied[i][j].i;
      x = SaturateAddInt32(x, DstDecodeInt32(Dst32b[DstRow + i][j]));
      Dst32b[DstRow + i][j] = DstEncodeInt32(x);
    } else {
      float x = Multiplied[i][j].f;
      if (UseDst32b) {
        // Dst is FP32, regardless of SrcAStyle.
        x += ReadDstFP32(Dst32b[DstRow + i][j]);
        Dst32b[DstRow + i][j] = WriteDstFP32(x);
      } else if (SrcAStyle == FP16) {
        // Dst is FP16, just like SrcAStyle.
        x += ReadDstFP16(Dst16b[DstRow + i][j]);
        Dst16b[DstRow + i][j] = WriteDstFP16(x);
      } else {
        // Dst is BF16 (SrcAStyle is either BF16 or TF32).
        x += ReadDstBF16(Dst16b[DstRow + i][j]);
        Dst16b[DstRow + i][j] = WriteDstBF16(x);
      }
    }
  }
}

// Mark rows of Dst as valid. Without BroadcastSrcBRow, this is the set of rows written above,
// less rows 0 through 3 if bit 2 of DstRow was set (see below). With BroadcastSrcBRow, it is instead the whole upper half of the aligned 8x16 block of
// Dst, plus the single row DstRow, which is neither a subset nor a superset of the rows written
// above.
if (BroadcastSrcBRow) {
  for (unsigned i = 0; i < 8; ++i) {
    uint10_t Row = (DstRow & 0x3f8) + i;
    if (i >= 4 || Row == DstRow) {
      DstRowValid[UseDst32b ? Adj32NoSwizzle(Row) : Adj16(Row)] = true;
    }
  }
} else {
  for (unsigned i = DstRowBit2 ? 4 : 0; i < NumRows; ++i) {
    DstRowValid[UseDst32b ? Adj32NoSwizzle(DstRow + i) : Adj16(DstRow + i)] = true;
  }
}

// Possibly flip source banks.
if (FlipSrcA) {
  if (!ThreadConfig[CurrentThread].CLR_DVALID_SrcA_Disable) {
    SrcA[MatrixUnit.SrcABank].AllowedClient = SrcClient::Unpackers;
  }
  MatrixUnit.SrcABank ^= 1;
}
if (FlipSrcB) {
  if (!ThreadConfig[CurrentThread].CLR_DVALID_SrcB_Disable) {
    SrcB[MatrixUnit.SrcBBank].AllowedClient = SrcClient::Unpackers;
  }
  MatrixUnit.SrcBBank ^= 1;
}

// Advance the RWCs.
ApplyAddrMod(AddrMod);
```

For floating-point computation, the functional model should be taken as a rough guide rather than an exact description: operations might be performed in a different order to that shown, various operations might be fused together, and precision could be either lower or higher than what is shown. Denormals will be flushed to zero, and handling of NaN/infinity does _not_ conform to IEEE754. The exact arithmetic is given in [Matrix Unit floating-point arithmetic](MatrixUnitArithmetic.md).

If bit 2 of `DstRow` is set before it is aligned down to a multiple of 8 (and `BroadcastSrcBRow` is not used), rows 0 through 3 of the aligned 8x16 block of `Dst` are read as whatever they contain even when `DstRowValid` marks them as undefined (rather than as zero). This, and the model's leaving their `DstRowValid` bits as they were, is `NonContractualBehavior`: software should keep bit 2 of `DstRow` clear.

## MVMULDI

`MVMULDI` is `MVMUL` with the instruction's own row offsets: `SrcAAddr`, `SrcBAddr` and `DstRow` are each in units of four rows, and are added to the `SrcA`, `SrcB` and `Dst` rows that `MVMUL` would use (where `MVMUL` adds only its `DstRow`). `Mode` is `MVMUL`'s Quasar `Mode`: 0 computes eight rows, 1 and 3 one row, and 2 is sparse. Wormhole and Blackhole do not have this instruction.

### Syntax

```c
TT_MVMULDI(((/* bool */ FlipSrcB) << 1) +
             /* bool */ FlipSrcA,
             /* u3 */ Mode,
             /* u4 */ SrcBAddr,
             /* u4 */ SrcAAddr,
             /* u3 */ AddrMod,
             /* u8 */ DstRow)
```

### Encoding

![](../../Diagrams/Out/Bits32_MVMULDI.svg)

Setting bit 2 of `Mode` is `UnsupportedFunctionality`.

### Functional model

`MVMULDI` waits at the Wait Gate as `MVMUL` does, and once dispatched to the Matrix Unit (FPU) runs `MVMUL`'s Quasar model with its offsets:

```c
void ExecuteMVMULDI(bool FlipSrcA, bool FlipSrcB, uint3_t Mode, uint4_t SrcBAddr, uint4_t SrcAAddr, uint3_t AddrMod,
                    uint8_t DstRow) {
  if (Mode & 4) {
    UnsupportedFunctionality();
  }
  QuasarMatrixMultiply(FlipSrcA, FlipSrcB, Mode & 1, (Mode & 3) == 2, AddrMod, DstRow * 4, SrcAAddr * 4, SrcBAddr * 4,
                       ((SrcAAddr >> 1) & 3) == 1);
}
```

Each offset is added before the row is aligned, as `MVMUL`'s `DstRow` is: the eight-row forms use aligned 8-row blocks of `SrcB` and `Dst`, and every form reads `SrcA` in aligned 16-row blocks, so the low bits of the sums are dropped there; `Mode` 1 or 3 uses the `SrcB` row and the `Dst` row as they are.

When `SrcAAddr` is 2, 3, 10 or 11, the eight-row forms read `SrcB` with the two 4-row halves of its aligned 8-row block swapped whenever the `Dst` row is even and bit 2 of it differs from bit 2 of the `SrcB` row: output row `i` of the block takes row `i ^ 4` of `SrcB`'s block (`SwapSrcBHalves` in `QuasarMatrixMultiply`). This is a hardware erratum, and relying on it is `NonContractualBehavior`: software that wants the plain product keeps the `SrcB` and `Dst` rows in the same 4-row half, or avoids those `SrcAAddr` values.

## Quasar

On Quasar, `MVMUL` and [`GAPOOL`](GAPOOL.md) share one model, `QuasarMatrixMultiply`, which each instruction's functional model calls. Output `(i, j)` of an aligned 8x16 block of `Dst` is its old value plus the sum over `k` of datum `k` of row `i` of an aligned 8x16 block of `SrcB` times datum `j` of row `k` of an aligned 16x16 block of `SrcA`, computed with the Matrix Unit's exact arithmetic ([`QuasarMatrixDatum`](MatrixUnitArithmetic.md#quasar)): lane r0 takes products 0 through 7 and lane r1 products 8 through 15. `Mode` 1 or 3 (`OneRow`) computes the row `DstRow` addresses and its pair row (`DstRow ^ 1`), both from the one `SrcB` row the instruction addresses, unaligned; the pair row keeps its valid bit. `Mode` 2 (`Sparse`) takes each product's 16-row block of `SrcA` from `SrcB`'s sparsity metadata instead. With MXFP4_2x formats, each `Src` cell holds two halves: lane r0 multiplies the lower halves of all 16 pairs and lane r1 the upper halves, each lane also summing eight more pairs of halves.

```c
// One MXFP4_2x half of a Src cell as a lane takes it: sign, mantissa bit, exponent, and its zero flags
// on the exponent side and the mantissa side (see QuasarPair).
struct QuasarFp4Half {
  uint1_t Sign, Man;
  uint8_t Exp;
  bool ExpZero, ManZero;
};

// Half Upper of a SrcA cell x (its flags Zero and UpperZero) in a bank that is Packed or not: from a
// packed bank, the half with its own flag; from a bank of whole datums, the lower half is the datum's
// sign, mantissa bit 0 and exponent with the datum's flag, and the upper half is 0, unflagged.
QuasarFp4Half QuasarSrcAHalf(uint20_t x, bool Zero, bool UpperZero, bool Packed, bool Upper, bool FlushSrc) {
  QuasarFp4Half h = {0, 0, 0, false, false};
  if (Packed) {
    uint10_t v = Upper ? x >> 10 : x & 0x3ff;
    bool z = FlushSrc && (Upper ? UpperZero : Zero);
    h = {v >> 9, (v >> 8) & 1, v & 0xff, z, z};
  } else if (!Upper) {
    bool z = FlushSrc && Zero;
    h = {(x >> 18) & 1, (x >> 8) & 1, x & 0xff, z, z};
  }
  return h;
}

// Half Upper of a cell x of a packed SrcB bank (its flags Zero and UpperZero): a flagged half reads as
// nothing.
QuasarFp4Half QuasarSrcBHalf(uint20_t x, bool Zero, bool UpperZero, bool Upper, bool FlushSrc) {
  uint10_t v = Upper ? x >> 10 : x & 0x3ff;
  bool z = Upper ? UpperZero : Zero;
  if (z && !FlushSrc) {
    UndefinedBehavior(); // The lanes get bits an earlier SrcB read left
  }
  QuasarFp4Half h = {v >> 9, (v >> 8) & 1, v & 0xff, false, false};
  if (z) {
    h = {0, 0, 0, true, true};
  }
  return h;
}

void QuasarMatrixMultiply(bool FlipSrcA, bool FlipSrcB, bool OneRow, bool Sparse, uint3_t AddrMod, uint11_t DstRow,
                          uint7_t SrcAOffset, uint7_t SrcBOffset, bool SwapSrcBHalves) {
  if (TTArchitecture != Quasar) {
    return; // Wormhole and Blackhole: the functional model above
  }
  // Quasar has a single configuration state.
  auto& ConfigState = Config[0];

  // Determine the data formats.
  uint8_t SrcAFmt = ConfigState.ALU_FORMAT_SPEC_REG_SrcA_override ? ConfigState.ALU_FORMAT_SPEC_REG_SrcA_val : ConfigState.ALU_FORMAT_SPEC_REG0_SrcA;
  if (!ThreadConfig[CurrentThread].DISABLE_IMPLIED_SRCA_FMT_Base) {
    SrcAFmt = ImpliedSrcAFmt[MatrixUnit.SrcABank];
  }
  uint8_t SrcBFmt = ConfigState.ALU_FORMAT_SPEC_REG_SrcB_override ? ConfigState.ALU_FORMAT_SPEC_REG_SrcB_val : ConfigState.ALU_FORMAT_SPEC_REG1_SrcB;
  if (!ThreadConfig[CurrentThread].DISABLE_IMPLIED_SRCB_FMT_Base) {
    SrcBFmt = ImpliedSrcBFmt[MatrixUnit.SrcBBank];
  }
  bool Fp32Enabled = ConfigState.ALU_ACC_CTRL_Fp32_enabled;
  bool INT8MathEnabled = ConfigState.ALU_ACC_CTRL_INT8_math_enabled;
  bool FlushSrc = !ConfigState.ALU_ACC_CTRL_Zero_Flag_disabled_src;
  bool Mx = SrcAFmt in {MXFP4_2x_A, MXFP4_2x_B};
  uint2_t FidelityPhase = RWCs[CurrentThread].FidelityPhase + ThreadConfig[CurrentThread].FIDELITY_BASE_Phase;
  if (ThreadConfig[CurrentThread].FP16A_FORCE_Enable) {
    UnsupportedFunctionality();
  }
  if (ConfigState.ALU_ROUNDING_MODE_Fpu_srnd_en) {
    NonContractualBehavior(); // Stochastic rounding
  }
  if (SrcAFmt in {6, 7, 12, 13} || SrcBFmt in {6, 7, 12, 13}) {
    UndefinedBehavior(); // Not a Quasar format
  }
  if (!(SrcAFmt in {FP16, BF16, TF32, INT8, UINT8, FP32, MXFP4_2x_A, MXFP4_2x_B})
   || Mx != (SrcBFmt in {MXFP4_2x_A, MXFP4_2x_B})
   || (Mx && !SrcB[MatrixUnit.SrcBBank].Packed)
   || (INT8MathEnabled && (SrcAFmt == FP32 || SrcBFmt == FP32 || Mx))
   || (INT8MathEnabled && SrcA[MatrixUnit.SrcABank].Packed)
   || ConfigState.SRC_ACCESS_CFG_math_view_srca_as_one_bank
   || ConfigState.SRC_ACCESS_CFG_math_view_srcb_as_one_bank
   || (DstRow >> 10)) {
    UnsupportedFunctionality();
  }
  if (!Mx && SrcB[MatrixUnit.SrcBBank].Packed) {
    UndefinedBehavior(); // Reading whole datums from a bank of packed MXFP4_2x data
  }
  if (FlipSrcB && !SrcB[MatrixUnit.SrcBBank].Packed && SrcB[MatrixUnit.SrcBBank ^ 1].Packed) {
    UndefinedBehavior(); // Erratum TEN-4332: SrcB's signs and upper mantissas read wrong
  }
  if (SrcAFmt == FP32 || SrcBFmt == FP32) {
    // FP32 datums are taken as they are, with 8-bit exponents; an FP32 SrcA has the bias of 5-bit ones.
    NonContractualBehavior();
  }
  if (INT8MathEnabled != (SrcAFmt in {INT8, UINT8}) || INT8MathEnabled != (SrcBFmt in {INT8, UINT8})) {
    NonContractualBehavior(); // The datums are taken as they are, by INT8_math_enabled
  }
  if (INT8MathEnabled && FidelityPhase != 0) {
    NonContractualBehavior(); // Computes what phase 0 does
    FidelityPhase = 0;
  }
  bool Exp8 = SrcAFmt in {BF16, TF32, MXFP4_2x_B};
  QuasarLaneControl c = {true, false, Exp8, Fp32Enabled, INT8MathEnabled, Mx, FidelityPhase, false,
                         ConfigState.ALU_ROUNDING_MODE_Fpu_srnd_en};
  // Dst: 32-bit rows with Fp32_enabled or INT8_math_enabled, else 16-bit cells whose three shared bits
  // hold the exponent's top three bits (DstExp8), the mantissa's low three (DstMan10), or the OR of both.
  bool UseDst32b = Fp32Enabled || INT8MathEnabled;
  bool DstExp8 = !(SrcAFmt in {FP16, MXFP4_2x_A});
  bool DstMan10 = SrcAFmt in {FP16, TF32, INT8, UINT8, MXFP4_2x_A};

  // Determine the rows.
  if (ThreadConfig[CurrentThread].DEST_TARGET_REG_CFG_MATH_Offset >= 1024) {
    NonContractualBehavior(); // Past the end of Dst: the offset wraps
  }
  uint10_t Row = (DstRow & 0x3ff) + ThreadConfig[CurrentThread].DEST_TARGET_REG_CFG_MATH_Offset;
  Row += RWCs[CurrentThread].Dst + ConfigState.DEST_REGW_BASE_Base;
  Row ^= UseDst32b ? (DstClients[1].Bank << 8) : (DstClients[1].Bank << 9);
  if (UseDst32b && Row >= 512) {
    UndefinedBehavior(); // Not a Dst32b row
  }
  uint1_t Bank = UseDst32b ? (Row >> 8) & 1 : Row >> 9;
  uint6_t SrcARow = (SrcAOffset + RWCs[CurrentThread].SrcA) & 0x30;
  uint6_t SrcBRow = (SrcBOffset + RWCs[CurrentThread].SrcB) & 0x3f;
  // With SwapSrcBHalves, an even Dst row whose bit 2 differs from SrcBRow's reads SrcB's 4-row halves swapped.
  bool SwapHalves = SwapSrcBHalves && !(Row & 1) && ((SrcBRow ^ Row) & 4);
  if (SwapHalves && !OneRow) {
    NonContractualBehavior(); // A hardware erratum (see above)
  }

  // Compute each datum from its old value: a Dst row that DstRowValid marks undefined reads as zero
  // unless Zero_Flag_disabled_dst is set. Each row is read whole before any of it is written.
  for (unsigned i = 0; i < 8; ++i) {
    uint10_t R = (Row & 0x3f8) + i;
    if (!OneRow || (R >> 1) == (Row >> 1)) {
      uint6_t BRow = OneRow ? SrcBRow : (SrcBRow & 0x38) + (SwapHalves ? i ^ 4 : i);
      for (unsigned j = 0; j < 16; ++j) {
        QuasarPair p[16];
        QuasarFp4Pair q[16];
        for (unsigned k = 0; k < 16; ++k) {
          p[k] = {0, 0, 0, 0, 0, 0, 0, 0, true, true, true, true};
          q[k] = {0, 0, 0, 0, 0, 0, true, true, true, true};
        }
        for (unsigned k = 0; k < 16; ++k) {
          // Product k reads row k of a 16-row block of SrcA: SrcARow's, or in sparse mode a 2-bit field of
          // SrcB's sparsity metadata (product 0 in the low bits of byte 4 times row i of SrcB's aligned
          // 8-row block).
          uint6_t ARow = SrcARow + k;
          if (Sparse) {
            uint8_t m = 4 * ((SrcBRow & 0x38) + i) + (k >> 2);
            uint8_t x = SrcB[MatrixUnit.SrcBBank].Metadata[m];
            if (!SrcB[MatrixUnit.SrcBBank].MetadataWritten[m]) {
              x = UnpredictableValue(); // The store has no reset
            }
            ARow = ((x >> (2 * (k & 3))) & 3) * 16 + k;
          }
          if (!Mx) {
            uint20_t A = SrcA[MatrixUnit.SrcABank][ARow][j];
            bool AZero = FlushSrc && SrcA[MatrixUnit.SrcABank].ZeroFlag[ARow][j];
            if (SrcA[MatrixUnit.SrcABank].Packed) {
              // The lower half as a datum: its sign, its mantissa bit as mantissa bit 0, its exponent.
              A = (((A >> 9) & 1) << 18) | (((A >> 8) & 1) << 8) | (A & 0xff);
            }
            uint20_t B = SrcB[MatrixUnit.SrcBBank][BRow][k];
            bool BZero = SrcB[MatrixUnit.SrcBBank].ZeroFlag[BRow][k];
            if (BZero && !FlushSrc) {
              UndefinedBehavior(); // The lanes get bits an earlier SrcB read left
            }
            p[k] = QuasarPairOf(c, A, AZero, B, BZero);
          } else {
            uint20_t A = SrcA[MatrixUnit.SrcABank][ARow][j];
            bool AZ = SrcA[MatrixUnit.SrcABank].ZeroFlag[ARow][j];
            bool AUZ = SrcA[MatrixUnit.SrcABank].UpperZeroFlag[ARow][j];
            bool APacked = SrcA[MatrixUnit.SrcABank].Packed;
            uint20_t B = SrcB[MatrixUnit.SrcBBank][BRow][k];
            bool BZ = SrcB[MatrixUnit.SrcBBank].ZeroFlag[BRow][k];
            bool BUZ = SrcB[MatrixUnit.SrcBBank].UpperZeroFlag[BRow][k];
            QuasarFp4Half AL = QuasarSrcAHalf(A, AZ, AUZ, APacked, false, FlushSrc);
            QuasarFp4Half AU = QuasarSrcAHalf(A, AZ, AUZ, APacked, true, FlushSrc);
            QuasarFp4Half BL = QuasarSrcBHalf(B, BZ, BUZ, false, FlushSrc);
            QuasarFp4Half BU = QuasarSrcBHalf(B, BZ, BUZ, true, FlushSrc);
            if (!Exp8 && (AL.Exp >= 32 || AU.Exp >= 32 || BL.Exp >= 32 || BU.Exp >= 32)) {
              NonContractualBehavior(); // An MXFP4_2x_A half above the 5-bit exponent range goes in whole
            }
            // Halves of products 0 to 7 go to the multipliers (lower to lane r0, upper to r1), those of
            // products 8 to 15 to the pairs of halves (lower to r0, upper to r1).
            QuasarPair PL = {AL.Exp, BL.Exp, 0x80 | (AL.Man << 6), 0x80 | (BL.Man << 6), 0, 0, AL.Sign, BL.Sign, AL.ManZero, BL.ManZero, AL.ExpZero, BL.ExpZero};
            QuasarPair PU = {AU.Exp, BU.Exp, 0x80 | (AU.Man << 6), 0x80 | (BU.Man << 6), 0, 0, AU.Sign, BU.Sign, AU.ManZero, BU.ManZero, AU.ExpZero, BU.ExpZero};
            QuasarFp4Pair QL = {AL.Exp, BL.Exp, AL.Man, BL.Man, AL.Sign, BL.Sign, AL.ManZero, BL.ManZero, AL.ExpZero, BL.ExpZero};
            QuasarFp4Pair QU = {AU.Exp, BU.Exp, AU.Man, BU.Man, AU.Sign, BU.Sign, AU.ManZero, BU.ManZero, AU.ExpZero, BU.ExpZero};
            if (k < 8) {
              p[k] = PL;
              p[8 + k] = PU;
            } else {
              q[k - 8] = QL;
              q[k] = QU;
            }
          }
        }
        uint10_t HiRow = UseDst32b ? Adj32(R) : R;
        uint16_t Hi = DstBits[HiRow][j];
        uint16_t Lo = UseDst32b ? DstBits[Adj32Low(R)][j] : 0;
        if (!DstRowValid[HiRow] && !ConfigState.ALU_ACC_CTRL_Zero_Flag_disabled_dst) {
          Hi = 0;
          Lo = 0;
        }
        QuasarDst d;
        d.Sign = Hi >> 15;
        d.Exp = UseDst32b ? Hi & 0xff : (DstExp8 ? Hi & 0xe0 : 0) | (Hi & 0x1f);
        d.Man = (((Hi >> 8) & 0x7f) << 3) | (UseDst32b ? Lo >> 13 : DstMan10 ? (Hi >> 5) & 7 : 0);
        d.Lo = Lo & 0x1fff;
        uint32_t v = QuasarMatrixDatum(c, p, q, d);
        if (UseDst32b) {
          DstBits[HiRow][j] = ((v >> 31) << 15) | (((v >> 16) & 0x7f) << 8) | ((v >> 23) & 0xff);
          DstBits[Adj32Low(R)][j] = v & 0xffff;
        } else {
          uint3_t Shared = (DstExp8 ? (v >> 28) & 7 : 0) | (DstMan10 ? (v >> 13) & 7 : 0);
          DstBits[HiRow][j] = ((v >> 31) << 15) | (((v >> 16) & 0x7f) << 8) | (Shared << 5) | ((v >> 23) & 0x1f);
        }
      }
    }
  }

  // Mark the rows written as valid; with OneRow, the pair row keeps its valid bit.
  for (unsigned i = 0; i < 8; ++i) {
    uint10_t R = (Row & 0x3f8) + i;
    if (!OneRow || R == Row) {
      DstRowValid[UseDst32b ? Adj32(R) : R] = true;
    }
  }
  if (!OneRow || (Row & 6) == 0) {
    MatrixUnit.Fp32LowBits = Fp32Enabled;
  }

  // Record the format the bank now holds: with INT8_math_enabled INT32 for INT8 and UINT8, none (0xff)
  // for the rest; with Fp32_enabled FP32, none for INT8 and UINT8; else FP16 or BF16 for those and their MXFP4_2x formats, none (0xff) for the rest.
  DstBanks[Bank].FormatRecord = INT8MathEnabled ? (SrcAFmt in {INT8, UINT8} ? INT32 : 0xff) : Fp32Enabled ? (SrcAFmt in {INT8, UINT8} ? 0xff : FP32) : (SrcAFmt in {FP16, MXFP4_2x_A}) ? FP16 : (SrcAFmt in {BF16, MXFP4_2x_B}) ? BF16 : 0xff;

  // Possibly flip source banks; giving SrcB back also drops its sparsity metadata.
  if (FlipSrcA) {
    if (!ThreadConfig[CurrentThread].CLR_DVALID_SrcA_Disable) {
      SrcA[MatrixUnit.SrcABank].AllowedClient = SrcClient::Unpackers;
    }
    MatrixUnit.SrcABank ^= 1;
  }
  if (FlipSrcB) {
    if (!ThreadConfig[CurrentThread].CLR_DVALID_SrcB_Disable) {
      SrcB[MatrixUnit.SrcBBank].AllowedClient = SrcClient::Unpackers;
      SrcB[MatrixUnit.SrcBBank].MetadataValid = false;
    }
    MatrixUnit.SrcBBank ^= 1;
  }

  // Advance the RWCs.
  ApplyAddrMod(AddrMod);
}
```
