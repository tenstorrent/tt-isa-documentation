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
void DstWait(unsigned b, uint4_t WaitMask, uint4_t WaitPolarity) {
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
void DstLast(unsigned c, unsigned b, uint4_t ToggleMask, bool NoAutoToggle) {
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

On Wormhole and Quasar, `Adj16` is the identity. On Quasar, a 32-bit row's high half is 16-bit row `Adj32(Row)` and its low half the 16-bit row 256 rows on, so `Dst32b` rows 0 through 255 use 16-bit rows 0 through 511 and rows 256 through 511 use rows 512 through 1023. A `Dst32b` row of 512 or more, which `Adj32` folds onto row `Row % 512`, is `UndefinedBehavior` in every instruction that forms one: the hardware drops such a write (and reports an error not described here) but performs such a read, from the folded row. On Blackhole, `Config` above is Tensix backend configuration. `Config.DEST_ACCESS_CFG_remap_addrs` and `Config.DEST_ACCESS_CFG_swizzle_32b` also affect how packers address `Dst`: a packer reads `Dst16b` and `Dst32b` rows through these functions too, `remap_addrs` sets the row spacing of [`PACR`](PACR.md#blackhole)'s strided reads, and a strided 32-bit read needs `swizzle_32b`. `Config.DEST_ACCESS_CFG_zeroacc_absolute_tile_mode` affects only [`ZEROACC`](ZEROACC.md).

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

If writes to `Dst` from different clients (Matrix Unit, Vector Unit, unpacker, and on Blackhole RISCV T) execute in the same cycle and would set the valid bits of physical rows in the same 256-row group that are congruent modulo 8, only one valid bit is set: that of the row whose number is the bitwise OR of theirs, which can be none of them, so `DstRowValid` of those rows is `UnpredictableValue`. Software must not let such writes race with each other. On Blackhole, if a `ZEROACC` executes in the same cycle as a Vector Unit or unpacker write to `Dst`, the write's update of `DstRowValid` is lost, even if the `ZEROACC` targets other rows (e.g. the other half of a double-buffered `Dst`), so `DstRowValid` of the rows it writes is `UnpredictableValue`; software must not let such writes race with another thread's `ZEROACC` either.

On Quasar, the 1024 entries of `DstRowValid` are four groups of 256 (entries 0 through 255, 256 through 511, 512 through 767 and 768 through 1023), and in a cycle in which a `ZEROACC` updates any entry of a group, every other update of that group is lost, whatever rows the two name: a write to `Dst` by an unpack, an `SFPSTORE` or a RISCV T store in the same cycle as a `ZEROACC` leaves the valid bits of the rows it writes in that group as they were, though its data lands (Matrix Unit writes, which go through the Matrix Unit in order with the `ZEROACC`, are not affected). After a `ZEROACC` that marked those rows undefined, the Matrix Unit and the packers then read them as zero, while the Vector Unit reads the data written. A `Dst32b` row's entry is `DstRowValid[Adj32(Row)]`, so all of one bank's `Dst32b` rows are in one group: with 32-bit `Dst`, a `ZEROACC` anywhere in a bank meets every write to that bank. Whether the two execute in the same cycle depends on timing, so `DstRowValid` of each row such a write writes in a group the `ZEROACC` updates is `UnpredictableValue()`, unless the two are ordered. In one thread, a [`STALLWAIT`](STALLWAIT.md#quasar) between them orders them if its condition waits for the earlier one's unit (C1 after an unpack, which Unpacker 0 does, C18 after an `SFPSTORE`, C6 after the `ZEROACC`) and its block mask holds the later one (B3 for an unpack, B8 for an `SFPSTORE`, B6 for the `ZEROACC`). Between two threads, the first thread's `STALLWAIT` followed by a [`SEMPOST`](SEMPOST.md) that the second thread waits for with [`SEMWAIT`](SEMWAIT.md) before the later one orders them. A RISCV T store to `Dst` must likewise not race with a `ZEROACC` of the same group.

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

### Wormhole

After issuing a Matrix Unit (FPU) instruction which writes to `Dst`, then for the next five cycles, the aligned 8x16 block of `Dst` containing that write cannot be read. If a thread presents a Matrix Unit (FPU) instruction which wants to read from that block, then hardware will automatically stall the thread for an appropriate number of cycles. In particular, for instructions which accumulate onto `Dst` (such as [`MVMUL`](MVMUL.md), [`GAPOOL`](GAPOOL.md), [`DOTPV`](DOTPV.md), [`GMPOOL`](GMPOOL.md), [`ELWMUL`](ELWMUL.md)), software needs to be looping over at least six distinct 8x16 blocks of `Dst` to avoid being stalled. Additionally, if using multiple fidelity phases, with one loop over blocks of `Dst` and one loop over fidelity phases, then the fidelity loop should be the _outer_ loop to avoid being stalled.

[`PACR`](PACR.md) is interlocked at a coarser granularity, namely half of `Dst` (either rows 0 through 511 of `DstBits`, or rows 512 through 1023): a packer will not read from a half of `Dst` while a Matrix Unit (FPU) [`MVMUL`](MVMUL.md), [`DOTPV`](DOTPV.md), [`ELWADD`](ELWADD.md), [`ELWSUB`](ELWSUB.md), [`ELWMUL`](ELWMUL.md), [`GAPOOL`](GAPOOL.md) or [`GMPOOL`](GMPOOL.md) instruction, or a Vector Unit (SFPU) [`SFPLOAD`](SFPLOAD.md) or [`SFPSTORE`](SFPSTORE.md) instruction, is still in progress against that half of `Dst`. This wait lasts until the instruction in question has finished, rather than for a fixed number of cycles.

These rules cover two accesses to `Dst`, the first issued before the second:

| First | Second | What happens | Software |
|---|---|---|---|
| A [`ZEROACC`](ZEROACC.md) | A `PACR` of the same thread | The `PACR` reads what the `ZEROACC` cleared, even when the `ZEROACC` waits behind earlier Matrix Unit (FPU) instructions (e.g. eight `ELWMUL`s, a `ZEROACC` of row 0, then right behind it a `PACR` of row 0 packs zeros) | Nothing |
| A [`MOVA2D`](MOVA2D.md) or [`MOVB2D`](MOVB2D.md), issued while the Matrix Unit (FPU) is still working on earlier arithmetic instructions from the thread (`ELWADD`, `ELWSUB`, `ELWMUL`, `MVMUL`, `DOTPV`, `GAPOOL` or `GMPOOL`) | A `PACR`, until a wait on C7 | The interlock does not cover moves, and the move starts later than the thread issues it. A move behind nothing, a `ZEROACC` or other moves starts at once, and a `PACR` right behind it packs the moved rows. The `PACR` can read the old contents of some of the moved rows, whichever half of `Dst` the earlier instructions write to (e.g. `MVMUL`, `MOVA2D`, then a `PACR` of the rows `MOVA2D` wrote). The `PACR`'s output is then `UnpredictableValue` | One reliable way to avoid this is to use [`STALLWAIT`](STALLWAIT.md) (with block bit B2 and condition code C7) between the move and the `PACR`. Condition code C7 only considers the current thread's instructions, so if the move and the `PACR` are on different threads, the thread which issued the move needs to wait for it (e.g. `STALLWAIT` with condition code C7) before telling the packing thread (e.g. via a semaphore) that the rows are ready. [`SFPLOAD`](SFPLOAD.md#instruction-scheduling) has the same consideration |
| A `PACR` | A Matrix Unit (FPU) instruction, an `SFPSTORE` or a `ZEROACC` which writes rows of `Dst` the `PACR` reads | The interlock only works in one direction: nothing makes a later write to `Dst` wait for a packer. The write can change rows of `Dst` before the packers have read them, at any distance until the packers finish (e.g. a `PACR` of 1024 datums, then an `ELWADD` into rows 0 through 7 thirty instructions later: some of the `ELWADD`'s results are packed). The `PACR`'s output is then `UnpredictableValue` | To reuse rows that a `PACR` reads, wait for the packers first, e.g. `STALLWAIT` with block bits B6 and B8 and conditions C3 through C6 |
| An [`UNPACR`](UNPACR.md) to `Dst` | A `PACR` | Not interlocked: an unpack writes its rows one after another. The `PACR` can read the old contents of any row the unpack has yet to write, its last rows as well as its first, at any distance until the unpacker finishes (e.g. an `UNPACR` of 256 or 1024 32-bit datums to `Dst` with throttling, then a `PACR` of its last 4 or 8 rows, both issued from the replay buffer with up to 20 instructions between them: those rows packed old). The `PACR`'s output is then `UnpredictableValue` | To pack rows that an unpack to `Dst` wrote, wait for the unpacker first, e.g. `STALLWAIT` with block bit B2 and condition C1 |
| An [`SFPSTORE`](SFPSTORE.md) | A Matrix Unit (FPU) instruction which reads from part of `Dst` that the `SFPSTORE` is writing to | Not tracked: hardware will not stall the Matrix Unit (FPU) instruction | Before a Matrix Unit (FPU) instruction which consumes the result of an `SFPSTORE`, use [`STALLWAIT`](STALLWAIT.md) with condition C14 and block bit B6 |
| A Matrix Unit (FPU) instruction which writes `Dst` | An [`SFPLOAD`](SFPLOAD.md) which reads from part of `Dst` it is writing to | Not tracked: hardware will not stall the `SFPLOAD` | See [`SFPLOAD`'s instruction scheduling](SFPLOAD.md#instruction-scheduling) |
| An [`UNPACR`](UNPACR.md) to `Dst`, from the same thread or another | An [`SFPLOAD`](SFPLOAD.md), or a Matrix Unit (FPU) instruction which reads `Dst` (such as [`MOVD2A`](MOVD2A.md) or [`MOVD2B`](MOVD2B.md)) | Not tracked: the unpack writes its rows one at a time for as long as its L1 reads take. The read can get the old contents of rows the unpack hasn't written yet, however many instructions come between them (e.g. an `UNPACR` of 1024 FP32 datums to 32-bit `Dst`, then 30 `NOP`s, then `SFPLOAD`s of its rows, last rows first: the last 12 rows read old). The value such a read gets is then `UnpredictableValue` | Wait for the unpacker first with [`STALLWAIT`](STALLWAIT.md) condition C1 and block bits B6 and B8, or, if the rows are handed to another thread, with block bit B1 before the `SEMPOST`: once C1 is met, the unpack's writes are in `Dst`, and no further delay is needed |
| An [`SFPSTORE`](SFPSTORE.md) | A Matrix Unit (FPU) instruction which writes to the same half of `Dst` in the same cycle | `UndefinedBehavior` (in practice the Matrix Unit (FPU) instruction's write is lost) | See [`SFPSTORE`'s instruction scheduling](SFPSTORE.md#instruction-scheduling) |
| An [`UNPACR`](UNPACR.md) to `Dst` | A Matrix Unit (FPU) instruction which writes its results in the same cycle as the unpack writes, even into the other half of `Dst` (either may be issued first) | Unpacks to `Dst` and Matrix Unit (FPU) instructions share one write path into `Dst`, and none of the above keeps them apart. The two writes merge: the row at the bitwise OR of their two rows gets the bitwise OR of their data, and the rows they were meant to write keep their old contents (unless one of them is that row). This is `UndefinedBehavior`. For example, a math thread that ends a block of `MVMUL`s into one half of `Dst` and then lets another thread unpack partial sums into the other half, without waiting, can lose the results of its last `MVMUL`s as well as some of the partial sums | An unpack to `Dst` and Matrix Unit instructions which write `Dst` must not overlap: before an unpack to `Dst` starts, the thread that issued the Matrix Unit instructions waits for them with [`STALLWAIT`](STALLWAIT.md) condition C7 (e.g. with block bit B1 before its `SEMPOST`), and before Matrix Unit instructions follow an unpack to `Dst`, the thread that issued the unpack waits for it with condition C1. A RISCV write (to a semaphore, or to L1) isn't ordered after the Tensix instructions its thread issued earlier, so it can't take the place of that wait |
| A `PACR`, while the packers are still reading that half of `Dst` | A Matrix Unit (FPU) instruction which reads `Dst` (e.g. [`MVMUL`](MVMUL.md), or [`ELWADD`](ELWADD.md) accumulating) or an [`SFPLOAD`](SFPLOAD.md), whichever rows each one reads | Each half of `Dst` reads one row per cycle for the packers, the Vector Unit (SFPU) and the Matrix Unit (FPU) together. If two of them read the same half of `Dst` in the same cycle, both get the row that the higher-priority reader asked for (packers first, then the Vector Unit, then the Matrix Unit), even when they asked for different rows. The other reader's data is wrong; this is `UndefinedBehavior` (e.g. a `PACR` of rows 0 through 63, then anywhere from one to fifteen `NOP`s, then an `ELWADD` accumulating onto rows 128 through 135: some or all of those rows end up accumulated onto the values of rows the packers were reading, and an `SFPLOAD` from row 128 in the same place loads a packed row's values) | As with reusing rows that a `PACR` reads, wait for the packers first (above), or work in the other half of `Dst` |

Where a `PACR` reads rows that a later write changes, or packs rows that an unpack to `Dst` wrote, and the two instructions are on different threads, the thread that issued the first one waits before handing the rows over, e.g. `STALLWAIT` with block bit B1 before its `SEMGET` or `SEMPOST`. Other than the `PACR` interlock, Vector Unit (SFPU) accesses to `Dst` are not tracked by hardware. A Matrix Unit (FPU) instruction and an `SFPLOAD` from the same thread never read `Dst` in the same cycle; from two different threads they can.

### Blackhole

The five-cycle read restriction on an aligned 8x16 block of `Dst`, the loop over at least six distinct 8x16 blocks, and the outer fidelity loop are the same as on Wormhole.

In addition, each half of `Dst` (either rows 0 through 511 of `DstBits`, or rows 512 through 1023) is only accessed by one client at a time: the Matrix Unit (FPU), the Vector Unit (SFPU), the unpackers, the packers, or RISCV. The tracked accesses are Matrix Unit (FPU) instructions which access `Dst` (including `MOVD2A` and `MOVD2B`, which only read it), Vector Unit (SFPU) [`SFPLOAD`](SFPLOAD.md) and [`SFPSTORE`](SFPSTORE.md) instructions, unpacks to `Dst`, [`PACR`](PACR.md#blackhole) instructions, and RISCV accesses to `Dst`. Another client waits until the access in progress has finished, rather than for a fixed number of cycles. This keeps two clients from accessing the same half at the same time; it does not replace the instruction scheduling rules of individual instructions, such as [`SFPLOAD`'s](SFPLOAD.md#instruction-scheduling) or [`MOVB2D`'s](MOVB2D.md#instruction-scheduling) (a `PACR` right behind a move the Matrix Unit has not started yet can read the moved rows' old contents).

An `SFPSTORE` scheduled via [`SFPLOADMACRO`](SFPLOADMACRO.md) is the exception: the Vector Unit (SFPU) holds a half of `Dst` for a fixed seven cycles after each `SFPLOAD`, `SFPSTORE` or `SFPLOADMACRO` into it, and a scheduled store writes `Dst` about three cycles after its `SFPLOADMACRO` plus its delay. So a store scheduled with a delay of 5, 6 or 7 cycles, or one whose delay counts instructions and is still waiting for them, can write after the other clients have been let back into that half. Each half of `Dst` takes one write per cycle into each of its two groups of rows (the rows whose `DstBits` row, `Adj16(Row)` or `Adj32(Row)` as above, has bit 4 clear, and the rows whose `DstBits` row has bit 4 set), and the Vector Unit's write wins: if the store writes in the same cycle as a Matrix Unit (FPU) instruction or an unpack writes rows of the same half and group, that write is lost, all of it in that group, even though it targets other rows. With `DEST_ACCESS_CFG` at zero the group is bit 4 of a `Dst16b` row or bit 3 of a `Dst32b` row, and `DEST_ACCESS_CFG_remap_addrs` and `DEST_ACCESS_CFG_swizzle_32b` change which rows share a group: with `remap_addrs`, bit 5 of a `Dst16b` row or bit 4 of a `Dst32b` row; with `swizzle_32b` (which leaves `Dst16b` rows alone), bit 4 XOR bit 2 of a `Dst32b` row, or bit 5 XOR bit 2 with `remap_addrs` too. So with `swizzle_32b`, an instruction which writes an aligned group of eight `Dst32b` rows has rows in both groups of rows, and only its rows in the `SFPSTORE`'s group are lost. A Matrix Unit (FPU) instruction that reads the store's rows before the store writes reads their old contents. For example, an `SFPLOADMACRO` whose store has a delay of 7 cycles, followed by a `MOVB2D` of one row into the same half and group anywhere from zero to six instructions later, loses the `MOVB2D`'s write, and a `MOVD2B` of the store's rows in the same place moves their old contents. So a Matrix Unit (FPU) instruction or an unpack which reads or writes a half of `Dst` while a scheduled `SFPSTORE` into that half is still waiting to write reads and writes `UnpredictableValue` in every cell of that half it reads or writes, and the store then writes `UnpredictableValue`. To avoid this, a Matrix Unit (FPU) instruction or unpack which accesses that half of `Dst` should come at least 4 + Delay cycles after an `SFPLOADMACRO` whose store counts cycles, and after the `SFPNOP`s that drain a schedule which counts instructions, plus two more instructions. If the other client is on another thread, the thread that issued the `SFPLOADMACRO` drains its schedule before handing the half over, as it does for any `Dst` access. An unpack to `Dst` also meets the store from the other side: it writes `Dst` some 16 cycles after its [`UNPACR`](UNPACR_Regular.md) and claims its half only as it writes, so an `SFPLOADMACRO` issued shortly after an `UNPACR` to `Dst` takes the half first, and the unpack's write, held back for the seven cycles, can then land in the same cycle as a store with a delay of 7 cycles and be lost (with a shorter delay the store can instead write before the unpack, the reverse of their order), so if an `SFPLOADMACRO` schedules an `SFPSTORE` into a half of `Dst` that an unpack still on its way writes, every cell of the rows the unpack writes in that half, and every cell the store writes, is `UnpredictableValue`. Waiting for the unpacker before the `SFPLOADMACRO`, e.g. `STALLWAIT` with block bit B8 and condition C1 (or with block bit B1 before a `SEMPOST`, if another thread issues the `SFPLOADMACRO`), avoids this.

An access is tracked from when it starts rather than from when its instruction is issued, so an access issued just after another can start first. A `PACR` issued after a Matrix Unit (FPU) instruction, an `SFPSTORE` or a `ZEROACC` of the same thread still reads what they wrote (e.g. an `ELWADD` behind eight `ELWMUL`s, or an `SFPSTORE`, then right behind it a `PACR` of its rows), except after a move that waited behind earlier arithmetic (see [`MOVB2D`](MOVB2D.md#instruction-scheduling)) or an unpack to `Dst` (below); the rest of this paragraph is the other direction. A [`PACR`](PACR.md#blackhole) reads `Dst` a few rows at a time, each read an access of its own, and a read that finds the Vector Unit (SFPU) using its half waits until the Vector Unit stops. So a Matrix Unit (FPU) instruction, an `SFPSTORE`, a [`ZEROACC`](ZEROACC.md) or an unpack to `Dst` issued after a `PACR` can write rows of `Dst` that the `PACR` has yet to read, and once a stream of Vector Unit instructions (e.g. one replayed by [`REPLAY`](REPLAY.md)) gets to the half first, the `PACR` reads the rest of its rows only after the stream ends, seeing everything the stream wrote to them. The `PACR`'s output is then `UnpredictableValue`, and no number of instructions between the two makes this safe: a `PACR`, then an `ELWADD` into the same rows with up to 2 instructions between them packs some of the `ELWADD`'s results (with 3 or more, none); a `PACR` of 64 rows of 32-bit `Dst` data to FP32 or BFP8, then a replayed stream of `SFPLOAD`, `SFPMUL`, `SFPSTORE` over the same 64 rows, packs what the stream wrote in its last 4 rows when nothing comes between them, and in up to its last 8 rows with up to 4 instructions between them when the NoC is also writing to L1. In the other direction, an unpack to `Dst` writes its rows one after another and holds its half of `Dst` only while it writes each row, so a `PACR` issued before an [`UNPACR`](UNPACR_Regular.md) to `Dst` has finished can read the old contents of any row the unpack has yet to write, its last rows as well as its first (seen with up to 10 instructions between them, both issued from the replay buffer, not with 12 or more: e.g. an `UNPACR` of 1024 32-bit datums to `Dst`, then a `PACR` of its last 4 rows 8 instructions later packs them old). The `PACR`'s output is then `UnpredictableValue`. To reuse rows that a `PACR` reads, wait for the packer first, e.g. `STALLWAIT` with block bits B6 and B8 and condition C3, and with block bit B3 as well when an unpack to `Dst` may be the next writer; to pack rows that an unpack to `Dst` wrote, wait for the unpacker first, e.g. `STALLWAIT` with block bit B2 and condition C1. If the two instructions are on different threads, the thread that issued the first one waits before handing the rows over, e.g. `STALLWAIT` with block bit B1 before its `SEMGET` or `SEMPOST`.

A Matrix Unit (FPU) instruction pushed immediately after an `SFPSTORE`, with no instruction between them, can get to `Dst` first when the `SFPSTORE` is held back by [`SFPMAD`'s automatic stall](SFPMAD.md#instruction-scheduling) (it stores an `LReg` that an `SFPMAD` just before it writes): what the Matrix Unit (FPU) instruction reads from or writes to the `SFPSTORE`'s cells is then `UnpredictableValue` (a `MOVD2A` or `MOVD2B` moves the rows' old contents, and a `MOVA2D` writing the same rows has its result overwritten by the `SFPSTORE`). One instruction of any kind between the two (`NOP`, `SFPNOP`, `SETRWC`, `INCRWC` and `STALLWAIT` were tried) was enough in every case tried; a `STALLWAIT` with block bit B6 and condition C11 orders them regardless.

Unpacks to `Dst` and Matrix Unit (FPU) instructions share one write path into `Dst`, which the tracking of halves above doesn't cover. If an [`UNPACR`](UNPACR_Regular.md) to `Dst` writes in the same cycle as a Matrix Unit instruction writes its results, even into the other half of `Dst`, the two writes merge: the row at the bitwise OR of their two rows gets the bitwise OR of their data, and the rows they were meant to write keep their old contents (unless one of them is that row). This is `UndefinedBehavior`. So an unpack to `Dst` and Matrix Unit instructions which write `Dst` must not overlap: before an unpack to `Dst` starts, the thread that issued the Matrix Unit instructions waits for them with `STALLWAIT` condition C4 (e.g. with block bit B1 before its `SEMPOST`), and before Matrix Unit instructions follow an unpack to `Dst`, the thread that issued the unpack waits for it with condition C1. A RISCV write (to a semaphore, or to L1) isn't ordered after the Tensix instructions its thread issued earlier, so it can't take the place of that wait. For example, a math thread that ends a block of `MVMUL`s into one half of `Dst` and then lets another thread unpack partial sums into the other half, without waiting, can lose the results of its last `MVMUL`s.

So to hand a half of `Dst` that Matrix Unit (FPU) instructions wrote to a packer on another thread, that wait is all the thread needs: `STALLWAIT` with block bit B1 and condition C4 (and C11 if Vector Unit (SFPU) instructions also wrote the half), then `SEMPOST`. A `SEMPOST` behind that wait is seen only once those instructions' results are in `Dst`, so no further delay (`NOP`s or other padding) is needed, whatever the number of fidelity phases and whether `Dst` holds 16-bit or 32-bit data; the same wait before a `SEMPOST` that lets another thread unpack to `Dst` keeps the unpack's writes clear of the Matrix Unit's. With 32-bit data, the two halves are `Dst32b` rows 0 through 255 and rows 256 through 511 (`Adj32` maps row 256 to `DstBits` row 512).

Another thread's reads of rows that an unpack to `Dst` writes need the unpacker's wait too. The unpack holds its half of `Dst` only while it writes each row, so an [`SFPLOAD`](SFPLOAD.md), `MOVD2A` or `MOVD2B` from another thread can get to the half between two of its rows and read the old contents of the rows still to come (e.g. an [`UNPACR`](UNPACR_Regular.md) of 1024 FP32 datums to 32-bit `Dst` followed straight away by a `SEMPOST`, and on the other thread a `SEMWAIT` on that semaphore, then `SFPLOAD`s of the rows: up to 24 of the 64 rows read old; with four such `UNPACR`s before the `SEMPOST`, all of the last one's rows). So the thread that issued the unpack waits for it before handing the rows over: `STALLWAIT` with block bit B1 and condition C1, then `SEMPOST`. Once C1 is met, the unpack's writes are in `Dst`, and no further delay is needed. The thread that issued the unpack needs the same wait before reading the rows itself, as its own reads can also get to the half between two of the unpack's rows: an `SFPLOAD` of the last four rows pushed right behind an `UNPACR` of 1024 FP32 datums to 32-bit `Dst` (only a `SETADCXX` between them) reads their old contents, and `SFPLOAD`s of every row of an `UNPACR` of 2048 FP32 datums, first rows or last rows first, read old in its last 8 to 12 rows (4 with four `SFPNOP`s between them, none with fifteen). A read that can get to the half before the unpack has written its row this way, from either thread, gets an `UnpredictableValue`. Put `STALLWAIT` with block bits B6 and B8 and condition C1 between the `UNPACR` and an `SFPLOAD`, `MOVD2A` or `MOVD2B` of its rows.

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
  if (no_swizzle) UnsupportedFunctionality(); // No known usage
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
  if (no_swizzle) UnsupportedFunctionality(); // No known usage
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
  if (no_swizzle) UnsupportedFunctionality(); // No known usage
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
  if (no_swizzle) UnsupportedFunctionality(); // No known usage
  switch (fmt) {
  case 0: // float    Dst32b[ 512][16]
    break;
  case 1: // int32_t  Dst32b[ 512][16]
    if (no_swizzle || Value < 0x80000000) {
      // Value is Integer "32".
    } else {
      // Convert from two's complement to sign-magnitude, clamping -2**31 to -(2**31-1).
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
  if (no_swizzle) UnsupportedFunctionality(); // No known usage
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
      // Convert from two's complement to sign-magnitude, clamping -2**15 to -(2**15-1).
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
  if (no_swizzle) UnsupportedFunctionality(); // No known usage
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

On Quasar, RISCV T0 / T1 / T2 / T3 each have `Dst` mapped from `0x0081_8000` to `0x0081_FFFF`, shaped and converted by `fmt` as in the table above, through the `RISC_DEST_ACCESS_CTRL_SEC[CurrentThread]` fields of the single configuration state. Setting `fmt` to 6 or 7 is `UnsupportedFunctionality`; `no_swizzle` moves the stored bits unconverted, and with `fmt` 5 reads and writes the low eight bits of the magnitude, as `unsigned_int` does. The differences from Blackhole are:
* Every access is to one array element, whatever its width, at `Dst32b[Addr / 64][(Addr / 4) % 16]` for `fmt` 0 and 1, `Dst16b[Addr / 32][(Addr / 2) % 16]` for `fmt` 2 through 4, and `Dst16b[(Addr / 16) % 1024][Addr % 16]` for `fmt` 5, where `Addr` is the address less `0x0081_8000`. A load returns the element's value repeated to fill 32 bits, taking the bytes its address selects once rounded down to a multiple of its width: with `fmt` 3, `lw` returns the BF16 value twice and `lbu` of an odd address its high byte. A store writes the whole element from the low bits of its data, which a byte or halfword store repeats across the word: with `fmt` 4, `sb` of `0x81` stores the `int16_t` value `0x8181`. As on Blackhole, a load or store whose width is not the element's is `NonContractualBehavior`, and so is a store whose address is not a multiple of its width, which writes bytes of its data that depend on the address.
* With `fmt` 1, the element is the two halves of the `Dst32b` datum as they are stored, with bit 31 the sign and bits 30 through 0 the magnitude, not the [Integer "32" bit layout](#data-type-bit-layout); it is converted to and from two's complement as on Blackhole, clamping -2<sup>31</sup> to -(2<sup>31</sup>-1).
* With `fmt` 5, a store converts a negative value to sign-magnitude, clamping -128 to -127: `sb` of `0xFD` stores the Integer "8" value -3.
* A load of a row whose `DstRowValid` is `false` returns zero, and a store sets `DstRowValid` of the row it writes (for `Dst32b[Row]`, `DstRowValid[Adj32(Row)]`). A load with `fmt` 2 through 5 of a `Dst16b` row `r` that has bit 8 set consults `DstRowValid[(r + 256) % 1024]` rather than `DstRowValid[r]` (or, depending on which other RISCV stores to `Dst` are in flight, `DstRowValid[r]`): such a load can return zero when row `(r + 256) % 1024` is marked undefined, and the stored bits when row `r` is.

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
