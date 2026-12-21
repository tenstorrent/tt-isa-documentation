# `SFPLOAD` (Move from `Dst` to `LReg`)

**Summary:** Move (up to) 32 datums from the even or odd columns of four consecutive rows of [`Dst`](Dst.md) to an `LReg`. To bridge the gap between [`Dst` data types](Dst.md#data-types) and [`LReg` data types](LReg.md#data-types), some data type conversions are supported as part of the instruction, though software might still want a subsequent `SFPSTOCHRND` or `SFPCAST` instruction to achieve a richer set of conversions.

> [!TIP]
> Compared to Wormhole, some modes of `SFPLOAD` have changes in Blackhole:
> * `MOD0_FMT_INT32_ALL`: Overhauled addressing mode.
> * `MOD0_FMT_INT8`: Range increased from ±127 to ±255.
> * `MOD0_FMT_INT8_COMP`: Deprecated, and no longer performs a data type conversion.
> * `MOD0_FMT_INT32_SM`: Deprecated, and no longer performs a data type conversion.
>
> There is also a minor change to the encoding of `AddrMod`, though this is invisible to the programmer if using the `TT_SFPLOAD` macro (or one of its siblings).

**Backend execution unit:** [Vector Unit (SFPU)](VectorUnit.md), load sub-unit

On Quasar, `SFPLOAD` can also load from [`SrcS`](SrcS.md), and its modes differ: see [Quasar](#quasar).

## Syntax

```c
TT_SFPLOAD(/* u4 */ VD, /* u4 */ Mod0, /* u2 */ AddrMod, /* u10 */ Imm10)
```

On Quasar, the syntax is instead:

```c
TT_SFPLOAD(/* u4 */ VD, /* u4 */ Mod0, /* u3 */ AddrMod, /* bool */ Done, /* u11 */ Imm11)
```

## Encoding

![](../../Diagrams/Out/Bits32_SFPLOAD.svg)

On Blackhole, `AddrMod` is a `u3` rather than a `u2`, giving this encoding:

![](../../Diagrams/Out/Bits32_SFPLOAD_BH.svg)

On Quasar, the encoding is instead:

![](../../Diagrams/Out/Bits32_SFPLOAD_Quasar.svg)

Bit 12 is reserved, and setting it is `UnsupportedFunctionality`. Bit 10 of `Imm11` selects `SrcS` (when set) or `Dst`, and bit 0 is reserved: setting it is `UnsupportedFunctionality` too.

## Data type conversions

One of the following data type conversions is specified using the `Mod0` field:

|`SFPLOAD` Mode|Expected [`Dst` data type](Dst.md#data-types)|→|Resultant [`LReg` data type](LReg.md#data-types)|
|---|---|---|---|
|`MOD0_FMT_FP16`|FP16 (configurable handling of infinity)|→|FP32|
|`MOD0_FMT_BF16`|BF16|→|FP32|
|`MOD0_FMT_FP32`|FP32 or Integer "32"|→|FP32 or sign-magnitude integer (as per `Dst` type)|
|`MOD0_FMT_INT32`|FP32 or Integer "32"|→|FP32 or sign-magnitude integer (as per `Dst` type)|
|`MOD0_FMT_INT32_ALL` (‡)|FP32 or Integer "32"|→|FP32 or sign-magnitude integer (as per `Dst` type)|
|`MOD0_FMT_INT32_SM` on Wormhole|Integer "32"|→|Two's complement integer|
|`MOD0_FMT_INT32_SM` on Blackhole (†)|FP32 or Integer "32"|→|FP32 or sign-magnitude integer (as per `Dst` type)|
|`MOD0_FMT_INT8`|Integer "8" in range ±127 (on Blackhole, ±255)|→|Sign-magnitude integer|
|`MOD0_FMT_INT8_COMP` on Wormhole|Integer "8"|→|Two's complement integer|
|`MOD0_FMT_INT8_COMP` on Blackhole (†)|Integer "8"|→|Sign-magnitude integer|
|`MOD0_FMT_LO16_ONLY`|Integer "16" containing opaque 16 bits|→|Unsigned integer (write to low 16 bits, preserve high 16)|
|`MOD0_FMT_HI16_ONLY`|Integer "16" containing opaque 16 bits|→|Unsigned integer (write to high 16 bits, preserve low 16)|
|`MOD0_FMT_INT16`|Integer "16"|→|Sign-magnitude integer|
|`MOD0_FMT_UINT16`|Integer "16" containing opaque 16 bits|→|Unsigned integer (zero-extend to 32 bits)|
|`MOD0_FMT_LO16`|Integer "16" containing opaque 16 bits|→|Unsigned integer (zero-extend to 32 bits)|
|`MOD0_FMT_HI16`|Integer "16" containing opaque 16 bits|→|Unsigned integer (write to high 16 bits, zero low 16)|

(†) This mode is deprecated. It is included in the table because it was useful in Wormhole, but Blackhole no longer performs conversions from sign-magnitude to two's complement integers as part of `SFPLOAD`. Software is encouraged to use [`SFPCAST`](SFPCAST_IntInt.md) instead.

(‡) This mode also changes the addressing scheme slightly, and causes `LaneEnabled` to be ignored; see the functional model for details.

The `MOD0_FMT_SRCB` mode resolves to one of `MOD0_FMT_FP16` or `MOD0_FMT_BF16` or `MOD0_FMT_FP32`; see the functional model for details.

## Cross-lane data movement pattern

Assuming all 32 lanes active:

![](../../Diagrams/Out/CrossLane_SFPLOAD.svg)

Note that this pattern is the exact inverse of [`SFPSTORE`](SFPSTORE.md).

## Functional model

```c
if (TTArchitecture == Quasar) {
  QuasarLoad(VD, Mod0, AddrMod, Done, Imm11);
  return;
}
uint1_t StateID = ThreadConfig[CurrentThread].CFG_STATE_ID_StateID;
auto& ConfigState = Config[StateID];

// Resolve MOD0_FMT_SRCB to something concrete.
if (Mod0 == MOD0_FMT_SRCB) {
  if (ConfigState.ALU_ACC_CTRL_SFPU_Fp32_enabled) {
    Mod0 = MOD0_FMT_FP32; // NB: Functionally identical to MOD0_FMT_INT32.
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
if (TTArchitecture == Wormhole) {
  Addr += (Mod0 == MOD0_FMT_INT32_ALL) ? (DstOffset & 3) : DstOffset;
} else if (Mod0 == MOD0_FMT_INT32_ALL) {
  if (RWCs[CurrentThread].Sp != 0) {
    RWCs[CurrentThread].Sp -= ThreadConfig[CurrentThread].SFPU_STACK_Incr;
  } else if (ConfigState.DEST_SP_BASE_Base >= 1024) {
    // In practice the address still steps down by SFPU_STACK_Incr, though Sp stays 0.
    UnsupportedFunctionality();
  }
  uint10_t SpOffset = RWCs[CurrentThread].Sp + ConfigState.DEST_SP_BASE_Base;
  Addr += SpOffset + (DstOffset & 3);
} else {
  uint10_t SpOffset = RWCs[CurrentThread].Sp + ConfigState.DEST_SP_BASE_Base;
  Addr += DstOffset + (SpOffset & 3);
}

if (VD < 8) {
  for (unsigned Lane = 0; Lane < 32; ++Lane) {
    if (LaneConfig[Lane].BLOCK_SFPU_RD_FROM_DEST) { continue; }
    if (LaneEnabled[Lane] || Mod0 == MOD0_FMT_INT32_ALL) {
      uint32_t Datum;
      uint10_t Row = (Addr & ~3) + (Lane / 8);
      uint4_t Column = (Lane & 7) * 2;
      if ((Addr & 2) || LaneConfig[Lane & 7].DEST_RD_COL_EXCHANGE) {
        Column += 1;
      }
      switch (Mod0) {
      case MOD0_FMT_FP16:      Datum = ReadFP16(Dst16b[Row][Column], LaneConfig[Lane].ENABLE_FP16A_INF); break;
      case MOD0_FMT_BF16:      Datum = uint32_t(DstDecodeBF16(Dst16b[Row][Column])) << 16; break;
      case MOD0_FMT_FP32:      Datum = DstDecodeFP32(Dst32b[Row][Column]); break;
      case MOD0_FMT_INT32:     Datum = DstDecodeFP32(Dst32b[Row][Column]); break;
      case MOD0_FMT_INT32_ALL: Datum = DstDecodeFP32(Dst32b[Row][Column]); break;
      case MOD0_FMT_INT32_SM:  Datum = DstDecodeFP32(Dst32b[Row][Column]); if (TTArchitecture == Wormhole) { Datum = SignMagToTwosComp(Datum); } break;
      case MOD0_FMT_INT8:      Datum = TTArchitecture == Wormhole ? SignMag8ToSignMag32(Dst16b[Row][Column]) : SignMag9ToSignMag32(Dst16b[Row][Column]); break;
      case MOD0_FMT_INT8_COMP: Datum = SignMag11ToSignMag32(Dst16b[Row][Column]); if (TTArchitecture == Wormhole) { Datum = SignMagToTwosComp(Datum); } break;
      case MOD0_FMT_LO16_ONLY: Datum = (LReg[VD][Lane].u32 & 0xffff0000) | Dst16b[Row][Column]; break;
      case MOD0_FMT_HI16_ONLY: Datum = (Dst16b[Row][Column] << 16) | (LReg[VD][Lane].u32 & 0x0000ffff); break;
      case MOD0_FMT_INT16:     Datum = SignMag16ToSignMag32(Dst16b[Row][Column]); break;
      case MOD0_FMT_UINT16:    Datum = Dst16b[Row][Column]; break;
      case MOD0_FMT_LO16:      Datum = Dst16b[Row][Column]; break;
      case MOD0_FMT_HI16:      Datum = Dst16b[Row][Column] << 16; break;
      case MOD0_FMT_ZERO:      Datum = 0; break;
      // NB: MOD0_FMT_SRCB already resolved to either MOD0_FMT_FP32 or MOD0_FMT_BF16 or MOD0_FMT_FP16.
      }
      LReg[VD][Lane].u32 = Datum;
      if (VD < 4 && LaneConfig[Lane].ENABLE_DEST_INDEX && LaneConfig[Lane].CAPTURE_DEFAULT_DEST_INDEX) {
        LReg[VD + 4][Lane].u32 = (Row << 4) | Column;
      }
    }
  }
}

// Advance Dst / SrcA / SrcB RWCs (but _not_ Fidelity RWC).
ApplyPartialAddrMod(AddrMod);
```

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

uint32_t ReadFP16(uint16_t x, bool ENABLE_FP16A_INF) {
  // Dst contained Sign,Man(10b),Exp(5b)
  uint32_t Sign = x >> 15;
  uint32_t Man = (x >> 5) & 0x3ff;
  uint32_t Exp = x & 0x1f;
  if (ENABLE_FP16A_INF && Exp == 0x1f && Man == 0x3ff) {
    Exp = 255, Man = 0; // Remap largest possible value to IEEE754 infinity
  } else if (Exp != 0) {
    Exp += 112; // Rebias from 5b Exp to 8b Exp
  } else {
    // Denormals become some other denormal, but subsequent arithmetic operations will flush denormals to zero
  }
  return (Sign << 31) | (Exp << 23) | (Man << 13);
}

uint32_t SignMag8ToSignMag32(uint16_t x) {
  // Dst contained Sign,Ignored(3b),Mag(7b),Ignored(5b)
  uint32_t Sign = x >> 15;
  uint32_t Mag  = (x >> 5) & 0x7f;
  return (Sign << 31) | Mag;
}

uint32_t SignMag9ToSignMag32(uint16_t x) {
  // Dst contained Sign,Ignored(2b),Mag(8b),Ignored(5b)
  uint32_t Sign = x >> 15;
  uint32_t Mag  = (x >> 5) & 0xff;
  return (Sign << 31) | Mag;
}

uint32_t SignMag11ToSignMag32(uint16_t x) {
  // Dst contained Sign,Mag(10b),Ignored(5b)
  uint32_t Sign = x >> 15;
  uint32_t Mag  = (x >> 5) & 0x3ff;
  return (Sign << 31) | Mag;
}

uint32_t SignMag16ToSignMag32(uint16_t x) {
  // Dst contained Sign,Mag(15b)
  uint32_t Sign = x >> 15;
  uint32_t Mag  = x & 0x7fff;
  return (Sign << 31) | Mag;
}

uint32_t SignMagToTwosComp(uint32_t x) {
  // Convert from sign and 31-bit magnitude to 32-bit two's complement.
  uint32_t Sign = x & 0x80000000;
  uint32_t Mag  = x & 0x7fffffff;
  return Sign ? -Mag : Mag;
}
```

## Quasar

On Quasar, `SFPLOAD` is an access of the Vector Unit's `Dst` client (client 2, see [`Dst`](Dst.md)): it first waits until the data-valid condition of the bank it addresses holds (`SFPU_DEST_DVALID_CTRL`), and with `Done` set it is then that client's "last" on that bank. It does not consult `DstRowValid`: a row that [`ZEROACC`](ZEROACC.md) marked undefined loads its stored bits. `MOD0_FMT_SRCB` takes its format from the format record of the bank `DstClients[2].Bank` names. With `ALU_FORMAT_SPEC_REG_Dstacc_override` set, `MOD0_FMT_SRCB` on `Dst` does not read the record: it is `MOD0_FMT_FP32` with `ALU_ACC_CTRL_SFPU_Fp32_enabled`, else `MOD0_FMT_BF16` or `MOD0_FMT_FP16` by bit 2 of `SFPU_DEST_FMT_Base` (with `SFPU_DEST_FMT_Enable`) or else of `ALU_FORMAT_SPEC_REG_Dstacc_val`. The modes otherwise differ from Wormhole and Blackhole: `MOD0_FMT_FP16` flushes denormals to signed zero and, with `ENABLE_FP16A_INF` clear, reads exponent 31 as infinity or NaN; `MOD0_FMT_INT32_ALL` pops from a stack in `Dst` (below); mode 11 is `MOD0_FMT_UINT8` (an unsigned 8-bit magnitude) rather than `MOD0_FMT_ZERO`; and `MOD0_FMT_INT32_SM` and `MOD0_FMT_INT8_COMP` load 0.

`MOD0_FMT_INT32_ALL` pops an `LReg` from a stack in `Dst` (for spilling `LReg`s; [`SFPSTORE`](SFPSTORE.md) with the same mode pushes), whatever the lane predication, moving data as `MOD0_FMT_INT32` does. The thread's stack pointer `RWCs[CurrentThread].Sp` (set by [`SETRWC`](SETRWC.md)) plus `DEST_SP_BASE_Base` is added to the row in full, and the `Dst` RWC's part only in its low two bits. A pop reads `SFPU_STACK_SEC[CurrentThread].Incr` rows below the stack pointer, unless the stack pointer is 0, and then moves the stack pointer down by as much, unless it is 0; popping more than was pushed, from a stack pointer between 0 and the increment, is `NonContractualBehavior` (the stack pointer wraps). A `DEST_SP_BASE_Base` of 1024 or more makes a pop read below the stack pointer even when it is 0.

With bit 10 of `Imm11` set, `SFPLOAD` reads [`SrcS`](SrcS.md) instead of `Dst`: the bank the Vector Unit reads, once that bank holds data, with the same lanes, columns and conversions as a load of `Dst`. It takes no part in `Dst`'s data-valid scheme: with `Done` set it hands its `SrcS` bank on. `MOD0_FMT_SRCB` takes its format from the bank's format record alone. The row is six bits wide and adds only the low two bits of the `Dst` RWC's part (`QuasarLoadSrcS`). `MOD0_FMT_INT32_ALL` is no stack on `SrcS`: it loads as `MOD0_FMT_INT32` does, whatever the lane predication, from the row a pop of `Dst` would read (`SFPU_STACK_SEC[CurrentThread].Incr` rows below the stack pointer, unless the stack pointer is 0), and leaves the stack pointer where it is. This is `NonContractualBehavior`. With `ENABLE_DEST_INDEX` and `CAPTURE_DEFAULT_DEST_INDEX`, a load of `SrcS` into `LReg[0]` to `LReg[3]` writes `LReg[VD + 4]` with the index a 16-bit load of `Dst` would capture at the address before its cut to six bits, plus bit 14; this is `NonContractualBehavior` too.

```c
void QuasarLoad(uint4_t VD, uint4_t Mod0, uint3_t AddrMod, bool Done, uint11_t Imm11) {
  if (TTArchitecture != Quasar) {
    return; // Wormhole and Blackhole: the functional model above
  }
  // Quasar has a single configuration state.
  auto& ConfigState = Config[0];
  if (Imm11 & 1) {
    UnsupportedFunctionality(); // Reserved
  }
  if (Imm11 & 0x400) {
    QuasarLoadSrcS(VD, Mod0, AddrMod, Done, Imm11);
  } else {
    // Resolve MOD0_FMT_SRCB from the format record of the Vector Unit's Dst bank.
    uint4_t Mode = Mod0;
    if (Mode == MOD0_FMT_SRCB) {
      if (ConfigState.ALU_FORMAT_SPEC_REG_Dstacc_override) {
        // The format record is not read; see above.
        uint8_t Fmt = ThreadConfig[CurrentThread].SFPU_DEST_FMT_Enable ? ThreadConfig[CurrentThread].SFPU_DEST_FMT_Base
                                                                       : ConfigState.ALU_FORMAT_SPEC_REG_Dstacc_val;
        Mode = ConfigState.ALU_ACC_CTRL_SFPU_Fp32_enabled ? MOD0_FMT_FP32 : (Fmt & 4) ? MOD0_FMT_BF16 : MOD0_FMT_FP16;
      } else {
        uint8_t Rec = DstBanks[DstClients[2].Bank].FormatRecord;
        Mode = ConfigState.ALU_ACC_CTRL_SFPU_Fp32_enabled ? MOD0_FMT_FP32 : (Rec & 4) ? MOD0_FMT_BF16 : MOD0_FMT_FP16;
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
    }

    // Form the Dst row, in the Vector Unit's Dst bank.
    bool Is32b = Mode in {MOD0_FMT_FP32, MOD0_FMT_INT32, MOD0_FMT_INT32_ALL, MOD0_FMT_INT32_SM};
    if (ThreadConfig[CurrentThread].DEST_TARGET_REG_CFG_MATH_Offset >= 1024) {
      NonContractualBehavior(); // Past the end of Dst: the offset wraps
    }
    uint10_t Addr = (Imm11 & 0x3ff) + ThreadConfig[CurrentThread].DEST_TARGET_REG_CFG_MATH_Offset;
    uint10_t DstOffset = RWCs[CurrentThread].Dst + ConfigState.DEST_REGW_BASE_Base;
    uint10_t SpOffset = RWCs[CurrentThread].Sp + ConfigState.DEST_SP_BASE_Base;
    if (Mode == MOD0_FMT_INT32_ALL) {
      // A pop reads below the stack pointer, unless it is at its base.
      if (SpOffset != ConfigState.DEST_SP_BASE_Base) {
        SpOffset -= ConfigState.SFPU_STACK_SEC[CurrentThread].Incr;
      }
      Addr += SpOffset + (DstOffset & 3);
    } else {
      Addr += DstOffset + (SpOffset & 3);
    }
    Addr ^= Is32b ? (DstClients[2].Bank << 8) : (DstClients[2].Bank << 9);
    if (Is32b && Addr >= 512) {
      UndefinedBehavior(); // Not a Dst32b row
    }

    for (unsigned Lane = 0; Lane < 32; ++Lane) {
      if (LaneConfig[Lane].BLOCK_SFPU_RD_FROM_DEST) { continue; }
      if ((LaneEnabled[Lane] || Mode == MOD0_FMT_INT32_ALL) && VD < 8) {
        uint10_t Row = (Addr & ~3) + (Lane / 8);
        uint4_t Column = (Lane & 7) * 2;
        if (((Addr >> 1) & 1) != LaneConfig[Lane].DEST_RD_COL_EXCHANGE) {
          Column += 1;
        }
        uint16_t Hi = DstBits[Is32b ? Adj32(Row) : Row][Column];
        uint16_t Lo = DstBits[Is32b ? Adj32Low(Row) : Row][Column]; // Read only by 32-bit modes
        LReg[VD][Lane].u32 = QuasarLoadDatum(Mode, Hi, Lo, LaneConfig[Lane].ENABLE_FP16A_INF, LReg[VD][Lane].u32);
        if (VD < 4 && LaneConfig[Lane].ENABLE_DEST_INDEX && LaneConfig[Lane].CAPTURE_DEFAULT_DEST_INDEX) {
          LReg[VD + 4][Lane].u32 = (Row << 4) | Column;
        }
      }
    }

    // Advance Dst / SrcA / SrcB RWCs (but _not_ Fidelity RWC).
    ApplyPartialAddrMod(AddrMod);

    // A pop moves the stack pointer down, unless it is 0.
    if (Mode == MOD0_FMT_INT32_ALL && RWCs[CurrentThread].Sp != 0) {
      if (RWCs[CurrentThread].Sp < ConfigState.SFPU_STACK_SEC[CurrentThread].Incr) {
        NonContractualBehavior(); // Popping more than was pushed: Sp wraps
      }
      RWCs[CurrentThread].Sp -= ConfigState.SFPU_STACK_SEC[CurrentThread].Incr;
    }

    // With Done, a "last" of the Vector Unit's Dst client on the bank the row is in.
    if (Done) {
      DstLast(2, Is32b ? (Addr >> 8) & 1 : Addr >> 9, ConfigState.SFPU_DEST_DVALID_CTRL_toggle_mask,
              ConfigState.SFPU_DEST_DVALID_CTRL_disable_auto_bank_id_toggle);
    }
  }
}

void QuasarLoadSrcS(uint4_t VD, uint4_t Mod0, uint3_t AddrMod, bool Done, uint11_t Imm11) {
  if (TTArchitecture != Quasar) {
    return; // Quasar only
  }
  // Quasar has a single configuration state.
  auto& ConfigState = Config[0];
  // The SrcS bank the Vector Unit reads, which holds data by now (SrcSBanks[Bank].DataValid).
  uint1_t Bank = SrcSClients[1].Bank;

  // Resolve MOD0_FMT_SRCB from the format record of that bank.
  uint4_t Mode = Mod0;
  if (Mode == MOD0_FMT_SRCB) {
    switch (SrcSBanks[Bank].FormatRecord) {
    case FP32:  Mode = MOD0_FMT_FP32; break;
    case FP16:  Mode = MOD0_FMT_FP16; break;
    case BF16:  Mode = MOD0_FMT_BF16; break;
    case INT32: Mode = MOD0_FMT_INT32; break;
    case INT8:  Mode = MOD0_FMT_INT8; break;
    case INT16: Mode = MOD0_FMT_INT16; break;
    case UINT8: Mode = MOD0_FMT_UINT8; break;
    default:    UnsupportedFunctionality(); break; // A format with no mode of its own
    }
  } else if (Mode == MOD0_FMT_INT32_ALL) {
    NonContractualBehavior(); // No stack on SrcS: the stack pointer stays where it is
  }

  // Form the SrcS row: six bits wide, with only the low two bits of the Dst RWC's part.
  bool Is32b = Mode in {MOD0_FMT_FP32, MOD0_FMT_INT32, MOD0_FMT_INT32_ALL, MOD0_FMT_INT32_SM};
  if (ThreadConfig[CurrentThread].DEST_TARGET_REG_CFG_MATH_Offset >= 1024) {
    NonContractualBehavior(); // Past the end of Dst: the offset wraps
  }
  uint10_t Addr = (Imm11 & 0x3ff) + ((RWCs[CurrentThread].Dst + ConfigState.DEST_REGW_BASE_Base) & 3);
  Addr += ThreadConfig[CurrentThread].DEST_TARGET_REG_CFG_MATH_Offset;
  uint10_t SpOffset = RWCs[CurrentThread].Sp + ConfigState.DEST_SP_BASE_Base;
  if (Mode == MOD0_FMT_INT32_ALL && SpOffset != ConfigState.DEST_SP_BASE_Base) {
    SpOffset -= ConfigState.SFPU_STACK_SEC[CurrentThread].Incr; // The row a pop of Dst would read
  }
  Addr += SpOffset;
  uint10_t Word = Addr; // Before the cut to a SrcS row
  Addr &= 0x3f;
  if (Addr >= (Is32b ? 12 : 24)) {
    UndefinedBehavior(); // Not a SrcS row
  }

  for (unsigned Lane = 0; Lane < 32; ++Lane) {
    if (LaneConfig[Lane].BLOCK_SFPU_RD_FROM_DEST) { continue; }
    if ((LaneEnabled[Lane] || Mode == MOD0_FMT_INT32_ALL) && VD < 8) {
      // A 32-bit row's high half and, four 16-bit rows on, its low half (SrcS.md).
      uint5_t Row = Is32b ? 8 * (Addr >> 2) + (Lane / 8) : (Addr & ~3) + (Lane / 8);
      uint4_t Column = (Lane & 7) * 2;
      if (((Addr >> 1) & 1) != LaneConfig[Lane].DEST_RD_COL_EXCHANGE) {
        Column += 1;
      }
      uint16_t Hi = SrcSBits[Bank][Row][Column];
      uint16_t Lo = SrcSBits[Bank][Is32b ? Row + 4 : Row][Column]; // Read only by 32-bit modes
      LReg[VD][Lane].u32 = QuasarLoadDatum(Mode, Hi, Lo, LaneConfig[Lane].ENABLE_FP16A_INF, LReg[VD][Lane].u32);
      if (VD < 4 && LaneConfig[Lane].ENABLE_DEST_INDEX && LaneConfig[Lane].CAPTURE_DEFAULT_DEST_INDEX) {
        NonContractualBehavior(); // The index a 16-bit load of Dst at Word would capture, with bit 14 set
        LReg[VD + 4][Lane].u32 = 0x4000 | (((Word & ~3) + (Lane / 8)) << 4) | Column;
      }
    }
  }

  // Advance Dst / SrcA / SrcB RWCs (but _not_ Fidelity RWC).
  ApplyPartialAddrMod(AddrMod);

  // With Done, the Vector Unit hands the bank on (SrcS.md).
  if (Done) {
    SrcSVectorReadDone();
  }
}

uint32_t QuasarReadFP16(uint16_t x, bool ENABLE_FP16A_INF) {
  // Dst contained Sign,Man(10b),Exp(5b)
  uint32_t Sign = x >> 15;
  uint32_t Man = (x >> 5) & 0x3ff;
  uint32_t Exp = x & 0x1f;
  if (Exp == 0) {
    Man = 0; // Denormals become signed zero
  } else if (Exp == 0x1f && Man == (ENABLE_FP16A_INF ? 0x3ff : 0)) {
    Exp = 255, Man = 0; // Infinity
  } else if (Exp == 0x1f && !ENABLE_FP16A_INF) {
    Exp = 255; // NaN
  } else {
    Exp += 112; // Rebias from 5b Exp to 8b Exp
  }
  return (Sign << 31) | (Exp << 23) | (Man << 13);
}

uint32_t QuasarLoadDatum(uint4_t Mode, uint16_t Hi, uint16_t Lo, bool ENABLE_FP16A_INF, uint32_t Old) {
  // Hi and Lo are the Dst cells read (Lo only by 32-bit modes), Old the LReg lane's previous contents.
  uint32_t Datum = 0; // Also MOD0_FMT_INT32_SM and MOD0_FMT_INT8_COMP
  switch (Mode) {
  case MOD0_FMT_FP16:      Datum = QuasarReadFP16(Hi, ENABLE_FP16A_INF); break;
  case MOD0_FMT_BF16:      Datum = uint32_t(DstDecodeBF16(Hi)) << 16; break;
  case MOD0_FMT_FP32:      Datum = (uint32_t(DstDecodeBF16(Hi)) << 16) | Lo; break;
  case MOD0_FMT_INT32:     Datum = (uint32_t(DstDecodeBF16(Hi)) << 16) | Lo; break;
  case MOD0_FMT_INT32_ALL: Datum = (uint32_t(DstDecodeBF16(Hi)) << 16) | Lo; break;
  case MOD0_FMT_INT8:      Datum = SignMag8ToSignMag32(Hi); break;
  case MOD0_FMT_UINT8:     Datum = (Hi >> 5) & 0xff; break;
  case MOD0_FMT_LO16_ONLY: Datum = (Old & 0xffff0000) | Hi; break;
  case MOD0_FMT_HI16_ONLY: Datum = (uint32_t(Hi) << 16) | (Old & 0x0000ffff); break;
  case MOD0_FMT_INT16:     Datum = SignMag16ToSignMag32(Hi); break;
  case MOD0_FMT_UINT16:    Datum = Hi; break;
  case MOD0_FMT_LO16:      Datum = Hi; break;
  case MOD0_FMT_HI16:      Datum = uint32_t(Hi) << 16; break;
  }
  return Datum;
}
```

On Quasar, `SFPLOAD` writes `LReg[VD]` only for `VD` below 8; `VD` of 12 or more can instead write the instruction to `InstructionTemplate`, as described in [`SFPLOADMACRO`](SFPLOADMACRO.md), and the instruction then still waits, applies `AddrMod` and does what `Done` says.

## Instruction scheduling

On Quasar, an `SFPLOAD` of `Dst` rows that a Matrix Unit (FPU) instruction of the same thread writes can read their old contents if two or fewer instructions come between the two, and so can an `SFPLOAD` right after an [`SFPSTORE`](SFPSTORE.md) of the same cells (or with one instruction other than a Vector Unit (SFPU) instruction between them, if the `SFPSTORE` stores an `LReg` that the Vector Unit instruction before it writes a cycle late), and an `SFPLOAD` of rows that an unpack to `Dst` may still be writing (until the thread that issued the unpack has waited for unpacker 0). What such an `SFPLOAD` loads is then `UnpredictableValue`. The paragraph below on `MOD0_FMT_LO16_ONLY` and `MOD0_FMT_HI16_ONLY` also describes Quasar; the rest of this section describes Wormhole and Blackhole.

At least three unrelated Tensix instructions need to execute after a Matrix Unit (FPU) instruction which writes (or accumulates) to `Dst` and an `SFPLOAD` instruction which wants to read that same region of `Dst`. If software lacks useful instructions to fill the gap, any kind of Tensix NOP instruction can be used for this purpose. Software can also use [`STALLWAIT`](STALLWAIT.md) (with block bit B8 and condition code C7, or C4 on Blackhole), though the recommendation (in this context) is to insert three unrelated Tensix instructions rather than using `STALLWAIT`.

On Wormhole, three instructions are not always enough: if the Matrix Unit (FPU) is still working on earlier instructions from the thread when the thread issues the instruction which writes to `Dst` (any of them: [`MOVA2D`](MOVA2D.md) and [`MOVB2D`](MOVB2D.md) as well as arithmetic such as [`MVMUL`](MVMUL.md) or [`ELWMUL`](ELWMUL.md)), that instruction starts later than the thread issues it, and an `SFPLOAD` of its rows can read their old contents even with four or more unrelated Tensix instructions between the two (e.g. `MVMUL`, `MOVA2D`, four `NOP`s, then `SFPLOAD`; three `MOVB2D`s, `MVMUL`, four `NOP`s, then `SFPLOAD`; three `MVMUL`s to the same rows, six `NOP`s, then `SFPLOAD`). What such an `SFPLOAD` loads is then `UnpredictableValue`. As how much later depends on what the Matrix Unit (FPU) is doing, counting instructions (or `NOP`s) is not a reliable way to avoid this; one reliable way is to use [`STALLWAIT`](STALLWAIT.md) (with block bit B8 and condition code C7) between the instruction which writes to `Dst` and the `SFPLOAD`. Condition code C7 only considers the current thread's instructions, so if that instruction was issued by another thread, that thread needs to wait for it (e.g. `STALLWAIT` with condition code C7) before telling this thread (e.g. via a semaphore) that the rows are ready. The same applies to `SFPLOAD` instructions scheduled via [`SFPLOADMACRO`](SFPLOADMACRO.md).

`MOD0_FMT_LO16_ONLY` and `MOD0_FMT_HI16_ONLY` read `LReg[VD]` to keep the half of it that they do not write. They are therefore subject to the scheduling rule of [`SFPMAD`](SFPMAD.md) and the other instructions whose pages say that the Vector Unit (SFPU) must not execute an instruction which reads from their result on the next cycle: if such an instruction writes `LReg[VD]` and an `SFPLOAD` with `MOD0_FMT_LO16_ONLY` or `MOD0_FMT_HI16_ONLY` executes on the next cycle, the half of `LReg[VD]` that should be kept is instead an `UnpredictableValue()`. An [`SFPNOP`](SFPNOP.md) instruction can be inserted between the two to avoid this.

On Wormhole, an `SFPLOAD` that reads `Dst` while a packer is still reading the same half of `Dst` (e.g. an `SFPLOAD` shortly after a [`PACR`](PACR.md) of other rows in that half) can load the row the packer is reading instead of its own; see [`Dst`](Dst.md#instruction-scheduling). Software should wait for the packers first, or keep the two in different halves of `Dst`.
