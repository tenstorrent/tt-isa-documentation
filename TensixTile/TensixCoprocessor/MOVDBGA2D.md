# `MOVDBGA2D` (Move one row or eight rows from `SrcA` to `Dst`)

**Summary:** This instruction is identical to [`MOVA2D`](MOVA2D.md), except that it doesn't _automatically_ wait for `SrcA[MatrixUnit.SrcABank].AllowedClient == MatrixUnit`.

This instruction is `UnsupportedFunctionality` and its use is strongly discouraged: its only known usage is debug code that dumps `SrcA`, and with implied data formats on Blackhole its format can come from `SFPU_DEST_FMT_Base` (see below). On Quasar too, use of this instruction is `UnsupportedFunctionality`.

**Backend execution unit:** [Matrix Unit (FPU)](MatrixUnit.md)

## Syntax

```c
TT_MOVDBGA2D(/* bool */ UseDst32bLo,
             /* u6 */ SrcRow,
             /* u2 */ AddrMod,
            (/* bool */ Move8Rows) << 1,
             /* u10 */ DstRow)
```

## Encoding

![](../../Diagrams/Out/Bits32_MOVDBGA2D.svg)

On Blackhole, `AddrMod` is a `u3` rather than a `u2`, giving this encoding:

![](../../Diagrams/Out/Bits32_MOVDBGA2D_BH.svg)

## Functional model

```c
UnsupportedFunctionality(); // Only known usage is debug dumps of SrcA
```

See [`MOVA2D`'s functional model](MOVA2D.md#functional-model), ignoring the paragraph about the Wait Gate. On Blackhole with implied formats, when the Matrix Unit does not own the `SrcA` bank, `SrcAFmt` comes from `SFPU_DEST_FMT_Base`, as that model shows (unless `ALU_ACC_CTRL_Fp32_enabled` makes it `TF32`). This is `NonContractualBehavior`: software should set `DISABLE_IMPLIED_SRCA_FMT_Base` when using this instruction.
