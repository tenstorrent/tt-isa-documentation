# `PACR` (Move datums from `Dst` to L1)

Quasar does not have this instruction.

## Wormhole

**Summary:** Issue work to between one and four packers, where each packer will move some number of datums from `Dst` to a contiguous range of L1, possibly performing some minor data transformations in the process.

**Backend execution unit:** [Packers](../../WormholeB0/TensixTile/TensixCoprocessor/Packers/README.md)

A `PackerMask` of `0b0000`, `0b0010`, `0b0100`, `0b1000` or `0b1100`, and `OvrdThreadId` set with an `Addr_cnt_context` of 0, 1 or 2, are `NonContractualBehavior`. The other `PackerMask` values the table below does not list, and `OvrdThreadId` with an `Addr_cnt_context` of 3, are `UnsupportedFunctionality`.

### Syntax

```c
TT_PACR(/* u2 */ AddrMod, /* bool */ ZeroWrite, /* u4 */ PackerMask,
        /* bool */ OvrdThreadId, /* bool */ Concat, /* bool */ Flush,
        /* bool */ Last)
```

### Encoding

![](../../Diagrams/Out/Bits32_PACR.svg)

### Functional model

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

The issued work will start at the packers' [input address generator](../../WormholeB0/TensixTile/TensixCoprocessor/Packers/InputAddressGenerator.md), work through the various [packer pipeline stages](../../WormholeB0/TensixTile/TensixCoprocessor/Packers/README.md), and eventually reach the [output address generator](../../WormholeB0/TensixTile/TensixCoprocessor/Packers/OutputAddressGenerator.md). The fields of the instruction are used at various stages:
* `AddrMod`: used by the input address generator and the output address generator to manipulate ADC Y/Z values in preparation for the _next_ `PACR` instruction.
* `ZeroWrite`: used by the input address generator (to fetch datums from `/dev/null` rather than `Dst`). The instruction packs the same number of datums to the same addresses as it would otherwise, but nothing is read from `Dst`: every datum reaches the late format conversion as all-zero bits, so [edge masking](Packers/EdgeMasking.md) and ReLU have no effect on it, and the packer's tile position generator, which advances only on reads from `Dst`, does not advance.
* `OvrdThreadId`: used by the input address generator and the output address generator to determine which ADC is in use. Setting it is `NonContractualBehavior` with an `Addr_cnt_context` of 0, 1 or 2, and `UnsupportedFunctionality` with 3.
* `Concat`: if [compression](../../WormholeB0/TensixTile/TensixCoprocessor/Packers/Compression.md) is enabled, setting this to `true` causes the _next_ `PACR` instruction to continue the current compression row rather than starting a new compression row. If compression is disabled, then there is no inherent concept of compression row, and this field has no effect.
* `Flush`: used by the input address generator (overrides `InputNumDatums` to zero) and the output address generator (flushes the output buffers sitting before L1 and causes the _next_ `PACR` instruction to start at fresh output addresses).
* `Last`: used by the output address generator (flushes the output buffers sitting before L1 and causes the _next_ `PACR` instruction to start at fresh output addresses).

A lot of [backend configuration fields](BackendConfiguration.md) are consumed by the various stages in the packer pipeline. Some of those fields are sampled when the `PACR` instruction starts, with that sampled value consistently used throughout the lifetime of the instruction. Other fields are sampled per-packer when _some_ `PACR` instruction starts: if there are multiple `PACR` instructions in-flight within a given packer, they will observe the value of these configuration fields as they were when _one_ of the in-flight instructions started. Finally, some fields are sampled at an unspecified point during the lifetime of a `PACR` instruction.

A `PACR` starts when the packers accept it from its thread, and the thread issues nothing after the `PACR` until then, so a configuration write that comes after a `PACR` in the same thread (e.g. [`WRCFG`](WRCFG.md), or [`REG2FLOP`](REG2FLOP_Configuration.md)) never changes what that `PACR` samples when it starts, even with many `PACR`s queued for a busy packer. `THCON_SEC0_REG1_L1_Dest_addr` and `PCK0_ADDR_CTRL_XY_REG_0_Ystride` are sampled when the `PACR` starts. The edge masks (`PCK_EDGE_OFFSET_SEC0_mask` and the rest), the ReLU configuration (`STACC_RELU_ApplyRelu`, `STACC_RELU_ReluThreshold`), and the fields that set how each datum is read from `Dst` and converted (`PCK_DEST_RD_CTRL_Read_32b_data`, `PCK_DEST_RD_CTRL_Read_unsigned`, `PCK_DEST_RD_CTRL_Read_int8`, `PCK_DEST_RD_CTRL_Round_10b_mant`, `ALU_FORMAT_SPEC_REG2_Dstacc` with its override `ALU_FORMAT_SPEC_REG_Dstacc_val`, and `ALU_ROUNDING_MODE_Gasket_srnd_en`) are only read as the data goes through the packer, so a write that changes them while a `PACR` is still in the packers makes that `PACR`'s output `UnpredictableValue`: the datums it has yet to read get the new value, from part way through a row (the last one or two `PACR`s with an idle packer, more with a backlog). Before writing them, wait for the packers, e.g. with a `STALLWAIT` with block mask B7 and conditions C3 to C6. Each packer's `Dst` offset (`DEST_TARGET_REG_CFG_PACK_SEC0_Offset` and `DEST_TARGET_REG_CFG_PACK_SEC0_ZOffset` for packer 0, `SEC1` to `SEC3` for packers 1 to 3) is likewise read as the packer reads each row from `Dst`, so a write that changes it while a `PACR` on that packer is still reading `Dst` makes that `PACR`'s output `UnpredictableValue`: its later rows can come from the new offset's rows (e.g. a 128-bit [`WRCFG`](WRCFG.md) moving all four offsets to the other half of `Dst`, issued straight after the last `PACR` of a tile). Wait for the packers before such a write in the same way. A RISCV store to `Config` doesn't wait for the thread's earlier instructions (see [RISCV writes to `Config`](BackendConfiguration.md#riscv-writes-to-config)): a store from RISCV B right after it pushed `PACR`s that were still waiting for a busy packer changed what they sampled when they started.

On Wormhole, each packer accepts its next `PACR` as soon as the previous one has asked for its last `Dst` word, and converts and writes the words of the previous `PACR` still in the packer with the newest `PACR`'s `In_data_format`, `Out_data_format`, `Disable_zero_compress` and (for a BFP `Out_data_format`) `Exp_section_size`. A `PACR` whose packer's `In_data_format`, `Out_data_format`, `Disable_zero_compress` or (for a BFP `Out_data_format`) `Exp_section_size` differs from those of the previous `PACR` on that packer, while that `PACR` may still be in the packer, is `UndefinedBehavior`: the packers can hang for good (e.g. after a `PACR` converting FP16 to BF16, a `PACR` of the same packer with FP32, FP16 or BF16 as both formats), and otherwise the earlier `PACR`'s last 16-byte lines can go missing or land past the end of its output (a different `Exp_section_size` moves its last exponents and data), and the later `PACR`'s output can change too. It makes no difference when the configuration writes happen, as long as the second `PACR` starts while the first is in the packer. To change these fields between `PACR`s, wait for the packers before the second `PACR` starts: either a `STALLWAIT` with block mask B2 and conditions C3 to C6 right before it, or one with block mask B7 (or another unit that the configuration writes go through, e.g. B5 for [`REG2FLOP`](REG2FLOP_Configuration.md)) before the configuration writes. A `STALLWAIT` with block mask B7 placed after the configuration writes holds nothing and does not help. Changes of `PCK_DEST_RD_CTRL_Read_32b_data` or `ALU_FORMAT_SPEC_REG2_Dstacc` alone don't hang the packers; they are covered by the previous paragraph.

On Wormhole, a `PACR` with `Flush` clear whose output address differs from that of the previous `PACR` on its packer, while that `PACR` may still be in the packer, is also `UndefinedBehavior`: the output of one `Dst` word can go missing, the rest of the tile landing that much earlier in L1, and a tile that starts right after a `PACR` with `Last` can have its edge masks applied to the wrong datums. The output address can change through the packer's `L1_Dest_addr` or through the ADCs (e.g. an `AddrMod` that steps channel 1's `Y` between two `PACR`s of a tile). Wait for the packers before such a `PACR` (a `STALLWAIT` with block mask B2 and conditions C3 to C6 right before it), or issue a `PACR` with `Flush` set between the two.

## Blackhole

**Summary:** Issue work to the packer, which will move some number of datums from `Dst` to a contiguous range of L1, possibly performing some minor data transformations in the process. Between one and four `Dst` read interfaces can be enabled, and each enabled read interface contributes one row of `Dst`.

**Backend execution unit:** Packer

A non-zero `CfgContext`, `CtxtCtrl` or `RowPadZero`, `OvrdThreadId` set with an `AddrCntContext` of `0`, `1` or `2`, and a non-zero `AddrCntContext` with `OvrdThreadId` clear, are `NonContractualBehavior`; they have no known usage. The following are `UnsupportedFunctionality`, and their use is strongly discouraged: `OvrdThreadId` set with an `AddrCntContext` of `3`; `Flush` set; a `CtxtCtrl` of `0b10` with `ZeroWrite` and `Last` set; a `ReadIntfSel` other than `0`, `0b0001`, `0b0011`, `0b0101`, `0b0111`, `0b1010` or `0b1111`; a strided 32-bit read (`DstAccessMode` with `PCK_DEST_RD_CTRL_Read_32b_data`) with `DEST_ACCESS_CFG_swizzle_32b` clear; and a `RowPadZero` pad that leaves a BFP block part-filled on a `PACR` with `Last` clear.

> [!TIP]
> Compared to Wormhole, Blackhole has a single packer with four `Dst` read interfaces in place of Wormhole's four packers, and `PACR` selects read interfaces (`ReadIntfSel`) rather than packers (`PackerMask`). The pipeline stages are otherwise similar to Wormhole's, for which see [`Packers/README.md` in the Wormhole tree](../../WormholeB0/TensixTile/TensixCoprocessor/Packers/README.md); only the `Dst` read interface behavior is documented here.

### Syntax

```c
TT_PACR(/* u2 */ CfgContext, /* u3 */ RowPadZero, /* bool */ DstAccessMode,
        /* u2 */ AddrMod, /* u2 */ AddrCntContext, /* bool */ ZeroWrite,
        /* u4 */ ReadIntfSel, /* bool */ OvrdThreadId, /* bool */ Concat,
        /* u2 */ CtxtCtrl, /* bool */ Flush, /* bool */ Last)
```

### Encoding

![](../../Diagrams/Out/Bits32_PACR_BH.svg)

### Functional model

#### `Dst` read interfaces

The packer has four `Dst` read interfaces, and each enabled read interface reads one row of 16 datums from `Dst`. Read interface `i` always reads `Dst` row `(StartRow & ~3) | i`, where `StartRow` is the starting `Dst` row determined by the [input address generator](../../WormholeB0/TensixTile/TensixCoprocessor/Packers/InputAddressGenerator.md), so all four read interfaces address the same aligned group of four `Dst` rows. `ReadIntfSel` is a mask relative to `StartRow`: hardware shifts it left by `StartRow & 3` to give the set of read interfaces to enable, so bit `k` of `ReadIntfSel` enables read interface `(StartRow & 3) + k`, which reads `Dst` row `StartRow + k`:

```c
uint4_t ReadIntfMask = CurrentInstruction.ReadIntfSel;
if (ReadIntfMask == 0) ReadIntfMask = 0b1111; // as a special case, 0 enables all four
if ((ReadIntfMask << (StartRow & 3)) > 0b1111) {
  UnsupportedFunctionality(); // every enabled read interface has to stay within the group of four
}
for (unsigned k = 0; k < 4; ++k) {
  if (ReadIntfMask & (1 << k)) {
    CurrentPacker.ReadDstRow(StartRow + k); // appended to the packed output
  }
}
```

The datums from the enabled read interfaces are packed to L1 contiguously, in increasing read interface order, with no gap or padding between rows. Each read interface always reads all 16 datums of its row, but only the datums selected by the ADC X range and by [downsampling](Packers/Downsampling.md#blackhole) are packed, so a `ReadIntfSel` with `N` bits set packs `N * D` datums, where `D` is the number of datums packed per row (`16` when a whole row is packed). The packer's L1 write position advances by exactly that many datums, and for BFP formats its exponent write position advances by `N`.

|`ReadIntfSel`|`Dst` rows read, when `StartRow` is a multiple of four|Datums packed, whole rows|
|---|---|---|
|`0b0000`|`StartRow + 0`, `+1`, `+2`, `+3` (i.e. as `0b1111`)|64|
|`0b0001`|`StartRow + 0`|16|
|`0b0011`|`StartRow + 0`, `+1`|32|
|`0b0111`|`StartRow + 0`, `+1`, `+2`|48|
|`0b1111`|`StartRow + 0`, `+1`, `+2`, `+3`|64|
|`0b0101`|`StartRow + 0`, `+2`|32|
|Any other value|The rows named by its set bits, in increasing order|16 per set bit|

Masks with three bits set are useful for packing a tensor whose final group of rows is not a multiple of four rows long: packing 48 datums leaves the 49th onwards untouched in L1, whereas packing 64 datums and relying on edge masking or `RowPadZero` to zero the tail would write past the end of the data. Software can compute such a mask branch-free as `(1 << RowsRemaining) - 1`, which for four remaining rows gives `0b1111`; that behaves identically to `0`, so the `0` special case does not need to be special-cased by software. Note that the packer writes L1 in units of 16 bytes, so for sub-byte output formats, flushing the output buffers (via `Last`) will zero the remainder of the final 16 byte block: 48 datums of BFP4 occupy 24 bytes, and the eight bytes after them are zeroed.

Some late format conversions zero further than that. When `LateFromFormat` to `LateToFormat` is FP32 to FP16 or BF16, FP16 to FP8, or BF16 to any BFP format, the packer converts the datums of a tile (the `PACR` instructions after the previous one with `Last` set, up to and including the next one with `Last` set) in groups of 128 bytes of `LateFromFormat` data. If the final group holds only `n` bytes of input, the packer writes the output for `min(2 * n, 128)` bytes of input, zero past the end of the data. For example, one row of 16 FP16 datums converted to FP8 is 16 bytes of output followed by 16 bytes of zeros, and five such rows are 80 bytes followed by 16 bytes of zeros. With `Pack_L1_Acc`, these zeros are accumulated like any other datum. Other conversions, FP32 to any BFP format among them, zero only the remainder of the final 16 byte block.

A tile can also end partway into a 32-byte unit of its input. If the datums are 16 or 32 bits wide in `Dst` (`In_data_format` is not an 8-bit or BFP format) and the tile's input ends 16 bytes into a 32-byte unit (8 datums of 16 bits, or 4 of 32 bits, past a multiple of 32 bytes), the packer completes that unit with zeros: after the data, it writes the output for 16 more bytes of input, each datum zero, and the grouping in 128 bytes above counts them as input. This happens, for example, when `ReadIntfSel` is `0b0001` and some of its `PACR` instructions pack 8 datums. A tile of 8 BF16 datums packed as BF16 is 16 bytes followed by 16 bytes of zeros, and the same tile packed as FP32 is 32 bytes followed by 32 bytes of zeros; a tile of 4 FP32 datums packed as FP32 is 16 bytes followed by 16 bytes of zeros, and converted to FP16 it is 8 bytes followed by 24 bytes of zeros (completed to 32 bytes of input, then the output of 64). With `Pack_L1_Acc`, these zeros are accumulated like any other datum. If the datums are 8 bits wide in `Dst` (`In_data_format` is an 8-bit or BFP format), `Out_data_format` is not a BFP format, and the tile's input ends partway into a row of 16, the packer completes the row the same way: it writes the output of a zero datum for each datum left in the row. A tile of 8 BFP8 datums packed as FP32 is 32 bytes followed by 32 bytes of zeros, and packed as BF16 it is 16 bytes followed by 16 bytes of zeros; a tile of 3 BFP8 datums packed as BF16 is 6 bytes followed by 26 bytes of zeros; with `Pack_L1_Acc` these zeros are accumulated too. A tile of 16- or 32-bit datums whose input ends anywhere else in a 32-byte unit, or a tile of 8-bit datums that ends at a whole row, gets no such zeros, only those of the final 16 byte block. A tile converted from 16-bit to 32-bit datums (FP16 or BF16 to FP32) is instead completed to a multiple of 8 datums: if it packs `D` datums, the packer writes `8 * ceil(D / 8) - D` zero datums after them, then 8 more when `D` is 8 past a multiple of 16 (the completion above) or when `D % 64` is between 33 and 39 inclusive. For example, 4 datums are followed by 4 zero datums, 18 by 6, and 36 by 12.

The L1 address of a tile is computed by its first `PACR` (see the [output address generator](../../WormholeB0/TensixTile/TensixCoprocessor/Packers/OutputAddressGenerator.md)), with two exceptions. When `Out_data_format` is a BFP format, a change to the packer's channel 1 address counters between `PACR` instructions within the first four rows of the tile moves the whole tile, including the rows already packed, to the address the later `PACR` computes. When `In_data_format` and `Out_data_format` differ otherwise (any late format conversion, FP16 to BF16 included), such a change moves the whole tile in the same way if it comes before the tile has read 128 bytes from `Dst` (32 datums of 32 bits, or 64 of 16 bits; an `In_data_format` of BFP8 counts as 16 bits), and not after. Changing those counters or `L1_Dest_addr` anywhere within a tile packed to a BFP format, or before a converted tile has read 128 bytes from `Dst`, is `UnsupportedFunctionality`. A tile whose formats are the same keeps its first address. The packer computes channel 1's part of the address, `Y * Ystride + Z * Zstride`, in 18 bits, so a value of 256 KB or more wraps; such a value is `NonContractualBehavior`.

> [!TIP]
> The `THCON_SEC0_REG1_Auto_set_last_pacr_intf_sel` configuration field causes hardware to compute `ReadIntfSel` for the final `PACR` of an xy plane from the number of rows remaining in the plane, which produces exactly the `0b0001` / `0b0011` / `0b0111` / `0b1111` masks.

The tile position used for [edge masking](Packers/EdgeMasking.md#blackhole) advances by the number of enabled read interfaces per `PACR`, not by the number of datums each of them read, with the `k`'th enabled read interface (counting only enabled interfaces) using tile row position `TilePosition + YStart + k`, where `YStart` (usually zero) depends on the packer's `Dst` offset. `TilePosition` is an 8 bit counter whose low four bits give the tile row; it returns to zero, starting the next xy plane, only when advancing it lands exactly on `PACK_COUNTERS_SEC0_pack_reads_per_xy_plane`, so if the number of enabled read interfaces does not divide the configured rows per xy plane, the counter steps over that value and keeps incrementing instead.

#### Strided reads (`DstAccessMode`)

With `DstAccessMode` set, the read interfaces read rows 8 apart instead of adjacent rows, or 16 apart when `DEST_ACCESS_CFG_remap_addrs` is set. Read interface `i` reads the row whose bits 4:3 (bits 5:4 with `remap_addrs`, which moves them to bits 4:3 of the address `Dst` sees) are `i`, the other bits taken from `StartRow`, and `ReadIntfSel` is shifted left by the start row's own interface, as it is by `StartRow & 3` in the normal mode:

```c
unsigned Stride = Config.DEST_ACCESS_CFG_remap_addrs ? 16 : 8;
unsigned Pos = (StartRow / Stride) & 3; // the read interface of StartRow itself
uint4_t ReadIntfMask = CurrentInstruction.ReadIntfSel;
if (ReadIntfMask == 0) ReadIntfMask = 0b1111;
if ((ReadIntfMask << Pos) > 0b1111) {
  UnsupportedFunctionality(); // every enabled read interface has to stay within the group of four
}
for (unsigned k = 0; k < 4; ++k) {
  if (ReadIntfMask & (1 << k)) {
    CurrentPacker.ReadDstRow(StartRow + k * Stride); // appended to the packed output
  }
}
```

Each row is then read as in the normal mode: a `Dst16b` row through `Adj16`, a `Dst32b` row through `Adj32`, each with its valid bit as described in [`Dst`](Dst.md). Everything else (the ADC X range, edge masking and the tile position, which advances by the number of enabled read interfaces, conversion and the output) is as in the normal mode. For example, with `remap_addrs` set, a `PACR` with `ReadIntfSel` of `0b0011` and a `StartRow` of `64 + r` packs row `r` of the 16-row faces at rows 64 and 80, one after the other, which is how an untilize pack gathers a row of a tile.

A strided read of 32-bit data (`PCK_DEST_RD_CTRL_Read_32b_data`) assumes the `DEST_ACCESS_CFG_swizzle_32b` layout: with `swizzle_32b` clear it reads other datums, not described here, and is `UnsupportedFunctionality`. Strided 16-bit reads work under either value of `swizzle_32b`. `DstAccessMode` has no effect on a `PACR` with `ZeroWrite`, which reads nothing from `Dst`.

#### Configuration contexts

The packer has four configuration contexts, each its own copy of most of the packer's configuration, and every `PACR` uses one of them. `CfgContext` names the context, unless bit 0 of `CtxtCtrl` is set, in which case the context comes from a two bit counter, one per configuration state, that steps after each such `PACR` with `Last` set, so that consecutive tiles cycle through the four contexts. A `PACR` with `CtxtCtrl` of `0b10` packs nothing and only returns the counter to zero:

```c
uint1_t StateID = ThreadConfig[CurrentThread].CFG_STATE_ID_StateID;
uint2_t PacrConfigContext() {
  return (CurrentInstruction.CtxtCtrl & 1) ? CurrentPacker.ContextCounter[StateID] : CurrentInstruction.CfgContext;
}
uint2_t Ctx = PacrConfigContext();
if (CurrentInstruction.CtxtCtrl == 0b10) {
  // Nothing is read from Dst or written to L1, Last is ignored (the open tile carries on), and the
  // tile position does not move; AddrMod still applies to the ADCs.
} else {
  // The PACR runs as described on this page, with configuration context Ctx.
}
// Last and PlaneEnd as the plane counters (below) leave them: Last includes an automatic Last.
uint8_t AutoInc = ConfigState.PACK_COUNTERS_SEC[Ctx].auto_ctxt_inc_xys_cnt;
if ((CurrentInstruction.CtxtCtrl & 1) == 0) {
  CurrentPacker.ContextCounter[StateID] = 0;
} else if (AutoInc == 0) {
  if (Last) CurrentPacker.ContextCounter[StateID] += 1; // wraps from 3 to 0
} else {
  NonContractualBehavior(); // No known usage
  if (Last && CurrentInstruction.CtxtCtrl == 0b01) {
    CurrentPacker.ContextCounter[StateID] = 0;
  } else if (PlaneEnd && PlaneCount + 1 == AutoInc) { // PlaneCount as it was before this PACR
    CurrentPacker.ContextCounter[StateID] += 1;
  }
}
```

With an `auto_ctxt_inc_xys_cnt` of zero, the counter steps once per tile, and `CtxtCtrl` values `0b01` and `0b11` behave identically. A non-zero `auto_ctxt_inc_xys_cnt` instead steps it at the end of a plane (see the plane counters below) and returns it to zero at each tile's end after `CtxtCtrl` `0b01` but not `0b11`. Each configuration state's counter starts at zero after reset and only `PACR` changes it, so code that relies on the counter should begin with a `PACR` that has `CtxtCtrl` of `0b00` or `0b10`. A `PACR` partway through a tile (after one with `Last` set and up to the next one with `Last` set) may use a different context from the tile's earlier `PACR`s: it reads that context's configuration, as any `PACR` does, while the open tile, like the [tile position](Packers/EdgeMasking.md#blackhole) used for edge masking, belongs to the packer and carries on. A context whose `L1_Dest_addr` or `Sub_l1_tile_header_size` differs from that of the tile's first `PACR` is a change of the tile's output address within the tile, with the rules above for those.

Context `Ctx` reads these fields:

|Fields|Context 0|Context 1|Context 2|Context 3|
|---|---|---|---|---|
|`L1_Dest_addr`, `In_data_format`, `Out_data_format`, `Exp_section_size`, `Sub_l1_tile_header_size`, `pack_dis_y_pos_start_offset`, `Downsample_mask`, `Pack_L1_Acc` and the other per-packer fields of `THCON_SEC0_REG1`|`THCON_SEC0_REG1_*`|`THCON_SEC0_REG8_*`|`THCON_SEC1_REG1_*`|`THCON_SEC1_REG8_*`|
|`pack_start_intf_pos`, `Pac_LF8_4b_exp`|`THCON_SEC0_REG1_*`|`THCON_SEC0_REG1_*`|`THCON_SEC1_REG1_*`|`THCON_SEC1_REG1_*`|
|`pack_reads_per_xy_plane` and the rest of `PACK_COUNTERS`|`PACK_COUNTERS_SEC0_*`|`PACK_COUNTERS_SEC1_*`|`PACK_COUNTERS_SEC2_*`|`PACK_COUNTERS_SEC3_*`|
|`pack_concat_mask`|`PACK_CONCAT_MASK_SEC0_*`|`PACK_CONCAT_MASK_SEC1_*`|`PACK_CONCAT_MASK_SEC2_*`|`PACK_CONCAT_MASK_SEC3_*`|
|`Pack_limit_address`, `Pack_fifo_size`|`THCON_SEC0_REG9_Pack_0_2_*`|`THCON_SEC0_REG9_Pack_1_3_*`|`THCON_SEC1_REG9_Pack_0_2_*`|`THCON_SEC1_REG9_Pack_1_3_*`|
|`Offset`, `ZOffset` (the `Dst` offset)|`DEST_TARGET_REG_CFG_PACK_SEC0_*`|`DEST_TARGET_REG_CFG_PACK_SEC1_*`|`DEST_TARGET_REG_CFG_PACK_SEC2_*`|`DEST_TARGET_REG_CFG_PACK_SEC3_*`|
|Edge-mask table selectors (see [edge masking](Packers/EdgeMasking.md#blackhole))|bits 1:0|bits 3:2|bits 5:4|bits 7:6|

`THCON_SEC0_REG8` and `THCON_SEC1_REG8` hold the same per-packer fields as a `REG1`, at the same bit positions, except that `Add_tile_header_size` and `pack_dis_y_pos_start_offset` sit at bits 17 and 18 of their third word (bits 22 and 23 in a `REG1`). Everything else the packer reads is shared by the four contexts, including the ADC strides (`PCK0_ADDR_CTRL_*`, `PCK0_ADDR_BASE_*`), `PCK_DEST_RD_CTRL`, the ReLU and format fields outside `THCON`, and the edge-mask tables, masks, mode and `PCK_EDGE_TILE_FACE_SET_SELECT_enable`.

#### Plane counters and automatic `Last`

The packer also counts the rows of each `PACR` into planes of `pack_per_xy_plane` rows and the planes into tiles of `pack_xys_per_tile` planes, and ends a tile when that many planes are done, as if the `PACR` that ends the last plane had `Last` set. A non-zero `pack_xys_per_tile` is `NonContractualBehavior`, like a non-zero `auto_ctxt_inc_xys_cnt`. Both counts belong to the packer, not to a configuration context, and are zero after reset:

```c
// At each PACR, before it runs, Ctx being its configuration context and NumRows its number of enabled read
// interfaces (1 for ZeroWrite with a ReadIntfSel of 0):
auto& PC = ConfigState.PACK_COUNTERS_SEC[Ctx];
uint9_t PlaneRows = PC.pack_per_xy_plane != 0 ? PC.pack_per_xy_plane : 256;
bool PlaneEnd = (uint9_t)(CurrentPacker.RowCount + NumRows) == PlaneRows;
uint7_t PlaneCount = CurrentPacker.PlaneCount;
bool Last = CurrentInstruction.Last;
if (PC.pack_xys_per_tile != 0) {
  NonContractualBehavior(); // No known usage
  if (CurrentInstruction.CtxtCtrl != 0b10 && PlaneEnd && PlaneCount + 1 == PC.pack_xys_per_tile) {
    Last = true; // automatic Last: the PACR ends the tile exactly as one with Last set would
  }
}
if (PC.pack_xys_per_tile == 0 || (CurrentInstruction.CtxtCtrl != 0b10 && Last)) {
  CurrentPacker.RowCount = 0; // a PACR with CtxtCtrl 0b10 clears both too, when its context's pack_xys_per_tile is 0
  CurrentPacker.PlaneCount = 0;
} else if (CurrentInstruction.CtxtCtrl != 0b10) {
  if (PlaneEnd) {
    CurrentPacker.RowCount = 0;
    CurrentPacker.PlaneCount += 1;
  } else {
    CurrentPacker.RowCount += NumRows;
  }
}
```

The rest of this page's `Last` is this `Last`, an automatic one included.

#### `RowPadZero`

`RowPadZero` pads the packed data with zero datums. Its low two bits say when an instruction pads, and its high bit says what: each row to 16 datums, or a running count of datums to a multiple of 16:

```c
uint3_t Rpz = CurrentInstruction.RowPadZero;
bool Pads;
switch (Rpz & 3) {
case 0: Pads = false; break;
case 1: Pads = true; break;
case 2: Pads = !CurrentInstruction.Concat || CurrentInstruction.Last; break; // a PACR with Last set always has Concat cleared
case 3: Pads = CurrentInstruction.Last; break;
}

if (Pads && !(Rpz & 4) && BytesPerDatum == 4 && FirstColumn >= 12) {
  // A row pad of 32-bit datums whose first datum is in column 12 or later: the instruction packs
  // nothing, neither its rows' datums nor their padding (see below).
  NonContractualBehavior();
  Pads = false;
}

// After each row the instruction packs (one per enabled read interface), D being the number of datums the row packed:
if (Pads && !(Rpz & 4) && D != 0) {
  CurrentPacker.PackZeroDatums(16 - D);
}

// After all of the instruction's rows:
if (Pads && (Rpz & 4)) {
  unsigned N = 0;
  if (CurrentPacker.RunningCount % 16 != 0) {
    N = 16 - CurrentPacker.RunningCount % 16;
  } else if (CurrentInstruction.Last && CurrentPacker.TileInputBytes % 128 == 0) {
    N = 128 / BytesPerDatum; // 32 datums of 32 bits, or 64 of the others
  }
  CurrentPacker.PackZeroDatums(N);
  CurrentPacker.RunningCount = 0;
}
```

With an ADC X range of 3 to 7, for example, each row packs its five datums and then eleven zeros. For a BFP output format, a row's datums occupy the first positions of its block and the zeros the rest. `RunningCount` counts every datum the packer has packed since reset or since the last padding to a multiple of 16, in every `PACR` and every tile, padding and the zero datums of `ZeroWrite` included, so it carries over from one tile to the next. `TileInputBytes` counts the datums of the tile so far, padding included, at `BytesPerDatum` each: 4 for an `In_data_format` of FP32, TF32 or INT32, and 2 for the others, a datum of an 8-bit or BFP format included.

The padding datums go through the rest of the packer as datums read from `Dst` with a value of zero would: they are converted to `Out_data_format`, and they count as part of the tile for the end-of-tile rules above (the completion of a 32-byte unit and the groups of 128 bytes). Padding does not change which `Dst` rows are read or the tile position used for edge masking.

`RowPadZero` works the same way with `ZeroWrite` (its zero datums are padded like datums from `Dst`, and count toward `RunningCount`) and with [downsampling](Packers/Downsampling.md#blackhole) (`D` is the number of datums the row keeps, and a row that keeps none is not padded). With a BFP `Out_data_format`, the padding datums are datums of the output's blocks like any others: a pad to a multiple of 16 from a count that already was one packs whole blocks of zeros, and on a `PACR` with `Last` set a pad that leaves the tile's last block part-filled is completed with the tile, as a downsampled tile's last block is (see [downsampling](Packers/Downsampling.md#blackhole)). A pad that leaves a block part-filled on a `PACR` with `Last` clear (possible only after packing other than whole rows, or after another context's non-BFP output) is `UnsupportedFunctionality` with no model. `BytesPerDatum` in the model is that of `In_data_format`, and `FirstColumn` the column of the first datum the row packs: the low four bits of channel 0's X, or with downsampling the first column the mask keeps. The row pad of 32-bit datums whose first datum is in column 12 or later is `NonContractualBehavior`: such an instruction packs nothing and leaves `RunningCount` as it was, and if it has `Last` set and packs nothing the tile ends as one whose last `PACR` keeps no datum under [downsampling](Packers/Downsampling.md#blackhole) does, with 128 bytes' worth of zero datums when `TileInputBytes` is a multiple of 128.

#### Output held until the next `PACR`

A `PACR` with `Last` clear, an `IntermediateFormat` of FP32 or INT32 and three or four enabled read interfaces (e.g. `ReadIntfSel` of `0b0111`, `0b1111` or `0`) keeps its output inside the packer until the next `PACR` starts, and until then the instruction counts as still being in the packer pipeline. A [`STALLWAIT`](STALLWAIT.md) on the same thread that waits for the packer (wait condition C3) between the two is therefore UndefinedBehavior: in practice it never finishes. Ending the sequence with a `PACR` that has `Last` set avoids it.

#### `Flush`

A `PACR` with `Flush` set is UndefinedBehavior on Blackhole if any `PACR` has run since reset: in practice the packer keeps writing copies of data it already packed to L1 past the tile and never becomes idle, so a later wait for the packer never finishes. This holds whatever the formats, read interfaces and tile state, including right after a `PACR` with `Last` set. Software ends tiles with `Last` instead.

#### Instruction fields

* `ReadIntfSel`: as above.
* `AddrMod`: used by the input address generator and the output address generator to manipulate ADC Y/Z values in preparation for the _next_ `PACR` instruction.
* `ZeroWrite`: used by the input address generator (to fetch datums from `/dev/null` rather than `Dst`). Nothing is read from `Dst`: every datum is packed as a zero read from `Dst` would be, so edge masking and ReLU have no effect on it, and the rest of the packer (format conversion, output address, the end of the tile, the `AddrMod` step) works as usual. The read interfaces are `ReadIntfSel` itself, not shifted by `StartRow & 3`, and each enabled one packs the datums of the ADC X range, as a row from `Dst` would. With `ZeroWrite`, a `ReadIntfSel` of `0` does not mean all four read interfaces: the instruction instead packs `(X + 1) / 16` rows, rounded up, where `X` is the low 13 bits of the X coordinate of the packer's channel 1 ADC (not its low four bits, and with `X + 1` also taken in 13 bits), and each of those rows packs the zero datums of the columns `XStart` to `X & 15`, as a row from `Dst` would, `XStart` being the low four bits of channel 0's X (none when `X & 15` is less than `XStart`). So with channel 0's X of 0 and `X + 1` a multiple of 16, it packs `X + 1` zero datums in rows of 16, each its own BFP block. The tile position used for edge masking advances on reads from `Dst`, so a `PACR` with `ZeroWrite` does not advance it, though one with `Last` set still restarts it.
* `OvrdThreadId`: used by the input address generator and the output address generator to determine which ADC is in use (see `AddrCntContext`). Setting it is `NonContractualBehavior` with an `AddrCntContext` of `0`, `1` or `2`, and `UnsupportedFunctionality` with `3`.
* `Concat`: if [compression](../../WormholeB0/TensixTile/TensixCoprocessor/Packers/Compression.md) is enabled, setting this to `true` causes the _next_ `PACR` instruction to continue the current compression row rather than starting a new compression row. If compression is disabled, then there is no inherent concept of compression row, and this field only has an effect via `RowPadZero`.
* `Flush`: `UnsupportedFunctionality`, and UndefinedBehavior after any earlier `PACR` (see above).
* `Last`: used by the output address generator (flushes the output buffers sitting before L1 and causes the _next_ `PACR` instruction to start at fresh output addresses).
* `DstAccessMode`: selects the strided `Dst` read mode, in which the enabled read interfaces read rows 8 apart (16 apart with `DEST_ACCESS_CFG_remap_addrs`) rather than adjacent rows; see above.
* `RowPadZero`: pads the packed data with zeros, every row or up to the next multiple of 16 datums; see above. A non-zero value is `NonContractualBehavior`, except for a pad that leaves a BFP block part-filled on a `PACR` with `Last` clear, which is `UnsupportedFunctionality`.
* `CfgContext`, `CtxtCtrl`: select the configuration context; see above. A non-zero value of either is `NonContractualBehavior`, except for a `CtxtCtrl` of `0b10` with `ZeroWrite` and `Last` set, which is `UnsupportedFunctionality`.
* `AddrCntContext`: with `OvrdThreadId` set, the instruction uses the ADCs of thread `AddrCntContext` (0, 1 or 2) rather than those of the issuing thread. With `OvrdThreadId` clear it has no effect. A non-zero value is `NonContractualBehavior`, except for `3` with `OvrdThreadId` set, which is `UnsupportedFunctionality`.

A lot of [backend configuration fields](BackendConfiguration.md) are consumed by the various stages in the packer pipeline. Some of those fields are sampled when the `PACR` instruction starts, with that sampled value consistently used throughout the lifetime of the instruction. Other fields are sampled when _some_ `PACR` instruction starts: if there are multiple `PACR` instructions in-flight, they will observe the value of these configuration fields as they were when _one_ of the in-flight instructions started. Finally, some fields are sampled at an unspecified point during the lifetime of a `PACR` instruction.

A `PACR` starts when the packer accepts it from its thread, and the thread issues nothing after the `PACR` until then, so a configuration write that comes after a `PACR` in the same thread (e.g. [`WRCFG`](WRCFG.md)) never changes what that `PACR` samples when it starts, even with many `PACR`s queued for a busy packer. `THCON_SEC0_REG1_L1_Dest_addr`, `DEST_TARGET_REG_CFG_PACK_SEC0_Offset`, `PCK0_ADDR_CTRL_XY_REG_0_Ystride` and `THCON_SEC0_REG1_Pack_L1_Acc` are sampled when the `PACR` starts, so software can point the packer at its next tile straight after the previous tile's `PACR`s. Moving the output address through the ADCs needs no wait either: a [`SETADC`](SETADC.md) of channel 1's `Y` right after a `PACR` with `Last`, or an `AddrMod` stepping channel 1's `Y` between two `PACR`s of a tile (which then keeps or moves the tile as described above), packs the same while the previous `PACR` is still in the packer as after waiting for it. The edge masks (`PCK_EDGE_OFFSET_SEC0_mask` and the rest), the ReLU configuration (`STACC_RELU_ApplyRelu`, `STACC_RELU_ReluThreshold`), `ALU_ROUNDING_MODE_Gasket_srnd_en`, and `ALU_FORMAT_SPEC_REG_Dstacc_val` with its override `ALU_FORMAT_SPEC_REG_Dstacc_override` are only read as the data goes through the packer, so a write that changes them while a `PACR` is still in the packer makes that `PACR`'s output `UnpredictableValue`: the datums it has yet to read get the new value (the last one or two `PACR`s with an idle packer, more with a backlog). Before writing them, wait for the packer, e.g. with a `STALLWAIT` with block mask B7 and condition C3. A RISCV store to `Config` doesn't wait for the thread's earlier instructions (see [RISCV writes to `Config`](BackendConfiguration.md#riscv-writes-to-config)): a store from RISCV B right after it pushed `PACR`s that were still waiting for a busy packer changed what they sampled when they started.
