# `SFPSTORE` (Move from `LReg` to `Dst`)

**Summary:** Move (up to) 32 datums from an `LReg` to the even or odd columns of four consecutive rows of [`Dst`](Dst.md). To bridge the gap between [`LReg` data types](LReg.md#data-types) and [`Dst` data types](Dst.md#data-types), some data type conversions are supported as part of the instruction, though software might still want a preceding [`SFPSTOCHRND`](SFPSTOCHRND.md) or [`SFPCAST`](SFPCAST.md) instruction to achieve a richer set of conversions.

> [!TIP]
> Compared to Wormhole, some modes of `SFPSTORE` have changes in Blackhole:
> * `MOD0_FMT_INT32_ALL`: Overhauled addressing mode.
> * `MOD0_FMT_INT8_COMP`: Deprecated, and no longer performs a data type conversion.
> * `MOD0_FMT_INT32_SM`: Deprecated, and no longer performs a data type conversion.
>
> There is also a minor change to the encoding of `AddrMod`, though this is invisible to the programmer if using the `TT_SFPSTORE` macro (or one of its siblings).

**Backend execution unit:** [Vector Unit (SFPU)](VectorUnit.md)

On Quasar, `SFPSTORE` can also store to [`SrcS`](SrcS.md), and its modes differ: see [Quasar](#quasar).

## Syntax

```c
TT_SFPSTORE(/* u4 */ VD, /* u4 */ Mod0, /* u2 */ AddrMod, /* u10 */ Imm10)
```

On Quasar, the syntax is instead:

```c
TT_SFPSTORE(/* u4 */ VD, /* u4 */ Mod0, /* u3 */ AddrMod, /* bool */ Done, /* u11 */ Imm11)
```

## Encoding

![](../../Diagrams/Out/Bits32_SFPSTORE.svg)

On Blackhole, `AddrMod` is a `u3` rather than a `u2`, giving this encoding:

![](../../Diagrams/Out/Bits32_SFPSTORE_BH.svg)

On Quasar, the encoding is instead:

![](../../Diagrams/Out/Bits32_SFPSTORE_Quasar.svg)

Bit 10 of `Imm11` selects `SrcS` (when set) or `Dst`.

## Data type conversions

One of the following data type conversions is specified using the `Mod0` field:

|`SFPSTORE` Mode|Expected [`LReg` data type](LReg.md#data-types)|→|Resultant [`Dst` data type](Dst.md#data-types)|
|---|---|---|---|
|`MOD0_FMT_FP16`|FP32 (not containing NaN)|→|FP16 (†)|
|`MOD0_FMT_BF16`|FP32 (on Wormhole, not containing NaN)|→|BF16 (†)|
|`MOD0_FMT_FP32`|FP32|→|FP32 (†)|
|`MOD0_FMT_INT32`|FP32 or sign-magnitude integer|→|FP32 or Integer "32" (as per `LReg` type)|
|`MOD0_FMT_INT32_ALL` (‡)|FP32 or sign-magnitude integer|→|FP32 or Integer "32" (as per `LReg` type)|
|`MOD0_FMT_INT32_SM` on Wormhole|Two's complement integer (not containing -2<sup>31</sup>)|→|Integer "32"|
|`MOD0_FMT_INT32_SM` on Blackhole (*)|FP32 or sign-magnitude integer|→|FP32 or Integer "32" (as per `LReg` type)|
|`MOD0_FMT_INT8`|Sign-magnitude integer in range ±1023|→|Integer "8"|
|`MOD0_FMT_INT8_COMP` on Wormhole|Two's complement integer in range ±1023|→|Integer "8"|
|`MOD0_FMT_INT8_COMP` on Blackhole (*)|Sign-magnitude integer in range ±1023|→|Integer "8"|
|`MOD0_FMT_LO16_ONLY`|Unsigned integer (low 16 bits thereof)|→|Integer "16" containing opaque 16 bits|
|`MOD0_FMT_HI16_ONLY`|Unsigned integer (high 16 bits thereof)|→|Integer "16" containing opaque 16 bits|
|`MOD0_FMT_INT16`|Sign-magnitude integer in range ±32767|→|Integer "16"|
|`MOD0_FMT_UINT16`|Unsigned integer (low 16 bits thereof)|→|Integer "16" containing opaque 16 bits|
|`MOD0_FMT_LO16`|Unsigned integer (rotated left by 16 bits)|→|Opaque 32 bits|
|`MOD0_FMT_HI16`|Unsigned integer|→|Opaque 32 bits|

(*) This mode is deprecated. It is included in the table because it was useful in Wormhole, but Blackhole no longer performs conversions from two's complement integers to sign-magnitude as part of `SFPSTORE`. Software is encouraged to use [`SFPCAST`](SFPCAST.md) instead.

(†) As part of the conversion to FP32 / FP16 / BF16, denormals will be flushed to zero. Additionally, when converting to FP16 / BF16, mantissa will be truncated towards zero. If converting to FP16, magnitudes below 2<sup>-14</sup> are flushed to zero too, and magnitudes of 2<sup>17</sup> or more, infinities and NaNs all saturate to exponent 31 with an all-ones mantissa (see `ToFP16` below), which `Dst` treats as a large finite value rather than as an infinity or NaN, so software is advised to avoid NaN inputs for this conversion. If converting to BF16, the mantissa truncation can turn _some_ NaN values into infinity; on Wormhole, software is again advised to avoid NaN inputs for this conversion, while on Blackhole canonical NaNs produced by arithmetic instructions do not suffer any truncation.

(‡) This mode also changes the addressing scheme slightly, and causes `LaneEnabled` to be ignored; see the functional model for details.

The `MOD0_FMT_SRCB` mode resolves to one of `MOD0_FMT_FP16` or `MOD0_FMT_BF16` or `MOD0_FMT_FP32`; see the functional model for details. Use `MOD0_FMT_INT32` instead of `MOD0_FMT_SRCB` for INT32 data to avoid the denormal-to-zero flush performed by `MOD0_FMT_FP32`.

## Cross-lane data movement pattern

Assuming all 32 lanes active:

![](../../Diagrams/Out/CrossLane_SFPSTORE.svg)

Note that this pattern is the exact inverse of [`SFPLOAD`](SFPLOAD.md).

## Functional model

```c
if (TTArchitecture == Quasar) {
  if (Insn.Bit[12]) {
    UnsupportedFunctionality();
  }
  QuasarStore(VD, Mod0, AddrMod, Done, Imm11);
  return;
}
uint1_t StateID = ThreadConfig[CurrentThread].CFG_STATE_ID_StateID;
auto& ConfigState = Config[StateID];

// Resolve MOD0_FMT_SRCB to something concrete.
if (Mod0 == MOD0_FMT_SRCB) {
  if (ConfigState.ALU_ACC_CTRL_SFPU_Fp32_enabled) {
    Mod0 = MOD0_FMT_FP32;
  } else {
    uint4_t SrcBFmt = ConfigState.ALU_FORMAT_SPEC_REG_SrcB_override ? ConfigState.ALU_FORMAT_SPEC_REG_SrcB_val : ConfigState.ALU_FORMAT_SPEC_REG1_SrcB;
    if ((TTArchitecture == Blackhole) && ThreadConfig[CurrentThread].SFPU_DEST_FMT_Enable) {
      SrcBFmt = ThreadConfig[CurrentThread].SFPU_DEST_FMT_Base;
    }
    if (SrcBFmt in {FP32, TF32, BF16, BFP8, BFP4, BFP2, INT32, INT16}) {
      Mod0 = MOD0_FMT_BF16;
    } else {
      Mod0 = MOD0_FMT_FP16;
    }
  }
}

// Apply various Dst address adjustments.
// The top 8 bits of Addr end up selecting an aligned group of four rows of Dst, the
// next bit selects between even and odd columns, and the low bit goes unused.
uint10_t Addr = Imm10 + ThreadConfig[CurrentThread].DEST_TARGET_REG_CFG_MATH_Offset;
uint10_t DstOffset = RWCs[CurrentThread].Dst + ConfigState.DEST_REGW_BASE_Base;
uint10_t SpOffset = 0;
if (TTArchitecture == Blackhole) {
  SpOffset = RWCs[CurrentThread].Sp + ConfigState.DEST_SP_BASE_Base;
}
if (Mod0 == MOD0_FMT_INT32_ALL) {
  Addr += SpOffset + (DstOffset & 3);
  if (TTArchitecture == Blackhole) {
    RWCs[CurrentThread].Sp += ThreadConfig[CurrentThread].SFPU_STACK_Incr;
  }
} else {
  Addr += DstOffset + (SpOffset & 3);
}

for (unsigned Lane = 0; Lane < 32; ++Lane) {
  if (LaneConfig[Lane].BLOCK_DEST_WR_FROM_SFPU) { continue; }
  if (VD < 12 || LaneConfig[Lane].DISABLE_BACKDOOR_LOAD) {
    if (LaneEnabled[Lane] || Mod0 == MOD0_FMT_INT32_ALL) {
      uint32_t Datum = LReg[VD][Lane].u32;
      uint10_t Row = (Addr & ~3) + (Lane / 8);
      uint4_t Column = (Lane & 7) * 2;
      if (Addr.Bit[1] || LaneConfig[Lane & 7].DEST_WR_COL_EXCHANGE) {
        Column += 1;
      }
      switch (Mod0) {
      case MOD0_FMT_FP16:      Dst16b[Row][Column] = DstEncodeFP16(ToFP16(Datum)); break;
      case MOD0_FMT_BF16:      Dst16b[Row][Column] = DstEncodeBF16(ToBF16(Datum)); break;
      case MOD0_FMT_FP32:      Dst32b[Row][Column] = DstEncodeFP32(ToFP32(Datum)); break;
      case MOD0_FMT_INT32:     Dst32b[Row][Column] = DstEncodeFP32(Datum); break;
      case MOD0_FMT_INT32_ALL: Dst32b[Row][Column] = DstEncodeFP32(Datum); break;
      case MOD0_FMT_INT32_SM:  Dst32b[Row][Column] = DstEncodeFP32(TTArchitecture == Wormhole ? ToSignMag(Datum) : Datum); break;
      case MOD0_FMT_INT8:      Dst16b[Row][Column] = DstEncodeFP16(SignMag11ToFP16(Datum)); break;
      case MOD0_FMT_INT8_COMP: Dst16b[Row][Column] = DstEncodeFP16(SignMag11ToFP16(TTArchitecture == Wormhole ? ToSignMag(Datum) : Datum)); break;
      case MOD0_FMT_LO16_ONLY: Dst16b[Row][Column] = Datum & 0xffff; break;
      case MOD0_FMT_HI16_ONLY: Dst16b[Row][Column] = Datum >> 16; break;
      case MOD0_FMT_INT16:     Dst16b[Row][Column] = ((Datum >> 31) << 15) | (Datum & 0x7fff); break;
      case MOD0_FMT_UINT16:    Dst16b[Row][Column] = Datum & 0xffff; break;
      case MOD0_FMT_LO16:      Dst32b[Row][Column] = (Datum << 16) | (Datum >> 16); break;
      case MOD0_FMT_HI16:      Dst32b[Row][Column] = Datum; break;
      case MOD0_FMT_ZERO:      Dst16b[Row][Column] = 0; break;
      // NB: MOD0_FMT_SRCB already resolved to either MOD0_FMT_FP32 or MOD0_FMT_BF16 or MOD0_FMT_FP16.
      }
    }
  }
}

// Mark all four rows of the group as defined (see ZEROACC), however many lanes are enabled.
bool Is32b = Mod0 in {MOD0_FMT_FP32, MOD0_FMT_INT32, MOD0_FMT_INT32_ALL, MOD0_FMT_INT32_SM, MOD0_FMT_LO16, MOD0_FMT_HI16};
for (unsigned i = 0; i < 4; ++i) {
  uint10_t Row = (Addr & ~3) + i;
  DstRowValid[Is32b ? Adj32NoSwizzle(Row) : Adj16(Row)] = true; // Indexed as described in Dst.md
}

// Advance Dst / SrcA / SrcB RWCs (but _not_ Fidelity RWC).
ApplyPartialAddrMod(AddrMod);
```

The rows are marked as defined even when no lane is enabled, and when the instruction is written to `InstructionTemplate` (`VD ≥ 12`) instead of writing `Dst`. The cells it doesn't write keep their previous contents, so a row that [`ZEROACC`](ZEROACC.md) marked undefined then reads as whatever it held before the `ZEROACC`, not as zero. Software storing under lane flags to rows that may be undefined should store to every column of the group's rows, or write them first.

See [RWCs](RWCs.md) for the definition of `ApplyPartialAddrMod`.

Supporting definitions:
```c
#define MOD0_FMT_SRCB      0
#define MOD0_FMT_FP16      1
#define MOD0_FMT_BF16      2
#define MOD0_FMT_FP32      3
#define MOD0_FMT_INT32     4
#define MOD0_FMT_INT8      5
#define MOD0_FMT_UINT16    6
#define MOD0_FMT_HI16      7
#define MOD0_FMT_INT16     8
#define MOD0_FMT_LO16      9
#define MOD0_FMT_INT32_ALL 10
#define MOD0_FMT_ZERO      11
#define MOD0_FMT_UINT8     11 // Quasar
#define MOD0_FMT_INT32_SM  12
#define MOD0_FMT_INT8_COMP 13
#define MOD0_FMT_LO16_ONLY 14
#define MOD0_FMT_HI16_ONLY 15

uint16_t ToFP16(uint32_t x) {
  uint32_t Sign = x >> 31;
  int32_t Exp = int32_t(x.Bits[30:23]) - 112;
  uint32_t Man = x.Bits[22:0];
  if (Exp <= 0) { // Flush underflow and denormals to signed zero.
    Exp = 0;
    Man = 0;
  } else if (Exp > 31) { // Saturate on overflow.
    // Note that Dst doesn't support NaNs or infinities; the value emitted
    // here will instead be interpreted as a huge finite value (which behaves
    // similarly to infinity in many - but not all - operations).
    Exp = 31;
    Man = 0x7fffff;
  }
  Man >>= 13; // Truncate toward zero.
  return (Sign << 15) | (uint32_t(Exp) << 10) | Man;
}

uint16_t ToBF16(uint32_t x) {
  // Flush denormals to signed zero, then truncate toward zero.
  uint32_t Sign = x & 0x80000000;
  uint32_t Exp  = x & 0x7f800000;
  uint32_t Man  = x & 0x007fffff;
  if (Exp == 0) {
    Man = 0;
  }
  return (Sign | Exp | Man) >> 16;
}

uint32_t ToFP32(uint32_t x) {
  // Flush denormals to signed zero.
  uint32_t Sign = x & 0x80000000;
  uint32_t Exp  = x & 0x7f800000;
  uint32_t Man  = x & 0x007fffff;
  if (Exp == 0) {
    Man = 0;
  }
  return Sign | Exp | Man;
}

uint32_t ToSignMag(uint32_t x) {
  // Convert from 32-bit two's complement to sign and 31-bit magnitude.
  uint32_t Sign = x & 0x80000000;
  uint32_t Mag = Sign ? -x : x;
  return Sign | (Mag & 0x7fffffff);
}

uint16_t SignMag11ToFP16(uint32_t x) {
  // This converts to the type which Dst / SrcA / SrcB call "integer 8".
  // A preceding SFPSTOCHRND instruction can be used to generate input
  // data in the range -127 through +127 or 0 through 255.
  uint16_t Sign = (x >> 31) << 15;
  uint16_t Exp = 16 << 10; // NB: Fixed exponent.
  uint16_t Man = x.Bits[9:0];
  return Sign | Exp | Man;
}
```

## Quasar

On Quasar, `SFPSTORE` is an access of the Vector Unit's `Dst` client (client 2, see [`Dst`](Dst.md)): it first waits until the data-valid condition of the bank it addresses holds (`SFPU_DEST_DVALID_CTRL`), and with `Done` set it is then that client's "last" on that bank. It sets the format record of the bank it writes, and marks all four rows of its group as defined, as on Wormhole and Blackhole. `MOD0_FMT_SRCB` takes its format from the format record of the bank `DstClients[2].Bank` names, or where that record names none of the formats below, from `SFPU_DEST_FMT` or the `Dstacc` format. With `ALU_FORMAT_SPEC_REG_Dstacc_override` set, `MOD0_FMT_SRCB` on `Dst` does not read the record: it is `MOD0_FMT_FP32` with `ALU_ACC_CTRL_SFPU_Fp32_enabled`, else `MOD0_FMT_BF16` or `MOD0_FMT_FP16` by bit 2 of `SFPU_DEST_FMT_Base` (with `SFPU_DEST_FMT_Enable`) or else of `ALU_FORMAT_SPEC_REG_Dstacc_val`, and the store records that format (with `ALU_ACC_CTRL_SFPU_Fp32_enabled` set, the format recorded is not described here). The modes otherwise differ from Wormhole and Blackhole: the FP32, BF16 and FP16 conversions give a NaN a canonical mantissa, and `MOD0_FMT_FP16` gives exponent 31 to infinities and to magnitudes of 2<sup>17</sup> or more (with `ENABLE_FP16A_INF` clear, 2<sup>16</sup> or more), with a zero mantissa except for NaN; `MOD0_FMT_INT8` stores a 7-bit magnitude, with exponent field 16 only when it is nonzero; `MOD0_FMT_INT32_ALL` pushes onto a stack in `Dst` (below); `MOD0_FMT_INT32_SM` addresses, waits for and marks a 32-bit row as the 32-bit modes do, but writes 0 into one cell for each lane, in the 16-bit row numbered as that 32-bit row is (in bank 0's low halves when the 32-bit row is in bank 1), and records no format (`NonContractualBehavior`); mode 11 is `MOD0_FMT_UINT8` (an unsigned 8-bit magnitude, like `MOD0_FMT_INT8`) rather than `MOD0_FMT_ZERO`; and `MOD0_FMT_INT8_COMP` stores 0.

`MOD0_FMT_INT32_ALL` pushes an `LReg` onto a stack in `Dst` (for spilling `LReg`s; [`SFPLOAD`](SFPLOAD.md) with the same mode pops), whatever the lane predication, moving data as `MOD0_FMT_INT32` does. The thread's stack pointer `RWCs[CurrentThread].Sp` (set by [`SETRWC`](SETRWC.md)) plus `DEST_SP_BASE_Base` is added to the row in full, and the `Dst` RWC's part only in its low two bits. A push writes at the stack pointer, then moves it up by `SFPU_STACK_SEC[CurrentThread].Incr`.

With bit 10 of `Imm11` set, `SFPSTORE` writes [`SrcS`](SrcS.md) instead of `Dst`: the bank the Vector Unit writes, once Packer 1 has finished reading that bank, with the same lanes, columns and conversions as a store to `Dst`. It takes no part in `Dst`'s data-valid scheme, sets no format record and marks no rows: with `Done` set it hands its `SrcS` bank on to Packer 1. `MOD0_FMT_SRCB` takes its format from the format record of the bank the Vector Unit reads, not the bank it writes; while the two are different banks, this is `NonContractualBehavior`. A `MOD0_FMT_SRCB` store issued before any load of that bank has waited for the unpack that last wrote the bank can take its format from the record the bank had before that unpack. The row is formed as for a load of `SrcS` (`QuasarStoreSrcS`). `MOD0_FMT_INT32_ALL` is no stack on `SrcS`: it stores as `MOD0_FMT_INT32` does, whatever the lane predication, at the row an ordinary store of `SrcS` forms, and leaves the stack pointer where it is. This is `NonContractualBehavior`. `MOD0_FMT_INT32_SM` writes 0 into one cell for each lane, at the row a 16-bit mode forms, which is also `NonContractualBehavior`.

```c
void QuasarStore(uint4_t VD, uint4_t Mod0, uint3_t AddrMod, bool Done, uint11_t Imm11) {
  if (TTArchitecture != Quasar) {
    return; // Wormhole and Blackhole: the functional model above
  }
  // Quasar has a single configuration state.
  auto& ConfigState = Config[0];
  if (Imm11.Bit[0]) {
    UnsupportedFunctionality(); // Reserved
  }
  if (Imm11.Bit[10]) {
    QuasarStoreSrcS(VD, Mod0, AddrMod, Done, Imm11);
  } else {
    // Resolve MOD0_FMT_SRCB from the format record of the Vector Unit's Dst bank.
    uint4_t Mode = Mod0;
    if (Mode == MOD0_FMT_SRCB) {
      if (ConfigState.ALU_FORMAT_SPEC_REG_Dstacc_override) {
        // The format record is not read; see above.
        uint8_t Fmt = ThreadConfig[CurrentThread].SFPU_DEST_FMT_Enable ? ThreadConfig[CurrentThread].SFPU_DEST_FMT_Base
                                                                       : ConfigState.ALU_FORMAT_SPEC_REG_Dstacc_val;
        Mode = ConfigState.ALU_ACC_CTRL_SFPU_Fp32_enabled ? MOD0_FMT_FP32 : Fmt.Bit[2] ? MOD0_FMT_BF16 : MOD0_FMT_FP16;
      } else {
        uint8_t Rec = DstBanks[DstClients[2].Bank].FormatRecord;
        uint8_t Fmt = ThreadConfig[CurrentThread].SFPU_DEST_FMT_Enable ? ThreadConfig[CurrentThread].SFPU_DEST_FMT_Base : ConfigState.ALU_FORMAT_SPEC_REG2_Dstacc;
        Mode = ConfigState.ALU_ACC_CTRL_SFPU_Fp32_enabled ? MOD0_FMT_FP32 : Fmt.Bit[2] ? MOD0_FMT_BF16 : MOD0_FMT_FP16;
        switch (Rec) {
        case FP32:  Mode = MOD0_FMT_FP32; break;
        case FP16:  Mode = MOD0_FMT_FP16; break;
        case BF16:  Mode = MOD0_FMT_BF16; break;
        case INT32: Mode = MOD0_FMT_INT32; break;
        case INT8:  Mode = MOD0_FMT_INT8; break;
        case INT16: Mode = MOD0_FMT_INT16; break;
        case UINT8: Mode = MOD0_FMT_UINT8; break;
        }
      }
    } else if (Mode == MOD0_FMT_INT32_SM) {
      NonContractualBehavior(); // A 32-bit row's address, but only one cell, written with 0
    }

    // Form the Dst row, in the Vector Unit's Dst bank.
    bool Is32b = Mode in {MOD0_FMT_FP32, MOD0_FMT_INT32, MOD0_FMT_INT32_ALL, MOD0_FMT_INT32_SM, MOD0_FMT_LO16, MOD0_FMT_HI16};
    bool TwoCells = Is32b && Mode != MOD0_FMT_INT32_SM;
    if (ThreadConfig[CurrentThread].DEST_TARGET_REG_CFG_MATH_Offset >= 1024) {
      NonContractualBehavior(); // Past the end of Dst: the offset wraps
    }
    uint10_t Addr = (Imm11 & 0x3ff) + ThreadConfig[CurrentThread].DEST_TARGET_REG_CFG_MATH_Offset;
    uint10_t DstOffset = RWCs[CurrentThread].Dst + ConfigState.DEST_REGW_BASE_Base;
    uint10_t SpOffset = RWCs[CurrentThread].Sp + ConfigState.DEST_SP_BASE_Base;
    if (Mode == MOD0_FMT_INT32_ALL) {
      Addr += SpOffset + (DstOffset & 3);
    } else {
      Addr += DstOffset + (SpOffset & 3);
    }
    Addr ^= Is32b ? (DstClients[2].Bank << 8) : (DstClients[2].Bank << 9);
    if (Is32b && Addr >= 512) {
      UndefinedBehavior(); // Not a Dst32b row
    }
    uint1_t Bank = Is32b ? Addr.Bit[8] : Addr >> 9;

    // Record the format in the bank written, whatever the lane enables.
    // Under ALU_FORMAT_SPEC_REG_Dstacc_override, MOD0_FMT_SRCB records the format it resolved to.
    if (Mod0 == MOD0_FMT_SRCB && ConfigState.ALU_FORMAT_SPEC_REG_Dstacc_override && ConfigState.ALU_ACC_CTRL_SFPU_Fp32_enabled) {
      UnsupportedFunctionality(); // The format it then records is not described here
    }
    uint4_t RecordMode = ConfigState.ALU_FORMAT_SPEC_REG_Dstacc_override ? Mode : Mod0;
    DstBanks[Bank].FormatRecord = QuasarStoreRecord(RecordMode, DstBanks[DstClients[2].Bank].FormatRecord);

    for (unsigned Lane = 0; Lane < 32; ++Lane) {
      if (LaneConfig[Lane].BLOCK_DEST_WR_FROM_SFPU) { continue; }
      if ((VD < 12 || LaneConfig[Lane].DISABLE_BACKDOOR_LOAD) && (LaneEnabled[Lane] || Mode == MOD0_FMT_INT32_ALL)) {
        uint10_t Row = (Addr & ~3) + (Lane / 8);
        uint4_t Column = (Lane & 7) * 2;
        if (Addr.Bit[1] != LaneConfig[Lane].DEST_WR_COL_EXCHANGE) {
          Column += 1;
        }
        uint32_t Cells = QuasarStoreDatum(Mode, LReg[VD][Lane].u32, LaneConfig[Lane].ENABLE_FP16A_INF);
        DstBits[TwoCells ? Adj32(Row) : Row][Column] = Cells >> 16;
        if (TwoCells) {
          DstBits[Adj32Low(Row)][Column] = Cells & 0xffff;
        }
      }
    }

    // Mark all four rows of the group as defined, however many lanes are enabled.
    for (unsigned i = 0; i < 4; ++i) {
      uint10_t Row = (Addr & ~3) + i;
      DstRowValid[Is32b ? Adj32(Row) : Row] = true;
    }

    // Advance Dst / SrcA / SrcB RWCs (but _not_ Fidelity RWC).
    ApplyPartialAddrMod(AddrMod);

    // A push moves the stack pointer up.
    if (Mode == MOD0_FMT_INT32_ALL) {
      RWCs[CurrentThread].Sp += ConfigState.SFPU_STACK_SEC[CurrentThread].Incr;
    }

    // With Done, a "last" of the Vector Unit's Dst client on the bank the row is in.
    if (Done) {
      DstLast(2, Bank, ConfigState.SFPU_DEST_DVALID_CTRL_toggle_mask,
              ConfigState.SFPU_DEST_DVALID_CTRL_disable_auto_bank_id_toggle);
    }
  }
}

void QuasarStoreSrcS(uint4_t VD, uint4_t Mod0, uint3_t AddrMod, bool Done, uint11_t Imm11) {
  if (TTArchitecture != Quasar) {
    return; // Quasar only
  }
  // Quasar has a single configuration state.
  auto& ConfigState = Config[0];
  // The SrcS bank the Vector Unit writes, which Packer 1 has finished reading by now (SrcSBanks[Bank].VectorWriteReady).
  uint1_t Bank = SrcSClients[2].Bank;

  // Resolve MOD0_FMT_SRCB from the format record of the bank the Vector Unit reads.
  uint4_t Mode = Mod0;
  if (Mode == MOD0_FMT_SRCB) {
    switch (SrcSBanks[SrcSClients[1].Bank].FormatRecord) {
    case FP32:  Mode = MOD0_FMT_FP32; break;
    case FP16:  Mode = MOD0_FMT_FP16; break;
    case BF16:  Mode = MOD0_FMT_BF16; break;
    case INT32: Mode = MOD0_FMT_INT32; break;
    case INT8:  Mode = MOD0_FMT_INT8; break;
    case INT16: Mode = MOD0_FMT_INT16; break;
    case UINT8: Mode = MOD0_FMT_UINT8; break;
    default:    UnsupportedFunctionality(); break; // A format with no mode of its own
    }
    if (SrcSClients[1].Bank != Bank) {
      NonContractualBehavior(); // The record of the bank the Vector Unit reads, not the one it writes
    }
  } else if (Mode == MOD0_FMT_INT32_ALL) {
    NonContractualBehavior(); // No stack on SrcS: the stack pointer stays where it is
  } else if (Mode == MOD0_FMT_INT32_SM) {
    NonContractualBehavior(); // One 16-bit cell of 0 for each lane
  }

  // Form the SrcS row: six bits wide, with only the low two bits of the Dst RWC's part.
  bool Is32b = Mode in {MOD0_FMT_FP32, MOD0_FMT_INT32, MOD0_FMT_INT32_ALL, MOD0_FMT_LO16, MOD0_FMT_HI16};
  if (ThreadConfig[CurrentThread].DEST_TARGET_REG_CFG_MATH_Offset >= 1024) {
    NonContractualBehavior(); // Past the end of Dst: the offset wraps
  }
  uint10_t Addr = (Imm11 & 0x3ff) + ((RWCs[CurrentThread].Dst + ConfigState.DEST_REGW_BASE_Base) & 3);
  Addr += ThreadConfig[CurrentThread].DEST_TARGET_REG_CFG_MATH_Offset;
  Addr += RWCs[CurrentThread].Sp + ConfigState.DEST_SP_BASE_Base;
  Addr &= 0x3f;
  if (Addr >= (Is32b ? 12 : 24)) {
    UndefinedBehavior(); // Not a SrcS row
  }

  for (unsigned Lane = 0; Lane < 32; ++Lane) {
    if (LaneConfig[Lane].BLOCK_DEST_WR_FROM_SFPU) { continue; }
    if ((VD < 12 || LaneConfig[Lane].DISABLE_BACKDOOR_LOAD) && (LaneEnabled[Lane] || Mode == MOD0_FMT_INT32_ALL)) {
      // A 32-bit row's high half and, four 16-bit rows on, its low half (SrcS.md).
      uint5_t Row = Is32b ? 8 * (Addr >> 2) + (Lane / 8) : (Addr & ~3) + (Lane / 8);
      uint4_t Column = (Lane & 7) * 2;
      if (Addr.Bit[1] != LaneConfig[Lane].DEST_WR_COL_EXCHANGE) {
        Column += 1;
      }
      uint32_t Cells = QuasarStoreDatum(Mode, LReg[VD][Lane].u32, LaneConfig[Lane].ENABLE_FP16A_INF);
      SrcSBits[Bank][Row][Column] = Cells >> 16;
      if (Is32b) {
        SrcSBits[Bank][Row + 4][Column] = Cells & 0xffff;
      }
    }
  }

  // Advance Dst / SrcA / SrcB RWCs (but _not_ Fidelity RWC).
  ApplyPartialAddrMod(AddrMod);

  // With Done, the Vector Unit hands the bank on to Packer 1 (SrcS.md).
  if (Done) {
    SrcSVectorWriteDone();
  }
}

uint32_t QuasarToFP32(uint32_t x) {
  // Flush denormals to signed zero, and give NaNs a canonical mantissa.
  uint32_t Sign = x & 0x80000000;
  uint32_t Exp  = x & 0x7f800000;
  uint32_t Man  = x & 0x007fffff;
  if (Exp == 0) {
    Man = 0;
  } else if (Exp == 0x7f800000 && Man != 0) {
    Man = 0x400000;
  }
  return Sign | Exp | Man;
}

uint8_t QuasarStoreRecord(uint4_t Mod0, uint8_t SrcbRecord) {
  // The format record a store of mode Mod0 leaves: for MOD0_FMT_SRCB, SrcbRecord (that of the
  // Vector Unit's Dst bank); 0xff names no format.
  uint8_t Record = 0xff;
  switch (Mod0) {
  case MOD0_FMT_SRCB:   Record = SrcbRecord; break;
  case MOD0_FMT_FP16:   Record = FP16; break;
  case MOD0_FMT_BF16:   Record = BF16; break;
  case MOD0_FMT_FP32:   Record = FP32; break;
  case MOD0_FMT_INT32:  Record = INT32; break;
  case MOD0_FMT_INT8:   Record = INT8; break;
  case MOD0_FMT_UINT16: Record = INT16; break;
  case MOD0_FMT_INT16:  Record = INT16; break;
  }
  return Record;
}

uint16_t QuasarToFP16(uint32_t x, bool ENABLE_FP16A_INF) {
  // To Dst's Sign,Man(10b),Exp(5b)
  uint32_t Sign = x >> 31;
  uint32_t Exp = x.Bits[30:23];
  uint32_t Man = x.Bits[22:13];
  if (Exp <= 112) {
    Exp = 0, Man = 0; // Underflow and denormals become signed zero
  } else if (Exp >= 112 + 32 || (Exp == 112 + 31 && !ENABLE_FP16A_INF)) {
    Man = (Exp == 255 && x.Bits[22:0] != 0) ? 0x200 : 0; // Saturate: NaN keeps a canonical mantissa
    Exp = 31;
  } else {
    Exp -= 112; // Rebias from 8b Exp to 5b Exp, and truncate the mantissa toward zero
  }
  return (Sign << 15) | (Man << 5) | Exp;
}

uint32_t QuasarStoreDatum(uint4_t Mode, uint32_t Datum, bool ENABLE_FP16A_INF) {
  // The Dst cell written (high 16 bits) and, for a 32-bit mode, the low cell (low 16 bits).
  uint16_t Hi = 0; // Also MOD0_FMT_INT32_SM and MOD0_FMT_INT8_COMP
  uint16_t Lo = 0;
  switch (Mode) {
  case MOD0_FMT_FP16:      Hi = QuasarToFP16(Datum, ENABLE_FP16A_INF); break;
  case MOD0_FMT_BF16:      Hi = DstEncodeBF16(QuasarToFP32(Datum) >> 16); break;
  case MOD0_FMT_FP32:      Hi = DstEncodeBF16(QuasarToFP32(Datum) >> 16), Lo = QuasarToFP32(Datum) & 0xffff; break;
  case MOD0_FMT_INT32:     Hi = DstEncodeBF16(Datum >> 16), Lo = Datum & 0xffff; break;
  case MOD0_FMT_INT32_ALL: Hi = DstEncodeBF16(Datum >> 16), Lo = Datum & 0xffff; break;
  case MOD0_FMT_INT8:      Hi = ((Datum >> 31) << 15) | ((Datum & 0x7f) << 5) | ((Datum & 0x7f) != 0 ? 16 : 0); break;
  case MOD0_FMT_UINT8:     Hi = ((Datum & 0xff) << 5) | ((Datum & 0xff) != 0 ? 16 : 0); break;
  case MOD0_FMT_LO16_ONLY: Hi = Datum & 0xffff; break;
  case MOD0_FMT_HI16_ONLY: Hi = Datum >> 16; break;
  case MOD0_FMT_INT16:     Hi = ((Datum >> 31) << 15) | (Datum & 0x7fff); break;
  case MOD0_FMT_UINT16:    Hi = Datum & 0xffff; break;
  case MOD0_FMT_LO16:      Hi = Datum & 0xffff, Lo = Datum >> 16; break;
  case MOD0_FMT_HI16:      Hi = Datum >> 16, Lo = Datum & 0xffff; break;
  }
  return (uint32_t(Hi) << 16) | Lo;
}
```

## Instruction scheduling

Below, a held `SFPSTORE` is one that stores an `LReg` that the Vector Unit (SFPU) instruction before it writes a cycle late, and on Wormhole the halves of `Dst` are rows 0 through 511 and rows 512 through 1023 when `Dst` holds 16-bit data, or rows 0 through 255 and rows 256 through 511 when it holds 32-bit data.

| Situation | Chips | Result | Avoided by |
|---|---|---|---|
| `SFPSTORE` right after a Matrix Unit (FPU) instruction of the same thread that writes the same `Dst` row | Quasar | The Matrix Unit write can overwrite it: the `SFPSTORE`'s cells are `UnpredictableValue` | An instruction between them |
| Matrix Unit (FPU) instruction writing the cells of a held `SFPSTORE` right after it | Quasar | As above | An instruction between them |
| Matrix Unit (FPU) instruction reading an `SFPSTORE`'s cell right after it, or with one non-Vector Unit instruction between them after a held `SFPSTORE` | Quasar | It can read the old contents: the datums it reads are `UnpredictableValue` | [`STALLWAIT`](STALLWAIT.md#quasar) with B6 and C18 between them, held or not |
| `SFPSTORE` into rows that an unpack to `Dst` may still be writing | Quasar | The unpack can overwrite it: the `SFPSTORE`'s cells are `UnpredictableValue` | The thread that issued the unpack waits for unpacker 0 first |

On Wormhole and Blackhole, an `SFPSTORE` (`Later`, or the `SFPLOADMACRO` that schedules it) into `Dst` after an instruction (`Earlier`, issued before it by the same thread or another) that writes `Dst` is ordered after it as `SFPSTOREAfterDstWrite` says, in the terms of [`Dst`](Dst.md#instruction-scheduling) and the Wait Gate's [instruction history](WaitGate.md#instruction-history). An `UNPACR` to `Dst` issued after an `SFPSTORE` is ordered after it with no wait.

```c
DstRace SFPSTOREAfterDstWrite(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  if (TTArchitecture == Wormhole && Earlier.Client == MatrixUnit && Earlier.Writes && SameHalf(Earlier, Later) &&
      !(Earlier.Opcode in {MOVA2D, MOVB2D} && Earlier.Thread == Later.Thread) && !WaitedFor(Earlier, 7, Later)) {
    return RaceUndefined;
  }
  if (Earlier.Client == Unpacker && SameHalf(Earlier, Later) && !WaitedFor(Earlier, 1, Later) &&
      (TTArchitecture != Blackhole || Later.ScheduledStore)) {
    return HalfUnpredictable;
  }
  if (TTArchitecture == Wormhole && Earlier.Client == ZeroAcc && Earlier.SingleRow &&
      MatrixUnitBusyBesidesMovesAt(Earlier) && SameCells(Earlier, Later) &&
      UnrelatedInstructionsBetween(Earlier, Later) < 3 && !WaitedFor(Earlier, 7, Later)) {
    return LaterUnpredictable;
  }
  if (TTArchitecture == Blackhole && Earlier.Client == Unpacker && SameCells(Earlier, Later) &&
      !WaitedFor(Earlier, 1, Later)) {
    return LaterUnpredictable;
  }
  return InOrder;
}
```

For a store to `SrcS`, [`SrcS`](SrcS.md#ordering) says when an unpack by Unpacker 2 can make it `UndefinedBehavior`.

On Wormhole, when an `SFPSTORE` and a Matrix Unit (FPU) instruction write the same half in the same cycle, in practice the Matrix Unit (FPU) instruction's write is lost (all of it, if every lane of the `SFPSTORE` is enabled), whichever rows of that half the two instructions target, and the `SFPSTORE`'s write happens. Within a single thread, this happens when the `SFPSTORE` starts exactly three cycles after the Matrix Unit (FPU) starts an [`MVMUL`](MVMUL.md), [`DOTPV`](DOTPV.md), [`ELWADD`](ELWADD.md), [`ELWSUB`](ELWSUB.md), [`ELWMUL`](ELWMUL.md), [`GAPOOL`](GAPOOL.md) or [`GMPOOL`](GMPOOL.md) (e.g. that instruction, two `NOP`s, then `SFPSTORE`). As the Matrix Unit (FPU) can start an instruction later than the thread issues it, counting instructions (or `NOP`s) between the two is not a reliable way to avoid this. Condition code C7 only considers the current thread's instructions, so another thread's Matrix Unit (FPU) instructions, `MOVA2D` and `MOVB2D` included, need that thread's wait before a hand-over, or the two working on different halves.

Nothing makes an `SFPSTORE` wait for an earlier `UNPACR` to `Dst`, and the unpack writes its rows one at a time for as long as its L1 reads take. On Wormhole an unpack's write also meets an `SFPSTORE` into its half as a Matrix Unit (FPU) instruction's does: if the two write that half in the same cycle, the unpack's write is lost, whichever rows of that half the two target. For example, an `UNPACR` of 1024 FP32 datums to 32-bit `Dst`, then an `SFPSTORE` into its last four rows with up to four `NOP`s between them (up to 16 when both are issued from the replay buffer), leaves the unpack's datums there rather than the `SFPSTORE`'s, and an `SFPSTORE` into other rows of that half can leave one of the unpack's rows holding its old contents. In the other order, an `UNPACR` to `Dst` writes its rows after the `SFPSTORE` has written, whichever rows of `Dst` the two write (e.g. an `SFPSTORE` into rows 16 through 19 of 32-bit `Dst`, then an `UNPACR` into row 16, with no instruction between them, from the replay buffer: row 16 holds the unpacked datums, and the `SFPSTORE`'s other rows its datums).
