# Buffer descriptors

On Quasar, every unpack and every pack names a buffer descriptor: one of 32 entries in the configuration, each saying where a buffer of tiles starts in L1, the data format of the datums in it, and the shape of its tiles. The unpacker or packer finds a tile in the buffer from its [address counters](ADCs.md#quasars-address-counters) and the instruction's own indices, and finds the datums of the tile from the descriptor.

Wormhole and Blackhole do not have buffer descriptors; their unpackers and packers take L1 addresses from [ADCs](ADCs.md) and configuration.

## State

```c
struct BufferDescriptor {
  uint20_t L1Base;  // In units of 16 bytes
  uint8_t Format;   // One of the format codes below
  uint20_t L1Limit; // In units of 16 bytes; 0 if the buffer is not a FIFO
  uint8_t TileX;
  uint8_t TileY;
  uint8_t TileZ;
};

BufferDescriptor BufferDescriptorTable[TTArchitecture == Quasar ? 32 : 0];
```

Descriptor `i` (from 0 to 31) is held in configuration words `108 + 4 * i` through `110 + 4 * i`, written as any other configuration is (for example by [`WRCFG`](WRCFG.md)):

|Field|Word|Bits|
|---|---|---|
|`L1Base`|`108 + 4 * i`|19 through 0|
|`Format`|`108 + 4 * i`|27 through 20|
|`L1Limit`|`109 + 4 * i`|19 through 0|
|`TileX`|`109 + 4 * i`|27 through 20|
|`TileY`|`110 + 4 * i`|7 through 0|
|`TileZ`|`110 + 4 * i`|15 through 8|

```c
bool DescriptorWordHasStrayBits(uint32_t j, uint32_t Value) {
  if (j < 108 || j >= 236) { return false; }
  switch (j % 4) {
  case 0: case 1: return Value.Bits[31:28] != 0;
  case 2: return Value.Bits[31:16] != 0;
  default: return Value != 0;
  }
}
```

The other bits of these words, and word `111 + 4 * i`, are not part of the descriptor. A write to configuration word `j`, by any instruction or RISCV store, that leaves it holding a `Value` for which `DescriptorWordHasStrayBits(j, Value)` is true is `NonContractualBehavior`.

## Format codes

`Format` is an 8-bit format code. The codes a buffer in L1 can have, and the number of bits each datum takes there:

|Code|Format|Bits per datum in L1|
|---|---|---|
|0|`FP32`|32|
|1|`FP16`|16|
|2|`MXINT8`|8, and a shared scale|
|3|`MXINT4`|4, and a shared scale|
|4|`TF32`|32|
|5|`BF16`|16|
|8|`INT32`|32|
|9|`INT16`|16|
|10|`FP8_E5M2`|8|
|11|`MXINT2`|2, and a shared scale|
|14|`INT8`|8|
|16|`FP8_E4M3`|8|
|17|`UINT8`|8|
|18|`MXFP8_E5M2`|8, and a shared scale|
|19|`MXFP6_E3M2`|8 (the element in its high six bits), and a shared scale|
|20|`MXFP8_E4M3`|8, and a shared scale|
|21|`MXFP6_E2M3`|8 (the element in its high six bits), and a shared scale|
|22|`MXFP4`|4, and a shared scale|
|23|`INT4`|4|
|25|`UINT4`|4|

Codes 24 (`MXFP4_2x_B`) and 27 (`MXFP4_2x_A`) are formats of `SrcA` and `SrcB` only. The bit patterns of each format are described in [floating-point bit patterns](FloatBitPatterns.md#quasar).

```c
uint32_t L1DatumBits(uint8_t Format) {
  switch (Format) {
  case FP32: case TF32: case INT32: return 32;
  case FP16: case BF16: case INT16: return 16;
  case MXINT4: case MXFP4: case INT4: case UINT4: return 4;
  case MXINT2: return 2;
  default: return 8;
  }
}

bool IsMXFormat(uint8_t Format) {
  return Format in {MXINT8, MXINT4, MXINT2, MXFP8_E5M2, MXFP8_E4M3, MXFP6_E3M2, MXFP6_E2M3, MXFP4};
}
```

## Tile shapes

A tile is `TileZ` faces of `TileY` rows of `TileX` datums. Six shapes exist:

|`TileX`|`TileY`|`TileZ`|Datums per face|Datums per tile|
|---|---|---|---|---|
|16|16|4|256|1024|
|16|16|1|256|256|
|16|8|1|128|128|
|16|4|1|64|64|
|16|2|1|32|32|
|16|1|1|16|16|

```c
bool TileShapeIsLegal(BufferDescriptor d) {
  if (d.TileX != 16) { return false; }
  if (d.TileZ == 4) { return d.TileY == 16; }
  return d.TileZ == 1 && d.TileY in {1, 2, 4, 8, 16};
}

bool DescriptorIsLegal(BufferDescriptor d) {
  return TileShapeIsLegal(d) && !(IsMXFormat(d.Format) && d.TileY == 1)
      && !(d.L1Limit != 0 && d.L1Limit < d.L1Base);
}

uint32_t DatumsPerFace(BufferDescriptor d) {
  return 16 * d.TileY;
}

uint32_t DatumsPerTile(BufferDescriptor d) {
  return 16 * d.TileY * d.TileZ;
}
```

An unpack or pack whose descriptor is not `DescriptorIsLegal` is `UndefinedBehavior`.

## Layout in L1

The buffer is a sequence of tiles from byte address `16 * L1Base`. Each tile is its datums in order, padded to a multiple of 16 bytes. In an MX format, the datums follow a scale section of 16 bytes (32 bytes for a 1024-datum tile) that holds one scale for each 32 datums, in datum order. A datum of fewer than eight bits shares its byte with others, the first in the low bits: in a 4-bit format, datum `2 * j` is bits 3 through 0 of byte `j` and datum `2 * j + 1` bits 7 through 4; in `MXINT2`, datum `4 * j + e` is bits `2 * e + 1` and `2 * e` of byte `j`.

```c
uint32_t ScaleSectionBytes(BufferDescriptor d) {
  if (!IsMXFormat(d.Format)) { return 0; }
  return DatumsPerTile(d) > 512 ? 32 : 16;
}

uint32_t TileBytes(BufferDescriptor d) {
  return ScaleSectionBytes(d) + (DatumsPerTile(d) * L1DatumBits(d.Format) / 8 + 15) / 16 * 16;
}

// The L1 address of the byte holding datum k of the buffer (counting from the first datum of tile 0),
// and of the byte holding its scale (MX formats only), before any FIFO wrap.
uint32_t L1DatumAddress(BufferDescriptor d, uint32_t k) {
  uint32_t n = DatumsPerTile(d);
  return 16 * d.L1Base + (k / n) * TileBytes(d) + ScaleSectionBytes(d) + (k % n) * L1DatumBits(d.Format) / 8;
}

uint32_t L1ScaleAddress(BufferDescriptor d, uint32_t k) {
  uint32_t n = DatumsPerTile(d);
  return 16 * d.L1Base + (k / n) * TileBytes(d) + (k % n) / 32;
}
```

Which datums an instruction reads or writes, and any layout of its own, is described with the instruction. An unpack reading past the end of L1 is `UndefinedBehavior` (`UnpackL1Address`, below), and a pack writing past it is `UnsupportedFunctionality`.

## FIFO buffers

With `L1Limit` nonzero, the buffer is a FIFO of `Size = L1Limit - L1Base + 1` 16-byte words, and an address in a word `W` past word `L1Limit` reaches into the FIFO instead:
* A pack writes the byte [`QuasarPackFIFO`](Packers/README.md#functional-model-of-a-pack-on-quasar) gives: word `W - Size`, and a word more than one `Size` past `L1Limit` is `UnsupportedFunctionality`, as is a pack whose words span more than `Size` words.
* An unpack reads the byte `UnpackL1Address` gives: `Sequential` is true for an unpack that reads its datums in order (the tile, face and row forms, and the tiles that `UNPACR_TILE_MISC` writes to `SrcA` and `SrcB`), with `FirstWord` the 16-byte word of its first datum, and false for any other read (a strided form, a tilize, a row broadcast, an MX scale); a sequential read can go round the FIFO more than once.

```c
// The L1 byte address an unpack's read of byte address Address of buffer d reaches. A sequential read reads eight
// words at a time, word j of the read in lane j % 8, each lane wrapping once at its first word, so FirstWord decides
// whether it stays in the FIFO.
uint32_t UnpackL1Address(BufferDescriptor d, uint32_t Address, bool Sequential, uint32_t FirstWord) {
  uint32_t W = Address / 16;
  uint32_t Result = Address;
  if (d.L1Limit != 0 && W > d.L1Limit && Address < 0x400000) {
    uint32_t Size = d.L1Limit - d.L1Base + 1;
    if (Sequential) {
      uint32_t j = W - FirstWord;
      if (d.Format == MXINT2 && (Size < 8 || FirstWord + 7 > d.L1Limit + Size)) {
        UnsupportedFunctionality();
      }
      if (j >= 8 && Size < 8) {
        UnsupportedFunctionality();
      }
      if (FirstWord + j % 8 > d.L1Limit + Size) {
        UndefinedBehavior();
      }
      Result = 16 * (d.L1Base + (W - d.L1Base) % Size) + Address % 16;
    } else {
      if (W - Size > d.L1Limit) {
        UndefinedBehavior();
      }
      Result = Address - 16 * Size;
    }
  }
  if (Result >= 0x400000) {
    UndefinedBehavior();
  }
  return Result;
}
```

For example, a FIFO buffer that holds `n` tiles of 16x16x4 `MXFP8_E4M3` datums, each tile a 32-byte scale section and 1024 bytes of datums:

![](../../Diagrams/Out/BufferDescriptors_Layout.svg)

Instructions that take their buffer from GPRs instead of a descriptor have no FIFO.
