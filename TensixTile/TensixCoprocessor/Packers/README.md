# Packers

This document describes Wormhole and Blackhole.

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
