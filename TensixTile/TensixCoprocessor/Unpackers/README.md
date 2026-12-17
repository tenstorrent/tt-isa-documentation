# Unpackers

On Wormhole and Blackhole, there are two unpackers per Tensix Coprocessor. Unpacker 0 moves data from L1 to `Dst` or `SrcA`, meanwhile unpacker 1 moves data from L1 to `SrcB`. Quasar has three unpackers, which work differently (see [Quasar](#quasar)):

|Unpacker|Writes|
|---|---|
|0|`SrcA`, or `Dst` with the `UNPACR_DEST_` forms, or the sparsity metadata of `SrcB` with `UNPACR_TILE_MISC`|
|1|`SrcB`|
|2|[`SrcS`](../SrcS.md)|

On Wormhole and Blackhole, the two unpackers are mostly separate, though they have a few parts in common at the start of their pipeline. The combined pipeline diagram showing both is:

![](../../../Diagrams/Out/UnpackerPipeline.svg)

In its most basic configuration, with all optional features disabled, an unpacker just moves a contiguous range of datums from `L1` to a contiguous range of `Dst` or `SrcA` or `SrcB`. Various optional features can then be added on:
* [Format conversions](FormatConversion.md), which notably includes converting BFP data to FP16 or BF16.
* [Decompression](#decompression), to allow data containing lots of zeroes to take up less space in L1 (though attempting to compress data which _doesn't_ contain lots of zeroes will instead cause it to take up _more_ space in L1); Wormhole and Blackhole only.
* [Upsampling](#upsampling), to either insert a fixed number of zeroes after each datum, or skip a fixed number of output positions after each datum (Wormhole and Blackhole only).
* On Wormhole and Blackhole, only when writing to `SrcA`: X/Y transposition.

## Instructions

The primary instruction for using an unpacker is:
* [`UNPACR` (Move datums from L1 to `SrcA` or `SrcB` or `Dst`)](../UNPACR_Regular.md)

Several secondary instructions also exist:
* [`UNPACR` (Increment context counter)](../UNPACR_IncrementContextCounter.md)
* [`UNPACR` (Flush unpacker decompression row start cache)](../UNPACR_FlushCache.md)
* [`UNPACR_NOP` (Set `SrcA` or `SrcB` to a constant, give a bank to the Matrix Unit, and other modes, sequenced with UNPACR)](../UNPACR_NOP.md)

On Quasar, unpacks are given by one instruction per form and target instead, listed under [Quasar](#quasar).

## Decompression

This section describes Wormhole and Blackhole.

If decompression is enabled, every datum is augmented with a four-bit counter specifying how many zeroes appear _before_ that datum.

See [packer compression](../Packers/Compression.md#in-memory--on-disk-format) for a description of the in-memory / on-disk format. Unpackers can consume this compressed format, perform decompression, and emit decompressed data to `Dst` / `SrcA` / `SrcB`.

To perform decompression during unpacking, one of `ConfigState.THCON_SEC[WhichUnpacker].Disable_zero_compress_cntx[WhichContext]` or `ConfigDescriptor.IsUncompressed` needs to be set to `false` (which one depends on the value of `MultiContextMode`; see the [`UNPACR` functional model](../UNPACR_Regular.md#functional-model) for details).

If decompressing, then an unpacker will consume both a datum stream and an RLE stream: the RLE stream specifies how many zeros to insert before every datum (which can be between 0 and 15). It expects these two streams to be interleaved in L1: 32 datums, then 32 RLE values, then 32 datums, then 32 RLE values, and so forth.

If decompressing, then the input address generator is also modified: it will consume either one or two row start indices from the `RSI` array produced by the packer. To aid sequential unpack instructions which consume adjacent compressed data, unpackers maintain a little cache of RSI data.

## Upsampling

This section describes Wormhole and Blackhole.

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

Quasar's three unpackers work differently from Wormhole's and Blackhole's: there is no single `UNPACR` instruction, and there are no ADCs or configuration contexts. Instead, each unpack names a [buffer descriptor](../BufferDescriptors.md), which says where its tiles lie in L1 and their format and shape; finds its tile, face and row from its unpacker's [address counters](../ADCs.md#quasars-address-counters) plus the instruction's own indices; and is one of several instruction forms, each with an opcode per target:

|Form|`SrcA` (unpacker 0)|`SrcB` (unpacker 1)|`SrcS` (unpacker 2)|`Dst` (unpacker 0)|
|---|---|---|---|---|
|Tile|[`UNPACR0_TILE`](../UNPACR_TILE.md) (0x3C)|[`UNPACR1_TILE`](../UNPACR_TILE.md) (0x5F)|[`UNPACR2_TILE`](../UNPACR_TILE.md) (0x9B)|[`UNPACR_DEST_TILE`](../UNPACR_TILE.md) (0xAC)|
|Tile, incrementing|[`UNPACR0_TILE_INC`](../UNPACR_TILE.md) (0x44)|[`UNPACR1_TILE_INC`](../UNPACR_TILE.md) (0x69)|[`UNPACR2_TILE_INC`](../UNPACR_TILE.md) (0x9C)|[`UNPACR_DEST_TILE_INC`](../UNPACR_TILE.md) (0xAD)|
|Face|[`UNPACR0_FACE`](../UNPACR_FACE.md) (0x47)|[`UNPACR1_FACE`](../UNPACR_FACE.md) (0x6A)|[`UNPACR2_FACE`](../UNPACR_FACE.md) (0x9D)|[`UNPACR_DEST_FACE`](../UNPACR_FACE.md) (0xAE)|
|Face, incrementing|[`UNPACR0_FACE_INC`](../UNPACR_FACE.md) (0x3F)|[`UNPACR1_FACE_INC`](../UNPACR_FACE.md) (0x6B)|[`UNPACR2_FACE_INC`](../UNPACR_FACE.md) (0x9E)|[`UNPACR_DEST_FACE_INC`](../UNPACR_FACE.md) (0xAF)|
|Row|[`UNPACR0_ROW`](../UNPACR_ROW.md) (0x4B)|[`UNPACR1_ROW`](../UNPACR_ROW.md) (0x6C)|[`UNPACR2_ROW`](../UNPACR_ROW.md) (0x9F)|[`UNPACR_DEST_ROW`](../UNPACR_ROW.md) (0xA7)|
|Row, incrementing|[`UNPACR0_ROW_INC`](../UNPACR_ROW.md) (0x4C)|[`UNPACR1_ROW_INC`](../UNPACR_ROW.md) (0x6D)|[`UNPACR2_ROW_INC`](../UNPACR_ROW.md) (0xA8)|[`UNPACR_DEST_ROW_INC`](../UNPACR_ROW.md) (0x65)|
|Eight rows, strided in L1|[`UNPACR0_STRIDE`](../UNPACR_STRIDE.md) (0x6F)|[`UNPACR1_STRIDE`](../UNPACR_STRIDE.md) (0xAA)|[`UNPACR2_STRIDE`](../UNPACR_STRIDE.md) (0x4E)|[`UNPACR_DEST_STRIDE`](../UNPACR_STRIDE.md) (0xBD)|

Four more instructions name their unpacker in a field: [`UNPACR_TILIZE`](../UNPACR_TILIZE.md) (0xBE) reads a row-major tensor and writes one tile, [`UNPACR_TILE_MISC`](../UNPACR_TILE_MISC.md) (0xBF) broadcasts rows, writes a tile with set stride or writes the sparsity metadata of `SrcB`, [`UNPACR_NOP`](../UNPACR_NOP.md#quasar) (0x43) clears a bank or hands it on in sequence with the unpacker's other work, and [`RV_UNPACR`](../RV_UNPACR.md) (0x39) takes its buffer and addresses from GPRs.

An unpack reads its buffer descriptor and its unpacker's configuration when it enters the unpacker, so a configuration write that lands while an earlier unpack waits does not affect that unpack. It forms its addresses and steps its unpacker's address counters, waits for the bank it writes to be its unpacker's ([`SrcA` and `SrcB`](../SrcASrcB.md), [`Dst`](../Dst.md), [`SrcS`](../SrcS.md)), converts each datum from the descriptor's format to the unpacker's register format, and writes it. With `SetDatValid` set, it then hands the bank to the unit that reads it, and sets its unpacker's three `Dst` address counters to zero, so that the next bank starts at its first row. The configuration fields of unpacker `u` (from 0 to 2), `THCON_UNPACKER<u>_REG<r>_<Field>`, are written `ConfigState.THCON_UNPACKER[u].<Field>` below, and its eight fields `UNPACK_STRIDE_ROW_MASK<j>` and `UNPACK_STRIDE_OFFSET_<j>` as the arrays `UNPACK_STRIDE_ROW_MASK[j]` and `UNPACK_STRIDE_OFFSET[j]`. Only unpacker 0 has `SELF_CHECK_EN`, and unpacker 2 has no `TRANSPOSE`, `UNPACR_STRIDE_SET_STRIDE` or `SET_STRIDE_MODE`; a field an unpacker lacks reads as 0. Among the fields, `OUT_DATA_FORMAT` is the register format, as an 8-bit [format code](../BufferDescriptors.md#format-codes).

### Unpacker 2's waiting instructions and auto-loop

Unpacker 2 runs its instructions (the `UNPACR2_*` forms, `UNPACR2_STRIDE`, `UNPACR_TILE_MISC` with `UnpackType` 5, and `RV_UNPACR` with unpacker 2, other than a tilize) in order, each once the bank of [`SrcS`](../SrcS.md) it writes is no longer `DataValid`, while the thread that issued it goes on: each joins the end of unpacker 2's queue, and runs as the instruction would alone (as issued by its thread) once it is at the head and the bank unpacker 2 is on is free. Unpacker 2 holds as few as twelve waiting instructions; a further one waits in its thread instead, holding the thread. More than four instructions or groups (below) waiting at unpacker 2 at once, and an `RV_UNPACR` behind instructions waiting at unpacker 2, or whose bank is still `DataValid`, are `UnsupportedFunctionality`.

With `THCON_UNPACKER2_REG0_INSTRN_LOOP_COUNT` nonzero, unpacker 2 instead captures a group of `THCON_UNPACKER2_REG0_INSTRN_COUNT + 1` instructions, each of which passes through with no effect (no data, no counter step, no hand-off), and then queues the group `INSTRN_LOOP_COUNT + 1` times, every run of every instruction taking the buffer descriptor of the group's last instruction. `INSTRN_COUNT` is read at the group's first instruction and `INSTRN_LOOP_COUNT` at its last. With `INSTRN_LOOP_COUNT` zero no group starts, so `INSTRN_COUNT` alone changes nothing. An `RV_UNPACR` in a group, and a group captured while unpacker 2's argument mailbox is on (`ENABLE_ARG_FIFO`), are `UnsupportedFunctionality`. Address counter instructions that select unpacker 2 while it is capturing a group are `UndefinedBehavior` (see [`SET_SRC_TILE_FACE_ROW_IDX`](../SET_SRC_TILE_FACE_ROW_IDX.md)).

```c
struct {
  uint2_t Captured = 0; // How many instructions of the group unpacker 2 holds
  uint2_t Last;         // The index of the group's last instruction
  uint32_t Insns[4];
} QuasarUnpacker2Loop;

// Adds Insn to the end of unpacker 2's queue, as above.
void QuasarUnpacker2Queue(uint32_t Insn);

// An instruction reaching unpacker 2; Insn is its 32-bit encoding, its opcode in bits 31 through 24.
void QuasarUnpacker2Receive(uint32_t Insn) {
  auto& UnpackerConfig = Config[0].THCON_UNPACKER[2];
  auto& Loop = QuasarUnpacker2Loop;
  if (UnpackerConfig.INSTRN_LOOP_COUNT == 0 && Loop.Captured == 0) {
    QuasarUnpacker2Queue(Insn);
    return;
  }
  if ((Insn >> 24) == 0x39 || UnpackerConfig.ENABLE_ARG_FIFO) {
    UnsupportedFunctionality(); // RV_UNPACR, or the argument mailbox, in a group
  }
  if (Loop.Captured == 0) {
    Loop.Last = UnpackerConfig.INSTRN_COUNT;
  }
  Loop.Insns[Loop.Captured] = Insn;
  if (Loop.Captured < Loop.Last) {
    Loop.Captured += 1;
    return;
  }
  Loop.Captured = 0;
  // Every run takes the buffer descriptor the group's last instruction selects (bits 6 through 2).
  for (unsigned Run = 0; Run <= UnpackerConfig.INSTRN_LOOP_COUNT; ++Run) {
    for (unsigned i = 0; i <= Loop.Last; ++i) {
      QuasarUnpacker2Queue((Loop.Insns[i] & ~0x7c) | (Insn & 0x7c));
    }
  }
}
```

### Functional model of an unpack on Quasar

The tile, face and row forms of every target run `QuasarUnpack`, given their fields, and so do [`UNPACR_TILE_MISC`](../UNPACR_TILE_MISC.md) and [`RV_UNPACR`](../RV_UNPACR.md). `Target` is 0 for `SrcA`, 1 for `SrcB`, 2 for `Dst`, 3 for `SrcS` and 4 for the sparsity metadata of `SrcB`; `Tile` is true for the tile forms, `Row` for the row forms (neither: the face forms), and `Inc` for the `_INC` forms, whose index fields are increments. `Broadcast`, `BroadcastRowIdx` and `SetStride` are `UNPACR_TILE_MISC`'s row broadcasts and set stride, and `RV`, with `Operand0`, `Operand1` and `Operand2`, is `RV_UNPACR`, which takes its buffer, its register format and, unless `Operand0` bit 24 is set, its addresses from those operands.

```c
void QuasarUnpack(unsigned Target, bool Tile, bool Row, bool Inc, uint8_t SrcTileIdx, uint9_t DstTileIdx,
                  uint3_t SrcTileStep, uint2_t DstTileStep, uint2_t SrcFaceIdx, uint2_t DstFaceIdx,
                  uint4_t SrcRowIdx, uint4_t DstRowIdx, uint5_t BufferDescriptorTableSel, bool SetDatValid,
                  bool Broadcast = false, uint6_t BroadcastRowIdx = 0, bool SetStride = false,
                  bool RV = false, uint32_t Operand0 = 0, uint32_t Operand1 = 0, uint32_t Operand2 = 0) {
  // Quasar has a single configuration state.
  auto& ConfigState = Config[0];
  unsigned u = Target == 1 ? 1 : Target == 3 ? 2 : 0; // The unpacker
  auto& UnpackerConfig = ConfigState.THCON_UNPACKER[u];
  uint8_t OutFormat = RV ? (Operand1 >> 8) & 0xFF : UnpackerConfig.OUT_DATA_FORMAT;
  uint18_t WrapTileDim = UnpackerConfig.WRAP_TILE_DIM;
  if (Target == 4 && (BufferDescriptorTable[BufferDescriptorTableSel].Format != UINT8 || OutFormat != UINT8)) {
    UndefinedBehavior(); // The sparsity metadata is unpacked from UINT8 to UINT8 only
  }
  if (Broadcast && Target == 3 && OutFormat != FP32 && OutFormat != INT32) {
    UnsupportedFunctionality(); // Part of the rows would be written from other data
  }
  if (UnpackerConfig.SELF_CHECK_EN) {
    UndefinedBehavior(); // A hardware self-test
  }
  if (UnpackerConfig.ENABLE_ARG_FIFO || (SetStride && (OutFormat == MXFP4_2x_A || OutFormat == MXFP4_2x_B))) {
    UnsupportedFunctionality(); // The argument mailbox and set stride into MXFP4_2x are not described here
  }
  bool Transpose = UnpackerConfig.TRANSPOSE;
  if (Transpose && (Target == 4 || SetStride)) {
    UnsupportedFunctionality(); // A transpose of the sparsity metadata, or with set stride
  }

  // The buffer (BufferDescriptors.md) and the formats (FormatConversion.md). RV_UNPACR's has no FIFO, and starts
  // at Operand0 bits 19:2, or with raw addresses (Operand0 bit 24 clear) at the tile's own address, Operand2 bits 28:11.
  bool Raw = RV && !((Operand0 >> 24) & 1);
  BufferDescriptor Desc;
  if (RV) {
    uint3_t Shape = (Operand0 >> 20) & 7;
    if (Shape >= 6) {
      NonContractualBehavior(); // Reserved: unpacked as 16x1x1
    }
    Desc.L1Base = Raw ? (Operand2 >> 11) & 0x3FFFF : (Operand0 >> 2) & 0x3FFFF;
    Desc.Format = Operand1 & 0xFF;
    Desc.L1Limit = 0;
    Desc.TileX = 16;
    Desc.TileY = Shape <= 1 ? 16 : Shape == 2 ? 8 : Shape == 3 ? 4 : Shape == 4 ? 2 : 1;
    Desc.TileZ = Shape == 0 ? 4 : 1;
  } else {
    Desc.L1Base = BufferDescriptorTable[BufferDescriptorTableSel].L1Base;
    Desc.Format = BufferDescriptorTable[BufferDescriptorTableSel].Format;
    Desc.L1Limit = BufferDescriptorTable[BufferDescriptorTableSel].L1Limit;
    Desc.TileX = BufferDescriptorTable[BufferDescriptorTableSel].TileX;
    Desc.TileY = BufferDescriptorTable[BufferDescriptorTableSel].TileY;
    Desc.TileZ = BufferDescriptorTable[BufferDescriptorTableSel].TileZ;
  }
  if (!QuasarUnpackPairIsLegal(Desc.Format, OutFormat, Target == 2 || Target == 3)
   || (Desc.L1Limit != 0 && Desc.L1Limit < Desc.L1Base)
   || !TileShapeIsLegal(Desc) || (IsMXFormat(Desc.Format) && Desc.TileY == 1)) {
    UndefinedBehavior();
  }
  if (Transpose && Target == 2) {
    if (QuasarUnpackIs32Bit(Desc.Format, OutFormat, true)) {
      UnsupportedFunctionality(); // The low 16 bits of the cells written
    }
    NonContractualBehavior(); // Only the 8x8 blocks on the diagonal of each 16-row box are written
  }

  // The first datum read (K0, a datum of the buffer) and written (R0, a datum of the register, 16 a row),
  // from the unpacker's address counters (ADCs.md) and the instruction's indices; a row broadcast reads face
  // BroadcastRowIdx % 4, row BroadcastRowIdx / 4 on from the counters. RV_UNPACR's addresses see the face and row
  // counters as 0, and with raw addresses read from the buffer's first datum into register row Operand2 bits 10:1.
  uint18_t SrcTileNum = AddressCounters[u].Src.Tile + (Tile && !Inc ? SrcTileIdx : 0);
  uint11_t SrcFaceNum = (RV ? 0 : AddressCounters[u].Src.Face) + (!Tile && !Inc ? SrcFaceIdx : 0)
                      + (Broadcast ? BroadcastRowIdx % 4 : 0);
  uint11_t SrcRowNum = (RV ? 0 : AddressCounters[u].Src.Row) + (Row && !Inc ? SrcRowIdx : 0)
                     + (Broadcast ? BroadcastRowIdx / 4 : 0);
  uint18_t DstTileNum = AddressCounters[u].Dst.Tile + (Tile && !Inc ? DstTileIdx : 0);
  uint11_t DstFaceNum = (RV ? 0 : AddressCounters[u].Dst.Face) + (!Tile && !Inc ? DstFaceIdx : 0);
  uint11_t DstRowNum = (RV ? 0 : AddressCounters[u].Dst.Row) + (Row && !Inc ? DstRowIdx : 0);
  unsigned n = DatumsPerTile(Desc);
  unsigned f = DatumsPerFace(Desc);
  unsigned Count = Tile ? n : Row ? 16 : f;
  uint32_t K0 = Raw ? 0 : SrcTileNum * n + SrcFaceNum * f + SrcRowNum * 16;
  unsigned DstFaceRow = DstFaceNum * f + DstRowNum * 16;
  if (!Raw && DstFaceRow >= 2048) {
    UnsupportedFunctionality(); // The hardware wraps it in 11 bits
  }
  uint32_t R0 = Raw ? 16 * ((Operand2 >> 1) & 0x3FF) : DstTileNum * n + DstFaceRow;

  // A tile or face form reads from the start of the 16-byte word its first datum is in (K1), and takes an MX
  // format's scales one per 32 datums from K0's 32-datum block on (Ks), out of one 16-byte scale word. A row
  // broadcast reads its one row of 16 datums from K0, each with its own scale, as an unpack from raw addresses does.
  unsigned Bits = L1DatumBits(Desc.Format);
  uint32_t K1 = Row || Broadcast || Raw ? K0 : Bits == 4 ? K0 - K0 % n % 32 : Bits == 2 ? K0 - K0 % n % 64 : K0;
  bool MXTileOrFace = IsMXFormat(Desc.Format) && !Row && !Broadcast && !Raw;
  uint32_t Ks = (K1 == K0 && !MXTileOrFace) ? K0 : K0 - K0 % n % 32;
  bool Padded = IsMXFormat(Desc.Format) || (n * Bits) % 128 != 0;
  if (Padded && (K1 % n > Ks % n ? K1 % n : Ks % n) + (Broadcast ? 16 : Count) > n) {
    UnsupportedFunctionality(); // An unpack past the end of the tile it starts in
  }
  unsigned ScaleWord = Ks % n / 512;
  bool ScaleWordPart = MXTileOrFace && Ks % n % 512 != 0;
  if (MXTileOrFace && K1 == K0 && Ks != K0) {
    NonContractualBehavior(); // Starting partway into a 32-datum block
  }
  if (ScaleWordPart && Ks % n + Count > 512 * (ScaleWord + 1)) {
    NonContractualBehavior(); // Blocks past the first block's 16-byte scale word: their scales read as 0
  }
  if (K1 != K0) {
    NonContractualBehavior(); // A 4-bit or 2-bit format starting inside a 16-byte word
  }
  if (QuasarUnpackWriteUnitCrossed(Target, Bits, R0, Count)) {
    UnsupportedFunctionality();
  }
  if (Target == 4 && (R0 % 128 != 0 || Count % 128 != 0 || R0 + Count > 256)) {
    UnsupportedFunctionality(); // Metadata other than whole 8-row units of SrcA's first 16 rows
  }

  // The unpack then waits for its bank (SrcASrcB.md, Dst.md, SrcS.md; the metadata's own bank for Target 4),
  // and moves its datums: a row broadcast writes its one L1 row to every row of the register tile. With TRANSPOSE,
  // each datum's row and column swap within its 16-row box, and into Dst only the 8x8 blocks on the box's diagonal
  // are written: the other cells keep their contents.
  for (unsigned i = 0; i < Count; ++i) {
    bool ZeroScale = ScaleWordPart && (Ks % n + i) / 512 != ScaleWord;
    unsigned j = Broadcast ? i % 16 : i;
    unsigned RegRow = (R0 + i) / 16;
    unsigned RegCol = (R0 + i) % 16;
    if (Transpose) {
      if (Target == 2 && RegCol / 8 != RegRow % 16 / 8) {
        continue;
      }
      unsigned BoxRow = RegRow % 16;
      RegRow = 16 * (RegRow / 16) + RegCol;
      RegCol = BoxRow;
    }
    if (SetStride && RegRow < 64) {
      // Set stride: the row goes to the next row of the next 16-row set of the bank (four sets), or with
      // SET_STRIDE_MODE of the next set in its half of the bank (two sets); SrcB has no four-set form, and such
      // a datum is not written.
      if (UnpackerConfig.SET_STRIDE_MODE) {
        RegRow = 32 * (RegRow / 32) + 16 * (RegRow % 2) + RegRow % 32 / 2;
      } else if (Target == 0) {
        RegRow = 16 * (RegRow % 4) + RegRow / 4;
      } else {
        continue;
      }
    }
    QuasarUnpackWrite(Target, 16 * RegRow + RegCol, K1 + j, Ks + j, ZeroScale);
  }

  // The address counters step (ADCs.md): the tile counters by Pow2Inc of the face and row forms' tile steps, or
  // by the _TILE_INC forms' indices; the face and row counters by the _FACE_INC and _ROW_INC forms' indices, each
  // wrapped at the tile's faces or rows; the Src tile counter at WRAP_TILE_DIM tiles, unless that is 0.
  uint9_t SrcTileInc = !Tile ? (1 << SrcTileStep) >> 1 : Inc ? SrcTileIdx : 0;
  uint9_t DstTileInc = !Tile ? (1 << DstTileStep) >> 1 : Inc ? DstTileIdx : 0;
  uint18_t NewSrcTile = AddressCounters[u].Src.Tile + SrcTileInc;
  if (WrapTileDim != 0 && NewSrcTile >= WrapTileDim) {
    NewSrcTile -= WrapTileDim;
  }
  AddressCounters[u].Src.Tile = NewSrcTile;
  uint19_t NewSrcFace = AddressCounters[u].Src.Face + (!Tile && Inc ? SrcFaceIdx : 0);
  AddressCounters[u].Src.Face = NewSrcFace >= Desc.TileZ ? NewSrcFace - Desc.TileZ : NewSrcFace;
  uint12_t NewSrcRow = AddressCounters[u].Src.Row + (Row && Inc ? SrcRowIdx : 0);
  AddressCounters[u].Src.Row = NewSrcRow >= Desc.TileY ? NewSrcRow - Desc.TileY : NewSrcRow;
  if (SetDatValid) {
    // The next bank starts at its first row.
    AddressCounters[u].Dst.Tile = 0;
    AddressCounters[u].Dst.Face = 0;
    AddressCounters[u].Dst.Row = 0;
    QuasarUnpackHandOff(Target);
  } else {
    AddressCounters[u].Dst.Tile += DstTileInc;
    uint19_t NewDstFace = AddressCounters[u].Dst.Face + (!Tile && Inc ? DstFaceIdx : 0);
    AddressCounters[u].Dst.Face = NewDstFace >= Desc.TileZ ? NewDstFace - Desc.TileZ : NewDstFace;
    uint12_t NewDstRow = AddressCounters[u].Dst.Row + (Row && Inc ? DstRowIdx : 0);
    AddressCounters[u].Dst.Row = NewDstRow >= Desc.TileY ? NewDstRow - Desc.TileY : NewDstRow;
  }
}

// Whether the unpack starts partway into one of the units its register is written in (two, four or eight
// 16-datum rows by the L1 format's width, half as many for SrcS) and goes on past the span such units come in.
bool QuasarUnpackWriteUnitCrossed(unsigned Target, unsigned Bits, uint32_t R0, unsigned Count) {
  unsigned Unit = (Bits == 32 ? 2 : Bits == 16 ? 4 : 8) / (Target == 3 ? 2 : 1);
  unsigned Span = Target == 0 ? 16 : Target == 3 ? 4 : 8;
  return (R0 / 16) % Unit != 0 && (R0 / 16) / Span != ((R0 + Count - 1) / 16) / Span;
}

// Whether the register format is a 32-bit one, which takes the L1 word unchanged (FormatConversion.md).
bool QuasarUnpackIs32Bit(uint8_t InFormat, uint8_t OutFormat, bool ToDstOrSrcS) {
  return OutFormat == FP32 || OutFormat == INT32 || (ToDstOrSrcS && OutFormat == TF32 && (InFormat in {FP32, TF32}));
}

void QuasarUnpackWrite(unsigned Target, uint32_t RegDatum, uint32_t L1Datum, uint32_t ScaleDatum, bool ZeroScale) {
  // Not described here.
}

void QuasarUnpackHandOff(unsigned Target) {
  // Not described here.
}
```

`QuasarUnpackWrite` reads datum `L1Datum` of the buffer, with the scale of datum `ScaleDatum` for an MX format (0 with `ZeroScale`), at the L1 address [`L1DatumAddress` and `L1ScaleAddress`](../BufferDescriptors.md#layout-in-l1) give, wrapped in a FIFO as described [there](../BufferDescriptors.md#fifo-buffers); converts it (`QuasarUnpackDatum`, [format conversion](FormatConversion.md#quasar)); and writes it to datum `RegDatum` of the target's bank, row `RegDatum / 16` and column `RegDatum % 16`; for `Target` 4, to byte `RegDatum` of the bank of `SrcB`'s sparsity metadata that unpacker 0 writes, in place of `SrcA`, which it leaves as it was. How the datum lands in the register's cells, its zero flags, and the format records the write leaves are not described here. `QuasarUnpackHandOff` hands the bank on: `SrcA` and `SrcB` to the Matrix Unit ([`SrcA` and `SrcB`](../SrcASrcB.md)), `Dst` by a "last" of its unpack client on the bank of the last row written ([`Dst`](../Dst.md)), `SrcS` by `SrcSUnpackerDone` ([`SrcS`](../SrcS.md)), and the sparsity metadata's bank to the Matrix Unit, the next such unpack writing the other bank; its details are not described here. A transposed unpack into `Dst`, and any [tilize](../UNPACR_TILIZE.md) into `Dst`, writes its rows in an order of its own: where those rows lie in both banks of `Dst` while any field of `UNPACK_TO_DEST_DVALID_CTRL` is nonzero, which bank its "last" is on is not described here.
