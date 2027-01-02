# `UNPACR` (Move datums from L1 to `SrcA` or `SrcB` or `Dst`)

**Summary:** Issue work to one unpacker, moving some number of datums from L1 to [`SrcA` or `SrcB`](SrcASrcB.md) or [`Dst`](Dst.md).

Quasar does not have `UNPACR`.

**Backend execution unit:** [Unpackers](Unpackers/README.md)

## Syntax

```c
TT_OP_UNPACR(/* u1 */ WhichUnpacker,
           ((/* u2 */ Ch1YInc) << 6) +
           ((/* u2 */ Ch1ZInc) << 4) +
           ((/* u2 */ Ch0YInc) << 2) +
             /* u2 */ Ch0ZInc,
             false,
             /* u3 */ ContextNumber,
             /* u2 */ ContextADC,
             /* bool */ MultiContextMode,
             /* bool */ FlipSrc,
             false,
             /* bool */ AllDatumsAreZero,
             /* bool */ UseContextCounter,
             /* bool */ RowSearch,
             false,
             true)
```

## Encoding

![](../../Diagrams/Out/Bits32_UNPACR_Regular.svg)

## Functional model

```c
if (RowSearch || UseContextCounter || !MultiContextMode) {
  NonContractualBehavior(); // No known usage
}
if (ContextADC || ContextNumber) {
  NonContractualBehavior(); // No known usage
}

// Start by reading some configuration:
uint1_t StateID = ThreadConfig[CurrentThread].CFG_STATE_ID_StateID;
auto& ConfigState = Config[StateID];
auto& CurrentUnpacker = Unpackers[WhichUnpacker];

uint3_t WhichContext;
uint2_t WhichADC;
if (MultiContextMode) {
  if (UseContextCounter) {
    WhichContext = CurrentUnpacker.ContextCounter[CurrentThread];
  } else {
    WhichContext = ContextNumber;
  }
  WhichContext += ThreadConfig[CurrentThread].UNPACK_MISC_CFG_CfgContextOffset[WhichUnpacker];
  WhichADC = ContextADC;
  if (WhichContext >= 2) {
    if (WhichUnpacker == 0) {
      NonContractualBehavior(); // No known usage of contexts past 1
    } else {
      // Unpacker 1 has no configuration past context 1: it reads compressed input from L1 address 0
      UndefinedBehavior(); // Can hang the unpacker
    }
  }
  if (WhichADC == 3) { UndefinedBehavior(); } // There is no ADC 3: X, X end and Y come from counters that don't exist
} else {
  WhichContext = 0;
  WhichADC = CurrentThread;
}

// Determine initial input address(es) and input datum count:
auto& ConfigDescriptor = ConfigState.THCON_SEC[WhichUnpacker].REG0_TileDescriptor;

bool IsUncompressed;
if (MultiContextMode) {
  IsUncompressed = ConfigState.THCON_SEC[WhichUnpacker].REG2_Disable_zero_compress_cntx[WhichContext];
} else {
  IsUncompressed = ConfigDescriptor.IsUncompressed;
}
if (!IsUncompressed) {
  UnsupportedFunctionality(); // No known usage
}

uint16_t XDim;
if (MultiContextMode && WhichUnpacker == 0) {
  XDim = ConfigState.THCON_SEC[WhichUnpacker].REG5_Tile_x_dim_cntx[WhichContext & 3];
} else {
  XDim = ConfigDescriptor.XDim;
}
uint8_t YDim = ConfigDescriptor.YDim;
uint8_t ZDim = ConfigDescriptor.ZDim ? ConfigDescriptor.ZDim : 1;
uint8_t WDim = ConfigDescriptor.WDim ? ConfigDescriptor.WDim : 1;

uint4_t InDataFormat;
uint4_t OutDataFormat;
if (MultiContextMode && ConfigState.THCON_SEC[WhichUnpacker].REG2_Ovrd_data_format) {
  NonContractualBehavior(); // No known usage
  InDataFormat  = ConfigState.THCON_SEC[WhichUnpacker].REG7_Unpack_data_format_cntx[WhichContext];
  OutDataFormat = ConfigState.THCON_SEC[WhichUnpacker].REG7_Unpack_out_data_format_cntx[WhichContext];
} else {
  InDataFormat  = ConfigDescriptor.InDataFormat;
  OutDataFormat = ConfigState.THCON_SEC[WhichUnpacker].REG2_Out_data_format;
}
float DatumSizeBytes;
switch (InDataFormat) {
case BFP2: case BFP2a:            DatumSizeBytes = 0.25; break;
case BFP4: case BFP4a:            DatumSizeBytes = 0.5; break;
case BFP8: case BFP8a:            DatumSizeBytes = 1; break;
case FP8:             case INT8:  DatumSizeBytes = 1; break;
case FP16: case BF16: case INT16: DatumSizeBytes = 2; break;
case FP32: case TF32: case INT32: DatumSizeBytes = 4; break;
}
bool Exponent4b = false; // for FP8 only
if (TTArchitecture == Blackhole) {
  Exponent4b = ConfigState.THCON_SEC[WhichUnpacker].REG1_Unp_LF8_4b_exp;
}

uint32_t InAddr;
if (MultiContextMode && WhichContext != 0) {
  InAddr = ConfigState.THCON_SEC[WhichUnpacker].REG3_Base_cntx[WhichContext].address
         +(ConfigState.THCON_SEC[WhichUnpacker].REG7_Offset_cntx[WhichContext & 3].address & 0xffff);
} else {
  InAddr = ConfigState.THCON_SEC[WhichUnpacker].REG3_Base_address
         +(ConfigState.THCON_SEC[WhichUnpacker].REG7_Offset_address & 0xffff);
}
InAddr = (InAddr + 1 + ConfigDescriptor.DigestSize) * 16;

uint16_t* InAddr_RowStart = nullptr; // Used only when !IsUncompressed
if (!IsUncompressed) {
  InAddr_RowStart = (uint16_t*)InAddr;
  if (ConfigDescriptor.BlobsPerXYPlane) {
    auto NumBlobs = ConfigDescriptor.BlobsPerXYPlane * ZDim * WDim;
    InAddr += ((NumBlobs + 1) * sizeof(uint16_t) + 15) / 16 * 16;
  } else {
    auto NumRows = YDim * ZDim * WDim;
    InAddr += ((NumRows + 1) * sizeof(uint16_t) + 15) / 16 * 16;
  }
}

if (ConfigState.THCON_SEC[WhichUnpacker].REG2_Force_shared_exp) {
  NonContractualBehavior(); // No known usage
}
double InAddr_Exponents = 0; // Used only when BfpExpStream
bool BfpExpStream = IsBFPFormat(InDataFormat) && !ConfigState.THCON_SEC[WhichUnpacker].REG2_Force_shared_exp;
if (BfpExpStream) {
  InAddr_Exponents = InAddr;
  if (InDataFormat == BFP8 || InDataFormat == BFP8a || !ConfigDescriptor.NoBFPExpSection) {
    // The hardware counts the rows and the 16-byte units of exponents in 16 bits each, wrapping.
    uint16_t NumRows = YDim * ZDim * WDim;
    uint16_t NumExponentUnits = (uint32_t(XDim) * NumRows + 255) / 256;
    InAddr += NumExponentUnits * 16;
  }
}

uint32_t FirstDatum;
uint32_t FirstX = 0; // The X of the first datum, without RowSearch
uint32_t InputNumDatums;
uint32_t DecompressDrop = 0;
uint32_t DecompressNumDatums = UINT32_MAX;
auto& ADC_XY = ADCs[WhichADC     ].Unpacker[WhichUnpacker].Channel[0];
auto& ADC_ZW = ADCs[CurrentThread].Unpacker[WhichUnpacker].Channel[0];
if (IsUncompressed) {
  uint32_t XPos;
  uint32_t YPos;
  uint32_t XEnd;
  if (!RowSearch) {
    XPos = ADC_XY.X & 0x1fff;
    YPos = ADC_XY.Y & 0xff;
    XEnd = (ADCs[WhichADC].Unpacker[WhichUnpacker].Channel[1].X & 0x1fff) + 1;
  } else if (ConfigDescriptor.BlobsPerXYPlane) {
    uint4_t BlobsYStart[8];
    if (MultiContextMode && WhichUnpacker == 0) {
      BlobsYStart = ConfigState.UNP0_BLOBS_Y_START_CNTX[WhichContext & 2].blobs_y_start;
    } else {
      BlobsYStart = ConfigDescriptor.BlobsYStart;
    }
    XPos = BlobsYStart[ADC_XY.Y & 7] << 4;
    YPos = 0;
    uint32_t X71 = (ADC_XY.X & 7) + 1;
    if (X71 == ConfigDescriptor.BlobsPerXYPlane) {
      XEnd = XDim & 0x1f0;
    } else {
      XEnd = BlobsYStart[X71 & 7] << 4;
    }
    if (XEnd == 0) {
      UndefinedBehavior(); // Hardware's search for the end goes wrong
    }
  } else {
    XPos = 0;
    YPos = ADC_XY.Y & 0xff;
    XEnd = ADCs[WhichADC].Unpacker[WhichUnpacker].Channel[1].X;
  }
  // X reaches the input address generator as a 13-bit value, which then gets scaled into a
  // nibble offset held in a 14-bit field, i.e. 8192 bytes of datums.
  uint32_t XLimit = 8192 / max(1., DatumSizeBytes);
  if ((XPos >= XLimit) || (XEnd > XLimit)) {
    if ((XEnd > XPos) && (XPos / XLimit != (XEnd - 1) / XLimit)) {
      UndefinedBehavior(); // Across a multiple of XLimit, which can hang the unpacker
    }
    NonContractualBehavior(); // No known usage; the offset wraps around within the 14-bit field
    XEnd -= XPos / XLimit * XLimit;
    XPos %= XLimit;
  }
  if (XEnd < XPos) {
    UndefinedBehavior(); // Hardware searches for an end address that it has already passed
  }
  FirstDatum = (((ADC_ZW.W & 0xff) * ZDim + (ADC_ZW.Z & 0xff)) * YDim + YPos) * XDim + XPos;
  FirstX = XPos;
  InputNumDatums = XEnd - XPos;
} else {
  if (ConfigDescriptor.BlobsPerXYPlane) {
    UndefinedBehavior(); // Decompression with blobs is not described
  }
  InAddr_RowStart += ((ADC_ZW.W & 0xff) * ZDim + (ADC_ZW.Z & 0xff)) * YDim;
  uint32_t FirstRow = ADC_XY.Y & 0xff;
  uint32_t LastRow = RowSearch ? (ADC_XY.X & 0xff) : FirstRow;
  for (unsigned Row = FirstRow; Row <= LastRow; ++Row) {
    // Each row read must be laid out as a packer writes it: no zeroes before its first datum, and exactly XDim
    // datums once decompressed. Otherwise the unpacker can hang.
    uint32_t RowLength = 0;
    for (unsigned d = InAddr_RowStart[Row]; d < InAddr_RowStart[Row + 1]; ++d) {
      uint4_t Zeroes = ReadL1Bytes(InAddr + (d / 32) * (32 * DatumSizeBytes + 16) + 32 * DatumSizeBytes + (d % 32) * 0.5, 0.5);
      if (d == InAddr_RowStart[Row] && Zeroes != 0) { UndefinedBehavior(); }
      RowLength += Zeroes + 1;
    }
    if (RowLength != XDim) { UndefinedBehavior(); }
  }
  FirstDatum = InAddr_RowStart[FirstRow];
  InputNumDatums = UINT32_MAX; // Using DecompressNumDatums instead.
  uint32_t XEnd = ADCs[WhichADC].Unpacker[WhichUnpacker].Channel[1].X;
  if (RowSearch) {
    DecompressNumDatums = XEnd;
    if (XEnd == 0 || XEnd > (LastRow + 1 - FirstRow) * XDim) {
      UndefinedBehavior(); // The unpacker hangs
    }
  } else {
    DecompressDrop = ADC_XY.X;
    DecompressNumDatums = XEnd + 1 - DecompressDrop;
    if (XEnd < ADC_XY.X || XEnd >= XDim) {
      UndefinedBehavior(); // X end before X, or past the row
    }
  }
}

double InAddr_Datums = InAddr;
double InAddr_Deltas;
InAddr_Exponents += (FirstDatum % 65536) / 16.;
if (IsUncompressed) {
  InAddr_Datums += FirstDatum * DatumSizeBytes;
  InAddr_Deltas = 0; // Not used
} else {
  InAddr_Datums += (FirstDatum / 32) * (32 * DatumSizeBytes + 32 * 0.5);
  InAddr_Deltas = InAddr_Datums + 32 * DatumSizeBytes;
  InAddr_Datums += (FirstDatum % 32) * DatumSizeBytes;
  InAddr_Deltas += (FirstDatum % 32) * 0.5;
}

auto WrapAddr = [&](auto addr) {
  if (addr > ConfigState.THCON_SEC[WhichUnpacker].Unpack_limit_address * 16) {
    addr -= ConfigState.THCON_SEC[WhichUnpacker].Unpack_fifo_size * 16;
  }
  return addr;
};
InAddr_Exponents = WrapAddr(InAddr_Exponents);
InAddr_Datums = WrapAddr(InAddr_Datums);
InAddr_Deltas = WrapAddr(InAddr_Deltas);

uint32_t UnpackRowWidth; // Number of datums to read before advancing by RowStride
uint32_t RowStride; // Bytes from the start of one row of input to the next
if (TTArchitecture == Blackhole) {
  UnpackRowWidth = (DatumSizeBytes <= 1) ? 16 : 32;
} else { // Wormhole
  UnpackRowWidth = 16;
}

bool DiscontiguousInputRows = ConfigState.THCON_SEC[WhichUnpacker].REG2_Tileize_mode;
if (DiscontiguousInputRows) {
  if (InDataFormat == BFP2 || InDataFormat == BFP2a) {
    UndefinedBehavior(); // Tileize reads BFP2 at x4 (it is otherwise always read at x1), and some runs hang
  }
  RowStride = (ConfigState.THCON_SEC[WhichUnpacker].REG2_Shift_amount_cntx[0] <<  4)
            | (ConfigState.THCON_SEC[WhichUnpacker].REG2_Shift_amount_cntx[1] <<  8)
            | (ConfigState.THCON_SEC[WhichUnpacker].REG2_Shift_amount_cntx[2] << 12);
  // Note that each Shift_amount_cntx is a 4-bit field, so there's 12 bits of
  // precision here, and therefore the maximum RowStride is 65520 bytes.
  if (DatumSizeBytes == 0.5) {
    // BFP4 is read 64 bytes at a time, and each 64 bytes is four times RowStride after the previous
    UnpackRowWidth = 128;
    RowStride *= 4;
  }
} else {
  RowStride = DatumSizeBytes * UnpackRowWidth;
}

// Determine initial output address:
bool UnpackToDst;
bool Transpose = ConfigState.THCON_SEC[WhichUnpacker].REG2_Haloize_mode;
if (WhichUnpacker == 0) {
  if (MultiContextMode) {
    UnpackToDst = ConfigState.THCON_SEC[WhichUnpacker].REG2_Unpack_if_sel_cntx[WhichContext];
  } else {
    UnpackToDst = ConfigState.THCON_SEC[WhichUnpacker].REG2_Unpack_If_Sel;
  }
} else {
  UnpackToDst = false;
  if (Transpose) {
    NonContractualBehavior();
    Transpose = false; // Current silicon ignores Transpose on unpacker 1 (not architecturally guaranteed)
  }
}
if ((TTArchitecture == Blackhole) && !UnpackToDst) {
  // Some pairs that FormatConversion calls UndefinedBehavior run on Blackhole as if they were legal:
  if (InDataFormat == TF32 && OutDataFormat in {TF32, BF16, FP16}) {
    NonContractualBehavior();
    InDataFormat = FP32;
  } else if ((OutDataFormat == TF32 && InDataFormat in {BF16, BFP8, BFP4, BFP2})
          || (OutDataFormat == BFP8 && InDataFormat in {BFP4, BFP2})
          || (OutDataFormat == BFP4 && InDataFormat == BFP2)
          || (WhichUnpacker == 1 && OutDataFormat == BF16 && InDataFormat in {BFP4, BFP2})
          || (WhichUnpacker == 1 && OutDataFormat == FP16 && InDataFormat in {BFP4a, BFP2a})) {
    NonContractualBehavior();
    // Everything that depends on OutDataFormat follows InDataFormat instead: the datums, the units of OutAddr,
    // and the format recorded for the bank.
    OutDataFormat = InDataFormat;
  }
}

auto& ADC_Out = ADCs[CurrentThread].Unpacker[WhichUnpacker].Channel[1];
uint32_t OutAddr = ConfigState.UNP[WhichUnpacker].ADDR_BASE_REG_1_Base
     + ADC_Out.Y * ConfigState.UNP[WhichUnpacker].ADDR_CTRL_XY_REG_1_Ystride
     + ADC_Out.Z * ConfigState.UNP[WhichUnpacker].ADDR_CTRL_ZW_REG_1_Zstride
     + ADC_Out.W * ConfigState.UNP[WhichUnpacker].ADDR_CTRL_ZW_REG_1_Wstride;
if (OutDataFormat in {FP32, TF32, INT32}) {
  if ((OutAddr & 3) != 0) { UnsupportedFunctionality(); }
  OutAddr >>= 2;
} else if (OutDataFormat in {FP16, BF16, INT16}) {
  if (OutAddr.Bit[0]) { UnsupportedFunctionality(); }
  OutAddr >>= 1;
}
if (MultiContextMode && WhichUnpacker == 0) {
  uint32_t CtxOutAddr = ConfigState.THCON_SEC[WhichUnpacker].REG5_Dest_cntx[WhichContext & 3].address;
  if (UnpackToDst || ConfigState.UNP[WhichUnpacker].ADD_DEST_ADDR_CNTR_add_dest_addr_cntr) {
    OutAddr += CtxOutAddr;
  } else {
    OutAddr = CtxOutAddr;
  }
}
if ((OutAddr & 15) != 0 || ((WhichUnpacker == 0) && (OutAddr < 64))) {
  NonContractualBehavior(); // No known usage
}
if (ConfigState.THCON_SEC[WhichUnpacker].Unpack_Src_Reg_Set_Upd) {
  NonContractualBehavior(); // No known usage
}

uint4_t UpsampleZeroes = (1 << ConfigState.THCON_SEC[WhichUnpacker].REG2_Upsample_rate) - 1;
bool UpsampleInterleave = ConfigState.THCON_SEC[WhichUnpacker].REG2_Upsample_and_interleave;
uint4_t ColShift;
if (DiscontiguousInputRows || WhichUnpacker == 1) {
  ColShift = 0;
} else {
  ColShift = ConfigState.THCON_SEC[WhichUnpacker].REG2_Shift_amount_cntx[WhichContext & 3];
}
if (UpsampleZeroes || UpsampleInterleave || ColShift) {
  NonContractualBehavior(); // No known usage
}
if ((OutAddr & 15) != 0 && WhichUnpacker == 0 && !UnpackToDst && InputNumDatums != UINT32_MAX) {
  // From partway into a row, a run whose SrcA rows reach the next group of 16 (output rows 3 and 4, 19 and 20, ...)
  // loses some of its datums past the boundary.
  uint32_t FirstRow = OutAddr / 16, LastRow = (OutAddr + InputNumDatums * (UpsampleZeroes + 1) - 1) / 16;
  if (((FirstRow + 60) % 64) / 16 != ((LastRow + 60) % 64) / 16) { UndefinedBehavior(); }
}

// The datums' starting offset within a 16 byte word of L1 (a fraction of a byte for BFP4 and BFP2 datums).
double Misalignment = InAddr_Datums - floor(InAddr_Datums / 16.) * 16.;

// Check that various settings are compatible with each other:
if (Transpose || DiscontiguousInputRows) {
  // These modes require that InAddr_Datums start at an aligned 16 byte boundary.
  if (Misalignment != 0) {
    UnsupportedFunctionality();
  }
}
if (BfpExpStream) {
  // InAddr_Datums must start at an aligned 16 byte boundary, except that BFP4 and BFP2 datums can
  // start partway into a 16 byte word if they start a new exponent and also end within that word.
  // Otherwise, hardware can pair datums with the wrong exponents, or drop them.
  if (Misalignment != 0 && ((FirstDatum % 16) != 0 || Misalignment + InputNumDatums * DatumSizeBytes > 16)) {
    UnsupportedFunctionality();
  }
  if (IsUncompressed && (FirstDatum % 65536) + InputNumDatums > 65536) {
    // The datum index addressing the exponents is only 16 bits wide, and hardware sizes the exponent reads from the
    // first and last datums' indices, so a run across a multiple of 65536 asks for far more exponents than it uses.
    UndefinedBehavior(); // The unpacker can hang
  }
} else if (IsBFPFormat(InDataFormat) && DatumSizeBytes < 1) {
  // With REG2_Force_shared_exp there is no exponent stream, but BFP4 and BFP2 datums still arrive in 16 byte
  // words: a run that starts partway into a word must also end within that word. Otherwise, hardware garbles
  // or drops some of the datums.
  if (Misalignment != 0 && Misalignment + InputNumDatums * DatumSizeBytes > 16) {
    UnsupportedFunctionality();
  }
}
uint32_t ExtraDatum = 0;
if (IsUncompressed && DatumSizeBytes == 0.25 && InputNumDatums.Bit[0]) {
  // BFP2a/BFP2 datums are unpacked in pairs, so an odd count also unpacks the next datum from L1 into the position
  // after the last one.
  NonContractualBehavior(); // No known usage
  ExtraDatum = 1;
}
if (DiscontiguousInputRows && (UpsampleZeroes > 0 || !IsUncompressed)) {
  UndefinedBehavior();
}
if (!IsUncompressed && !(InDataFormat in {FP32, FP16, BF16, FP8})) {
  UndefinedBehavior(); // Decompression of other formats is not described
}
if (!IsUncompressed && (UpsampleZeroes > 0 || UnpackToDst || Transpose || ColShift || AllDatumsAreZero)) {
  UndefinedBehavior(); // Not described with decompression
}
if (UnpackToDst && (ColShift || Transpose)) {
  UnsupportedFunctionality();
}
if (UnpackToDst) {
  if (ThreadConfig[CurrentThread].SRCA_SET_SetOvrdWithAddr) {
    NonContractualBehavior(); // Not useful: rows 16 to 63 of each group of 64 mostly go to rows 0 to 15 (see the Dst write)
  }
} else {
  if (!ThreadConfig[CurrentThread].SRCA_SET_SetOvrdWithAddr) {
    NonContractualBehavior(); // No known usage
  }
}

uint2_t ThrottleMode = ConfigState.THCON_SEC[WhichUnpacker].REG2_Throttle_mode;
// BFP4a/BFP4 unpack at x4 with ThrottleMode == 2, and on Blackhole also by default, which changes some BFP4a results.
// On Blackhole, a run whose datums lie within two 16 byte words of L1 goes at x2 instead.
bool BFP4AtX4 = (DatumSizeBytes == 0.5) &&
                (ThrottleMode == 2 || ((TTArchitecture == Blackhole) &&
                                       !ConfigState.THCON_SEC[0].REG1_ovrd_default_throttle_mode));
if (DiscontiguousInputRows) {
  BFP4AtX4 = (DatumSizeBytes == 0.5); // Tileize always runs at x4
} else if ((TTArchitecture == Blackhole) &&
    floor((InAddr_Datums + InputNumDatums * DatumSizeBytes - 1) / 16.) - floor(InAddr_Datums / 16.) < 2) {
  BFP4AtX4 = false;
}
if ((TTArchitecture == Wormhole) && (ThrottleMode > 2)) {
  UnsupportedFunctionality(); // x8 ThrottleMode is illegal on Wormhole
}
if ((TTArchitecture == Blackhole) && ConfigState.THCON_SEC[0].REG1_ovrd_default_throttle_mode && (ThrottleMode == 3) && (DatumSizeBytes == 0.5 || DatumSizeBytes >= 2)) {
  // x8 ThrottleMode works on Blackhole only for 8-bit input (and BFP2a/BFP2, which always run at x1).
  // BFP4a/BFP4 can hang the unpacker, FP32 converted to FP16 or BF16 hangs it, and other 16-bit
  // and 32-bit input writes only half of its rows.
  UndefinedBehavior();
}
if (BfpExpStream && (DatumSizeBytes == 0.5) && (DiscontiguousInputRows || (TTArchitecture == Wormhole ? ThrottleMode == 2 : (ThrottleMode >= 2 || !ConfigState.THCON_SEC[0].REG1_ovrd_default_throttle_mode)))) {
  // At x4 (on Blackhole the default for BFP4a/BFP4), a run that starts partway into a group of 16 exponents
  // must end within that group; otherwise datums past the group boundary can get the wrong exponents, and
  // some such runs hang the unpacker or leave it in a state where later unpacks go wrong.
  if ((FirstDatum % 256) != 0 && FirstDatum + InputNumDatums > (FirstDatum / 256 + 1) * 256) {
    UndefinedBehavior();
  }
}
uint32_t BurstDropRows = 0, BurstDropStartRow = 0; // The SrcA burst drop, if any (see the SrcA write below)
bool X8BurstDrop = false; // Blackhole at x8: its own bursts (see the main loop)
uint32_t SrcBBurstRows = 1, SrcBBurstStartRow = 0; // SrcB's bursts, for its rows past 63 (see the SrcB write)
bool SrcBMisaligned = Misalignment != 0;
if (TTArchitecture == Wormhole && WhichUnpacker == 1) {
  uint32_t ThrottleBytes = 16u << (DatumSizeBytes == 0.25 ? 0 : ThrottleMode);
  SrcBBurstRows = std::min(std::max(uint32_t(ThrottleBytes / (16 * DatumSizeBytes)), 1u), 8u);
  SrcBBurstStartRow = OutAddr / 16;
}
uint32_t DstBurstRows = 0, DstBurstStartRow = 0; // Unpack to Dst with SetOvrdWithAddr (see the Dst write)
if (UnpackToDst && ThreadConfig[CurrentThread].SRCA_SET_SetOvrdWithAddr) {
  DstBurstStartRow = OutAddr / 16 - 4;
  if (Misalignment != 0 && (InputNumDatums == UINT32_MAX ||
      DstBurstStartRow / 16 != ((OutAddr + (InputNumDatums + ExtraDatum) * (UpsampleZeroes + 1) - 1) / 16 - 4) / 16)) {
    UnsupportedFunctionality(); // The datums reach Dst in groups that straddle rows, starting where is not described
  }
  uint2_t DstThrottleMode = ThrottleMode;
  if (DatumSizeBytes == 0.25) {
    DstThrottleMode = 0; // BFP2a/BFP2 always run at x1
  } else if ((TTArchitecture == Blackhole) && !ConfigState.THCON_SEC[0].REG1_ovrd_default_throttle_mode) {
    DstThrottleMode = (DatumSizeBytes == 1) ? 3 : 2;
  }
  uint32_t ThrottleBytes = 16u << DstThrottleMode;
  if ((TTArchitecture == Blackhole) && (DstThrottleMode == 2) && (DatumSizeBytes >= 2)) {
    ThrottleBytes = 128;
  }
  DstBurstRows = std::min(std::max(uint32_t(ThrottleBytes / (16 * DatumSizeBytes)), 1u), 8u);
}
bool SrcBX8 = false;
if (!UnpackToDst && (WhichUnpacker == 0 || TTArchitecture == Blackhole) && (InputNumDatums > 16)) { // check for SrcA (and on Blackhole SrcB) burst drop cases
  // This logic is mildly simplified and conservative vs. exact (rather complex) silicon behavior
  uint32_t RowOffset = (WhichUnpacker == 0) ? 4 : 0;
  uint32_t StartRow = OutAddr / 16 - RowOffset;
  if (DatumSizeBytes == 0.25) {
    ThrottleMode = 0; // BFP2a/BFP2 always run at x1
  } else if (DiscontiguousInputRows) {
    ThrottleMode = 2; // tileize always runs at x4, regardless of Throttle_mode
  } else if ((TTArchitecture == Blackhole) && !ConfigState.THCON_SEC[0].REG1_ovrd_default_throttle_mode) {
    ThrottleMode = (DatumSizeBytes == 1) ? 3 : 2; // 8-bit modes use x8, others use x4
  }
  uint32_t ThrottleBytes = 16u << ThrottleMode;
  if ((TTArchitecture == Blackhole) && (ThrottleMode == 2) && (DatumSizeBytes >= 2)) {
    ThrottleBytes = 128; // upgrade to x4 "2x"
  }
  uint32_t BurstRows = ThrottleBytes / (16 * DatumSizeBytes); // throughput / row_bytes
  BurstRows = std::max(BurstRows, 1u);
  BurstRows = std::min(BurstRows, 8u);
  if (TTArchitecture == Blackhole && WhichUnpacker == 1) {
    SrcBBurstRows = BurstRows;
    SrcBBurstStartRow = StartRow;
    SrcBX8 = (ThrottleMode == 3);
  }
  if ((StartRow & (BurstRows - 1)) != 0) {
    if (TTArchitecture == Blackhole && WhichUnpacker == 1) {
      NonContractualBehavior(); // No known usage; SrcB bursts drop nothing, but can lose writes to clock gating (see the SrcB write)
    } else if (OutAddr >= 64) {
      // SrcA bursts span 16-row set boundaries and drop writes, as described at the SrcA write below
      NonContractualBehavior(); // No known usage
      if (ThrottleMode == 3) {
        X8BurstDrop = true;
      } else {
        BurstDropRows = BurstRows;
        BurstDropStartRow = StartRow;
      }
    } else {
      UnsupportedFunctionality(); // Src bursts may span 16-row set boundaries and drop writes
      // Pseudocode below does not describe the exact burst drop behavior. Software must not
      // depend on the precise behavior; do not write software that triggers burst drops.
    }
  }
  // When the datums don't start at an aligned 16 byte boundary, the groups in which they reach SrcA (or on
  // Blackhole SrcB) straddle rows, and a group that straddles a 16-row set boundary loses its datums past the
  // boundary, at every throttle mode (e.g. Int16 at x1 from 2 bytes into a 16 byte word, written to SrcA rows
  // 16 to 37, leaves the first 7 datums of row 32 unwritten).
  uint32_t EndRow = (OutAddr + InputNumDatums - 1) / 16 - RowOffset;
  if (Misalignment != 0 && (StartRow / 16) != (EndRow / 16)) {
    UndefinedBehavior();
  }
}
if (FlipSrc && !UnpackToDst && DatumSizeBytes >= 1 && Misalignment != 0) {
  // When the datums don't start at an aligned 16 byte boundary, they reach SrcA or SrcB shifted, and whatever
  // the last group read from L1 doesn't fit in that group's write to SrcA or SrcB is written once more after
  // the unpack is done. With FlipSrc, that write comes after the bank is handed to the Matrix Unit: those
  // datums (the first few of the last row's final 16 byte group) are missing from the bank handed over, on
  // Wormhole they are written into the other bank instead, and the unpacker waits until the other bank is
  // free for the unpackers. Only x4 read groups (and on Blackhole x8 ones) can overflow.
  uint32_t GroupThrottle = ConfigState.THCON_SEC[WhichUnpacker].REG2_Throttle_mode;
  if ((TTArchitecture == Blackhole) && !ConfigState.THCON_SEC[0].REG1_ovrd_default_throttle_mode) {
    GroupThrottle = (DatumSizeBytes == 1) ? 3 : 2;
  }
  uint32_t GroupBytes = 0; // L1 bytes per read group, which is also the size of its write to SrcA or SrcB
  if (TTArchitecture == Wormhole) {
    if (GroupThrottle == 2) { GroupBytes = 64; }
  } else if (GroupThrottle >= 2) {
    GroupBytes = (DatumSizeBytes == 1) ? 64 : 128;
  }
  double OutPerInBytes = (InDataFormat == FP32 && (OutDataFormat == FP16 || OutDataFormat == BF16)) ? 0.5 : 1;
  uint32_t StartByte = Misalignment; // A whole number of bytes here
  uint32_t EndByte = StartByte + InputNumDatums * DatumSizeBytes;
  if (GroupBytes && EndByte > GroupBytes) {
    uint32_t LastGroupBytes = (EndByte - 1) % GroupBytes + 1;
    uint32_t Shift = (16 - StartByte * OutPerInBytes) % 16;
    if (Shift + LastGroupBytes * OutPerInBytes > GroupBytes) {
      UndefinedBehavior(); // On Blackhole this is conservative for 8-bit input into SrcB
    }
  }
}
if ((TTArchitecture == Blackhole) && DatumSizeBytes == 1) {
  // Hardware bug: at x4 or x8 (x8 being the default for 8-bit input), a run that starts partway into a 16 byte
  // word of L1 and goes past the first 128 bytes from the start of that word can write some of its datums with
  // values left over in the unpacker by its earlier UNPACRs (their L1 data, possibly in another format) rather than
  // the values in L1 (for BFP formats, only the exponents), whether to SrcA, SrcB or Dst. To Dst it can also write
  // a datum to the wrong row. It can also shift where a later UNPACR, on the other unpacker, writes its datums.
  uint32_t GroupThrottle = ConfigState.THCON_SEC[0].REG1_ovrd_default_throttle_mode ? ConfigState.THCON_SEC[WhichUnpacker].REG2_Throttle_mode : 3;
  uint32_t StartByte = Misalignment; // A whole number of bytes here
  if (GroupThrottle >= 2 && StartByte != 0 && StartByte + InputNumDatums > 128) {
    UndefinedBehavior();
  }
}

// Main unpack loop:
uint32_t X8BurstEnd = 0, X8BurstStartRow = 0;
for (unsigned i = 0; i < InputNumDatums + ExtraDatum && DecompressNumDatums;) {
  if ((X8BurstDrop || SrcBX8) && i == X8BurstEnd) {
    // Blackhole at x8 writes SrcA in bursts, each of 128 datums if it starts at an X that is a multiple of 128 with
    // a multiple of 128 datums left, else of 64.
    X8BurstStartRow = OutAddr / 16 - 4;
    bool Full = (FirstX + i) % 128 == 0 && (InputNumDatums - i) % 128 == 0;
    X8BurstEnd = i + (Full ? 128 : 64);
  }
  auto DatumBits = ReadL1Bytes(InAddr_Datums, DatumSizeBytes);
  InAddr_Datums += DatumSizeBytes;
  if ((++i % UnpackRowWidth) == 0) {
    InAddr_Datums -= DatumSizeBytes * UnpackRowWidth;
    InAddr_Datums += RowStride;
    InAddr_Datums = WrapAddr(InAddr_Datums);
  }
  uint8_t ExpBits = 0; // Used only for BFP formats
  if (IsBFPFormat(InDataFormat)) {
    if (ConfigState.THCON_SEC[WhichUnpacker].REG2_Force_shared_exp) {
      ExpBits = ConfigState.UNP[WhichUnpacker].FORCED_SHARED_EXP_shared_exp;
    } else {
      if (FirstDatum + i > 65536) {
        NonContractualBehavior(); // No known usage; the datum index addressing the exponents is only 16 bits wide
      }
      ExpBits = ReadL1Bytes(floor(InAddr_Exponents), 1);
      InAddr_Exponents += 1 / 16.;
      if (InAddr_Exponents == floor(InAddr_Exponents / 16.) * 16.) {
        InAddr_Exponents = WrapAddr(InAddr_Exponents);
      }
    }
  }
  uint4_t DecompressionZeroes = 0; // Zeroes before the datum
  if (!IsUncompressed) {
    DecompressionZeroes = ReadL1Bytes(InAddr_Deltas, 0.5);
    InAddr_Deltas += 0.5;
    if (InAddr_Deltas == floor(InAddr_Deltas / 16.) * 16.) {
      InAddr_Datums += 16;                  // Skip over 32 deltas
      InAddr_Deltas += 32 * DatumSizeBytes; // Skip over 32 datums
      InAddr_Deltas = WrapAddr(InAddr_Deltas);
    }
  }
  uint32_t Datum = FormatConversion(InDataFormat, OutDataFormat, DatumBits, ExpBits, WhichUnpacker, UnpackToDst, Exponent4b, BFP4AtX4);
  if (AllDatumsAreZero) {
    Datum = 0;
  }
  if (AllDatumsAreZero != CurrentUnpacker.LastAllDatumsAreZero && PreviousUnpacrMayStillBeRunning()) {
    Datum = UnpredictableValue(); // Zeroed or not by the previous UNPACR's AllDatumsAreZero; see "Instruction scheduling"
  }
  if (UpsampleZeroes == 7) {
    Datum = UnpredictableValue(); // Upsample_rate 3: some datums land as other values (the zeroes land as stated)
  }
  // Write any zeroes resulting from decompression, then the datum, out to SrcA / SrcB / Dst, each followed by any
  // zeroes resulting from upsampling:
  uint32_t InputDatum = Datum;
  for (unsigned j = 0; j <= DecompressionZeroes; ++j) {
    Datum = (j == DecompressionZeroes) ? InputDatum : 0;
    if (DecompressDrop) {--DecompressDrop; continue;}
    for (unsigned k = 0; k <= UpsampleZeroes; ++k, Datum = 0, ++OutAddr) {
      if (UpsampleInterleave && k != 0) { continue; }
      uint1_t Bank = CurrentUnpacker.SrcBank;
      uint32_t Row = (OutAddr / 16);
      uint4_t Col = OutAddr & 15;
      if (WhichUnpacker == 1) {
        // Write to SrcB:
        while (SrcB[Bank].AllowedClient != SrcClient::Unpackers) {
          wait;
        }
        uint32_t BurstFirstRow = SrcBX8 ? X8BurstStartRow + 4
                               : SrcBBurstStartRow + (Row - SrcBBurstStartRow) / SrcBBurstRows * SrcBBurstRows;
        // Hardware bug on Blackhole: the write can be lost to SrcB's clock gating (see SrcBGateQuarter in SrcASrcB.md)
        bool MayBeLost = TTArchitecture == Blackhole && (CurrentUnpacker.SrcBGateMoved || BurstFirstRow / 16 != Row / 16
          || ((ConfigState.THCON_SEC[1].Unpack_Src_Reg_Set_Upd || CurrentUnpacker.SrcRow[CurrentThread] != 0 || CurrentUnpacker.SrcBGateQuarter != 0)
              && !(Row < 16 && CurrentUnpacker.SrcRow[CurrentThread] / 16 == CurrentUnpacker.SrcBGateQuarter)));
        Row += CurrentUnpacker.SrcRow[CurrentThread];
        BurstFirstRow += CurrentUnpacker.SrcRow[CurrentThread];
        if (Row >= 64) {
          if (TTArchitecture == Wormhole && SrcBMisaligned && SrcBBurstStartRow + CurrentUnpacker.SrcRow[CurrentThread] < 64) {
            UnsupportedFunctionality(); // Some datums at the start of the wrapped rows are lost too
          }
          NonContractualBehavior(); // No known usage
          if (BurstFirstRow < 64) { continue; } // A burst that began below row 64 drops its datums past row 63
          Row &= 63; // One that began at row 64 or past wraps around
        }
        SrcB[Bank][Row][Col] = MayBeLost ? UnpredictableValue() : Datum;
      } else {
        while (SrcA[Bank].AllowedClient != SrcClient::Unpackers) {
          wait;
        }
        if (!UnpackToDst) {
          // Write to SrcA:
          if (Col < ColShift) { continue; }
          Row = Row < 4 ? Row + 60 : Row - 4; // Output rows 0 to 3 are SrcA rows 60 to 63
          Col -= ColShift;
          if (BurstDropRows) {
            // Rows are written in bursts of BurstDropRows rows, starting at BurstDropStartRow; a datum whose burst
            // began in a different group of 16 rows is not written.
            uint32_t BurstFirstRow = BurstDropStartRow + (Row - BurstDropStartRow) / BurstDropRows * BurstDropRows;
            if (BurstFirstRow / 16 != Row / 16) { continue; }
          }
          if (X8BurstDrop && X8BurstStartRow / 16 != Row / 16) {
            continue;
          }
          if (ThreadConfig[CurrentThread].SRCA_SET_SetOvrdWithAddr) {
            if (TTArchitecture == Blackhole) { // allowed for BH fast tilize
              Row &= 63;
            } else {
              if (Row >= 64) { UnsupportedFunctionality(); }
            }
          } else {
            if (Row >= 16) {
              if (TTArchitecture == Wormhole) { UnsupportedFunctionality(); }
              NonContractualBehavior(); // No known usage; the datum is not written
              continue;
            }
            Row += CurrentUnpacker.SrcRow[CurrentThread];
          }
          if (Transpose) {
            uint4_t RowLowBits = Row & 0xf;
            std::swap(RowLowBits, Col);
            Row = (Row & ~0xf) | RowLowBits;
          }
          SrcA[Bank][Row][Col] = Datum;
        } else {
          // Write to Dst (no SrcA bank is written, though the write still waits for SrcA[Bank] above):
          Row -= 4;
          if (DstBurstRows) {
            // Rows are written in bursts of DstBurstRows rows, starting at DstBurstStartRow; each burst's rows count
            // on from its first row with bits 4 and 5 cleared, so a burst that crosses a group of 16 rows goes past it.
            uint32_t BurstFirstRow = DstBurstStartRow + (Row - DstBurstStartRow) / DstBurstRows * DstBurstRows;
            Row = (BurstFirstRow & 0x3cf) + (Row - BurstFirstRow);
          }
          Row &= 0x3ff;
          if (OutDataFormat in {FP32, TF32, INT32}) {
            Dst32b[Row][Col] = Datum;
          } else {
            Dst16b[Row][Col] = Datum;
          }
        }
      }
    }
    if (--DecompressNumDatums == 0) { break; }
  }
}

// Update counters in preparation for next instruction:
if (UseContextCounter) { // With or without MultiContextMode
  uint3_t LastContext = (1 << ConfigState.THCON_SEC[WhichUnpacker].Context_count) - 1;
  if (TTArchitecture == Blackhole && ConfigState.THCON_SEC[WhichUnpacker].REG2_Context_count_non_log2_en) {
    LastContext = ConfigState.THCON_SEC[WhichUnpacker].REG2_Context_count_non_log2;
  }
  uint3_t Counter = CurrentUnpacker.ContextCounter[CurrentThread];
  CurrentUnpacker.ContextCounter[CurrentThread] = Counter >= LastContext ? 0 : Counter + 1;
}
for (unsigned i = 0; i < 3; ++i) {
  if (i == CurrentThread || i == WhichADC) {
    auto& Ch0 = ADCs[i].Unpacker[WhichUnpacker].Channel[0];
    Ch0.Y += Ch0YInc;
    Ch0.Z += Ch0ZInc;
    auto& Ch1 = ADCs[i].Unpacker[WhichUnpacker].Channel[1];
    Ch1.Y += Ch1YInc;
    Ch1.Z += Ch1ZInc;
  }
}
uint6_t SrcRowBase = (WhichUnpacker ? ThreadConfig[CurrentThread].SRCB_SET_Base : ThreadConfig[CurrentThread].SRCA_SET_Base) << 4;
if (WhichUnpacker == 0) {
  if (TTArchitecture == Blackhole && UnpackToDst != Unpackers[0].WroteDst && PreviousUnpacrMayStillBeWriting()) {
    UndefinedBehavior(); // Hardware bug; see "back-to-back UNPACR to Dst and to SrcA" in SrcASrcB.md
  }
  Unpackers[0].WroteDst = UnpackToDst;
}
if (TTArchitecture == Wormhole) {
  CurrentUnpacker.WriteThread = CurrentThread; // See SrcASrcB.md
}
if (TTArchitecture == Blackhole) {
  CurrentUnpacker.LastOutDataFormat = OutDataFormat; // See SrcASrcB.md
}
if (FlipSrc) {
  if (WhichUnpacker == 0 && Unpackers[0].WroteDst) {
    UndefinedBehavior(); // Hardware bug; see Unpackers[0].WroteDst in SrcASrcB.md
  }
  (WhichUnpacker ? SrcB : SrcA)[CurrentUnpacker.SrcBank].AllowedClient = SrcClient::MatrixUnit;
  if (TTArchitecture == Blackhole) {
    (WhichUnpacker ? ImpliedSrcBFmt : ImpliedSrcAFmt)[CurrentUnpacker.SrcBank] = OutDataFormat;
  }
  CurrentUnpacker.SrcBank ^= 1;
  CurrentUnpacker.SrcRow[CurrentThread] = SrcRowBase;
} else if (ConfigState.THCON_SEC[WhichUnpacker].Unpack_Src_Reg_Set_Upd) {
  CurrentUnpacker.SrcRow[CurrentThread] += 16 + SrcRowBase;
}
if (TTArchitecture == Blackhole && WhichUnpacker == 1) {
  uint2_t GateQuarter = CurrentUnpacker.SrcBGateQuarter;
  if (ConfigState.THCON_SEC[1].Unpack_Src_Reg_Set_Upd) {
    GateQuarter = FlipSrc ? SrcRowBase / 16 : GateQuarter + 1 + SrcRowBase / 16;
  }
  CurrentUnpacker.SrcBGateMoved = GateQuarter != CurrentUnpacker.SrcBGateQuarter;
  CurrentUnpacker.SrcBGateQuarter = GateQuarter;
}
CurrentUnpacker.LastAllDatumsAreZero = AllDatumsAreZero;
```

Supporting definitions:

```c
// Whether this thread's previous UNPACR on unpacker 0 can still be writing its datums when this one starts. That
// depends on timing; see "back-to-back UNPACR to Dst and to SrcA" in SrcASrcB.md.
bool PreviousUnpacrMayStillBeWriting();

// Whether an earlier UNPACR on this unpacker, from any thread, may still be running when this one starts. That depends
// on timing; see "Instruction scheduling" below.
bool PreviousUnpacrMayStillBeRunning();

uint32_t ReadL1Bytes(double Addr, double NumBytes) {
  if (Addr < 0 || Addr >= TENSIX_SRAM_SIZE) { UndefinedBehavior(); } // Address must be in L1
  uint32_t BitAddr = Addr * 8.;
  uint32_t NumBits = NumBytes * 8.;
  uint32_t Result = 0;
  for (uint32_t i = 0; i < NumBits; ++i, ++BitAddr) {
    uint32_t InByte = *(const uint8_t*)(BitAddr / 8);
    uint32_t InBit = InByte.Bit[BitAddr & 7];
    Result |= InBit << i;
  }
  return Result;
}

uint32_t FormatConversion(uint4_t InDataFormat, uint4_t OutDataFormat, uint32_t DatumBits, uint8_t ExpBits, uint1_t WhichUnpacker, bool UnpackToDst, bool Exponent4b, bool BFP4AtX4) {
  if (InDataFormat == FP32) {
    // Conversions are possible from FP32 to a few other types.
    switch (OutDataFormat) {
    case FP32:
      break;
    case TF32:
      if (UnpackToDst) {
        // When unpacking to Dst, TF32 means FP32.
        return DstEncodeFP32(DatumBits);
      } else {
        return WriteSrcTF32(DatumBits >> 13);
      }
    case BF16:
      if ((DatumBits & 0x7f800000) == 0) { DatumBits &= 0x80000000u; } // Flush denormals to zero.
      DatumBits >>= 16;
      InDataFormat = BF16;
      break;
    case FP16:
      DatumBits = FP32ToFP16(DatumBits);
      InDataFormat = FP16;
      break;
    default:
      UndefinedBehavior();
    }
  } else {
    // Exactly one conversion is permitted for all other input types. In these
    // cases, OutDataFormat has no meaning, but must be equal to InDataFormat.
    if (InDataFormat != OutDataFormat) { UndefinedBehavior(); }

    // Start by normalizing to a format which is either 16 or 32 bits wide.
    switch (InDataFormat) {
    case FP8:
      if (Exponent4b) {
        uint32_t Sign = DatumBits & 0x80;
        uint32_t Exp = DatumBits.Bits[6:3];
        uint32_t Man = DatumBits & 7;
        uint32_t ManPad = ((Exp == 15) && (Man == 7)) ? 0x7F : 0;
        Exp = Exp ? (Exp + 8) : 0;
        DatumBits = (Sign << 8) | (Exp << 10) | (Man << 7) | ManPad;
      } else if ((TTArchitecture == Blackhole) && ((DatumBits & 0x7F) == 0x7F)) {
        DatumBits = (DatumBits << 8) | 0xFF; // BH-specific special case for exponent and mantissa all 1s
      } else {
        DatumBits <<= 8;
      }
      InDataFormat = FP16;
      break;
    case BFP8: DatumBits = BFP8ToBF16(DatumBits     , ExpBits); InDataFormat = BF16; break;
    case BFP4: DatumBits = BFP8ToBF16(DatumBits << 4, ExpBits); InDataFormat = BF16; break;
    case BFP2: DatumBits = BFP8ToBF16(DatumBits << 6, ExpBits); InDataFormat = BF16; break;
    case BFP8a: case BFP4a: case BFP2a: {
      uint32_t Shift = InDataFormat == BFP8a ? 0 : InDataFormat == BFP4a ? 4 : 6;
      uint8_t Bits = DatumBits << Shift;
      if ((TTArchitecture == Blackhole) &&
          (Bits == 0x80 || ((ExpBits == 31) && ((Bits | ((1u << Shift) - 1)) & 0x7f) == 0x7f))) {
        // Blackhole: the negative zero, whatever ExpBits, and a datum whose magnitude bits are all ones
        // with ExpBits == 31 become exponent 31 with an all-ones mantissa, except BFP4a at x4, where the
        // mantissa is 0x380.
        DatumBits = ((Bits & 0x80) << 8) | (InDataFormat == BFP4a && BFP4AtX4 ? 0x7f80 : 0x7fff);
      } else if ((TTArchitecture == Wormhole) && !UnpackToDst && BFP8aExpOutOfRange(Bits, ExpBits)) {
        if (ConfigState.THCON_SEC[WhichUnpacker].REG2_Force_shared_exp) {
          UnsupportedFunctionality(); // A forced exponent out of range: not described here
        }
        NonContractualBehavior();
        // Wormhole: the exponent keeps its low five bits, or all eight bits for BFP4a at x4
        return BFP8aToSrcWrapped(Bits, ExpBits, InDataFormat == BFP4a && BFP4AtX4);
      } else if ((TTArchitecture == Blackhole) && BFP8aExpOutOfRange(Bits, ExpBits)) {
        NonContractualBehavior();
        // Blackhole, Src and Dst: the exponent keeps its low five bits, or in Src all eight bits for BFP4a at x4
        return BFP8aWrappedBH(Bits, ExpBits, Shift, InDataFormat == BFP4a && BFP4AtX4, UnpackToDst);
      } else {
        DatumBits = BFP8aToFP16(Bits, ExpBits);
      }
      InDataFormat = FP16;
      break; }
    case INT8: {
      // INT8 is either uint8_t or 8 bit sign-magnitude, and becomes "Integer 8", which is
      // then overlaid onto FP16.
      uint1_t StateID = ThreadConfig[CurrentThread].CFG_STATE_ID_StateID;
      auto& ConfigState = Config[StateID];
      bool Int8MeansUnsigned = WhichUnpacker ? ConfigState.ALU_FORMAT_SPEC_REG0_SrcBUnsigned
                                             : ConfigState.ALU_FORMAT_SPEC_REG0_SrcAUnsigned;
      uint32_t Sign = Int8MeansUnsigned ? 0 : DatumBits & 0x80;
      DatumBits -= Sign;
      if (DatumBits) { DatumBits |= 16 << 10; } // Dummy exponent as part of FP16 overlay.
      DatumBits |= Sign << 8;
      InDataFormat = FP16;
      break; }

    case TF32:
      if (UnpackToDst) {
        // When unpacking to Dst, TF32 means FP32.
        return DstEncodeFP32(DatumBits);
      } else {
        // Otherwise, TF32 is not valid as InDataFormat (but software can instead
        // specify InDataFormat == FP32 and OutDataFormat == TF32). Blackhole treats
        // it as FP32 before getting here; see above.
        UndefinedBehavior();
      }
    }
  }

  // All that's left is re-arranging bits to the format expected by Dst or by SrcA / SrcB.
  switch (InDataFormat) {
  case INT16: return UnpackToDst ? DatumBits : ((DatumBits & 0xff00) << 3) | (DatumBits & 0xff);
  case BF16:  return UnpackToDst ? DstEncodeBF16(DatumBits) : WriteSrcBF16(DatumBits);
  case FP16:  return UnpackToDst ? DstEncodeFP16(DatumBits) : WriteSrcFP16(DatumBits);
  // FP32/INT32 with !UnpackToDst is intentionally UndefinedBehavior. SrcA/SrcB datum slots are 19 bits;
  // storing a 32-bit datum requires lossy conversion to a 16-bit or 19-bit storage format (TF32, FP16,
  // BF16, etc.). Software wanting full-precision FP32/INT32 should use UnpackToDst instead. Silicon
  // behavior in this case is not merely an UnpredictableValue(); the exact behavior has not been
  // validated and must not be relied upon by software.
  case INT32: return UnpackToDst ? DstEncodeFP32(DatumBits) : UndefinedBehavior();
  case FP32:  return UnpackToDst ? DstEncodeFP32(DatumBits) : UndefinedBehavior();
  }
}

uint16_t BFP8ToBF16(uint8_t DatumBits, uint8_t ExpBits) {
  uint8_t Sign = DatumBits >> 7;
  uint8_t Mag  = DatumBits << 1;
  if (Mag == 0) {
    return Sign ? 0xff80 : 0;
  } else {
    uint32_t LZ = std::countl_zero(Mag);
    Mag <<= LZ;
    ExpBits -= LZ;
    return (Sign << 15) | (ExpBits << 7) | (Mag & 0x7e);
  }
}

uint16_t BFP8aToFP16(uint8_t DatumBits, uint8_t ExpBits) {
  uint8_t Sign = DatumBits >> 7;
  uint8_t Mag  = DatumBits << 1;
  if (Mag == 0) {
    return Sign ? 0xfc00 : 0;
  } else {
    uint32_t LZ = std::countl_zero(Mag);
    Mag <<= LZ;
    ExpBits -= LZ;
    if ((ExpBits & 0xe0) != 0) { UndefinedBehavior(); }
    return (Sign << 15) | (ExpBits << 10) | ((Mag & 0x7e) << 3);
  }
}

bool BFP8aExpOutOfRange(uint8_t DatumBits, uint8_t ExpBits) {
  // Whether BFP8aToFP16's exponent leaves the five bits FP16 has
  uint8_t Mag = DatumBits << 1;
  return Mag != 0 && (uint8_t(ExpBits - std::countl_zero(Mag)) & 0xe0) != 0;
}

uint19_t BFP8aToSrcWrapped(uint8_t DatumBits, uint8_t ExpBits, bool KeepEightBits) {
  // BFP8aToFP16 followed by WriteSrcFP16, with the exponent's low five bits (or all eight bits) kept
  uint19_t Sign = DatumBits >> 7;
  uint8_t Mag = DatumBits << 1;
  uint32_t LZ = std::countl_zero(Mag);
  Mag <<= LZ;
  ExpBits -= LZ;
  return (Sign << 18) | (((Mag & 0x7e) << 3) << 8) | (KeepEightBits ? ExpBits : ExpBits & 31);
}

uint32_t BFP8aWrappedBH(uint8_t DatumBits, uint8_t ExpBits, uint32_t Shift, bool X4, bool UnpackToDst) {
  // BFP8aToFP16 with the exponent wrapped, as Blackhole writes it to Src (WriteSrcFP16's layout) or Dst (DstEncodeFP16's)
  uint32_t Sign = DatumBits >> 7;
  uint8_t Mag = DatumBits << 1;
  uint32_t LZ = std::countl_zero(Mag);
  Mag <<= LZ;
  ExpBits -= LZ;
  uint32_t Man = (Mag & 0x7e) << 3;
  if ((ExpBits & 31) == 31 && ((DatumBits | ((1u << Shift) - 1)) & 0x7f) == 0x7f) {
    // All magnitude bits ones (LZ is 0) with the low five bits of the block exponent all ones
    Man = (X4 && ExpBits != 255) ? 0x380 : 0x3ff;
  }
  if (UnpackToDst) { return (Sign << 15) | (Man << 5) | (ExpBits & 31); }
  return (Sign << 18) | (Man << 8) | (X4 ? ExpBits : ExpBits & 31);
}

uint16_t FP32ToFP16(uint32_t x) {
  // The mantissa is truncated, not rounded.
  uint16_t Sign = (x >> 16) & 0x8000;
  int32_t Exp = x.Bits[30:23] - 112;
  if (Exp < 0) {
    // Too small, including zero and denormals: becomes zero (keeping the sign).
    return Sign;
  } else if (Exp > 31) {
    // Too large, including infinity and NaN: saturates to the largest magnitude.
    return Sign | 0x7fff;
  } else {
    // Exp == 0 keeps the mantissa, so inputs in 2^-15 <= |x| < 2^-14 come out as an
    // FP16 denormal bit pattern whose value is not that of the input.
    return Sign | (Exp << 10) | x.Bits[22:13];
  }
}

uint19_t WriteSrcTF32(uint19_t x) {
  // Rearrange fields from Sign,Exp,Man to Sign,Man,Exp, the TF32 layout Src holds.
  uint19_t Sign = x & 0x40000;
  uint19_t Exp  = x & 0x3fc00;
  uint19_t Man  = x & 0x003ff;
  return Sign | (Man << 8) | (Exp >> 10);
}

uint19_t WriteSrcBF16(uint16_t x) {
  return WriteSrcTF32(x << 3);
}

uint19_t WriteSrcFP16(uint16_t x) {
  return WriteSrcTF32(((x & 0x8000) << 3) | (x & 0x7fff));
}

bool IsBFPFormat(uint4_t x) {
  return x in {BFP8, BFP8a, BFP4, BFP4a, BFP2, BFP2a};
}
```

## Instruction scheduling

An `UNPACR` takes its configuration when it passes through the Wait Gate: a later `WRCFG`, `RMWCIB` or `SETC16` (one of `UNPACK_MISC_CFG_CfgContextOffset` included) doesn't change it, even while it is still queued behind earlier `UNPACR`s. Software can therefore reprogram an unpacker for its next `UNPACR` without waiting for the previous one to finish. The one field read later is `SetOvrdWithAddr`.

The `UNPACR`s of all three threads reach the two unpackers through one shared stage, in the order they leave their Wait Gates. An `UNPACR` waiting for its `SrcA` or `SrcB` bank (see the [Wait Gate](WaitGate.md)) waits in its unpacker's queue while its thread goes on: the thread's later `UNPACR`s for the same unpacker join the queue (ADC instructions between them pass too), and one for the other unpacker waits. The queue is limited, and it gets shorter as each `UNPACR` transfers more data: on Wormhole it held 10 waiting `UNPACR`s of 32 bytes each and 5 of 512 bytes or 1 KB, and on Blackhole about 12 of 32 bytes, 9 of 512 bytes and 7 of 1 KB. These are measurements, not a capacity software can rely on. While it is full, a further `UNPACR` for that unpacker, from any thread, waits in the shared stage, having passed its Wait Gate and taken its configuration, so its thread's later instructions other than `UNPACR`s go on (a `SEMPOST` or `SEMGET` right behind it issues); every later `UNPACR` of every thread, for either unpacker, waits at its Wait Gate behind it. Software must therefore not make a `Src` bank's release depend on an `UNPACR` queued behind a full queue (such as a Matrix Unit instruction waiting for another thread's `UNPACR` to the other `Src`): the Tensix hangs.

These rules cover an `UNPACR` and the instructions around it. Where the last column names a `STALLWAIT` before the later instruction, any earlier instruction in the thread that waits for the same condition also orders them (e.g. a `SEMPOST` behind `STALLWAIT` B1 with C1):

| Situation | Chips | Result | Avoided by |
|---|---|---|---|
| A `SETC16` changes `SetOvrdWithAddr` before an earlier `UNPACR` on Unpacker 0 has finished: sets it back to `true` behind an `UNPACR` with `UnpackToDst`, or clears it behind one to `SrcA` (the `UNPACR` uses `SRCA_SET_SetOvrdWithAddr` at each of its writes, not only when it starts) | Wormhole, Blackhole | `UndefinedBehavior`, as how many of its writes go astray depends on timing. Behind an `UNPACR` to `Dst`, its remaining writes go to `Row & 0x3CF` (as in the `NonContractualBehavior` case above), so datums meant for rows 16 to 63 of each group of 64 overwrite rows 0 to 15 of that group. E.g. an unpack of 1024 FP32 datums followed directly by that `SETC16` leaves the last 256 datums in rows 0 to 15 and nothing in rows 16 to 63. Behind an `UNPACR` to `SrcA`, its remaining writes to rows 16 to 63 of the bank are not made. E.g. an unpack of 1024 datums into `SrcA` followed directly by that `SETC16` leaves rows 16 to 63 of the bank as they were | A `STALLWAIT` with block mask B7 and condition C1 before the `SETC16`. Behind an `UNPACR` to `SrcA` with `FlipSrc`, also an instruction that waits for the bank it gave, such as a [`MOVA2D`](MOVA2D.md) of that bank (`UnpackerWaitedFor`, [as `SrcA` and `SrcB` says](SrcASrcB.md#instruction-scheduling)) |
| A `WRCFG` or `RMWCIB` changes the tile descriptor's `YDim`, `ZDim` or `WDim` while clock gating of the ThCon unit is enabled (`CG_CTRL_EN` bit 12, in any thread's `ThreadConfig`) with a short hysteresis (2 cycles shows this; the reset value, 16, does not) | Wormhole | The size of the BFP exponent section that an `UNPACR` skips follows the change only once a Scalar Unit instruction (e.g. `DMANOP`, `SETDMAREG`, `REG2FLOP`) has executed since the change. Until then every `UNPACR` of a BFP tile with an exponent section uses the size from the old dimensions, so it reads its datums from the wrong address, however many other instructions come between (`NOP`, ADC instructions, `STALLWAIT`, other `UNPACR`s) | A `DMANOP` before the next such `UNPACR`. With clock gating off, or at the reset hysteresis, the `WRCFG` rule (two instructions between) suffices |
| An `UNPACR` on Unpacker 0 starts while an earlier `UNPACR` on the same unpacker that writes the other of `SrcA` and `Dst` is still writing | Blackhole (Wormhole doesn't need this) | `UndefinedBehavior`, as the functional model above says ([a hardware bug](SrcASrcB.md#hardware-bug-back-to-back-unpacr-to-dst-and-to-srca-on-blackhole)): after an `UNPACR` to `Dst`, one or two of its last 16-datum writes to `Dst` are also written to `SrcA` (at the row number their `Dst` address would give, modulo 64), overwriting whatever the second `UNPACR` or earlier ones left in those rows; after an `UNPACR` to `SrcA`, its last group of datums is not written | A `STALLWAIT` with block mask B3 (or B0) and condition C1 before the second `UNPACR` (after an `UNPACR` to `SrcA`, also a Matrix Unit instruction that waits for a bank it gave, [as `SrcA` and `SrcB` says](SrcASrcB.md#srca-and-srcb)). The unpacker does not wait for this by itself, and a configuration write in between (e.g. the `WRCFG` or `RMWCIB` that clears `Unpack_if_sel`) does not order them either, nor does a `STALLWAIT` whose block mask holds none of the instructions between it and the second `UNPACR` |
| An `UNPACR` reaches an unpacker before an earlier `UNPACR` on the same unpacker has finished, and the earlier one's `OutDataFormat` is `BFP2` or `BFP2a` and the later one's is neither, or the earlier one's is `BFP8`, `BFP8a`, `BFP4`, `BFP4a`, `FP8` or `INT8` and the later one's is `BFP2` or `BFP2a`, each `OutDataFormat` as the functional model above leaves it (on Blackhole, some pairs replace it by `InDataFormat`) | Blackhole | `UndefinedBehavior` (a hardware bug): if the earlier one's is `BFP2` or `BFP2a`, the last 32 datums it should write are never written (those positions keep their old contents); otherwise it also writes to positions past its last datum, or the unpacker hangs | A `STALLWAIT` with block mask B3 (or B0) and condition C1 (C2 for Unpacker 1) before the later `UNPACR` (e.g. a `STALLWAIT` with block mask B7 and condition C1 before the `WRCFG` that changes `OutDataFormat`) |
| An `UNPACR` whose `AllDatumsAreZero` differs from that of the previous `UNPACR` on the same unpacker reaches the unpacker before the previous one has finished | Wormhole, Blackhole | Some of its first datums can be zeroed, or not, as the previous `UNPACR`'s `AllDatumsAreZero` says: the unpacker reads L1 for the next `UNPACR` ahead, and applies `AllDatumsAreZero` to the data as it arrives. How many datums this affects depends on timing, so the functional model gives every datum of such an `UNPACR` an `UnpredictableValue` | A `STALLWAIT` with block mask B3 (or B0) and condition C1 (C2 for Unpacker 1) before the later `UNPACR` (including a Matrix Unit instruction that waits for a bank the earlier `UNPACR` gave, [as `SrcA` and `SrcB` says](SrcASrcB.md#srca-and-srcb)) |

`UNPACRAfterUNPACR` is the table's Blackhole row on Unpacker 0 as a function over the Wait Gate's [instruction history](WaitGate.md#instruction-history), returning a [`DstRace`](Dst.md#instruction-scheduling), with `Later` the second `UNPACR`; an `UNPACR` of another thread is ordered before it only by a hand-over behind such a `STALLWAIT` by that thread:

```c
DstRace UNPACRAfterUNPACR(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  if (TTArchitecture == Blackhole && Earlier.Client == Unpacker && Later.Srcs.Bit[0] && !WaitedFor(Earlier, 1, Later)) {
    return RaceUndefined;
  }
  if (TTArchitecture == Blackhole && Earlier.Opcode == UNPACR && Earlier.Srcs.Bit[0] && Later.Client == Unpacker &&
      !UnpackerWaitedFor(Earlier, Later)) {
    return RaceUndefined;
  }
  return InOrder;
}
```

`SETC16AfterUNPACR` is the table's first row as a function over the same history, returning a [`DstRace`](Dst.md#instruction-scheduling), with `Later` the `SETC16` and `ChangesSetOvrdWithAddr` saying whether it writes `SetOvrdWithAddr` with the other value from the one the `UNPACR` uses; an `UNPACR` of another thread is ordered before it only by a hand-over behind such a `STALLWAIT` by that thread:

```c
// Whether SETC16 Later writes SRCA_SET_SetOvrdWithAddr with the other value from the one UNPACR Earlier uses: true
// after an UNPACR with UnpackToDst, false after one to SrcA.
bool ChangesSetOvrdWithAddr(const IssuedInstruction& Earlier, const IssuedInstruction& Later);

DstRace SETC16AfterUNPACR(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  if (Earlier.Client == Unpacker && ChangesSetOvrdWithAddr(Earlier, Later) && !WaitedFor(Earlier, 1, Later)) {
    return RaceUndefined;
  }
  if (Earlier.Opcode == UNPACR && Earlier.Srcs.Bit[0] && ChangesSetOvrdWithAddr(Earlier, Later) &&
      !UnpackerWaitedFor(Earlier, Later)) {
    return RaceUndefined;
  }
  return InOrder;
}
```

`UNPACRFormatAfterUNPACR` is the table's `BFP2` row as a function over the same history, returning a [`DstRace`](Dst.md#instruction-scheduling), with `Later` the later `UNPACR` and `BFP2Switch` saying whether their two formats are such a pair; an `UNPACR` of another thread is ordered before it only by a hand-over behind such a `STALLWAIT` by that thread:

```c
// Whether Earlier's OutDataFormat, as the functional model leaves it, is BFP2 or BFP2a and Later's neither, or
// Earlier's is BFP8, BFP8a, BFP4, BFP4a, FP8 or INT8 and Later's BFP2 or BFP2a.
bool BFP2Switch(const IssuedInstruction& Earlier, const IssuedInstruction& Later);

DstRace UNPACRFormatAfterUNPACR(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  if (TTArchitecture == Blackhole && Earlier.Opcode == UNPACR && BFP2Switch(Earlier, Later) &&
      Earlier.Srcs.Bit[1] == Later.Srcs.Bit[1] && !WaitedFor(Earlier, Earlier.Srcs.Bit[1] ? 2 : 1, Later)) {
    return RaceUndefined;
  }
  return InOrder;
}
```

`UNPACRZeroAfterUNPACR` is the table's `AllDatumsAreZero` row as a function over the same history, returning a [`SrcRace`](SrcASrcB.md#instruction-scheduling) (every datum the later `UNPACR` writes, to `Dst` or to `SrcA` or `SrcB`, whether or not the earlier one wrote the same place), with `Later` the later `UNPACR` and `AllDatumsAreZeroDiffers` saying whether their `AllDatumsAreZero` differ; only the previous `UNPACR` on the unpacker in its thread counts (`UNPACRBetween`), and one of another thread is ordered before it only by a hand-over behind such a `STALLWAIT` by that thread:

```c
// Whether Earlier's AllDatumsAreZero and Later's differ.
bool AllDatumsAreZeroDiffers(const IssuedInstruction& Earlier, const IssuedInstruction& Later);

SrcRace UNPACRZeroAfterUNPACR(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  if (Earlier.Opcode == UNPACR && AllDatumsAreZeroDiffers(Earlier, Later) && Earlier.Srcs.Bit[1] == Later.Srcs.Bit[1] &&
      !UnpackerWaitedFor(Earlier, Later) && !UNPACRBetween(Earlier, Later)) {
    return LaterWritesUnpredictable;
  }
  return InOrder;
}
```

## Performance

An `UNPACR` instruction spends at least two cycles calculating the initial input address: uncompressed data requires exactly two cycles, whereas compressed data requires more. For the duration of these cycles, the issuing thread cannot start its next instruction, nor any can other thread start an `UNPACR` instruction. Once these cycles are complete, execution proceeds in a pipelined fashion, with the primary bottleneck being the fetching of bytes from L1.

Each unpacker can be fetching from L1 at one of three possible speeds:
* **x1 speed:** Up to 16 bytes per cycle from L1.
* **x2 speed:** Up to 32 bytes per cycle from L1.
* **x4 speed:** Up to 64 bytes per cycle from L1.

If both unpackers are active at once, then they can interfere with each other:

<table><thead><tr><th colspan="2"/><th colspan="3">Unpacker 0 wants</th></tr>
<tr><th colspan="2"/><th>x1</th><th>x2</th><th>x4</th></thead>
<tr><th rowspan="3">Unpacker 1 wants</th><th>x1</th><td>Unpacker 0 gets x1, and<br/>Unpacker 1 gets x1</td><td>Unpacker 0 gets x2, and<br/>Unpacker 1 gets x1</td><td>Unpacker 0 gets x4, and<br/>Unpacker 1 gets x1</td></tr>
<tr><th>x2</th><td>Unpacker 0 gets x1, and<br/>Unpacker 1 gets x2</td><td>Unpacker 0 gets x1, and<br/>Unpacker 1 gets x1 :warning:</td><td>Unpacker 0 gets x2, and<br/>Unpacker 1 gets x1 :warning:</td></tr>
<tr><th>x4</th><td>Unpacker 0 gets x1, and<br/>Unpacker 1 gets x4</td><td>Unpacker 0 gets x1, and<br/>Unpacker 1 gets x2 :warning:</td><td>Unpacker 0 gets x2, and<br/>Unpacker 1 gets x2 :warning:</td></tr></table>

The desired unpack speed is sometimes constrained by the chosen mode:
* `DiscontiguousInputRows` always wants x4.
* `!IsUncompressed` always wants x1.
* `UpsampleZeroes >= 3` always wants x1.
* `InDataFormat == BFP2 || InDataFormat == BFP2a` always wants x1.
* `UpsampleZeroes == 1` always wants x1 or x2.
* When doing `UnpackToDst`, `InDataFormat == BFP4 || InDataFormat == BFP4a` always wants x1 or x2.
* All other cases can be either x1 or x2 or x4.

Where a choice of speeds exists, it is controlled by the `ConfigState.THCON_SEC[WhichUnpacker].Throttle_mode` configuration field; `0` means x1, `1` means x2, and `2` means x4.

## Configuration

The various fields of `TileDescriptor` are not described in `cfg_defines.h`. Their names and bit offsets are:

|First&nbsp;bit|#&nbsp;Bits|Name|Notes|
|--:|--:|---|---|
|0|4|`InDataFormat`|Optionally ignored in `MultiContextMode`|
|4|1|`IsUncompressed`|Should be set to `false` when unpacking compressed data, `true` otherwise. Ignored in `MultiContextMode`|
|5|1|`NoBFPExpSection`|Should be set to `false` when unpacking BFP2 or BFP4 formats; no effect for other formats|
|6|2|Reserved|Not used for anything|
|8|3|`BlobsPerXYPlane`||
|11|5|Reserved|Not used for anything|
|16|16|`XDim`|Unpacker 0 ignores when in `MultiContextMode`|
|32|8|`YDim`||
|40|8|Reserved|Not used for anything|
|48|8|`ZDim`|If this field contains the value `0`, then `1` is used instead|
|56|8|Reserved|Not used for anything|
|64|8|`WDim`|If this field contains the value `0`, then `1` is used instead|
|72|8|Reserved|Not used for anything|
|80|32|`BlobsYStart`|Used when `BlobsPerXYPlane != 0`, ignored otherwise|
|112|8|Reserved|Not used for anything|
|120|8|`DigestSize`|Tile header size is `(1 + DigestSize) * 16` bytes|
