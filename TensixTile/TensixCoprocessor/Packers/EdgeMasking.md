# Edge Masking

This document describes Wormhole and Blackhole, but for its [Quasar](#quasar) section.

## Wormhole

Edge masking is performed on datums coming from `Dst`, which can selectively replace datums with 0 or with -∞, based on their _position_ within `Dst`. This can be useful when manipulating tiles smaller than 16x16 which have been padded up to 16x16: that padding can be forced back to 0 or to -∞ as part of a pack operation.

### Functional model

```c
uint1_t StateID = ThreadConfig[CurrentThread].CFG_STATE_ID_StateID;
auto& ConfigState = Config[StateID];

Datum FetchFromDst(uint32_t PackerIndex, uint32_t addr, bool FirstOfPacr) {
  auto& Packer = Packers[PackerIndex];
  auto& TPG = Packer.TilePositionGenerator;
  uint4_t InFmt = Packer.Config[StateID].In_data_format;
  uint32_t DatumsPerWord = (InFmt & 3) == 0 ? 4 : (InFmt & 3) == 1 ? 8 : 16; // A 16-byte word of Dst
  if (FirstOfPacr || addr % DatumsPerWord == 0) {
    // Each 16-byte word of Dst that the packer reads, even partly, gets the edge mask in effect
    // as it is read, and steps the tile position generator once.
    uint2_t b;
    if (ConfigState.PCK_EDGE_TILE_FACE_SET_SELECT_enable) {
      uint32_t Z = Config.DEST_TARGET_REG_CFG_PACK_SEC[PackerIndex].ZOffset + TPG.Z;
      uint2_t a = (ConfigState.PCK_EDGE_TILE_FACE_SET_SELECT_select >> (2 * PackerIndex)) & 3;
      b = ConfigState.TILE_FACE_SET_MAPPING[a].face_set_mapping[Z & 0xf];
    } else {
      b = (ConfigState.PCK_EDGE_TILE_ROW_SET_SELECT_select >> (2 * PackerIndex)) & 3;
    }
    uint2_t c = ConfigState.TILE_ROW_SET_MAPPING[b].row_set_mapping[TPG.Y & 0xf];
    Packer.EdgeMask = ConfigState.PCK_EDGE_OFFSET_SEC[c].mask;
    TPG.Advance(InFmt);
  }

  uint10_t Row = addr >> 4;
  uint4_t Column = addr & 0xf;
  if (Packer.EdgeMask.Bit[Column]) {
    if (ConfigState.PCK_DEST_RD_CTRL_Read_32b_data) {
      // NB: Row will be reduced from 10 bits to 9
      return EarlyFormatConversion(Dst32b[Row][Column]); // As SelectEarlyConversion() picks (see format conversion)
    } else {
      return EarlyFormatConversion(Dst16b[Row][Column]);
    }
  } else if (ConfigState.PCK_EDGE_MODE_mode) {
    return -INFINITY;
  } else {
    return 0;
  }
}
```

The tile position generator referenced in the above is:
```c
struct TilePositionGenerator {
  uint32_t X = 0;
  uint32_t Y = 0;
  uint32_t Z = 0;

  void Advance(uint4_t InFmt) { // Once per 16-byte word of Dst
    uint1_t StateID = ThreadConfig[CurrentThread].CFG_STATE_ID_StateID;
    auto& ConfigState = Config[StateID];
    uint32_t WordsPerRow = InFmt in {FP32, TF32, INT32} ? 4 : InFmt in {FP16, BF16} ? 2 : 1; // INT16 is 1
    uint3_t Rate = ConfigState.THCON_SEC0_REG1_Downsample_rate; // of this packer's register section; see Downsampling
    if (WordsPerRow != 4 && Rate == 1) WordsPerRow *= 2;
    if (WordsPerRow != 4 && Rate == 2) WordsPerRow *= 4;
    uint32_t ReadsPerXYPlane = ConfigState.PACK_COUNTERS_SEC[PackerIndex].pack_reads_per_xy_plane;
    if (ReadsPerXYPlane == 0 || ReadsPerXYPlane > 16) NonContractualBehavior(); // No known usage
    if (ReadsPerXYPlane == 0) ReadsPerXYPlane = 256; // The count is 8 bits wide

    X += 1;
    if (X == WordsPerRow) {
      X = 0;
      if (ConfigState.PACK_COUNTERS_SEC[PackerIndex].pack_yz_transposed) {
        UnsupportedFunctionality(); // No known usage
        Z += 1;
        if (Z == ReadsPerXYPlane) {
          Z = 0;
          Y += 1;
        }
      } else {
        Y += 1;
        if (Y == ReadsPerXYPlane) {
          Y = 0;
          Z += 1;
        }
      }
    }
  }
};
```

On Wormhole, a pack instruction with `Last` set does not reset the tile position generator: `X`, `Y` and `Z` run on from one tile to the next, `Y` wrapping to 0 at `pack_reads_per_xy_plane` as above. A tile whose number of rows is not a multiple of `pack_reads_per_xy_plane` therefore leaves the next tile starting partway through `TILE_ROW_SET_MAPPING`. On Blackhole, the first pack instruction after one with `Last` set starts the tile position generator again from position 0.

To use the same `EdgeMask` for all rows of `Dst`, regardless of the tile position generator, set all four of `PCK_EDGE_OFFSET_SEC[c].mask` to the same value.

## Blackhole

Edge masking is performed on datums coming from `Dst`, which can selectively replace datums with 0 or with -∞, based on their _position_ within the tile being packed. This can be useful when manipulating tiles smaller than 16x16 which have been padded up to 16x16, or for keeping only the row, column or datum of a tile that holds a reduction's result: everything else can be forced back to 0 or to -∞ as part of a pack operation.

The mechanism is the same as [on Wormhole](#wormhole), except that Blackhole has a single packer: the 2-bit selectors are indexed by the `PACR` instruction's [configuration context](../PACR.md#configuration-contexts) (usually its `CfgContext`) rather than by packer index, the tile position advances once per `Dst` row read rather than once per 16-byte word of `Dst`, and the tile row at which each `PACR` starts depends on the packer's `Dst` offset.

### Functional model

Every enabled `Dst` read interface of a `PACR` reads one row of 16 datums (see [`PACR`](../PACR.md#blackhole)). For the `k`'th enabled read interface (counting only enabled interfaces, starting at zero), the row's edge mask is:

```c
uint1_t StateID = ThreadConfig[CurrentThread].CFG_STATE_ID_StateID;
auto& ConfigState = Config[StateID];

uint16_t RowEdgeMask(uint32_t k) {
  uint2_t Ctx = PacrConfigContext(); // CfgContext, or the context counter (see PACR)
  auto& TPG = CurrentPacker.TilePositionGenerator;
  uint3_t Rate = DownsampleRate(Ctx); // see Downsampling
  uint4_t Y = TPG.Y + TPG.YStart + (Rate == 1 ? k / 2 : Rate == 2 ? k / 4 : k);
  uint4_t Z = Config.DEST_TARGET_REG_CFG_PACK_SEC[Ctx].ZOffset + TPG.Z;
  uint2_t b;
  if (ConfigState.PCK_EDGE_TILE_FACE_SET_SELECT_enable) {
    uint2_t a = (ConfigState.PCK_EDGE_TILE_FACE_SET_SELECT_select >> (2 * Ctx)) & 3;
    b = ConfigState.TILE_FACE_SET_MAPPING[a].face_set_mapping[Z];
  } else {
    b = (ConfigState.PCK_EDGE_TILE_ROW_SET_SELECT_select >> (2 * Ctx)) & 3;
  }
  uint2_t c = ConfigState.TILE_ROW_SET_MAPPING[b].row_set_mapping[Y];
  return ConfigState.PCK_EDGE_OFFSET_SEC[c].mask;
}
```

Then each datum of the row is kept if its bit of `RowEdgeMask(k)` is set, and otherwise replaced:

```c
if (EdgeMask.Bit[Column]) {
  return Datum; // read from Dst as usual
} else if (ConfigState.PCK_EDGE_MODE_mode) {
  return -INFINITY;
} else {
  return 0;
}
```

When `PCK_EDGE_TILE_FACE_SET_SELECT_enable` is set, `PCK_EDGE_TILE_ROW_SET_SELECT_select` is ignored: the face's entry in the selected `TILE_FACE_SET_MAPPING` chooses which `TILE_ROW_SET_MAPPING` applies to every row of that face. For example, packing a 32x32 tile as four faces of 16 rows with `pack_reads_per_xy_plane = 16`, `Z` is the face index, so `TILE_FACE_SET_MAPPING[a]` can give each face its own row mapping.

The tile position generator referenced in the above is:

```c
struct TilePositionGenerator {
  uint8_t Y = 0;
  uint6_t Z = 0;
  uint4_t Reads = 0;
  uint4_t YStart;

  // At the start of each PACR instruction:
  void Start() {
    uint2_t Ctx = PacrConfigContext(); // CfgContext, or the context counter (see PACR)
    if (ConfigState.THCON_SEC0_REG1_pack_dis_y_pos_start_offset) {
      YStart = 0;
    } else {
      uint4_t InFormat = ConfigState.THCON_SEC0_REG1_In_data_format;
      uint9_t YStrideRows = ConfigState.PCK0_ADDR_CTRL_XY_REG_0_Ystride >> ((InFormat & 3) == 0 ? 6 : (InFormat & 3) == 1 ? 5 : 4);
      uint32_t Shift = YStrideRows ? std::countr_zero(YStrideRows) : 0;
      uint2_t RowOffset = Config.DEST_TARGET_REG_CFG_PACK_SEC[Ctx].Offset >> Shift;
      YStart = (RowOffset << 2) | ConfigState.THCON_SEC0_REG1_pack_start_intf_pos;
    }
  }

  // After each read of Dst by a PACR, NumEnabled being its number of enabled read interfaces. A PACR reads its
  // rows once, or, with an In_data_format of FP32, TF32 or INT32, twice: columns 0 to 7 of every row, then columns
  // 8 to 15, and RowEdgeMask for the second half uses the position as this has left it after the first read.
  void Read(uint32_t NumEnabled) {
    uint4_t InFormat = ConfigState.THCON_SEC0_REG1_In_data_format;
    uint3_t Rate = ConfigState.THCON_SEC0_REG1_Downsample_rate; // see Downsampling
    uint32_t ReadsPerStep = (InFormat in {FP32, TF32, INT32} ? 2 : 1) * (Rate == 2 ? 4 : Rate == 1 ? 2 : 1);
    if (Rate != 0) ReadsPerStep >>= NumEnabled / 2;
    if (Reads == (uint4_t)(ReadsPerStep - 1)) { // a ReadsPerStep of 0 steps every 16 reads
      Reads = 0;
      Advance(Rate == 2 ? NumEnabled / 4 : Rate == 1 ? NumEnabled / 2 : NumEnabled);
    } else {
      Reads += 1;
    }
  }

  void Advance(uint32_t NumEnabled) {
    uint2_t Ctx = PacrConfigContext(); // CfgContext, or the context counter (see PACR)
    if (Y == (uint8_t)(ConfigState.PACK_COUNTERS_SEC[Ctx].pack_reads_per_xy_plane - NumEnabled)) {
      Y = 0;
      Z += 1;
    } else {
      Y += NumEnabled;
    }
  }

  // After the reads of a PACR with Last set:
  void Reset() {
    Y = 0;
    Z = 0;
    Reads = 0;
  }
};
```

The `THCON_SEC0_REG1` fields shown are those of configuration context 0; context `Ctx` reads its own `pack_dis_y_pos_start_offset`, `In_data_format` and `Downsample_rate`, and the `pack_start_intf_pos` of its register section (see [`PACR`](../PACR.md#configuration-contexts)). `Ystride` is in bytes of the packer's input format, so `YStrideRows` is the Y stride in `Dst` rows for the usual formats. With a Y stride of one row and a `Dst` offset that is a multiple of four rows, `YStart` is `pack_start_intf_pos`, normally zero.

`Y` returns to zero only when advancing it lands exactly on `pack_reads_per_xy_plane`: if `NumEnabled` does not divide `pack_reads_per_xy_plane`, `Y` steps over it and `Z` never advances. Without a `Downsample_rate`, `ReadsPerStep` is 1, or 2 for an `In_data_format` of FP32, TF32 or INT32, so the position advances once per `PACR`, after all of its reads (with an `In_data_format` of FP32, TF32 or INT32, both halves of every row read through the same position). A nonzero `Downsample_rate` changes how often and by how much it advances, and the edge masks themselves (see [downsampling](Downsampling.md#blackhole)). This model assumes `pack_yz_transposed` is false.

To use the same edge mask for all rows of `Dst`, regardless of the tile position generator, set all four of `PCK_EDGE_OFFSET_SEC[c].mask` to the same value.

## Quasar

On Quasar, each packer has four 16-bit column masks, `THCON_PACKER<p>_REG1_EDGE_MASK0` through `THCON_PACKER<p>_REG1_EDGE_MASK3` (`EdgeMask` below), and for each row of a 64-row window a choice of one of them, two bits per row in `THCON_PACKER<p>_REG2_EDGE_MASK_SELECT_FACE0` through `THCON_PACKER<p>_REG2_EDGE_MASK_SELECT_FACE3` (`EdgeMaskSelectFace`). A set bit masks the datum in that column. `Row` is the register row as the packer addresses it, including `SRC_ADDR_OFFSET` but not packer 1's `SrcS` offset, and `Col` is the datum's column. Bit 0 of `THCON_PACKER<p>_REG1_EDGE_MASK_MODE` says what a masked datum becomes: 0 for +0, 1 for -∞ (all ones for the integer register formats), as [`QuasarPackOps`](ReLU.md#quasar) gives. The edge mask applies after the exponent threshold and ReLU, and not to INT16 datums.

```c
bool QuasarPackEdgeMasked(uint16_t EdgeMask[4], uint32_t EdgeMaskSelectFace[4], uint10_t Row, uint4_t Col) {
  uint2_t Sel = EdgeMaskSelectFace[(Row >> 4) & 3] >> (2 * (Row & 15));
  return (EdgeMask[Sel] >> Col) & 1;
}
```
