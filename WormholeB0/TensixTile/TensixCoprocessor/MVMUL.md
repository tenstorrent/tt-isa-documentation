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

![](../../../Diagrams/Out/CrossLane_MVMUL.svg)

The broadcast mode also has an unusual interaction with the `Dst` valid bits (see [`ZEROACC`](ZEROACC.md)): the set of rows whose valid bit is updated is _not_ the set of rows written. Hardware marks the whole upper half of the aligned 8x16 block of `Dst` as valid, plus the single row `DstRow`. The consequences are:
* `DstRow + 2` is written, but its valid bit is not updated, so it continues to read as zero if it was undefined beforehand.
* The two rows of the upper half which are _not_ written become defined, so they read back whatever they happened to contain beforehand, which is `UnpredictableValue()` if they have never been written.

Software which wants a single well-defined result row should therefore read it from `DstRow`, `DstRow + 4`, or `DstRow + 6`, and should not assume anything about the contents of the other rows of the block. Unlike the data path, this valid bit update is sensitive to bits 2 and 1 of `DstRow`, so a `DstRow` with either of those bits set is `UnsupportedFunctionality`.

**Backend execution unit:** [Matrix Unit (FPU)](MatrixUnit.md)

## Syntax

```c
TT_MVMUL(((/* bool */ FlipSrcB) << 1) +
           /* bool */ FlipSrcA,
           /* bool */ BroadcastSrcBRow,
           /* u2 */ AddrMod,
           /* u10 */ DstRow)
```

## Encoding

![](../../../Diagrams/Out/Bits32_MVMUL.svg)

On Blackhole, `AddrMod` is a `u3` rather than a `u2`, giving this encoding:

![](../../../Diagrams/Out/Bits32_MVMUL_BH.svg)

## Functional model

This instruction will, if necessary, spend time waiting at the Wait Gate before being dispatched to the Matrix Unit (FPU):

```c
while (SrcA[MatrixUnit.SrcABank].AllowedClient != MatrixUnit
    || SrcB[MatrixUnit.SrcBBank].AllowedClient != MatrixUnit) {
  wait;
}
```

Once dispatched to the Matrix Unit (FPU):
```c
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
  UnsupportedFunctionality(); // No known usage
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
  UnsupportedFunctionality(); // Asymmetric "keep SrcB denormals" mode that cannot represent 0.0 should not be used
  // No SrcB datum is then zero: one whose exponent field is 0 takes part as a nonzero datum (see
  // MatrixUnitArithmetic.md). SrcA datums whose exponent field is 0 are still zero.
}

// Determine the row range.
unsigned NumRows = BroadcastSrcBRow ? 7 : 8;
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
      DstRowValid[UseDst32b ? Adj32(Row) : Row] = true;
    }
  }
} else {
  for (unsigned i = DstRowBit2 ? 4 : 0; i < NumRows; ++i) {
    DstRowValid[UseDst32b ? Adj32(DstRow + i) : DstRow + i] = true;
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

On Blackhole, `DstRowValid` is indexed as described in [`Dst.md` in the Blackhole tree](../../../BlackholeA0/TensixTile/TensixCoprocessor/Dst.md): the valid bit of `Row` is `DstRowValid[UseDst32b ? Adj32NoSwizzle(Row) : Adj16(Row)]`. This differs from the indices in the functional model only when `DEST_ACCESS_CFG_remap_addrs` or `DEST_ACCESS_CFG_swizzle_32b` is set, and it holds for every Matrix Unit instruction that reads or writes `Dst`.

If bit 2 of `DstRow` is set before it is aligned down to a multiple of 8 (and `BroadcastSrcBRow` is not used), rows 0 through 3 of the aligned 8x16 block of `Dst` are read as whatever they contain even when `DstRowValid` marks them as undefined (rather than as zero). This, and the model's leaving their `DstRowValid` bits as they were, is `NonContractualBehavior`: software should keep bit 2 of `DstRow` clear.
