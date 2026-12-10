# Edge Masking

Edge masking is performed on datums coming from `Dst`, which can selectively replace datums with 0 or with -∞, based on their _position_ within `Dst`. This can be useful when manipulating tiles smaller than 16x16 which have been padded up to 16x16: that padding can be forced back to 0 or to -∞ as part of a pack operation.

## Functional model

```c
uint1_t StateID = ThreadConfig[CurrentThread].CFG_STATE_ID_StateID;
auto& ConfigState = Config[StateID];

Datum FetchFromDst(uint32_t PackerIndex, uint32_t addr, bool FirstOfPacr) {
  auto& Packer = Packers[PackerIndex];
  auto& TPG = Packer.TilePositionGenerator;
  uint4_t InFmt = Packer.Config[StateID].In_data_format;
  unsigned DatumsPerWord = (InFmt & 3) == 0 ? 4 : (InFmt & 3) == 1 ? 8 : 16; // A 16-byte word of Dst
  if (FirstOfPacr || addr % DatumsPerWord == 0) {
    // Each 16-byte word of Dst that the packer reads, even partly, gets the edge mask in effect
    // as it is read, and steps the tile position generator once.
    uint2_t b;
    if (ConfigState.PCK_EDGE_TILE_FACE_SET_SELECT_enable) {
      unsigned Z = Config.DEST_TARGET_REG_CFG_PACK_SEC[PackerIndex].ZOffset + TPG.Z;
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
  unsigned X = 0;
  unsigned Y = 0;
  unsigned Z = 0;

  void Advance(uint4_t InFmt) { // Once per 16-byte word of Dst
    uint1_t StateID = ThreadConfig[CurrentThread].CFG_STATE_ID_StateID;
    auto& ConfigState = Config[StateID];
    unsigned WordsPerRow = InFmt in {FP32, TF32, INT32} ? 4 : InFmt in {FP16, BF16} ? 2 : 1; // INT16 is 1
    uint3_t Rate = ConfigState.THCON_SEC0_REG1_Downsample_rate; // of this packer's register section; see Downsampling
    if (WordsPerRow != 4 && Rate == 1) WordsPerRow *= 2;
    if (WordsPerRow != 4 && Rate == 2) WordsPerRow *= 4;
    unsigned ReadsPerXYPlane = ConfigState.PACK_COUNTERS_SEC[PackerIndex].pack_reads_per_xy_plane;
    if (ReadsPerXYPlane == 0 || ReadsPerXYPlane > 16) UnsupportedFunctionality(); // No known usage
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
