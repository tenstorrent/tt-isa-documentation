# ReLU

This document describes Wormhole and Blackhole, but for its [Quasar](#quasar) section.

A ReLU operation can optionally be performed on datums coming from `Dst`, shortly after the early format conversion has been performed. Note that the Vector Unit (SFPU) can also be used to perform ReLU operations on datums in `Dst`.

## Functional model

```c
uint1_t StateID = ThreadConfig[CurrentThread].CFG_STATE_ID_StateID;
auto& ConfigState = Config[StateID];

bool IsFP16;
uint4_t IntermediateFormat;
if (ConfigState.ALU_FORMAT_SPEC_REG_Dstacc_override) {
  NonContractualBehavior(); // No known usage
  if (TTArchitecture == Blackhole && ConfigState.ALU_FORMAT_SPEC_REG_Dstacc_val != CurrentPacker.Config[StateID].In_data_format) {
    UnsupportedFunctionality(); // Not described here: the late conversion is still from In_data_format
  }
  IntermediateFormat = ConfigState.ALU_FORMAT_SPEC_REG_Dstacc_val;
} else if (TTArchitecture == Blackhole) {
  IntermediateFormat = CurrentPacker.Config[StateID].In_data_format; // ALU_FORMAT_SPEC_REG2_Dstacc has no effect on Blackhole
} else {
  IntermediateFormat = ConfigState.ALU_FORMAT_SPEC_REG2_Dstacc;
}
IsFP16 = IntermediateFormat in {FP16, FP8, BFP8a, BFP4a, BFP2a};
uint32_t Threshold = IsFP16 ? ConfigState.STACC_RELU_ReluThreshold        // FP16 bits
                            : ConfigState.STACC_RELU_ReluThreshold << 16; // BF16, as the top half of FP32 bits

// ReLU compares bit patterns, not values: the exponent field, then the sign bit, then the top ten
// bits of the mantissa, as one unsigned number (MIN_THRESHOLD_RELU also looks at the rest of the mantissa).
uint19_t ReLUKey(uint32_t x) {
  if (IsFP16) { return ((x >> 10) & 0x1f) << 11 | ((x >> 15) & 1) << 10 | (x & 0x3ff); }
  else        { return ((x >> 23) & 0xff) << 11 | ((x >> 31) & 1) << 10 | ((x >> 13) & 0x3ff); }
}

uint32_t ReLUStage(uint32_t x) { // x is FP16 bits if IsFP16, else FP32 bits
  uint2_t Mode = ConfigState.STACC_RELU_ApplyRelu & 3;
  if (Mode == 0) { return x; } // NO_RELU
  if (x >> (IsFP16 ? 15 : 31)) { return 0; } // Every other mode makes a datum whose sign bit is set +0
  switch (Mode) {
  case 1: // ZERO_RELU
    return x;
  case 2: { // MIN_THRESHOLD_RELU
    uint13_t Low = IsFP16 ? 0 : x & 0x1fff; // The FP32 mantissa bits below the key
    bool Below = ReLUKey(x) < ReLUKey(Threshold) || (ReLUKey(x) == ReLUKey(Threshold) && Low == 0);
    return Below ? 0 : x; }
  case 3: // MAX_THRESHOLD_RELU
    return ReLUKey(x) > ReLUKey(Threshold) ? Threshold : x;
  }
}
```

A `Threshold` with its sign bit set (-0, a negative denormal, -infinity or a negative NaN included) is `NonContractualBehavior` in `MIN_THRESHOLD_RELU` and `MAX_THRESHOLD_RELU`. `x` is the datum after the early format conversion, as that conversion leaves it (infinities and NaNs included). A datum that `MAX_THRESHOLD_RELU` replaces with `Threshold` gets `Threshold`'s sign too, and the late format conversion then encodes it as it would the positive value with the same magnitude, with the sign bit set: -0 stays -0, and a denormal `Threshold` takes the encoding its positive counterpart does, block floating-point formats included. The result does not depend on earlier packs.

For the other floating-point formats narrower than FP32, the datums are losslessly converted up to FP32 before `ReLUStage` and back down afterwards. If `IntermediateFormat` is an integer format, `STACC_RELU_ApplyRelu` should be set to zero, which passes the datums through `ReLUStage` unchanged, or to one, which passes through positive integers unchanged and replaces negative integers with zero.

On Blackhole, with `IntermediateFormat` FP16 and `PCK_DEST_RD_CTRL_Round_10b_mant` set (the early format conversion from FP32 or BF16 to FP16; see [format conversion](FormatConversion.md)), `ReLUStage` operates on the 8-bit-exponent value before its exponent is narrowed: `IsFP16` is `false`.

On Wormhole, with `IntermediateFormat` FP16 and `PCK_DEST_RD_CTRL_Read_32b_data`, `PCK_DEST_RD_CTRL_Round_10b_mant` and `PCK_DEST_RD_CTRL_Read_int8` all clear, `MIN_THRESHOLD_RELU` keeps a datum equal to `Threshold` in columns 0 through 3 and 8 through 11 of `Dst` (rather than replacing it with zero) if the low three bits of `STACC_RELU_ReluThreshold` are not all zero.

On Blackhole, `MIN_THRESHOLD_RELU` does not always replace a datum equal to `Threshold` with zero in columns 0 through 7 of `Dst`:
* With `IntermediateFormat` FP16 and both `PCK_DEST_RD_CTRL_Round_10b_mant` and `PCK_DEST_RD_CTRL_Read_int8` clear, such a datum is kept if the low three bits of `STACC_RELU_ReluThreshold` are not all zero.
* With `IntermediateFormat` FP16, `PCK_DEST_RD_CTRL_Round_10b_mant` set and `PCK_DEST_RD_CTRL_Read_32b_data` clear, whether such a datum is kept depends on other contents of `Dst`.

With `PCK_DEST_RD_CTRL_Read_int8` set (`Read_raw` in [format conversion](FormatConversion.md)), `PCK_DEST_RD_CTRL_Read_32b_data` clear and `IntermediateFormat` FP16 or BF16, whether `MIN_THRESHOLD_RELU` replaces a datum equal to `Threshold` with zero depends on other contents of `Dst`, in columns 0 through 3 and 8 through 11 on Wormhole and columns 0 through 7 on Blackhole, whatever the low bits of `STACC_RELU_ReluThreshold`. The other half of the datum's own 32-bit `Dst` row does not decide it. Every other datum is as `ReLUStage` gives.

## Quasar

On Quasar, each packer applies the [exponent threshold](ExponentThresholding.md), ReLU and [edge mask](EdgeMasking.md) to each datum in one step, `QuasarPackOps`, after reading it from its cells (`QuasarPackRead`) and before its [format conversion](FormatConversion.md#quasar) (`QuasarPackFront` and on). Each packer has its own configuration for them: `ReluMode` is `THCON_PACKER<p>_REG3_RELU_MODE`, `ReluThreshold` is `THCON_PACKER<p>_REG3_RELU_THRESHOLD`, `ExpThresholdEn` and `ExpThreshold` are `THCON_PACKER<p>_REG0_EXP_THRESHOLD_EN` and `THCON_PACKER<p>_REG0_EXP_THRESHOLD`, `EdgeMaskMode` is bit 0 of `THCON_PACKER<p>_REG1_EDGE_MASK_MODE` (bit 1 does nothing), and `EdgeMasked` is whether the edge mask selects the datum (`QuasarPackEdgeMasked`). `InFormat` is the packer's register format.

The exponent threshold compares the datum's exponent field (FP16's five bits) with `ExpThreshold`, and applies to the floating-point register formats only. The datum and the ReLU threshold are compared as 32-bit patterns in the register format's own layout, unsigned; every mode first makes a negative datum +0. A floating-point threshold with its sign bit set in mode 2 or 3 is `NonContractualBehavior`: it compares the same way, so mode 2 makes every datum but a NaN +0, and mode 3 acts as mode 1. Only the register format's bits of `ReluThreshold` count: bits 15 through 0 for FP16 and BF16, bits 7 through 0 for INT8 and UINT8. A NaN is never thresholded or changed by ReLU, but the edge mask still replaces it. INT16 datums go through untouched, even where the edge mask selects them.

```c
QuasarPackValue QuasarPackOps(uint8_t InFormat, uint2_t ReluMode, uint32_t ReluThreshold, bool ExpThresholdEn,
                              uint8_t ExpThreshold, bool EdgeMaskMode, bool EdgeMasked, QuasarPackValue v) {
  if (InFormat == INT16) {
    // Word becomes the datum's Hi cell
    v.Man &= 0x7f0000;
    v.Word = ((uint32_t)v.Sign << 15) | ((v.Man >> 16) << 8) | v.Exp;
    return v;
  }
  bool Float = InFormat in {FP32, FP16, BF16};
  bool NaN = Float && v.Exp == (InFormat == FP16 ? 0x1f : 0xff) && v.Man != 0;

  // The threshold and the datum as 32-bit patterns in the register format's layout
  uint32_t T = ReluThreshold;
  if (InFormat == FP16) { T = (((T >> 15) & 1) << 31) | ((T & 0x7fff) << 13); }
  else if (InFormat == BF16) { T = (T & 0xffff) << 16; }
  else if (InFormat == INT8) { T = (((T >> 7) & 1) << 31) | ((T & 0x7f) << 13); }
  else if (InFormat == UINT8) { T = (T & 0xff) << 13; }
  uint32_t x;
  if (InFormat == FP32) { x = ((uint32_t)v.Sign << 31) | ((uint32_t)v.Exp << 23) | v.Man; }
  else if (InFormat == FP16) { x = ((uint32_t)v.Sign << 31) | ((uint32_t)(v.Exp & 0x1f) << 23) | (v.Man & 0x7fe000); }
  else if (InFormat == BF16) { x = ((uint32_t)v.Sign << 31) | ((uint32_t)v.Exp << 23) | (v.Man & 0x7f0000); }
  else if (InFormat == INT8) { x = ((uint32_t)v.Sign << 31) | (v.Man & 0xfe000); }
  else if (InFormat == UINT8) { x = v.Man & 0x1fe000; }
  else { x = v.Word; }

  bool Negative = ReluMode != 0 && v.Sign && InFormat != UINT8 && !NaN;
  bool BelowThreshold = Float && ExpThresholdEn && v.Exp < ExpThreshold && !NaN;
  if (Negative || BelowThreshold) { x = 0; }
  if (Float && (ReluMode & 2) && (T >> 31)) {
    NonContractualBehavior(); // A negative float threshold in mode 2 or 3: compared as above
  }
  if (!NaN) {
    if (ReluMode == 1 && (x >> 31)) { x = 0; }
    else if (ReluMode == 2 && x <= T) { x = 0; }
    else if (ReluMode == 3 && x > T) { x = T; }
  }
  if (EdgeMasked) {
    if (!EdgeMaskMode) { x = 0; }
    else if (InFormat == FP16) { x = 0x8f800000; } // -Infinity
    else if (InFormat in {FP32, BF16}) { x = 0xff800000; } // -Infinity
    else { x = 0xffffffff; }
  }

  v.Sign = x >> 31;
  v.Exp = (x >> 23) & 0xff;
  v.Man = x & 0x7fffff;
  v.Word = x;
  return v;
}
```
