# `SFPMUL` (Vectorized floating-point multiply)

**Summary:** Identical to [`SFPMAD`](../../../TensixTile/TensixCoprocessor/SFPMAD.md), but is the preferred opcode when `VC == 9`, as this causes the computation to be lanewise FP32 `VD = VA * VB + 0`, or on Blackhole `VD = ±(VA * VB) ± 0` (see the definition of [`LReg[9]`](../../../TensixTile/TensixCoprocessor/LReg.md)). On Blackhole, if software cares about preserving the sign of negative zero in multiplications, it should use `SFPMUL` with `VC == 9` and `SFPMAD_MOD1_NEGATE_VC` set within `Mod1`, as `-0` rather than `+0` is the identity element in floating-point addition. Do not use this instruction unless `VC == 9`; use `SFPMAD` instead for other cases.

**Backend execution unit:** [Vector Unit (SFPU)](../../../TensixTile/TensixCoprocessor/VectorUnit.md), MAD sub-unit

## Syntax

```c
TT_SFPMUL(/* u4 */ VA, /* u4 */ VB, /* u4 */ VC, /* u4 */ VD, /* u4 */ Mod1)
```

## Encoding

![](../../../Diagrams/Out/Bits32_SFPMUL.svg)

## Functional model

As per [`SFPMAD`](../../../TensixTile/TensixCoprocessor/SFPMAD.md#functional-model).

## IEEE754 conformance / divergence

As per [`SFPMAD`](../../../TensixTile/TensixCoprocessor/SFPMAD.md#ieee754-conformance--divergence).

## Instruction scheduling

On Wormhole, if `SFPMUL` is used, software must ensure that on the next cycle, the Vector Unit (SFPU) does not execute an instruction which reads from any location written to by the `SFPMUL`. An [`SFPNOP`](../../../TensixTile/TensixCoprocessor/SFPNOP.md) instruction can be inserted to ensure this.

On Blackhole, as per [`SFPMAD`](../../../TensixTile/TensixCoprocessor/SFPMAD.md#instruction-scheduling).
