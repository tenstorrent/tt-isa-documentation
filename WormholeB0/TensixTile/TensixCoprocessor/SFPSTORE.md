# `SFPSTORE` (Move from `LReg` to `Dst`)

**Summary:** Move (up to) 32 datums from an `LReg` to the even or odd columns of four consecutive rows of [`Dst`](../../../TensixTile/TensixCoprocessor/Dst.md). To bridge the gap between [`LReg` data types](../../../TensixTile/TensixCoprocessor/LReg.md#data-types) and [`Dst` data types](../../../TensixTile/TensixCoprocessor/Dst.md#data-types), some data type conversions are supported as part of the instruction, though software might still want a preceding [`SFPSTOCHRND`](../../../TensixTile/TensixCoprocessor/SFPSTOCHRND.md) or [`SFPCAST`](SFPCAST.md) instruction to achieve a richer set of conversions.

> [!TIP]
> Compared to Wormhole, some modes of `SFPSTORE` have changes in Blackhole:
> * `MOD0_FMT_INT32_ALL`: Overhauled addressing mode.
> * `MOD0_FMT_INT8_COMP`: Deprecated, and no longer performs a data type conversion.
> * `MOD0_FMT_INT32_SM`: Deprecated, and no longer performs a data type conversion.
>
> There is also a minor change to the encoding of `AddrMod`, though this is invisible to the programmer if using the `TT_SFPSTORE` macro (or one of its siblings).

**Backend execution unit:** [Vector Unit (SFPU)](../../../TensixTile/TensixCoprocessor/VectorUnit.md)

## Syntax

```c
TT_SFPSTORE(/* u4 */ VD, /* u4 */ Mod0, /* u2 */ AddrMod, /* u10 */ Imm10)
```

## Encoding

![](../../../Diagrams/Out/Bits32_SFPSTORE.svg)

On Blackhole, `AddrMod` is a `u3` rather than a `u2`, giving this encoding:

![](../../../Diagrams/Out/Bits32_SFPSTORE_BH.svg)

## Data type conversions

One of the following data type conversions is specified using the `Mod0` field:

|`SFPSTORE` Mode|Expected [`LReg` data type](../../../TensixTile/TensixCoprocessor/LReg.md#data-types)|→|Resultant [`Dst` data type](../../../TensixTile/TensixCoprocessor/Dst.md#data-types)|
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

(*) This mode is deprecated. It is included in the table because it was useful in Wormhole, but Blackhole no longer performs conversions from two's complement integers to sign-magnitude as part of `SFPSTORE`. Software is encouraged to use [`SFPCAST`](../../../BlackholeA0/TensixTile/TensixCoprocessor/SFPCAST_IntInt.md) instead.

(†) As part of the conversion to FP32 / FP16 / BF16, denormals will be flushed to zero. Additionally, when converting to FP16 / BF16, mantissa will be truncated towards zero. If converting to FP16, magnitudes below 2<sup>-14</sup> are flushed to zero too, and magnitudes of 2<sup>17</sup> or more, infinities and NaNs all saturate to exponent 31 with an all-ones mantissa (see `ToFP16` below), which `Dst` treats as a large finite value rather than as an infinity or NaN, so software is advised to avoid NaN inputs for this conversion. If converting to BF16, the mantissa truncation can turn _some_ NaN values into infinity; on Wormhole, software is again advised to avoid NaN inputs for this conversion, while on Blackhole canonical NaNs produced by arithmetic instructions do not suffer any truncation.

(‡) This mode also changes the addressing scheme slightly, and causes `LaneEnabled` to be ignored; see the functional model for details.

The `MOD0_FMT_SRCB` mode resolves to one of `MOD0_FMT_FP16` or `MOD0_FMT_BF16` or `MOD0_FMT_FP32`; see the functional model for details. Use `MOD0_FMT_INT32` instead of `MOD0_FMT_SRCB` for INT32 data to avoid the denormal-to-zero flush performed by `MOD0_FMT_FP32`.

## Cross-lane data movement pattern

Assuming all 32 lanes active:

![](../../../Diagrams/Out/CrossLane_SFPSTORE.svg)

Note that this pattern is the exact inverse of [`SFPLOAD`](SFPLOAD.md).

## Functional model

```c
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
  if (LaneConfig[Lane].BLOCK_DEST_WR_FROM_SFPU) continue;
  if (VD < 12 || LaneConfig[Lane].DISABLE_BACKDOOR_LOAD) {
    if (LaneEnabled[Lane] || Mod0 == MOD0_FMT_INT32_ALL) {
      uint32_t Datum = LReg[VD][Lane].u32;
      uint10_t Row = (Addr & ~3) + (Lane / 8);
      uint4_t Column = (Lane & 7) * 2;
      if ((Addr & 2) || LaneConfig[Lane & 7].DEST_WR_COL_EXCHANGE) {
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
  if (TTArchitecture == Blackhole) {
    DstRowValid[Is32b ? Adj32NoSwizzle(Row) : Adj16(Row)] = true; // See Dst.md in the Blackhole tree
  } else {
    DstRowValid[Is32b ? Adj32(Row) : Row] = true;
  }
}

// Advance Dst / SrcA / SrcB RWCs (but _not_ Fidelity RWC).
ApplyPartialAddrMod(AddrMod);
```

The rows are marked as defined even when no lane is enabled, and when the instruction is written to `InstructionTemplate` (`VD ≥ 12`) instead of writing `Dst`. The cells it doesn't write keep their previous contents, so a row that [`ZEROACC`](../../../TensixTile/TensixCoprocessor/ZEROACC.md) marked undefined then reads as whatever it held before the `ZEROACC`, not as zero. Software storing under lane flags to rows that may be undefined should store to every column of the group's rows, or write them first.

See [RWCs](../../../TensixTile/TensixCoprocessor/RWCs.md) for the definition of `ApplyPartialAddrMod`.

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
#define MOD0_FMT_INT32_SM  12
#define MOD0_FMT_INT8_COMP 13
#define MOD0_FMT_LO16_ONLY 14
#define MOD0_FMT_HI16_ONLY 15

uint16_t ToFP16(uint32_t x) {
  uint32_t Sign = x >> 31;
  int32_t Exp = (int32_t)((x >> 23) & 0xff) - 112;
  uint32_t Man = x & 0x7fffff;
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
  return (Sign << 15) | ((uint32_t)Exp << 10) | Man;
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
  uint16_t Man = x & 0x3ff;
  return Sign | Exp | Man;
}
```

## Instruction scheduling

On Wormhole, if an `SFPSTORE` writes to `Dst` in the same cycle as a Matrix Unit (FPU) instruction writes to the same half of `Dst`, the behaviour is `UndefinedBehavior`. The halves are rows 0 through 511 and rows 512 through 1023 when `Dst` holds 16-bit data, or rows 0 through 255 and rows 256 through 511 when it holds 32-bit data. In practice, the Matrix Unit (FPU) instruction's write is lost (all of it, if every lane of the `SFPSTORE` is enabled), whichever rows of that half the two instructions target, and the `SFPSTORE`'s write happens. Within a single thread, this happens when the `SFPSTORE` starts exactly three cycles after the Matrix Unit (FPU) starts an [`MVMUL`](../../../TensixTile/TensixCoprocessor/MVMUL.md), [`DOTPV`](../../../TensixTile/TensixCoprocessor/DOTPV.md), [`ELWADD`](../../../TensixTile/TensixCoprocessor/ELWADD.md), [`ELWSUB`](../../../TensixTile/TensixCoprocessor/ELWSUB.md), [`ELWMUL`](../../../TensixTile/TensixCoprocessor/ELWMUL.md), [`GAPOOL`](../../../TensixTile/TensixCoprocessor/GAPOOL.md) or [`GMPOOL`](../../../TensixTile/TensixCoprocessor/GMPOOL.md) (e.g. that instruction, two `NOP`s, then `SFPSTORE`). As the Matrix Unit (FPU) can start an instruction later than the thread issues it, counting instructions (or `NOP`s) between the two is not a reliable way to avoid this; one reliable way is to use [`STALLWAIT`](../../../TensixTile/TensixCoprocessor/STALLWAIT.md) (with block bit B8 and condition code C7) prior to `SFPSTORE`. Condition code C7 only considers the current thread's instructions, so if another thread is using the Matrix Unit (FPU), including for `MOVA2D` or `MOVB2D`, software needs to ensure some other way that the two do not write to the same half of `Dst` at the same time, for example by having them work on different halves. The same applies to `SFPSTORE` instructions scheduled via [`SFPLOADMACRO`](SFPLOADMACRO.md).

Nothing makes an `SFPSTORE` wait for an earlier [`UNPACR`](../../../TensixTile/TensixCoprocessor/UNPACR.md) to `Dst` either, from the same thread or another, and the unpack writes its rows one at a time for as long as its L1 reads take. So the unpack can write a row after an `SFPSTORE` issued later has written it: the cells such an `SFPSTORE` writes in rows the unpack writes are `UnpredictableValue`. On Wormhole an unpack's write also meets an `SFPSTORE` into its half as a Matrix Unit (FPU) instruction's does: if the two write that half in the same cycle, the unpack's write is lost, whichever rows of that half the two target, so after an `SFPSTORE` into a half while the unpack is still writing it, every cell of the rows the unpack writes in that half is `UnpredictableValue`. For example, on Wormhole an `UNPACR` of 1024 FP32 datums to 32-bit `Dst`, then an `SFPSTORE` into its last four rows with up to four `NOP`s between them (up to 16 when both are issued from the replay buffer), leaves the unpack's datums there rather than the `SFPSTORE`'s, and an `SFPSTORE` into other rows of that half can leave one of the unpack's rows holding its old contents. The same applies to `SFPSTORE` instructions scheduled via [`SFPLOADMACRO`](SFPLOADMACRO.md). Wait for the unpacker first with [`STALLWAIT`](../../../TensixTile/TensixCoprocessor/STALLWAIT.md) condition C1 and block bit B8, or, if the rows are handed to another thread, with block bit B1 before the `SEMPOST`.
