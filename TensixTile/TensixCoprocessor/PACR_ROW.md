# `PACR_ROW` (Pack one row to L1)

**Summary:** On Quasar, packs one row of 16 datums from `Dst` (packer 0) or [`SrcS`](SrcS.md) (packer 1) to a [buffer](BufferDescriptors.md) in L1, at its packer's [address counters](ADCs.md#quasars-address-counters) plus the instruction's face and row indices. The `_INC` forms pack at the counters alone, and then step the face and row counters by their fields. Both step the tile counters.

Wormhole and Blackhole do not have these instructions; their packs are [`PACR`](PACR.md).

**Backend execution unit:** [Packers](Packers/README.md)

## Syntax

```c
TT_PACR0_ROW(/* u4 */ DstRow, /* u4 */ SrcRow, /* u2 */ DstFace, /* u2 */ SrcFace, /* u3 */ DstTileStep, /* u2 */ SrcTileStep, /* u5 */ DescSel, /* bool */ ClrDatValid)
```

`TT_PACR1_ROW` and the two `_INC` forms take the same arguments.

## Encoding

![](../../Diagrams/Out/Bits32_PACR_ROW.svg)

|Instruction|Opcode|Packer|Reads|
|---|---|---|---|
|`PACR0_ROW`|0x2A|0|`Dst`|
|`PACR1_ROW`|0x3B|1|`SrcS`|
|`PACR0_ROW_INC`|0x2B|0|`Dst`|
|`PACR1_ROW_INC`|0x6E|1|`SrcS`|

In the `_INC` forms, `SrcFace`, `DstFace`, `SrcRow` and `DstRow` are the steps of the face and row counters, rather than indices.

The model below takes the instruction from these two:

```c
uint32_t Packer; // 0 for the PACR0_ forms, 1 for PACR1_
bool Inc;        // true for the _INC forms
```

## Functional model

```c
QuasarPack(Packer, false, true, Inc, 0, 0, SrcTileStep, DstTileStep, SrcFace, DstFace, SrcRow, DstRow, DescSel, ClrDatValid);
```

`QuasarPack` is described with the [packers](Packers/README.md#functional-model-of-a-pack-on-quasar).
