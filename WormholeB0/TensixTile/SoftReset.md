# Soft Reset

> [!CAUTION]
> There is no hardware functionality for atomically setting or clearing individual bits of any of the registers described on this page, so software needs to perform read-modify-write sequences, and software needs to enforce its own mutual exclusion if it wants such sequences to be free of data races.

## `RISCV_DEBUG_REG_SOFT_RESET_0`

**Address:** `0xFFB1_21B0`

|Bit index|Purpose|
|--:|---|
|0|[Unpacker soft reset](#unpacker-soft-reset)|
|1|[Unpacker soft reset](#unpacker-soft-reset)|
|2|[Packer 0 soft reset](#packer-soft-reset)|
|3|[Packer 1 soft reset](#packer-soft-reset)|
|4|[Packer 2 soft reset](#packer-soft-reset)|
|5|[Packer 3 soft reset](#packer-soft-reset)|
|6|[Mover soft reset](#mover-soft-reset)|
|7|[Unpacker soft reset](#unpacker-soft-reset)|
|8|[TDMA-RISC soft reset](#tdma-risc-soft-reset) and [glue soft reset](#glue-soft-reset)|
|9|[THCON configuration soft reset](#thcon-configuration-soft-reset) and [Scalar Unit (ThCon) soft reset](#scalar-unit-thcon-soft-reset)|
|10|[Matrix Unit (FPU) soft reset](#matrix-unit-fpu-soft-reset) and [Vector Unit (SFPU) soft reset](#vector-unit-sfpu-soft-reset) and [SrcA data soft reset](#srca-data-soft-reset) (all columns), and on Blackhole [SrcB data soft reset](#srcb-data-soft-reset)|
|11|[RISCV B soft reset](#riscv-soft-reset)|
|12|[RISCV T0 soft reset](#riscv-soft-reset)|
|13|[RISCV T1 soft reset](#riscv-soft-reset)|
|14|[RISCV T2 soft reset](#riscv-soft-reset)|
|15|[`SrcA` `AllowedClient` soft reset](#srca-allowedclient-soft-reset)|
|16|[`SrcB` `AllowedClient` soft reset](#srcb-allowedclient-soft-reset) and [`SrcB` data soft reset](#srcb-data-soft-reset)|
|17|[Packer `Dst` connection soft reset](#packer-dst-connection-soft-reset) and [`ZEROACC` soft reset](#zeroacc-soft-reset)|
|18|[RISCV NC soft reset](#riscv-soft-reset)|
|19|[`SrcA` data soft reset](#srca-data-soft-reset) (columns 0-3)|
|20|[`SrcA` data soft reset](#srca-data-soft-reset) (columns 4-7)|
|21|[`SrcA` data soft reset](#srca-data-soft-reset) (columns 8-11)|
|22|[`SrcA` data soft reset](#srca-data-soft-reset) (columns 12-15)|
|23|On Blackhole, Automatic TTSync soft reset; on Wormhole, no effect|
|≥24|No effect|

## `RISCV_DEBUG_REG_DISABLE_RESET` (Blackhole only)

**Address:** `0xFFB1_2224`

Any access to this register is `UnsupportedFunctionality`.

|Bit index|Purpose|
|--:|---|
|0|If `false`, RISCV T0 soft reset will reset RISCV T0's local data RAM. If `true`, it won't|
|1|If `false`, RISCV T0 soft reset will reset RISCV T0's debug `DR` registers. If `true`, it won't|
|2|If `false`, RISCV T1 soft reset will reset RISCV T1's local data RAM. If `true`, it won't|
|3|If `false`, RISCV T1 soft reset will reset RISCV T1's debug `DR` registers. If `true`, it won't|
|4|If `false`, RISCV T2 soft reset will reset RISCV T2's local data RAM. If `true`, it won't|
|5|If `false`, RISCV T2 soft reset will reset RISCV T2's debug `DR` registers. If `true`, it won't|
|6|If `false`, RISCV B soft reset will reset RISCV B's local data RAM. If `true`, it won't|
|7|If `false`, RISCV B soft reset will reset RISCV B's debug `DR` registers. If `true`, it won't|
|8|If `false`, RISCV NC soft reset will reset RISCV NC's local data RAM. If `true`, it won't|
|9|If `false`, RISCV NC soft reset will reset RISCV NC's debug `DR` registers. If `true`, it won't|
|≥10|No effect|

## `RISCV_DEBUG_REG_TRISC_RESET_PC_OVERRIDE` (Blackhole only)

**Address:** `0xFFB1_2234`

|Bit index|Purpose|
|--:|---|
|0|If `true`, RISCV T0's initial `pc` when coming out of soft reset will come from `RISCV_DEBUG_REG_TRISC0_RESET_PC`. <br/>If `false`, it'll instead be the fixed value `0x06000`|
|1|If `true`, RISCV T1's initial `pc` when coming out of soft reset will come from `RISCV_DEBUG_REG_TRISC1_RESET_PC`.<br/>If `false`, it'll instead be the fixed value `0x0A000`|
|2|If `true`, RISCV T2's initial `pc` when coming out of soft reset will come from `RISCV_DEBUG_REG_TRISC2_RESET_PC`.<br/>If `false`, it'll instead be the fixed value `0x0E000`|
|≥3|No effect|

## `RISCV_DEBUG_REG_TRISC0_RESET_PC` (Blackhole only)

**Address:** `0xFFB1_2228`

|First&nbsp;bit|#&nbsp;Bits|Purpose|
|--:|--:|---|
|0|32|Initial `pc` for RISCV T0, used when bit #0 of `RISCV_DEBUG_REG_TRISC_RESET_PC_OVERRIDE` is set|

## `RISCV_DEBUG_REG_TRISC1_RESET_PC` (Blackhole only)

**Address:** `0xFFB1_222C`

|First&nbsp;bit|#&nbsp;Bits|Purpose|
|--:|--:|---|
|0|32|Initial `pc` for RISCV T1, used when bit #1 of `RISCV_DEBUG_REG_TRISC_RESET_PC_OVERRIDE` is set|

## `RISCV_DEBUG_REG_TRISC2_RESET_PC` (Blackhole only)

**Address:** `0xFFB1_2230`

|First&nbsp;bit|#&nbsp;Bits|Purpose|
|--:|--:|---|
|0|32|Initial `pc` for RISCV T2, used when bit #2 of `RISCV_DEBUG_REG_TRISC_RESET_PC_OVERRIDE` is set|

## `RISCV_DEBUG_REG_NCRISC_RESET_PC_OVERRIDE` (Blackhole only)

**Address:** `0xFFB1_223C`

|Bit index|Purpose|
|--:|---|
|0|If `true`, RISCV NC's initial `pc` when coming out of soft reset will come from `RISCV_DEBUG_REG_NCRISC_RESET_PC`.<br/>If `false`, it'll instead be the fixed value `0x12000`|
|≥1|No effect|

## `RISCV_DEBUG_REG_NCRISC_RESET_PC` (Blackhole only)

**Address:** `0xFFB1_2238`

|First&nbsp;bit|#&nbsp;Bits|Purpose|
|--:|--:|---|
|0|32|Initial `pc` for RISCV NC, used when bit #0 of `RISCV_DEBUG_REG_NCRISC_RESET_PC_OVERRIDE` is set|

## RISCV soft reset

Each RISCV core has a single reset bit associated with it, which low-level software can make use of. The constants `RISCV_SOFT_RESET_0_BRISC`, `RISCV_SOFT_RESET_0_TRISCS`, and `RISCV_SOFT_RESET_0_NCRISC` are available as names for the appropriate bit masks.

**Upon entering soft reset:** Any in-flight RISCV instructions are aborted (what an in-flight store writes to memory is `UnpredictableValue`). Software should keep the bit set for more than a few cycles, for example by reading `RISCV_DEBUG_REG_SOFT_RESET_0` back between the store that sets the bit and the store that clears it: setting and clearing it with two back-to-back stores is `UndefinedBehavior`, as in practice it can leave RISCV T<sub>i</sub> stopped without being reset, until the bit is next set for longer. For RISCV T<sub>i</sub>, any Tensix instructions either in the T<sub>i</sub> [MOP Expander](../../TensixTile/TensixCoprocessor/MOPExpander.md) or in the FIFO preceding the MOP Expander will be discarded (a soft reset while the MOP Expander is expanding a `MOP` is `NonContractualBehavior`; it has no known usage), and the T<sub>i</sub> MOP Expander's [configuration](../../TensixTile/TensixCoprocessor/MOPExpander.md#configuration) and the high 16 bits of its mask from [`MOP_CFG`](../../TensixTile/TensixCoprocessor/MOP_CFG.md) are set to zero. The T<sub>i</sub> Wait Gate is not reset, though: a wait instruction latched there by [`STALLWAIT`](../../TensixTile/TensixCoprocessor/STALLWAIT.md) or [`SEMWAIT`](../../TensixTile/TensixCoprocessor/SEMWAIT.md) stays latched, and keeps blocking the Tensix instructions that RISCV T<sub>i</sub> pushes after leaving soft reset until its conditions are met. Holding the other bits of `RISCV_DEBUG_REG_SOFT_RESET_0` in soft reset at the same time doesn't forget it either. Any [mailboxes](../../TensixTile/BabyRISCV/Mailboxes.md) writable by the RISCV will have their contents discarded. All [debug `DR` registers](BabyRISCV/DebugInterface.md) are set to zero (on Blackhole, only if the appropriate bit of `RISCV_DEBUG_REG_DISABLE_RESET` is `false`).

On Wormhole, for RISCV NC, the [PIC](PIC.md) is reset too, and stays in reset for as long as RISCV NC does. On Blackhole, soft reset of RISCV B or RISCV NC instead clears its interrupt enables, which ignore writes for as long as the core is held in soft reset; see the [Blackhole PIC](../../BlackholeA0/TensixTile/PIC.md).

**Whilst held in soft reset:** New RISCV instructions will not start. On Blackhole, for RISCV T<sub>i</sub>, the core's clock keeps running, even if its [clock gating](../../BlackholeA0/TensixTile/ClockGating.md#idle-riscv-cores) is enabled. The RISCV frontend will not perform any instruction reads against L1 nor against [core-local instruction RAM](../../TensixTile/BabyRISCV/InstructionRAM.md). Writes to [debug `DR` registers](BabyRISCV/DebugInterface.md) are discarded (on Blackhole, only if the appropriate bit of `RISCV_DEBUG_REG_DISABLE_RESET` is `false`).

**Upon leaving soft reset:** For RISCV T<sub>i</sub>, the [PCBuf](../../TensixTile/BabyRISCV/PCBufs.md) from RISCV B to RISCV T<sub>i</sub> will have its FIFO contents discarded. All branch predictor history will be forgotten. The [instruction cache](../../TensixTile/BabyRISCV/InstructionCache.md) will be invalidated. On Blackhole, if the appropriate bit of `RISCV_DEBUG_REG_DISABLE_RESET` is `false`, the local data RAM will begin reinitializing itself to zero. All GPRs (on Blackhole, also FPRs, and for RISCV T2 vector registers) will be set to zero; on Blackhole, the CSRs will return to their reset values too (for example `cfg0`, whatever was written to it before); and `pc` will be set according to the below table.

<table><thead><th/><th>Initial <code>pc</code> when coming out of soft reset</th></thead>
<tr><th align="left">RISCV B</th><td align="right"><code>0x00000</code></td></tr>
<tr><th align="left">RISCV T0</th><td align="right"><code>Config.TRISC_RESET_PC_OVERRIDE_Reset_PC_Override_en.Bit[0] ? Config.TRISC_RESET_PC_SEC0_PC : 0x06000</code><br/>Blackhole: <code>RISCV_DEBUG_REG_TRISC_RESET_PC_OVERRIDE.Bit[0] ? RISCV_DEBUG_REG_TRISC0_RESET_PC : 0x06000</code></td></tr>
<tr><th align="left">RISCV T1</th><td align="right"><code>Config.TRISC_RESET_PC_OVERRIDE_Reset_PC_Override_en.Bit[1] ? Config.TRISC_RESET_PC_SEC1_PC : 0x0A000</code><br/>Blackhole: <code>RISCV_DEBUG_REG_TRISC_RESET_PC_OVERRIDE.Bit[1] ? RISCV_DEBUG_REG_TRISC1_RESET_PC : 0x0A000</code></td></tr>
<tr><th align="left">RISCV T2</th><td align="right"><code>Config.TRISC_RESET_PC_OVERRIDE_Reset_PC_Override_en.Bit[2] ? Config.TRISC_RESET_PC_SEC2_PC : 0x0E000</code><br/>Blackhole: <code>RISCV_DEBUG_REG_TRISC_RESET_PC_OVERRIDE.Bit[2] ? RISCV_DEBUG_REG_TRISC2_RESET_PC : 0x0E000</code></td></tr>
<tr><th align="left">RISCV NC</th><td align="right"><code>Config.NCRISC_RESET_PC_OVERRIDE_Reset_PC_Override_en ? Config.NCRISC_RESET_PC_PC : 0x12000</code><br/>Blackhole: <code>RISCV_DEBUG_REG_NCRISC_RESET_PC_OVERRIDE ? RISCV_DEBUG_REG_NCRISC_RESET_PC : 0x12000</code></td></tr></table>

On Wormhole, `Config` in the above table is referencing [Tensix backend configuration](../../TensixTile/TensixCoprocessor/BackendConfiguration.md); on Blackhole, the registers are those described above.

## `SrcA` data soft reset

All columns of `SrcA` data can be held in reset as part of bit 10, or groups of four columns can be held in reset using bits 19 through 22. Software is encouraged to use [`ZEROSRC`](../../TensixTile/TensixCoprocessor/ZEROSRC.md) rather than relying heavily on `SrcA` data soft reset.

**Upon entering soft reset:** The relevant columns of `SrcA` (all banks, all rows) will have their data set to zero.

**Whilst held in soft reset:** Instructions writing to the relevant columns of `SrcA` (any bank, any row) will have the writes to those columns discarded.

**Upon leaving soft reset:** No additional action.

## `SrcB` data soft reset

All columns of `SrcB` data can be held in reset as part of bit 16 (and, on Blackhole, bit 10). Software is encouraged to use [`ZEROSRC`](../../TensixTile/TensixCoprocessor/ZEROSRC.md) rather than relying heavily on `SrcB` data soft reset.

**Upon entering soft reset:** The relevant columns of `SrcB` (all banks, all rows) will have their data set to zero.

**Whilst held in soft reset:** Instructions writing to the relevant columns of `SrcB` (any bank, any row) will have the writes to those columns discarded.

**Upon leaving soft reset:** No additional action.

## `SrcA` `AllowedClient` soft reset

Software is encouraged to use [`CLEARDVALID`](../../TensixTile/TensixCoprocessor/CLEARDVALID.md) rather than relying heavily on `SrcA` `AllowedClient` soft reset.

**Upon entering soft reset:**
```c
MatrixUnit.SrcABank = 0;
Unpackers[0].SrcBank = 0;
SrcA[0].AllowedClient = SrcClient::Unpackers;
SrcA[1].AllowedClient = SrcClient::Unpackers;
```

**Whilst held in soft reset:** Instructions will be unable to change `MatrixUnit.SrcABank`, `Unpackers[0].SrcBank`, `SrcA[0].AllowedClient`, or `SrcA[1].AllowedClient`.

**Upon leaving soft reset:** No additional action.

## `SrcB` `AllowedClient` soft reset

Software is encouraged to use [`CLEARDVALID`](../../TensixTile/TensixCoprocessor/CLEARDVALID.md) rather than relying heavily on `SrcB` `AllowedClient` soft reset.

**Upon entering soft reset:**
```c
MatrixUnit.SrcBBank = 0;
Unpackers[1].SrcBank = 0;
SrcB[0].AllowedClient = SrcClient::Unpackers;
SrcB[1].AllowedClient = SrcClient::Unpackers;
```

**Whilst held in soft reset:** Instructions will be unable to change `MatrixUnit.SrcBBank`, `Unpackers[1].SrcBank`, `SrcB[0].AllowedClient`, or `SrcB[1].AllowedClient`.

**Upon leaving soft reset:** No additional action.

## Mover soft reset

**Upon entering soft reset:** Any in-flight [Mover](../../TensixTile/Mover.md) command / instruction will be aborted.

**Whilst held in soft reset:** Tensix [`XMOV`](../../TensixTile/TensixCoprocessor/XMOV.md) instructions will be discarded rather than being sent to the mover, [TDMA-RISC](TDMA-RISC.md) mover commands will be discarded rather than being sent to the mover. [`STALLWAIT`](../../TensixTile/TensixCoprocessor/STALLWAIT.md) condition C12 will observe the mover as having no requests outstanding, TDMA-RISC will observe the mover as not busy.

**Upon leaving soft reset:** No additional action.

## Vector Unit (SFPU) soft reset

**Upon entering soft reset:** Any in-flight [Vector Unit (SFPU)](../../TensixTile/TensixCoprocessor/VectorUnit.md) instructions will be aborted, and any instructions scheduled for future execution via [`SFPLOADMACRO`](../../TensixTile/TensixCoprocessor/SFPLOADMACRO.md) will be forgotten.

**Whilst held in soft reset:** New Vector Unit (SFPU) instructions are discarded: they don't wait for the Vector Unit to leave soft reset, and neither does the thread that issued them.

**Upon leaving soft reset:** The Vector Unit's PRNG will be reset. All `LaneConfig` and `LoadMacroConfig` will be set to zero. The conditional execution stack will be emptied, and the conditional execution mode will be set to "unconditional". Every mutable [`LReg`](../../TensixTile/TensixCoprocessor/LReg.md) will be set according to the below table.

<table><thead><tr><th/><th>Value when coming out of soft reset (all lanes)</th></tr></thead>
<tr><th><code>LReg[0]</code><br/>...<br/><code>LReg[7]</code></th><td>Zero</td></tr>
<tr><th><code>LReg[11]</code></th><td><code>-1.0</code> (FP32 format)</td></tr>
<tr><th><code>LReg[12]</code></th><td><code>1.0/512</code> (FP32 format)</td></tr>
<tr><th><code>LReg[13]</code></th><td><code>-0.67487759</code> (FP32 format)</td></tr>
<tr><th><code>LReg[14]</code></th><td><code>-0.34484843</code> (FP32 format)</td></tr>
<tr><th><code>LReg[16]</code></th><td>Zero</td></tr></table>

## Matrix Unit (FPU) soft reset

> [!CAUTION]
> On Blackhole, software should not use bit 10. If it is asserted while a Matrix Unit (FPU) instruction is just starting, the thread that issued that instruction can be left waiting for it forever. Pulsing it can also leave the Matrix Unit discarding its writes to some columns of `Dst` until the next chip reset (Vector Unit and unpacker writes to `Dst` are not affected). Bit 10 only takes effect on cycles where the Matrix Unit's clock is running, so if clock gating is enabled and the Matrix Unit is idle, a pulse of bit 10 might have no effect at all, including on `SrcA` and `SrcB`.

**Upon entering soft reset:** Any in-flight [Matrix Unit (FPU)](../../TensixTile/TensixCoprocessor/MatrixUnit.md) instructions will be aborted.

**Whilst held in soft reset:** New Matrix Unit (FPU) instructions don't wait for the Matrix Unit to leave soft reset, and neither does the thread that issued them. Their writes to `Dst` are discarded, but [`SETRWC`](../../TensixTile/TensixCoprocessor/SETRWC.md) and [`INCRWC`](../../TensixTile/TensixCoprocessor/INCRWC.md) still change the RWCs, and `SETRWC` still gives `SrcA` and `SrcB` banks back to the unpackers. An `UNPACR` writing to `Dst` doesn't wait either, and its writes to `Dst` are discarded.

**Upon leaving soft reset:** The PRNGs optionally used for stochastic rounding will be reset.

## Unpacker soft reset

Bits 0, 1, and 7 collectively serve as soft reset for both unpackers. If any of these bits is set, then all bits should be. The effects described here apply when all bits are set; the bits are not described individually.

**Upon entering soft reset:** Any in-flight `UNPACR` and `UNPACR_NOP` instructions will be aborted.

**Whilst held in soft reset:** New `UNPACR` and `UNPACR_NOP` instructions wait, and so does every later instruction of the thread that issued them; they run once the unpackers leave soft reset. A [`STOREIND`](../../TensixTile/TensixCoprocessor/STOREIND_Src.md) writing to `SrcA` or `SrcB` is not affected: it doesn't wait for the unpackers to leave soft reset, and writes as it would with these bits clear.

**Upon leaving soft reset:** No additional action.

## Packer soft reset

Each packer has a single reset bit associated with it. Note that bit 17 also affects all packers.

**Upon entering soft reset:** Any in-flight [`PACR`](../../TensixTile/TensixCoprocessor/PACR.md) and [`PACR_SETREG`](../../TensixTile/TensixCoprocessor/PACR_SETREG.md) instructions on the relevant packer(s) will be aborted, and any non-empty output buffers sitting before L1 will have their contents discarded. `AccTileSize` and `LastTileSize` will be set to zero on the relevant packer(s) (these are observable via [`SETDMAREG`](../../TensixTile/TensixCoprocessor/SETDMAREG_Special.md) and via [TDMA-RISC](TDMA-RISC.md)). The metadata output FIFO of the relevant packer(s) will be emptied.

**Whilst held in soft reset:** New [`PACR`](../../TensixTile/TensixCoprocessor/PACR.md) instructions are discarded on the relevant packer(s): nothing they would write reaches L1, they don't wait for the packer to leave soft reset, and neither does the thread that issued them. A `PACR` using several packers still runs on the packers not held in soft reset. A [`PACR_SETREG`](../../TensixTile/TensixCoprocessor/PACR_SETREG.md) on a packer held in soft reset is `UnsupportedFunctionality`.

**Upon leaving soft reset:** `l1_dest_addr_offset` will be set to zero on the relevant packer(s) (this can be set again via [TDMA-RISC](TDMA-RISC.md), and can be used as part of the [output address generator](../../TensixTile/TensixCoprocessor/Packers/OutputAddressGenerator.md)).

## Packer `Dst` connection soft reset

Part of bit 17 affects the connection between all packers and `Dst`.

**Upon entering soft reset:** Invokes [the `Reset` function](../../TensixTile/TensixCoprocessor/Packers/ExponentHistogram.md#functional-model) on the exponent histogram of all four packers (software is encouraged to use [`CLREXPHIST`](../../TensixTile/TensixCoprocessor/CLREXPHIST.md) for this, rather than relying heavily on soft reset).

**Whilst held in soft reset:** A [`PACR`](../../TensixTile/TensixCoprocessor/PACR.md) instruction reading from `Dst` is `UndefinedBehavior`. In practice, the thread that issued it doesn't wait for it, but it writes nothing to L1 and never finishes, even after bit 17 leaves soft reset, so anything that later waits for the packers waits forever.

**Upon leaving soft reset:** The PRNGs optionally used for stochastic rounding in the [early format conversion](../../TensixTile/TensixCoprocessor/Packers/FormatConversion.md) will be reset.

## `ZEROACC` soft reset

**Upon entering soft reset:** Behaves as if a [`ZEROACC`](../../TensixTile/TensixCoprocessor/ZEROACC.md) instruction was executed with `Mode == ZEROACC_MODE_ALL_OF_DST` and `Revert == true`. In other words, if a `ZEROACC` instruction had previously been used to set any rows of `Dst` to `Undefined`, those rows revert back to whatever value they held before being set to `Undefined`.

**Whilst held in soft reset:** `ZEROACC` instructions are silently discarded.

**Upon leaving soft reset:** No additional action.

## TDMA-RISC soft reset

**Upon entering soft reset:** _Some_ value is assigned to `Unpackers.SetRegBase`, `Packers.SetRegBase`, and `Packers.SetRegHiScaler`. The command queue for instructing the mover is emptied, and the related `CmdParams` array is set to zero.

**Whilst held in soft reset:** All writes to the [TDMA-RISC](TDMA-RISC.md) memory region are silently discarded.

**Upon leaving soft reset:** No additional action.

## Glue soft reset

**Upon entering soft reset:** No particular action.

**Whilst held in soft reset:** Issuing a [Scalar Unit (ThCon)](../../TensixTile/TensixCoprocessor/ScalarUnit.md), [`PACR`](../../TensixTile/TensixCoprocessor/PACR.md), [`PACR_SETREG`](../../TensixTile/TensixCoprocessor/PACR_SETREG.md), `UNPACR`, `UNPACR_NOP`, or [`XMOV`](../../TensixTile/TensixCoprocessor/XMOV.md) instruction, or having one in flight, is `UndefinedBehavior`. In practice, none of the ones tried waits for bit 8 to be released. On Wormhole, a `PACR`'s writes from packers 2 and 3 never reach L1, while its writes from packers 0 and 1, `UNPACR` to `Dst`, [`STOREIND`](../../TensixTile/TensixCoprocessor/STOREIND_Src.md) to `SrcA`, and [`SETDMAREG`](../../TensixTile/TensixCoprocessor/SETDMAREG.md) behave as they would with bit 8 clear. On Blackhole, `PACR` and `UNPACR` behave as they would with bit 8 clear, and `SETDMAREG` is discarded.

**Upon leaving soft reset:** No additional action.

## THCON configuration soft reset

Software is encouraged to use [`STATE_RESET_EN_ADDR32`](../../TensixTile/TensixCoprocessor/BackendConfiguration.md#special-cases) rather than relying heavily on THCON configuration soft reset.

**Upon entering soft reset:**
```c
for (unsigned j = THCON_CFGREG_BASE_ADDR32; j < GLOBAL_CFGREG_BASE_ADDR32; ++j) {
  Config[0][j] = 0;
  Config[1][j] = 0;
}
```

**Whilst held in soft reset:** All writes to `Config[i][j]` with `THCON_CFGREG_BASE_ADDR32 ≤ j < GLOBAL_CFGREG_BASE_ADDR32` are silently discarded.

**Upon leaving soft reset:** No additional action.

## Scalar Unit (ThCon) soft reset

**Upon entering soft reset:** Doing so while a [Scalar Unit (ThCon)](../../TensixTile/TensixCoprocessor/ScalarUnit.md) instruction taking more than one cycle to execute is in flight is `UndefinedBehavior`. In practice, depending on timing, an in-flight [`ATINCGET`](../../TensixTile/TensixCoprocessor/ATINCGET.md) either completes, or updates L1 without writing its result to the GPR, or does nothing, or leaves the Scalar Unit unable to finish the thread's next `ATINCGET`, so that the thread waits forever.

**Whilst held in soft reset:** [`DMANOP`](../../TensixTile/TensixCoprocessor/DMANOP.md) and [`SETDMAREG`](../../TensixTile/TensixCoprocessor/SETDMAREG.md) instructions can execute, but other [Scalar Unit (ThCon)](../../TensixTile/TensixCoprocessor/ScalarUnit.md) instructions will not start.

**Upon leaving soft reset:** No additional action.
