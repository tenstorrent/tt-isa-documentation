# `SFPLOADMACRO` (Move from `Dst` to `LReg` and then schedule up to four additional vector instructions)

**Summary:** This instruction starts by executing as per [`SFPLOAD`](SFPLOAD.md) to move (up to) 32 datums from [`Dst`](Dst.md) to an `LReg`. It then schedules up to four additional Vector Unit (SFPU) instructions for execution in future cycles, with this consisting of at most one instruction from each of the following four columns:

|Simple (at most one †)|MAD (at most one)|Round (at most one †)|Store (at most one)|
|---|---|---|---|
|`SFPABS`<br/>`SFPAND`<br/>`SFPARECIP` (Blackhole)<br/>`SFPCAST`<br/>`SFPCOMPC`<br/>`SFPCONFIG`<br/>`SFPDIVP2`<br/>`SFPENCC`<br/>`SFPEXEXP`<br/>`SFPEXMAN`<br/>`SFPGT` (Blackhole)<br/>`SFPIADD`<br/>`SFPLE` (Blackhole)<br/>`SFPLZ`<br/>`SFPMOV`<br/>`SFPNOP`<br/>`SFPNOT`<br/>`SFPOR`<br/>`SFPPOPC`<br/>`SFPPUSHC`<br/>`SFPSETCC`<br/>`SFPSETEXP`<br/>`SFPSETMAN`<br/>`SFPSETSGN`<br/>`SFPSHFT`<br/>`SFPSWAP` (‡)<br/>`SFPTRANSP`<br/>`SFPXOR`|`SFPADD`<br/>`SFPADDI`<br/>`SFPLUT`<br/>`SFPLUTFP32`<br/>`SFPMAD`<br/>`SFPMUL`<br/>`SFPMULI`<br/>`SFPMUL24` (Blackhole)<br/>`SFPNOP`|`SFPNOP`<br/>`SFPSHFT2`<br/>`SFPSTOCHRND`|`SFPSTORE`|

(†) If a Simple instruction and a Round instruction execute on the same cycle, then one of them needs to have `VD == 16` and the other needs to have `VD != 16`.

(‡) If `SFPSWAP` is scheduled to the Simple sub-unit, then the MAD sub-unit must not execute anything other than `SFPNOP` on the same cycle (it can be idle, or have `SFPNOP` scheduled for then), and both of the Simple and Round sub-units either need to be idle on the next cycle or have `SFPNOP` scheduled for then. Otherwise the behaviour is `UndefinedBehavior`; in practice an instruction issued to the MAD sub-unit on the first cycle, or to the Simple sub-unit on the next, is discarded, and one issued to the Round sub-unit on the next cycle corrupts what it and the `SFPSWAP` write. On that next cycle, the scheduled `SFPSWAP` reads `VC` and `VD` again and then writes them, so an instruction which writes to `VC` or `VD` on the same cycle as the `SFPSWAP` (for example `SFPLOAD`) changes the values which get moved, but not the outcome of the comparison. A scheduled `SFPSWAP` takes `VDVal` from `LReg[Insn.VB]`. If `SequenceBits & 0x80` is clear, then `Insn.VC` and `Insn.VD` are both the `SFPLOADMACRO`'s `VD`, and that `LReg` ends up with the value for `VC` (so with `SFPSWAP_MOD1_VEC_MIN_MAX` it gets the larger of the two values compared, whether or not a swap happens).

The Vector Unit (SFPU) is capable of executing up to five instructions per cycle: one load-style instruction (`SFPLOAD` or `SFPLOADI` or `SFPLOADMACRO` or `SFPNOP`), and then one instruction from each of the above four columns. However, `SFPLOADMACRO` is the only mechanism for attaining more than one instruction per cycle, and some pre-configuration is required (via [`SFPCONFIG`](SFPCONFIG.md)).

This document describes Wormhole and Blackhole, but for its [Quasar](#quasar) section.

**Backend execution unit:** [Vector Unit (SFPU)](VectorUnit.md), load sub-unit

## Syntax

```c
TT_SFPLOADMACRO(((/* u2 */ MacroIndex) << 2) +
                  /* u2 */ VDLo,
                  /* u4 */ Mod0,
                  /* u2 */ AddrMod,
                ((/* u9 */ Imm9) << 1) +
                  /* u1 */ VDHi)
```

On Quasar, the syntax is instead:

```c
TT_SFPLOADMACRO(/* u2 */ MacroIndex, /* u2 */ VDLo, /* u4 */ Mod0, /* u3 */ AddrMod, /* bool */ Done, /* u11 */ Imm11)
```

## Encoding

![](../../Diagrams/Out/Bits32_SFPLOADMACRO.svg)

On Blackhole, `AddrMod` is a `u3` rather than a `u2`, giving this encoding:

![](../../Diagrams/Out/Bits32_SFPLOADMACRO_BH.svg)

On Quasar, the encoding is instead:

![](../../Diagrams/Out/Bits32_SFPLOADMACRO_Quasar.svg)

Bit 10 of `Imm11` selects [`SrcS`](SrcS.md) (when set) or `Dst`.

## Cross-lane data movement pattern

Assuming all 32 lanes active:

![](../../Diagrams/Out/CrossLane_SFPLOAD.svg)

Note that this pattern is the exact inverse of [`SFPSTORE`](SFPSTORE.md).

## Functional model

On Quasar, see [Quasar](#quasar) instead.

The `SFPLOAD` part of `SFPLOADMACRO` executes as per the [`SFPLOAD` functional model](SFPLOAD.md#functional-model), using this pair of definitions:

```c
uint10_t Imm10 = (Imm9 << 1) | VDHi;
uint4_t VD = (0 << 3) | ((Addr & 1) << 2) | VDLo;
```

Where `Addr` is the `Dst` address which the `SFPLOAD` functional model computes from `Imm10` (before it uses `VD`). The low bit of `Addr` equals `VDHi` as long as everything added to `Imm10` (on Wormhole `DEST_TARGET_REG_CFG_MATH_Offset`, `DEST_REGW_BASE_Base` and the `Dst` RWC, or for `MOD0_FMT_INT32_ALL` the low two bits of the latter two's sum; on Blackhole `DEST_TARGET_REG_CFG_MATH_Offset`, `DEST_REGW_BASE_Base`, the `Dst` RWC, and the low two bits of the `Sp` offset) sums to an even number; if it sums to an odd number, `VD` ends up being 4 more or 4 less than intended.

The remaining part of `SFPLOADMACRO` assumes the following state, which is written via [`SFPCONFIG`](SFPCONFIG.md):

```c
struct {
  struct { // This consists of 12 bits, tightly packed, described starting from the least significant bit.
    uint4_t StoreMod0;
    uint4_t UsesLoadMod0ForStore; // 1 bit per macro
    uint4_t UnitDelayKind; // 1 bit per sub-unit
  } Misc;
  uint32_t Sequence[4]; // 32 bits per macro, with that 32 consisting of 8 bits per sub-unit
  uint32_t InstructionTemplate[4]; // Each of these is an arbitrary Vector Unit (SFPU) instruction
} LoadMacroConfig[32]; // On Quasar, every field is 0 after reset
```

With this state in mind, the remaining part of `SFPLOADMACRO` is:

```c
for (auto [i, SubUnit] : std::views::enumerate({SimpleSubUnit, MADSubUnit, RoundSubUnit, StoreSubUnit})) {
  uint8_t SequenceBits = LoadMacroConfig[Lane].Sequence[MacroIndex] >> (i * 8);
  uint3_t Delay = SequenceBits.Bits[5:3];

  // Forget any pre-existing scheduled instruction which would execute at the same point
  // in time as the instruction we're about to schedule (even if nothing is about to be
  // scheduled, except for Delay == 0):
  if (Delay != 0 || (SequenceBits & 7) != 0) {
    SubUnit.ForgetFutureInstructionWhoseDelayIs(Delay);
  }

  Instruction Insn;
  switch (SequenceBits & 7) {
  case 0: continue;
  case 1: UndefinedBehavior(); break;
  case 2: Insn.Opcode = SFPNOP; break;
  case 3: Insn.Opcode = SFPSTORE; Insn.VD = 0; break;
  case 4: Insn = ParseInsn(LoadMacroConfig[Lane].InstructionTemplate[0]); break;
  case 5: Insn = ParseInsn(LoadMacroConfig[Lane].InstructionTemplate[1]); break;
  case 6: Insn = ParseInsn(LoadMacroConfig[Lane].InstructionTemplate[2]); break;
  case 7: Insn = ParseInsn(LoadMacroConfig[Lane].InstructionTemplate[3]); break;
  }
  if (!SubUnit.CanExecuteOpcode(Insn.Opcode)) { // Consult the table at the top of this page.
    Insn.Opcode = SFPNOP;
    if (!SubUnit.CanExecuteOpcode(Insn.Opcode)) {
      // This branch applies to StoreSubUnit, which should not be fed SFPNOP.
      UndefinedBehavior();
    }
  }

  // Override some instruction fields with values from the SFPLOADMACRO instruction:
  if (i != 3) {
    // This branch applies to SimpleSubUnit, MADSubUnit, and RoundSubUnit. The instruction's
    // VD (result LReg index) is overridden, as is either VB or VC (input LReg indices).
    if (SequenceBits.Bit[7]) {
      Insn.VB = VD;
      if (!Insn.VC.has_value()) { // The template has no VC field
        Insn.VC = Insn.VD;
      }
    } else {
      Insn.VC = VD;
      if (!Insn.VB.has_value()) { // The template has no VB field
        Insn.VB = Insn.VD;
      }
    }
    if (SequenceBits.Bit[6]) {
      Insn.VD = 16; // LReg[16] is a bonus extra LReg only writable via SFPLOADMACRO.
    } else {
      Insn.VD = VD;
    }
  } else {
    // This branch applies to StoreSubUnit. The instruction's VD (input LReg index) is
    // overridden, as are Mod0 and Imm10.
    if (SequenceBits.Bit[6]) {
      Insn.VD = 16; // LReg[16] is a bonus extra LReg only readable via SFPLOADMACRO.
    } else if (SequenceBits.Bit[7]) {
      // Leave Insn.VD as-is.
    } else {
      Insn.VD = VD;
    }
    Insn.Mod0 = LoadMacroConfig[Lane].Misc.UsesLoadMod0ForStore.Bit[MacroIndex] ? Mod0 : LoadMacroConfig[Lane].Misc.StoreMod0;
    Insn.Imm10 = Imm10;
  }

  SubUnit.ScheduleInstructionForFutureExecution(Insn, Delay);
}
```
An instruction scheduled with a delay of 0 will execute on the cycle immediately after `SFPLOADMACRO`, whereas an instruction scheduled with a delay greater than zero will gradually count down, and then execute on the cycle _after_ the cycle on which it counts down from 1 to 0. The delay kind of a sub-unit is `WaitForElapsedInstructions` if its bit of `LoadMacroConfig[Lane].Misc.UnitDelayKind` is set, else `WaitForElapsedCycles`, and it is not recorded with the scheduled instruction: each count down uses `Misc.UnitDelayKind` as it is at that time, except that a write of `Misc` by [`SFPCONFIG`](SFPCONFIG.md) takes effect for the count down one cycle late: if no Vector Unit (SFPU) instruction is issued on the cycle immediately after the `SFPCONFIG`, then that cycle counts down by the old `UnitDelayKind`. If _any_ sub-unit whose delay kind is `WaitForElapsedInstructions` has an outstanding instruction scheduled for future execution, then _all_ outstanding instructions (on all sub-units) have their delay counter decremented by one every time a thread issues an instruction to the Vector Unit (SFPU). Otherwise, all outstanding instructions have their delay counter decremented by one every cycle. The `WaitForElapsedInstructions` delay kind is useful when a scheduled instruction consumes an input which is produced by a future instruction (it is not required when the producing instruction and the consuming instruction come from the same `SFPLOADMACRO`, but it generally is required in other cases). Outstanding instructions whose countdown is waiting for elapsed instructions only make progress as instructions are issued to the Vector Unit (SFPU), and until they have all executed, the Vector Unit (SFPU) does not become idle, so software should issue enough further instructions (for example `SFPNOP`) after the last `SFPLOADMACRO` for them all to execute.

There are some extra considerations for `StoreSubUnit`:
* In theory, `LoadMacroConfig` can differ between lanes (though this is not encouraged). If _any_ lane invokes `ScheduleInstructionForFutureExecution` on `StoreSubUnit`, then _all_ lanes must do so.
* The call to `ApplyPartialAddrMod` in `SFPSTORE`'s functional model is skipped for `SFPSTORE` instructions scheduled via `SFPLOADMACRO`.
* The computation of `uint10_t Addr` in `SFPSTORE`'s functional model is totally different for `SFPSTORE` instructions scheduled via `SFPLOADMACRO`: the computation in `SFPSTORE` will resolve to whatever was computed in `SFPLOADMACRO`, regardless of whether `SFPLOADMACRO` (or any other intermediate instruction) advanced any RWCs.
* In `SFPSTORE`'s functional model, `LaneConfig[Lane].DISABLE_BACKDOOR_LOAD` is replaced with `true` for `SFPSTORE` instructions scheduled via `SFPLOADMACRO`.
* On Blackhole, the four rows of `Dst` which the `SFPSTORE` writes are marked as defined (see [`ZEROACC`](ZEROACC.md)) when `SFPLOADMACRO` issues, rather than when the `SFPSTORE` executes.

Instructions on other units also have extra considerations for instructions scheduled via `SFPLOADMACRO`:
* All instructions: any occurrence of `LaneConfig.DISABLE_BACKDOOR_LOAD` or `LaneConfig[Lane].DISABLE_BACKDOOR_LOAD` in the functional model is replaced with `true`.
* Simple, MAD and Round sub-unit instructions with `Insn.VD = 16`: only the write of the result goes to `LReg[16]`. Everything else the functional model does with `VD` uses the `VD` of `SFPLOADMACRO` (which is less than 8), so for example `SFPIADD`, `SFPEXEXP` and `SFPLZ` still write `LaneFlags`.
* Simple sub-unit instructions: The usual `unsigned VB = VD;` assignment in the functional model is skipped, as the `SFPLOADMACRO` logic determines a value for `Insn.VB`. On Blackhole, likewise, in `SFPAND` and `SFPOR` without `Mod1` bit 0 (`USE_VB`), `vb` is `Insn.VB` rather than `VD`. On Blackhole, in `SFPAND` and `SFPOR` with `USE_VB`, and in `SFPARECIP` with `Mod1` bit 0 set (`SFPARECIP_MOD1_COND_RECIP`), when `SequenceBits & 0x80` is clear, `Insn.VB` is the template's `VB` only on a cycle on which software also issues an instruction to the Vector Unit (SFPU) (of any kind, including one that is discarded or captured as a template); on a cycle on which software issues none, it is the template's `VD` instead (as captured, so 12 through 15). Which cycles software issues instructions on is not entirely under its control, so with `SequenceBits & 0x80` clear the result of such an instruction can depend on issue timing; with it set, `Insn.VB` is the `VD` of `SFPLOADMACRO` on every cycle.
* `SFPADDI` and `SFPMULI`: The usual `unsigned VC = VD;` assignment in the functional model is skipped, as the `SFPLOADMACRO` logic determines a value for `Insn.VC`.
* `SFPSHFT2` in `SFPSHFT2_MOD1_SHFT_IMM` mode: If the `SFPLOADMACRO` logic does `Insn.VB = VD`, then the usual `unsigned VB = Imm12 & 15;` assignment in the functional model is skipped.

If an instruction scheduled via `SFPLOADMACRO` arrives at a sub-unit on the same cycle as software issues a regular Vector Unit (SFPU) instruction to that sub-unit, the behaviour is `UndefinedBehavior`; in practice the scheduled instruction takes priority and the regular instruction is silently discarded. Whether the two arrive on the same cycle can depend on issue timing, so software should keep them apart (see [Instruction scheduling](#instruction-scheduling)).

## Quasar

On Quasar, the `SFPLOAD` part of `SFPLOADMACRO` loads from `Dst` as Quasar's [`SFPLOAD`](SFPLOAD.md#quasar) does, or with bit 10 of `Imm11` set from `SrcS`, with `VD` formed from `VDLo` and bit 0 of the address the load forms, as on Wormhole and Blackhole; bit 0 of `Imm11` is part of the address rather than reserved. `MOD0_FMT_SRCB` on `SrcS` is `UndefinedBehavior` (a hardware bug: the load takes no format). On `Dst`, with `ALU_FORMAT_SPEC_REG_Dstacc_override` set, `MOD0_FMT_SRCB` resolves without the format record, as for [`SFPLOAD`](SFPLOAD.md#quasar). A store that takes the load's mode (`UsesLoadMod0ForStore`) takes it as the issue stage passes it on: `MOD0_FMT_SRCB` stays `MOD0_FMT_SRCB` unless the format record names a mode and `ALU_FORMAT_SPEC_REG_Dstacc_override` is clear. A store in `MOD0_FMT_SRCB` is 32-bit for the row and the marks below if `ALU_ACC_CTRL_SFPU_Fp32_enabled` is set, and takes its format only when it executes ([below](#what-quasars-sub-units-execute)); this is `NonContractualBehavior`. The `Dst` row is formed for the wider of the load and the store, and the load reads that very row: with the Vector Unit's `Dst` bank at 1 and a load and store of different widths, the 16-bit one has bit 8 of its row flipped rather than bit 9, so it lands in bank 0, in the other half of the 32-bit row (`NonContractualBehavior`). The `SFPLOADMACRO` then schedules the four instructions of `LoadMacroConfig.Sequence[MacroIndex]` ([below](#quasars-schedule)), and some of the scheduled store's work happens as the `SFPLOADMACRO` executes, which `QuasarLoadMacro` describes: a store to `Dst` marks the four rows of its group, and those of the group the store writes, as defined (with the store's width) and leaves the format record as it is; one to `SrcS` first waits until the bank the Vector Unit writes is ready for it, and with `Done` that bank stops being the Vector Unit's (`SrcSBanks[Bank].VectorWriteReady` becomes `false`, and `SrcSClients[2].Bank` moves to the other bank), though Packer 1 does not get it until the store executes. Scheduling a store to `SrcS` while a store with `Done` that an earlier `SFPLOADMACRO` scheduled into the same bank has yet to execute is `UnsupportedFunctionality`. `MOD0_FMT_INT32_ALL` is not a stack access here: the load, from `Dst` or `SrcS`, is a `MOD0_FMT_INT32` load (with its row formed as for any 32-bit load, and lane predication applying), the stack pointer `RWCs[CurrentThread].Sp` does not move, and a store scheduled in that mode is described [below](#what-quasars-sub-units-execute). All of this is `NonContractualBehavior`. The copies of `LoadMacroConfig` for the eight lanes of each row (lanes `8 * r` through `8 * r + 7` take copies 0 through 7) must have the same `Sequence` and `Misc`, else the behavior is `UndefinedBehavior`.

```c
void QuasarLoadMacro(uint2_t MacroIndex, uint2_t VDLo, uint4_t Mod0, uint3_t AddrMod, bool Done, uint11_t Imm11) {
  if (TTArchitecture != Quasar) {
    return; // Wormhole and Blackhole: the functional model above
  }
  if (Insn.Bit[12]) {
    UnsupportedFunctionality();
  }
  // Quasar has a single configuration state.
  auto& ConfigState = Config[0];

  // Resolve MOD0_FMT_SRCB from the format record of the Vector Unit's Dst bank.
  uint4_t Mode = Mod0;
  bool Named = Mode != MOD0_FMT_SRCB; // Whether the issue stage passes a mode on to the Vector Unit
  if (Mode == MOD0_FMT_SRCB) {
    if (Imm11.Bit[10]) {
      UndefinedBehavior(); // A hardware bug: a load of SrcS takes no format
    }
    if (ConfigState.ALU_FORMAT_SPEC_REG_Dstacc_override) {
      // The format record is not read; see above.
      uint8_t Fmt = ThreadConfig[CurrentThread].SFPU_DEST_FMT_Enable ? ThreadConfig[CurrentThread].SFPU_DEST_FMT_Base
                                                                     : ConfigState.ALU_FORMAT_SPEC_REG_Dstacc_val;
      Mode = ConfigState.ALU_ACC_CTRL_SFPU_Fp32_enabled ? MOD0_FMT_FP32 : Fmt.Bit[2] ? MOD0_FMT_BF16 : MOD0_FMT_FP16;
    } else {
      uint8_t Rec = DstBanks[DstClients[2].Bank].FormatRecord;
      Mode = ConfigState.ALU_ACC_CTRL_SFPU_Fp32_enabled ? MOD0_FMT_FP32 : Rec.Bit[2] ? MOD0_FMT_BF16 : MOD0_FMT_FP16;
      switch (Rec) {
      case FP32:  Mode = MOD0_FMT_FP32; Named = true; break;
      case FP16:  Mode = MOD0_FMT_FP16; Named = true; break;
      case BF16:  Mode = MOD0_FMT_BF16; Named = true; break;
      case INT32: Mode = MOD0_FMT_INT32; Named = true; break;
      case INT8:  Mode = MOD0_FMT_INT8; Named = true; break;
      case INT16: Mode = MOD0_FMT_INT16; Named = true; break;
      case UINT8: Mode = MOD0_FMT_UINT8; Named = true; break;
      }
    }
  }

  // The store the sequence schedules, if any, and its mode.
  bool HasStore = LoadMacroConfig[0].Sequence[MacroIndex].Bits[26:24] != 0;
  uint4_t StoreMode = LoadMacroConfig[0].Misc.UsesLoadMod0ForStore.Bit[MacroIndex] ? (Named ? Mode : MOD0_FMT_SRCB)
                                                                                    : LoadMacroConfig[0].Misc.StoreMod0;
  if (HasStore && StoreMode == MOD0_FMT_SRCB) {
    NonContractualBehavior(); // The store takes its format as it executes: see below
  }
  if (HasStore && StoreMode == MOD0_FMT_INT32_SM) {
    NonContractualBehavior(); // The store writes one 16-bit cell of 0 for each lane: see below
  }
  if (Mode == MOD0_FMT_INT32_ALL || (HasStore && StoreMode == MOD0_FMT_INT32_ALL)) {
    NonContractualBehavior(); // No stack access: see below
    if (Mode == MOD0_FMT_INT32_ALL) {
      Mode = MOD0_FMT_INT32;
    }
  }
  bool LoadIs32b = Mode in {MOD0_FMT_FP32, MOD0_FMT_INT32, MOD0_FMT_INT32_SM};
  bool StoreIs32b = HasStore && (StoreMode in {MOD0_FMT_FP32, MOD0_FMT_INT32, MOD0_FMT_INT32_ALL, MOD0_FMT_INT32_SM,
                                               MOD0_FMT_LO16, MOD0_FMT_HI16}
                                 || (StoreMode == MOD0_FMT_SRCB && ConfigState.ALU_ACC_CTRL_SFPU_Fp32_enabled));

  if (Imm11.Bit[10]) {
    // Form the SrcS row as a load of SrcS does, for VD.
    uint10_t Addr = (Imm11 & 0x3ff) + ((RWCs[CurrentThread].Dst + ConfigState.DEST_REGW_BASE_Base) & 3);
    Addr += ThreadConfig[CurrentThread].DEST_TARGET_REG_CFG_MATH_Offset;
    Addr += RWCs[CurrentThread].Sp + ConfigState.DEST_SP_BASE_Base;
    Addr &= 0x3f;
    uint4_t VD = ((Addr & 1) << 2) | VDLo;
    // With a store, this first waits until SrcSBanks[SrcSClients[2].Bank].VectorWriteReady.
    uint1_t WriteBank = SrcSClients[2].Bank;
    QuasarLoadSrcS(VD, Mode, AddrMod, Done, Imm11);
    if (HasStore && Done) {
      SrcSBanks[WriteBank].VectorWriteReady = false;
      SrcSClients[2].Bank = WriteBank ^ 1;
    }
  } else {
    // Form the Dst row, in the Vector Unit's Dst bank, for the wider of the load and the store.
    bool Is32b = LoadIs32b || StoreIs32b;
    if (ThreadConfig[CurrentThread].DEST_TARGET_REG_CFG_MATH_Offset >= 1024) {
      NonContractualBehavior(); // Past the end of Dst: the offset wraps
    }
    uint10_t Addr = (Imm11 & 0x3ff) + RWCs[CurrentThread].Dst + ConfigState.DEST_REGW_BASE_Base;
    Addr += ThreadConfig[CurrentThread].DEST_TARGET_REG_CFG_MATH_Offset;
    Addr += (RWCs[CurrentThread].Sp + ConfigState.DEST_SP_BASE_Base) & 3;
    if (LoadIs32b != StoreIs32b && HasStore && DstClients[2].Bank) {
      NonContractualBehavior(); // The 16-bit access goes to bank 0, at this row: see above
    }
    Addr ^= Is32b ? (DstClients[2].Bank << 8) : (DstClients[2].Bank << 9);
    if (Is32b && Addr >= 512) {
      UndefinedBehavior(); // Not a Dst32b row
    }
    uint4_t VD = ((Addr & 1) << 2) | VDLo;

    // The load, as SFPLOAD's.
    for (unsigned Lane = 0; Lane < 32; ++Lane) {
      if (LaneConfig[Lane].BLOCK_SFPU_RD_FROM_DEST) { continue; }
      if (LaneEnabled[Lane]) {
        uint10_t Row = (Addr & ~3) + (Lane / 8);
        uint4_t Column = (Lane & 7) * 2;
        if (Addr.Bit[1] != LaneConfig[Lane].DEST_RD_COL_EXCHANGE) {
          Column += 1;
        }
        uint16_t Hi = DstBits[LoadIs32b ? Adj32(Row) : Row][Column];
        uint16_t Lo = DstBits[LoadIs32b ? Adj32Low(Row) : Row][Column]; // Read only by 32-bit modes
        LReg[VD][Lane].u32 = QuasarLoadDatum(Mode, Hi, Lo, LaneConfig[Lane].ENABLE_FP16A_INF, LReg[VD][Lane].u32);
        if (VD < 4 && LaneConfig[Lane].ENABLE_DEST_INDEX && LaneConfig[Lane].CAPTURE_DEFAULT_DEST_INDEX) {
          LReg[VD + 4][Lane].u32 = (Row << 4) | Column;
        }
      }
    }
    ApplyPartialAddrMod(AddrMod);
    if (Done) {
      DstLast(2, Is32b ? Addr.Bit[8] : Addr >> 9, ConfigState.SFPU_DEST_DVALID_CTRL_toggle_mask,
              ConfigState.SFPU_DEST_DVALID_CTRL_disable_auto_bank_id_toggle);
    }

    // With a store, mark all four rows of its group as defined, and the four rows of the group the store writes,
    // which an InstructionTemplate offset can move (QuasarLoadMacroSchedule).
    if (HasStore) {
      uint10_t StoreRow = Addr + (QuasarStoreOffset(LoadMacroConfig[0].Sequence[MacroIndex] >> 24) << 1);
      if (StoreIs32b && StoreRow >= 512) {
        UndefinedBehavior(); // The offset moves the store past the last Dst32b row
      }
      for (unsigned i = 0; i < 4; ++i) {
        uint10_t Row = (Addr & ~3) + i;
        uint10_t Moved = (StoreRow & ~3) + i;
        DstRowValid[StoreIs32b ? Adj32(Row) : Row] = true;
        DstRowValid[StoreIs32b ? Adj32(Moved) : Moved] = true;
      }
    }
  }
  // Then schedule the sequence's instructions (QuasarLoadMacroSchedule, below).
}
```

### Quasar's schedule

On Quasar, each sub-unit has a queue of eight slots. `LoadMacroSlots[u][0]` is what sub-unit `u` (0 Simple, 1 MAD, 2 Round, 3 Store) executes in the current cycle, and `LoadMacroSlots[u][k]` what it executes `k` cycles later. The eight copies of `LoadMacroConfig` must have the same `Sequence`, `Misc` and (for a template a slot selects) `InstructionTemplate`, else the behavior is `UndefinedBehavior` (`Sequence` and `Misc`) or `UnsupportedFunctionality` (`InstructionTemplate`), so one queue per sub-unit describes every lane:

```c
struct LoadMacroEntry {
  uint3_t Sel;    // 0 nothing; 1 the instruction issued in that cycle; 2 SFPNOP; 3 SFPSTORE; 4..7 InstructionTemplate[Sel - 4]
  uint3_t Ld;     // The SFPLOADMACRO's VD
  bool Stage;     // Bit 6 of the sequence byte: LReg[16], the staging register, as destination (or a store's source)
  bool SrcB;      // Bit 7 of the sequence byte
  uint11_t Addr;  // A store's address: bit 10 Done, bit 9 SrcS, bits 8:0 the row's bits 9:1
  uint4_t Mod0;   // A store's mode
  uint1_t Bank;   // A store's SrcS bank
} LoadMacroSlots[4][8];
LoadMacroEntry LoadMacroInsert[4];
uint3_t LoadMacroInsertDelay[4];
bool LoadMacroInsertValid;
```

After `QuasarLoadMacro`, the `SFPLOADMACRO` calls `QuasarLoadMacroSchedule` with its `MacroIndex`, the `VD` the load formed, `StoreMode`, the `SrcS` bank `WriteBank` the store writes (0 for `Dst`), and a `StoreAddr` holding `Done` in bit 10, whether the load was of `SrcS` in bit 9, and bits 9:1 of the row the load formed (`Addr`) in bits 8:0:

```c
// What the store's sequence byte adds to the store's row, in pairs of rows: with bit 7 set, the bits 11:1 of the
// InstructionTemplate the byte selects.
uint11_t QuasarStoreOffset(uint8_t StoreBits) {
  if (StoreBits.Bit[7] && (StoreBits & 7) >= 4) {
    return LoadMacroConfig[0].InstructionTemplate[(StoreBits & 7) - 4].Bits[11:1];
  }
  return 0;
}

void QuasarLoadMacroSchedule(uint2_t MacroIndex, uint3_t Ld, uint11_t StoreAddr, uint4_t StoreMode, uint1_t Bank) {
  for (unsigned u = 0; u < 4; ++u) {
    uint8_t SequenceBits = LoadMacroConfig[0].Sequence[MacroIndex] >> (u * 8);
    uint3_t Sel = SequenceBits & 7;
    uint11_t Offset = u == 3 ? QuasarStoreOffset(SequenceBits) : 0;
    LoadMacroInsert[u] = {Sel, Ld, (SequenceBits & 0x40) != 0, (SequenceBits & 0x80) != 0, StoreAddr + Offset, StoreMode, Bank};
    LoadMacroInsertDelay[u] = SequenceBits.Bits[5:3];
  }
  if (LoadMacroInsert[3].Sel != 0 && (LoadMacroInsert[3].Addr >> 9) != (StoreAddr >> 9)) {
    UnsupportedFunctionality(); // The offset carries into the Done or SrcS bit
  }
  LoadMacroInsertValid = true;
}
```

At the end of every cycle of the Vector Unit (SFPU), whether or not a Vector Unit instruction was issued in it, the queues move up a slot, and then an `SFPLOADMACRO` of that cycle puts its entries in:

```c
void QuasarLoadMacroShift(bool Issued) { // Issued: a Vector Unit instruction was issued this cycle
  bool Hold = false;
  for (unsigned u = 0; u < 4; ++u) {
    bool Pending = false;
    for (unsigned k = 1; k < 8; ++k) { Pending |= LoadMacroSlots[u][k].Sel != 0; }
    if (Pending && LoadMacroConfig[0].Misc.UnitDelayKind.Bit[u] && !Issued) { Hold = true; }
  }
  for (unsigned u = 0; u < 4; ++u) {
    LoadMacroEntry e = LoadMacroInsert[u];
    uint32_t d = LoadMacroInsertDelay[u];
    if (LoadMacroInsertValid && e.Sel != 0) {
      LoadMacroEntry There = {}; // The entry the shift leaves in slot d
      if (Hold && d != 0) { There = LoadMacroSlots[u][d]; }
      if (!Hold && d != 7) { There = LoadMacroSlots[u][d + 1]; }
      if (There.Sel != 0) {
        UndefinedBehavior(); // Two SFPLOADMACROs scheduling one sub-unit for the same cycle (the later one's runs)
      }
    }
    for (unsigned k = 0; k < 8; ++k) {
      LoadMacroEntry Next = {};
      if (k != 7) { Next = LoadMacroSlots[u][k + 1]; }
      if (LoadMacroInsertValid && d == k && (k != 0 || e.Sel != 0)) {
        LoadMacroSlots[u][k] = e; // Even with Sel == 0, which cancels what was there
      } else if (Hold) {
        if (k == 0) { LoadMacroSlots[u][k] = {}; }
      } else {
        LoadMacroSlots[u][k] = Next;
      }
    }
  }
  LoadMacroInsertValid = false;
}
```

So an entry with a delay of `Delay` executes in the cycle `Delay + 1` after its `SFPLOADMACRO`, if no hold intervenes. A sub-unit whose `UnitDelayKind` bit is set holds every queue (all four, not just its own) on any cycle in which no Vector Unit instruction is issued, so long as it has an entry in slots 1 through 7.

### What Quasar's sub-units execute

In a cycle in which no queue has an entry in slot 0 (and no MAD-column result is due, below), the issued Vector Unit instruction executes as usual. Otherwise every instruction of the cycle reads `LReg`, `LaneFlags`, the PRNG and `LReg[16]` as they were when the cycle began: the issued instruction first if it uses no sub-unit (`SFPLOAD`, `SFPLOADI`, `SFPLOADMACRO`, `SFPNOP`, an instruction captured as a template, or an instruction for another unit), then the slot-0 entries of the other sub-units (an issued instruction for a sub-unit with nothing in slot 0 executes in its place). An issued instruction for a sub-unit whose slot 0 has an entry is `UndefinedBehavior` (the scheduled instruction runs and the issued one is lost). The Simple and Round sub-units share one write port: if both execute an instruction in one cycle, exactly one of them must write `LReg[16]`; both writing it is `UndefinedBehavior` (it takes the OR of the two values), neither is `UnsupportedFunctionality`.

An entry executes as follows, with `Insn` the instruction `Sel` picks (as `InstructionTemplate` was when the cycle began):
* `Sel == 1` is `UnsupportedFunctionality`.
* Store sub-unit: `Insn` must be `SFPSTORE` (else `UnsupportedFunctionality`); see below.
* Simple, MAD and Round sub-units: if `Insn` is not an instruction of that sub-unit, nothing happens (the columns are those of the table at the top of this page, with `SFPGT`, `SFPLE` and `SFPMUL24` present, and `SFPNONLINEAR` in the Simple column in place of `SFPARECIP`). `SFPTRANSP`, `SFPCONFIG`, `SFPSWAP` and `SFPSHFT2` in modes 0 through 4 are `UnsupportedFunctionality`. `SFPLUT` and `SFPLUTFP32` are `NonContractualBehavior`: they read `LReg[3]` and their coefficients as when issued, whatever `SrcB` says, and only their destination becomes `LReg[Ld]` (or, with `Stage`, `LReg[16]`); with `SFPLUT_MOD0_INDIRECT_VD` (`SFPLUT`) or bit 3 of `Mod1` (`SFPLUTFP32`) it still comes from `LReg[7]` unless `Stage` is set, and the result is written as for any other MAD-column instruction (below). Otherwise `Insn` executes with these fields overridden: its destination is `LReg[Ld]` (or, with `Stage`, `LReg[16]`: only the write of the result goes there); on the Simple sub-unit and for `SFPSHFT2`, with `SrcB` the `LReg` it reads where it reads `VD` as a source is `Ld`, else `VC` is `Ld` and it reads `Insn.VD` where it reads `VD` as a source; on the MAD sub-unit and for `SFPSTOCHRND`, with `SrcB` `VB` is `Ld`, else `VC` is `Ld`, except that `SFPMULI` and `SFPADDI` (which read `VD` as their `LReg` operand) read `Ld` without `SrcB` and `Insn.VD` with it. An indirect operand or destination of a MAD-column instruction (`Mod1` bits 2 and 3) comes from `LReg[7]` in place of the overridden one, as when issued; with `Stage` the result still goes to `LReg[16]`. A scheduled instruction is never captured as a template.

A MAD-column instruction that an `SFPLOADMACRO` scheduled writes its result at the end of the cycle after the one it executes in. No hardware stalls for it, so every instruction of that next cycle (issued or scheduled) reads the old value, and from the cycle after that the new one. If an instruction of that next cycle writes the same `LReg`, its write is the one that lands: the MAD column's is lost (for a write of only half of the `LReg`, `UnsupportedFunctionality`). If one writes `LReg[16]` in that cycle while the MAD column's result goes there, the behavior is `UndefinedBehavior`.

The Store sub-unit stores `LReg[Ld]`, or with `Stage` `LReg[16]`, as an [`SFPSTORE`](SFPSTORE.md#quasar) in mode `Mod0` would, to row `((Addr & 0x1ff) << 1) | (Insn & 1)` of `SrcS` bank `Bank` (if bit 9 of `Addr` is set) or of `Dst` (else), with the lane enables and `LaneConfig` of the cycle it executes in. `Insn & 1` set is `UnsupportedFunctionality`. With a `Mod0` of `MOD0_FMT_SRCB` (`NonContractualBehavior`), the store's format comes from the `SFPLOADMACRO` that scheduled it: `MOD0_FMT_FP32` if `ALU_ACC_CTRL_SFPU_Fp32_enabled` was set when it issued, else `MOD0_FMT_BF16` if bit 2 of a format is set, else `MOD0_FMT_FP16`, the format being the format record of the Vector Unit's `Dst` bank if `ALU_FORMAT_SPEC_REG_Dstacc_override` was clear, else `SFPU_DEST_FMT_Base` of the issuing thread if `SFPU_DEST_FMT_Enable`, else `ALU_FORMAT_SPEC_REG_Dstacc_val`. The Vector Unit takes it from the last instruction issued to it, so any Vector Unit instruction but `SFPNOP` issued after the `SFPLOADMACRO` and up to the cycle its store executes is `UnsupportedFunctionality`, as is such a store scheduled by an `SFPLOADMACRO` of `SrcS`. The row and its marks were made for a 32-bit store if `ALU_ACC_CTRL_SFPU_Fp32_enabled` was set, as the store writes. With a `Mod0` of `MOD0_FMT_INT32_ALL` (`NonContractualBehavior`), the store is not a push: it writes as `MOD0_FMT_INT32` does to that same row, in every lane whatever `LaneEnabled` says (`BLOCK_DEST_WR_FROM_SFPU` still applies), and leaves the stack pointer alone. With a `Mod0` of `MOD0_FMT_INT32_SM` (`NonContractualBehavior`), it writes 0 into one cell for each lane, in the 16-bit row of that number, though `QuasarLoadMacro` formed the row and marked the rows as for a 32-bit store. It does none of the work the issue stage does for an `SFPSTORE` (no wait, no `AddrMod`, no zero flags, no format record): `QuasarLoadMacro` did that as the `SFPLOADMACRO` issued. A store to `SrcS` with bit 10 of `Addr` (`Done`) set hands bank `Bank` to Packer 1 as it executes; a `SrcS` row of 12 or more (24 or more for a 16-bit mode or `MOD0_FMT_INT32_SM`) is `UndefinedBehavior`. A store of `LReg[16]` that an instruction scheduled by a later `SFPLOADMACRO` wrote (before this store's own instruction did, or after) stores `UnpredictableValue`s: how far apart the hardware spaces two `SFPLOADMACRO`s decides which value it gets.

## Instruction scheduling

Any kind of Tensix NOP instruction can fill a gap of instructions that a row below asks for. A bit-6 `SFPNOP` below is a MAD sub-unit byte of a `Sequence` with bit 6 set (so `Insn.VD = 16`) that schedules `SFPNOP` (or an instruction which the MAD sub-unit cannot execute, which becomes `SFPNOP`).

| Situation | Chips | Result | Avoided by |
|---|---|---|---|
| `SFPLOADMACRO` reading `Dst` rows that a Matrix Unit (FPU) instruction writes (or accumulates to), two or fewer unrelated instructions after it | Blackhole | As for [`SFPLOAD`](SFPLOAD.md#instruction-scheduling) | Three or more unrelated instructions between them, or [`STALLWAIT`](STALLWAIT.md) with B8 and C4 before the `SFPLOADMACRO` |
| The same `SFPLOADMACRO` | Quasar | As above | Three or more unrelated instructions between them |
| `SFPLOADMACRO` reading `Dst` rows that a Matrix Unit (FPU) instruction writes, two or fewer unrelated instructions after it, or more if the writer started late | Wormhole | As for [`SFPLOAD`](SFPLOAD.md#instruction-scheduling), which describes a late start | `STALLWAIT` with B8 and C7 before the `SFPLOADMACRO`; three or more unrelated instructions only if the Matrix Unit (FPU) had no earlier work from the thread when the writer was issued |
| A regular Vector Unit (SFPU) instruction issued to a sub-unit for the cycle on which a scheduled instruction arrives there | Quasar, Wormhole, Blackhole | `UndefinedBehavior` (see [Functional model](#functional-model)) | Not issuing it to that sub-unit for that cycle |
| A bit-6 `SFPNOP` reaches the MAD sub-unit on the cycle right after it started an instruction other than `SFPNOP` (issued or scheduled) | Wormhole, Blackhole | Every later [`SFPSWAP`](SFPSWAP.md) (issued or scheduled) writes the value meant for its `VD` to `LReg[16]` instead, leaving `LReg[VD]` unchanged, until the MAD sub-unit next starts an instruction other than `SFPNOP`; a hardware bug | Not setting bit 6 of a MAD sub-unit byte which schedules `SFPNOP` |
| A MAD sub-unit byte with bit 6 set whose entry is no MAD-column instruction (`SFPNOP`, or another sub-unit's instruction) reaches the MAD sub-unit on the cycle right after a scheduled MAD-column instruction executed | Quasar | `UndefinedBehavior`: in practice as in the row above, until the MAD sub-unit next executes a MAD-column instruction | As above |
| A Matrix Unit (FPU) instruction writing the same half of `Dst` after an `SFPLOADMACRO` that schedules an `SFPSTORE`, unless a [`STALLWAIT`](STALLWAIT.md) on condition C14 holds it (or, on another thread, a hand-over behind one) | Wormhole | `UndefinedBehavior`, as with a regular [`SFPSTORE`](SFPSTORE.md#instruction-scheduling); in practice the Matrix Unit's write is lost if the two write in the same cycle | [`STALLWAIT`](STALLWAIT.md) with block bit B6 and condition C14 before the Matrix Unit (FPU) instruction, which waits until the schedule has drained |
| A Matrix Unit (FPU) instruction or an unpack to `Dst` in the same half of `Dst` after an `SFPLOADMACRO` that schedules an `SFPSTORE`, unless a `STALLWAIT` on condition C11 holds it (or, on another thread, a hand-over behind one) | Blackhole | The store is protected from the other clients of `Dst` for only seven cycles after the `SFPLOADMACRO`; see [`Dst`](Dst.md#blackhole) | `STALLWAIT` with condition C11 and block bit B6 (B3 before an unpack) |
| An instruction reads an `LReg` (or `LReg[16]`) on the very next cycle after an instruction in the MAD column writes it, where either of the two was scheduled via `SFPLOADMACRO` | Blackhole | The read observes the old value, and everything the reading instruction computes from it is `UnpredictableValue` | At least one cycle between them |
| [`SFPCONFIG`](SFPCONFIG.md) changes `LoadMacroConfig.Sequence` or `LoadMacroConfig.Misc`, and the very next Vector Unit (SFPU) instruction is `SFPLOADMACRO` | Quasar, Wormhole, Blackhole | `UndefinedBehavior`: that `SFPLOADMACRO` might observe either the old value or the new value | An [`SFPNOP`](SFPNOP.md) instruction immediately after `SFPCONFIG` |
| `SFPCONFIG` writes `LoadMacroConfig.Sequence[i]` and the next Vector Unit (SFPU) instruction is an `SFPLOADMACRO` of sequence `i` | Quasar | `UndefinedBehavior` | As above |
| `SFPCONFIG` changes `LoadMacroConfig.InstructionTemplate[i]`, and an instruction scheduled via `SFPLOADMACRO` from that template executes on the very next cycle | Quasar, Wormhole, Blackhole | `UndefinedBehavior`: it might be either the old or the new instruction | As above |
| `SFPCONFIG` changes `LoadMacroConfig.InstructionTemplate[i]`, and the very next Vector Unit (SFPU) instruction is written to `InstructionTemplate[j]` by way of `VD ≥ 12` (see `LaneConfig.DISABLE_BACKDOOR_LOAD`) | Quasar, Wormhole, Blackhole | `InstructionTemplate[i]` is `UnpredictableValue`: either the value from `SFPCONFIG` or the instruction bits of that next instruction | An `SFPNOP` instruction between them |
| An [`SFPSWAP`](SFPSWAP.md) is written to `InstructionTemplate[VD - 12]` by way of `VD ≥ 12` | Wormhole | The very next Vector Unit (SFPU) instruction is executed twice, and either execution can meet an instruction scheduled by an earlier `SFPLOADMACRO`, as described above | An `SFPNOP` instruction immediately after such an `SFPSWAP` |

On Wormhole and Blackhole, if the store's delay counts issued instructions, the instructions that release it go before that `STALLWAIT`: a `STALLWAIT` on C14 (Wormhole) or C11 (Blackhole) that holds them is `UndefinedBehavior` (in practice the thread hangs).

On Wormhole, nothing holds a Matrix Unit (FPU) instruction back while a scheduled `SFPSTORE` waits, whichever kind of delay it has. For example, an `SFPLOADMACRO` whose store has a delay of 4 cycles, then an `SFPLOADI`, then an `ELWADD` into other rows of the same half loses the `ELWADD`'s write, as does a delay of 7 cycles with three `NOP`s before the `ELWADD`.

On Blackhole, the automatic stalling described in [`SFPMAD`](SFPMAD.md#instruction-scheduling) does not apply to instructions scheduled via `SFPLOADMACRO`, and whether two instructions end up on consecutive cycles can depend on issue timing.

On Wormhole, the instruction after such an `SFPSWAP` does everything twice: e.g. `SFPIADD` adds its immediate twice, `SFPPUSHC` pushes twice, `SFPPOPC` pops twice, and `SFPLOADMACRO` acts as two `SFPLOADMACRO` instructions back to back. Other instructions written to `InstructionTemplate` this way don't do this, and on Blackhole an `SFPSWAP` doesn't either: the next instruction executes once.

For the purpose of writing to `InstructionTemplate[VD - 12]` via `VD ≥ 12`, the `VD` field of [`SFPLOAD`](SFPLOAD.md), [`SFPLOADI`](SFPLOADI.md), [`SFPSTORE`](SFPSTORE.md) and [`SFPLUT`](SFPLUT.md) is in bits 23:20 of the instruction, and that of every other instruction is in bits 7:4. `SFPCONFIG` and `SFPLOADMACRO` are never written to `InstructionTemplate` this way.

On Quasar, while instructions scheduled by `SFPLOADMACRO` have yet to execute (or a scheduled MAD-column result has yet to land):
* Issuing a MAD-column instruction, `SFPCONFIG`, `SFPSWAP`, `SFPTRANSP` or `SFPSHFT2` in modes 0 through 4 is `UnsupportedFunctionality`.
* An instruction for another unit that touches neither `Dst` nor `SrcS` can be issued (for example `NOP`, `SETRWC`, `INCRWC`, `STALLWAIT`, `SEMPOST`, the Scalar Unit's and the Configuration Unit's instructions, and a `CLEARDVALID` that touches neither `SrcS` nor the Vector Unit's side of `Dst`); so can packs, Packer 1's and Unpacker 2's `SrcS` work, unpacks to `SrcA` or `SrcB`, Matrix Unit instructions and unpacks to `Dst`, as below. Anything else is `UnsupportedFunctionality`.
* The issue stage holds a Matrix Unit write of `Dst`, and an unpack's write of `Dst`, until every scheduled store to `Dst` has written (three cycles after the cycle it executes in), except a Matrix Unit write issued right after an `SFPLOADMACRO` whose store is the only one pending: the issue stage misses that one (a hardware bug), and where the two write the same datum, both the store's value and the Matrix Unit's are `UnpredictableValue`. Whether an earlier `SFPLOADMACRO`'s store is still pending then depends on timing, so software can't count on it to hold the write. If a store that waits is held up by a sub-unit whose delay kind waits for issued instructions, the hold is `UnsupportedFunctionality` (in practice the thread can hang).
* A Matrix Unit read or a pack of a `Dst` datum that a scheduled store writes reads an `UnpredictableValue` unless it waits for the Vector Unit, however many other instructions come between them: a `STALLWAIT` on condition C18 that holds it, or on another thread a hand-over after one ([`Dst`](Dst.md#races-on-quasar)). This holds for a cancelled store too.
* An unpack to `Dst` writes about 17 cycles after it issues. An `SFPLOADMACRO` that loads rows an unpack to `Dst` (by any thread, without a `STALLWAIT` on Unpacker 0 since) wrote loads `UnpredictableValue`s, and if its store writes such rows, the store writes `UnpredictableValue`s.
* A [`STALLWAIT`](STALLWAIT.md) whose condition waits for the Vector Unit waits until the schedule has run and the last MAD-column result has landed.
* An entry with `Sel` 0 that cancels a scheduled store ([above](#quasars-schedule)) writes nothing, and the issue stage no longer waits for it; the rows its `SFPLOADMACRO` marked as defined stay so, and the races of [`Dst`](Dst.md#races-on-quasar) still count the store (`ScheduledStore`). Cancelling a store to `SrcS` with `Done` set is `UndefinedBehavior`: the bank stopped being the Vector Unit's as the `SFPLOADMACRO` issued, and Packer 1 never gets it.
