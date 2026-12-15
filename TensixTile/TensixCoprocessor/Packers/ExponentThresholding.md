# Exponent Thresholding

This document describes Wormhole and Blackhole, but for its [Quasar](#quasar) section.

Exponent thresholding can optionally be used to replace values which are close to zero with zero. Its use (`Exp_threshold_en` set) is `UnsupportedFunctionality`.

## Functional model

```c

Datum ApplyExponentThresholding(Datum d) {
  uint1_t StateID = ThreadConfig[CurrentThread].CFG_STATE_ID_StateID;
  auto& CurrentPackerConfig = CurrentPacker.Config[StateID];
  if (CurrentPackerConfig.Exp_threshold_en) {
    UnsupportedFunctionality(); // No known usage
    uint8_t Threshold = CurrentPackerConfig.Exp_threshold;
    uint4_t DataFormat = CurrentPackerConfig.In_data_format;
    switch (DataFormat) {
    case FP32: case TF32: case BF16: case BFP8: case BFP4:
      // In these cases, d.Exponent is an 8-bit value.
      if (d.Exponent < Threshold) {
        return 0;
      }
      break;
    case FP16: case FP8: case BFP8a: case BFP4a:
      // In these cases, d.Exponent is a 5-bit value, and it'll be zero-extended
      // to eight bits before the comparison with Threshold.
      if (d.Exponent < Threshold) {
        return 0;
      }
      break;
    case BFP2a:
      UndefinedBehavior(); // Hardware bug
      break;
    }
  }
  return d;
}

```

## Quasar

On Quasar, exponent thresholding is supported, on the floating-point register formats (FP32, FP16 and BF16): with `THCON_PACKER<p>_REG0_EXP_THRESHOLD_EN` set, a datum whose exponent field is below `THCON_PACKER<p>_REG0_EXP_THRESHOLD` becomes +0, unless it is a NaN. It is one step with ReLU and the edge mask, as [`QuasarPackOps`](ReLU.md#quasar) gives.
