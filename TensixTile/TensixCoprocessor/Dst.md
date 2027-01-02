# `Dst`

The `Dst` register can be viewed as either having 1024 rows and 16 columns of 16-bit data, or 512 rows and 16 columns of 32-bit data. Instruction descriptions use `Dst16b` for the former, and `Dst32b` for the latter. In either case, the underlying storage is the same:

```c
uint16_t DstBits[1024][16] = UnpredictableValue(); // no power-on reset value
```

In addition, each of the 1024 rows has 1 valid bit associated with it:

```c
bool DstRowValid[1024] = {true, ..., true};
```

On Quasar, `Dst` is also two banks, 16-bit rows 0 through 511 (`Dst32b` rows 0 through 255) and 512 through 1023. Each keeps a record of the format of its last write and four data-valid bits, and each of the four units that access `Dst` (its clients) has a bank pointer:

```c
struct {
  if (TTArchitecture == Quasar) {
    uint8_t FormatRecord;
    uint4_t DataValid = 0;
  }
} DstBanks[2];

struct {
  if (TTArchitecture == Quasar) {
    uint1_t Bank = 0;
  }
} DstClients[4]; // 0: unpacks to Dst, 1: Matrix Unit (FPU), 2: Vector Unit (SFPU), 3: packers
```

The record is the 8-bit format code of the bank's last write by an unpack, a Matrix Unit (FPU) instruction or a Vector Unit (SFPU) store; each one's functional model says which code it writes: `QuasarUnpackRecord` for the [unpacks](Unpackers/README.md#functional-model-of-an-unpack-on-quasar), the Quasar models of [`MVMUL`](MVMUL.md#quasar) (and so `GAPOOL`), [`ELWADD`](ELWADD.md#quasar) (and so `ELWSUB` and `ELWMUL`), [`GMPOOL`](GMPOOL.md#quasar), [`MOVA2D`](MOVA2D.md) and [`MOVB2D`](MOVB2D.md), and [`SFPSTORE`](SFPSTORE.md#quasar). The moves out of `Dst` read it ([`MOVD2B`](MOVD2B.md)).

A client's `Dst` row addresses select a bank by its `Bank`, XORed into the row (bit 9, or bit 8 for a 32-bit access). Each client has a control register, `UNPACK_TO_DEST_DVALID_CTRL`, `MATH_DEST_DVALID_CTRL`, `SFPU_DEST_DVALID_CTRL` and `PACK_DEST_DVALID_CTRL` for clients 0 through 3, with fields `wait_mask`, `wait_polarity`, `toggle_mask` and `disable_auto_bank_id_toggle`. A client's access to rows in bank `b` first waits:

```c
void DstWait(uint1_t b, uint4_t WaitMask, uint4_t WaitPolarity) {
  // Quasar only. WaitMask and WaitPolarity are the client's wait_mask and wait_polarity.
  if (TTArchitecture == Quasar) {
    while ((DstBanks[b].DataValid & WaitMask) != (WaitPolarity & WaitMask)) {
      wait;
    }
  }
}
```

A "last" of client `c` on bank `b` (an access so marked, [`CLEARDVALID`](CLEARDVALID.md)'s `DestPulseLast`, or [`SFPNOP`](SFPNOP.md)'s `DestDone`) does:

```c
void DstLast(uint2_t c, uint1_t b, uint4_t ToggleMask, bool NoAutoToggle) {
  // Quasar only. ToggleMask and NoAutoToggle are client c's toggle_mask and disable_auto_bank_id_toggle.
  if (TTArchitecture == Quasar) {
    DstBanks[b].DataValid ^= ToggleMask;
    if (!NoAutoToggle && ToggleMask != 0) {
      DstClients[c].Bank ^= 1;
    }
  }
}
```

The power-on reset state can thus result in reads of `UnpredictableValue()`. Software should scrub `Dst` at initialization: preferably with an `SFPSTORE` of all 1024 rows to a known value, minimally with a [`ZEROACC`](ZEROACC.md) of all rows to clear `DstRowValid` to `false`.

Most of the time, `Dst16b[Row][Col]` is simple syntactic sugar for `DstBits[Adj16(Row)][Col]`.

The same region of memory can instead be viewed as a 512x16 matrix of 32-bit data; reads from `Dst32b[Row][Col]` give `(DstBits[Adj32(Row)][Col] << 16) | DstBits[Adj32Low(Row)][Col]`, and writes to `Dst32b[Row][Col]` perform the inverse unpacking and write to `DstBits[Adj32(Row)][Col]` and `DstBits[Adj32Low(Row)][Col]`. Software should use only `Dst16b` or only `Dst32b` at a time; mixing them is _possible_, but tends to require great care. With `Dst32b`, `Row` remains a 10-bit index, though `Adj32(Row)` can only yield 512 distinct values.

With bit 11 of `RISCV_DEBUG_REG_DBG_FEATURE_DISABLE` set, `Dst16b[Row][Col]` stops being syntactic sugar for `DstBits[Adj16(Row)][Col]`: reads from `Dst16b[Row][Col]` give the high 16 bits of `Dst32b[Row][Col]`, and writes to `Dst16b[Row][Col]` write the high 16 bits of `Dst32b[Row][Col]` and an `UnpredictableValue()` to the low 16 bits. This bit is `UnsupportedFunctionality` in software: the `UnpredictableValue` semantics can lead to difficult-to-diagnose issues.

The `Adj16` and `Adj32` functions are:
```c
uint10_t Adj16(uint10_t r) {
  if (TTArchitecture == Blackhole && Config.DEST_ACCESS_CFG_remap_addrs) {
    r = (r & 0x3c7) ^ ((r & 0x030) >> 1) ^ ((r & 0x008) << 2);
  }
  return r;
}

uint10_t Adj32(uint10_t r) {
  if (TTArchitecture == Quasar) {
    return ((r & 0x100) << 1) | (r & 0xff);
  }
  r = Adj16(r);
  if (TTArchitecture == Blackhole && Config.DEST_ACCESS_CFG_swizzle_32b) {
    r = (r & 0x3f3) ^ ((r & 0x018) >> 1) ^ ((r & 0x004) << 1);
  }
  return ((r & 0x1f8) << 1) | (r & 0x207);
}

uint10_t Adj32Low(uint10_t r) {
  return Adj32(r) + (TTArchitecture == Quasar ? 256 : 8);
}
```

On Wormhole and Quasar, `Adj16` is the identity. On Quasar, a 32-bit row's high half is 16-bit row `Adj32(Row)` and its low half the 16-bit row 256 rows on, so `Dst32b` rows 0 through 255 use 16-bit rows 0 through 511 and rows 256 through 511 use rows 512 through 1023. A `Dst32b` row of 512 or more, which `Adj32` folds onto row `Row % 512`, is `UndefinedBehavior` in every instruction that forms one: the hardware performs such a read, from the folded row, and reports no error for such a write, which either lands on the folded row or is lost, depending on its row and on other writes to `Dst` in the same cycle. On Blackhole, `Config` above is Tensix backend configuration. `Config.DEST_ACCESS_CFG_remap_addrs` and `Config.DEST_ACCESS_CFG_swizzle_32b` also affect how packers address `Dst`: a packer reads `Dst16b` and `Dst32b` rows through these functions too, `remap_addrs` sets the row spacing of [`PACR`](PACR.md#blackhole)'s strided reads, and a strided 32-bit read needs `swizzle_32b`. `Config.DEST_ACCESS_CFG_zeroacc_absolute_tile_mode` affects only [`ZEROACC`](ZEROACC.md).

With (on Blackhole) `DEST_ACCESS_CFG_remap_addrs` and `DEST_ACCESS_CFG_swizzle_32b` clear, the high and low halves of the `Dst32b` rows sit in `DstBits` as follows:

![](../../Diagrams/Out/Dst_Rows.svg)

Each of the valid bits is indexed by physical row, as the row would be placed without (on Blackhole) `DEST_ACCESS_CFG_swizzle_32b`: an access to `Dst32b[Row]` consults `DstRowValid[Adj32NoSwizzle(Row)]` (and does not consult `Adj32NoSwizzle(Row) + 8`), whereas an access to `Dst16b[Row]` consults `DstRowValid[Adj16(Row)]`. `Adj32NoSwizzle` is `Adj32` with its `swizzle_32b` step left out:
```c
uint10_t Adj32NoSwizzle(uint10_t r) {
  if (TTArchitecture == Quasar) {
    return Adj32(r);
  }
  r = Adj16(r);
  return ((r & 0x1f8) << 1) | (r & 0x207);
}
```
So on Blackhole, with `swizzle_32b` set, a `Dst32b` row's valid bit is not the valid bit of the 16-bit row that holds its high half; software that switches widths over data written with `swizzle_32b` set should not rely on rows that `ZEROACC` marked undefined in between.


On Quasar, the Matrix Unit (its moves out of `Dst` included) reads every datum of a row whose valid bit is `false` as zero, unless `ALU_ACC_CTRL_Zero_Flag_disabled_dst` is set, when it reads the row's bits.

Not every client consults them; [`ZEROACC`](ZEROACC.md) says how each reads an undefined row. In particular, `ZEROACC` doesn't give the Vector Unit (SFPU) zeros: [`SFPLOAD`](SFPLOAD.md) of an undefined row is `UndefinedBehavior` on Wormhole and Blackhole, and on Quasar loads the row's stored bits, so software that wants zeros in `Dst` for the Vector Unit to read must write them, e.g. with [`SFPSTORE`](SFPSTORE.md).

If writes to `Dst` from different clients (Matrix Unit, Vector Unit, unpacker, and on Blackhole RISCV T) execute in the same cycle and would set the valid bits of physical rows in the same 256-row group that are congruent modulo 8, only one valid bit is set: that of the row whose number is the bitwise OR of theirs, which can be none of them, so `DstRowValid` of those rows is `UnpredictableValue`. Software must not let such writes race with each other. On Blackhole, if a `ZEROACC` executes in the same cycle as a Vector Unit or unpacker write to `Dst`, the write's update of `DstRowValid` is lost, even if the `ZEROACC` targets other rows (e.g. the other half of a double-buffered `Dst`), so `DstRowValid` of the rows it writes is `UnpredictableValue`; software must not let an unpack race with another thread's `ZEROACC` either. An `SFPSTORE` from another thread meets a `ZEROACC` only if the `ZEROACC` waits at issue behind earlier Matrix Unit (FPU) work of its own thread other than `MOVA2D`, `MOVB2D` and `ZEROACC`: one that issues straight through, as a pack thread's release of its half of a double-buffered `Dst` does on every tile, doesn't execute in the cycle of another thread's `SFPSTORE`. In one thread, an `SFPSTORE` right behind a `ZEROACC` that waits at issue behind earlier Matrix Unit (FPU) work, a `ZEROACC` right behind an `SFPSTORE` that [`SFPMAD`'s stall](SFPMAD.md#instruction-scheduling) holds back, and a `ZEROACC` after an unpack to `Dst` that can still be writing meet that way (`BlackholeDstRace`, below, gives the cases).

On Quasar, the 1024 entries of `DstRowValid` are four groups of 256 (entries 0 through 255, 256 through 511, 512 through 767 and 768 through 1023), and in a cycle in which a `ZEROACC` updates any entry of a group, every other update of that group is lost, whatever rows the two name: a write to `Dst` by an unpack, an `SFPSTORE` or a RISCV T store in the same cycle as a `ZEROACC` leaves the valid bits of the rows it writes in that group as they were, though its data lands (Matrix Unit writes, which go through the Matrix Unit in order with the `ZEROACC`, are not affected). After a `ZEROACC` that marked those rows undefined, the Matrix Unit and the packers then read them as zero, while the Vector Unit reads the data written. A `Dst32b` row's entry is `DstRowValid[Adj32(Row)]`, so all of one bank's `Dst32b` rows are in one group: with 32-bit `Dst`, a `ZEROACC` anywhere in a bank meets every write to that bank. Whether the two execute in the same cycle depends on timing, so `DstRowValid` of each row such a write writes in a group the `ZEROACC` updates is `UnpredictableValue()`, unless the two are ordered. In one thread, a [`STALLWAIT`](STALLWAIT.md#quasar) between them orders them if its condition waits for the earlier one's unit (C1 after an unpack, which Unpacker 0 does, C18 after an `SFPSTORE`, C6 after the `ZEROACC`) and its block mask holds the later one (B3 for an unpack, B8 for an `SFPSTORE`, B6 for the `ZEROACC`). Between two threads, the first thread's `STALLWAIT` followed by a [`SEMPOST`](SEMPOST.md) (or a [`SEMGET`](SEMGET.md) releasing a `SEMWAIT` waiting at the semaphore's maximum) that the second thread waits for with [`SEMWAIT`](SEMWAIT.md) before the later one orders them; when the `ZEROACC` is the earlier one, the `SEMPOST` or `SEMGET` alone does, with no `STALLWAIT` before it. A RISCV T store to `Dst` must likewise not race with a `ZEROACC` of the same group.

## Data types

Each datum in `Dst16b` is up to 16 bits wide, holding one of:
* **BF16 (1 sign bit, 8 bit exponent, 7 bit mantissa)**. Unpackers can convert BFP8 / BFP4 / BFP2 to BF16, exactly for magnitudes of at least 2<sup>-126</sup>.
* **FP16 (1 sign bit, 5 bit exponent, 10 bit mantissa)**. Unpackers can convert FP8 (1 sign bit, 5 bit exponent, 2 bit mantissa) to FP16 exactly. They can also convert BFP8a / BFP4a / BFP2a to FP16, exactly for magnitudes of at least 2<sup>-14</sup>. On Blackhole, the FP8 datums whose bits other than the sign are all ones, the BFP8a / BFP4a / BFP2a negative zero, and BFP8a / BFP4a / BFP2a datums whose magnitude bits are all ones under a block exponent of 31 are exceptions; the exact conversions are in [`UNPACR`'s functional model](UNPACR_Regular.md#functional-model).
* **Integer "8" (1 sign bit, 10 bit magnitude)**. The range of this type is -1023 through +1023, albeit the majority of hardware conversions to/from this type involve a range of -127 through +127 or 0 through 255. Internally, this type is overlaid onto FP16, using a fixed raw exponent of 16 (or sometimes a raw exponent of 0 when the magnitude is zero).
* **Integer "16" (1 sign bit, 15 bit magnitude)**. This type is intended only for opaque data transfer of 16 bits; there are no computation instructions involving this type. If used for opaque data transfer, this type can be used to contain _any_ 16 bits, including unsigned 16-bit data.

Each datum in `Dst32b` is 32 bits wide, holding one of:
* **FP32 (1 sign bit, 8 bit exponent, 23 bit mantissa)**. TF32 data can also be stored in this form, though most computation instructions will operate on it with full FP32 precision for as long as it is in `Dst32b`.
* **Integer "32" (1 sign bit, 31 bit magnitude)**. This is a sign/magnitude format rather than a two's complement format, though the Vector Unit (SFPU) can convert between the two.

Note that the coprocessor does not entirely conform to IEEE 754 for FP32 / FP16 / BF16. See [floating-point bit patterns](FloatBitPatterns.md) for details.

## Data type bit layout

Most of the time, software does not need the exact bit layout of types in `Dst`. These layouts clarify what an implicit `bitcast` from one type to another does.

**BF16:**

![](../../Diagrams/Out/Bits32_Dst16_BF16.svg)

**FP16:**

![](../../Diagrams/Out/Bits32_Dst16_FP16.svg)

The representation of infinity differs from IEEE 754, and NaN is not supported; see [FP16 bit patterns](FloatBitPatterns.md#fp16) for details.

**Integer "8":**

![](../../Diagrams/Out/Bits32_Dst16_INT8.svg)

The low five bits usually contain the value `16`, but unpackers will instead set these bits to `0` when the magnitude is zero.

**Integer "16":**

![](../../Diagrams/Out/Bits32_Dst16_INT16.svg)

**FP32:**

![](../../Diagrams/Out/Bits32_Dst32_FP32.svg)

**Integer "32":**

![](../../Diagrams/Out/Bits32_Dst32_INT32.svg)

## Moving data around

Unpacker 0 can be used to move from L1 to Dst (`UNPACR`), and [packers](Packers/README.md) can be used to move from Dst back to L1 ([`PACR`](PACR.md)).

The Vector Unit (SFPU) can move from Dst to LReg (`SFPLOAD`) and from LReg to Dst (`SFPSTORE`).

The Matrix Unit (FPU) can move from Dst to SrcA (`MOVD2A`) and from Dst to SrcB (`MOVD2B`). The other direction usually involves computation instructions rather than movement instructions, but plain movement is possible via `MOVA2D` and `MOVB2D`.

## Instruction scheduling

`WormholeDstRace`, `BlackholeDstRace` and `QuasarDstRace`, below, say what happens when `Later`, an access to `Dst` by a Tensix instruction, follows `Earlier`, one issued before it by the same thread or another (both entries of the [instruction history](WaitGate.md#instruction-history), with `IssuedBefore(Earlier, Later)`). Every pair they don't name is ordered as issued, except where an instruction's own scheduling rules say otherwise.

```c
enum DstClient : uint3_t { MatrixUnit, ZeroAcc, VectorUnit, Unpacker, Packer };

enum DstRace : uint3_t {
  InOrder,               // As if Earlier finished before Later started
  LaterUnpredictable,    // What Later reads in the cells both access is UnpredictableValue, and so is what the
                         // cells Later writes there hold afterwards, whichever of the two writes lands last
  EarlierUnpredictable,  // What the PACR Earlier reads there, so its output, is UnpredictableValue
  RowValidUnpredictable, // DstRowValid of the rows whose DstRowValid the unpack, SFPSTORE or SFPLOADMACRO sets (on
                         // Quasar, in that group) is UnpredictableValue
  HalfUnpredictable,     // In their half, every cell either writes, and what Later reads, is UnpredictableValue
  RaceUndefined,         // UndefinedBehavior
};

// Whether the two access a common Dst cell (or row valid bit), or the same half of Dst. Each compares the
// accesses the rule names: Earlier's writes or reads against Later's reads or writes, and a ZEROACC's row valid
// bits against those the other sets (an SFPSTORE sets all four rows of its group, however many lanes it enables).
// An SFPLOADMACRO reads where its load reads and writes where its scheduled store writes (on Quasar, at the
// store's own address, which an InstructionTemplate offset can move from the load's rows, and it sets the row
// valid bits of both groups of four rows).
bool SameCells(const IssuedInstruction& Earlier, const IssuedInstruction& Later);
bool SameHalf(const IssuedInstruction& Earlier, const IssuedInstruction& Later);
// Whether the two write entries of DstRowValid in one of its four groups of 256 (Quasar). An SFPLOADMACRO with a
// store writes those of its load's rows and of its store's, as it issues.
bool SameRowValidGroup(const IssuedInstruction& Earlier, const IssuedInstruction& Later);
```

### Wormhole

After issuing a Matrix Unit (FPU) arithmetic instruction (such as [`MVMUL`](MVMUL.md), [`GAPOOL`](GAPOOL.md), [`DOTPV`](DOTPV.md), [`GMPOOL`](GMPOOL.md), [`ELWMUL`](ELWMUL.md), [`ELWADD`](ELWADD.md) or [`ELWSUB`](ELWSUB.md)), then for the next five cycles, the aligned 8x16 block of `Dst` containing its write cannot be written by another such instruction, whether or not that one reads `Dst` (an `ELWADD` without `AddDst` waits too). If a thread presents such an instruction for that block, then hardware will automatically stall the thread for an appropriate number of cycles; moves such as [`MOVA2D`](MOVA2D.md) neither wait nor make others wait. In particular, software needs to be looping over at least six distinct 8x16 blocks of `Dst` to avoid being stalled. Additionally, if using multiple fidelity phases, with one loop over blocks of `Dst` and one loop over fidelity phases, then the fidelity loop should be the _outer_ loop to avoid being stalled.

[`PACR`](PACR.md) is interlocked at a coarser granularity, namely half of `Dst` (either rows 0 through 511 of `DstBits`, or rows 512 through 1023): a packer will not read from a half of `Dst` while a Matrix Unit (FPU) [`MVMUL`](MVMUL.md), [`DOTPV`](DOTPV.md), [`ELWADD`](ELWADD.md), [`ELWSUB`](ELWSUB.md), [`ELWMUL`](ELWMUL.md), [`GAPOOL`](GAPOOL.md) or [`GMPOOL`](GMPOOL.md) instruction, or a Vector Unit (SFPU) [`SFPLOAD`](SFPLOAD.md) or [`SFPSTORE`](SFPSTORE.md) instruction, is still in progress against that half of `Dst`. This wait lasts until the instruction in question has finished, rather than for a fixed number of cycles.

```c
// Whether, after the PACR Earlier, its thread waited as WaitedFor says on C3 + i for each packer i that Earlier uses.
bool WaitedForPackers(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  return All(IterSetBits(Earlier.Packers), i => WaitedFor(Earlier, 3 + i, Later));
}

DstRace WormholeDstRace(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  if (Earlier.Client == Unpacker && !WaitedFor(Earlier, 1, Later)) {
    if (Later.Client == MatrixUnit && Later.Writes) {
      return RaceUndefined; // The shared write path, whichever rows and halves the two write
    }
    if (Later.Reads && SameCells(Earlier, Later)) {
      return LaterUnpredictable; // However many instructions come between them
    }
  }
  if (Earlier.Client == MatrixUnit && Earlier.Writes && Later.Client == Unpacker && !WaitedFor(Earlier, 7, Later)) {
    return RaceUndefined; // The shared write path
  }
  if (Earlier.Client == Packer && !WaitedForPackers(Earlier, Later)) {
    if (Later.Reads && (Later.Client == MatrixUnit || Later.Client == VectorUnit) && SameHalf(Earlier, Later)) {
      return RaceUndefined; // The half's one read per cycle
    }
    if (Later.Writes && Later.Client != Unpacker && SameCells(Earlier, Later)) {
      return EarlierUnpredictable; // The interlock works in one direction only
    }
  }
  if (StartsLate(Earlier) && Later.Client == Packer && SameCells(Earlier, Later) && !WaitedFor(Earlier, 7, Later)) {
    return LaterUnpredictable; // The interlock doesn't cover moves
  }
  if (Later.Client == MatrixUnit && !WaitedFor(Earlier, 14, Later)) {
    if (Earlier.ScheduledStore && Later.Writes && SameHalf(Earlier, Later)) {
      return RaceUndefined; // In practice the Matrix Unit's write is lost
    }
    if (Earlier.Client == VectorUnit && Earlier.Writes && Later.Reads && SameCells(Earlier, Later)) {
      return LaterUnpredictable; // Nothing makes the Matrix Unit wait for an SFPSTORE
    }
  }
  return InOrder;
}
```

On Wormhole, such rules include [`SFPLOAD`'s](SFPLOAD.md#instruction-scheduling) and [`SFPSTORE`'s](SFPSTORE.md#instruction-scheduling) against Matrix Unit (FPU) writes, and `SFPSTORE`'s against unpacks to `Dst`. A Matrix Unit (FPU) instruction and an `SFPLOAD` from the same thread never read `Dst` in the same cycle; from two different threads they can.

What the races look like on the tile:

* **In order.** Eight `ELWMUL`s, a [`ZEROACC`](ZEROACC.md) of row 0, then right behind it a `PACR` of row 0: the `PACR` packs zeros.
* **Unpack, then a read.** An [`UNPACR`](UNPACR.md) of 1024 FP32 datums to 32-bit `Dst`, then 30 `NOP`s, then `SFPLOAD`s of its rows, last rows first: the last 12 rows read old. An `UNPACR` of 256 or 1024 32-bit datums with throttling, then a `PACR` of its last 4 or 8 rows, from the replay buffer with up to 20 instructions between them: those rows packed old.
* **The shared write path.** If an unpack to `Dst` and a Matrix Unit (FPU) instruction write in the same cycle, even into different halves, the row at the bitwise OR of their two rows gets the bitwise OR of their data, and the rows they meant to write keep their old contents (unless one of them is that row): e.g. a math thread that ends a block of `MVMUL`s into one half and then lets another thread unpack partial sums into the other half, without waiting, can lose its last `MVMUL`s' results as well as some of the partial sums.
* **One read per cycle.** Each half of `Dst` reads one row per cycle for the packers, the Vector Unit (SFPU) and the Matrix Unit (FPU) together, and two readers in the same cycle both get the row the higher-priority one asked for (packers first, then the Vector Unit, then the Matrix Unit). E.g. a `PACR` of rows 0 through 63, one to fifteen `NOP`s, then an `ELWADD` accumulating onto rows 128 through 135: some or all of those rows are accumulated onto packed rows' values, and an `SFPLOAD` from row 128 in the same place loads a packed row.
* **`PACR`, then a write.** A `PACR` of 1024 datums, then an `ELWADD` into rows 0 through 7 thirty instructions later: some of the `ELWADD`'s results are packed.
* **A late move.** A [`MOVA2D`](MOVA2D.md) or [`MOVB2D`](MOVB2D.md) issued while the Matrix Unit (FPU) is still working on the thread's earlier arithmetic (`ELWADD`, `ELWSUB`, `ELWMUL`, `MVMUL`, `DOTPV`, `GAPOOL` or `GMPOOL`) starts late, whichever half that arithmetic writes: `MVMUL`, `MOVA2D`, then a `PACR` of the rows `MOVA2D` wrote can pack their old contents. A move behind nothing, a `ZEROACC` or other moves starts at once.

The waits that order each pair (if the two instructions are on different threads, the thread that issued `Earlier` waits before handing the rows over, with block bit B1 before its `SEMGET` or `SEMPOST`):

| `Earlier` | Before `Later`, the thread that issued `Earlier` waits with |
|---|---|
| An unpack to `Dst` | [`STALLWAIT`](STALLWAIT.md) condition C1: block bits B6 and B8 before reads or Matrix Unit (FPU) instructions; B2 before a `PACR` |
| Matrix Unit (FPU) instructions which write `Dst` | `STALLWAIT` condition C7, before an unpack to `Dst` starts |
| A `PACR` | `STALLWAIT` conditions C3 through C6 with block bits B6 and B8 before reads or writes, or work in the other half of `Dst` |
| A late `MOVA2D` or `MOVB2D` | `STALLWAIT` condition C7 with block bit B2 before a `PACR` |
| An `SFPSTORE` | `STALLWAIT` condition C14 with block bit B6 before a Matrix Unit (FPU) instruction that reads its cells, or for one an `SFPLOADMACRO` schedules, that writes its half |

A RISCV write (to a semaphore, or to L1) isn't ordered after the Tensix instructions its thread issued earlier, so it can't take the place of these waits. Once C1 is met, an unpack's writes are in `Dst`, and no further delay is needed.

### Blackhole

The five-cycle restriction on an aligned 8x16 block of `Dst`, the loop over at least six distinct 8x16 blocks, and the outer fidelity loop are the same as on Wormhole.

In addition, each half of `Dst` (either rows 0 through 511 of `DstBits`, or rows 512 through 1023; with 32-bit data, `Dst32b` rows 0 through 255 and rows 256 through 511) is only accessed by one client at a time: the Matrix Unit (FPU), the Vector Unit (SFPU), the unpackers, the packers, or RISCV. The tracked accesses are Matrix Unit (FPU) instructions which access `Dst` (including `MOVD2A` and `MOVD2B`, which only read it), Vector Unit (SFPU) [`SFPLOAD`](SFPLOAD.md) and [`SFPSTORE`](SFPSTORE.md) instructions, unpacks to `Dst`, [`PACR`](PACR.md#blackhole) instructions, and RISCV accesses to `Dst`. Another client waits until the access in progress has finished, rather than for a fixed number of cycles. An access is tracked from when it starts rather than from when its instruction is issued, so an access issued just after another can start first. A `PACR` reads `Dst` a few rows at a time, and an unpack to `Dst` writes it a row at a time, each row an access of its own, so other clients can get to the half in between. The Vector Unit (SFPU) holds a half for a fixed seven cycles after each `SFPLOAD`, `SFPSTORE` or `SFPLOADMACRO` into it, and an `SFPSTORE` scheduled via [`SFPLOADMACRO`](SFPLOADMACRO.md) writes about three cycles after its `SFPLOADMACRO` plus its delay, so it can write after the other clients have been let back in. Unpacks to `Dst` and Matrix Unit (FPU) instructions also share one write path, which this tracking doesn't cover. Nor does it replace the scheduling rules of individual instructions, such as [`SFPLOAD`'s](SFPLOAD.md#instruction-scheduling) and [`SFPSTORE`'s](SFPSTORE.md#instruction-scheduling).

Among the pairs `BlackholeDstRace` doesn't name, a `PACR` issued right behind an `ELWADD` that waits behind eight `ELWMUL`s, or behind an `SFPSTORE` or a [`ZEROACC`](ZEROACC.md) of the same thread, packs what they wrote.

```c
// Wormhole: the number of instructions that Earlier's thread issued between Earlier and Later that are unrelated to
// both, as ZEROACC's rule counts them (-1 across threads).
int64_t UnrelatedInstructionsBetween(const IssuedInstruction& Earlier, const IssuedInstruction& Later);

// Whether Insn can be issued while the Matrix Unit still has earlier work from its thread other than MOVA2D, MOVB2D and
// ZEROACC: work not waited for by a STALLWAIT on the Matrix Unit (C7 on Wormhole, C4 on Blackhole) which holds Insn.
bool MatrixUnitBusyBesidesMovesAt(const IssuedInstruction& Insn) {
  return Any(Before(Insn), Earlier => BlockMaskBits(Earlier.Opcode) == 0x040 &&
                                      !(Earlier.Opcode in {MOVA2D, MOVB2D, ZEROACC}) &&
                                      !StallWaitBetween(Earlier, TTArchitecture == Wormhole ? 7 : 4, Insn));
}

DstRace BlackholeDstRace(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  if (Earlier.Client == Unpacker && !WaitedFor(Earlier, 1, Later)) {
    if (Later.Client == MatrixUnit && Later.Writes) {
      return RaceUndefined; // The shared write path, whichever rows and halves the two write
    }
    if (Later.Reads && SameCells(Earlier, Later)) {
      return LaterUnpredictable; // It can get in before the unpack writes the row
    }
  }
  if (Earlier.Client == MatrixUnit && Earlier.Writes && Later.Client == Unpacker && !WaitedFor(Earlier, 4, Later)) {
    return RaceUndefined; // The shared write path
  }
  if (Earlier.Client == Packer && Later.Writes && SameCells(Earlier, Later) && !WaitedFor(Earlier, 3, Later)) {
    return EarlierUnpredictable; // However many instructions come between them
  }
  if (StartsLate(Earlier) && Later.Client == Packer && SameCells(Earlier, Later) && !WaitedFor(Earlier, 4, Later)) {
    return LaterUnpredictable;
  }
  if (Earlier.ScheduledStore && (Later.Client == MatrixUnit || Later.Client == Unpacker) && SameHalf(Earlier, Later) &&
      !WaitedFor(Earlier, 11, Later)) {
    return HalfUnpredictable;
  }
  if (Earlier.HeldStore && Later.Client == MatrixUnit && RightBehind(Earlier, Later) && SameCells(Earlier, Later)) {
    return LaterUnpredictable; // The Matrix Unit instruction can get to Dst first
  }
  if (Earlier.Client == ZeroAcc && MatrixUnitBusyBesidesMovesAt(Earlier) && Later.Client == VectorUnit &&
      Later.Writes && RightBehind(Earlier, Later)) {
    return RowValidUnpredictable; // The SFPSTORE's DstRowValid update can be lost
  }
  if (Earlier.HeldStore && Later.Client == ZeroAcc && RightBehind(Earlier, Later)) {
    return RowValidUnpredictable; // The SFPSTORE's DstRowValid update can be lost
  }
  if (Earlier.Client == Unpacker && Later.Client == ZeroAcc && !WaitedFor(Earlier, 1, Later)) {
    return RowValidUnpredictable; // The unpack's DstRowValid update can be lost
  }
  if (Earlier.Client == ZeroAcc && Later.Client == Unpacker && Earlier.Thread != Later.Thread &&
      !WaitedFor(Earlier, 4, Later)) {
    return RowValidUnpredictable; // The unpack's or SFPSTORE's DstRowValid update can be lost
  }
  if (Earlier.Client == ZeroAcc && MatrixUnitBusyBesidesMovesAt(Earlier) && Later.Client == VectorUnit &&
      Later.Writes && Earlier.Thread != Later.Thread && !WaitedFor(Earlier, 4, Later)) {
    return RowValidUnpredictable; // The unpack's or SFPSTORE's DstRowValid update can be lost
  }
  if (Earlier.Client == VectorUnit && Earlier.Writes && Later.Client == ZeroAcc &&
      MatrixUnitBusyBesidesMovesAt(Later) && Earlier.Thread != Later.Thread && !WaitedFor(Earlier, 11, Later)) {
    return RowValidUnpredictable; // The SFPSTORE's DstRowValid update can be lost
  }
  return InOrder;
}
```

What the races look like on the tile:

* **Unpack, then a read.** `SFPLOAD`s of the last four rows of an [`UNPACR`](UNPACR_Regular.md) of 1024 FP32 datums to 32-bit `Dst`, with only a `SETADCXX` between them, read old; of a 2048-datum one, the last 8 to 12 rows (4 with four `SFPNOP`s between, none with fifteen). On another thread, behind a `SEMPOST` right after such an `UNPACR`, up to 24 of the 64 rows read old; behind four, all of the last one's rows. A `PACR` of the last 4 rows of an `UNPACR` of 1024 32-bit datums packed them old with up to 10 instructions between them from the replay buffer, not with 12 or more.
* **`PACR`, then a write.** An `ELWADD` into the `PACR`'s rows with up to 2 instructions between them gets some of its results packed (with 3 or more, none). A `PACR` read that finds the Vector Unit (SFPU) using its half waits until the Vector Unit stops, so a stream of Vector Unit instructions that gets to the half first (e.g. a [`REPLAY`](REPLAY.md)ed `SFPLOAD`, `SFPMUL`, `SFPSTORE` over a `PACR`'s 64 rows of 32-bit data) is packed: its last 4 rows with nothing between them, up to its last 8 with up to 4 instructions between them while the NoC writes to L1.
* **The shared write path.** If an unpack to `Dst` and a Matrix Unit (FPU) instruction write in the same cycle, even into different halves, the row at the bitwise OR of their two rows gets the bitwise OR of their data, and the rows they meant to write keep their old contents (unless one of them is that row): e.g. a math thread that ends a block of `MVMUL`s into one half and then lets another thread unpack partial sums into the other half, without waiting, can lose its last `MVMUL`s' results.
* **A scheduled store.** Each half of `Dst` takes one write per cycle into each of its two groups of rows (bit 4 of the `DstBits` row, `Adj16(Row)` or `Adj32(Row)` as above, so `DEST_ACCESS_CFG` moves the groups), and the Vector Unit's write wins: a Matrix Unit (FPU) instruction's or an unpack's write in the same cycle, into the same half and group, is lost in that whole group. E.g. a store with a delay of 7 cycles, then a `MOVB2D` of one row into its half and group zero to six instructions after the `SFPLOADMACRO`: the `MOVB2D`'s write is lost, and a `MOVD2B` of the store's rows there moves their old contents. An unpack to `Dst` writes some 16 cycles after its `UNPACR` and claims its half only as it writes, so an `SFPLOADMACRO` shortly after it takes the half first; the unpack's write can then land in the same cycle as the store's write and be lost (delay 7), or after it (shorter delays).
* **A held store** ([`SFPMAD`'s automatic stall](SFPMAD.md#instruction-scheduling) holds back an `SFPSTORE` of an `LReg` that the `SFPMAD` just before it writes). A `MOVD2A` or `MOVD2B` right behind it moves the rows' old contents; a `MOVA2D` of the same rows has its result overwritten by it. One instruction of any kind between them (`NOP`, `SFPNOP`, `SETRWC`, `INCRWC`, `STALLWAIT` tried) was enough in every case tried.

The waits that order each pair (if the two instructions are on different threads, the thread that issued `Earlier` waits before handing the rows over, with block bit B1 before its `SEMGET` or `SEMPOST`):

| `Earlier` | Before `Later`, the thread that issued `Earlier` waits with |
|---|---|
| An unpack to `Dst` | [`STALLWAIT`](STALLWAIT.md) condition C1: block bits B6 and B8 before reads, an `SFPSTORE`, an `SFPLOADMACRO` or Matrix Unit (FPU) instructions; B2 before a `PACR` |
| Matrix Unit (FPU) instructions which write `Dst` | Condition C4, before an unpack to `Dst` starts |
| A `PACR` | Condition C3 with block bits B6 and B8, and B3 too when an unpack to `Dst` may be the next writer |
| A late `MOVA2D` or `MOVB2D` | Condition C4 with block bit B2 ([`MOVB2D`](MOVB2D.md#instruction-scheduling)) |
| An `SFPLOADMACRO` that schedules a store | Condition C11 with block bit B6 before a Matrix Unit (FPU) instruction in its half, B3 before an unpack to `Dst` |
| A held `SFPSTORE` | `STALLWAIT` with block bit B6 and condition C11, which orders the two regardless |

A RISCV write (to a semaphore, or to L1) isn't ordered after the Tensix instructions its thread issued earlier, so it can't take the place of these waits. To hand a half of `Dst` that Matrix Unit (FPU) instructions wrote to a packer on another thread, one wait is all the thread needs: `STALLWAIT` with block bit B1 and condition C4 (and C11 if Vector Unit (SFPU) instructions also wrote the half), then `SEMPOST`. A `SEMPOST` behind that wait is seen only once those instructions' results are in `Dst`, so no further delay (`NOP`s or other padding) is needed, whatever the number of fidelity phases and whether `Dst` holds 16-bit or 32-bit data; the same wait before a `SEMPOST` that lets another thread unpack to `Dst` keeps the unpack's writes clear of the Matrix Unit's. Likewise, once C1 is met, an unpack's writes are in `Dst`.

### Races on Quasar

On Quasar, nothing makes the Vector Unit (SFPU) and the Matrix Unit (FPU) wait for each other's accesses to the same cells of `Dst`, nor an [`SFPLOAD`](SFPLOAD.md) wait for an [`SFPSTORE`](SFPSTORE.md) of the same cells, nor any access wait for an unpack to `Dst`, which writes its rows some cycles after it is issued, nor a write wait for a [`PACR`](PACR.md) on packer 0, which reads its rows for as long as it is in the packer. Within a thread, such a pair is ordered by the instructions between them; between two threads, only by a hand-over (`WaitedFor`): the thread that issued `Earlier` waits on its unit's [condition](STALLWAIT.md#quasar) (C1 for an unpack to `Dst`, C4 for a `PACR`, C6 for a Matrix Unit (FPU) instruction, C18 for an `SFPSTORE`) with a block mask that holds its `SEMPOST` (or, for a `SEMWAIT` waiting at the semaphore's maximum, its `SEMGET`), and a `SEMWAIT` that saw it holds `Later`. A [`ZEROACC`](ZEROACC.md) takes effect before a later unpack to `Dst` or `SFPSTORE` of its own thread writes, so only one of another thread can lose its `DstRowValid` update to it, and not one that a `SEMWAIT` holds behind a `SEMPOST` or `SEMGET` of the `ZEROACC`'s thread issued after the `ZEROACC`, even with no wait on the Matrix Unit (FPU) between. A hand-over through `Dst`'s data-valid bits also orders a pair, in any threads (`DstHandOver`, which `WaitedFor` counts): a "last" toggles the bits, and an access whose own `DstWait` passed on a bit that the "last" toggled last (`DstWaitSawToggle`, which the history doesn't record) is behind it, as is what a `STALLWAIT` on that access's unit's condition, after it, holds. The "last" is behind `Earlier` when `Earlier`'s thread waited on `Earlier`'s unit's condition before it, as for a `SEMPOST`; when `Earlier` is a Matrix Unit (FPU) write or a `ZEROACC` and the "last" a later [`CLEARDVALID`](CLEARDVALID.md) of its thread (both go through the Matrix Unit in order); or when `Earlier` is an unpack to `Dst` and the "last" that of an unpack to `Dst` with `SetDatValid`, `Earlier` itself or one issued after it (Unpacker 0 writes in the order its instructions were issued, and the "last" comes with the final write). So hand-overs chain: a client that waited on the bits and then toggles them hands on what was handed to it. Only the access's own wait counts: a Matrix Unit (FPU) instruction waiting in `DstWait` doesn't hold back its thread's later Vector Unit (SFPU) instructions. A held `SFPSTORE` is one that the `LReg` interlock holds back because it stores an `LReg` that the Vector Unit (SFPU) instruction before it writes a cycle late. An `SFPSTORE` that an [`SFPLOADMACRO`](SFPLOADMACRO.md#instruction-scheduling) schedules writes some cycles after the `SFPLOADMACRO`, which is `Earlier` for it (`ScheduledStore`). [`SFPLOAD`](SFPLOAD.md#instruction-scheduling) and [`SFPSTORE`](SFPSTORE.md#instruction-scheduling) give the rules for an `SFPLOAD` after a Matrix Unit (FPU) write and for an `SFPSTORE` after any write.

```c
// Quasar: whether Insn's DstWait passed on a data-valid bit that the "last" (DstLast) of Last toggled last. A
// DestDvalidReset after that toggle (of another CLEARDVALID, or of Last itself, which toggles first) changes the bit
// but not which toggle was last: the wait still passed after it.
bool DstWaitSawToggle(const IssuedInstruction& Last, const IssuedInstruction& Insn);

// Quasar: the STALLWAIT condition that waits for the unit of the Dst access Insn.
uint5_t DstUnitCondition(const IssuedInstruction& Insn) {
  if (Insn.Client == Unpacker) {
    return 1;
  }
  if (Insn.Client == Packer) {
    return 4;
  }
  return Insn.Client == VectorUnit ? 18 : 6;
}

// Quasar: whether the "last" Last toggles Dst's data-valid bits after Earlier's accesses are done.
bool LastAfter(const IssuedInstruction& Earlier, uint5_t Cond, const IssuedInstruction& Last) {
  if (((Earlier.Client == MatrixUnit && Earlier.Writes) || Earlier.Client == ZeroAcc) && Last.Opcode == CLEARDVALID &&
      Last.Thread == Earlier.Thread && Last.Index > Earlier.Index) {
    return true;
  }
  if (Earlier.Client == Unpacker && Last.Client == Unpacker && (&Last == &Earlier || IssuedAfter(Last, Earlier))) {
    return true;
  }
  return WaitedFor(Earlier, Cond, Last);
}

// Quasar: whether a hand-over through Dst's data-valid bits holds Later: Later's own DstWait, or that of a Dst access
// of its thread which a STALLWAIT on that access's unit's condition, after it, holds Later, saw the toggle of a "last"
// that is behind Earlier.
bool DstHandOver(const IssuedInstruction& Earlier, uint5_t Cond, const IssuedInstruction& Later) {
  return Any(AllIssued(), Last => Any(AllIssued(), Insn =>
               DstWaitSawToggle(Last, Insn) &&
               (&Insn == &Later || StallWaitBetween(Insn, DstUnitCondition(Insn), Later)) &&
               LastAfter(Earlier, Cond, Last)));
}

// Quasar: whether Later, on the thread of the SFPSTORE Earlier, is far enough behind it for Dst to have the store's
// data: an instruction between them, or, if the LReg interlock held Earlier (HeldStore), two, or one that is a Vector
// Unit (SFPU) instruction.
bool StoreLanded(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  int64_t Between = InstructionsBetween(Earlier, Later);
  if (Between < 1) {
    return false;
  }
  return !Earlier.HeldStore || Between >= 2 || BlockMaskBits(Issued[Later.Thread][Later.Index - 1].Opcode) == 0x100;
}

DstRace QuasarDstRace(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  if (Earlier.Client == Unpacker && SameCells(Earlier, Later) && !WaitedFor(Earlier, 1, Later)) {
    if (Later.Reads) {
      return LaterUnpredictable; // It can get in before the unpack writes the row
    }
    if (Later.Client == MatrixUnit && Later.Writes) {
      return LaterUnpredictable; // The unpack can write the row after it
    }
  }
  if (Earlier.Client == Packer && Later.Writes && SameCells(Earlier, Later) && !WaitedFor(Earlier, 4, Later)) {
    return EarlierUnpredictable; // The pack can read the write's data
  }
  if (Earlier.Client == VectorUnit && Earlier.Writes && SameCells(Earlier, Later) && !StoreLanded(Earlier, Later)) {
    if (Later.Opcode == SFPLOAD && !(WaitedFor(Earlier, 18, Later) && Earlier.Thread != Later.Thread)) {
      return LaterUnpredictable; // It can read the cells' old contents
    }
    if (Later.Client == MatrixUnit && Later.Reads && !WaitedFor(Earlier, 18, Later)) {
      return LaterUnpredictable; // It can read the cells' old contents
    }
  }
  if (Earlier.HeldStore && Later.Client == MatrixUnit && Later.Writes && SameCells(Earlier, Later) &&
      InstructionsBetween(Earlier, Later) < 1 && !(WaitedFor(Earlier, 18, Later) && Earlier.Thread != Later.Thread)) {
    return LaterUnpredictable; // The held store can write the cells after it
  }
  if (Earlier.ScheduledStore && SameCells(Earlier, Later) && !WaitedFor(Earlier, 18, Later)) {
    if ((Later.Client == MatrixUnit && Later.Reads) || Later.Client == Packer) {
      return LaterUnpredictable; // It can read the cells' old contents
    }
    if (Later.Client == MatrixUnit && Later.Writes && (RightBehind(Earlier, Later) || Earlier.Thread != Later.Thread)) {
      return LaterUnpredictable; // The issue stage can miss the store: either write can land last
    }
  }
  if (Earlier.Client == ZeroAcc && (Later.Client == Unpacker || (Later.Client == VectorUnit && Later.Writes)) &&
      SameRowValidGroup(Earlier, Later) && Earlier.Thread != Later.Thread && !WaitedFor(Earlier, 6, Later) &&
      !InstructionsSinceAtLeast(Earlier, 1, Later)) {
    return RowValidUnpredictable; // The unpack's or SFPSTORE's DstRowValid update can be lost
  }
  if (Later.Client == ZeroAcc && SameRowValidGroup(Earlier, Later)) {
    if (Earlier.Client == Unpacker && !WaitedFor(Earlier, 1, Later)) {
      return RowValidUnpredictable; // The unpack's or SFPSTORE's DstRowValid update can be lost
    }
    if (Earlier.Client == VectorUnit && Earlier.Writes && !WaitedFor(Earlier, 18, Later)) {
      return RowValidUnpredictable; // The unpack's or SFPSTORE's DstRowValid update can be lost
    }
  }
  return InOrder;
}
```

## RISCV access to `Dst`

This section describes Blackhole, but for its [Quasar](#quasar) subsection.

RISCV T0 / T1 / T2 have `Dst` mapped into their address space, starting at address `0xFFBD_8000`. The nature of this mapping varies based on the Tensix backend configuration settings `RISC_DEST_ACCESS_CTRL_SEC[].{no_swizzle, unsigned_int, fmt}`; setting `no_swizzle` is `UnsupportedFunctionality`. Of these, the value of `fmt` controls the high level shape of the mapping:

|`fmt`|Shape of mapping|Possible conversions|
|--:|---|---|
|0|`float    Dst32b[ 512][16]` or<br/>`uint32_t Dst32b[ 512][16]`|Between IEEE754 FP32 bit layout and Dst FP32 bit layout,<br/>between conventional integer bit layout and Dst Integer "32" bit layout|
|1|`int32_t  Dst32b[ 512][16]`|Between two's complement and sign-magnitude,<br/>between conventional integer bit layout and Dst Integer "32" bit layout|
|2|`__fp16   Dst16b[1024][16]`|Between IEEE754 FP16 bit layout and Dst FP16 bit layout|
|3|`__bf16   Dst16b[1024][16]`|Between truncated IEEE754 FP32 bit layout and Dst BF16 bit layout|
|4|`int16_t  Dst16b[1024][16]` or<br/>`uint16_t Dst16b[1024][16]`|Between two's complement and sign-magnitude|
|5|`int8_t   Dst16b[1024][16]` or<br/>`uint8_t  Dst16b[1024][16]`|Between two's complement and sign-magnitude,<br/>between conventional integer bit layout and Dst Integer "8" bit layout|
|≥&nbsp;6|Reserved|N/A|

RISCV T0 and T1 can only access a single array element at a time, e.g. when viewing a 16-bit type, 16-bit `sh` / `lhu` instructions need to be used. On RISCV T0 and T1, a load or store wider than one array element (such as a 32-bit `sw` / `lw` when viewing a 16-bit type) is `NonContractualBehavior`: such a load reads the elements at its address with address bits 3:2 cleared, and such a store writes the elements at its address, with zeros instead of its data unless those address bits are already clear. RISCV T2 can access multiple array elements at once, using either scalar load/store instructions or vector load/store instructions, though the load or store still needs to be aligned to the overall size of the load or store. On any of the three, a load or store narrower than one array element is also `NonContractualBehavior`: such a load returns the bytes its address selects of what a load of the whole element would return, and such a store writes the whole element, as a store of the element's width would with the store's data repeated to fill it. None of these accesses changes anything else, and a load gives the same value each time.

For RISCV T0 and T1, the following functions describe the behavior of accessing a single element via a scalar load/store instruction. For RISCV T2, the behavior is similar, just splitting the load/store into an appropriate number of separate scalars based on `fmt`.

```c
uint32_t Load32(uint32_t Addr) {
  uint1_t StateID = ThreadConfig[CurrentThread].CFG_STATE_ID_StateID;
  auto& ConfigState = Config[StateID];
  uint3_t fmt = ConfigState.RISC_DEST_ACCESS_CTRL_SEC[CurrentThread].fmt;
  bool no_swizzle = ConfigState.RISC_DEST_ACCESS_CTRL_SEC[CurrentThread].no_swizzle;
  if (no_swizzle) {
    UnsupportedFunctionality(); // No known usage
  }
  bool unsigned_int = ConfigState.RISC_DEST_ACCESS_CTRL_SEC[CurrentThread].unsigned_int;
  Addr = (Addr - 0xFFBD8000) / 4;
  uint32_t Value = Dst32b[Addr / 16][Addr % 16];
  if (!no_swizzle) {
    Value = DstDecodeFP32(Value); // Dst32b bit layout to CPU bit layout
  }
  switch (fmt) {
  case 0: // float    Dst32b[ 512][16]
    break;
  case 1: // int32_t  Dst32b[ 512][16]
    if (no_swizzle || Value < 0x80000000) {
      // Value is Integer "32".
    } else {
      // Convert from sign-magnitude to two's complement (-0 becomes +0).
      Value = -(Value & 0x7fffffff);
    }
    break;
  case 2: case 3: case 4: case 5: // Not the element's width, see above
    NonContractualBehavior();
    break;
  default: // Reserved
    UndefinedBehavior();
    break;
  }
  return Value;
}

uint16_t Load16(uint32_t Addr) {
  uint1_t StateID = ThreadConfig[CurrentThread].CFG_STATE_ID_StateID;
  auto& ConfigState = Config[StateID];
  uint3_t fmt = ConfigState.RISC_DEST_ACCESS_CTRL_SEC[CurrentThread].fmt;
  bool no_swizzle = ConfigState.RISC_DEST_ACCESS_CTRL_SEC[CurrentThread].no_swizzle;
  if (no_swizzle) {
    UnsupportedFunctionality(); // No known usage
  }
  bool unsigned_int = ConfigState.RISC_DEST_ACCESS_CTRL_SEC[CurrentThread].unsigned_int;
  Addr = (Addr - 0xFFBD8000) / 2;
  uint16_t Value = Dst16b[Addr / 16][Addr % 16];
  switch (fmt) {
  case 2: // __fp16   Dst16b[1024][16]
    if (!no_swizzle) {
      Value = DstDecodeFP16(Value); // Dst16b FP16 bit layout to CPU bit layout
    }
    break;
  case 3: // __bf16   Dst16b[1024][16]
    if (!no_swizzle) {
      Value = DstDecodeBF16(Value); // Dst16b BF16 bit layout to CPU bit layout
    }
    break;
  case 4: // int16_t  Dst16b[1024][16]
    if (no_swizzle || unsigned_int || Value < 0x8000) {
      // Value is Integer "16".
    } else {
      // Convert from sign-magnitude to two's complement (-0 becomes +0).
      Value = -(Value & 0x7fff);
    }
    break;
  case 0: case 1: case 5: // Not the element's width, see above
    NonContractualBehavior();
    break;
  default: // Reserved
    UndefinedBehavior();
    break;
  }
  return Value;
}

uint8_t Load8(uint32_t Addr) {
  uint1_t StateID = ThreadConfig[CurrentThread].CFG_STATE_ID_StateID;
  auto& ConfigState = Config[StateID];
  uint3_t fmt = ConfigState.RISC_DEST_ACCESS_CTRL_SEC[CurrentThread].fmt;
  bool no_swizzle = ConfigState.RISC_DEST_ACCESS_CTRL_SEC[CurrentThread].no_swizzle;
  if (no_swizzle) {
    UnsupportedFunctionality(); // No known usage
  }
  bool unsigned_int = ConfigState.RISC_DEST_ACCESS_CTRL_SEC[CurrentThread].unsigned_int;
  Addr = (Addr - 0xFFBD8000) & 0x3FFF; // Address bit 14 is ignored: the window holds Dst16b twice.
  uint16_t Value16 = Dst16b[Addr / 16][Addr % 16];
  uint8_t Value;
  switch (fmt) {
  case 5: // int8_t   Dst16b[1024][16]
    if (no_swizzle || unsigned_int) {
      // Low eight bits of Integer "8" magnitude.
      Value = Value16.Bits[12:5];
    } else {
      // Unwrap Integer "8" to sign bit and low seven bits of magnitude, then
      // convert from sign-magnitude to two's complement (-0 becomes +0).
      uint8_t Mag = Value16.Bits[11:5];
      Value = Value16.Bit[15] ? -Mag : Mag;
    }
    break;
  case 0: case 1: case 2: case 3: case 4: // Not the element's width, see above
    NonContractualBehavior();
    break;
  default: // Reserved
    UndefinedBehavior();
    break;
  }
  return Value;
}

void Store32(uint32_t Addr, uint32_t Value) {
  uint1_t StateID = ThreadConfig[CurrentThread].CFG_STATE_ID_StateID;
  auto& ConfigState = Config[StateID];
  uint3_t fmt = ConfigState.RISC_DEST_ACCESS_CTRL_SEC[CurrentThread].fmt;
  bool no_swizzle = ConfigState.RISC_DEST_ACCESS_CTRL_SEC[CurrentThread].no_swizzle;
  if (no_swizzle) {
    UnsupportedFunctionality(); // No known usage
  }
  switch (fmt) {
  case 0: // float    Dst32b[ 512][16]
    break;
  case 1: // int32_t  Dst32b[ 512][16]
    if (no_swizzle || Value < 0x80000000) {
      // Value is Integer "32".
    } else {
      // Convert from two's complement to sign-magnitude, clamping -2^31 to -(2^31-1).
      Value = 0x80000000 | -(Value + (Value == 0x80000000));
    }
    break;
  case 2: case 3: case 4: case 5: // Not the element's width, see above
    NonContractualBehavior();
    break;
  default: // Reserved
    UndefinedBehavior();
    break;
  }
  if (!no_swizzle) {
    Value = DstEncodeFP32(Value); // CPU bit layout to Dst32b bit layout
  }
  Addr = (Addr - 0xFFBD8000) / 4;
  Dst32b[Addr / 16][Addr % 16] = Value;
}

void Store16(uint32_t Addr, uint16_t Value) {
  uint1_t StateID = ThreadConfig[CurrentThread].CFG_STATE_ID_StateID;
  auto& ConfigState = Config[StateID];
  uint3_t fmt = ConfigState.RISC_DEST_ACCESS_CTRL_SEC[CurrentThread].fmt;
  bool no_swizzle = ConfigState.RISC_DEST_ACCESS_CTRL_SEC[CurrentThread].no_swizzle;
  if (no_swizzle) {
    UnsupportedFunctionality(); // No known usage
  }
  bool unsigned_int = ConfigState.RISC_DEST_ACCESS_CTRL_SEC[CurrentThread].unsigned_int;
  switch (fmt) {
  case 2: // __fp16   Dst16b[1024][16]
    if (!no_swizzle) {
      Value = DstEncodeFP16(Value); // CPU bit layout to Dst16b FP16 bit layout
    }
    break;
  case 3: // __bf16   Dst16b[1024][16]
    if (!no_swizzle) {
      Value = DstEncodeBF16(Value); // CPU bit layout to Dst16b BF16 bit layout
    }
    break;
  case 4: // int16_t  Dst16b[1024][16]
    if (no_swizzle || unsigned_int || Value < 0x8000) {
      // Value is Integer "16".
    } else {
      // Convert from two's complement to sign-magnitude, clamping -2^15 to -(2^15-1).
      Value = 0x8000 | -(Value + (Value == 0x8000));
    }
    break;
  case 0: case 1: case 5: // Not the element's width, see above
    NonContractualBehavior();
    break;
  default: // Reserved
    UndefinedBehavior();
    break;
  }
  Addr = (Addr - 0xFFBD8000) / 2;
  Dst16b[Addr / 16][Addr % 16] = Value;
}

void Store8(uint32_t Addr, uint8_t Value) {
  uint1_t StateID = ThreadConfig[CurrentThread].CFG_STATE_ID_StateID;
  auto& ConfigState = Config[StateID];
  uint3_t fmt = ConfigState.RISC_DEST_ACCESS_CTRL_SEC[CurrentThread].fmt;
  bool no_swizzle = ConfigState.RISC_DEST_ACCESS_CTRL_SEC[CurrentThread].no_swizzle;
  if (no_swizzle) {
    UnsupportedFunctionality(); // No known usage
  }
  bool unsigned_int = ConfigState.RISC_DEST_ACCESS_CTRL_SEC[CurrentThread].unsigned_int;
  uint16_t Value16;
  switch (fmt) {
  case 5: // int8_t   Dst16b[1024][16]
    if (no_swizzle || unsigned_int || Value < 0x80) {
      // Value becomes 7 or 8 bits of Integer "8" magnitude.
      Value16 = (Value << 5) | (Value ? 16 : 0);
    } else {
      // Meant to be conversion from two's complement to sign-magnitude, but isn't.
      uint8_t Mag = 0x180 - Value - (Value == 0x80);
      // Result is then wrapped up as Integer "8".
      Value16 = 0x8000 | (Mag << 5) | 16;
    }
    break;
  case 0: case 1: case 2: case 3: case 4: // Not the element's width, see above
    NonContractualBehavior();
    break;
  default: // Reserved
    UndefinedBehavior();
    break;
  }
  Addr = (Addr - 0xFFBD8000) & 0x3FFF; // Address bit 14 is ignored: the window holds Dst16b twice.
  Dst16b[Addr / 16][Addr % 16] = Value16;
}
```

### Quasar

On Quasar, RISCV T0 / T1 / T2 / T3 each have `Dst` mapped from `0x0081_8000` to `0x0081_FFFF`, shaped and converted by `fmt` as in the table above, through the `RISC_DEST_ACCESS_CTRL_SEC[CurrentThread]` fields of the single configuration state. A load at `Addr` returns `QuasarDstLoad(Addr)`, and a store at `Addr` of `Value` calls `QuasarDstStore(Addr, Value)`:

```c
uint32_t QuasarDstLoad(uint32_t Addr) {
  auto& Ctrl = Config[0].RISC_DEST_ACCESS_CTRL_SEC[CurrentThread];
  uint3_t fmt = Ctrl.fmt;
  bool unsigned_int = Ctrl.unsigned_int;
  bool no_swizzle = Ctrl.no_swizzle;
  if (fmt == 6 || fmt == 7) {
    UnsupportedFunctionality();
  }
  Addr = Addr - 0x00818000;
  uint32_t Value = 0;
  if (fmt == 0 || fmt == 1) {
    uint10_t Row = Addr.Bits[14:6];
    uint4_t Col = Addr.Bits[5:2];
    Value = Dst32b[Row][Col];
    if (!DstRowValid[Adj32(Row)]) {
      Value = 0;
    } else if (!no_swizzle) {
      if (fmt == 0) {
        Value = DstDecodeFP32(Value);
      } else if (Value >= 0x80000000) {
        // fmt 1: bit 31 the sign and bits 30 through 0 the magnitude, as stored (not the Integer "32" bit layout)
        Value = -(Value & 0x7fffffff);
      }
    }
  } else {
    uint10_t Row = Addr.Bits[14:5];
    uint4_t Col = Addr.Bits[4:1];
    if (fmt == 5) {
      Row = Addr.Bits[13:4];
      Col = Addr.Bits[3:0];
    }
    uint16_t Elem = Dst16b[Row][Col];
    uint10_t ValidRow = Row;
    if (Row.Bit[8]) {
      // Hardware bug: a 16-bit row with bit 8 set checks the valid bit of row (r + 256) % 1024.
      ValidRow = (Row + 256) % 1024;
    }
    if (!DstRowValid[ValidRow]) {
      Value = 0;
    } else if (fmt == 5) {
      uint8_t Byte = Elem.Bits[12:5];
      if (!no_swizzle && !unsigned_int) {
        Byte = Elem.Bits[11:5];
        if (Elem.Bit[15]) {
          Byte = uint8_t(-Byte);
        }
      }
      Value = Byte * 0x01010101;
    } else {
      if (!no_swizzle) {
        if (fmt == 2) {
          Elem = DstDecodeFP16(Elem);
        } else if (fmt == 3) {
          Elem = DstDecodeBF16(Elem);
        } else if (!unsigned_int && Elem.Bit[15]) {
          Elem = -(Elem & 0x7fff);
        }
      }
      Value = Elem * 0x00010001;
    }
  }
  return Value;
}

void QuasarDstStore(uint32_t Addr, uint32_t Value) {
  auto& Ctrl = Config[0].RISC_DEST_ACCESS_CTRL_SEC[CurrentThread];
  uint3_t fmt = Ctrl.fmt;
  bool unsigned_int = Ctrl.unsigned_int;
  bool no_swizzle = Ctrl.no_swizzle;
  if (fmt == 6 || fmt == 7) {
    UnsupportedFunctionality();
  }
  Addr = Addr - 0x00818000;
  if (fmt == 0 || fmt == 1) {
    uint10_t Row = Addr.Bits[14:6];
    uint4_t Col = Addr.Bits[5:2];
    if (!no_swizzle) {
      if (fmt == 0) {
        Value = DstEncodeFP32(Value);
      } else if (Value >= 0x80000000) {
        Value = 0x80000000 | -(Value + (Value == 0x80000000));
      }
    }
    Dst32b[Row][Col] = Value;
    DstRowValid[Adj32(Row)] = true;
  } else {
    uint10_t Row = Addr.Bits[14:5];
    uint4_t Col = Addr.Bits[4:1];
    if (fmt == 5) {
      Row = Addr.Bits[13:4];
      Col = Addr.Bits[3:0];
    }
    uint16_t Elem = Value.Bits[15:0];
    if (fmt == 5) {
      uint8_t Byte = Value.Bits[7:0];
      Elem = 0;
      if (Byte != 0) {
        if (no_swizzle || unsigned_int) {
          Elem = (uint16_t(Byte) << 5) | 0x10;
        } else {
          if (Byte >= 0x80) {
            Byte = 0x80 | -(Byte + (Byte == 0x80));
          }
          Elem = (uint16_t(Byte & 0x80) << 8) | (uint16_t(Byte & 0x7f) << 5) | 0x10;
        }
      }
    } else if (!no_swizzle) {
      if (fmt == 2) {
        Elem = DstEncodeFP16(Elem);
      } else if (fmt == 3) {
        Elem = DstEncodeBF16(Elem);
      } else if (fmt == 4 && !unsigned_int && Elem.Bit[15]) {
        Elem = 0x8000 | -(Elem + (Elem == 0x8000));
      }
    }
    Dst16b[Row][Col] = Elem;
    DstRowValid[Row] = true;
  }
}
```

The differences from Blackhole are:
* A load returns the element's value repeated to fill 32 bits, taking the bytes its address selects once rounded down to a multiple of its width: with `fmt` 3, `lw` returns the BF16 value twice and `lbu` of an odd address its high byte. A store writes the whole element from the low bits of its data, which a byte or halfword store repeats across the word: with `fmt` 4, `sb` of `0x81` stores the `int16_t` value `0x8181`. As on Blackhole, a load or store whose width is not the element's is `NonContractualBehavior`, and so is a store whose address is not a multiple of its width, which writes bytes of its data that depend on the address.
* A load with `fmt` 2 through 5 of a `Dst16b` row `r` that has bit 8 set can also consult `DstRowValid[r]` rather than `DstRowValid[(r + 256) % 1024]`, depending on which other RISCV stores to `Dst` are in flight.

## Debug reads of `Dst`

On Wormhole and Blackhole, RISCV cores can also read `Dst` through the debug array registers (`RISCV_DEBUG_REG_DBG_ARRAY_RD_EN`, `RISCV_DEBUG_REG_DBG_ARRAY_RD_CMD` and `RISCV_DEBUG_REG_DBG_ARRAY_RD_DATA`), which are not otherwise described here. Any such read of `Dst` is `UndefinedBehavior`, whether or not the packers have work in flight. The read borrows packer 0's `Dst` read port, which the hardware expects to be idle. The read returns the right data, but packer 0 is left in a state that only a [soft reset of packer 0](../SoftReset.md#packer-soft-reset) clears:
* Packer 0 is left busy, even if no [`PACR`](PACR.md) has run since reset: a later [`STALLWAIT`](STALLWAIT.md) or other wait on the packers never finishes, and packer 0's next `PACR` either never finishes (and nor does anything its thread issues after it) or packs the wrong data.
* If `PACR`s are queued or in flight on packer 0 at the time of the read, most of the rows they write to L1 from then on hold the wrong data (the debug read's own rows, zeros, or rows meant for an earlier `PACR`), and then packer 0 is left busy as above.
* On Wormhole, if packer 0 has run a `PACR` since reset, the read also makes packer 0 write 256 bytes of other data into L1 at its current output address, which after a `PACR` with `Last` set is the start of the tile it just packed. Reading a single row is enough.

Nothing reports any of this: the thread waiting on packer 0 just stops, and the packed data is silently wrong. A soft reset of packer 0 makes its next `PACR` work again, but it doesn't undo the wrong data already written to L1, and it aborts whatever packer 0 has in flight, including `PACR`s other threads issued. To look at `Dst`, software should pack it to L1 with `PACR`, or on Blackhole and Quasar read it through the [RISCV window](#riscv-access-to-dst).

On Quasar, reads of `Dst` through the debug array registers are not described here, but for one thing: such a read goes through Packer 0's `Dst` read port, and its row is moved into the bank `DstClients[3].Bank` names, as a pack's row is, so with that bank pointer at 1 it returns another row than the one its address names. With the packers' bank pointer at 1, read `Dst` through the [RISCV window](#quasar) instead.

## Pseudocode helpers

The following pseudocode routines are shared across the various units that access `Dst`.

```c
uint16_t DstDecodeBF16(uint16_t x) {
  uint16_t e = x & 255;
  uint16_t m = x.Bits[14:8];
  return (x & 0x8000) | (e << 7) | m;
}

uint16_t DstEncodeBF16(uint16_t x) {
  uint16_t e = x.Bits[14:7];
  uint16_t m = x & 127;
  return (x & 0x8000) | (m << 8) | e;
}

uint16_t DstDecodeFP16(uint16_t x) {
  uint16_t e = x & 31;
  uint16_t m = x.Bits[14:5];
  return (x & 0x8000) | (e << 10) | m;
}

uint16_t DstEncodeFP16(uint16_t x) {
  uint16_t e = x.Bits[14:10];
  uint16_t m = x & 1023;
  return (x & 0x8000) | (m << 5) | e;
}

// Note that the "FP32" encoding is also used for INT32
uint32_t DstDecodeFP32(uint32_t x) {
  return (uint32_t(DstDecodeBF16(x >> 16)) << 16) | (x & 0xFFFF);
}

uint32_t DstEncodeFP32(uint32_t x) {
  return (uint32_t(DstEncodeBF16(x >> 16)) << 16) | (x & 0xFFFF);
}
```
