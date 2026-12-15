# Downsampling

This document describes Wormhole and Blackhole.

## Wormhole

Downsampling functionality can be used to pack a non-contiguous range of input datums. Setting `Downsample_mask` to anything other than `0` is `NonContractualBehavior` (no known usage). The functionality is enabled by setting `Downsample_mask` to a value _other_ than `0` or `0xffff`, at which point a vector-compress operation (in the style of RISC-V Vector `vcompress.vm` or AVX512 `vpcompressd`) is performed on each group of 16 input datums. To downsample more aggressively than 16:1, or to downsample with a repeating pattern length other than 2/4/8/16 datums, then multiple consecutive pack instructions need to be used (and the output not flushed between packs).

### Functional model

```c
uint1_t StateID = ThreadConfig[CurrentThread].CFG_STATE_ID_StateID;
uint16_t mask = CurrentPacker.Config[StateID].Downsample_mask;
if (mask != 0) NonContractualBehavior(); // No known usage
if (mask == 0) mask = 0xffff;
for (unsigned i = 0; i < CurrentPacker.InputNumDatums; ++i) {
  auto Datum = CurrentPacker.FetchInputDatum(CurrentPacker.InputSourceAddr + i * CurrentPacker.InputSourceStride, i == 0);
  if (mask & 1) {
    CurrentPacker.ProcessInputDatum(Datum);
  } else {
    // Datum is discarded
  }
  mask = (mask << 15) | (mask >> 1); // Rotate mask right by one position
}
```

The datums are counted from the first datum of the `PACR`'s input (channel 0's X), whatever its position within its 16-byte word, and the count starts over at each `PACR`. Discarded datums are still read from `Dst`, so the tile position generator and the [edge masks](EdgeMasking.md) go on as without downsampling. Only the processed datums are the packer's input when the tile ends: its last 16-byte word is completed with zero datums as usual (see [`OutputAddressGenerator`](../../../WormholeB0/TensixTile/TensixCoprocessor/Packers/OutputAddressGenerator.md)).

A `PACR` with `Last` whose final 16-byte word of input from `Dst` contributes no processed datum, when the packer's input for the tile so far is a whole number of 16-byte words (or none), adds one more 16-byte word of input, every datum zero (4, 8 or 16 zero datums by the size of an `In_data_format` datum, each converted to `Out_data_format`). This is `NonContractualBehavior`: software should end a downsampled tile with a `PACR` whose last word keeps a datum.

`Downsample_rate` does not change which datums are processed. When it is not `0`, it changes each datum's edge mask bit (see [edge masking](EdgeMasking.md)): the mask of the datum's 16-byte word is widened, each of its bits covering two columns of `Dst` at a `Downsample_rate` of `1` and four at any other nonzero value, a 16-bit part of the widened mask is picked by the packer's `XPos` counter, and the result is ANDed with `Downsample_mask`, all by `Dst` column:

```c
// For each datum, Column being its column in Dst and EdgeMask the edge mask of its 16-byte word:
if (Rate != 0) {
  unsigned Src = Rate == 1 ? Column / 2 + 8 * (XPos & 1) : Column / 4 + 4 * XPos;
  EdgeMaskBit = ((EdgeMask >> Src) & 1) && ((Downsample_mask >> Column) & 1);
}

// Each packer's XPos is the value it had when the PACR started; it then steps once per PACR the packer takes (one
// with Flush included), and only reset clears it:
XPos = Rate == 1 ? (XPos == 1 ? 0 : XPos + 1) : Rate == 2 ? (XPos + 1) & 3 : 0;
```

So with a `Downsample_mask` of `0` every datum is packed as a zero, and with every `PCK_EDGE_OFFSET_SEC` mask all ones each datum's edge mask bit is the `Downsample_mask` bit of its column. A nonzero `Downsample_rate` of `1` or `2` also makes the tile position generator take two or four times as many 16-byte words per row of 16-bit or 8-bit datums (see [edge masking](EdgeMasking.md)).

A `PACR` with `ZeroWrite` keeps and discards its zero datums the same way. With a BFP `Out_data_format`, the processed datums form the BFP blocks 16 at a time, as datums do without downsampling.

## Blackhole

Downsampling packs a non-contiguous selection of the datums of each row a [`PACR`](../../../BlackholeA0/TensixTile/TensixCoprocessor/PACR.md) reads from `Dst`, in the style of a vector compress (RISC-V Vector `vcompress.vm`, AVX512 `vpcompressd`). It is configured per [configuration context](../../../BlackholeA0/TensixTile/TensixCoprocessor/PACR.md#configuration-contexts) by `THCON_SEC0_REG1_Downsample_mask` (16 bits) and `THCON_SEC0_REG1_Downsample_rate` (3 bits), and their copies in `THCON_SEC0_REG8`, `THCON_SEC1_REG1` and `THCON_SEC1_REG8` for contexts 1 to 3. Setting either to anything other than `0` is `NonContractualBehavior` (no known usage); the rest of this page describes what the hardware does.

Downsampling is enabled when `Downsample_mask` is neither `0` nor `0xffff`. Each row the `PACR` reads (one per enabled read interface) then keeps, of the datums in its ADC X range, those whose mask bit is set, the mask being counted from the X start: bit `j` of the mask selects the datum in column `XStart + j`, and mask bits that would select a column past the X end select nothing. The kept datums are packed densely, in column order, and everything else about the `PACR` is as usual: the rows follow one another, and the `PACR`s of a tile follow one another, with no gap. A `PACR` with `ZeroWrite` keeps its zero datums the same way. To downsample more aggressively than 16:1, or with a pattern that repeats other than every 2, 4, 8 or 16 datums, use several `PACR` instructions with different X ranges.

The kept datums alone are the tile's input: the completion of a tile's last 32-byte unit (or, for 8-bit datums, its last row), the 128-byte groups of the conversions that use them, and the datum count behind a converted tile's address change (all in [`PACR`](../../../BlackholeA0/TensixTile/TensixCoprocessor/PACR.md)) count only kept datums. A `PACR` with `Last` that keeps no datum at all ends a tile whose input so far is a multiple of 128 bytes (counting a datum of an 8-bit or BFP format as 2 bytes, and including a tile with no input at all) with 128 bytes' worth of zero datums (32 datums of 32 bits, or 64 of the others), in the output format; after any other input it adds nothing beyond the usual end of the tile. This is `NonContractualBehavior`: software should not issue a `PACR` with `Last` that keeps no datum.

[Edge masks](EdgeMasking.md#blackhole) apply to the datums by their column in `Dst`, before the datums are dropped.

`Downsample_rate` does not change which datums are kept. When it is not `0`, it changes each datum's edge mask bit: the row's edge mask is widened, each of its bits covering two columns of `Dst` at a `Downsample_rate` of `1` and four at any other nonzero value, the row's `XPos` picks a 16-bit part of the widened mask, and the result is ANDed with `Downsample_mask`, all by column in `Dst` (not counted from the X start). So with a `Downsample_mask` of `0` every datum of the X range is packed as a zero, and with every `PCK_EDGE_OFFSET_SEC` mask all ones each datum's edge mask bit is the `Downsample_mask` bit of its own column. A nonzero `Downsample_rate` also changes which tile row each row's edge mask comes from and how often the tile position generator advances (see [edge masking](EdgeMasking.md#blackhole)).

`XPos` comes from a counter in the packer, which is 0 after reset and after every `PACR` with `Last` set. For the `k`'th enabled read interface of a `PACR` (counting only enabled interfaces, from zero), `XPos = DsXPos(Counter, k)`; after the `PACR` (one with `ZeroWrite` too, counting the read interfaces of its `ReadIntfSel`), `Counter = DsXPos(Counter, NumEnabled % 4)`:

```c
uint2_t DsXPos(uint2_t Counter, unsigned k) {
  uint2_t s = (Counter + k) & 3;
  if (Rate == 1) return s == 2 ? 0 : s;
  if (Rate == 2) return s;
  return 0;
}
```

### Functional model

Where a `PACR` packs the datums of one row (`CurrentPacker.ReadDstRow(Row)` in [`PACR`](../../../BlackholeA0/TensixTile/TensixCoprocessor/PACR.md), and [`EdgeMasking`](EdgeMasking.md#blackhole)), with `XPos` as above:

```c
// Context Ctx's Downsample_mask and Downsample_rate: those of THCON_SEC0_REG1 for context 0, THCON_SEC0_REG8 for
// context 1, THCON_SEC1_REG1 for context 2 and THCON_SEC1_REG8 for context 3.
uint16_t DownsampleMask(uint2_t Ctx);
uint3_t DownsampleRate(uint2_t Ctx);

// Row is read by the k'th enabled read interface; XStart and XEnd are the ADC X range.
void ReadDstRowDownsampled(unsigned Row, unsigned k, unsigned XStart, unsigned XEnd) {
  uint2_t Ctx = PacrConfigContext();
  uint16_t Mask = DownsampleMask(Ctx);
  uint3_t Rate = DownsampleRate(Ctx);
  bool Enabled = Mask != 0 && Mask != 0xffff;
  uint16_t EdgeMask = RowEdgeMask(k); // for columns 8 to 15 of a 32-bit row, as of the PACR's second read
  if (Rate != 0) {
    uint16_t Wide = 0;
    for (unsigned X = 0; X < 16; ++X) {
      unsigned Src = Rate == 1 ? X / 2 + 8 * (XPos & 1) : X / 4 + 4 * XPos;
      Wide |= ((EdgeMask >> Src) & 1) << X;
    }
    EdgeMask = Wide & Mask;
  }
  for (unsigned X = XStart; X <= XEnd; ++X) {
    if (Enabled && !((Mask >> (X - XStart)) & 1)) continue; // Datum discarded
    bool Keep = (EdgeMask >> X) & 1;
    CurrentPacker.PackDatum(Keep ? CurrentPacker.ReadDstDatum(Row, X) : 0);
  }
}
```

### Other `PACR` fields

`RowPadZero` pads each row after the datums it keeps (`D` in [`PACR`](../../../BlackholeA0/TensixTile/TensixCoprocessor/PACR.md#rowpadzero) is the number kept), and a row that keeps no datum is not padded. A `PACR` with `ZeroWrite` and a `ReadIntfSel` of `0` keeps, of each of its rows, the zero datums the mask selects, counted from the row's X start, as for any other row. With a BFP `Out_data_format`, the kept datums form the BFP blocks 16 at a time in the order they are packed, a block spanning rows and `PACR`s. At the tile's end, the zero datums of the usual end-of-tile rules ([`PACR`](../../../BlackholeA0/TensixTile/TensixCoprocessor/PACR.md): the completion of an 8-bit row or a 32-byte unit, the groups of 128 bytes, and the 128 bytes' worth of a `PACR` with `Last` that keeps no datum) join the blocks as datums do, and then a part-filled last block is completed with zero datums, which do not count as the tile's input.
