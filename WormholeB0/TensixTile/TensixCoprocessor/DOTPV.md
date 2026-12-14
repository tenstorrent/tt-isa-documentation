# `DOTPV` (`Dst += SrcB @ SrcA` matrix multiply)

**Summary:** This instruction is identical to [`MVMUL`](../../../TensixTile/TensixCoprocessor/MVMUL.md), except that it lacks the `BroadcastSrcBRow` option (`BroadcastSrcBRow` is always taken to be `false`). `MVMUL` should always be used in preference to this instruction.

This instruction is `NonContractualBehavior`; it has no known usage, and `MVMUL` does everything it does.

**Backend execution unit:** [Matrix Unit (FPU)](../../../TensixTile/TensixCoprocessor/MatrixUnit.md)

## Syntax

```c
TT_DOTPV(((/* bool */ FlipSrcB) << 1) +
           /* bool */ FlipSrcA,
           false,
           0,
           /* u2 */ AddrMod,
           /* u10 */ DstRow)
```

## Encoding

![](../../../Diagrams/Out/Bits32_DOTPV.svg)

On Blackhole, `AddrMod` is a `u3` rather than a `u2`, giving this encoding:

![](../../../Diagrams/Out/Bits32_DOTPV_BH.svg)

## Functional model

Use of this instruction is `NonContractualBehavior`.

`DOTPV`'s functional model is identical to [`MVMUL`'s functional model](../../../TensixTile/TensixCoprocessor/MVMUL.md#functional-model), except that `BroadcastSrcBRow` is always `false`.

The note on bit 2 of `DstRow` that follows `MVMUL`'s functional model applies to `DOTPV` too.
