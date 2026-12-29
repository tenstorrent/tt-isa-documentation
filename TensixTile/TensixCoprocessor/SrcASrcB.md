# `SrcA` and `SrcB`

Each of `SrcA` and `SrcB` can be viewed as having 2 banks of 64 rows of 16 columns of 19-bit data (20-bit on Quasar). They are best considered as a temporary staging area for Matrix Unit (FPU) computation instruction operands: load up to 64 rows into each, execute some Matrix Unit (FPU) instructions to consume those rows, load up a completely new set of up to 64 rows into either (or both), execute some Matrix Unit (FPU) instructions to consume them, rinse and repeat. The two banks allow the Unpackers to be writing to one bank while the Matrix Unit (FPU) is using the other bank. Instruction descriptions assume the following definition of `SrcA` and `SrcB`:

```c
enum class SrcClient : uint1_t {
  MatrixUnit,
  Unpackers,
};
struct {
  SrcClient AllowedClient = SrcClient::Unpackers;
  uint_t<TTArchitecture == Quasar ? 20 : 19> Rows[64][16];
  if (TTArchitecture == Quasar) {
    bool ZeroFlag[64][16];
    bool UpperZeroFlag[64][16];
    bool Packed = false;
    uint8_t Metadata[256];             // Used by SrcB only; see below
    bool MetadataWritten[256] = {};    // Used by SrcB only
    bool MetadataValid = false;        // Used by SrcB only
  }
} SrcA[2], SrcB[2];
```

Instruction descriptions use the shorthand `SrcA[Bank][Row][Column]` to mean `SrcA[Bank].Rows[Row][Column]`, and similarly for `SrcB`.

On Quasar, each datum is held in a 20-bit cell with zero flags beside it. Bits 18 through 0 of a cell hold a datum as on Wormhole and Blackhole, and bit 19 is 0, except in a bank that holds packed MXFP4_2x data. A datum whose `ZeroFlag` is set reads as +0 to the moves out of `SrcA` and `SrcB`, whatever its bits (to [`MOVA2D`](MOVA2D.md) only while `ALU_ACC_CTRL_Zero_Flag_disabled_src` is clear). `Packed` says whether the bank holds packed MXFP4_2x data: it records whether the format of the bank's last data write (an unpack or a move) was MXFP4_2x_A or MXFP4_2x_B. A packed cell holds two half datums, the lower in bits 9 through 0 with `ZeroFlag` as its flag and the upper in bits 19 through 10 with `UpperZeroFlag` (see [the bit layout](#data-type-bit-layout) below). Each `SrcB` bank also has 256 bytes of sparsity metadata, which sparse [`MVMUL`](MVMUL.md#quasar) reads and an [unpack](Unpackers/README.md#functional-model-of-an-unpack-on-quasar) of sparsity metadata writes. `MetadataWritten` says which bytes have been written since reset (the store itself has no reset), and `MetadataValid` whether the bank's metadata has been handed to the Matrix Unit; the Matrix Unit giving the bank back to the Unpackers clears it. Unpacker 0 keeps two bank numbers for the metadata (fields of `Unpacker`, below): `MetadataBank` is the bank whose metadata the next hand-over gives to the Matrix Unit, which an unpack of sparsity metadata first waits to see given back, and `MetadataStoreBank` is the bank that unpack writes. The unpack's own hand-over moves both to the other bank; [`SETDVALID`](SETDVALID.md#quasar) moves only `MetadataBank`. Unpacker 0 also keeps two values that moves into `SrcA` read, `MoveStride` and `MoveHalf` (fields of `Unpacker`, below). `MoveStride` is 1 while unpacker 0's last write of `SrcA` or `Dst` was a tilizing unpack of a 16-bit format into `SrcA`, 2 while it was another write into `SrcA` that sets the row stride, and 0 otherwise. `MoveHalf` is 0 while unpacker 0's last such write was an ordinary unpack into `SrcA` whose last row was in rows 0 through 31 of the bank, 1 when that row was in rows 32 through 63, and 2 when it is not either of those (after reset, or after a write to `Dst`, a strided, tilizing or row-stride-setting write, or a write of sparsity metadata). A move into `SrcA` reads them as unpacker 0's writes go out, not in instruction order: while an unpack of unpacker 0 (to either bank, issued by any thread) may still be running, the move can see them as that unpack leaves them, as the one before it left them, or partway through it, and is `UndefinedBehavior` unless all of these give it the same rows and, for a packed move, the same half. In one thread, a [`STALLWAIT`](STALLWAIT.md#quasar) with condition C1 and block bit B6 between them orders them; between two threads, the unpacking thread's `STALLWAIT` followed by a [`SEMPOST`](SEMPOST.md) that the moving thread waits for with [`SEMWAIT`](SEMWAIT.md) before the move.

The functional units capable of accessing `SrcA` and `SrcB` all keep one bit of state for tracking which bank they're currently using (`SrcBank` below, for the Unpackers). Unpacker 0 also remembers whether the most recent [`UNPACR`](UNPACR_Regular.md) it executed wrote to `Dst` rather than `SrcA`. Each Unpacker has a row pointer per thread, which [`UNPACR`](UNPACR_Regular.md) adds to the row it writes in `SrcB` (and in `SrcA` when `SRCA_SET_SetOvrdWithAddr` is clear), and on Wormhole it remembers which thread's `UNPACR` most recently wrote datums through it:
```c
struct {
  uint1_t SrcABank = 0;
  uint1_t SrcBBank = 0;
  uint6_t LastSrcARowAddr; // Wormhole only; see SHIFTXA
  bool UsedDst32b = false; // Wormhole and Blackhole; see DstLow in MatrixUnitArithmetic
  if (TTArchitecture == Quasar) {
    bool Fp32LowBits = false; // ALU_ACC_CTRL_Fp32_enabled as the last arithmetic instruction read it; see GMPOOL
  }
} MatrixUnit;

struct Unpacker {
  uint1_t SrcBank = 0;              // Unpackers[0]'s is for SrcA, Unpackers[1]'s for SrcB
  bool WroteDst = false;            // Used by Unpackers[0] only
  uint6_t SrcRow[3] = {0, 0, 0};    // Indexed by thread
  uint2_t WriteThread = 0;          // Wormhole only
  uint4_t LastOutDataFormat = FP32; // Blackhole only; see "Implied data format" below
  uint2_t SrcBGateQuarter = 0;      // Blackhole, Unpackers[1] only; see below
  bool SrcBGateMoved = false;       // Blackhole, Unpackers[1] only; see below
  bool LastAllDatumsAreZero = false; // Wormhole and Blackhole; see UNPACR's "Instruction scheduling"
  if (TTArchitecture == Quasar) {
    uint2_t MoveStride = 0;         // Used by Unpackers[0] only; see above
    uint2_t MoveHalf = 2;           // Used by Unpackers[0] only; see above
    uint1_t MetadataBank = 0;       // Used by Unpackers[0] only; see above
    uint1_t MetadataStoreBank = 0;  // Used by Unpackers[0] only; see above
    bool ClearZeroFlagsDisabled = false; // Used by Unpackers[0] only; see ZEROSRC
  }
};
Unpacker Unpackers[2];
```

When a bank is given to the Matrix Unit, by `UNPACR` with `FlipSrc`, by the set-dvalid form of [`UNPACR_NOP`](UNPACR_NOP.md#giving-a-bank-to-the-matrix-unit) or by [`SETDVALID`](SETDVALID.md), the row pointer that goes back to `SRCA_SET_Base` or `SRCB_SET_Base` (times 16) is, on Wormhole, that of `WriteThread`, read from `WriteThread`'s `ThreadConfig`, whichever thread gives the bank. For `UNPACR` with `FlipSrc` that is the issuing thread; for `UNPACR_NOP` or `SETDVALID` issued by a thread other than the one that last unpacked, the issuing thread's own row pointer is left as it is. This matters only when a thread's `SRCA_SET_Base` or `SRCB_SET_Base` is nonzero. On Blackhole, a bank given by an [`UNPACR_NOP`](UNPACR_NOP.md#functional-model-blackhole) leaves every row pointer as it is.

On Wormhole and Blackhole, an `UNPACR` with `FlipSrc` gives its bank only when the unpacker finishes it, after everything the thread gave that unpacker before it. So a Matrix Unit (FPU) instruction that waits for that bank (one that reads it, such as [`MOVA2D`](MOVA2D.md), [`MOVB2D`](MOVB2D.md) or [`ELWADD`](ELWADD.md)) comes after all of the thread's work on that unpacker, if that `UNPACR` was the thread's last instruction on the unpacker: where a scheduling rule asks the thread to wait for the unpacker (condition C1 or C2), such an instruction of the same thread does that too, and so does any later instruction (`BankWaitedFor`, [below](#instruction-scheduling)). Such an instruction waits for the bank the Matrix Unit is on, though: if the Matrix Unit still has a bank given to it earlier and not yet given back, it uses that bank without waiting, so this holds only when the Matrix Unit has given back every bank given to it before (`GivesNextBank`).

### Hardware bug: `SrcB` clock gating on Blackhole

On Blackhole, each group of 16 rows of a `SrcB` bank is clock gated, and its clock runs for a write by unpacker 1 only when the unpacker says that group is being written. It names the group of the row the [`UNPACR`](UNPACR_Regular.md) asks for before the row pointer is added (group 0 only while `Unpackers[1].SrcBGateQuarter` is 0), and group `SrcBGateQuarter`; for the last write of an `UNPACR` with `Unpack_Src_Reg_Set_Upd` it names only group `SrcBGateQuarter`. `SrcBGateQuarter` is a count of its own that only `UNPACR` with `Unpack_Src_Reg_Set_Upd` changes: it steps as the row pointer does, and goes back to `SRCB_SET_Base` with `FlipSrc`. A bank given to the Matrix Unit without `Unpack_Src_Reg_Set_Upd` moves the row pointer back to `SRCB_SET_Base` times 16 but leaves `SrcBGateQuarter`. A new `SrcBGateQuarter` reaches the clock gating a few cycles late, so the first writes of the next `UNPACR` on unpacker 1 can go by the old one (`SrcBGateMoved`). The unpacker writes rows in bursts, and a write names the group of its burst's first row, so the rows of a burst that crosses into the next group of 16 rows go to a group that wasn't named. A write whose group is not named is lost, unless that group's clock is still running from a recent write, so the functional model of `UNPACR` gives such writes an `UnpredictableValue`. A write lands for certain only when its burst stays in one group of 16 rows, and either the row pointer and `SrcBGateQuarter` are both 0 and `Unpack_Src_Reg_Set_Upd` is clear, or the row it asks for is below 16 and the row pointer is `SrcBGateQuarter` times 16, and in either case the previous `UNPACR` on unpacker 1 did not change `SrcBGateQuarter`. A nonzero `SRCB_SET_Base` puts the row pointer away from 0 once a bank is given to the Matrix Unit, so it meets the bug too. Software that leaves `Unpack_Src_Reg_Set_Upd` clear and `SRCB_SET_Base` at 0, and starts each `UNPACR` to `SrcB` on a burst boundary, never meets the bug.

### Hardware bug: giving `SrcA` to the Matrix Unit after an `UNPACR` to `Dst`

On both Wormhole and Blackhole, while `Unpackers[0].WroteDst` is `true`, giving a `SrcA` bank to the Matrix Unit (FPU) is `UndefinedBehavior` for some of the ways of giving it:

| Giving `SrcA` to the Matrix Unit by | Chips | While `WroteDst` is `true` |
|---|---|---|
| `UNPACR` to `Dst` with `FlipSrc` set | Wormhole, Blackhole | `UndefinedBehavior`, always: it sets `WroteDst` before giving the bank |
| `UNPACR` to `SrcA` with `FlipSrc` set | Wormhole, Blackhole | Fine: it sets `WroteDst` to `false` before giving the bank |
| The set-dvalid form of [`UNPACR_NOP`](UNPACR_NOP.md#giving-a-bank-to-the-matrix-unit) (mode 7) | Wormhole | `UndefinedBehavior` |
| The `UNPACR_NOP` flavor that sets data valid without clearing anything (clear-to-one with clear-to-one format 3) | Blackhole | `UndefinedBehavior` |
| An `UNPACR_NOP` that clears the unpacker's `SrcA` bank and gives it to the Matrix Unit in one instruction | Blackhole | Fine: it needs no `UNPACR` to `SrcA` before it |
| [`SETDVALID`](SETDVALID.md) with its `SrcA` bit set | Wormhole, Blackhole | `UndefinedBehavior` |

The hardware keeps two copies of `Unpackers[0].SrcBank`: one picks the bank that `UNPACR` writes datums to, and the other picks the bank whose `AllowedClient` the Unpackers wait on and hand to the Matrix Unit. Giving a bank to the Matrix Unit normally flips both copies, but the `UndefinedBehavior` cases above flip only the second one. The two copies then point at different banks: subsequent unpacks write their datums into the bank that the Matrix Unit owns (possibly while it is reading it), and the bank they give to the Matrix Unit holds stale data. A second such event flips the second copy back, and `CLEARDVALID` with its reset bit set zeroes both copies; neither changes `WroteDst`. Only `UNPACR` on unpacker 0 changes `WroteDst`, so it carries over from one kernel to the next.

To avoid the bug, software executes one `UNPACR` to `SrcA` after the last `UNPACR` to `Dst` and before giving `SrcA` to the Matrix Unit by `UNPACR_NOP` or `SETDVALID`. That `UNPACR` need not give the bank to the Matrix Unit, but it is an ordinary `UNPACR` to `SrcA` in every other respect (it writes its datums into the unpacker's `SrcA` bank, and every rule for `UNPACR` to `SrcA` applies to it).

### Hardware bug: back-to-back `UNPACR` to `Dst` and to `SrcA` on Blackhole

On Blackhole, unpacker 0 can start writing the datums of one [`UNPACR`](UNPACR_Regular.md) in the cycle right after it writes the last datums of the previous one. When one of the two writes to `Dst` and the other to `SrcA`, the switch between the two takes effect one cycle late:

| `UNPACR` to | Followed at once by an `UNPACR` to | Result |
|---|---|---|
| `Dst` | `SrcA` | Besides the datums the second `UNPACR` writes, some rows of the `SrcA` bank it writes to (`Unpackers[0].SrcBank`) are overwritten with values that are not datums (four rows, in the cases seen). The datums written to `Dst` are correct. |
| `SrcA` | `Dst` | The last group of datums the first `UNPACR` writes (four rows, for 16-bit output formats) is not written; those positions of `SrcA` keep their previous values. |

Whether two `UNPACR`s come that close depends on how fast they reach the unpacker and on how many datums the first one writes: it has been seen when both come from a [`REPLAY`](REPLAY.md) buffer and the first writes more than one group of 64 datums, and not when each `UNPACR` is pushed by a RISCV store. `NOP`s between the two do not avoid it: depending on the length of the first `UNPACR`, adding `NOP`s can turn a sequence that was safe into one that is not.

To avoid the bug, when consecutive `UNPACR`s on unpacker 0 differ in whether they write to `Dst`, software puts a [`STALLWAIT`](STALLWAIT.md) between them that blocks unpacker instructions (block bit B3) until the thread has no instruction left in unpacker 0 (condition C1). This includes the `UNPACR` to `SrcA` that avoids the bug in the previous section, when it comes right after the last `UNPACR` to `Dst`. `STALLWAIT` sees only the issuing thread's instructions: if the two `UNPACR`s come from different threads, the first thread waits on C1 before it lets the second go ahead.

### Hardware bug: the first `SrcB` read after an unpack on Quasar

On Quasar, the first Matrix Unit (FPU) instruction to read a `SrcB` bank after an unpack gives that bank to the Matrix Unit can read some of the unpack's datums with their new sign and mantissa but the exponent they had before. It happens only if that instruction was already waiting for the bank when the unpack gave it over, and only to datums the instruction reads from the unpacker's last write into the bank:

| Unpack | Datums affected |
|---|---|
| From a 16-bit format in L1 | Rows 12 to 15 of a face, or rows 60 to 63 of a tile |
| From a 32-bit format in L1 | Rows 14 and 15 of a face, or rows 62 and 63 of a tile |
| From an MX format | Rows 8 to 15 of a face, or rows 56 to 63 of a tile (with `MXFP4_2x_A` or `MXFP4_2x_B`, the upper halves of rows 24 to 31) |
| [`UNPACR_TILIZE`](UNPACR_TILIZE.md), which gives the bank over with the last of its writes | Rows 46, 47, 62 and 63 from a 16-bit format in L1, or rows 62 and 63 from a 32-bit one |
| One that does not write its datums in L1 order (with `TRANSPOSE`, with a set stride, or a strided form) | Not described here; any datum it wrote can be |

Any instruction reading `SrcB` can be that first instruction: [`MOVB2D`](MOVB2D.md), [`MOVB2A`](MOVB2A.md), [`MVMUL`](MVMUL.md), [`GAPOOL`](GAPOOL.md), [`GMPOOL`](GMPOOL.md), [`ELWADD`](ELWADD.md), `ELWSUB`, [`ELWMUL`](ELWMUL.md), their `DI` forms and [`SHIFTXB`](SHIFTXB.md), from any thread. A later instruction, even the one right after it, reads the datums the unpack wrote, and so does a first instruction whose rows miss the last write. The first instruction can also be the one right after the [`CLEARDVALID`](CLEARDVALID.md), or the [`SETRWC`](SETRWC.md) that clears data-valid bits, that gives the bank back to the Unpackers and moves the Matrix Unit on to the bank the unpack is filling. `SrcA` is affected only in that case: a Matrix Unit instruction reading `SrcA` with no instruction between it and a `CLEARDVALID` or `SETRWC` that moves the Matrix Unit to the next `SrcA` bank can read that bank's datums from the unpacker's last write (as in the table) with the exponent they had before. Because whether the instruction was waiting is a matter of timing, the datums it reads from the last write are each an `UnpredictableValue()`: the datum the unpack wrote, or that datum with the bank's old exponent.

The number of instructions between the unpack and the read does not bound the hazard: a `NOP` leaves the instruction buffer without reaching a unit, and `SFPNOP`s go by while the unpack is still writing, so 12 `NOP`s or 8 `SFPNOP`s after a face unpack, and 16 `NOP`s or 24 `SFPNOP`s after a tile unpack, have still been seen to read old exponents. What decides is whether the read reaches the bank before or after the unpack gives it over, so a reader on another thread is exposed whenever the Matrix Unit catches up with the unpacker.

To avoid the bug, before the first Matrix Unit instruction that reads a `SrcB` bank an unpack has just given it, the reading thread issues a [`STALLWAIT`](STALLWAIT.md#quasar) with condition C14 (index 18, the Matrix Unit's `SrcB` bank not yet given to it) and block bit B6. After a `CLEARDVALID` or `SETRWC` that moves the Matrix Unit to the next `SrcA` bank, the `STALLWAIT` with condition C13 (index 17) and block bit B6 goes between it and the next Matrix Unit instruction that reads `SrcA`. Adding `NOP`s or `SFPNOP`s does not avoid it.

## Instruction scheduling

On Wormhole and Blackhole, the scheduling rules of instructions that clear or give a bank behind an `UNPACR`, such as [`SETDVALID`'s](SETDVALID.md#instruction-scheduling) and [`ZEROSRC`'s](ZEROSRC.md#instruction-scheduling), are functions over the Wait Gate's [instruction history](WaitGate.md#instruction-history) that return a `SrcRace`. `UnpackerWaitedFor` says when the Unpacker has finished an earlier instruction: after a wait on its condition, or, as above, after an instruction that waits for the bank an `UNPACR` with `FlipSrc` gave.

```c
enum SrcRace : uint3_t {
  InOrder,                  // As if Earlier finished before Later started
  EarlierUnpredictable,     // Every datum the UNPACR Earlier writes is UnpredictableValue, in whichever bank it lands
  RaceUndefined,            // UndefinedBehavior: which of the two takes effect first depends on timing
  LaterUnpredictable,       // Datums Later reads from Src are UnpredictableValue
  LaterWritesUnpredictable, // Every datum the UNPACR Later writes, to Dst or to Src, is UnpredictableValue
  BanksUnpredictable,       // Every datum of both banks of each register either clears is UnpredictableValue
};

// Whether Insn is an instruction for Unpacker U: an UNPACR (one to Dst is unpacker 0's), UNPACR_NOP or SETDVALID.
bool OnUnpacker(const IssuedInstruction& Insn, uint32_t U) {
  return (BlockMaskBits(Insn.Opcode) == 0x009 || Insn.Opcode == SETDVALID) &&
         (Insn.Srcs.Bit[U] || (U == 0 && Insn.Client == Unpacker));
}

// Whether Give's thread issued no instruction for Unpacker U after Give and before Insn.
bool NothingForUnpackerBetween(const IssuedInstruction& Give, uint32_t U, const IssuedInstruction& Insn) {
  for (const auto& Other : Issued[Give.Thread]) {
    if (Other.Index > Give.Index && Other.Index < Insn.Index && OnUnpacker(Other, U)) {
      return false;
    }
  }
  return true;
}

// Whether Insn waits for the Matrix Unit to have the bank of Unpacker U's Src that Give gave it: Insn is a Matrix Unit
// instruction that reads that Src, or a STALLWAIT on that bank's condition holds it, and nothing for U comes between
// Give and that instruction or STALLWAIT.
bool WaitsForBank(const IssuedInstruction& Give, uint32_t U, const IssuedInstruction& Insn) {
  if (Insn.Client == MatrixUnit && Insn.Srcs.Bit[U] && NothingForUnpackerBetween(Give, U, Insn)) {
    return true;
  }
  for (const auto& Wait : Issued[Give.Thread]) {
    if (Wait.Index > Give.Index && Wait.Index < Insn.Index && Wait.Opcode == STALLWAIT &&
        Wait.ConditionMask.Bit[TTArchitecture == Wormhole ? 10 + U : 7 + U] && Holds(Wait, Insn) &&
        NothingForUnpackerBetween(Give, U, Wait)) {
      return true;
    }
  }
  return false;
}

// Whether Insn gives Unpacker U's bank to the Matrix Unit: an UNPACR with FlipSrc, an UNPACR_NOP that gives it, or
// SETDVALID.
bool GivesBank(const IssuedInstruction& Insn, uint32_t U) {
  return OnUnpacker(Insn, U) && (Insn.FlipSrc || Insn.GivesSrc || Insn.Opcode == SETDVALID);
}

// Whether the give P of a bank of Unpacker U's Src is followed, up to and including Give, by another give of that Src
// from its thread with no bank of it given back between them, so that the Matrix Unit may still have P's bank when
// Give's thread waits for Give's.
bool GivenAgainBeforeGivenBack(const IssuedInstruction& P, uint32_t U, const IssuedInstruction& Give) {
  return NothingGivenBackBetween(P, U, Give) ||
         Any(Between(P, Give), Q => GivesBank(Q, U) && NothingGivenBackBetween(P, U, Q));
}

// Whether the bank Give gives the Matrix Unit must be the next one the Matrix Unit waits for, not an earlier bank it
// may still have: no other thread gives a bank of Unpacker U's Src, and Give's thread gave one back between each two
// of its gives of one up to Give.
bool GivesNextBank(const IssuedInstruction& Give, uint32_t U) {
  return !Any(AllIssued(), Other => Other.Thread != Give.Thread && GivesBank(Other, U)) &&
         !Any(Before(Give), P => GivesBank(P, U) && GivenAgainBeforeGivenBack(P, U, Give));
}

// Whether, with or after Earlier (an instruction for an Unpacker), its thread gave that Unpacker's bank to the Matrix
// Unit by an UNPACR with FlipSrc, and Later is or comes after an instruction that waits for the Matrix Unit to have
// that bank: the bank is given once the Unpacker has finished Earlier. Such an instruction waits for the Matrix Unit's
// current bank, which is the one the UNPACR gives only when GivesNextBank says so.
bool BankWaitedFor(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  if (Earlier.Thread != Later.Thread) {
    return false;
  }
  for (uint32_t U = 0; U < 2; ++U) {
    for (const auto& Give : Issued[Later.Thread]) {
      if (OnUnpacker(Earlier, U) && Give.Index >= Earlier.Index && Give.Index < Later.Index && Give.FlipSrc &&
          OnUnpacker(Give, U) && GivesNextBank(Give, U)) {
        for (const auto& Insn : Issued[Later.Thread]) {
          if (Insn.Index > Give.Index && Insn.Index <= Later.Index && WaitsForBank(Give, U, Insn)) {
            return true;
          }
        }
      }
    }
  }
  return false;
}

// Whether the Unpacker that Earlier is for has finished it before Later: waited for as WaitedFor says on that
// Unpacker's condition (C1 for unpacker 0, C2 for unpacker 1), or as BankWaitedFor says.
bool UnpackerWaitedFor(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  return (OnUnpacker(Earlier, 0) && WaitedFor(Earlier, 1, Later)) ||
         (OnUnpacker(Earlier, 1) && WaitedFor(Earlier, 2, Later)) || BankWaitedFor(Earlier, Later);
}

// Whether Earlier and Later are UNPACRs on one unpacker and Later's thread issued another UNPACR on that
// unpacker between them.
bool UNPACRBetween(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  if (Earlier.Thread != Later.Thread || Earlier.Opcode != UNPACR || Later.Opcode != UNPACR ||
      Earlier.Srcs.Bit[1] != Later.Srcs.Bit[1]) {
    return false;
  }
  for (const auto& Insn : Issued[Later.Thread]) {
    if (Insn.Index > Earlier.Index && Insn.Index < Later.Index && Insn.Opcode == UNPACR &&
        Insn.Srcs.Bit[1] == Earlier.Srcs.Bit[1]) {
      return true;
    }
  }
  return false;
}

// Whether Later's thread issued an UNPACR_NOP clear of Earlier's Src after Earlier and before Later: on Wormhole a
// clear comes after every write of the unpacker's earlier UNPACRs (UNPACR_NOP.md).
bool ClearBetween(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  return Earlier.Thread == Later.Thread &&
         Any(Between(Earlier, Later), I => I.ClearsSrc && (I.Srcs & Earlier.Srcs) != 0);
}
```

A release of a `Src` bank that doesn't wait for it ([`CLEARDVALID`](CLEARDVALID.md#ordering-after-an-unpacr-that-gives-the-same-bank), or the flip bits of [`SETRWC`](SETRWC.md)) races the give of that bank, by an `UNPACR` with `FlipSrc` or an `UNPACR_NOP`, until the bank has arrived: `GiveWaitedFor`. On Quasar, for a give by an `UNPACR_NOP` (`Give.GivesSrc`), a `STALLWAIT` on the Matrix Unit's bank condition (C13 for `SrcA`, C14 for `SrcB`) that holds the release counts in place of one on the Unpacker's condition, with no other thread's give-back since the give: the `UNPACR_NOP` gives the bank a few cycles after it executes, so the Unpacker's condition can be met before the bank is the Matrix Unit's ([`CLEARDVALID`](CLEARDVALID.md#ordering-after-an-unpacr-that-gives-the-same-bank)). Another thread's give-back of a bank of that `Src` counts against the bank having arrived unless that thread issued it before the give (or the instruction that read the bank) or after the release, as `IssuedAfter` says.

```c
// Whether Later's thread gave back no bank of Src U after Earlier and before Later.
bool NothingGivenBackBetween(const IssuedInstruction& Earlier, uint32_t U, const IssuedInstruction& Later) {
  for (const auto& Other : Issued[Later.Thread]) {
    if (Other.Index > Earlier.Index && Other.Index < Later.Index && Other.GivesBack.Bit[U]) {
      return false;
    }
  }
  return true;
}

// Whether no thread but Later's gave a bank of Src U back in an instruction issued neither before Since (as IssuedAfter
// says) nor after Later: when another thread's give-back takes effect isn't known, so it may come between them.
bool NoOtherThreadGaveBack(const IssuedInstruction& Since, uint32_t U, const IssuedInstruction& Later) {
  for (const auto& Thread : Issued) {
    for (const auto& Other : Thread) {
      if (Other.Thread != Later.Thread && Other.GivesBack.Bit[U] && !IssuedAfter(Since, Other) &&
          !IssuedAfter(Other, Later)) {
        return false;
      }
    }
  }
  return true;
}

// Whether the bank that Give (an UNPACR with FlipSrc, or an UNPACR_NOP that gives a bank) gave the Matrix Unit has
// arrived before Later: waited for as WaitedFor says on that Unpacker's condition (C1, or C2 for SrcB), or, on Quasar
// for an UNPACR_NOP give, on the Matrix Unit's bank condition (C13 for SrcA, C14 for SrcB) instead, or after Give,
// Later's thread issued a Matrix Unit instruction that reads that Src and gives none of its banks back, and gave none
// back between that instruction and Later; either way with no other thread's give-back of that Src since the give (or
// that instruction) as NoOtherThreadGaveBack says.
bool GiveWaitedFor(const IssuedInstruction& Give, const IssuedInstruction& Later) {
  for (uint32_t U = 0; U < 2; ++U) {
    if (!OnUnpacker(Give, U)) {
      continue;
    }
    if (!(TTArchitecture == Quasar && Give.GivesSrc) && WaitedFor(Give, 1 + U, Later) &&
        NoOtherThreadGaveBack(Give, U, Later)) {
      return true;
    }
    if (TTArchitecture == Quasar && Give.GivesSrc &&
        WaitedFor(Give, 13 + U, Later) && NoOtherThreadGaveBack(Give, U, Later)) {
      return true;
    }
    for (const auto& Read : Issued[Later.Thread]) {
      if (Read.Index < Later.Index && IssuedAfter(Read, Give) && Read.Client == MatrixUnit && Read.Srcs.Bit[U] &&
          !Read.GivesBack.Bit[U] && NothingGivenBackBetween(Read, U, Later) && NoOtherThreadGaveBack(Read, U, Later)) {
        return true;
      }
    }
  }
  return false;
}
```

[`MOVD2A`](MOVD2A.md), [`MOVD2B`](MOVD2B.md) and [`MOVB2A`](MOVB2A.md) write the Matrix Unit's bank of their `Src` without waiting for the Matrix Unit to have it, so while the Unpackers still own that bank, they race an [`UNPACR`](UNPACR_Regular.md) into it or an [`UNPACR_NOP`](UNPACR_NOP.md#clearing-srca-or-srcb) that clears it, in either order and whichever rows each writes. `SrcMoveAfterUnpack` (the move later) and `UnpackAfterSrcMove` (the move earlier) say when the two are ordered: after the Matrix Unit has the bank (`MatrixUnitHasBank`), or, with the move later and the Unpacker's instruction from another thread, once that thread has waited for the Unpacker to finish it (`STALLWAIT` condition C1, or C2 for `SrcB`) before signalling the move's thread. A [`STALLWAIT`](STALLWAIT.md) on the Matrix Unit finishing (C7, or C4 on Blackhole) doesn't order them. Another thread's give-back of a bank of that `Src` counts against the Matrix Unit having it unless that thread issued it before the wait or after the move, as `IssuedAfter` says.

```c
// Whether the Matrix Unit has the bank that Move (a MOVD2A, MOVD2B or MOVB2A) writes: before Move, its thread issued a
// Matrix Unit instruction that reads that Src and gives none of its banks back, or a STALLWAIT on that bank's
// condition that holds Move, and gave none of that Src's banks back after it, nor did another thread
// (NoOtherThreadGaveBack).
bool MatrixUnitHasBank(const IssuedInstruction& Move) {
  for (uint32_t U = 0; U < 2; ++U) {
    for (const auto& Wait : Issued[Move.Thread]) {
      if (Move.MoveSrcs.Bit[U] && Wait.Index < Move.Index && NothingGivenBackBetween(Wait, U, Move) &&
          NoOtherThreadGaveBack(Wait, U, Move) &&
          ((Wait.Client == MatrixUnit && Wait.Srcs.Bit[U] && !Wait.GivesBack.Bit[U]) ||
           (Wait.Opcode == STALLWAIT && Wait.ConditionMask.Bit[TTArchitecture == Wormhole ? 10 + U : 7 + U] &&
            Holds(Wait, Move)))) {
        return true;
      }
    }
  }
  return false;
}

SrcRace SrcMoveAfterUnpack(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  if ((Earlier.Opcode == UNPACR || Earlier.ClearsSrc) && Later.Opcode in {MOVD2A, MOVD2B, MOVB2A} &&
      (Earlier.Srcs & Later.MoveSrcs) != 0 && !(UnpackerWaitedFor(Earlier, Later) && Earlier.Thread != Later.Thread) &&
      !MatrixUnitHasBank(Later)) {
    return RaceUndefined;
  }
  return InOrder;
}

SrcRace UnpackAfterSrcMove(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  if (Earlier.Opcode in {MOVD2A, MOVD2B, MOVB2A} && (Later.Opcode == UNPACR || Later.ClearsSrc) &&
      (Earlier.MoveSrcs & Later.Srcs) != 0 && !MatrixUnitHasBank(Earlier)) {
    return RaceUndefined;
  }
  return InOrder;
}
```

On Quasar, the [stale exponents](#hardware-bug-the-first-srcb-read-after-an-unpack-on-quasar) above are a rule of the same kind: `SrcReadAfterHandOver` returns `LaterUnpredictable` for a Matrix Unit instruction (`Later`) that may read them. After a `CLEARDVALID` or `SETRWC` (`Earlier`) that gives `SrcA`'s bank back, that is a read of `SrcA` with no instruction between the two in its thread, or a read on another thread unless the clearing thread waited with a `STALLWAIT` on C13 before signalling it (`WaitedFor`). After an unpack with `SetDatValid`, an `UNPACR_NOP` or a `SETDVALID` (`Earlier`) that gives a `SrcB` bank to the Matrix Unit, it is a read of `SrcB` however long after, unless the reader's thread, after the give as `IssuedAfter` says, waited with a `STALLWAIT` on C14 that holds the read or read `SrcB` itself, and no bank of `SrcB` was given back since (`SawGivenBank`). The function counts every datum the read takes from that `Src`, not only those from the unpacker's last write, and takes every give as the one that gave the bank the read takes, as the history doesn't say which bank each instruction uses. A `STALLWAIT` on C14 latched before another thread's give, with no `SrcB` bank the Matrix Unit's yet, also avoids the bug: it waits for that give, and the read behind it has been seen to read every datum the unpack wrote. The function still asks for a wait issued after the give, as the history doesn't say whether a bank was the Matrix Unit's when the wait was latched.

```c
// Whether, after Give, Later's thread waited for the Matrix Unit to have its bank of Src U (Quasar: a STALLWAIT on C13,
// or C14 for SrcB, that holds Later) or read Src U with a Matrix Unit instruction that gives none of its banks back,
// and gave none of that Src's banks back from then until Later, nor did another thread (NoOtherThreadGaveBack).
bool SawGivenBank(const IssuedInstruction& Give, uint32_t U, const IssuedInstruction& Later) {
  for (const auto& Insn : Issued[Later.Thread]) {
    if (Insn.Index < Later.Index && IssuedAfter(Insn, Give) && NothingGivenBackBetween(Insn, U, Later) &&
        NoOtherThreadGaveBack(Insn, U, Later) &&
        ((Insn.Client == MatrixUnit && Insn.Srcs.Bit[U] && !Insn.GivesBack.Bit[U]) ||
         (Insn.Opcode == STALLWAIT && Insn.ConditionMask.Bit[13 + U] && Holds(Insn, Later)))) {
      return true;
    }
  }
  return false;
}

SrcRace SrcReadAfterHandOver(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  if (TTArchitecture == Quasar) {
    if (Earlier.Opcode in {CLEARDVALID, SETRWC} && Earlier.GivesBack.Bit[0] && Later.Client == MatrixUnit &&
        Later.Srcs.Bit[0] && InstructionsBetween(Earlier, Later) < 1 && !WaitedFor(Earlier, 13, Later)) {
      return LaterUnpredictable;
    }
    if (Earlier.Srcs.Bit[1] && (Earlier.FlipSrc || Earlier.GivesSrc || Earlier.Opcode == SETDVALID) &&
        Later.Client == MatrixUnit && Later.Srcs.Bit[1] && !SawGivenBank(Earlier, 1, Later)) {
      return LaterUnpredictable;
    }
  }
  return InOrder;
}
```

## Implied data format

On Blackhole, each `SrcA` and `SrcB` bank can carry an "implied" data format which (when enabled) overrides the configured `SrcAFmt` / `SrcBFmt` for Matrix Unit (FPU) instructions consuming that bank. The implied format is written by the Unpackers as part of populating a bank.

```c
uint_t<TTArchitecture == Quasar ? 8 : 4> ImpliedSrcAFmt[2]; // Indexed by SrcA bank.
uint_t<TTArchitecture == Quasar ? 8 : 4> ImpliedSrcBFmt[2]; // Indexed by SrcB bank.
```

Quasar also has implied formats: there they are 8-bit format codes, read the same way, and each is the format of the unpack that last gave its bank to the Matrix Unit, or of a later [`UNPACR_NOP`](UNPACR_NOP.md#quasar) clear with `SetDvalid` of either bank, which records its format for both. The rules below for how they are written are Blackhole's.

On Quasar, every bank's implied format is `FP32` out of reset, and an [`UNPACR_NOP`](UNPACR_NOP.md) that only gives a bank leaves it unchanged. `FP32` is not a format [`MOVD2B`](MOVD2B.md) or [`MOVB2D`](MOVB2D.md) supports, and under implied formats both read the `SrcB` bank's (`MOVB2D` in place of `SrcA`'s too). So a `Dst`-to-`Dst` move through a `SrcB` bank no unpack has written, such as a transpose (`MOVD2B` with `Transpose`, then `MOVB2D`), first either sets `DISABLE_IMPLIED_SRCA_FMT_Base` and `DISABLE_IMPLIED_SRCB_FMT_Base` with the configured `SrcA` and `SrcB` formats the `Dst` data's, or gives the bank with an `UNPACR_NOP` that clears it and sets its data valid, under an unpacker 1 output format the `Dst` data's. Whether `SrcA`'s bank has a format does not matter.

Matrix Unit (FPU) instructions read the implied format in place of the configured format when the corresponding `ThreadConfig.DISABLE_IMPLIED_SRCA_FMT_Base` (for `SrcA`) or `ThreadConfig.DISABLE_IMPLIED_SRCB_FMT_Base` (for `SrcB`) bit is `false`. This mechanism does not exist on Wormhole; the configured format is always used there.

Each unpacker also remembers, in `Unpackers[i].LastOutDataFormat`, the output data format of the most recent [`UNPACR`](UNPACR_Regular.md) it executed, whether that `UNPACR` wrote `SrcA`, `SrcB` or `Dst`, and whether or not it gave a bank to the Matrix Unit.

A bank's implied format is written when the bank is given to the Matrix Unit (FPU):
* By `UNPACR` with `FlipSrc`: that `UNPACR`'s output data format.
* By an [`UNPACR_NOP`](UNPACR_NOP.md#functional-model-blackhole) that clears the bank and gives it: the unpacker's configured output data format at that `UNPACR_NOP`, or its configured input data format when that is BFP4, BFP4a, BFP2 or BFP2a.
* By the `UNPACR_NOP` flavor that only gives the bank (clear-to-one with clear-to-one format 3): `LastOutDataFormat` of that unpacker.
* By [`SETDVALID`](SETDVALID.md) (`NonContractualBehavior` on Blackhole): `LastOutDataFormat` of that unpacker, as for the `UNPACR_NOP` flavor above. `SETDVALID` does not wait for an `UNPACR` already sent to the unpacker to finish, though, and if one is still running the format is an `UnpredictableValue()`: that `UNPACR`'s or the previous one's.

So the format given with a bank by `SETDVALID` or the give-only `UNPACR_NOP` comes from whichever `UNPACR` that unpacker ran last, not from the bank's own data: a later change to the configured formats, an `UNPACR_NOP` that clears the bank, or an earlier `UNPACR` to the same bank doesn't affect it. [`CLEARDVALID`](CLEARDVALID.md) with its reset bit sets every bank's implied format to `FP32` and leaves `LastOutDataFormat` alone.

## Data types

Each datum in `SrcA` or `SrcB` is up to 19 bits wide, holding one of:
* **TF32 (1 sign bit, 8 bit exponent, 10 bit mantissa)**. FP32 can be converted to TF32, though the conversion involves throwing away the low 13 bits of mantissa.
* **BF16 (1 sign bit, 8 bit exponent, 7 bit mantissa)**. Unpackers can convert BFP8 / BFP4 / BFP2 to BF16, exactly for magnitudes of at least 2<sup>-126</sup>. Internally, this type is overlaid onto TF32, with the three least significant bits of the TF32 mantissa set to zero.
* **FP16 (1 sign bit, 5 bit exponent, 10 bit mantissa)**. Unpackers can convert FP8 (1 sign bit, 5 bit exponent, 2 bit mantissa) to FP16 exactly. They can also convert BFP8a / BFP4a / BFP2a to FP16, exactly for magnitudes of at least 2<sup>-14</sup>. On Blackhole, the FP8 datums whose bits other than the sign are all ones, the BFP8a / BFP4a / BFP2a negative zero, and BFP8a / BFP4a / BFP2a datums whose magnitude bits are all ones under a block exponent of 31 are exceptions; the exact conversions are in [`UNPACR`'s functional model](UNPACR_Regular.md#functional-model).
* **Integer "8" (1 sign bit, 10 bit magnitude)**. The range of this type is -1023 through +1023, albeit the majority of hardware conversions to/from this type involve a range of -127 through +127 or 0 through 255. Internally, this type is overlaid onto FP16, using a fixed raw exponent of 16 (or sometimes a raw exponent of 0 when the magnitude is zero).
* **Integer "16" (1 sign bit, 15 bit magnitude)**. This type is intended only for opaque data transfer of 16 bits; there are no computation instructions involving this type. If used for opaque data transfer, this type can be used to contain _any_ 16 bits, including unsigned 16-bit data.

On Quasar, a cell of a packed bank instead holds two half datums of:
* **MXFP4_2x (1 sign bit, 8 bit exponent, 1 bit mantissa)**. Unpackers can convert MXFP4 to it, with the block's scale folded into each half's exponent. As `MXFP4_2x_A`, the exponent field holds the value of a 5-bit exponent, with a bias of 15; as `MXFP4_2x_B`, it is an 8-bit exponent with a bias of 127. [`MVMUL`](MVMUL.md#quasar) multiplies the halves of `SrcA` and `SrcB` cells pairwise, lower by lower and upper by upper.

Note that the coprocessor does not entirely conform to IEEE 754 for TF32 / BF16 / FP16. See [floating-point bit patterns](FloatBitPatterns.md) for details.

For matrix multiplication operations (`Dst += SrcB @ SrcA`), the supported data type _combinations_ are:

|[`Dst`](Dst.md) data type|+=|`SrcB` data type|@|`SrcA` data type|
|---|---|---|---|---|
|8x16 matrix of either FP32 or BF16|+=|8x16 matrix of either TF32 or BF16|@|16x16 matrix of either TF32 (†) or BF16|
|8x16 matrix of either FP32 or FP16|+=|8x16 matrix of FP16|@|16x16 matrix of FP16 (†)|
|8x16 matrix of integer "32"|+=|8x16 matrix of integer "8"|@|16x16 matrix of integer "8" (‡)|

(†) For `SrcA`, the least significant bit of the FP16 or TF32 mantissa is ignored in multiplication operations.

(‡) For `SrcA`, the most significant two bits of the integer "8" magnitude are ignored in multiplication operations, leaving just the low eight bits of magnitude. The usable values are therefore -255 through +255.

## Data type bit layout

Most of the time, software does not need to care about the exact bit layout of types in `SrcA` or `SrcB`. Nevertheless, the information is provided here to clarify the semantics of what happens if software does an implicit `bitcast` from one type to another.

**TF32:**

![](../../Diagrams/Out/Bits32_Src_TF32.svg)

**BF16:**

![](../../Diagrams/Out/Bits32_Src_BF16.svg)

**FP16:**

![](../../Diagrams/Out/Bits32_Src_FP16.svg)

The representation of infinity differs from IEEE 754, and NaN is not supported; see [FP16 bit patterns](FloatBitPatterns.md#fp16) for details.

**Integer "8":**

![](../../Diagrams/Out/Bits32_Src_INT8.svg)

The low five bits usually contain the value `16`, but unpackers will instead set these bits to `0` when the magnitude is zero.

**Integer "16":**

![](../../Diagrams/Out/Bits32_Src_INT16.svg)

If using [`MOVA2D`](MOVA2D.md) or [`MOVB2D`](MOVB2D.md) with this type, `ALU_ACC_CTRL_Zero_Flag_disabled_src` should be set, as otherwise the high 11 bits will be treated as zero when the low 8 bits are zero.

**MXFP4_2x (Quasar only):**

![](../../Diagrams/Out/Bits32_Src_MXFP4_2x.svg)

A write into a packed bank writes one half of a cell for each row and column it addresses. In `SrcA`, rows 32 through 63 are the upper halves of rows 0 through 31; in `SrcB`, each group of 32 rows is folded onto 16, the second 16 rows of the group being the upper halves of the first:

```c
// Quasar only. The cell row, and whether the upper half, that row n (0 through 63) of a packed bank is.
uint6_t PackedSrcRow(bool IsSrcB, uint6_t n) {
  return IsSrcB ? ((n >> 5) << 4) | (n & 15) : n & 31;
}
bool PackedSrcUpper(bool IsSrcB, uint6_t n) {
  return IsSrcB ? n.Bit[4] : n >= 32;
}
```

So an unpack of a 32x32 MXFP4 tile from row 0 puts faces 0 and 1 in the lower halves of `SrcA` rows 0 through 31 and faces 2 and 3 in their upper halves, and puts faces 0 and 2 in the lower halves of `SrcB` rows 0 through 15 and 16 through 31 and faces 1 and 3 in their upper halves; these are the halves that `MVMUL` multiplies together. Writing one half of a cell leaves the other half, and its zero flag, as they were.

## Fidelity phases (floating-point)

For multiplication operations ([`MVMUL`](MVMUL.md), [`GAPOOL`](GAPOOL.md), [`DOTPV`](DOTPV.md), [`ELWMUL`](ELWMUL.md)) involving floating-point types in `SrcA` / `SrcB`, software can make a performance versus precision tradeoff by varying which fidelity phases it chooses to use. On Wormhole and Blackhole:

|`SrcA` / `SrcB` data type|Phases for minimal precision|Phases for "reasonable" precision|Phases for full precision|
|---|---|---|---|
|FP8, BFP4, BFP4a, BFP2, BFP2a|Just phase 0|Just phase 0|Just phase 0|
|BFP8, BFP8a|Just phase 0|Just phase 0|Phases 0 and 1|
|BF16|Just phase 0|Phases 0 and 1|All four phases|
|TF32, FP16|Just phase 0|All four phases|Not possible for `SrcA`|

Note that floating-point data in `Dst` is handled with full precision (FP32 / BF16 / FP16) regardless of fidelity phase.

The exact mantissa bits consumed by the various fidelity phases depend on the data type. For BF16 data type (including BFP8 / BFP4 / BFP2 converted to BF16):

|  | `SrcA` | `SrcB` |
|---|---|---|
| **Phase&nbsp;0** | Implicit `1` bit and most significant four mantissa bits | Implicit `1` bit and most significant six mantissa bits |
| **Phase&nbsp;1** | Remaining three mantissa bits | Implicit `1` bit and most significant six mantissa bits |
| **Phase&nbsp;2** | Implicit `1` bit and most significant four mantissa bits | Remaining mantissa bit |
| **Phase&nbsp;3** | Remaining three mantissa bits | Remaining mantissa bit |

Meanwhile, for TF32 and FP16 data types (including FP8 / BFP8a / BFP4a / BFP2a converted to FP16):

|  | `SrcA` | `SrcB` |
|---|---|---|
| **Phase&nbsp;0** | Implicit `1` bit and most significant four mantissa bits | Implicit `1` bit and most significant six mantissa bits |
| **Phase&nbsp;1** | Next five mantissa bits (†) | Implicit `1` bit and most significant six mantissa bits |
| **Phase&nbsp;2** | Implicit `1` bit and most significant four mantissa bits | Remaining four mantissa bits |
| **Phase&nbsp;3** | Next five mantissa bits (†) | Remaining four mantissa bits |

(†) For `SrcA`, this leaves the one remaining least significant mantissa bit, which is not consumed by any fidelity phase.

On Quasar, each phase multiplies the same two slices of each operand's 10-bit mantissa, whatever the data type ([`QuasarMulSlice`](MatrixUnitArithmetic.md#quasar)):

|  | `SrcA` | `SrcB` |
|---|---|---|
| **Phase&nbsp;0** | Implicit `1` bit and most significant seven mantissa bits | Implicit `1` bit and most significant seven mantissa bits |
| **Phase&nbsp;1** | Remaining three mantissa bits | Implicit `1` bit and most significant seven mantissa bits |
| **Phase&nbsp;2** | Implicit `1` bit and most significant seven mantissa bits | Remaining three mantissa bits |
| **Phase&nbsp;3** | Remaining three mantissa bits | Remaining three mantissa bits |

So on Quasar, BF16 needs just phase 0 for full precision, and TF32 and FP16 need all four phases. The halves of `MXFP4_2x` data are multiplied whole, so they need just phase 0.

## Fidelity phases (integer)

For multiplication operations ([`MVMUL`](MVMUL.md), [`GAPOOL`](GAPOOL.md), [`DOTPV`](DOTPV.md), [`ELWMUL`](ELWMUL.md)) involving integer types in `SrcA` / `SrcB`, software can get increased performance by skipping fidelity phases if it knows bounds on the magnitude of the input data in `SrcA` / `SrcB`. On Quasar, integer math reads each magnitude whole in one phase: a nonzero phase computes what phase 0 does, and is `NonContractualBehavior`. The rest of this section describes Wormhole and Blackhole.

|  | `abs(SrcB) ≤ 15` | `abs(SrcB) ≤ 1023` |
|---|---|---|
| **`abs(SrcA) ≤ 31`** | Just phase 3 | Phases 1 and 3 |
| **`abs(SrcA) ≤ 255`** | Phases 2 and 3 | All four phases |

Note that integer data in `Dst` is handled with full precision (integer "32") regardless of fidelity phase.

The exact magnitude bits consumed by the various fidelity phases for integer "8" data type:

|  | `SrcA` | `SrcB` |
|---|---|---|
| **Phase&nbsp;3** | Least significant five bits of magnitude | Least significant four bits of magnitude |
| **Phase&nbsp;2** | Next three bits of magnitude (‡) | Least significant four bits of magnitude |
| **Phase&nbsp;1** | Least significant five bits of magnitude | Remaining six bits of magnitude |
| **Phase&nbsp;0** | Next three bits of magnitude (‡) | Remaining six bits of magnitude |

(‡) For `SrcA`, this leaves the two remaining most significant magnitude bits, which are not consumed by any fidelity phase.


