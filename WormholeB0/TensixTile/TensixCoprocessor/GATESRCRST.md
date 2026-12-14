# `GATESRCRST` (Invalidate SrcB operand cache)

**Summary:** There is a one-slot operand cache between `SrcB` and the Matrix Unit (FPU). This instruction will forcibly invalidate the cache. It should only be required if there are hardware bugs in the cache invalidation logic.

**Backend execution unit:** [Matrix Unit (FPU)](../../../TensixTile/TensixCoprocessor/MatrixUnit.md)

## Syntax

```c
TT_GATESRCRST(/* bool */ InvalidateSrcBCache, 0)
```

## Encoding

![](../../../Diagrams/Out/Bits32_GATESRCRST.svg)

## Functional model

On Wormhole, this instruction does not wait at the Wait Gate. On Blackhole, it is dispatched to the Matrix Unit (FPU) as an instruction which reads `SrcB`, as [`TRNSPSRCB`](TRNSPSRCB.md) is, so it will, if necessary, spend time waiting at the Wait Gate, whatever its operands:

```c
if (TTArchitecture == Blackhole) {
  while (SrcB[MatrixUnit.SrcBBank].AllowedClient != MatrixUnit) {
    wait;
  }
}
```

Once dispatched, it invalidates the operand cache; no architectural state changes. On Blackhole, a `GATESRCRST` issued while the Matrix Unit's `SrcB` bank is still owned by the unpackers therefore also holds back every later instruction of the issuing thread until the unpackers hand that bank over.
