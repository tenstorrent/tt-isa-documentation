# Tensix Backend Configuration

Instruction descriptions assume the presence of the global variables `Config` and `ThreadConfig`, which (along with, on Blackhole, `ConfigDualWrite`) are mapped (one immediately after the other) into the address space of RISCV B / T0 / T1 / T2 starting at address `TENSIX_CFG_BASE` (on Quasar, see [RISCV access on Quasar](#riscv-access-on-quasar)):

```c
uint32_t Config[2][CFG_STATE_SIZE * 4];
uint32_t ConfigDualWrite[CFG_STATE_SIZE * 4]; // Blackhole only
uint32_t ShadowConfig[80]; // Quasar only: see RISCV access on Quasar
struct {uint16_t Value, Padding[7];} ThreadConfig[3][THD_STATE_SIZE]; // On Blackhole, Padding[1]: 4 bytes per entry
```

The `ThreadConfig` variable contains assorted thread-specific configuration fields, with one bank per Tensix thread. In instruction descriptions, `ThreadConfig[i].Field` is shorthand for `(ThreadConfig[i][Field_ADDR32].Value & Field_MASK) >> Field_SHAMT`. The `[3]` is always indexed as `[CurrentThread]`, so that Tensix thread T0 accesses `ThreadConfig[0]`, Tensix thread T1 accesses `ThreadConfig[1]`, and Tensix thread T2 accesses `ThreadConfig[2]`.

The `Config` variable contains assorted thread-agnostic configuration fields, with two banks (any Tensix thread can access any bank). In instruction descriptions, `Config[i].Field` is shorthand for `(Config[i][Field_ADDR32] & Field_MASK) >> Field_SHAMT`.

Instructions access the bank selected by the issuing thread's `ThreadConfig[CurrentThread].CFG_STATE_ID_StateID`. On Blackhole, setting that field to 1 (using [`SETC16`](SETC16.md)) is `UnsupportedFunctionality`, so in supported use every thread stays at state 0 and instructions only ever access `Config[0]`.

On Quasar, there is a single configuration state: instructions only ever access `Config[0]`, and there is no `CFG_STATE_ID_StateID`. `CFG_STATE_SIZE * 4` is 376 there. `Config[0][j]` keeps only the bits that the fields of word `j` define; a read returns 0 in every other bit.

Additionally:
- `Config[i].Packers[0].Field` is `Config[i].THCON_SEC0_REG1_Field`
- `Config[i].Packers[1].Field` is `Config[i].THCON_SEC0_REG8_Field`
- `Config[i].Packers[2].Field` is `Config[i].THCON_SEC1_REG1_Field`
- `Config[i].Packers[3].Field` is `Config[i].THCON_SEC1_REG8_Field`

On Blackhole, writes to `ConfigDualWrite[j]` are equivalent to simultaneously writing to both `Config[0][j]` and `Config[1][j]`. Reads from `ConfigDualWrite` are `UnsupportedFunctionality`; in practice, a read from `ConfigDualWrite[j]` is equivalent to reading from `Config[0][j]`.

See `cfg_defines.h` ([Wormhole](https://github.com/tenstorrent/tt-metal/blob/bc8bf6c8d8533501480d9154777749abe1ed846a/tt_metal/hw/inc/wormhole/wormhole_b0_defines/cfg_defines.h), [Blackhole](https://github.com/tenstorrent/tt-metal/blob/81989dcdb8f9b340c932ae7a71a346f4f08703eb/tt_metal/hw/inc/blackhole/cfg_defines.h)) for all of the `Field_ADDR32`, `Field_MASK`, and `Field_SHAMT` values. Note that `cfg_defines.h` is divided up into multiple sections; the `// Registers for THREAD` section is for indexing into `ThreadConfig`, whereas all of the other sections are for indexing into `Config`.

Only the bits which belong to some field in `cfg_defines.h` have storage. A write to `Config` or `ThreadConfig` (by any instruction, or by RISCV) keeps those bits and drops the others, which then read back as zero; setting a bit which belongs to no field is `NonContractualBehavior`.

Different instructions are used to access these variables:

||Thread-agnostic configuration (`Config`)|Thread-specific configuration (`ThreadConfig`)|
|---|---|---|
|**Tensix implicit read**|Various instructions|Various instructions|
|**Tensix explicit read**|`RDCFG`; on Blackhole and Quasar also [`CFGSHIFTMASK`](CFGSHIFTMASK.md)|No explicit reads|
|**Tensix write**|[`WRCFG`](WRCFG.md), [`RMWCIB`](RMWCIB.md), [`REG2FLOP`](REG2FLOP.md#moving-to-thcon-configuration) (‡); on Blackhole also [`STREAMWRCFG`](STREAMWRCFG.md) and [`CFGSHIFTMASK`](CFGSHIFTMASK.md); on Quasar also [`CFGSHIFTMASK`](CFGSHIFTMASK.md), [`RV_WRCFG`](RV_WRCFG.md) and [`COMMIT_SHADOW`](COMMIT_SHADOW.md)|[`SETC16`](SETC16.md)|
|**RISCV read**|`lw`, `lh`, `lhu`, `lb`, `lbu`|`lw`, `lh`, `lhu`, `lb`, `lbu`|
|**RISCV write**|`sw` only|No RISCV writes|

(‡) `REG2FLOP` can only be used to write to a subset of the thread-agnostic configuration.

## RISCV writes to `Config`

Although RISCV cores can use `sw` instructions to write to `Config`, the programmer needs to be aware that RISCV execution and Tensix execution proceed asynchronously from each other: once a Tensix instruction has been pushed, it will _eventually_ execute, but a variable number of RISCV instructions might execute before the Tensix instruction executes. The programmer also needs to be aware that the RISCV cores can reorder memory writes if the writes are against different memory regions. On Wormhole, race conditions can arise if the programmer does not consider the dangers in the below paragraphs.

**Danger one (Wormhole):** `sw` to write to `Config`, followed by `sw` to push a Tensix instruction intending to consume this configuration. By default, these two writes can be reordered, causing the Tensix instruction to execute without the new configuration. To guarantee race-free operation, one of the following approaches is recommended:
* Push a Tensix [`WRCFG`](WRCFG.md) or [`RMWCIB`](RMWCIB.md) or [`REG2FLOP`](REG2FLOP.md#moving-to-thcon-configuration) instruction to perform the configuration write, instead of using a RISCV `sw` instruction.
* Push a [`STALLWAIT`](STALLWAIT.md) instruction after writing to `Config` and before pushing the instruction of interest, where the `STALLWAIT` specifies condition C13 and specifies a block mask which will cause the instruction of interest to wait for that condition.
* Use RISCV [memory ordering](../BabyRISCV/MemoryOrdering.md) techniques to ensure that the write to `Config` has _finished_ before the write to push a Tensix instruction _starts_. One possible sequence of instructions for this is:
```
sw t0, 0(t1)   # Write to Tensix Backend Configuration
lw t2, 0(t1)   # Read back from same address; guaranteed to finish after the store finishes
addi x0, t2, 0 # Consume result of load; guarantees subsequent instructions cannot begin until load finishes
sw t3, 0(t4)   # Push Tensix instruction
```

**Danger two (Wormhole):** `sw` to push a Tensix instruction, followed by `sw` to write to `Config`, where that configuration is intended to be consumed only by future instructions. By default, the instruction pushed _before_ the configuration write might execute _after_ the configuration write, and thus consume the new configuration when it wasn't meant to. To guard against this, RISCV code needs to ensure that the pushed Tensix instruction has started (or ideally finished) execution before performing the `sw` to write to `Config`.

On Blackhole, [Auto TTSync](../BabyRISCV/AutoTTSync.md), once enabled, causes any such mixing by RISCV T0 / T1 / T2 to be fine: the hardware will automatically stall any problematic writes whilst it waits for earlier conflicting writes to complete. Auto TTSync does not cover RISCV B or RISCV NC, and no `STALLWAIT` condition tracks their stores either, so their writes to `Config` need the same care as on Wormhole: either push a Tensix instruction (such as [`WRCFG`](WRCFG.md) or [`RMWCIB`](RMWCIB.md)) to perform the write, or read the written value back and consume it before pushing the instruction that needs it (see [memory ordering](../BabyRISCV/MemoryOrdering.md#enforcing-stronger-ordering)).

## RISCV access on Quasar

On Quasar, each of RISCV T0 through T3 has `Config[0]` mapped into its address space twice: word `i` at `0x0082_0000 + 4 * i` (the low window, `i` from 0 to 375) and again at `0x0082_0000 + 4 * (376 + i)` (the live window). Use `sw` to store and `lw` to load; a byte or halfword store, and an access past the live window, is `UnsupportedFunctionality`.

A store through either window is seen by every Tensix instruction that its RISCV pushes after the store, and by none of the instructions pushed before it that read or write configuration, so neither of the dangers above arises on Quasar. This section describes the instruction classes as they are after reset; [`RESOURCEDECL`](RESOURCEDECL.md) can change which instructions count as reading or writing configuration.

Words 0 through 79 (the ALU, unpacker and packer configuration) also have a shadow copy, `ShadowConfig` (0 after reset), which a low-window access of those words can reach instead of `Config[0]`. A low-window load of one of them made while a configuration-writing instruction (`WRCFG`, `RMWCIB`, `CFGSHIFTMASK`, `RV_WRCFG`, [`COMMIT_SHADOW`](COMMIT_SHADOW.md), `MOP` or `REPLAY`) that the same RISCV pushed earlier has not yet left its thread's instruction buffer reads the shadow copy, and so does every later low-window load of words 0 through 79 by that RISCV until a later instruction it pushes has left the instruction buffer. The shadow copy holds the RISCV's own store to the word if it made one in that time, and otherwise an older value (0 after reset), not what the configuration-writing instruction wrote. A load through the live window always reads `Config[0]`, the value the backend units see, so software that loads configuration it has just had a Tensix instruction write should load it through the live window.

## Special cases

RISCV cores cannot directly write to `ThreadConfig` using store instructions. Instead they need to push a [`SETC16`](SETC16.md) instruction.

The [`REG2FLOP`](REG2FLOP.md#moving-to-thcon-configuration) instruction can only write to `Config[i][j]` when `THCON_CFGREG_BASE_ADDR32 ≤ j < GLOBAL_CFGREG_BASE_ADDR32`.

Writes to `Config[i][j]` with `j >= GLOBAL_CFGREG_BASE_ADDR32` will write to _both_ `Config[0][j]` and `Config[1][j]`. Instruction descriptions therefore often use the shorthand `Config.Field` when `Field_ADDR32 >= GLOBAL_CFGREG_BASE_ADDR32`, as there is only ever one value of the field.

In most cases, writes to `Config` or `ThreadConfig` will be picked up by a subsequent Tensix instruction which (either implicitly or explicitly) reads from `Config` or `ThreadConfig`. However, in a few cases writes cause an immediate effect. A write of `Value` to `Config[i][j]` by a RISCV store instruction or by [`WRCFG`](WRCFG.md), `Value` holding only the bits which have storage, does this:

```c
void ConfigWrite(uint1_t i, uint32_t j, uint32_t Value) {
  if (j >= GLOBAL_CFGREG_BASE_ADDR32) {
    Config[0][j] = Value;
    Config[1][j] = Value;
  } else {
    Config[i][j] = Value;
  }
  if (j == STATE_RESET_EN_ADDR32) {
    if (TTArchitecture == Quasar) {
      NonContractualBehavior(); // Clears nothing on Quasar
    } else {
      for (unsigned k = 0; k < GLOBAL_CFGREG_BASE_ADDR32; ++k) {
        Config[i][k] = 0; // instantaneous
      }
    }
  } else if (j == PRNG_SEED_Seed_Val_ADDR32) {
    SeedPRNGs(Value); // On Wormhole over the following 250 or so cycles, and only while the Vector Unit's clock runs;
                      // on Blackhole over the following 1800 or so cycles
  } else if (j == RISCV_IC_INVALIDATE_InvalidateAll_ADDR32) {
    InvalidateInstructionCaches(Value); // bit 0 RISCV B, bits 1 to 3 RISCV T0 to T2, bit 4 RISCV NC
  }
}
```

`SeedPRNGs` (re-)seeds all the PRNGs (see [the Vector Unit's PRNG](VectorUnit.md#prng)), and `InvalidateInstructionCaches` invalidates the instruction caches of the baby RISCV cores whose bits are set. Beyond that:
  * A 128-bit [`WRCFG`](WRCFG.md) that writes `STATE_RESET_EN_ADDR32` as one of its four words stores all four before clearing, so its other three words are cleared too, not left with the values it wrote.
  * On Wormhole and Blackhole, [`RMWCIB`](RMWCIB.md) only changes the stored value. Its write to `STATE_RESET_EN_ADDR32` clears nothing. Its write to `PRNG_SEED_Seed_Val_ADDR32` or `RISCV_IC_INVALIDATE_InvalidateAll_ADDR32` seeds or invalidates nothing, which software should not rely on (`NonContractualBehavior`).
  * On Quasar, a write to `STATE_RESET_EN_ADDR32` clears nothing, whatever the writer (for `RMWCIB`, one whose mask selects at least one bit), which software should not rely on (`NonContractualBehavior`). A write to `PRNG_SEED_Seed_Val_ADDR32` seeds the PRNGs whether it comes from a RISCV store, [`WRCFG`](WRCFG.md) or [`RMWCIB`](RMWCIB.md) (one whose mask selects at least one bit), and a write to either seed override word takes effect at once (see [the Vector Unit's PRNG](VectorUnit.md#prng)). The watchpoints described next are a debug facility, and using them is `NonContractualBehavior`.
  * On Quasar, `CFG_WATCHPOINTS_<k>` (words 240 to 243, for `k` from 0 to 3) each hold `lo_addr` (bits 10:0), `hi_addr` (bits 21:11) and `enable` (bit 31). A RISCV store to `Config[0][j]` through either window, and an `RMWCIB` or [`CFGSHIFTMASK`](CFGSHIFTMASK.md) of word `j`, is checked at `j`; a `WRCFG` is checked once, at its `CfgIndex`, even when it writes four words and even when `CfgIndex` is 376 or more (when it writes nothing). If some watchpoint with `enable` set, as it was before the write, has `lo_addr <= j <= hi_addr`, the debug register `CFG_WATCHPOINT_STATUS` becomes `(k << 30) | j` for the lowest such `k`, and the RISCV whose store it was gets hardware interrupt 9 of its PIC, which is recorded (in that RISCV's `HW_INT_STATUS`) only if bit 9 of its `HW_INT_ENABLE` is set. An [`RV_WRCFG`](RV_WRCFG.md) is checked once, at `Operand0 & 0x7ff`, even when it writes two words, and [`COMMIT_SHADOW`](COMMIT_SHADOW.md) is never checked. For a Tensix instruction's write, RISCV T0 gets the interrupt, whichever thread issued the instruction. What a RISCV does once an enabled interrupt is recorded is up to its PIC, and is not described here. A load is never checked.
  * On Quasar, `FMT_CTRL_RESET_PACKER0_EXP_STATS` and `FMT_CTRL_RESET_PACKER1_EXP_STATS` (bits 2 and 3 of `FMT_CTRL_RESET_PACKER0_EXP_STATS_ADDR32`) were meant to reset packer 0's or packer 1's [exponent statistics](SETDMAREG.md#exponent-statistics-on-quasar) when written, but due to a hardware bug a write to them resets nothing on its own: the reset happens only if the configuration write in the very next cycle sets bit 2 (packer 0) or bit 3 (packer 1) of its mask in a word `j` with `j % 4 == 2`, which software cannot arrange. Software should not set either bit: a write that sets one is `NonContractualBehavior`. When the next configuration write after a write to `FMT_CTRL_RESET_PACKER0_EXP_STATS_ADDR32` (from any RISCV core or thread) is such a write, that packer's statistics become `UnpredictableValue()`.

Writes to `ThreadConfig` have these immediate effects:
  * On Wormhole, writing to any of `ThreadConfig[i][CG_CTRL_EN_Regblocks_ADDR32]` or `ThreadConfig[i][CG_CTRL_EN_Hyst_ADDR32]` or `ThreadConfig[i][CG_CTRL_KICK_Regblocks_ADDR32]` (using `SETC16`) will have an immediate effect on the clock gaters.
  * Writing to `ThreadConfig[i][UNPACK_MISC_CFG_CfgContextCntReset_0_ADDR32]` or `ThreadConfig[i][UNPACK_MISC_CFG_CfgContextCntReset_1_ADDR32]` (using `SETC16`) will reset the unpacker configuration context counters associated with thread `i`.

A few configuration fields affect RISCV cores rather than affecting backend execution:
  * `Config[0].DISABLE_RISC_BP_Disable_main`, `Config[0].DISABLE_RISC_BP_Disable_trisc`, and `Config[0].DISABLE_RISC_BP_Disable_ncrisc` are used to entirely disable the RISCV branch predictors. Setting `Disable_trisc` or `Disable_ncrisc` is `UnsupportedFunctionality`.
  * `Config[0].DISABLE_RISC_BP_Disable_bmp_clear_main`, `Config[0].DISABLE_RISC_BP_Disable_bmp_clear_trisc`, and `Config[0].DISABLE_RISC_BP_Disable_bmp_clear_ncrisc` are used to partially disable one feature of the RISCV branch predictors. The RISCV cores are not designed to operate with a partially disabled branch predictor, so software should leave these fields set to false; setting any of them is `UnsupportedFunctionality`.
  * On Wormhole, `Config.TRISC_RESET_PC_OVERRIDE_Reset_PC_Override_en`, `Config.TRISC_RESET_PC_SEC0_PC`, `Config.TRISC_RESET_PC_SEC1_PC`, and `Config.TRISC_RESET_PC_SEC2_PC` affect the initial value of `pc` when RISCV T0 / T1 / T2 come out of reset.
  * On Wormhole, `Config.NCRISC_RESET_PC_OVERRIDE_Reset_PC_Override_en` and `Config.NCRISC_RESET_PC_PC` affect the initial value of `pc` when RISCV NC comes out of reset.
  * `Config.BRISC_END_PC_PC`, `Config.TRISC_END_PC_SEC0_PC`, `Config.TRISC_END_PC_SEC1_PC`, `Config.TRISC_END_PC_SEC2_PC`, and `Config.NOC_RISC_END_PC_PC` configure an address upper bound for the RISCV instruction cache prefetchers.
  * `Config.RISC_PREFETCH_CTRL_Enable_Brisc`, `Config.RISC_PREFETCH_CTRL_Enable_Trisc`, and `Config.RISC_PREFETCH_CTRL_Enable_NocRisc` are used to enable/disable the RISCV instruction cache prefetchers.
  * `Config.RISC_PREFETCH_CTRL_Max_Req_Count` is used to limit the number of in-flight requests each RISCV instruction cache prefetcher can have.
  * On Blackhole, `Config[i].RISC_DEST_ACCESS_CTRL_SEC[j].no_swizzle`, `Config[i].RISC_DEST_ACCESS_CTRL_SEC[j].unsigned_int`, and `Config[i].RISC_DEST_ACCESS_CTRL_SEC[j].fmt` are used to configure [how `Dst` is exposed to RISCV T0 / T1 / T2](Dst.md#riscv-access-to-dst).
  * On Blackhole, `ThreadConfig[i].TENSIX_TRISC_SYNC_TrackGlobalCfg`, `ThreadConfig[i].TENSIX_TRISC_SYNC_EnSubdividedCfgForUnpacr`, `ThreadConfig[i].TENSIX_TRISC_SYNC_TrackGPR`, `ThreadConfig[i].TENSIX_TRISC_SYNC_TrackTDMARegs`, and `ThreadConfig[i].TENSIX_TRISC_SYNC_TrackTensixInstructions` are used to configure Auto TTSync (along with the `RESOURCEDECL` instruction).

## Other configuration spaces

Though most configuration lives in either `Config` or `ThreadConfig`, some configuration lives elsewhere:
* The [Replay Expanders](REPLAY.md) are configured in-band using (a mode of) the [`REPLAY`](REPLAY.md) instruction.
* The [MOP Expanders](MOPExpander.md) have separate write-only configuration mapped into the RISCV address space.
* The majority of the configuration for the Vector Unit (SFPU) lives in its `LaneConfig` and `LoadMacroConfig`, which is set in-band using [`SFPCONFIG`](SFPCONFIG.md).
* A few pieces of packer and unpacker configuration are set exclusively via [TDMA-RISC](../TDMA-RISC.md).
* Packers and unpackers make use of [ADCs](ADCs.md), which are technically auto-incrementable addressing counters rather than configuration, but similarly act as implicit state used by an instruction.
* Matrix Unit (FPU) and Vector Unit (SFPU) instructions make use of [RWCs](RWCs.md), which are technically auto-incrementable addressing counters rather than configuration, but similarly act as implicit state used by an instruction.

## Debug registers

`Config` and `ThreadConfig` are not mapped into the address space of RISCV NC, nor into the address space visible to the NoC, but debug functionality exists to allow these clients to read backend configuration: if the value `x` is written to `RISCV_DEBUG_REG_CFGREG_RD_CNTL`, then a few cycles later, hardware will perform the equivalent of `RISCV_DEBUG_REG_CFGREG_RDDATA = ((uint32_t*)TENSIX_CFG_BASE)[x & 0x7ff]`. This pair of debug registers exists in the "Tile control / debug / status registers" memory region, which is accessible to all RISCV cores and to external clients via the NoC.
