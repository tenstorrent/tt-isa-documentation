# `ELWSUB` (`Dst = SrcA - SrcB` or `Dst += SrcA - SrcB`)

**Summary:** An aligned 8x16 block of `SrcB` is subtracted element-wise from an aligned 8x16 block of `SrcA`, and the result either assigned to an aligned 8x16 block of `Dst` or added element-wise to an aligned 8x16 block of `Dst`. Broadcasting is supported on the `SrcB` operand; any 1x16 row can be broadcasted up to 8x16 and/or column 0 can be broadcasted to all columns.

The supported data type combinations are:

|[`Dst` data type](Dst.md#data-types)|= or +=|[`SrcA` data type](SrcASrcB.md#data-types)|-|[`SrcB` data type](SrcASrcB.md#data-types)|
|---|---|---|---|---|
|8x16 matrix of either FP32 or BF16|= or +=|8x16 matrix of either TF32 or BF16|-|8x16 matrix of either TF32 or BF16|
|8x16 matrix of either FP32 or FP16|= or +=|8x16 matrix of FP16|-|8x16 matrix of FP16|
|8x16 matrix of integer "32"|= or +=|8x16 matrix of integer "8"|-|8x16 matrix of integer "8"|

When `Dst += SrcA - SrcB` is performed for integers, the computation is really `Dst = Saturate(Dst + SrcA - SrcB)`, where `Saturate` clamps at ±(2<sup>31</sup>-1).

**Backend execution unit:** [Matrix Unit (FPU)](MatrixUnit.md)

This document also describes Quasar.

## Syntax

```c
TT_ELWSUB(((/* bool */ FlipSrcB) << 1) +
            /* bool */ FlipSrcA,
            /* bool */ AddDst,
          ((/* bool */ BroadcastSrcBRow) << 1) +
            /* bool */ BroadcastSrcBCol0,
            /* u2 */ AddrMod,
            /* u10 */ DstRow)
```

On Quasar, the syntax is instead:

```c
TT_ELWSUB(((/* bool */ FlipSrcB) << 1) +
            /* bool */ FlipSrcA,
            /* bool */ AddDst,
          ((/* bool */ BroadcastSrcBRow) << 1) +
            /* bool */ BroadcastSrcBCol0,
            /* u3 */ AddrMod,
            /* u11 */ DstRow)
```

## Encoding

![](../../../Diagrams/Out/Bits32_ELWSUB.svg)

On Blackhole, `AddrMod` is a `u3` rather than a `u2`, giving this encoding:

![](../../../Diagrams/Out/Bits32_ELWSUB_BH.svg)

On Quasar, `DstRow` is bits 10 through 0, `AddrMod` bits 16 through 14, `BroadcastSrcBCol0` bit 19, `BroadcastSrcBRow` bit 20, `AddDst` bit 21, `FlipSrcA` bit 22 and `FlipSrcB` bit 23. Bits 13 and 12 are reserved; setting either is `UnsupportedFunctionality`.

## Functional model

On Quasar, `ELWSUB` waits as [`ELWADD`](ELWADD.md#functional-model) does, and once dispatched to the Matrix Unit (FPU) runs [`QuasarElementwise`](ELWADD.md#quasar):
```c
if (TTArchitecture == Quasar) {
  QuasarElementwise(/* Mul */ false, /* Sub */ true, FlipSrcA, FlipSrcB, AddDst, BroadcastSrcBRow,
                    BroadcastSrcBCol0, AddrMod, DstRow);
  return;
}
```

On Wormhole and Blackhole, `ELWSUB`'s functional model is identical to [`ELWADD`'s functional model](ELWADD.md#functional-model), except that:
* `int32_t Result = SrcAValInt + SrcBValInt;` changes to `int32_t Result = SrcAValInt - SrcBValInt;`
* `float Result = SrcAValFP + SrcBValFP;` changes to `float Result = SrcAValFP - SrcBValFP;`

The note on bit 2 of `DstRow` that follows `ELWADD`'s functional model applies to `ELWSUB` too.
