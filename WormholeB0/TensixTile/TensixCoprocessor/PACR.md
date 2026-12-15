# `PACR` (Move datums from `Dst` to L1)

**Summary:** Issue work to between one and four packers, where each packer will move some number of datums from `Dst` to a contiguous range of L1, possibly performing some minor data transformations in the process.

**Backend execution unit:** [Packers](Packers/README.md)

A `PackerMask` of `0b0000`, `0b0010`, `0b0100`, `0b1000` or `0b1100`, and `OvrdThreadId` set with an `Addr_cnt_context` of 0, 1 or 2, are `NonContractualBehavior`. The other `PackerMask` values the table below does not list, and `OvrdThreadId` with an `Addr_cnt_context` of 3, are `UnsupportedFunctionality`.

## Syntax

```c
TT_PACR(/* u2 */ AddrMod, /* bool */ ZeroWrite, /* u4 */ PackerMask,
        /* bool */ OvrdThreadId, /* bool */ Concat, /* bool */ Flush,
        /* bool */ Last)
```

## Encoding

![](../../../Diagrams/Out/Bits32_PACR.svg)

## Functional model

The `PackerMask` field determines which of the four packers are being instructed:

|`PackerMask`|Behavior|
|---|---|
|`0b0000`|Issue work to packer 0 (i.e. as a special case, `0b0000` is rewritten to `0b0001`); `NonContractualBehavior`|
|`0b0001`|Issue work to packer 0|
|`0b0010`|Issue work to packer 1; `NonContractualBehavior`|
|`0b0100`|Issue work to packer 2; `NonContractualBehavior`|
|`0b1000`|Issue work to packer 3; `NonContractualBehavior`|
|`0b0011`|Issue work to packers 0 and 1|
|`0b1100`|Issue work to packers 2 and 3; `NonContractualBehavior`|
|`0b1111`|Issue work to all four packers|
|Any other value|`UnsupportedFunctionality`|

The issued work will start at the packers' [input address generator](Packers/InputAddressGenerator.md), work through the various [packer pipeline stages](Packers/README.md), and eventually reach the [output address generator](Packers/OutputAddressGenerator.md). The fields of the instruction are used at various stages:
* `AddrMod`: used by the input address generator and the output address generator to manipulate ADC Y/Z values in preparation for the _next_ `PACR` instruction.
* `ZeroWrite`: used by the input address generator (to fetch datums from `/dev/null` rather than `Dst`). The instruction packs the same number of datums to the same addresses as it would otherwise, but nothing is read from `Dst`: every datum reaches the late format conversion as all-zero bits, so [edge masking](../../../TensixTile/TensixCoprocessor/Packers/EdgeMasking.md) and ReLU have no effect on it, and the packer's tile position generator, which advances only on reads from `Dst`, does not advance.
* `OvrdThreadId`: used by the input address generator and the output address generator to determine which ADC is in use. Setting it is `NonContractualBehavior` with an `Addr_cnt_context` of 0, 1 or 2, and `UnsupportedFunctionality` with 3.
* `Concat`: if [compression](Packers/Compression.md) is enabled, setting this to `true` causes the _next_ `PACR` instruction to continue the current compression row rather than starting a new compression row. If compression is disabled, then there is no inherent concept of compression row, and this field has no effect.
* `Flush`: used by the input address generator (overrides `InputNumDatums` to zero) and the output address generator (flushes the output buffers sitting before L1 and causes the _next_ `PACR` instruction to start at fresh output addresses).
* `Last`: used by the output address generator (flushes the output buffers sitting before L1 and causes the _next_ `PACR` instruction to start at fresh output addresses).

A lot of [backend configuration fields](../../../TensixTile/TensixCoprocessor/BackendConfiguration.md) are consumed by the various stages in the packer pipeline. Some of those fields are sampled when the `PACR` instruction starts, with that sampled value consistently used throughout the lifetime of the instruction. Other fields are sampled per-packer when _some_ `PACR` instruction starts: if there are multiple `PACR` instructions in-flight within a given packer, they will observe the value of these configuration fields as they were when _one_ of the in-flight instructions started. Finally, some fields are sampled at an unspecified point during the lifetime of a `PACR` instruction.

A `PACR` starts when the packers accept it from its thread, and the thread issues nothing after the `PACR` until then, so a configuration write that comes after a `PACR` in the same thread (e.g. [`WRCFG`](../../../TensixTile/TensixCoprocessor/WRCFG.md), or [`REG2FLOP`](../../../TensixTile/TensixCoprocessor/REG2FLOP_Configuration.md)) never changes what that `PACR` samples when it starts, even with many `PACR`s queued for a busy packer. `THCON_SEC0_REG1_L1_Dest_addr` and `PCK0_ADDR_CTRL_XY_REG_0_Ystride` are sampled when the `PACR` starts. The edge masks (`PCK_EDGE_OFFSET_SEC0_mask` and the rest), the ReLU configuration (`STACC_RELU_ApplyRelu`, `STACC_RELU_ReluThreshold`), and the fields that set how each datum is read from `Dst` and converted (`PCK_DEST_RD_CTRL_Read_32b_data`, `PCK_DEST_RD_CTRL_Read_unsigned`, `PCK_DEST_RD_CTRL_Read_int8`, `PCK_DEST_RD_CTRL_Round_10b_mant`, `ALU_FORMAT_SPEC_REG2_Dstacc` with its override `ALU_FORMAT_SPEC_REG_Dstacc_val`, and `ALU_ROUNDING_MODE_Gasket_srnd_en`) are only read as the data goes through the packer, so a write that changes them while a `PACR` is still in the packers makes that `PACR`'s output `UnpredictableValue`: the datums it has yet to read get the new value, from part way through a row (the last one or two `PACR`s with an idle packer, more with a backlog). Before writing them, wait for the packers, e.g. with a `STALLWAIT` with block mask B7 and conditions C3 to C6. Each packer's `Dst` offset (`DEST_TARGET_REG_CFG_PACK_SEC0_Offset` and `DEST_TARGET_REG_CFG_PACK_SEC0_ZOffset` for packer 0, `SEC1` to `SEC3` for packers 1 to 3) is likewise read as the packer reads each row from `Dst`, so a write that changes it while a `PACR` on that packer is still reading `Dst` makes that `PACR`'s output `UnpredictableValue`: its later rows can come from the new offset's rows (e.g. a 128-bit [`WRCFG`](../../../TensixTile/TensixCoprocessor/WRCFG.md) moving all four offsets to the other half of `Dst`, issued straight after the last `PACR` of a tile). Wait for the packers before such a write in the same way. A RISCV store to `Config` doesn't wait for the thread's earlier instructions (see [RISCV writes to `Config`](../../../TensixTile/TensixCoprocessor/BackendConfiguration.md#riscv-writes-to-config)): a store from RISCV B right after it pushed `PACR`s that were still waiting for a busy packer changed what they sampled when they started.

On Wormhole, each packer accepts its next `PACR` as soon as the previous one has asked for its last `Dst` word, and converts and writes the words of the previous `PACR` still in the packer with the newest `PACR`'s `In_data_format`, `Out_data_format`, `Disable_zero_compress` and (for a BFP `Out_data_format`) `Exp_section_size`. A `PACR` whose packer's `In_data_format`, `Out_data_format`, `Disable_zero_compress` or (for a BFP `Out_data_format`) `Exp_section_size` differs from those of the previous `PACR` on that packer, while that `PACR` may still be in the packer, is `UndefinedBehavior`: the packers can hang for good (e.g. after a `PACR` converting FP16 to BF16, a `PACR` of the same packer with FP32, FP16 or BF16 as both formats), and otherwise the earlier `PACR`'s last 16-byte lines can go missing or land past the end of its output (a different `Exp_section_size` moves its last exponents and data), and the later `PACR`'s output can change too. It makes no difference when the configuration writes happen, as long as the second `PACR` starts while the first is in the packer. To change these fields between `PACR`s, wait for the packers before the second `PACR` starts: either a `STALLWAIT` with block mask B2 and conditions C3 to C6 right before it, or one with block mask B7 (or another unit that the configuration writes go through, e.g. B5 for [`REG2FLOP`](../../../TensixTile/TensixCoprocessor/REG2FLOP_Configuration.md)) before the configuration writes. A `STALLWAIT` with block mask B7 placed after the configuration writes holds nothing and does not help. Changes of `PCK_DEST_RD_CTRL_Read_32b_data` or `ALU_FORMAT_SPEC_REG2_Dstacc` alone don't hang the packers; they are covered by the previous paragraph.

On Wormhole, a `PACR` with `Flush` clear whose output address differs from that of the previous `PACR` on its packer, while that `PACR` may still be in the packer, is also `UndefinedBehavior`: the output of one `Dst` word can go missing, the rest of the tile landing that much earlier in L1, and a tile that starts right after a `PACR` with `Last` can have its edge masks applied to the wrong datums. The output address can change through the packer's `L1_Dest_addr` or through the ADCs (e.g. an `AddrMod` that steps channel 1's `Y` between two `PACR`s of a tile). Wait for the packers before such a `PACR` (a `STALLWAIT` with block mask B2 and conditions C3 to C6 right before it), or issue a `PACR` with `Flush` set between the two.
