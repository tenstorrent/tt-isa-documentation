# `ELWMUL` (`Dst += SrcA * SrcB` element-wise)

**Summary:** An aligned 8x16 block of `SrcA` is multiplied element-wise with an aligned 8x16 block of `SrcB`, and the result added element-wise to an aligned 8x16 block of `Dst`. Broadcasting is supported on the `SrcB` operand; any 1x16 row can be broadcasted up to 8x16 and/or column 0 can be broadcasted to all columns. The hardware multipliers consume at most 5 bits of `SrcA` magnitude/mantissa and at most 7 bits of `SrcB` magnitude/mantissa, so software may wish to execute up to four separate fidelity phases, subject to the precision of the input data and the desired output precision. To get the effect of `Dst = SrcA * SrcB` (i.e. `=` rather than `+=`), [`ZEROACC`](ZEROACC.md) can be used prior to `ELWMUL`, as `ELWMUL` reads undefined rows as zero.

The supported data type combinations are:

|[`Dst` data type](Dst.md#data-types)|+=|[`SrcA` data type](SrcASrcB.md#data-types)|*|[`SrcB` data type](SrcASrcB.md#data-types)|
|---|---|---|---|---|
|8x16 matrix of either FP32 or BF16|+=|8x16 matrix of either TF32 (†) or BF16|*|8x16 matrix of either TF32 or BF16|
|8x16 matrix of either FP32 or FP16|+=|8x16 matrix of FP16 (†)|*|8x16 matrix of FP16|
|8x16 matrix of integer "32"|+=|8x16 matrix of integer "8" (‡)|*|8x16 matrix of integer "8"|

(†) For `SrcA`, the least significant bit of the FP16 or TF32 mantissa is ignored in multiplication operations.

(‡) For `SrcA`, the most significant two bits of the integer "8" magnitude are ignored in multiplication operations, leaving just the low eight bits of magnitude. The usable values are therefore -255 through +255.

When `Dst += SrcA * SrcB` is performed for integers, the computation is really `Dst = Saturate(Dst + SrcA * SrcB)`, where `Saturate` clamps at ±(2<sup>31</sup>-1).

**Backend execution unit:** [Matrix Unit (FPU)](MatrixUnit.md)

Quasar also has [`ELWMULDI`](#elwmuldi), which is `ELWMUL` with the `SrcA`, `SrcB` and `Dst` row offsets in the instruction.

## Syntax

```c
TT_ELWMUL(((/* bool */ FlipSrcB) << 1) +
            /* bool */ FlipSrcA,
            false,
          ((/* bool */ BroadcastSrcBRow) << 1) +
            /* bool */ BroadcastSrcBCol0,
            /* u2 */ AddrMod,
            /* u10 */ DstRow)
```

On Quasar, the syntax is instead:

```c
TT_ELWMUL(((/* bool */ FlipSrcB) << 1) +
            /* bool */ FlipSrcA,
            /* bool */ AddDst,
          ((/* bool */ BroadcastSrcBRow) << 1) +
            /* bool */ BroadcastSrcBCol0,
            /* u3 */ AddrMod,
            /* u11 */ DstRow)
```

## Encoding

![](../../Diagrams/Out/Bits32_ELWMUL.svg)

On Blackhole, `AddrMod` is a `u3` rather than a `u2`, giving this encoding:

![](../../Diagrams/Out/Bits32_ELWMUL_BH.svg)

On Quasar, `DstRow` is bits 10 through 0, `AddrMod` bits 16 through 14, `BroadcastSrcBCol0` bit 19, `BroadcastSrcBRow` bit 20, `AddDst` bit 21, `FlipSrcA` bit 22 and `FlipSrcB` bit 23.

On Wormhole and Blackhole, `ELWMUL` always adds to `Dst`, and the second argument of `TT_ELWMUL` is bit 21, the bit that is `AddDst` in [`ELWADD`](ELWADD.md). On Quasar, `ELWMUL` adds to `Dst` only with `AddDst` set, as `ELWADD` does.

## Functional model

This instruction will, if necessary, spend time waiting at the Wait Gate before being dispatched to the Matrix Unit (FPU):

```c
while (SrcA[MatrixUnit.SrcABank].AllowedClient != MatrixUnit
    || SrcB[MatrixUnit.SrcBBank].AllowedClient != MatrixUnit) {
  wait;
}
```

On Quasar, it also waits for the data-valid condition of the `Dst` bank it writes, as the Matrix Unit's [`Dst`](Dst.md) client: `DstWait(Bank, ConfigState.MATH_DEST_DVALID_CTRL_wait_mask, ConfigState.MATH_DEST_DVALID_CTRL_wait_polarity)`, with `Bank` and `ConfigState` as in [`QuasarElementwise`](ELWADD.md#quasar). As the first Matrix Unit instruction to read its `SrcB` bank after an unpack gives the bank over, it can read some of that unpack's datums with their old exponents; see the [hardware bug](SrcASrcB.md#hardware-bug-the-first-srcb-read-after-an-unpack-on-quasar).

Once dispatched to the Matrix Unit (FPU):
```c
if (TTArchitecture == Quasar) {
  if (Insn.Bits[13:12] != 0) {
    UnsupportedFunctionality();
  }
  QuasarElementwise(/* Mul */ true, /* Sub */ false, FlipSrcA, FlipSrcB, AddDst, BroadcastSrcBRow,
                    BroadcastSrcBCol0, AddrMod, DstRow, 0, 0, false);
  return;
}
if (Insn.Bit[21]) {
  if (TTArchitecture == Wormhole) {
    NonContractualBehavior(); // Changes nothing
  } else {
    UndefinedBehavior();
  }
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
uint6_t SrcARow = RWCs[CurrentThread].SrcA & 0x38;
uint6_t SrcBRow = RWCs[CurrentThread].SrcB & (BroadcastSrcBRow ? 0x3f : 0x38);
DstRow += ThreadConfig[CurrentThread].DEST_TARGET_REG_CFG_MATH_Offset;
DstRow += RWCs[CurrentThread].Dst + ConfigState.DEST_REGW_BASE_Base;
bool DstRowBit2 = DstRow & 4; // Before DstRow is aligned down
DstRow &= 0x3f8;

// Determine the fidelity phase.
uint2_t FidelityPhase = RWCs[CurrentThread].FidelityPhase;
FidelityPhase += ThreadConfig[CurrentThread].FIDELITY_BASE_Phase;
FidelityPhase &= 3;

// Perform the element-wise computation. Note that, unusually, these writes do not themselves
// update DstRowValid; that is done as a separate step below.
for (unsigned i = 0; i < 8; ++i) {
  for (unsigned j = 0; j < 16; ++j) {
    uint19_t SrcAVal = TruncateSrc(SrcA[MatrixUnit.SrcABank][SrcARow + i][j], SrcAFmt);
    uint19_t SrcBVal = TruncateSrc(SrcB[MatrixUnit.SrcBBank][SrcBRow + (BroadcastSrcBRow ? 0 : i)][BroadcastSrcBCol0 ? 0 : j], SrcBFmt);
    if (SrcAStyle == INT8) {
      int32_t SrcAValInt = ReadSrcInt8(SrcAVal & (FidelityPhase.Bit[0] ? 0x41fff : 0x4e0ff), true);
      int32_t SrcBValInt = ReadSrcInt8(SrcBVal & (FidelityPhase.Bit[1] ? 0x40fff : 0x7f0ff), FlushDenormals);
      int32_t Result = SrcAValInt * SrcBValInt;
      // Dst is INT32.
      Result = SaturateAddInt32(Result, DstDecodeInt32(Dst32b[DstRow + i][j]));
      Dst32b[DstRow + i][j] = DstEncodeInt32(Result);
    } else {
      float SrcAValFP, SrcBValFP;
      switch (SrcAStyle) {
      case BF16: SrcAValFP = SrcDecodeBF16(SrcAVal); SrcBValFP = SrcDecodeBF16(SrcBVal); break;
      case FP16: SrcAValFP = SrcDecodeFP16(SrcAVal); SrcBValFP = SrcDecodeFP16(SrcBVal); break;
      case TF32: SrcAValFP = SrcDecodeTF32(SrcAVal); SrcBValFP = SrcDecodeTF32(SrcBVal); break;
      }
      float Result = SrcAFidelityBits(SrcAValFP, FidelityPhase) * SrcBFidelityBits(SrcBValFP, FidelityPhase);
      if (UseDst32b) {
        // Dst is FP32, regardless of SrcAStyle.
        Result += ReadDstFP32(Dst32b[DstRow + i][j]);
        Dst32b[DstRow + i][j] = WriteDstFP32(Result);
      } else if (SrcAStyle == FP16) {
        // Dst is FP16, just like SrcAStyle.
        Result += ReadDstFP16(Dst16b[DstRow + i][j]);
        Dst16b[DstRow + i][j] = WriteDstFP16(Result);
      } else {
        // Dst is BF16 (SrcAStyle is either BF16 or TF32).
        Result += ReadDstBF16(Dst16b[DstRow + i][j]);
        Dst16b[DstRow + i][j] = WriteDstBF16(Result);
      }
    }
  }
}

// Mark rows of Dst as valid: the rows written above, less rows 0 through 3 if bit 2 of DstRow
// was set (see below).
for (unsigned i = DstRowBit2 ? 4 : 0; i < 8; ++i) {
  DstRowValid[UseDst32b ? Adj32NoSwizzle(DstRow + i) : Adj16(DstRow + i)] = true;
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

If bit 2 of `DstRow` is set before it is aligned down to a multiple of 8, rows 0 through 3 of the aligned 8x16 block of `Dst` are read as whatever they contain even when `DstRowValid` marks them as undefined (rather than as zero). This, and the model's leaving their `DstRowValid` bits as they were, is `NonContractualBehavior`: software should keep bit 2 of `DstRow` clear.

## ELWMULDI

`ELWMULDI` is `ELWMUL` with the instruction's own row offsets: `SrcAAddr`, `SrcBAddr` and `DstRow` are each in units of four rows, and are added to the `SrcA`, `SrcB` and `Dst` rows that `ELWMUL` would use (where `ELWMUL` adds only its `DstRow`). Wormhole and Blackhole do not have this instruction.

### Syntax

```c
TT_ELWMULDI(((/* bool */ FlipSrcB) << 1) +
           /* bool */ FlipSrcA,
         ((/* bool */ AddDst) << 2) +
         ((/* bool */ BroadcastSrcBRow) << 1) +
           /* bool */ BroadcastSrcBCol0,
           /* u4 */ SrcBAddr,
           /* u4 */ SrcAAddr,
           /* u3 */ AddrMod,
           /* u8 */ DstRow)
```

### Encoding

![](../../Diagrams/Out/Bits32_ELWMULDI.svg)

### Functional model

`ELWMULDI` waits at the Wait Gate as `ELWMUL` does, and once dispatched to the Matrix Unit (FPU) runs [`QuasarElementwise`](ELWADD.md#quasar) with its offsets:

```c
void ExecuteELWMULDI(bool FlipSrcA, bool FlipSrcB, bool AddDst, bool BroadcastSrcBRow, bool BroadcastSrcBCol0,
                     uint4_t SrcBAddr, uint4_t SrcAAddr, uint3_t AddrMod, uint8_t DstRow) {
  QuasarElementwise(/* Mul */ true, /* Sub */ false, FlipSrcA, FlipSrcB, AddDst, BroadcastSrcBRow, BroadcastSrcBCol0,
                    AddrMod, DstRow * 4, SrcAAddr * 4, SrcBAddr * 4, SrcAAddr.Bits[2:1] == 1);
}
```

Each offset is added before the row is aligned, as `ELWMUL`'s `DstRow` is: `ELWMULDI` uses aligned 8-row blocks of `SrcA`, `SrcB` and `Dst`, so an odd `SrcAAddr`, `SrcBAddr` or `DstRow` names rows the alignment drops, except that with `BroadcastSrcBRow` the `SrcB` row is used as it is.

When `SrcAAddr` is 2, 3, 10 or 11, `ELWMULDI` without `BroadcastSrcBRow` reads `SrcB` with the two 4-row halves of its aligned 8-row block swapped whenever the `Dst` row is even and bit 2 of it differs from bit 2 of the `SrcB` row: output row `i` of the block takes row `i ^ 4` of `SrcB`'s block (`SwapSrcBHalves` in `QuasarElementwise`). This is a hardware erratum, and relying on it is `NonContractualBehavior`: software that wants the plain result keeps the `SrcB` and `Dst` rows in the same 4-row half, or avoids those `SrcAAddr` values.
