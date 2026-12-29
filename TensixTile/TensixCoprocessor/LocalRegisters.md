# Local registers

This document describes Quasar.

Each of a Quasar Tensix tile's four Tensix coprocessors has a block of local registers: its debug and control registers, its [PIC](../PIC.md), its RISCV T cores' local data RAMs, its L1 client registers, and a second window onto its [tile counters](SyncUnit.md#tile-counters). Three kinds of requester reach coprocessor `n`'s local registers, each at its own address:
* Its own RISCV T0 through T3, at `0x0080_0000 + Offset` (see the [memory map](../BabyRISCV/README.md#quasar)). A RISCV T core reaches only its own coprocessor's local registers.
* Its Scalar Unit's [`LOADREG`](LOADREG.md) and [`STOREREG`](STOREREG.md), at the same addresses.
* The tile's [data-movement cores](../DataMovement/README.md), at `0x0180_0000 + 0x1_0000 * n + Offset`, for any `n` from 0 to 3.

`Offset` is the address's low 16 bits. A RISCV T core's window is `0x0080_0000` to `0x0080_B3FF`; a data-movement core's window for coprocessor `n` is the whole `0x1_0000` bytes from `0x0180_0000 + 0x1_0000 * n`.

## Blocks

|`Offset`|Block|
|---|---|
|`0x0000` to `0x03B3`|[Debug and control registers](#debug-and-control-registers)|
|`0x0400` to `0x07FF`|[PIC registers](#pic-registers)|
|`0x2000 + 0x2000 * i` to `0x3FFF + 0x2000 * i`, `i` from 0 to 3|RISCV T<sub>i</sub>'s [local data RAM](#local-data-ram)|
|`0xA000` to `0xA0E3`|[L1 client registers](#l1-client-registers)|
|`0xB000` to `0xB3FF`|[Tile counters](#tile-counters)|

An `Offset` that no block covers reads as `0xDEADBEEF`, and a write to it changes nothing; both are `UnsupportedFunctionality`. A word inside a block that the block's table does not list is not described here.

Every register here is a 32-bit word reached by a 32-bit load or store. These blocks have no byte enables: a store narrower than 32 bits writes all four bytes of the word as the bus presents them, which is `NonContractualBehavior`. A load reads the whole word, of which the core keeps the bytes it asked for.

## Debug and control registers

In the table, _Storage_ means a write sets the register and a read returns what was last written (the reset value until then); what the register configures is not described here unless the row links to it. _Hardware state_ means the hardware sets the register: what a read returns, and what a write does, are not described here. A _command_ bit acts once when written with 1 and reads as 0; what it does is not described here.

|Address|Register|Reset|Reads and writes|
|---|---|---|---|
|`0x0080_0000`|`PERF_CNT_INSTRN_THREAD0`|`0x0`|Storage|
|`0x0080_0004`|`PERF_CNT_INSTRN_THREAD1`|`0x0`|Storage|
|`0x0080_0008`|`PERF_CNT_INSTRN_THREAD2`|`0x0`|Storage|
|`0x0080_000C`|`PERF_CNT_TDMA_UNPACK0`|`0x0`|Storage|
|`0x0080_0010`|`PERF_CNT_TDMA_UNPACK1`|`0x0`|Storage|
|`0x0080_0014`|`PERF_CNT_TDMA_UNPACK2`|`0x0`|Storage|
|`0x0080_0018`|`PERF_CNT_FPU0`|`0x0`|Storage|
|`0x0080_001C`|`PERF_CNT_FPU1`|`0x0`|Storage|
|`0x0080_0020`|`PERF_CNT_FPU2`|`0x0`|Storage|
|`0x0080_0024`|`PERF_CNT_ALL`|`0x0`|Storage|
|`0x0080_0028`|`DBG_BUS_CTRL`|`0x0`|Storage|
|`0x0080_002C`|`TENSIX_CREG_READ`|`0x0`|Storage|
|`0x0080_0030`|`DBG_RD_DATA`|`0x0`|Hardware state|
|`0x0080_0034`|`DBG_ARRAY_RD_EN`|`0x0`|Command: a write of 1 to a bit acts once; reads 0|
|`0x0080_0038`|`DBG_ARRAY_RD_CMD`|`0x0`|Storage|
|`0x0080_003C`|`DBG_ARRAY_RD_STATUS`|`0x0`|Hardware state|
|`0x0080_0040`|`DBG_FEATURE_DISABLE`|`0x0`|Storage|
|`0x0080_0044`|`DBG_ARRAY_RD_DATA`|`0x0`|Hardware state|
|`0x0080_0048`|`CG_CTRL_HYST0`|`0x10101010`|Storage; see [clock gating](../ClockGating.md#cg_ctrl_hyst0-to-cg_ctrl_hyst2)|
|`0x0080_004C`|`CG_CTRL_HYST1`|`0x10101010`|Storage; see [clock gating](../ClockGating.md#cg_ctrl_hyst0-to-cg_ctrl_hyst2)|
|`0x0080_0050`|`TENSIX_CREG_RDDATA`|`0x0`|Hardware state|
|`0x0080_0054`|`CG_CTRL_HYST2`|`0x10101010`|Storage; see [clock gating](../ClockGating.md#cg_ctrl_hyst0-to-cg_ctrl_hyst2)|
|`0x0080_0058`|`RISC_DBG_CNTL_0`|`0x0`|Storage|
|`0x0080_005C`|`RISC_DBG_CNTL_1`|`0x0`|Storage|
|`0x0080_0060`|`RISC_DBG_STATUS_0`|`0x0`|Hardware state|
|`0x0080_0064`|`RISC_DBG_STATUS_1`|`0x0`|Hardware state|
|`0x0080_0068`|`TRISC_PC_BUF_OVERRIDE`|`0x0`|Storage|
|`0x0080_006C`|`TRISC_PC_BUF_OVERRIDE1`|`0x0`|Storage|
|`0x0080_0070`|`DBG_INVALID_INSTRN`|`0x0`|Hardware state|
|`0x0080_0074`|`DBG_INSTRN_BUF_CTRL0`|`0x0`|Storage|
|`0x0080_0078`|`DBG_INSTRN_BUF_CTRL1`|`0x0`|Storage|
|`0x0080_007C`|`DBG_INSTRN_BUF_STATUS`|`0x0`|Hardware state|
|`0x0080_0080`|`STOCH_RND_MASK0`|`0xFFFFFFFF`|Storage|
|`0x0080_0084`|`STOCH_RND_MASK1`|`0xFFFFFFFF`|Storage|
|`0x0080_0088`|`STICKY_BITS`|`0x0`|Hardware state (see below)|
|`0x0080_008C`|`PERF_CNT_TDMA_PACK0`|`0x0`|Storage|
|`0x0080_0090`|`PERF_CNT_TDMA_PACK1`|`0x0`|Storage|
|`0x0080_0094`|`PERF_CNT_TDMA_PACK2`|`0x0`|Storage|
|`0x0080_0098`|`PERF_CNT_OUT_L_INSTRN_THREAD`|`0x0`|Hardware state|
|`0x0080_009C`|`PERF_CNT_OUT_H_INSTRN_THREAD`|`0x0`|Hardware state|
|`0x0080_00A0`|`PERF_CNT_OUT_L_TDMA_UNPACK`|`0x0`|Hardware state|
|`0x0080_00A4`|`PERF_CNT_OUT_H_TDMA_UNPACK`|`0x0`|Hardware state|
|`0x0080_00A8`|`PERF_CNT_OUT_L_TDMA_PACK`|`0x0`|Hardware state|
|`0x0080_00AC`|`PERF_CNT_OUT_H_TDMA_PACK`|`0x0`|Hardware state|
|`0x0080_00B0`|`PERF_CNT_OUT_L_FPU`|`0x0`|Hardware state|
|`0x0080_00B4`|`PERF_CNT_OUT_H_FPU`|`0x0`|Hardware state|
|`0x0080_00B8`|`SOFT_RESET_0`|`0x7800`|Storage; see [soft reset](../SoftReset.md#quasar)|
|`0x0080_00BC`|`SOFT_RESET_1`|`0x0`|Storage|
|`0x0080_00C0`|`WATCHDOG_TIMER`|`0xFFFFFFFF`|Hardware state|
|`0x0080_00C4`|`WDT_CNTL`|`0x0`|Storage|
|`0x0080_00C8`|`WDT_STATUS`|`0x0`|Hardware state|
|`0x0080_00CC`|`WALL_CLOCK_0`|`0x0`|Wall clock (see below)|
|`0x0080_00D0`|`WALL_CLOCK_1`|`0x0`|Wall clock (see below)|
|`0x0080_00D4`|`WALL_CLOCK_1_AT`|`0x0`|Wall clock (see below)|
|`0x0080_00D8`|`TIMESTAMP_DUMP_CMD`|`0x0`|Write only: reads 0|
|`0x0080_00DC`|`TIMESTAMP_DUMP_CNTL`|`0x3`|Storage|
|`0x0080_00E0`|`TIMESTAMP_DUMP_STATUS`|`0x0`|Hardware state|
|`0x0080_00E4`|`TIMESTAMP_DUMP_BUF0_START_ADDR`|`0x17FFC`|Storage|
|`0x0080_00E8`|`TIMESTAMP_DUMP_BUF0_END_ADDR`|`0x17FFF`|Storage|
|`0x0080_00EC`|`TIMESTAMP_DUMP_BUF1_START_ADDR`|`0x17FF8`|Storage|
|`0x0080_00F0`|`TIMESTAMP_DUMP_BUF1_END_ADDR`|`0x17FFB`|Storage|
|`0x0080_00F4`|`PERF_CNT_MUX_CTRL`|`0x0`|Storage|
|`0x0080_00F8`|`LFSR_HIT_MASK`|`0x0`|Storage|
|`0x0080_00FC`|`DISABLE_RESET`|`0x0`|Storage|
|`0x0080_0100`|`TRISC0_RESET_PC`|`0x0`|Storage; see [soft reset](../SoftReset.md#quasar)|
|`0x0080_0104`|`TRISC1_RESET_PC`|`0x0`|Storage; see [soft reset](../SoftReset.md#quasar)|
|`0x0080_0108`|`TRISC2_RESET_PC`|`0x0`|Storage; see [soft reset](../SoftReset.md#quasar)|
|`0x0080_010C`|`TRISC3_RESET_PC`|`0x0`|Storage; see [soft reset](../SoftReset.md#quasar)|
|`0x0080_0110`|`TRISC_RESET_PC_OVERRIDE`|`0x0`|Storage; see [soft reset](../SoftReset.md#quasar)|
|`0x0080_0114`|`DEST_CG_CTRL`|`0xFFFFFF01`|Storage|
|`0x0080_0118`|`CG_CTRL_EN`|`0x0`|Storage; see [clock gating](../ClockGating.md#cg_ctrl_en)|
|`0x0080_011C`|`CG_KICK`|`0x0`|Storage|
|`0x0080_0120`|`DBG_IBUFFER_TIMEOUT`|`0x0`|Storage|
|`0x0080_0124`|`DBG_IBUFFER_CNT_EN`|`0x0`|Storage, but bits 8-11: command|
|`0x0080_0128`|`DBG_PC_BUFF_TIMEOUT`|`0x0`|Storage|
|`0x0080_012C`|`DBG_PC_BUFF_CNT_EN`|`0x0`|Storage, but bits 8-11: command|
|`0x0080_0130` + 4 * `i`, `i` from 0 to 3|`TRISC0_BAR[i]`|`0x0`|Storage|
|`0x0080_0140`|`TRISC0_BAR_SELECT`|`0x0`|Storage|
|`0x0080_0144` + 4 * `i`, `i` from 0 to 3|`TRISC1_BAR[i]`|`0x0`|Storage|
|`0x0080_0154`|`TRISC1_BAR_SELECT`|`0x0`|Storage|
|`0x0080_0158` + 4 * `i`, `i` from 0 to 3|`TRISC2_BAR[i]`|`0x0`|Storage|
|`0x0080_0168`|`TRISC2_BAR_SELECT`|`0x0`|Storage|
|`0x0080_016C` + 4 * `i`, `i` from 0 to 3|`TRISC3_BAR[i]`|`0x0`|Storage|
|`0x0080_017C`|`TRISC3_BAR_SELECT`|`0x0`|Storage|
|`0x0080_0180` + 4 * `m`, `m` from 0 to 15|`TRISC_MAILBOX[m]`|`0x0`|[Mailbox](../BabyRISCV/Mailboxes.md) (see below)|
|`0x0080_01C0`|`DBG_HALT_CLR`|`0x0`|Command: a write of 1 to a bit acts once; reads 0|
|`0x0080_01C4`|`DBG_MOV2D_ADDR`|`0x0`|Storage|
|`0x0080_01C8`|`DBG_MOV2D`|`0x0`|Command: a write of 1 to a bit acts once; reads 0|
|`0x0080_01CC` + 4 * `i`, `i` from 0 to 31|`DBG_TEMP_REGS[i]`|`0x0`|Storage|
|`0x0080_024C`|`DBG_BACKDOOR_INST`|`0x0`|Storage|
|`0x0080_0250`|`DBG_BACKDOOR_INST_ISSUE`|`0x0`|Command: a write of 1 to a bit acts once; reads 0|
|`0x0080_0254`|`DBG_TRISC_STACK_LIMIT`|`0xFFFF`|Storage; see [the stack limit check](../BabyRISCV/InstructionSet.md#quasar)|
|`0x0080_0258`|`RISCV_IC_INVALIDATE`|`0x0`|Command: a write of 1 to a bit acts once; reads 0|
|`0x0080_025C` + 4 * `i`, `i` from 0 to 3|`TRISC_END_PC[i]`|`0x0`|Storage|
|`0x0080_026C`|`RISC_PREFETCH_CTRL`|`0x0`|Storage|
|`0x0080_0270`|`RISC_BRANCH_PREDICTION_CTRL`|`0x0`|Storage|
|`0x0080_0274`|`CHICKEN_BITS`|`0x20`|Storage (see below)|
|`0x0080_0278` + 4 * `i`, `i` from 0 to 3|`TENSIX_TRISC_SYNC[i]`|`0x0`|Storage (see below)|
|`0x0080_0288` + 4 * `i`, `i` from 0 to 3|`TENSIX_CSR_CONFIG[i]`|`0x0`|Storage|
|`0x0080_0298`|`POWER_RAMP_PROFILE_CTRL`|`0x0`|Storage|
|`0x0080_029C`|`POWER_RAMP_MISC_CTRL`|`0x0`|Storage|
|`0x0080_02A0`|`BALLASTING_CTRL0`|`0x0`|Storage|
|`0x0080_02A4`|`BALLASTING_CTRL1`|`0x0`|Storage|
|`0x0080_02A8`|`ACTIVITY_BASED_PLL_DROOP_CTRL_1`|`0x0`|Storage|
|`0x0080_02AC`|`ACTIVITY_BASED_PLL_DROOP_CTRL_0`|`0x10001`|Storage|
|`0x0080_02B0`|`ERR_MASK`|`0x0`|Storage|
|`0x0080_02B4`|`ERR_DATA`|`0x0`|Hardware state|
|`0x0080_02B8`|`FPU_SAFETY`|`0x0`|Storage|
|`0x0080_02BC`|`SFPU_SAFETY`|`0x0`|Storage, but bits 1: command|
|`0x0080_02C0`|`CFG_WATCHPOINT_STATUS`|`0x0`|Hardware state|
|`0x0080_02C4`|`DROOP_MASK`|`0x7`|Storage|
|`0x0080_02C8`|`MVMUL_ACTIVE_CYCLES`|`0x0`|Storage|
|`0x0080_02CC` + 4 * `i`, `i` from 0 to 7|`TRISC_L1_START_ADDR[i]`|`0x0`|Storage|
|`0x0080_02EC` + 4 * `i`, `i` from 0 to 7|`TRISC_L1_END_ADDR[i]`|`0x7FFFFF`|Storage|
|`0x0080_030C` + 4 * `i`, `i` from 0 to 41|`ADDR_COUNTER_DEBUG[i]`|`0x0`|Hardware state|

* `STICKY_BITS`: the Vector Unit (bits 3-0, [described there](VectorUnit.md#sticky-flags)), Matrix Unit (bits 7-4) and packers (bits 15-8) set their bits. The flags are shared by all four threads, and a load or store of `STICKY_BITS` is `NonContractualBehavior`.
* `WALL_CLOCK_0` and `WALL_CLOCK_1` are the low and high halves of a 64-bit counter of clock cycles since reset. A read or write of `WALL_CLOCK_0` copies the counter's high half into `WALL_CLOCK_1_AT`, so reading `WALL_CLOCK_0` and then `WALL_CLOCK_1_AT` gives one consistent 64-bit value. A write of `WALL_CLOCK_0` changes nothing else; a write of `WALL_CLOCK_1` is not described here, and a write of `WALL_CLOCK_1_AT` is `UnsupportedFunctionality`.
* `TRISC_MAILBOX[m]`: a write pushes onto the [mailbox](../BabyRISCV/Mailboxes.md) from RISCV T<sub>m % 4</sub> to RISCV T<sub>m / 4</sub>, and a read pops from it.
* `CHICKEN_BITS`: bit 28 (`allow_unsafe_sempost_semget`) is described with [`SEMPOST` and `SEMGET`](SyncUnit.md#semaphores); what the other bits disable is not described here.
* `TENSIX_TRISC_SYNC[i]`: writing any of bits 0, 2 and 4 as 1 is `UnsupportedFunctionality`.

## PIC registers

Each RISCV T<sub>c</sub> has 64 words of PIC registers at `Offset` `0x400 + 0x100 * c + 4 * r`:

|`r`|Register|Bits|Reads and writes|
|---|---|---|---|
|0|`SW_INT_ENABLE`|3:0|Storage, but held at 0 while RISCV T<sub>c</sub> is in soft reset|
|1|`HW_INT_ENABLE`|14:0|Storage, but held at 0 while RISCV T<sub>c</sub> is in soft reset|
|2|`INT_NUMBER`|31:0|Hardware state|
|3|`SW_INT_TRIGGER`|3:0|Hardware state; a write of 1 to a bit set in `SW_INT_ENABLE` raises that software interrupt, and a write of other bits changes nothing|
|4|`HW_INT_STATUS`|14:0|Hardware state|
|5|`HW_INT_CONFIG`|14:0|Storage, but held at 0 while RISCV T<sub>c</sub> is in soft reset|
|6 + `i`, `i` from 0 to 3|`SW_IVT[i]`|31:0|Storage|
|10 + `i`, `i` from 0 to 14|`HW_IVT[i]`|31:0|Storage|
|25 + `i`, `i` from 0 to 14|`EXTRA[i]`|31:0|Hardware state|

Every register resets to 0. Putting RISCV T<sub>c</sub> into soft reset clears its `SW_INT_ENABLE`, `HW_INT_ENABLE` and `HW_INT_CONFIG`, and a write of one of them while it is in soft reset is dropped. A write of `INT_NUMBER`, `HW_INT_STATUS` or `EXTRA[i]` changes nothing. The interrupts themselves are not described here.

## Local data RAM

`Offset` `0x2000 + 0x2000 * i` to `0x3FFF + 0x2000 * i` is RISCV T<sub>i</sub>'s local data RAM. The RAM holds 4 KiB for RISCV T0 and T3 and 2 KiB for RISCV T1 and T2. It fills the start of its window, and the rest of the window repeats it: `Offset` `0x2000 + 0x2000 * i + x` reaches the RAM's byte at `x` modulo the RAM's size. RISCV T<sub>i</sub>'s own loads and stores of the RAM's first copy, from `0x0080_2000 + 0x2000 * i`, go straight to the RAM, not through the [router](#hardware-bug-four-or-more-register-reads-in-flight), so they are not register reads in flight. Its loads and stores of the rest of its window go through the router, as do every other requester's. A read of it by anything other than RISCV T<sub>i</sub> while RISCV T<sub>i</sub>'s clock is stopped can hang (see [clock gating](../ClockGating.md#hardware-bug-reading-a-stopped-riscv-t-cores-local-data-ram)). A read of it by anything other than RISCV T<sub>i</sub> while RISCV T<sub>i</sub> is in [soft reset](../SoftReset.md#quasar) is `UndefinedBehavior`, with clock gating on or off: such reads can return wrong values and some are never answered, which leaves the [router](#hardware-bug-four-or-more-register-reads-in-flight) waiting for them until it overflows.

## L1 client registers

These configure the coprocessor's L1 client ports (its RISCV T cores', packers' and unpackers'): their address hashing, ordering and performance counting, which are not described here. Every register is storage but the status and count registers, which are hardware state.

|Address|Register|Reset|Reads and writes|
|---|---|---|---|
|`0x0080_A000`|`GROUP_HASH_FN_CTRL`|`0x0`|Storage|
|`0x0080_A004`|`GROUP_HASH_FN0_MASK`|`0x0`|Storage|
|`0x0080_A008`|`GROUP_HASH_FN0_MATCH`|`0x3FF000`|Storage|
|`0x0080_A00C` + 4 * (`k` - 4), `k` from 4 to 21|`GROUP_HASH_FN0_ADDR<k>`|`1 << k` for `k` up to 11, else `0x0`|Storage|
|`0x0080_A054`|`GROUP_HASH_FN1_MASK`|`0x0`|Storage|
|`0x0080_A058`|`GROUP_HASH_FN1_MATCH`|`0x3FF000`|Storage|
|`0x0080_A05C` + 4 * (`k` - 4), `k` from 4 to 21|`GROUP_HASH_FN1_ADDR<k>`|`1 << k` for `k` up to 11, else `0x0`|Storage|
|`0x0080_A0A4`|`IN_ORDER_MASK`|`0x0`|Storage|
|`0x0080_A0A8`|`IN_ORDER_MATCH`|`0x3FFFF0`|Storage|
|`0x0080_A0AC`|`GROUP_PERF_CTRL`|`0x0`|Storage|
|`0x0080_A0B0`|`GROUP_PERF_CNT`|`0x0`|Hardware state|
|`0x0080_A0B4`|`TRISC_PORT_CTRL`|`0x2`|Storage|
|`0x0080_A0B8`|`TRISC_PORT_STATUS`|`0x0`|Hardware state|
|`0x0080_A0BC` + 4 * `i`, `i` from 0 to 1|`PACK_PORT_CTRL[i]`|`0x0`|Storage|
|`0x0080_A0C4` + 4 * `i`, `i` from 0 to 1|`PACK_PORT_STATUS[i]`|`0x0`|Hardware state|
|`0x0080_A0CC` + 4 * `i`, `i` from 0 to 2|`UNPACK_PORT_CTRL[i]`|`0x0`|Storage|
|`0x0080_A0D8` + 4 * `i`, `i` from 0 to 2|`UNPACK_PORT_STATUS[i]`|`0x0`|Hardware state|

## Tile counters

`Offset` `0xB000 + 32 * i + 4 * r` is register `r` of the coprocessor's tile counter `i`, for `i` from 0 to 31: the same 32 tile counters that each of its RISCV T cores reaches at `0x0080_C000 + 32 * i + 4 * r`, with the same registers and behavior (see [RISCV access to tile counters](SyncUnit.md#riscv-access-to-tile-counters)). Through this window the data-movement cores reach the coprocessors' tile counters directly; they usually see them through the overlay's copies instead (see the [tile counter remapper](../TileCounterRemapper.md)).

## Hardware bug: four or more register reads in flight

Each Tensix coprocessor's local registers sit behind one router, which takes reads from all of their requesters and records, for each read it has passed on, which block will answer it, so that it can return the answers in order. It has room to record four reads, and it does not wait for room before taking another. A read that the router takes while four earlier reads are still waiting for their answers is not recorded: from then on the router returns answers to the wrong reads (a read returns the value of a different register, possibly one in a different block), and some reads are never answered.

Each block's answers also wait in a buffer of room for two until the router returns them in order, and the block does not wait for room there either. While a read of a slower block is still waiting for its answer, a third answer from a block that answers in a cycle or two is lost: from then on that block's answers go to the wrong reads, and the router can stop answering altogether. Reads of addresses that no block holds wait in a buffer of room for two the same way. This needs only four reads in flight: one slow read, and three behind it to one fast block.

So four or more reads of one Tensix coprocessor's local registers in flight at the same time is `UndefinedBehavior`. A read is in flight from when its requester issues it until its value reaches the requester: a load by a RISCV T core of the coprocessor (one core can have several loads in flight), other than a load of its own local data RAM's first copy (see [local data RAM](#local-data-ram)), a `LOADREG` of the coprocessor, or a load by a data-movement core from the coprocessor's window. The count is over all of these requesters together; writes are not counted. A program that cannot bound its reads' timing can stay within the limit by giving at most three requesters at a time loads of these registers, each waiting for its load's value before issuing the next.

Whether four or more reads in flight actually go wrong depends on how quickly the blocks answer: reads that a block answers slowly, such as reads of another RISCV T core's local data RAM, hold their place in the router longest, and the answers to reads behind them wait in their blocks' buffers.

The [global registers](../GlobalRegisters.md) sit behind a second router of the same design, with both defects. Its requesters are each Tensix coprocessor's RISCV T cores, for their loads from `0x0184_0000` to `0x0184_2203` (the global registers and the [tile counter remapper](../TileCounterRemapper.md#registers)) and from `0x0200_0000` to `0x03FF_FFFF` (the [NoC interface and overlay](../DataMovement/README.md#memory-map)), and the data-movement cores, for their loads from `0x0180_0000` to `0x0184_2203`, which include every coprocessor's local registers (such a load counts toward both routers). Its blocks are the four coprocessors' local registers, the NoC interface and overlay, the global semaphores, the EDC bus interface unit, the general scratch registers and the tile counter remapper. The global semaphores answer in a cycle or two; the NoC interface and overlay and the coprocessors' local registers answer more slowly. So four or more of these loads in flight at the same time is `UndefinedBehavior` too, counted over all of their requesters together, and the same advice keeps a program within the limit. A single RISCV T core can exceed it: a load of an overlay register followed at once by loads of three global semaphores can leave the core's loads unanswered.
