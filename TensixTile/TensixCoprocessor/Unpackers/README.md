# Unpackers

On Wormhole and Blackhole, there are two unpackers per Tensix Coprocessor. Unpacker 0 moves data from L1 to `Dst` or `SrcA`, meanwhile unpacker 1 moves data from L1 to `SrcB`. The two unpackers are mostly separate, though they have a few parts in common at the start of their pipeline. The combined pipeline diagram showing both is:

![](../../../Diagrams/Out/UnpackerPipeline.svg)

In its most basic configuration, with all optional features disabled, an unpacker just moves a contiguous range of datums from `L1` to a contiguous range of `Dst` or `SrcA` or `SrcB`. Various optional features can then be added on:
* [Format conversions](../../../WormholeB0/TensixTile/TensixCoprocessor/Unpackers/FormatConversion.md), which notably includes converting BFP data to FP16 or BF16.
* [Decompression](#decompression), to allow data containing lots of zeroes to take up less space in L1 (though attempting to compress data which _doesn't_ contain lots of zeroes will instead cause it to take up _more_ space in L1).
* [Upsampling](#upsampling), to either insert a fixed number of zeroes after each datum, or skip a fixed number of output positions after each datum.
* Only when writing to `SrcA`: X/Y transposition.

This page describes Wormhole and Blackhole, but for its [Quasar](#quasar) section.

## Instructions

The primary instruction for using an unpacker is:
* [`UNPACR` (Move datums from L1 to `SrcA` or `SrcB` or `Dst`)](../UNPACR_Regular.md)

Several secondary instructions also exist:
* [`UNPACR` (Increment context counter)](../UNPACR_IncrementContextCounter.md)
* [`UNPACR` (Flush unpacker decompression row start cache)](../UNPACR_FlushCache.md)
* [`UNPACR_NOP` (Set `SrcA` or `SrcB` to zero, sequenced with UNPACR)](../../../WormholeB0/TensixTile/TensixCoprocessor/UNPACR_NOP_ZEROSRC.md)
* [`UNPACR_NOP` (Give `SrcA` or `SrcB` banks to Matrix Unit, sequenced with UNPACR)](../../../WormholeB0/TensixTile/TensixCoprocessor/UNPACR_NOP_SETDVALID.md)
* [`UNPACR_NOP` (MMIO register write sequenced with UNPACR)](../../../WormholeB0/TensixTile/TensixCoprocessor/UNPACR_NOP_SETREG.md)
* [`UNPACR_NOP` (MMIO register write to Overlay `STREAM_MSG_DATA_CLEAR_REG_INDEX`, sequenced with UNPACR)](../../../WormholeB0/TensixTile/TensixCoprocessor/UNPACR_NOP_OverlayClear.md)
* [`UNPACR_NOP` (Occupy Unpacker for one cycle)](../../../WormholeB0/TensixTile/TensixCoprocessor/UNPACR_NOP_Nop.md)

## Decompression

If decompression is enabled, every datum is augmented with a four-bit counter specifying how many zeroes appear _before_ that datum.

See [packer compression](../../../WormholeB0/TensixTile/TensixCoprocessor/Packers/Compression.md#in-memory--on-disk-format) for a description of the in-memory / on-disk format. Unpackers can consume this compressed format, perform decompression, and emit decompressed data to `Dst` / `SrcA` / `SrcB`.

To perform decompression during unpacking, one of `ConfigState.THCON_SEC[WhichUnpacker].Disable_zero_compress_cntx[WhichContext]` or `ConfigDescriptor.IsUncompressed` needs to be set to `false` (which one depends on the value of `MultiContextMode`; see the [`UNPACR` functional model](../UNPACR_Regular.md#functional-model) for details).

If decompressing, then an unpacker will consume both a datum stream and an RLE stream: the RLE stream specifies how many zeros to insert before every datum (which can be between 0 and 15). It expects these two streams to be interleaved in L1: 32 datums, then 32 RLE values, then 32 datums, then 32 RLE values, and so forth.

If decompressing, then the input address generator is also modified: it will consume either one or two row start indices from the `RSI` array produced by the packer. To aid sequential unpack instructions which consume adjacent compressed data, unpackers maintain a little cache of RSI data.

## Upsampling

Upsampling functionality can be used to either insert a fixed number of zeroes after each datum, or skip a fixed number of output positions after each datum. As per the [`UNPACR` functional model](../UNPACR_Regular.md#functional-model), it is configured via `Upsample_rate` and `Upsample_and_interleave`, with the possible behaviors being:

|`Upsample_rate`|`Upsample_and_interleave`|Behavior|
|---|---|---|
|`0`|Any|No upsampling|
|`1`|`false`|Insert one zero datum after every datum|
|`2`|`false`|Insert two zero datums after every datum|
|`3`|`false`|Insert four zero datums after every datum|
|`1`|`true`|Skip one output position after every datum|
|`2`|`true`|Skip two output positions after every datum|
|`3`|`true`|Skip four output positions after every datum|

## Quasar

On Quasar, there are three unpackers, and they work differently from Wormhole's and Blackhole's: there is no single `UNPACR` instruction, and there are no ADCs or configuration contexts. Instead, each unpack names a [buffer descriptor](../BufferDescriptors.md), which says where its tiles lie in L1 and their format and shape; finds its tile, face and row from its unpacker's [address counters](../ADCs.md#quasars-address-counters) plus the instruction's own indices; and is one of several instruction forms, each with an opcode per target:

|Unpacker|Writes|
|---|---|
|0|`SrcA`, or `Dst` with the `UNPACR_DEST_` forms, or the sparsity metadata of `SrcB` with `UNPACR_TILE_MISC`|
|1|`SrcB`|
|2|[`SrcS`](../SrcS.md)|

|Form|`SrcA` (unpacker 0)|`SrcB` (unpacker 1)|`SrcS` (unpacker 2)|`Dst` (unpacker 0)|
|---|---|---|---|---|
|Tile|`UNPACR0_TILE` (0x3C)|`UNPACR1_TILE` (0x5F)|`UNPACR2_TILE` (0x9B)|`UNPACR_DEST_TILE` (0xAC)|
|Tile, incrementing|`UNPACR0_TILE_INC` (0x44)|`UNPACR1_TILE_INC` (0x69)|`UNPACR2_TILE_INC` (0x9C)|`UNPACR_DEST_TILE_INC` (0xAD)|
|Face|`UNPACR0_FACE` (0x47)|`UNPACR1_FACE` (0x6A)|`UNPACR2_FACE` (0x9D)|`UNPACR_DEST_FACE` (0xAE)|
|Face, incrementing|`UNPACR0_FACE_INC` (0x3F)|`UNPACR1_FACE_INC` (0x6B)|`UNPACR2_FACE_INC` (0x9E)|`UNPACR_DEST_FACE_INC` (0xAF)|
|Row|`UNPACR0_ROW` (0x4B)|`UNPACR1_ROW` (0x6C)|`UNPACR2_ROW` (0x9F)|`UNPACR_DEST_ROW` (0xA7)|
|Row, incrementing|`UNPACR0_ROW_INC` (0x4C)|`UNPACR1_ROW_INC` (0x6D)|`UNPACR2_ROW_INC` (0xA8)|`UNPACR_DEST_ROW_INC` (0x65)|
|Eight rows, strided in L1|`UNPACR0_STRIDE` (0x6F)|`UNPACR1_STRIDE` (0xAA)|`UNPACR2_STRIDE` (0x4E)|`UNPACR_DEST_STRIDE` (0xBD)|

Four more instructions name their unpacker in a field: `UNPACR_TILIZE` (0xBE) reads a row-major tensor and writes one tile, `UNPACR_TILE_MISC` (0xBF) broadcasts rows or writes a tile with set stride, `UNPACR_NOP` (0x43) clears a bank or hands it on in sequence with the unpacker's other work, and `RV_UNPACR` (0x39) takes its buffer and addresses from GPRs. The instructions themselves are not described here yet.

An unpack reads its buffer descriptor and its unpacker's configuration when it enters the unpacker, so a configuration write that lands while an earlier unpack waits does not affect that unpack. It forms its addresses and steps its unpacker's address counters, waits for the bank it writes to be its unpacker's ([`SrcA` and `SrcB`](../SrcASrcB.md), [`Dst`](../Dst.md), [`SrcS`](../SrcS.md)), converts each datum from the descriptor's format to the unpacker's register format, and writes it. With `SetDatValid` set, it then hands the bank to the unit that reads it, and sets its unpacker's three `Dst` address counters to zero, so that the next bank starts at its first row. The configuration fields of unpacker `u` (from 0 to 2) are named `THCON_UNPACKER<u>_REG0_...` and `THCON_UNPACKER<u>_REG1_...`; among them, `THCON_UNPACKER<u>_REG0_OUT_DATA_FORMAT` is the register format, as an 8-bit [format code](../BufferDescriptors.md#format-codes).
