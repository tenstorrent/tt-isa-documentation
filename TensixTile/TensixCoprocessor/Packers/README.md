# Packers

There are four packers per Tensix Coprocessor on Wormhole; Blackhole has a single packer with four `Dst` read interfaces in their place (see [`PACR`](../PACR.md)); Quasar has two packers, packer 0 reading `Dst` and packer 1 reading [`SrcS`](../SrcS.md), which work differently (see [Quasar](#quasar)). On Wormhole and Blackhole, each packer has a pipeline which looks like:

![](../../../Diagrams/Out/PackerPipeline.svg)

In its most basic configuration, with all optional features disabled, each packer just moves [a contiguous range of datums from `Dst`](InputAddressGenerator.md) to [a contiguous range of L1](OutputAddressGenerator.md). Various optional features can then be added on:
* [Format conversions](FormatConversion.md) (early, or late, or both).
* [Edge masking](EdgeMasking.md), to replace some datums with zero or with -∞.
* [ReLU](ReLU.md), to replace negative datums with zero, and optionally also either clamp large datums or replace small datums with zero.
* [Exponent histogramming](ExponentHistogram.md), to determine the maximum exponent and exponent distribution of datums (Wormhole and Blackhole only).
* [Exponent statistics](../SETDMAREG_Special.md#exponent-statistics-on-quasar), the largest and smallest exponents of the datums read, which `SETDMAREG` reads (Quasar only).
* [Exponent thresholding](ExponentThresholding.md), to replace values close to zero with zero.
* [Downsampling](Downsampling.md), to select a non-contiguous range of datums from `Dst` (Wormhole and Blackhole only).
* [Compression](Compression.md), to allow data containing lots of zeroes to take up less space in L1 (though attempting to compress data which _doesn't_ contain lots of zeroes will instead cause it to take up _more_ space in L1); Wormhole and Blackhole only.
* [Accumulation](Accumulation.md), to perform `L1 += Datum` rather than `L1 = Datum`.

On Wormhole, it is usually the case that all four packers are instructed at once, each one moving a distinct range of `Dst` to a distinct range of L1. The packers work through their instructions independently of one another, and their writes to L1 are not ordered among packers: if two packers' ranges of L1 overlap, which packer's data L1 ends up holding where they overlap depends on timing, even when the later `PACR` instruction gives the work to the other packer. Software wanting a defined result should give each packer its own range of L1, or use `STALLWAIT` to wait for the first packer to finish before giving the second its work.

## Instructions

The [`PACR`](../PACR.md) instruction is used to give work to between one and four packers (on Blackhole, to between one and four of its packer's read interfaces), or to flush the output buffers sitting just before L1. The [`PACR_SETREG`](../PACR_SETREG.md) instruction can be used to write to a small region of address space, with the write sequenced with other `PACR` / `PACR_SETREG` instructions: per the "Register Write" block in the pipeline diagram, the write will occur _after_ all earlier `PACR` instructions have completed all of their late format conversions. At most one of these instructions can be started per cycle. For both of these instructions, the issuing Tensix thread will be blocked until the packers referenced by the instruction have _accepted_ the work, and then the thread can proceed on to its next instruction. To wait for the packers to have finished the work, use `STALLWAIT`.

On Quasar, packs are given by one instruction per form and packer instead, listed under [Quasar](#quasar).

## State

On Wormhole and Blackhole, each packer keeps the following state between instructions. Instruction descriptions call the packer an instruction runs on `CurrentPacker`.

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

Quasar's two packers work differently from Wormhole's and Blackhole's: there is no single `PACR` instruction, and there are no ADCs, configuration contexts or `PACR_SETREG`. Instead, each pack names a [buffer descriptor](../BufferDescriptors.md), which says where its tiles lie in L1 and their format and shape; finds its register rows and its place in L1 from its packer's [address counters](../ADCs.md#quasars-address-counters) plus the instruction's own indices; and is one of several instruction forms, each with an opcode per packer:

|Form|`Dst` (packer 0)|`SrcS` (packer 1)|
|---|---|---|
|Tile|`PACR0_TILE` (0x0F)|`PACR1_TILE` (0x2C)|
|Tile, incrementing|`PACR0_TILE_INC` (0x19)|`PACR1_TILE_INC` (0x2D)|
|Face|`PACR0_FACE` (0x1F)|`PACR1_FACE` (0x2E)|
|Face, incrementing|`PACR0_FACE_INC` (0x20)|`PACR1_FACE_INC` (0x2F)|
|Row|`PACR0_ROW` (0x2A)|`PACR1_ROW` (0x3B)|
|Row, incrementing|`PACR0_ROW_INC` (0x2B)|`PACR1_ROW_INC` (0x6E)|

Three more instructions name their packer in a field: [`PACR_STRIDE`](../PACR_STRIDE.md) (0x1D) writes four rows to one tile in L1, a configured stride apart, [`PACR_UNTILIZE`](../PACR_UNTILIZE.md) (0x42) writes one tile from `Dst` to L1 row-major, on packer 0 only, and [`RV_PACR`](../RV_PACR.md) (0x35) takes its buffer and addresses from GPRs. The tile, face and row forms are described on [`PACR_TILE`](../PACR_TILE.md), [`PACR_FACE`](../PACR_FACE.md) and [`PACR_ROW`](../PACR_ROW.md).

A pack reads its buffer descriptor, its packer's configuration and `FMT_CTRL` when it enters the packer, so a configuration write that lands while an earlier pack waits does not affect that pack. It forms its addresses and steps its packer's address counters, then waits for its rows: packer 0 for the `Dst` bank its rows are in to be the packer's ([`Dst`](../Dst.md)), packer 1 for its `SrcS` bank to be handed to it ([`SrcS`](../SrcS.md)). It reads each datum (a `Dst` row whose zero flag is set reads as zero), applies the exponent threshold, ReLU and edge mask, converts it from the packer's register format to the descriptor's format, and writes it to L1, or with `L1_ACC` adds it to what L1 holds. With `ClrDatValid` set, it then sets its packer's three `Src` address counters to zero and hands its rows back: packer 0 by marking its read as the last of its `Dst` bank, packer 1 by handing its `SrcS` bank back to the Vector Unit. The configuration fields of packer `p` (0 or 1) are named `THCON_PACKER<p>_REG0_...` through `THCON_PACKER<p>_REG3_...`; among them, `THCON_PACKER<p>_REG0_IN_DATA_FORMAT` is the register format, as an 8-bit [format code](../BufferDescriptors.md#format-codes).

The packers' writes to L1 are not all ordered. A packer's tile and face forms (and `RV_PACR`'s tile packs) keep the order of their instructions among themselves, and so do its row forms, but its row forms against its tile and face forms, its `PACR_STRIDE`s and `PACR_UNTILIZE`s against any of its packs, each other included, and one packer against the other, are not ordered: where two such packs write the same bytes of L1, which pack's data L1 ends up holding there depends on timing. Software wanting a defined result should use [`STALLWAIT`](../STALLWAIT.md) with block bit B2 on C4 (packer 0) or C5 (packer 1) to wait for the first pack to finish before issuing the second.

### Packer 1's waiting instructions and auto-loop

Packer 1 runs its instructions (the `PACR1_*` forms, `PACR_STRIDE` with `PackerSel` 1, and `RV_PACR` with packer 1) in order, each once the bank of [`SrcS`](../SrcS.md) it reads is `PackReady`, while the thread that issued it goes on: each joins the end of packer 1's queue, and runs as the instruction would alone (as issued by its thread) once it is at the head and the bank packer 1 is on is ready. Packer 1 holds as few as three waiting instructions; a further one may wait in its thread instead, holding the thread. An `RV_PACR` behind instructions waiting at packer 1, or whose bank is not yet `PackReady`, is `UnsupportedFunctionality`.

With `THCON_PACKER1_REG0_INSTRN_LOOP_COUNT` nonzero, packer 1 instead captures a group of `THCON_PACKER1_REG0_INSTRN_COUNT + 1` instructions, each of which passes through with no effect (no data, no counter step, no hand-off), and then queues the group `INSTRN_LOOP_COUNT + 1` times, every run of every instruction taking the buffer descriptor of the group's last instruction. `INSTRN_COUNT` is read at the group's first instruction and `INSTRN_LOOP_COUNT` at its last. With `INSTRN_LOOP_COUNT` zero no group starts, so `INSTRN_COUNT` alone changes nothing. Address counter instructions that select packer 1 while it is capturing a group are `UndefinedBehavior` (see [`SET_SRC_TILE_FACE_ROW_IDX`](../SET_SRC_TILE_FACE_ROW_IDX.md)).

```c
struct {
  uint2_t Captured = 0; // How many instructions of the group packer 1 holds
  uint2_t Last;         // The index of the group's last instruction
  uint32_t Insns[4];
} QuasarPacker1Loop;

// Adds Insn to the end of packer 1's queue, as above.
void QuasarPacker1Queue(uint32_t Insn);

// An instruction reaching packer 1; Insn is its 32-bit encoding, its opcode in bits 31 through 24.
void QuasarPacker1Receive(uint32_t Insn) {
  auto& PackerConfig = Config[0].THCON_PACKER[1];
  auto& Loop = QuasarPacker1Loop;
  if (PackerConfig.INSTRN_LOOP_COUNT == 0 && Loop.Captured == 0) {
    QuasarPacker1Queue(Insn);
    return;
  }
  if ((Insn >> 24) in {0x1D, 0x35}) {
    UnsupportedFunctionality(); // PACR_STRIDE and RV_PACR in a group
  }
  if (Loop.Captured == 0) {
    Loop.Last = PackerConfig.INSTRN_COUNT;
  }
  Loop.Insns[Loop.Captured] = Insn;
  if (Loop.Captured < Loop.Last) {
    Loop.Captured += 1;
    return;
  }
  Loop.Captured = 0;
  // Every run takes the buffer descriptor the group's last instruction selects (bits 6 through 2).
  for (unsigned Run = 0; Run <= PackerConfig.INSTRN_LOOP_COUNT; ++Run) {
    for (unsigned i = 0; i <= Loop.Last; ++i) {
      QuasarPacker1Queue((Loop.Insns[i] & ~0x7c) | (Insn & 0x7c));
    }
  }
}
```

### Functional model of a pack on Quasar

The tile, face and row forms of both packers run `QuasarPack`, given their fields, and so do [`RV_PACR`](../RV_PACR.md)'s tile packs. `p` is the packer; `Tile` is true for the tile forms, `Row` for the row forms (neither: the face forms), and `Inc` for the `_INC` forms, whose index fields are increments. `RV`, with `Operand0`, `Operand1` and `Operand2`, is `RV_PACR`, which takes its buffer, its register format and, unless `Operand0` bit 24 is set, its addresses from those operands.

```c
void QuasarPack(uint32_t p, bool Tile, bool Row, bool Inc, uint9_t SrcTileIdx, uint8_t DstTileIdx,
                uint2_t SrcTileStep, uint3_t DstTileStep, uint2_t SrcFaceIdx, uint2_t DstFaceIdx,
                uint4_t SrcRowIdx, uint4_t DstRowIdx, uint5_t BufferDescriptorTableSel, bool ClrDatValid,
                bool RV = false, uint32_t Operand0 = 0, uint32_t Operand1 = 0, uint32_t Operand2 = 0) {
  // Quasar has a single configuration state.
  auto& ConfigState = Config[0];
  auto& PackerConfig = ConfigState.THCON_PACKER[p];
  uint8_t InFormat = RV ? (Operand1 >> 8) & 0xFF : PackerConfig.IN_DATA_FORMAT;
  uint18_t WrapTileDim = PackerConfig.WRAP_TILE_DIM;
  if (ConfigState.THCON_PACKER[0].SELF_CHECK_EN) {
    UndefinedBehavior(); // A hardware self-test
  }
  if (PackerConfig.STOCH_RND_EN) {
    if (p == 1) {
      UnsupportedFunctionality(); // Packer 1's stochastic rounding is not described here
    }
    NonContractualBehavior(); // Stochastic rounding (FormatConversion.md)
  }
  if (p == 0 && (PackerConfig.READ_MODE & 2)) {
    UnsupportedFunctionality(); // READ_MODE bit 1 is not described here
  }
  if (p == 0 && QuasarOddMXUntilizes) {
    UndefinedBehavior(); // Behind an odd number of MX PACR_UNTILIZEs, below
  }
  // Packer 1 has no READ_MODE or DEST_REG_WRAP_MODE.
  bool Strided = p == 0 && (PackerConfig.READ_MODE & 1);
  bool WrapWide = p == 0 && (PackerConfig.DEST_REG_WRAP_MODE & 1);

  // The buffer (BufferDescriptors.md) and the formats (FormatConversion.md). RV_PACR's has no FIFO, and starts at
  // Operand0 bits 19:2, or with raw addresses (Operand0 bit 24 clear) at the tile's own address, Operand2 bits 28:11.
  bool Raw = RV && !((Operand0 >> 24) & 1);
  BufferDescriptor Desc;
  if (RV) {
    uint3_t Shape = (Operand0 >> 20) & 7;
    if (Shape >= 6) {
      NonContractualBehavior(); // Reserved: packed as 16x1x1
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
  bool MX = IsMXFormat(Desc.Format);
  if (!QuasarPackPairIsLegal(InFormat, Desc.Format) || (Desc.L1Limit != 0 && Desc.L1Limit < Desc.L1Base)
   || !TileShapeIsLegal(Desc) || (MX && Desc.TileY == 1)) {
    UndefinedBehavior();
  }
  if (MX && (PackerConfig.L1_ACC || Row)) {
    UnsupportedFunctionality(); // L1 accumulation and row forms with an MX format
  }
  if (Strided) {
    NonContractualBehavior(); // READ_MODE bit 0, described below
  }
  bool Wide = InFormat == FP32 || InFormat == INT32; // 32-bit register rows

  // The register side: the first register row read, from the packer's Src address counters (ADCs.md) and the
  // instruction's indices: the tile's rows, the face's 16 rows in a tile of four faces, and the row, in 11 bits;
  // with READ_MODE bit 0 that row transposed; then SRC_ADDR_OFFSET, and packer 1 starts two SrcS slices in. RV_PACR's
  // addresses see the face and row counters as 0, and with raw addresses start at register row Operand2 bits 10:1,
  // not transposed.
  uint32_t n = DatumsPerTile(Desc);
  uint32_t f = DatumsPerFace(Desc);
  uint18_t SrcTileNum = AddressCounters[3 + p].Src.Tile + (Tile && !Inc ? SrcTileIdx : 0);
  uint11_t SrcFaceNum = (RV ? 0 : AddressCounters[3 + p].Src.Face) + (!Tile && !Inc ? SrcFaceIdx : 0);
  uint11_t SrcRowNum = (RV ? 0 : AddressCounters[3 + p].Src.Row) + (Row && !Inc ? SrcRowIdx : 0);
  uint11_t Row0 = (Desc.TileZ == 4 ? 64 * SrcTileNum + 16 * SrcFaceNum : Desc.TileY * SrcTileNum) + SrcRowNum;
  uint32_t g = (Wide ? 4 : 5) + WrapWide;
  uint11_t Row1 = Strided ? 16 * (Row0 % (1 << g)) + Row0 / (1 << g) : Row0;
  uint32_t SrcSOffset = p == 1 && !PackerConfig.DISABLE_SRCS_OFFSET ? (Wide ? 8 : 16) : 0;
  uint32_t Start = Raw ? ((Operand2 >> 1) & 0x3FF) + SrcSOffset : Row1 + PackerConfig.SRC_ADDR_OFFSET + SrcSOffset;
  uint32_t WrapBit = (Wide ? 8 : 9) + WrapWide;

  // The L1 side: the first datum of the buffer written (K0), from the packer's Dst address counters and the
  // instruction's indices, its place in its tile in 11 bits; for RV_PACR with raw addresses, the first datum of the
  // tile at Desc.L1Base.
  uint18_t DstTileNum = AddressCounters[3 + p].Dst.Tile + (Tile && !Inc ? DstTileIdx : 0);
  uint11_t DstFaceNum = (RV ? 0 : AddressCounters[3 + p].Dst.Face) + (!Tile && !Inc ? DstFaceIdx : 0);
  uint11_t DstRowNum = (RV ? 0 : AddressCounters[3 + p].Dst.Row) + (Row && !Inc ? DstRowIdx : 0);
  uint11_t InTile = DstFaceNum * f + DstRowNum * 16;
  uint32_t K0 = Raw ? 0 : DstTileNum * n + InTile;
  uint32_t NumRows = Tile ? n / 16 : Row ? 1 : f / 16;
  if (MX && K0 % (Tile ? n : f) != 0) {
    UnsupportedFunctionality(); // An MX pack starting partway into its tile or face
  }
  // An MX pack converts aligned pairs of register rows (2i and 2i + 1): from an odd start, each block of two L1
  // rows takes its rows from two such pairs (below). With READ_MODE bit 0, a request's four rows are 16 apart, and
  // the pairs are its first two and its last two in their aligned 64; each block of two L1 rows is such a pair when
  // every request's row is in the first or third 16 rows of its aligned 64.
  bool MXOdd = MX && !Strided && Start % 2 != 0;
  if (MXOdd && p == 1) {
    UnsupportedFunctionality();
  }
  if (MXOdd) {
    NonContractualBehavior(); // Each datum encoded against its own row's pair, as below
  }

  // Packer 0 reads Dst in requests of four rows, and waits for the bank each request's rows are in to be the
  // packer's (Dst.md); it marks its last request as its client's "last" with ClrDatValid. Packer 1 waits for its
  // SrcS bank to be handed to it (SrcS.md).
  uint32_t Half = Wide ? 256 : 512;
  bool Wait0 = false;
  bool Wait1 = false;
  uint32_t Bank = 0;
  uint32_t NumRequests = (NumRows + 3) / 4;
  if (p == 0) {
    for (unsigned k = 0; k < NumRequests; ++k) {
      uint32_t a = QuasarPackRequestRow(Start, k, Strided, WrapBit);
      if (a >= 2 * Half) {
        UndefinedBehavior(); // A row past Dst
      }
      if (MX && Strided && a % 32 >= 16) {
        UnsupportedFunctionality(); // Blocks of two L1 rows from two pairs of register rows
      }
      Bank = (a >= Half) ^ DstClients[3].Bank;
      if (Bank == 0) {
        Wait0 = true;
      } else {
        Wait1 = true;
      }
    }
    QuasarPackWaitDst(Wait0, Wait1);
  }

  // The datums: row j of the pack (16 datums) is register row QuasarPackReadRow(...j...), converted in blocks of
  // two rows, rows 2i and 2i + 1 of the pack (a pack of one row: the row and nothing), or from an odd MX start the
  // aligned register pair holding the datum's own row; it goes to datum K0 + i of the buffer.
  uint32_t Count = 16 * NumRows;
  for (unsigned i = 0; i < Count; ++i) {
    uint32_t j = i / 16;
    uint32_t r = QuasarPackReadRow(p, Start, j, Strided, WrapBit);
    if (p == 1 && r >= (Wide ? 12 : 24)) {
      UndefinedBehavior(); // A row past SrcS
    }
    uint32_t Block0 = MXOdd ? r - r % 2 : QuasarPackReadRow(p, Start, j - j % 2, Strided, WrapBit);
    uint32_t Block1 = MXOdd ? r - r % 2 + 1 : j - j % 2 + 1 < NumRows ? QuasarPackReadRow(p, Start, j - j % 2 + 1, Strided, WrapBit) : 0xFFFFFFFF;
    uint32_t Steps = (L1DatumBits(Desc.Format) == 32 ? 2 * (j / 4) + i % 16 / 8 : j / 4) + 1;
    uint32_t RoundCount = QuasarPackRoundCount(QuasarPackRounders[QuasarPackRounder(r, Strided, i % 16)], Steps);
    QuasarPackWrite(p, InFormat, Desc, r, r - SrcSOffset, i % 16, Block0, Block1, K0 + i, L1DatumAddress(Desc, K0 + i),
                    RoundCount);
  }
  if (PackerConfig.STOCH_RND_EN) {
    QuasarPackStepRounders((L1DatumBits(Desc.Format) == 32 ? 2 : 1) * NumRequests);
  }

  // An MX pack's scales: each block's scale to its byte of the scale section, a block of two pack rows taking the
  // scale of the block of their register rows, or from an odd start of the aligned pair holding its first row; then
  // the scale bytes the pack's place covers past its blocks', and the padding after the tile's datums, are written 0:
  // a tile form covers the first 32, 16, 8, 4 or 2 bytes of the section, by the shape, and a face form the 8 bytes of
  // its face's eight blocks.
  if (MX) {
    uint32_t NumBlocks = NumRows / 2;
    for (unsigned m = 0; m < NumBlocks; ++m) {
      uint32_t r = QuasarPackReadRow(p, Start, 2 * m, Strided, WrapBit);
      uint32_t Block0 = MXOdd ? r - r % 2 : r;
      uint32_t Block1 = MXOdd ? r - r % 2 + 1 : QuasarPackReadRow(p, Start, 2 * m + 1, Strided, WrapBit);
      QuasarPackWriteScale(p, InFormat, Desc, Block0, Block1, L1ScaleAddress(Desc, K0 + 32 * m));
    }
    uint32_t TileAddress = 16 * Desc.L1Base + (K0 / n) * TileBytes(Desc);
    uint32_t FirstBlock = K0 % n / 32;
    uint32_t Lo = Tile ? 0 : FirstBlock - FirstBlock % 8;
    uint32_t Hi = Tile ? (Desc.TileY == 16 ? (Desc.TileZ == 4 ? 32 : 16) : Desc.TileY) : Lo + 8;
    for (unsigned b = 0; b < 32; ++b) {
      if (b >= Lo && b < Hi && (b < FirstBlock || b >= FirstBlock + NumBlocks)) {
        QuasarPackWriteZero(Desc, TileAddress + b);
      }
    }
    uint32_t DataEnd = ScaleSectionBytes(Desc) + n * L1DatumBits(Desc.Format) / 8;
    for (unsigned b = 0; b < 16; ++b) {
      if (DataEnd + b < TileBytes(Desc)) {
        QuasarPackWriteZero(Desc, TileAddress + DataEnd + b);
      }
    }
  }

  // The address counters step (ADCs.md): the tile counters by Pow2Inc of the face and row forms' tile steps, or
  // by the _TILE_INC forms' indices; the face and row counters by the _FACE_INC and _ROW_INC forms' indices, each
  // wrapped at the tile's faces or rows; the Dst tile counter at WRAP_TILE_DIM tiles, unless that is 0. RV_PACR's
  // Operand0 bits 25 and 26 step the Src and Dst tile counters by one.
  uint9_t SrcTileInc = RV && ((Operand0 >> 25) & 1) ? 1 : !Tile ? (1 << SrcTileStep) >> 1 : Inc ? SrcTileIdx : 0;
  uint8_t DstTileInc = RV && ((Operand0 >> 26) & 1) ? 1 : !Tile ? (1 << DstTileStep) >> 1 : Inc ? DstTileIdx : 0;
  AddressCounters[3 + p].Src.Tile += SrcTileInc;
  uint19_t NewSrcFace = AddressCounters[3 + p].Src.Face + (!Tile && Inc ? SrcFaceIdx : 0);
  AddressCounters[3 + p].Src.Face = NewSrcFace >= Desc.TileZ ? NewSrcFace - Desc.TileZ : NewSrcFace;
  uint12_t NewSrcRow = AddressCounters[3 + p].Src.Row + (Row && Inc ? SrcRowIdx : 0);
  AddressCounters[3 + p].Src.Row = NewSrcRow >= Desc.TileY ? NewSrcRow - Desc.TileY : NewSrcRow;
  uint18_t NewDstTile = AddressCounters[3 + p].Dst.Tile + DstTileInc;
  if (WrapTileDim != 0 && NewDstTile >= WrapTileDim) {
    NewDstTile -= WrapTileDim;
  }
  AddressCounters[3 + p].Dst.Tile = NewDstTile;
  uint19_t NewDstFace = AddressCounters[3 + p].Dst.Face + (!Tile && Inc ? DstFaceIdx : 0);
  AddressCounters[3 + p].Dst.Face = NewDstFace >= Desc.TileZ ? NewDstFace - Desc.TileZ : NewDstFace;
  uint12_t NewDstRow = AddressCounters[3 + p].Dst.Row + (Row && Inc ? DstRowIdx : 0);
  AddressCounters[3 + p].Dst.Row = NewDstRow >= Desc.TileY ? NewDstRow - Desc.TileY : NewDstRow;
  if (ClrDatValid) {
    // The next pack starts at the register's first row.
    AddressCounters[3 + p].Src.Tile = 0;
    AddressCounters[3 + p].Src.Face = 0;
    AddressCounters[3 + p].Src.Row = 0;
    QuasarPackHandOff(p, Bank);
  }
}

// The register row packer 0's k-th Dst read request names: the second request names Start + 4, or Start + 64 with
// READ_MODE bit 0 (a strided read); each later one steps the same from the one before, unless that step changes
// address bit WrapBit (a half of Dst, or with DEST_REG_WRAP_MODE bit 0 the next bit up): then it names w + 1 instead,
// w starting at Start and counting such wraps.
uint32_t QuasarPackRequestRow(uint32_t Start, uint32_t k, bool Strided, uint32_t WrapBit) {
  uint32_t Step = Strided ? 64 : 4;
  uint32_t a = Start;
  uint32_t w = Start;
  if (k >= 1) {
    a = Start + Step;
  }
  for (unsigned i = 2; i < 16; ++i) {
    uint32_t Next = a + Step;
    if (i <= k) {
      if (((a >> WrapBit) & 1) != ((Next >> WrapBit) & 1)) {
        w += 1;
        a = w;
      } else {
        a = Next;
      }
    }
  }
  return a;
}

// The register row packer p reads for row j of a pack whose first row is Start: each request names four rows, the
// aligned group of four holding its address, and they come out starting at the address's own row, wrapping inside
// the group; with READ_MODE bit 0, the four rows 16 apart in the address's aligned 64, likewise. Packer 1's requests
// step by four.
uint32_t QuasarPackReadRow(uint32_t p, uint32_t Start, uint32_t j, bool Strided, uint32_t WrapBit) {
  uint32_t a = p == 0 ? QuasarPackRequestRow(Start, j / 4, Strided, WrapBit) : Start + 4 * (j / 4);
  return Strided ? a - a % 64 + (a % 64 + 16 * (j % 4)) % 64 : a - a % 4 + (a + j % 4) % 4;
}

// Packer 0 waits, as client 3 of Dst (Dst.md), for each bank of Dst that a flag names.
void QuasarPackWaitDst(bool Bank0, bool Bank1) {
  auto& ConfigState = Config[0];
  for (unsigned b = 0; b < 2; ++b) {
    if (b == 0 ? Bank0 : Bank1) {
      DstWait(b, ConfigState.PACK_DEST_DVALID_CTRL_wait_mask, ConfigState.PACK_DEST_DVALID_CTRL_wait_polarity);
    }
  }
}

// What the conversion reads of packer p's configuration (FormatConversion.md), with its register and L1 formats.
QuasarPackSettings QuasarPackSettingsOf(uint32_t p, uint8_t InFormat, uint8_t OutFormat) {
  auto& ConfigState = Config[0];
  auto& PackerConfig = ConfigState.THCON_PACKER[p];
  QuasarPackSettings s;
  s.InFormat = InFormat;
  s.OutFormat = OutFormat;
  s.ReluMode = PackerConfig.RELU_MODE;
  s.ReluThreshold = PackerConfig.RELU_THRESHOLD;
  s.ExpThresholdEn = PackerConfig.EXP_THRESHOLD_EN;
  s.ExpThreshold = PackerConfig.EXP_THRESHOLD;
  s.EdgeMaskMode = PackerConfig.EDGE_MASK_MODE & 1;
  s.FP8OverflowEn = ConfigState.FMT_CTRL_FP8_OVF_EN;
  s.NegZeroInf = ConfigState.FMT_CTRL_MXINT_NEGZERO_EQ_NEGINF;
  s.RoundToInf = ConfigState.FMT_CTRL_MX_BLOCK_EXP_RND_TO_INF;
  return s;
}

// The 32 datums of the block of register rows Block0 and Block1 as packer p reads them (datums 0 to 15 from Block0,
// 16 to 31 from Block1; a Block1 of 0xFFFFFFFF is zeros), and whether the edge mask selects each, from its row
// without packer 1's SrcS offset.
void QuasarPackReadBlock(uint32_t p, uint8_t InFormat, uint32_t Block0, uint32_t Block1, uint16_t Hi[32],
                         uint16_t Lo[32], bool EdgeMasked[32]) {
  auto& PackerConfig = Config[0].THCON_PACKER[p];
  bool Wide = InFormat == FP32 || InFormat == INT32;
  uint32_t SrcSOffset = p == 1 && !PackerConfig.DISABLE_SRCS_OFFSET ? (Wide ? 8 : 16) : 0;
  for (unsigned i = 0; i < 32; ++i) {
    uint32_t Row = i < 16 ? Block0 : Block1;
    uint32_t Column = i % 16;
    Hi[i] = 0;
    Lo[i] = 0;
    EdgeMasked[i] = false;
    if (Row == 0xFFFFFFFF) { continue; }
    if (p == 0) {
      // Dst16b, or Dst32b for a 32-bit register format, with the packer's bank XORed into the row's top bit; a row
      // whose zero flag is set reads as zero.
      uint10_t r = Row ^ (DstClients[3].Bank << (Wide ? 8 : 9));
      uint10_t HiRow = Wide ? Adj32(r) : r;
      if (DstRowValid[HiRow]) {
        Hi[i] = DstBits[HiRow][Column];
        Lo[i] = Wide ? DstBits[Adj32Low(r)][Column] : 0;
      }
    } else {
      // The SrcS bank packer 1 holds: a 32-bit row's high half is 16-bit row 8 * (Row / 4) + Row % 4, its low half
      // the row four on.
      uint32_t HiRow = Wide ? 8 * (Row / 4) + Row % 4 : Row;
      Hi[i] = SrcSBits[SrcSClients[3].Bank][HiRow][Column];
      Lo[i] = Wide ? SrcSBits[SrcSClients[3].Bank][HiRow + 4][Column] : 0;
    }
    EdgeMasked[i] = QuasarPackEdgeMasked(PackerConfig.EDGE_MASK, PackerConfig.EDGE_MASK_SELECT_FACE, Row - SrcSOffset,
                                         Column);
  }
}

// The datum in column Column of register row RegRow (one of Block0 and Block1), converted within its block, to datum
// L1Datum of the buffer at byte L1Address; the integer descale takes row MaskRow, and stochastic rounding Count.
void QuasarPackWrite(uint32_t p, uint8_t InFormat, BufferDescriptor Desc, uint32_t RegRow, uint32_t MaskRow,
                     uint32_t Column, uint32_t Block0, uint32_t Block1, uint32_t L1Datum, uint32_t L1Address,
                     uint32_t Count) {
  auto& ConfigState = Config[0];
  auto& PackerConfig = ConfigState.THCON_PACKER[p];
  uint16_t Hi[32];
  uint16_t Lo[32];
  bool EdgeMasked[32];
  QuasarPackReadBlock(p, InFormat, Block0, Block1, Hi, Lo, EdgeMasked);
  uint8_t Values[64];
  for (unsigned k = 0; k < 64; ++k) {
    Values[k] = ConfigState.INT_DESCALE_VALUES_SEC_V[k / 4] >> (8 * (k % 4));
  }
  uint5_t Descale = QuasarPackDescale(PackerConfig.INT_DESCALE_ENABLE, PackerConfig.INT_DESCALE_MODE, Values,
                                      Desc.TileY, Desc.TileZ, MaskRow, Column);
  uint32_t i = (RegRow == Block0 ? 0 : 16) + Column;
  QuasarPackSettings Settings = QuasarPackSettingsOf(p, InFormat, Desc.Format);
  QuasarPackScales b = QuasarPackBlockScales(Settings, Hi, Lo, EdgeMasked);
  uint32_t Bits = 0;
  if (!PackerConfig.ZERO_WRITE) {
    Bits = QuasarPackDatumBits(Settings, b, Hi[i], Lo[i], EdgeMasked[i], Descale, PackerConfig.STOCH_RND_EN, Count);
  }
  QuasarPackWriteBits(p, Desc, L1Datum, L1Address, Bits);
}

// The scale of the block of register rows Block0 and Block1, to byte L1Address.
void QuasarPackWriteScale(uint32_t p, uint8_t InFormat, BufferDescriptor Desc, uint32_t Block0, uint32_t Block1,
                          uint32_t L1Address) {
  uint16_t Hi[32];
  uint16_t Lo[32];
  bool EdgeMasked[32];
  QuasarPackReadBlock(p, InFormat, Block0, Block1, Hi, Lo, EdgeMasked);
  uint8_t Scale = 0;
  if (!Config[0].THCON_PACKER[p].ZERO_WRITE) {
    Scale = QuasarPackBlockScales(QuasarPackSettingsOf(p, InFormat, Desc.Format), Hi, Lo, EdgeMasked).Scale;
  }
  *(uint8_t*)QuasarPackFIFO(Desc, L1Address) = Scale;
}

void QuasarPackWriteZero(BufferDescriptor Desc, uint32_t L1Address) {
  *(uint8_t*)QuasarPackFIFO(Desc, L1Address) = 0;
}

// The byte a pack's byte address Address reaches: in a FIFO buffer (BufferDescriptors.md), a 16-byte word past
// L1Limit moves back by the FIFO's size.
uint32_t QuasarPackFIFO(BufferDescriptor Desc, uint32_t Address) {
  uint32_t Word = Address / 16;
  if (Desc.L1Limit == 0 || Word <= Desc.L1Limit) {
    return Address;
  }
  uint32_t Size = Desc.L1Limit - Desc.L1Base + 1;
  if (Word - Size > Desc.L1Limit) {
    UnsupportedFunctionality(); // More than one FIFO size past L1Limit
  }
  return Address - 16 * Size;
}

// The low L1DatumBits(Desc.Format) bits of Bits as datum L1Datum of the buffer, at byte L1Address: a datum of fewer
// than eight bits shares its byte (BufferDescriptors.md), and wider ones are written a byte at a time, low byte first.
void QuasarPackWriteBits(uint32_t p, BufferDescriptor Desc, uint32_t L1Datum, uint32_t L1Address, uint32_t Bits) {
  uint32_t w = L1DatumBits(Desc.Format);
  if (w < 8) {
    uint32_t Shift = (L1Datum * w) % 8;
    uint8_t Mask = ((1 << w) - 1) << Shift;
    uint8_t* Byte = (uint8_t*)QuasarPackFIFO(Desc, L1Address);
    *Byte = (*Byte & ~Mask) | ((Bits << Shift) & Mask);
  } else {
    for (unsigned k = 0; k < w / 8; ++k) {
      QuasarPackWriteByte(p, Desc, L1Address + k, Bits >> (8 * k));
    }
  }
}

// With THCON_PACKER<p>_REG0_L1_ACC, a packer adds what it writes into what L1 holds, a lane at a time
// (Accumulation.md): 2 bytes for FP16 and BF16, 1 for INT8 and UINT8, and 4 for the other formats (FP8_E5M2, FP8_E4M3
// and INT16 included, which are added as FP32). A pack writes each lane's bytes in order; each byte waits in
// QuasarPackLane until the last byte of its lane comes.
uint8_t QuasarPackLane[4];

void QuasarPackWriteByte(uint32_t p, BufferDescriptor Desc, uint32_t Address, uint8_t Value) {
  uint32_t a = QuasarPackFIFO(Desc, Address);
  if (!Config[0].THCON_PACKER[p].L1_ACC) {
    *(uint8_t*)a = Value;
    return;
  }
  uint8_t f = Desc.Format;
  uint32_t LaneBytes = f in {FP16, BF16} ? 2 : f in {INT8, UINT8} ? 1 : 4;
  QuasarPackLane[a % LaneBytes] = Value;
  if (a % LaneBytes == LaneBytes - 1) {
    uint32_t First = a - (LaneBytes - 1);
    uint32_t Old = 0;
    uint32_t New = 0;
    for (unsigned k = 0; k < LaneBytes; ++k) {
      Old |= (uint32_t)*(uint8_t*)(First + k) << (8 * k);
      New |= (uint32_t)QuasarPackLane[k] << (8 * k);
    }
    uint32_t Sum;
    if (f in {FP16, BF16}) { Sum = QuasarL1Accumulate16(f == FP16, Old, New); }
    else if (f == INT32) { Sum = QuasarL1AccumulateINT32(Old, New); }
    else if (f == INT8) { Sum = QuasarL1AccumulateINT8(Old, New); }
    else if (f == UINT8) { Sum = L1AccumulateUINT8(Old, New); }
    else { Sum = L1AccumulateFP32(Old, New); }
    for (unsigned k = 0; k < LaneBytes; ++k) {
      *(uint8_t*)(First + k) = Sum >> (8 * k);
    }
  }
}

// The rows go back: packer 0's as a "last" of client 3 on Dst bank Bank, packer 1's SrcS bank to the Vector Unit.
void QuasarPackHandOff(uint32_t p, uint32_t Bank) {
  auto& ConfigState = Config[0];
  if (p == 0) {
    DstLast(3, Bank, ConfigState.PACK_DEST_DVALID_CTRL_toggle_mask,
            ConfigState.PACK_DEST_DVALID_CTRL_disable_auto_bank_id_toggle);
  } else {
    SrcSPackerDone();
  }
}
```

`QuasarPackWrite` reads the 32 datums of its block, from [`Dst`](../Dst.md) (packer 0) or the bank of [`SrcS`](../SrcS.md) that packer 1 holds, converts them ([format conversion](FormatConversion.md#quasar)), and writes its own datum to L1, where `ZERO_WRITE` writes 0 in its place; an MX block's scale goes to its byte the same way, and every write is wrapped in a [FIFO buffer](../BufferDescriptors.md#fifo-buffers). Packer 0's "last" marks every earlier read of packer 0 done. `QuasarPackDescale`, `QuasarPackSettings`, `QuasarPackBlockScales` and `QuasarPackDatumBits` are with the [format conversion](FormatConversion.md#quasar), with `QuasarPackRounders`, `QuasarPackRounder`, `QuasarPackRoundCount` and `QuasarPackStepRounders` (which `QuasarPack` calls) under its [stochastic rounding](FormatConversion.md#stochastic-rounding), `QuasarPackEdgeMasked` is with the [edge mask](EdgeMasking.md#quasar), the `L1Accumulate` functions are with [accumulation](Accumulation.md#quasar), `Adj32`, `Adj32Low`, `DstWait` and `DstLast` are with [`Dst`](../Dst.md), and `SrcSPackerDone` is with [`SrcS`](../SrcS.md).

Packer 0 keeps one bit of state of its own, which an MX `PACR_UNTILIZE` toggles:

```c
bool QuasarOddMXUntilizes = false;
```

Behind an odd number of MX `PACR_UNTILIZE`s, packer 0's next pack's first writes on one of its L1 write paths go to the untilize's L1 address, and a `PACR_UNTILIZE` that is not MX never finishes; so any packer-0 pack other than an MX `PACR_UNTILIZE` while it is `true` is `UndefinedBehavior`. Software should run MX `PACR_UNTILIZE`s in pairs.

From an odd start row (`SRC_ADDR_OFFSET` odd, say), an MX pack of packer 0 still converts aligned pairs of `Dst` rows: each datum is encoded against the block of the pair holding its own row, and each L1 block's scale is that of the pair holding the block's first row, so every L1 block's second row is encoded against a scale the block does not carry. This is `NonContractualBehavior`, and so is anything relying on it.
