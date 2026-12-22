# Cluster controller

This document describes Quasar.

The cluster controller is a block of configuration and status registers for the tile's eight [data-movement cores](README.md) and the logic around them. Its registers are at `0x0300_0000` to `0x0300_0353` in the data-movement cores' [memory map](README.md#memory-map).

## Access

Every register is a 32-bit word. The data-movement cores reach them with 32-bit loads, and with stores of 8, 16 or 32 bits: a store writes only the bytes it stores. A word in `0x0300_0000` to `0x0300_0353` that the table below does not list reads as zero, and a store to it changes nothing.

In the table, _Storage_ means a store writes the register's bits (its other bits read as zero, and its read-only bits are not changed), and a load returns what was last written, or the reset value until then. _Hardware state_ means the hardware sets some of the register's bits: what a load returns is not described here, and a store writes only its bits that are not read only. What the registers configure is not described here.

## Reset vectors

`reset_vector[h]`, for `h` from 0 to 7, is a 52-bit register: its low 32 bits are the word at `0x0300_0000 + 8 * h` and its high 20 bits are the word at `0x0300_0004 + 8 * h`. Each resets to zero. A store to either word goes first to a buffer, and a store to the high word then writes every byte stored to either word since the last store to the high word, and empties the buffer. A load reads the register, not the buffer. So to set a reset vector, store its low word and then its high word.

## Registers

|Address|Register|Bits|Reset|Reads and writes|
|---|---|---|---|---|
|`0x0300_0040` + 4 * `i`, `i` from 0 to 31|`scratch[i]`|31:0|0|Storage|
|`0x0300_00C0`|`rocc_mem_chicken`|31:0|0x2E|Storage|
|`0x0300_00C4`|`scatter_list_magic_num_lo`|31:0|0xFFFFFFFF|Storage|
|`0x0300_00C8`|`scatter_list_magic_num_hi`|31:0|0xFFFFFFFF|Storage|
|`0x0300_00CC`|`clock_gating`|`l1_flex_client_overlay` (8), `l1_flex_client_idma` (7), `snoop` (5), `llk_intf` (4), `context_switch` (3), `cluster_ctrl` (2), `idma` (1), `rocc` (0)|0|Storage; see [clock gaters](../ClockGating.md#data-movement-clock-gaters)|
|`0x0300_00D0`|`clock_gating_hyst`|`hyst` (6:0)|8|Storage; see [clock gaters](../ClockGating.md#data-movement-clock-gaters)|
|`0x0300_00D8` + 8 * `i`, `i` from 0 to 7|`wb_pc_reg_c<i>_lo`|`pc` (31:0, read only)|0|Hardware state|
|`0x0300_00DC` + 8 * `i`, `i` from 0 to 7|`wb_pc_reg_c<i>_hi`|`pc` (25:0, read only)|0|Hardware state|
|`0x0300_0118`|`wb_pc_ctrl`|`capture_en` (0)|1|Storage|
|`0x0300_011C`|`ecc_parity_control`|`en` (0)|0|Storage|
|`0x0300_0120`|`ecc_parity_status`|`context_switch_parity_error_index` (5:1, read only), `context_switch_parity_error` (0)|0|Hardware state|
|`0x0300_0124`|`noc_snoop_tl_master_cfg`|`clean_putdata_en` (2), `invalidate_flush_dirty_en` (1), `disable_inline_writes` (0)|6|Storage|
|`0x0300_0128`|`asserts`|31:0|0|Hardware state|
|`0x0300_012C`|`prefetcher_control`|`icache_prefetcher_ahead` (29:24), `icache_prefetcher_waitForHit` (23), `icache_prefetcher_ctrl` (22:15), `dcache_prefetcher_ahead` (14:9), `dcache_prefetcher_waitForHit` (8), `dcache_prefetcher_ctrl` (7:0)|0x27F84FF|Storage|
|`0x0300_0130` + 8 * `i`, `i` from 0 to 7|`bus_error_unit_data_c<i>_lo`|`dcache_error_addr` (31:5, read only), `dcache_ecc_uncorrectable` (4, read only), `dcache_ecc_correctable` (3, read only), `icache_parity_uncorrectable` (2, read only), `dcache_tl_bus_error` (1, read only), `icache_tl_bus_error` (0, read only)|0|Hardware state|
|`0x0300_0134` + 8 * `i`, `i` from 0 to 7|`bus_error_unit_data_c<i>_hi`|`beu_cause_reg` (27:25, read only), `dcache_error_addr` (24:0, read only)|0|Hardware state|
|`0x0300_0170` + 4 * `i`, `i` from 0 to 3|`l2_dir_errors[i]`|`error_index` (7:2, read only), `error` (1:0)|0|Hardware state|
|`0x0300_0180` + 4 * `i`, `i` from 0 to 15|`l2_banks_errors[i]`|`error_index` (9:2, read only), `error` (1:0)|0|Hardware state|
|`0x0300_01C0`|`debug_dmactive`|`dmactive` (0, read only)|0|Hardware state|
|`0x0300_01C4`|`debug_dmactiveAck`|`dmactiveAck` (0)|0|Storage|
|`0x0300_0200`|`t6_l1_csr.GROUP_HASH_FN_CTRL`|`HASH_FN1_EN` (1), `HASH_FN0_EN` (0)|0|Storage|
|`0x0300_0204`|`t6_l1_csr.GROUP_HASH_FN0_MASK`|`BIT_SEL` (21:10)|0|Storage|
|`0x0300_0208`|`t6_l1_csr.GROUP_HASH_FN0_MATCH`|`BIT_SEL` (21:10)|0x3FFC00|Storage|
|`0x0300_020C`|`t6_l1_csr.GROUP_HASH_FN0_ADDR4`|`BIT_SEL` (21:4)|0x10|Storage|
|`0x0300_0210`|`t6_l1_csr.GROUP_HASH_FN0_ADDR5`|`BIT_SEL` (21:4)|0x20|Storage|
|`0x0300_0214`|`t6_l1_csr.GROUP_HASH_FN0_ADDR6`|`BIT_SEL` (21:4)|0x40|Storage|
|`0x0300_0218`|`t6_l1_csr.GROUP_HASH_FN0_ADDR7`|`BIT_SEL` (21:4)|0x80|Storage|
|`0x0300_021C`|`t6_l1_csr.GROUP_HASH_FN0_ADDR8`|`BIT_SEL` (21:4)|0x100|Storage|
|`0x0300_0220`|`t6_l1_csr.GROUP_HASH_FN0_ADDR9`|`BIT_SEL` (21:4)|0x200|Storage|
|`0x0300_0224`|`t6_l1_csr.GROUP_HASH_FN0_ADDR10`|`BIT_SEL` (21:4)|0x400|Storage|
|`0x0300_0228`|`t6_l1_csr.GROUP_HASH_FN0_ADDR11`|`BIT_SEL` (21:4)|0x800|Storage|
|`0x0300_022C`|`t6_l1_csr.GROUP_HASH_FN0_SWAP_ADDR10`|`BIT_SEL` (2:0)|0|Storage|
|`0x0300_0230`|`t6_l1_csr.GROUP_HASH_FN0_SWAP_ADDR11`|`BIT_SEL` (2:0)|0|Storage|
|`0x0300_0234`|`t6_l1_csr.GROUP_HASH_FN0_SWAP_ADDR12`|`BIT_SEL` (2:0)|0|Storage|
|`0x0300_0238`|`t6_l1_csr.GROUP_HASH_FN0_SWAP_ADDR13`|`BIT_SEL` (2:0)|0|Storage|
|`0x0300_023C`|`t6_l1_csr.GROUP_HASH_FN0_SWAP_ADDR14`|`BIT_SEL` (2:0)|0|Storage|
|`0x0300_0240`|`t6_l1_csr.GROUP_HASH_FN0_SWAP_ADDR15`|`BIT_SEL` (2:0)|0|Storage|
|`0x0300_0244`|`t6_l1_csr.GROUP_HASH_FN0_SWAP_ADDR16`|`BIT_SEL` (2:0)|0|Storage|
|`0x0300_0248`|`t6_l1_csr.GROUP_HASH_FN0_SWAP_ADDR17`|`BIT_SEL` (2:0)|0|Storage|
|`0x0300_024C`|`t6_l1_csr.GROUP_HASH_FN0_SWAP_ADDR18`|`BIT_SEL` (2:0)|0|Storage|
|`0x0300_0250`|`t6_l1_csr.GROUP_HASH_FN0_SWAP_ADDR19`|`BIT_SEL` (2:0)|0|Storage|
|`0x0300_0254`|`t6_l1_csr.GROUP_HASH_FN0_SWAP_ADDR20`|`BIT_SEL` (2:0)|0|Storage|
|`0x0300_0258`|`t6_l1_csr.GROUP_HASH_FN0_SWAP_ADDR21`|`BIT_SEL` (2:0)|0|Storage|
|`0x0300_025C`|`t6_l1_csr.GROUP_HASH_FN1_MASK`|`BIT_SEL` (21:10)|0|Storage|
|`0x0300_0260`|`t6_l1_csr.GROUP_HASH_FN1_MATCH`|`BIT_SEL` (21:10)|0x3FFC00|Storage|
|`0x0300_0264`|`t6_l1_csr.GROUP_HASH_FN1_ADDR4`|`BIT_SEL` (21:4)|0x10|Storage|
|`0x0300_0268`|`t6_l1_csr.GROUP_HASH_FN1_ADDR5`|`BIT_SEL` (21:4)|0x20|Storage|
|`0x0300_026C`|`t6_l1_csr.GROUP_HASH_FN1_ADDR6`|`BIT_SEL` (21:4)|0x40|Storage|
|`0x0300_0270`|`t6_l1_csr.GROUP_HASH_FN1_ADDR7`|`BIT_SEL` (21:4)|0x80|Storage|
|`0x0300_0274`|`t6_l1_csr.GROUP_HASH_FN1_ADDR8`|`BIT_SEL` (21:4)|0x100|Storage|
|`0x0300_0278`|`t6_l1_csr.GROUP_HASH_FN1_ADDR9`|`BIT_SEL` (21:4)|0x200|Storage|
|`0x0300_027C`|`t6_l1_csr.GROUP_HASH_FN1_ADDR10`|`BIT_SEL` (21:4)|0x400|Storage|
|`0x0300_0280`|`t6_l1_csr.GROUP_HASH_FN1_ADDR11`|`BIT_SEL` (21:4)|0x800|Storage|
|`0x0300_0284`|`t6_l1_csr.GROUP_HASH_FN1_SWAP_ADDR10`|`BIT_SEL` (2:0)|0|Storage|
|`0x0300_0288`|`t6_l1_csr.GROUP_HASH_FN1_SWAP_ADDR11`|`BIT_SEL` (2:0)|0|Storage|
|`0x0300_028C`|`t6_l1_csr.GROUP_HASH_FN1_SWAP_ADDR12`|`BIT_SEL` (2:0)|0|Storage|
|`0x0300_0290`|`t6_l1_csr.GROUP_HASH_FN1_SWAP_ADDR13`|`BIT_SEL` (2:0)|0|Storage|
|`0x0300_0294`|`t6_l1_csr.GROUP_HASH_FN1_SWAP_ADDR14`|`BIT_SEL` (2:0)|0|Storage|
|`0x0300_0298`|`t6_l1_csr.GROUP_HASH_FN1_SWAP_ADDR15`|`BIT_SEL` (2:0)|0|Storage|
|`0x0300_029C`|`t6_l1_csr.GROUP_HASH_FN1_SWAP_ADDR16`|`BIT_SEL` (2:0)|0|Storage|
|`0x0300_02A0`|`t6_l1_csr.GROUP_HASH_FN1_SWAP_ADDR17`|`BIT_SEL` (2:0)|0|Storage|
|`0x0300_02A4`|`t6_l1_csr.GROUP_HASH_FN1_SWAP_ADDR18`|`BIT_SEL` (2:0)|0|Storage|
|`0x0300_02A8`|`t6_l1_csr.GROUP_HASH_FN1_SWAP_ADDR19`|`BIT_SEL` (2:0)|0|Storage|
|`0x0300_02AC`|`t6_l1_csr.GROUP_HASH_FN1_SWAP_ADDR20`|`BIT_SEL` (2:0)|0|Storage|
|`0x0300_02B0`|`t6_l1_csr.GROUP_HASH_FN1_SWAP_ADDR21`|`BIT_SEL` (2:0)|0|Storage|
|`0x0300_02B4`|`t6_l1_csr.IN_ORDER_MASK`|`BIT_SEL` (21:4)|0|Storage|
|`0x0300_02B8`|`t6_l1_csr.IN_ORDER_MATCH`|`BIT_SEL` (21:4)|0x3FFFF0|Storage|
|`0x0300_02BC` + 4 * `i`, `i` from 0 to 5|`t6_l1_csr.RW_PORT_CTRL[i]`|`RW_BARRIER_ORDER` (2), `WRITE_IN_ORDER` (1), `ALL_IN_ORDER` (0)|0|Storage|
|`0x0300_02D4`|`t6_l1_csr.RW_PORT_STATUS_NOC_ATOMIC`|`FIFO_PARITY_ERR` (5, read only), `INT_OVERFLOW` (4, read only), `FP_UNDERFLOW` (3, read only), `FP_OVERFLOW` (2, read only), `FP_NAN` (1, read only), `FP_ERROR` (0, read only)|0|Hardware state|
|`0x0300_02D8` + 4 * `i`, `i` from 0 to 7|`t6_l1_csr.RD_PORT_CTRL[i]`|`RW_BARRIER_ORDER` (2), `WRITE_IN_ORDER` (1), `ALL_IN_ORDER` (0)|0|Storage|
|`0x0300_02F8` + 4 * `i`, `i` from 0 to 7|`t6_l1_csr.WR_PORT_CTRL[i]`|`RW_BARRIER_ORDER` (2), `WRITE_IN_ORDER` (1), `ALL_IN_ORDER` (0)|0|Storage|
|`0x0300_0318` + 4 * `i`, `i` from 0 to 7|`t6_l1_csr.WR_PORT_STATUS[i]`|`FIFO_PARITY_ERR` (5, read only), `INT_OVERFLOW` (4, read only), `FP_UNDERFLOW` (3, read only), `FP_OVERFLOW` (2, read only), `FP_NAN` (1, read only), `FP_ERROR` (0, read only)|0|Hardware state|
|`0x0300_0338`|`debug_snoop`|`debug_tl_req_in_progress` (2, read only), `debug_tl_req_fifo_full` (1, read only), `debug_tl_req_fifo_empty` (0, read only)|0|Hardware state|
|`0x0300_033C`|`overlay_info`|`rsvd` (31:22); bits 21:0 read only|0|Hardware state|
|`0x0300_0340`|`sw_ras`|0|0|Storage|
|`0x0300_0344`|`sbus_rsink_reset_fallback`|0|0|Storage|
|`0x0300_0348`|`overlay_chicken_bits`|`snoop_perf_disable` (1), `l1_region_en` (0)|0|Storage; `l1_region_en`: see [accessible region](L1Paths.md#accessible-region)|
|`0x0300_034C`|`l1_accessible_region`|`end_addr` (31:16), `start_addr` (15:0)|0xFFFF0000|Storage; see [accessible region](L1Paths.md#accessible-region)|
|`0x0300_0350`|`l1_region_error`|`error_addr` (16:1, read only), `error` (0)|0|[Accessible region](L1Paths.md#accessible-region)|
