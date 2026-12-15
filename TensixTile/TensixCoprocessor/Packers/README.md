# Packers

This page describes Wormhole and Blackhole, but for its [Quasar](#quasar) section.

There are four packers per Tensix Coprocessor on Wormhole; Blackhole has a single packer with four `Dst` read interfaces in their place (see [`PACR`](../PACR.md)). Each packer has a pipeline which looks like:

![](../../../Diagrams/Out/PackerPipeline.svg)

In its most basic configuration, with all optional features disabled, each packer just moves [a contiguous range of datums from `Dst`](InputAddressGenerator.md) to [a contiguous range of L1](OutputAddressGenerator.md). Various optional features can then be added on:
* [Format conversions](FormatConversion.md) (early, or late, or both).
* [Edge masking](EdgeMasking.md), to replace some datums with zero or with -∞.
* [ReLU](ReLU.md), to replace negative datums with zero, and optionally also either clamp large datums or replace small datums with zero.
* [Exponent histogramming](ExponentHistogram.md), to determine the maximum exponent and exponent distribution of datums.
* [Exponent thresholding](ExponentThresholding.md), to replace values close to zero with zero.
* [Downsampling](Downsampling.md), to select a non-contiguous range of datums from `Dst`.
* [Compression](Compression.md), to allow data containing lots of zeroes to take up less space in L1 (though attempting to compress data which _doesn't_ contain lots of zeroes will instead cause it to take up _more_ space in L1).
* [Accumulation](Accumulation.md), to perform `L1 += Datum` rather than `L1 = Datum`.

On Wormhole, it is usually the case that all four packers are instructed at once, each one moving a distinct range of `Dst` to a distinct range of L1. The packers work through their instructions independently of one another, and their writes to L1 are not ordered among packers: if two packers' ranges of L1 overlap, which packer's data L1 ends up holding where they overlap depends on timing, even when the later `PACR` instruction gives the work to the other packer. Software wanting a defined result should give each packer its own range of L1, or use `STALLWAIT` to wait for the first packer to finish before giving the second its work.

## Instructions

The [`PACR`](../PACR.md) instruction is used to give work to between one and four packers (on Blackhole, to between one and four of its packer's read interfaces), or to flush the output buffers sitting just before L1. The [`PACR_SETREG`](../PACR_SETREG.md) instruction can be used to write to a small region of address space, with the write sequenced with other `PACR` / `PACR_SETREG` instructions: per the "Register Write" block in the pipeline diagram, the write will occur _after_ all earlier `PACR` instructions have completed all of their late format conversions. At most one of these instructions can be started per cycle. For both of these instructions, the issuing Tensix thread will be blocked until the packers referenced by the instruction have _accepted_ the work, and then the thread can proceed on to its next instruction. To wait for the packers to have finished the work, use `STALLWAIT`.

## State

Each packer keeps the following state between instructions. Instruction descriptions call the packer an instruction runs on `CurrentPacker`.

```c
struct PackerMetadata {
  uint16_t TileSize;
  uint32_t AllZeroFlags;
};

struct Packer {
  // Tile sizes and compression flags (see TDMA-RISC)
  uint16_t LastTileSize;               // Of the last tile the packer finished
  uint2_t LastThread;                  // The thread whose PACR finished that tile
  uint16_t AccTileSize[3] = {0, 0, 0}; // Indexed by thread
  uint32_t AllZeroFlags;               // Of the last tile (see Compression)
  Fifo<PackerMetadata> MetadataFIFO;
  uint16_t l1_dest_addr_offset = 0;    // See OutputAddressGenerator
  // Exponent histogram (see ExponentHistogram)
  uint8_t ExponentHistogram[32];
  uint8_t ExponentHistogramMaxExponent;
  // Edge masking (see EdgeMasking)
  struct TilePositionGenerator TilePositionGenerator;
  uint16_t EdgeMask;                   // Wormhole
  // Configuration contexts (Blackhole PACR)
  uint2_t ContextCounter[2] = {0, 0};  // Blackhole only; indexed by configuration state
  // Packers[i].Config[StateID] names packer i's configuration fields, Config[StateID].Packers[i]
  // (see BackendConfiguration); it is not state of its own.
};
Packer Packers[4];
```

## Quasar

On Quasar, there are two packers, and they work differently from Wormhole's and Blackhole's: there is no single `PACR` instruction, and there are no ADCs, configuration contexts or `PACR_SETREG`, and no compression, downsampling or exponent histogram. Instead, each pack names a [buffer descriptor](../BufferDescriptors.md), which says where its tiles lie in L1 and their format and shape; finds its register rows and its place in L1 from its packer's [address counters](../ADCs.md#quasars-address-counters) plus the instruction's own indices; and is one of several instruction forms, each with an opcode per packer:

|Packer|Reads|
|---|---|
|0|`Dst`|
|1|[`SrcS`](../SrcS.md)|

|Form|`Dst` (packer 0)|`SrcS` (packer 1)|
|---|---|---|
|Tile|`PACR0_TILE` (0x0F)|`PACR1_TILE` (0x2C)|
|Tile, incrementing|`PACR0_TILE_INC` (0x19)|`PACR1_TILE_INC` (0x2D)|
|Face|`PACR0_FACE` (0x1F)|`PACR1_FACE` (0x2E)|
|Face, incrementing|`PACR0_FACE_INC` (0x20)|`PACR1_FACE_INC` (0x2F)|
|Row|`PACR0_ROW` (0x2A)|`PACR1_ROW` (0x3B)|
|Row, incrementing|`PACR0_ROW_INC` (0x2B)|`PACR1_ROW_INC` (0x6E)|

Three more instructions name their packer in a field: `PACR_STRIDE` (0x1D) writes four rows to one tile in L1, a configured stride apart, `PACR_UNTILIZE` (0x42) writes one tile from `Dst` to L1 row-major, on packer 0 only, and `RV_PACR` (0x35) takes its buffer and addresses from GPRs. The instructions themselves are not described here yet.

A pack reads its buffer descriptor, its packer's configuration and `FMT_CTRL` when it enters the packer, so a configuration write that lands while an earlier pack waits does not affect that pack. It forms its addresses and steps its packer's address counters, then waits for its rows: packer 0 for the `Dst` bank its rows are in to be the packer's ([`Dst`](../Dst.md)), packer 1 for its `SrcS` bank to be handed to it ([`SrcS`](../SrcS.md)). It reads each datum (a `Dst` row whose zero flag is set reads as zero), applies the exponent threshold, ReLU and edge mask, converts it from the packer's register format to the descriptor's format, and writes it to L1, or with `L1_ACC` adds it to what L1 holds. With `ClrDatValid` set, it then sets its packer's three `Src` address counters to zero and hands its rows back: packer 0 by marking its read as the last of its `Dst` bank, packer 1 by handing its `SrcS` bank back to the Vector Unit. The configuration fields of packer `p` (0 or 1) are named `THCON_PACKER<p>_REG0_...` through `THCON_PACKER<p>_REG3_...`; among them, `THCON_PACKER<p>_REG0_IN_DATA_FORMAT` is the register format, as an 8-bit [format code](../BufferDescriptors.md#format-codes).

The packers' writes to L1 are not all ordered. A packer's tile and face forms (and `RV_PACR`'s tile packs) keep the order of their instructions among themselves, and so do its row forms, but its row forms against its tile and face forms, its `PACR_STRIDE`s and `PACR_UNTILIZE`s against any of its packs, each other included, and one packer against the other, are not ordered: where two such packs write the same bytes of L1, which pack's data L1 ends up holding there depends on timing. Software wanting a defined result should use [`STALLWAIT`](../STALLWAIT.md) with block bit B2 on C4 (packer 0) or C5 (packer 1) to wait for the first pack to finish before issuing the second.
