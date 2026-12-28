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
* [`UNPACR` (Increment context counter)](../UNPACR.md#incrementing-the-context-counter)
* [`UNPACR` (Flush unpacker decompression row start cache)](../UNPACR.md#flushing-the-decompression-row-start-cache)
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
  if (Insn.Bits[31:24] == 0x39 || UnpackerConfig.ENABLE_ARG_FIFO) {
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

### Argument mailboxes

Each thread has an argument mailbox for each unpacker: up to eight 32-bit arguments, oldest first, empty at reset. The thread's RISCV fills its own mailboxes through windows of its address space (described below; see also the [memory map](../../BabyRISCV/README.md#memory-map-2)). With `ENABLE_ARG_FIFO` set, each unpack of the unpacker that the mailbox serves (the tile, face and row forms other than `_INC`, and [`UNPACR_TILE_MISC`](../UNPACR_TILE_MISC.md)) waits until its thread's mailbox holds an argument, and takes the oldest one, which replaces fields of the instruction or of the buffer descriptor:

|`ARG_FIFO_MODE`|Argument bits|Replace|
|---|---|---|
|0|7:0|The source tile: the `Src` tile counter plus the tile index (with `UNPACR_TILE_MISC`'s `TileIdxInc`, the counter as usual)|
|0|9:8, 13:10|The face index of the face forms and of a row broadcast, and the row index of the row forms and of a row broadcast (the counters still added)|
|1|19:0, 27:20|The descriptor's `L1Base` and `Format`; the source tile is then tile 0 of that buffer, from the `Src` face and row counters alone|

After an unpack that took an argument, other than `UNPACR_TILE_MISC` with `TileIdxInc`, the `Src` tile counter does not step. Other unpacks take no argument. The argument mailboxes have no known usage, and many of their cases are `UndefinedBehavior` (below), so software should not use them: an unpack that takes an argument, and a store to or load from a mailbox's window, is `NonContractualBehavior`. With `ARG_FIFO_MODE` set, an unpack the mailbox does not serve (an `_INC` form, a strided form, a tilize, `RV_UNPACR`), and `UNPACR_TILE_MISC`, are `UndefinedBehavior`, and mode 1 with a buffer descriptor whose `L1Limit` is nonzero (a FIFO) is `UnsupportedFunctionality`. The two fields of unpacker `u` are `THCON_UNPACKER<u>_REG0_ENABLE_ARG_FIFO` and `THCON_UNPACKER<u>_REG0_ARG_FIFO_MODE`.

```c
struct {
  uint32_t Args[8];
  uint4_t Count = 0;
} QuasarArgMailboxes[4][3]; // [Thread][Unpacker]

// The oldest argument of the current thread's mailbox for unpacker u, taken once the mailbox holds one (the
// unpack waits until then).
uint32_t QuasarArgMailboxPop(uint32_t u) {
  uint32_t Arg = QuasarArgMailboxes[CurrentThread][u].Args[0];
  for (unsigned k = 0; k < 7; ++k) {
    QuasarArgMailboxes[CurrentThread][u].Args[k] = QuasarArgMailboxes[CurrentThread][u].Args[k + 1];
  }
  QuasarArgMailboxes[CurrentThread][u].Count -= 1;
  return Arg;
}

// A 32-bit store of Data by the current thread's RISCV to byte Offset of the window of its mailbox for unpacker u.
void QuasarArgMailboxStore(uint32_t u, uint10_t Offset, uint32_t Data) {
  NonContractualBehavior(); // The argument mailboxes have no known usage
  if (CurrentThread == 0) {
    UnsupportedFunctionality(); // RISCV T0's stores push 128-bit lines of up to four arguments
  }
  if (QuasarArgMailboxes[CurrentThread][u].Count == 8) {
    UndefinedBehavior(); // The RISCV waits until an unpack takes an argument, and none will
  }
  if (Offset <= 0x40) {
    if (Offset >= 0x10) {
      NonContractualBehavior(); // Offsets 0x000 through 0x00F are the ones meant for appending
    }
    QuasarArgMailboxes[CurrentThread][u].Args[QuasarArgMailboxes[CurrentThread][u].Count] = Data;
    QuasarArgMailboxes[CurrentThread][u].Count += 1;
  } else {
    QuasarArgMailboxes[CurrentThread][u].Count = 0;
  }
}

// A load by the current thread's RISCV from any offset of the window of its mailbox for unpacker u.
uint32_t QuasarArgMailboxLoad(uint32_t u) {
  if (QuasarArgMailboxes[CurrentThread][u].Count == 8) {
    UndefinedBehavior(); // The RISCV waits until an unpack takes an argument, and none will
  }
  NonContractualBehavior(); // The RISCV also reports the load as a memory hang
  return QuasarArgMailboxes[CurrentThread][u].Count == 0 ? 1 : 0;
}
```

RISCV T<sub>i</sub> reaches thread i's three mailboxes through 1 KiB windows at `0x0081_2000`, `0x0081_2400` and `0x0081_2800`, for unpackers 0, 1 and 2. A 32-bit store to offsets `0x000` through `0x00F` of a window appends the word stored (and so does one to offsets `0x010` through `0x040`, which is `NonContractualBehavior`), and one to offsets `0x041` through `0x3FF` empties the mailbox, whatever it stores (`QuasarArgMailboxStore`). A load from the window returns 1 while the mailbox is empty and 0 otherwise (`QuasarArgMailboxLoad`); the RISCV also records it as a hung memory access, which makes the load `NonContractualBehavior`. Every access waits while the mailbox holds eight arguments, until an unpack takes one: an access that no queued unpack will satisfy waits for good, which is `UndefinedBehavior`. Emptying or polling a mailbox is ordered after the thread's earlier unpacks only once they have taken their arguments: software waits for the unpacker (a [`STALLWAIT`](../STALLWAIT.md)) first. Stores narrower than 32 bits, and every store by RISCV T0, whose stores push 128-bit lines, are `UnsupportedFunctionality`.

### Functional model of an unpack on Quasar

The tile, face and row forms of every target run `QuasarUnpack`, given their fields, and so do [`UNPACR_TILE_MISC`](../UNPACR_TILE_MISC.md) and [`RV_UNPACR`](../RV_UNPACR.md). `Target` is 0 for `SrcA`, 1 for `SrcB`, 2 for `Dst`, 3 for `SrcS` and 4 for the sparsity metadata of `SrcB`; `Tile` is true for the tile forms, `Row` for the row forms (neither: the face forms), and `Inc` for the `_INC` forms, whose index fields are increments. `Broadcast`, `BroadcastRowIdx` and `SetStride` are `UNPACR_TILE_MISC`'s row broadcasts and set stride, and `RV`, with `Operand0`, `Operand1` and `Operand2`, is `RV_UNPACR`, which takes its buffer, its register format and, unless `Operand0` bit 24 is set, its addresses from those operands.

```c
void QuasarUnpack(uint32_t Target, bool Tile, bool Row, bool Inc, uint8_t SrcTileIdx, uint9_t DstTileIdx,
                  uint3_t SrcTileStep, uint2_t DstTileStep, uint2_t SrcFaceIdx, uint2_t DstFaceIdx,
                  uint4_t SrcRowIdx, uint4_t DstRowIdx, uint5_t BufferDescriptorTableSel, bool SetDatValid,
                  bool Broadcast = false, uint6_t BroadcastRowIdx = 0, bool SetStride = false,
                  bool RV = false, uint32_t Operand0 = 0, uint32_t Operand1 = 0, uint32_t Operand2 = 0) {
  // Quasar has a single configuration state.
  auto& ConfigState = Config[0];
  uint32_t u = Target == 1 ? 1 : Target == 3 ? 2 : 0; // The unpacker
  auto& UnpackerConfig = ConfigState.THCON_UNPACKER[u];
  uint8_t OutFormat = RV ? Operand1.Bits[15:8] : UnpackerConfig.OUT_DATA_FORMAT;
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
  // The argument mailbox (see above) serves the non-_INC tile, face and row forms and UNPACR_TILE_MISC: each takes
  // an argument from it, its source tile, face and row (ARG_FIFO_MODE 0) or its tile's L1 address and format (1).
  bool TileMisc = Broadcast || SetStride || Target == 4;
  bool Served = !RV && (TileMisc || !Inc);
  bool ArgMode0 = false;
  bool ArgMode1 = false;
  uint32_t Arg = 0;
  if (UnpackerConfig.ENABLE_ARG_FIFO) {
    if (UnpackerConfig.ARG_FIFO_MODE && (!Served || TileMisc)) {
      UndefinedBehavior(); // Mode 1 with an unpack the mailbox does not serve, or with UNPACR_TILE_MISC
    }
    if (Served) {
      NonContractualBehavior(); // The argument mailboxes have no known usage
      Arg = QuasarArgMailboxPop(u);
      ArgMode0 = !UnpackerConfig.ARG_FIFO_MODE;
      ArgMode1 = UnpackerConfig.ARG_FIFO_MODE;
    }
  }
  bool Packed = OutFormat == MXFP4_2x_A || OutFormat == MXFP4_2x_B;
  bool Transpose = UnpackerConfig.TRANSPOSE;
  if (Transpose && (Target == 4 || SetStride)) {
    UnsupportedFunctionality(); // A transpose of the sparsity metadata, or with set stride
  }

  // The buffer (BufferDescriptors.md) and the formats (FormatConversion.md). RV_UNPACR's has no FIFO, and starts
  // at Operand0 bits 19:2, or with raw addresses (Operand0 bit 24 clear) at the tile's own address, Operand2 bits 28:11.
  bool Raw = RV && !Operand0.Bit[24];
  BufferDescriptor Desc;
  if (RV) {
    uint3_t Shape = Operand0.Bits[22:20];
    if (Shape >= 6) {
      NonContractualBehavior(); // Reserved: unpacked as 16x1x1
    }
    Desc.L1Base = Raw ? Operand2.Bits[28:11] : Operand0.Bits[19:2];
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
  if (ArgMode1) {
    // The argument's tile, in its format; the shape is still the descriptor's.
    if (Desc.L1Limit != 0) {
      UnsupportedFunctionality(); // A FIFO buffer
    }
    Desc.L1Base = Arg & 0xFFFFF;
    Desc.Format = Arg.Bits[27:20];
  }
  if (!QuasarUnpackPairIsLegal(Desc.Format, OutFormat, Target == 2 || Target == 3)
   || !DescriptorIsLegal(Desc)) {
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
  // A mailbox argument in mode 0 gives the source tile (bits 7:0, the counter not added) of a non-_INC form, and
  // replaces the face and row indices (bits 9:8 and 13:10), a row broadcast's included; in mode 1 the source tile is
  // the argument's, tile 0, and the instruction's face and row indices take no part.
  uint18_t SrcTileNum = ArgMode1 ? 0 : ArgMode0 && !Inc ? Arg & 0xFF
                      : AddressCounters[u].Src.Tile + (Tile && !Inc ? SrcTileIdx : 0);
  uint2_t FaceIdx = ArgMode0 ? Arg.Bits[9:8] : SrcFaceIdx;
  uint4_t RowIdx = ArgMode0 ? Arg.Bits[13:10] : SrcRowIdx;
  uint2_t BroadcastFace = ArgMode0 ? Arg.Bits[9:8] : BroadcastRowIdx % 4;
  uint4_t BroadcastRow = ArgMode0 ? Arg.Bits[13:10] : BroadcastRowIdx / 4;
  uint11_t SrcFaceNum = (RV ? 0 : AddressCounters[u].Src.Face) + (!Tile && !Inc && !ArgMode1 ? FaceIdx : 0)
                      + (Broadcast ? BroadcastFace : 0);
  uint11_t SrcRowNum = (RV ? 0 : AddressCounters[u].Src.Row) + (Row && !Inc && !ArgMode1 ? RowIdx : 0)
                     + (Broadcast ? BroadcastRow : 0);
  uint18_t DstTileNum = AddressCounters[u].Dst.Tile + (Tile && !Inc ? DstTileIdx : 0);
  uint11_t DstFaceNum = (RV ? 0 : AddressCounters[u].Dst.Face) + (!Tile && !Inc ? DstFaceIdx : 0);
  uint11_t DstRowNum = (RV ? 0 : AddressCounters[u].Dst.Row) + (Row && !Inc ? DstRowIdx : 0);
  uint32_t n = DatumsPerTile(Desc);
  uint32_t f = DatumsPerFace(Desc);
  uint32_t Count = Tile ? n : Row ? 16 : f;
  uint32_t K0 = Raw ? 0 : SrcTileNum * n + SrcFaceNum * f + SrcRowNum * 16;
  uint32_t DstFaceRow = DstFaceNum * f + DstRowNum * 16;
  if (!Raw && DstFaceRow >= 2048) {
    UnsupportedFunctionality(); // The hardware wraps it in 11 bits
  }
  uint32_t R0 = Raw ? 16 * Operand2.Bits[10:1] : DstTileNum * n + DstFaceRow;

  // A tile or face form reads from the start of the 16-byte word its first datum is in (K1), and takes an MX
  // format's scales one per 32 datums from K0's 32-datum block on (Ks), out of one 16-byte scale word. A row
  // broadcast reads its one row of 16 datums from K0, each with its own scale, as an unpack from raw addresses does.
  uint32_t Bits = L1DatumBits(Desc.Format);
  uint32_t K1 = Row || Broadcast || Raw ? K0 : Bits == 4 ? K0 - K0 % n % 32 : Bits == 2 ? K0 - K0 % n % 64 : K0;
  bool MXTileOrFace = IsMXFormat(Desc.Format) && !Row && !Broadcast && !Raw;
  uint32_t Ks = (K1 == K0 && !MXTileOrFace) ? K0 : K0 - K0 % n % 32;
  bool Padded = IsMXFormat(Desc.Format) || (n * Bits) % 128 != 0;
  if (Padded && (K1 % n > Ks % n ? K1 % n : Ks % n) + (Broadcast ? 16 : Count) > n) {
    UnsupportedFunctionality(); // An unpack past the end of the tile it starts in
  }
  uint32_t ScaleWord = Ks % n / 512;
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

  // The unpack then waits for its bank (SrcASrcB.md, SrcS.md; for Target 4, for the Matrix Unit to give back the
  // metadata of bank Unpackers[0].MetadataBank; into Dst, QuasarUnpackWaitDst), and moves its datums: a row broadcast
  // writes its one L1 row to every row of the register tile. With TRANSPOSE, each datum's row and column swap within
  // its 16-row box, and into Dst only the 8x8 blocks on the box's diagonal are written: the other cells keep their
  // contents.
  if (Target == 2) {
    QuasarUnpackWaitDst(R0 / 16, (R0 + Count - 1) / 16, Desc.Format, OutFormat);
  }
  for (unsigned i = 0; i < Count; ++i) {
    bool ZeroScale = ScaleWordPart && (Ks % n + i) / 512 != ScaleWord;
    uint32_t j = Broadcast ? i % 16 : i;
    uint32_t RegRow = (R0 + i) / 16;
    uint32_t RegCol = (R0 + i) % 16;
    if (Transpose) {
      if (Target == 2 && RegCol / 8 != RegRow % 16 / 8) {
        continue;
      }
      uint32_t BoxRow = RegRow % 16;
      RegRow = 16 * (RegRow / 16) + RegCol;
      RegCol = BoxRow;
    }
    uint32_t StrideSets = 0;
    if (SetStride && RegRow < 64) {
      // Set stride: the row goes to the next row of the next 16-row set of the bank (four sets), or with
      // SET_STRIDE_MODE of the next set in its half of the bank (two sets); SrcB has no four-set form, and such
      // a datum is not written. A packed register format moves the cell row instead (QuasarUnpackStore).
      StrideSets = UnpackerConfig.SET_STRIDE_MODE ? 2 : 4;
      if (Target == 1 && StrideSets == 4) {
        continue;
      }
      if (!Packed) {
        RegRow = QuasarSetStrideRow(RegRow, StrideSets);
        StrideSets = 0;
      }
    }
    QuasarUnpackWrite(Target, Desc, OutFormat, 16 * RegRow + RegCol, K1 + j, Ks + j, ZeroScale, StrideSets,
                      !Broadcast, K1);
  }
  // The format records; a four-set write into SrcB writes no row, but records its register format all the same.
  QuasarUnpackRecord(Target, Desc.Format, OutFormat, R0 / 16, (R0 + Count - 1) / 16);

  // The address counters step (ADCs.md): the tile counters by Pow2Inc of the face and row forms' tile steps, or
  // by the _TILE_INC forms' indices; the face and row counters by the _FACE_INC and _ROW_INC forms' indices, each
  // wrapped at the tile's faces or rows; the Src tile counter at WRAP_TILE_DIM tiles, unless that is 0, and not at all
  // after a mailbox argument.
  uint9_t SrcTileInc = (ArgMode0 || ArgMode1) && !Inc ? 0 : !Tile ? (1 << SrcTileStep) >> 1 : Inc ? SrcTileIdx : 0;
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
    QuasarUnpackHandOff(Target, Desc.Format, OutFormat, R0 / 16, (R0 + Count - 1) / 16);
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
bool QuasarUnpackWriteUnitCrossed(uint32_t Target, uint32_t Bits, uint32_t R0, uint32_t Count) {
  uint32_t Unit = (Bits == 32 ? 2 : Bits == 16 ? 4 : 8) / (Target == 3 ? 2 : 1);
  uint32_t Span = Target == 0 ? 16 : Target == 3 ? 4 : 8;
  return (R0 / 16) % Unit != 0 && (R0 / 16) / Span != ((R0 + Count - 1) / 16) / Span;
}

// Set stride's row for register row Row (below 64) of SrcA or SrcB: the next row of the next 16-row set of the bank
// in turn (StrideSets 4), or of the next set in its half of the bank (StrideSets 2).
uint32_t QuasarSetStrideRow(uint32_t Row, uint32_t StrideSets) {
  return StrideSets == 2 ? 32 * (Row / 32) + 16 * (Row % 2) + Row % 32 / 2 : 16 * (Row % 4) + Row / 4;
}

// Whether the register format is a 32-bit one, which takes the L1 word unchanged (FormatConversion.md).
bool QuasarUnpackIs32Bit(uint8_t InFormat, uint8_t OutFormat, bool ToDstOrSrcS) {
  return OutFormat == FP32 || OutFormat == INT32 || (ToDstOrSrcS && OutFormat == TF32 && (InFormat in {FP32, TF32}));
}

// Unpacker 0's waits, as client 0 of Dst (Dst.md), for an unpack into Dst of the 16-datum register rows FirstRow
// to LastRow (32-bit rows with a 32-bit register format): each write waits in the bank its row lands in, after the
// XOR with the client's bank pointer.
void QuasarUnpackWaitDst(uint32_t FirstRow, uint32_t LastRow, uint8_t InFormat, uint8_t OutFormat) {
  auto& ConfigState = Config[0];
  uint32_t Half = QuasarUnpackIs32Bit(InFormat, OutFormat, true) ? 256 : 512;
  uint32_t First = ((FirstRow / Half) % 2) ^ DstClients[0].Bank;
  bool Crosses = LastRow < 2 * Half && FirstRow / Half != LastRow / Half;
  DstWait(First, ConfigState.UNPACK_TO_DEST_DVALID_CTRL_wait_mask, ConfigState.UNPACK_TO_DEST_DVALID_CTRL_wait_polarity);
  if (Crosses) {
    DstWait(First ^ 1, ConfigState.UNPACK_TO_DEST_DVALID_CTRL_wait_mask,
            ConfigState.UNPACK_TO_DEST_DVALID_CTRL_wait_polarity);
  }
}

// A datum as the unpacker reads it from L1: d is its byte (an element of fewer than eight bits in its high bits,
// INT4 and UINT4 widened to a byte as FormatConversion.md says), h its 16 bits, w its 32 bits, and Scale its MX
// block's scale.
struct QuasarL1Datum {
  uint8_t d;
  uint16_t h;
  uint32_t w;
  uint8_t Scale;
};
// Datum L1Datum of the buffer, with the scale of datum ScaleDatum. Sequential is true for one of a run of datums
// read in order from datum FirstDatum on.
QuasarL1Datum QuasarUnpackRead(BufferDescriptor Desc, uint32_t L1Datum, uint32_t ScaleDatum, bool Sequential,
                               uint32_t FirstDatum) {
  QuasarL1Datum x;
  x.Scale = 0;
  if (IsMXFormat(Desc.Format)) {
    x.Scale = *(uint8_t*)UnpackL1Address(Desc, L1ScaleAddress(Desc, ScaleDatum), false, 0);
  }
  uint32_t a = UnpackL1Address(Desc, L1DatumAddress(Desc, L1Datum), Sequential,
                               L1DatumAddress(Desc, FirstDatum) / 16);
  uint8_t b = *(uint8_t*)a;
  uint32_t Bits = L1DatumBits(Desc.Format);
  uint32_t i = L1Datum % DatumsPerTile(Desc);
  uint8_t d = b;
  if (Bits == 4) {
    d = 0;
    d.Bits[7:4] = b.Bits(4 * (i % 2), 4);
  } else if (Bits == 2) {
    d = 0;
    d.Bits[7:6] = b.Bits(2 * (i % 4), 2);
  }
  if (Desc.Format == INT4) {
    d = (d & 0x80) | d.Bits[6:4];
  } else if (Desc.Format == UINT4) {
    d = d >> 4;
  }
  x.d = d;
  x.h = Bits >= 16 ? (*(uint8_t*)(a + 1) << 8) | b : 0;
  x.w = Bits == 32 ? (*(uint8_t*)(a + 3) << 24) | (*(uint8_t*)(a + 2) << 16) | x.h : 0;
  return x;
}

// Datum L1Datum of the buffer, with the scale of datum ScaleDatum (0 with ZeroScale), converted to the register
// format OutFormat and written to datum RegDatum of the target's bank (StrideSets: see QuasarUnpackStore).
void QuasarUnpackWrite(uint32_t Target, BufferDescriptor Desc, uint8_t OutFormat, uint32_t RegDatum, uint32_t L1Datum,
                       uint32_t ScaleDatum, bool ZeroScale, uint32_t StrideSets, bool Sequential,
                       uint32_t FirstDatum) {
  QuasarL1Datum x = QuasarUnpackRead(Desc, L1Datum, ScaleDatum, Sequential, FirstDatum);
  if (ZeroScale) {
    x.Scale = 0;
  }
  if (Target == 4) {
    QuasarUnpackWriteMetadata(RegDatum, x.d);
    return;
  }
  // A 32-bit register format takes the L1 word; INT4 and UINT4, already widened, convert as the register format.
  bool Wide = QuasarUnpackIs32Bit(Desc.Format, OutFormat, Target == 2 || Target == 3);
  uint8_t InFormat = (Desc.Format in {INT4, UINT4}) ? OutFormat : Desc.Format;
  uint19_t v = 0;
  if (!Wide) {
    v = QuasarUnpackDatum(InFormat, OutFormat, x.d, x.Scale, x.h, x.w, Config[0].FMT_CTRL_MXINT_NEGZERO_EQ_NEGINF);
  }
  QuasarUnpackStore(Target, RegDatum, OutFormat, Wide, v, x.w, StrideSets);
}

// Byte RegDatum of the sparsity metadata, into the bank that unpacker 0 writes.
void QuasarUnpackWriteMetadata(uint32_t RegDatum, uint8_t Byte) {
  if (TTArchitecture != Quasar) {
    return; // Quasar only
  }
  SrcB[Unpackers[0].MetadataStoreBank].Metadata[RegDatum] = Byte;
  SrcB[Unpackers[0].MetadataStoreBank].MetadataWritten[RegDatum] = true;
}

// One converted datum v (QuasarUnpackDatum's layout: sign, 10-bit mantissa, 8-bit exponent), or the 32-bit word w
// with a 32-bit register format (Wide), into row RegDatum / 16, column RegDatum % 16 of the target's bank. StrideSets
// 2 or 4: a write of a packed register format with set stride, whose cell row moves as QuasarSetStrideRow moves a row.
void QuasarUnpackStore(uint32_t Target, uint32_t RegDatum, uint8_t OutFormat, bool Wide, uint19_t v, uint32_t w,
                       uint32_t StrideSets) {
  if (TTArchitecture != Quasar) {
    return; // Quasar only
  }
  auto& ConfigState = Config[0];
  uint32_t Row = RegDatum / 16;
  uint32_t Col = RegDatum % 16;
  if (Target == 2) {
    // Dst16b, or Dst32b for a 32-bit register format, with unpacker 0's bank pointer XORed into the row's top bit.
    if (Row >= (Wide ? 512 : 1024)) {
      UndefinedBehavior(); // Past the end of Dst
    }
    uint10_t r = Row ^ (DstClients[0].Bank << (Wide ? 8 : 9));
    uint10_t HiRow = Wide ? Adj32(r) : r;
    if (Wide) {
      DstBits[HiRow][Col] = DstEncodeBF16(w >> 16);
      DstBits[Adj32Low(r)][Col] = w & 0xffff;
    } else {
      DstBits[HiRow][Col] = QuasarUnpackCell(OutFormat, v);
    }
    DstRowValid[HiRow] = true;
  } else if (Target == 3) {
    // The bank of SrcS that unpacker 2 is on: a 32-bit row's high half is 16-bit row 8 * (Row / 4) + Row % 4, and
    // its low half the row four on.
    if (Row >= (Wide ? 12 : 24)) {
      UndefinedBehavior(); // Past the end of SrcS
    }
    uint32_t Bank = SrcSClients[0].Bank;
    if (Wide) {
      SrcSBits[Bank][8 * (Row / 4) + Row % 4][Col] = DstEncodeBF16(w >> 16);
      SrcSBits[Bank][8 * (Row / 4) + Row % 4 + 4][Col] = w & 0xffff;
    } else {
      SrcSBits[Bank][Row][Col] = QuasarUnpackCell(OutFormat, v);
    }
  } else {
    // SrcA or SrcB, in the unpacker's bank. A datum whose sign and exponent are 0 (but in INT16) sets its zero flag
    // and leaves the cell's bits as they were, unless ALU_ACC_CTRL_Zero_Flag_disabled_src is set; any other clears
    // the flag and is written, with bit 19 0. An MXFP4_2x datum is one half of a packed cell (SrcASrcB.md): its
    // sign, its mantissa's high bit and its exponent, with that half's own flag; the other half and its flag stay.
    // With set stride, the row picks the half and the cell row, and then the cell row moves.
    if (Row >= 64) {
      UndefinedBehavior(); // Past the end of the bank
    }
    bool IsSrcB = Target == 1;
    uint32_t Bank = IsSrcB ? Unpackers[1].SrcBank : Unpackers[0].SrcBank;
    bool Packed = OutFormat in {MXFP4_2x_A, MXFP4_2x_B};
    bool Zero = !ConfigState.ALU_ACC_CTRL_Zero_Flag_disabled_src && v.Bit[18] == 0 && v.Bits[7:0] == 0
             && (Packed || OutFormat != INT16);
    bool Upper = Packed && PackedSrcUpper(IsSrcB, Row);
    uint32_t r = Packed ? PackedSrcRow(IsSrcB, Row) : Row;
    if (StrideSets != 0) {
      r = QuasarSetStrideRow(r, StrideSets);
    }
    uint20_t Old = IsSrcB ? SrcB[Bank][r][Col] : SrcA[Bank][r][Col];
    uint20_t Half = (v.Bits[18:17] << 8) | v.Bits[7:0];
    uint20_t New = !Packed ? v : Upper ? (Half << 10) | (Old & 0x3ff) : (Old & 0xffc00) | Half;
    if (IsSrcB) {
      if (Upper) {
        SrcB[Bank].UpperZeroFlag[r][Col] = Zero;
      } else {
        SrcB[Bank].ZeroFlag[r][Col] = Zero;
      }
      if (!Zero) {
        SrcB[Bank][r][Col] = New;
      }
    } else {
      if (Upper) {
        SrcA[Bank].UpperZeroFlag[r][Col] = Zero;
      } else {
        SrcA[Bank].ZeroFlag[r][Col] = Zero;
      }
      if (!Zero) {
        SrcA[Bank][r][Col] = New;
      }
    }
  }
}

// The 16-bit Dst or SrcS cell of a converted datum v, in Dst's layouts (Dst.md): BF16 and INT16 keep the 8-bit
// exponent and the mantissa's high seven bits; FP16, INT8 and UINT8 the whole mantissa and the exponent's low five.
uint16_t QuasarUnpackCell(uint8_t OutFormat, uint19_t v) {
  uint16_t Sign = v.Bit[18] << 15;
  if (OutFormat in {BF16, INT16}) {
    return Sign | (v.Bits[17:11] << 8) | v.Bits[7:0];
  }
  return Sign | (v.Bits[17:8] << 5) | v.Bits[4:0];
}

// The format records an unpack's writes leave, its 16-datum register rows FirstRow to LastRow: SrcA's or SrcB's bank
// records whether it is packed (SrcASrcB.md); each Dst bank a row lands in records the L1 format: FP32 for FP32 or
// TF32, FP16 or BF16 for those, and 0xff, no format, for any other (Dst.md).
void QuasarUnpackRecord(uint32_t Target, uint8_t InFormat, uint8_t OutFormat, uint32_t FirstRow, uint32_t LastRow) {
  if (TTArchitecture != Quasar) {
    return; // Quasar only
  }
  bool Packed = OutFormat in {MXFP4_2x_A, MXFP4_2x_B};
  if (Target == 0) {
    SrcA[Unpackers[0].SrcBank].Packed = Packed;
  } else if (Target == 1) {
    SrcB[Unpackers[1].SrcBank].Packed = Packed;
  } else if (Target == 2) {
    uint32_t Half = QuasarUnpackIs32Bit(InFormat, OutFormat, true) ? 256 : 512;
    uint8_t Record = (InFormat in {FP32, TF32}) ? FP32 : (InFormat in {FP16, BF16}) ? InFormat : 0xff;
    // The rows lie in at most two banks; a row past Dst records nothing.
    if (FirstRow < 2 * Half) {
      DstBanks[((FirstRow / Half) % 2) ^ DstClients[0].Bank].FormatRecord = Record;
    }
    if (LastRow < 2 * Half) {
      DstBanks[((LastRow / Half) % 2) ^ DstClients[0].Bank].FormatRecord = Record;
    }
  }
}

// With SetDatValid, the unpack hands its bank on: SrcA's and SrcB's to the Matrix Unit, with OutFormat as the bank's
// implied format; Dst by a "last" of client 0 on the bank of its last row (of its first, if its last row is past
// Dst); SrcS's to the Vector Unit, with OutFormat as its record; the sparsity metadata's to the Matrix Unit.
// FirstRow and LastRow are as for QuasarUnpackWaitDst.
void QuasarUnpackHandOff(uint32_t Target, uint8_t InFormat, uint8_t OutFormat, uint32_t FirstRow, uint32_t LastRow) {
  auto& ConfigState = Config[0];
  uint32_t Half = QuasarUnpackIs32Bit(InFormat, OutFormat, true) ? 256 : 512;
  uint32_t First = ((FirstRow / Half) % 2) ^ DstClients[0].Bank;
  bool Crosses = LastRow < 2 * Half && FirstRow / Half != LastRow / Half;
  if (Target == 0) {
    SrcA[Unpackers[0].SrcBank].AllowedClient = SrcClient::MatrixUnit;
    ImpliedSrcAFmt[Unpackers[0].SrcBank] = OutFormat;
    Unpackers[0].SrcBank ^= 1;
  } else if (Target == 1) {
    SrcB[Unpackers[1].SrcBank].AllowedClient = SrcClient::MatrixUnit;
    ImpliedSrcBFmt[Unpackers[1].SrcBank] = OutFormat;
    Unpackers[1].SrcBank ^= 1;
  } else if (Target == 2) {
    DstLast(0, Crosses ? First ^ 1 : First, ConfigState.UNPACK_TO_DEST_DVALID_CTRL_toggle_mask,
            ConfigState.UNPACK_TO_DEST_DVALID_CTRL_disable_auto_bank_id_toggle);
  } else if (Target == 3) {
    SrcSBanks[SrcSClients[0].Bank].FormatRecord = OutFormat;
    SrcSUnpackerDone();
  } else {
    QuasarUnpackMetadataDone();
  }
}

// The hand-off bank of the sparsity metadata goes to the Matrix Unit, and both of unpacker 0's metadata bank
// numbers move to the other bank.
void QuasarUnpackMetadataDone() {
  if (TTArchitecture != Quasar) {
    return; // Quasar only
  }
  SrcB[Unpackers[0].MetadataBank].MetadataValid = true;
  Unpackers[0].MetadataBank ^= 1;
  Unpackers[0].MetadataStoreBank ^= 1;
}
```

`L1DatumAddress` and `L1ScaleAddress` are with [buffer descriptors](../BufferDescriptors.md#layout-in-l1), and `UnpackL1Address` with their [FIFO buffers](../BufferDescriptors.md#fifo-buffers). `QuasarUnpackDatum` and the widening of `INT4` and `UINT4` are with the [format conversion](FormatConversion.md#quasar), `PackedSrcRow` and `PackedSrcUpper` with [`SrcA` and `SrcB`](../SrcASrcB.md), `Adj32`, `Adj32Low`, `DstEncodeBF16`, `DstWait` and `DstLast` with [`Dst`](../Dst.md), and `SrcSUnpackerDone` with [`SrcS`](../SrcS.md). For `Target` 4, `QuasarUnpackWriteMetadata` writes the byte to byte `RegDatum` of the bank of `SrcB`'s sparsity metadata that unpacker 0 writes (`MetadataStoreBank`), marking it written, in place of `SrcA`, which it leaves as it was; and `QuasarUnpackMetadataDone` hands the metadata of bank `MetadataBank` to the Matrix Unit and moves both bank numbers (see [`SrcA` and `SrcB`](../SrcASrcB.md)). [`SETDVALID`](../SETDVALID.md#quasar) moves `MetadataBank` alone, so after it the two can name different banks. Unlike `SrcA` and `SrcB`, `Dst` and `SrcS` have no per-datum zero flags: an unpack into `Dst` marks each row it writes as valid (`DstRowValid`), the row holding the high halves of a `Dst32b` row. The format records are written whether or not the unpack hands its bank on, and an unpack into `Dst` whose rows lie in both banks records in both.
