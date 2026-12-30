# `ZEROACC` (Mark some rows of `Dst` as undefined)

**Summary:** Mark either 1, 16, 256, 512, or 1024 rows of `Dst` as undefined. Subsequent operations which read from `Dst` then interpret undefined:
* Packers reading from `Dst` read undefined rows as zero.
* Matrix Unit (FPU) instructions read undefined rows as the identity element for the instruction being executed, which is negative infinity for `GMPOOL` / `MPOOL3S1` / `MPOOL3S2`, and is zero for all other instructions. In any event, the write performed by these instructions will then cause the row contents to become well defined, with the sole exception of [`MVMUL`](MVMUL.md) with `BroadcastSrcBRow` set, which updates the valid bits of a set of rows that is neither a subset nor a superset of the rows that it writes.
  Setting `ALU_ACC_CTRL_Zero_Flag_disabled_dst` is `NonContractualBehavior`. If `ALU_ACC_CTRL_Zero_Flag_disabled_dst` is set, they (`MOVD2A` and `MOVD2B` included) instead read undefined rows as whatever they contain, on Wormhole as on Blackhole. The value of `ALU_ACC_CTRL_Zero_Flag_disabled_dst` an instruction uses is the one the previous instruction down the Matrix Unit's pipeline used (`MOVA2D`, `MOVB2D`, `MOVD2A`, `MOVD2B`, `MOVB2A` and the arithmetic instructions; not `ZEROACC`, `CLEARDVALID`, `SETRWC` or `INCRWC`), so the first such instruction after a change still reads undefined rows the old way. Relying on that delay is `NonContractualBehavior`: after changing `ALU_ACC_CTRL_Zero_Flag_disabled_dst`, software should not read an undefined row with the next such instruction.
* On Wormhole and Blackhole, the Vector Unit (SFPU) exhibits `UndefinedBehavior` when reading (i.e. `SFPLOAD` / `SFPLOADMACRO`) an undefined row. On Quasar, it reads an undefined row's stored bits. An `SFPSTORE` writes only some columns of a row (eight of its sixteen), but marks all four rows of its group as defined, so after an `SFPSTORE` to an undefined row, the columns it didn't write read as their old contents, not as zero; the same goes for rows of the group that it writes no column of (see [`SFPSTORE`](SFPSTORE.md)). Software that wants zeros in those columns should write them.
* An unpack to `Dst` that writes _some_ columns of an undefined row but leaves other columns unwritten marks the row as defined, so the columns it didn't write read as their old contents, not as zero. This is `NonContractualBehavior`: software that wants zeros in those columns should write them.
* If a Vector Unit or unpacker write to `Dst` executes in the same cycle, rows in the same 256-row group as the written rows, and congruent to them modulo 8, are not marked undefined (the write's update of `DstRowValid` takes effect instead). On Blackhole it is the other way around: the `ZEROACC` takes full effect and the write's update of `DstRowValid` is lost (see [`Dst`](Dst.md)). On Quasar, too, the `ZEROACC` takes full effect, and the write's update of `DstRowValid` is lost in every row it writes in a group of 256 entries that the `ZEROACC` updates, whatever rows the two name, and an `SFPSTORE` or a RISCV T store is affected as well (see [`Dst`](Dst.md), which also gives the waits that keep them apart). Whether the two meet in one cycle depends on timing, so on every chip `DstRowValid` of those rows is `UnpredictableValue`.
* On Wormhole, a `ZEROACC` of a single row, issued while Matrix Unit (FPU) instructions of the thread other than `MOVA2D`, `MOVB2D` and `ZEROACC` may still be in progress, can take effect after an `SFPSTORE` that the thread issues just after it, so a row which the `SFPSTORE` marks as defined can end up undefined (e.g. two `MVMUL`s, a `ZEROACC` of row 40, then an `SFPSTORE` of rows 40 through 43 with nothing between). `DstRowValid` of the rows that both instructions update is then `UnpredictableValue`, unless at least three unrelated Tensix instructions, or a [`STALLWAIT`](STALLWAIT.md) with block bit B8 and condition code C7, come between the `ZEROACC` and the `SFPSTORE`; an `SFPSTORE` from another thread needs that `STALLWAIT` before the hand-over: [`SFPSTOREAfterDstWrite`](SFPSTORE.md#instruction-scheduling). On Blackhole, a `ZEROACC` issued right behind an `SFPSTORE` that [`SFPMAD`](SFPMAD.md)'s stall holds back can execute in the same cycle as the store's write, whatever rows the two name, leaving `DstRowValid` of the rows the `SFPSTORE` marks as `UnpredictableValue` ([`BlackholeDstRace`](Dst.md#blackhole)).

**Backend execution unit:** [Matrix Unit (FPU)](MatrixUnit.md)

The notes above on how each unit reads undefined rows describe Wormhole and Blackhole (for Quasar's Matrix Unit, see [`Dst`](Dst.md)). On Quasar, `ZEROACC` can also mark rows as defined (`Revert`), and its rows are in the Matrix Unit's `Dst` bank.

## Syntax

```c
TT_ZEROACC(((/* bool */ UseDst32b) << 2) +
             /* u2 */ Mode,
             /* u2 */ AddrMod,
             /* u10 */ Imm10)
```

There is no syntax to specify `/* bool */ Revert`; if a non-zero value is desired for this field, the raw encoding must be used.

On Blackhole, the syntax is instead:

```c
TT_ZEROACC(/* u3 */ Mode,
           /* bool */ UseDst32b,
           /* bool */ Revert,
           /* u3 */ AddrMod,
           /* u10 */ Imm10)
```

On Quasar, the syntax is instead:

```c
TT_ZEROACC(/* u3 */ Mode,
           /* bool */ UseDst32b,
           /* bool */ Revert,
           /* u3 */ AddrMod,
           /* u14 */ Imm14)
```

## Encoding

![](../../Diagrams/Out/Bits32_ZEROACC.svg)

On Blackhole, `AddrMod` is a `u3` rather than a `u2`, `UseDst32b` is no longer part of `Mode`, and `Mode` is a `u3`, giving this encoding:

![](../../Diagrams/Out/Bits32_ZEROACC_BH.svg)

On Quasar, `Imm14` is bits 13 through 0, `AddrMod` bits 16 through 14, `Revert` bit 17, `UseDst32b` bit 18 and `Mode` bits 21 through 19.

## Functional model

On Blackhole, `Revert` with the 16-row mode and `UseDst32b` set (and `DEST_ACCESS_CFG_zeroacc_absolute_tile_mode` clear) marks the face's rows as defined instead of undefined. Software can use it after an unpack of 32-bit data to `Dst`, to set valid bits that the unpack's own update may have lost to a `ZEROACC` in the same cycle (see [`Dst`](Dst.md)). Every other use of `Revert` on Blackhole is `NonContractualBehavior`.

On Blackhole, the 16-row mode's `Imm10` is relative to the half of `Dst` that the instruction addresses, unless `DEST_ACCESS_CFG_zeroacc_absolute_tile_mode` is set. Hardware picks the half using the row that the one-row mode would clear, i.e. `Imm10` plus `DEST_TARGET_REG_CFG_MATH_Offset` plus the `Dst` RWC plus `DEST_REGW_BASE_Base`, with `Imm10` added in as a row number even though this mode treats it as a face number; the upper half is rows 512 and up, or rows 256 and up with `UseDst32b`. Software double-buffering `Dst` normally keeps the base of the current half in `DEST_TARGET_REG_CFG_MATH_Offset`, so `Imm10` should then be the face number within that half. Note that the sum can reach the upper half even when `DEST_TARGET_REG_CFG_MATH_Offset` is in the lower half (e.g. `DEST_TARGET_REG_CFG_MATH_Offset == 496` and `Imm10 == 20`), and that an `Imm10` which already includes the half (e.g. 32 or more for the upper half of a 16-bit `Dst`) is out of bounds once the half is added again. On Wormhole, `Imm10` is always absolute.

```c
if (TTArchitecture == Quasar) {
  // Quasar has a single configuration state.
  auto& ConfigState = Config[0];
  if (Mode >= 4) {
    UndefinedBehavior();
  }
  // Revert marks the rows as defined instead of undefined.
  bool Valid = Revert;
  if (ThreadConfig[CurrentThread].DEST_TARGET_REG_CFG_MATH_Offset >= 1024) {
    NonContractualBehavior(); // Past the end of Dst: the offset wraps
  }
  // The row the instruction addresses, in the Matrix Unit's Dst bank.
  uint10_t Row = (Imm14 & 0x3ff) + ThreadConfig[CurrentThread].DEST_TARGET_REG_CFG_MATH_Offset;
  Row += RWCs[CurrentThread].Dst + ConfigState.DEST_REGW_BASE_Base;
  Row ^= UseDst32b ? (DstClients[1].Bank << 8) : (DstClients[1].Bank << 9);
  if (Mode == ZEROACC_MODE_ONE_ROW) {
    if (Imm14.Bits[13:10] != 0) {
      UnsupportedFunctionality(); // Bits this mode does not read
    }
    if (UseDst32b && Row >= 512) {
      UndefinedBehavior(); // Not a Dst32b row
    }
    DstRowValid[UseDst32b ? Adj32(Row) : Row] = Valid;
  } else if (Mode == ZEROACC_MODE_16_ROWS) {
    if (Imm14.Bits[13:6] != 0) {
      UnsupportedFunctionality(); // Bits this mode does not read
    }
    // Face Imm14 of the 16-bit rows, relative to the half of Dst that Row is in (rows 512 and up, or
    // 256 and up with UseDst32b) unless DEST_ACCESS_CFG_zeroacc_absolute_tile_mode is set.
    bool Upper = UseDst32b ? Row >= 256 : Row >= 512;
    uint6_t Face = Imm14 + ((Upper && !ConfigState.DEST_ACCESS_CFG_zeroacc_absolute_tile_mode) ? 32 : 0);
    for (unsigned i = 0; i < 16; ++i) { DstRowValid[Face * 16 + i] = Valid; }
  } else if (Mode == ZEROACC_MODE_HALF_OF_DST) {
    if (Imm14.Bits[13:1] != 0) {
      UnsupportedFunctionality(); // Bits this mode does not read
    }
    for (unsigned i = 0; i < 512; ++i) { DstRowValid[(Imm14 & 1) * 512 + i] = Valid; }
  } else {
    if (Imm14) {
      UnsupportedFunctionality(); // Bits this mode does not read
    }
    for (unsigned i = 0; i < 1024; ++i) { DstRowValid[i] = Valid; }
  }
  if (Mode == ZEROACC_MODE_ONE_ROW || Mode == ZEROACC_MODE_16_ROWS) {
    ApplyAddrMod(AddrMod);
  }
  return;
}
if (TTArchitecture == Blackhole && Mode >= 4) {
  UndefinedBehavior();
}
// Revert marks the rows as defined instead of undefined, so they again read as what they hold
// (UnpredictableValue if never written since reset). Revert has no other effect.
bool Valid = Revert;
if (Revert) {
  if (TTArchitecture == Blackhole && Mode == ZEROACC_MODE_16_ROWS && UseDst32b && !Config.DEST_ACCESS_CFG_zeroacc_absolute_tile_mode) {
    // Software's use of Revert (see above).
  } else if (TTArchitecture == Blackhole) {
    NonContractualBehavior(); // Current silicon behavior as modeled (not architecturally guaranteed)
  } else {
    UndefinedBehavior();
  }
}
uint1_t StateID = ThreadConfig[CurrentThread].CFG_STATE_ID_StateID;
auto& ConfigState = Config[StateID];
uint10_t Row = Imm10;
Row += ThreadConfig[CurrentThread].DEST_TARGET_REG_CFG_MATH_Offset;
Row += RWCs[CurrentThread].Dst + ConfigState.DEST_REGW_BASE_Base;
if (Mode == ZEROACC_MODE_ONE_ROW) {
  if (TTArchitecture == Blackhole) {
    // Blackhole consults UseDst32b rather than the accumulation data format
    if (UseDst32b) {
      DstRowValid[Adj32NoSwizzle(Row)] = Valid;
    } else {
      DstRowValid[Adj16(Row)] = Valid;
    }
  } else {
    // Wormhole: the accumulation data format picks the row, as for a write
    bool Is32b = ConfigState.ALU_ACC_CTRL_Fp32_enabled || ConfigState.ALU_ACC_CTRL_INT8_math_enabled;
    if (ThreadConfig[CurrentThread].FP16A_FORCE_Enable) {
      NonContractualBehavior(); // No known usage
      // The row is picked as if neither Fp32_enabled nor INT8_math_enabled were set.
      Is32b = false;
    }
    uint10_t WriteRow = Is32b ? Adj32(Row) : Row;
    DstRowValid[WriteRow] = Valid;
    uint10_t OtherRow = UseDst32b ? Adj32(Row) : Row;
    if (((WriteRow ^ OtherRow) & 0x300) != 0) {
      // Wormhole erratum: when the row as UseDst32b places it is in a different quarter of Dst (256
      // rows each), it is marked as undefined too. E.g. with ALU_ACC_CTRL_Fp32_enabled and UseDst32b
      // clear, Row == 132 also clears the valid bit of row 132, i.e. of Dst32b[68] (as
      // Adj32(68) == 132); with UseDst32b set and both enables clear, Row == 132 also clears the
      // valid bit of row Adj32(132) == 260. Rows below 128 are unaffected.
      DstRowValid[OtherRow] = Valid;
    }
  }
} else {
  if (Mode == ZEROACC_MODE_16_ROWS && TTArchitecture == Blackhole) {
    uint32_t NumFaces = UseDst32b ? 32 : 64;
    uint32_t Face = Imm10;
    if (!Config.DEST_ACCESS_CFG_zeroacc_absolute_tile_mode && Row >= (UseDst32b ? 256 : 512)) {
      Face += NumFaces / 2; // Relative to the upper half
    }
    if (Face >= NumFaces) {
      NonContractualBehavior();
      Face %= NumFaces; // Current silicon wraps around (not architecturally guaranteed)
    }
    for (unsigned i = 0; i < 16; i++) {
      if (UseDst32b) {
        DstRowValid[Adj32NoSwizzle(Face * 16 + i)] = Valid;
      } else {
        DstRowValid[Adj16(Face * 16 + i)] = Valid;
      }
    }
  } else if (Mode == ZEROACC_MODE_16_ROWS) {
    if (Imm10 > 0xFF) {
      NonContractualBehavior();
      Imm10 &= 0xFF; // Current silicon only uses the low 8 bits (not architecturally guaranteed)
    }
    if (UseDst32b) {
      if (Imm10 < 32) {
        for (unsigned i = 0; i < 16; i++) { DstRowValid[Imm10 * 32 + (i & 8) * 2 + (i & 7)] = Valid; }
      } else {
        NonContractualBehavior();
        // Out of bounds values are a nop in current silicon (not architecturally guaranteed)
      }
    } else {
      if (Imm10 < 64) {
        for (unsigned i = 0; i < 16; i++) { DstRowValid[Imm10 * 16 + i] = Valid; }
      } else {
        NonContractualBehavior();
        // Out of bounds values are a nop in current silicon (not architecturally guaranteed)
      }
    }
  } else if (Mode == ZEROACC_MODE_HALF_OF_DST) {
    if (Imm10.Bit[0]) {
      for (unsigned i = 512; i < 1024; i++) { DstRowValid[i] = Valid; }
    } else {
      for (unsigned i = 0; i < 512; i++) { DstRowValid[i] = Valid; }
    }
  } else /* Mode == ZEROACC_MODE_ALL_OF_DST */ {
    for (unsigned i = 0; i < 1024; i++) { DstRowValid[i] = Valid; }
  }
}

if (Mode == ZEROACC_MODE_ONE_ROW || Mode == ZEROACC_MODE_16_ROWS) {
  ApplyAddrMod(AddrMod);
}
```

Supporting definitions:
```c
#define ZEROACC_MODE_ONE_ROW     0
#define ZEROACC_MODE_16_ROWS     1
#define ZEROACC_MODE_HALF_OF_DST 2
#define ZEROACC_MODE_ALL_OF_DST  3
```

`Adj16` and `Adj32NoSwizzle` are as described in [`Dst`](Dst.md): `Adj32NoSwizzle` is `Adj32` with its `DEST_ACCESS_CFG_swizzle_32b` step left out.
