# NoC interface unit (NIU)

This document describes Quasar.

Each Quasar Tensix tile has a NoC interface unit (NIU), through which the tile sends and receives NoC requests. Its registers are at `0x0200_0000` to `0x0200_1FFF` in the [data-movement cores' memory map](README.md#memory-map), and its NoC address translation tables at `0x0201_0000` to `0x0201_FFFF`. The RISCV T cores reach both at the same addresses. Besides through the NIU's register sets, the data-movement cores issue NoC requests through their [RoCC units' command buffers](RoCC.md).

What the NoC requests do, and what the registers configure, is not described here.

## Access

Every register is a 32-bit word, reached by 32-bit loads and stores. A store narrower than 32 bits is `NonContractualBehavior`.

In the tables below, _Storage_ means a store writes the register's bits (all 32 unless the table says otherwise; the others read as zero), and a load returns what was last written, or the reset value until then. _Hardware state_ means the hardware sets the register: what a load returns, and what a store does, is not described here.

## Register window

|Address range|Contents|
|---|---|
|`0x0200_0000 + 0x800 * s` to `0x0200_00FF + 0x800 * s`, for `s` from 0 to 3|Register set `s`: its [master-control registers](#master-control-registers)|
|`0x0200_0100` to `0x0200_01FF`|[Configuration registers](#configuration-registers)|
|`0x0200_0200` to `0x0200_03FF`|Status: hardware state, not described here|
|`0x0200_0400` to `0x0200_04FF`|Reads as zero; a store changes nothing|
|`0x0200_0500` to `0x0200_05FF`|Reads as `0xBADC_AB1E`; a store changes nothing|
|`0x0200_0600` to `0x0200_07FF`|The router's flit counters: hardware state, not described here|
|`0x0200_0100 + 0x800 * s` to `0x0200_07FF + 0x800 * s`, for `s` from 1 to 3|Reads as zero; a store changes nothing|

## Master-control registers

Each of the four register sets has the registers below, register set `s`'s at `0x0200_0000 + 0x800 * s` plus the offset in the table. Each set holds its own values. A word from offset `0x0E8` to `0x0FF` reads as zero, and a store to it changes nothing.

Offsets `0x000` to `0x05F` describe a NoC request, which a store to `CMD_CTRL` starts.

|Offset|Register|Bits|Reset|Reads and writes|
|---|---|---|---|---|
|`0x000`|`TARG_ADDR_LO`|31:0|0|Storage|
|`0x004`|`TARG_ADDR_MID`|31:0|0|Storage|
|`0x008`|`TARG_ADDR_HI`|`bc_start_y_coord` (23:18), `bc_start_x_coord` (17:12), `y_coord` (11:6), `x_coord` (5:0)|0|Storage|
|`0x00C`|`RET_ADDR_LO`|31:0|0|Storage|
|`0x010`|`RET_ADDR_MID`|31:0|0|Storage|
|`0x014`|`RET_ADDR_HI`|`bc_start_y_coord` (23:18), `bc_start_x_coord` (17:12), `y_coord` (11:6), `x_coord` (5:0)|0|Storage|
|`0x018`|`CMD_LO`|`cmd_port_req_mask` (30:26), `resp_static_vc` (25:20), `cmd_static_vc` (19:14), `cmd_snoop_bit` (13), `cmd_flush_bit` (12), `cmd_l1_acc_at_en` (11), `cmd_dyna_routing_en` (10), `cmd_mem_rd_drop_ack` (9), `cmd_path_reserve` (8), `cmd_linked_bit` (7), `cmd_brcst_bit` (6), `cmd_resp_marked_bit` (5), `cmd_wr_inline_64_bit` (4), `cmd_wr_inline_bit` (3), `cmd_wr_be_bit` (2), `cmd_rw_bit` (1), `cmd_at_cpy_bit` (0)|0|Storage|
|`0x01C`|`CMD_HI`|`cmd_force_dim_routing` (4), `cmd_pkt_tag_id` (3:0)|0|Storage|
|`0x020`|`BRCST_LO`|`strided_keep_y` (31:30), `strided_skip_x` (29:28), `strided_keep_x` (27:26), `quad_excl_dir_y` (25), `quad_excl_dir_x` (24), `quad_excl_coord_y` (23:18), `quad_excl_coord_x` (17:12), `quad_excl_enable` (11), `brcst_end_node` (10:5), `brcst_active_node` (4), `brcst_ctrl_state` (3:2), `brcst_src_include` (1), `brcst_xy_bit` (0)|0|Storage, bits 31:1; bit 0 reads as zero|
|`0x024`|`BRCST_HI`|`strided_skip_y` (1:0)|0|Storage|
|`0x028`|`AT_LEN`|`at_instrn` (15:12), `at_ind_32_src` (10), `at_wrap` (6:2), `at_ind_32` (1:0)|0|Storage|
|`0x02C`|`L1_ACC_AT_INSTRN`|`at_instrn` (15:12), `disable_sat` (3), `data_format` (2:0)|0|Storage, bits 15:0|
|`0x030`|`SEC_CTRL`|`group_id` (7:4), `sec_ctrl_level` (3:0)|0|Storage, bits 15:0|
|`0x034`|`AT_DATA`|31:0|0|Storage|
|`0x038`|`INLINE_DATA_LO`|31:0|0|Storage|
|`0x03C`|`INLINE_DATA_HI`|31:0|0|Storage|
|`0x040` + 4 * `i`, `i` from 0 to 7|`BYTE_ENABLE[i]`|31:0|0|Storage|
|`0x060`|`CMD_CTRL`|`cmd_pending` (0)|0|A store with bit 0 set starts a NoC request (not described here)|
|`0x064`|`NODE_ID`|`noc_y_size` (25:19), `noc_x_size` (18:12), `local_nodeid_y` (11:6), `local_nodeid_x` (5:0)|-|Hardware state|
|`0x068`|`ENDPOINT_ID`|31:0|-|Hardware state|
|`0x06C`|`NUM_MEM_PARITY_ERR`|`num_mem_parity_err` (15:0)|-|Hardware state in set 0; reads as zero in sets 1 to 3|
|`0x070`|`NUM_HEADER_1B_ERR`|`num_header_1b_err` (15:0)|-|Hardware state in set 0; reads as zero in sets 1 to 3|
|`0x074`|`NUM_HEADER_2B_ERR`|`num_header_2b_err` (15:0)|-|Hardware state in set 0; reads as zero in sets 1 to 3|
|`0x078`|`ECC_CTRL`|`header_2b_err_force` (5), `header_1b_err_force` (4), `mem_parity_err_force` (3), `header_2b_err_clear` (2), `header_1b_err_clear` (1), `mem_parity_err_clear` (0)|0|Reads as zero; in set 0 a store acts on hardware counters (not described here)|
|`0x07C`|`CLEAR_OUTSTANDING_REQ_CNT`|`clear_counter_k` (`k`), `k` from 0 to 15|0|Reads as zero; in set 0 a store acts on hardware counters (not described here)|
|`0x080`|`CMD_BUF_AVAIL`|31:0|-|Hardware state|
|`0x084`|`CMD_BUF_OVFL`|31:0|-|Hardware state|
|`0x088`|`SENT_TARG_ADDR_LO`|31:0|-|Hardware state|
|`0x08C`|`SENT_TARG_ADDR_MID`|31:0|-|Hardware state|
|`0x090`|`SENT_TARG_ADDR_HI`|`bc_start_y_coord` (31:24), `bc_start_x_coord` (23:16), `y_coord` (15:8), `x_coord` (7:0)|-|Hardware state|
|`0x094`|`SENT_RET_ADDR_LO`|31:0|-|Hardware state|
|`0x098`|`SENT_RET_ADDR_MID`|31:0|-|Hardware state|
|`0x09C`|`SENT_RET_ADDR_HI`|`y_coord` (15:8), `x_coord` (7:0)|-|Hardware state|
|`0x0A0`|`SENT_CMD_LO`|`cmd_port_req_mask` (30:26), `resp_static_vc` (25:20), `cmd_static_vc` (19:14), `cmd_snoop_bit` (13), `cmd_flush_bit` (12), `cmd_l1_acc_at_en` (11), `cmd_dyna_routing_en` (10), `cmd_mem_rd_drop_ack` (9), `cmd_path_reserve` (8), `cmd_linked_bit` (7), `cmd_brcst_bit` (6), `cmd_resp_marked_bit` (5), `cmd_wr_inline_64_bit` (4), `cmd_wr_inline_bit` (3), `cmd_wr_be_bit` (2), `cmd_rw_bit` (1), `cmd_at_cpy_bit` (0)|-|Hardware state|
|`0x0A4`|`SENT_CMD_HI`|`cmd_pkt_tag_id` (3:0)|-|Hardware state|
|`0x0A8`|`SENT_BRCST_LO`|`quad_excl_dir_y` (31), `quad_excl_dir_x` (30), `quad_excl_coord_y` (29:22), `quad_excl_coord_x` (21:14), `quad_excl_enable` (13), `brcst_end_node` (12:5), `brcst_active_node` (4), `brcst_ctrl_state` (3:2), `brcst_src_include` (1), `brcst_xy_bit` (0)|-|Hardware state|
|`0x0AC`|`SENT_BRCST_HI`|`strided_skip_y` (7:6), `strided_keep_y` (5:4), `strided_skip_x` (3:2), `strided_keep_x` (1:0)|-|Hardware state|
|`0x0B0`|`SENT_AT_LEN`|31:0|-|Hardware state|
|`0x0B4`|`SENT_L1_ACC_AT_INSTRN`|`at_instrn` (15:12), `disable_sat` (3), `data_format` (2:0)|-|Hardware state|
|`0x0B8`|`SENT_SEC_CTRL`|`group_id` (7:4), `sec_ctrl_level` (3:0)|-|Hardware state|
|`0x0BC`|`SENT_AT_DATA`|31:0|-|Hardware state|
|`0x0C0`|`SENT_INLINE_DATA_LO`|31:0|-|Hardware state|
|`0x0C4`|`SENT_INLINE_DATA_HI`|31:0|-|Hardware state|
|`0x0C8` + 4 * `i`, `i` from 0 to 7|`SENT_BYTE_ENABLE[i]`|31:0|-|Hardware state|

## Configuration registers

Register set 0 alone has the configuration registers. Every _Storage_ register here stores all 32 bits, whether or not the table names them.

|Address|Register|Bits|Reset|Reads and writes|
|---|---|---|---|---|
|`0x0200_0100`|`NIU_CONFIG`|`always_flush` (18), `autoinline_disable` (17), `cmd_buf_enable` (16), `axi_enable` (15), `niu_timeout_irq_en` (14), `noc2axi_double_store_enable` (13), `tile_clk_disable` (12), `ecc_interrupt_enable` (11:9), `mem_parity_enable` (8), `clk_gating_hyst_val` (7:1), `clk_gating_enable` (0)|0x2000E|Storage|
|`0x0200_0104`|`ROUTER_CONFIG`|`header_secded_correct_enable` (18), `header_chk_bits_enable` (17), `mem_parity_enable` (16), `log2_basic_timeout_delay` (15:12), `max_backoff_exp` (11:8), `clk_gating_hyst_val` (7:1), `clk_gating_enable` (0)|0x580E|Storage|
|`0x0200_0108` + 4 * `i`, `i` from 0 to 1|`BROADCAST_ROW_DISABLE[i]`|31:0|0|Storage|
|`0x0200_0110` + 4 * `i`, `i` from 0 to 1|`BROADCAST_COL_DISABLE[i]`|31:0|0|Storage|
|`0x0200_0118`|`MEM_SHUTDOWN_CONTROL`|`tsmc_dslplv` (2), `tsmc_dslp` (1), `tsmc_sd` (0)|0|Storage|
|`0x0200_011C`|`DEBUG_COUNTER_RESET`|`cmd_buf_ovfl_clear` (4), `router_outgoing_flit_counter_reset` (0)|0|Reads as zero; a store acts on hardware counters (not described here)|
|`0x0200_0120`|`MST_IF_ID_TRANSACTION_COUNT_RTZ_CFG`|`clear_on_read_disable` (28), `interrupt_enable` (15:0)|0|Storage|
|`0x0200_0124`|`MST_IF_ID_TRANSACTION_COUNT_RTZ_CLR`|`bit_k_clear` (`k`), `k` from 0 to 15|0|Reads as zero; a store acts on hardware counters (not described here)|
|`0x0200_0128`|`VC_DIM_ORDER`|31:0|0xAAAAAAAA|Storage|
|`0x0200_012C`|`THROTTLER_CYCLES_PER_WINDOW`|31:0|0|Storage|
|`0x0200_0130`|`THROTTLER_HANDSHAKES_PER_WINDOW_NIU`|31:0|0|Storage|
|`0x0200_0134`|`THROTTLER_HANDSHAKES_PER_WINDOW_NORTH`|31:0|0|Storage|
|`0x0200_0138`|`THROTTLER_HANDSHAKES_PER_WINDOW_EAST`|31:0|0|Storage|
|`0x0200_013C`|`THROTTLER_HANDSHAKES_PER_WINDOW_SOUTH`|31:0|0|Storage|
|`0x0200_0140`|`THROTTLER_HANDSHAKES_PER_WINDOW_WEST`|31:0|0|Storage|
|`0x0200_0144`|`NIU_TIMEOUT_DETECTED`|`timeout_detected` (0)|-|Hardware state|
|`0x0200_0148` + 4 * `i`, `i` from 0 to 1|`NIU_TIMEOUT_VALUE[i]`|31:0|0|Storage|
|`0x0200_0150`|`INVALID_FENCE_START_ADDR_LO_0`|31:0|0xFFFFFFFF|Storage|
|`0x0200_0154`|`INVALID_FENCE_START_ADDR_HI_0`|31:0|0xFFFFFFFF|Storage|
|`0x0200_0158`|`INVALID_FENCE_END_ADDR_LO_0`|31:0|0|Storage|
|`0x0200_015C`|`INVALID_FENCE_END_ADDR_HI_0`|31:0|0|Storage|
|`0x0200_0160`|`INVALID_FENCE_START_ADDR_LO_1`|31:0|0xFFFFFFFF|Storage|
|`0x0200_0164`|`INVALID_FENCE_START_ADDR_HI_1`|31:0|0xFFFFFFFF|Storage|
|`0x0200_0168`|`INVALID_FENCE_END_ADDR_LO_1`|31:0|0|Storage|
|`0x0200_016C`|`INVALID_FENCE_END_ADDR_HI_1`|31:0|0|Storage|
|`0x0200_0170`|`INVALID_FENCE_START_ADDR_LO_2`|31:0|0xFFFFFFFF|Storage|
|`0x0200_0174`|`INVALID_FENCE_START_ADDR_HI_2`|31:0|0xFFFFFFFF|Storage|
|`0x0200_0178`|`INVALID_FENCE_END_ADDR_LO_2`|31:0|0|Storage|
|`0x0200_017C`|`INVALID_FENCE_END_ADDR_HI_2`|31:0|0|Storage|
|`0x0200_0180`|`INVALID_FENCE_START_ADDR_LO_3`|31:0|0xFFFFFFFF|Storage|
|`0x0200_0184`|`INVALID_FENCE_START_ADDR_HI_3`|31:0|0xFFFFFFFF|Storage|
|`0x0200_0188`|`INVALID_FENCE_END_ADDR_LO_3`|31:0|0|Storage|
|`0x0200_018C`|`INVALID_FENCE_END_ADDR_HI_3`|31:0|0|Storage|
|`0x0200_0190`|`FLEX_PORT_ADDR_HASH_FN0_4`|17:0|1|Storage|
|`0x0200_0194`|`FLEX_PORT_ADDR_HASH_FN0_5`|17:0|2|Storage|
|`0x0200_0198`|`FLEX_PORT_ADDR_HASH_FN0_6`|17:0|4|Storage|
|`0x0200_019C`|`FLEX_PORT_ADDR_HASH_FN0_7`|17:0|8|Storage|
|`0x0200_01A0`|`FLEX_PORT_ADDR_HASH_FN0_8`|17:0|0x10|Storage|
|`0x0200_01A4`|`FLEX_PORT_ADDR_HASH_FN0_9`|17:0|0x20|Storage|
|`0x0200_01A8`|`FLEX_PORT_ADDR_HASH_FN0_10`|17:0|0x40|Storage|
|`0x0200_01AC`|`FLEX_PORT_ADDR_HASH_FN0_11`|17:0|0x80|Storage|
|`0x0200_01B0` + 4 * `i`, `i` from 0 to 3|`VC_THROTTLER_HANDSHAKES_PER_WINDOW[i]`|`vc3` (31:24), `vc2` (23:16), `vc1` (15:8), `vc0` (7:0)|0|Storage|
|`0x0200_01C0`|`VC_THROTTLER_CYCLES_PER_WINDOW`|7:0|0|Storage|
|`0x0200_01C4`|`FLEX_PORT_ADDR_HASH_FN1_4`|17:0|0|Storage|
|`0x0200_01C8`|`FLEX_PORT_ADDR_HASH_FN1_5`|17:0|0|Storage|
|`0x0200_01CC`|`FLEX_PORT_ADDR_HASH_FN1_6`|17:0|0|Storage|
|`0x0200_01D0`|`FLEX_PORT_ADDR_HASH_FN1_7`|17:0|0|Storage|
|`0x0200_01D4`|`FLEX_PORT_ADDR_HASH_FN1_8`|17:0|0|Storage|
|`0x0200_01D8`|`FLEX_PORT_ADDR_HASH_FN1_9`|17:0|0|Storage|
|`0x0200_01DC`|`FLEX_PORT_ADDR_HASH_FN1_10`|17:0|0|Storage|
|`0x0200_01E0`|`FLEX_PORT_ADDR_HASH_FN1_11`|17:0|0|Storage|
|`0x0200_01E4`|`FLEX_PORT_FN0_MASK_MATCH`|`match` (25:16), `mask` (9:0)|0|Storage|
|`0x0200_01E8`|`FLEX_PORT_FN1_MASK_MATCH`|`match` (25:16), `mask` (9:0)|0|Storage|
|`0x0200_01EC`|`FLEX_PORT_RD_PORT_IN_ORDER_MASK`|17:0|0|Storage|
|`0x0200_01F0`|`FLEX_PORT_RD_PORT_IN_ORDER_MATCH`|17:0|0xFFFFFFFF|Storage|
|`0x0200_01F4`|`FLEX_PORT_RD_PORT_RD_WR_GLOBAL_ENABLES`|`wr_port_perf_cnt_enable` (19), `wr_port_rw_barrier_order` (18), `wr_port_all_in_order` (17), `wr_port_write_in_order` (16), `rd_port_perf_cnt_enable` (3), `rd_port_rw_barrier_order` (2), `rd_port_all_in_order` (1), `rd_port_write_in_order` (0)|0|Storage|
|`0x0200_01F8`|`FLEX_PORT_STATUS_MUX_CFG`|`in_order` (12:8), `rd_wr` (0)|0|Storage|
|`0x0200_01FC`|`CFG_REG_63`|31:0|0|Storage|

## NoC address translation tables

The tables are at `0x0201_0000` to `0x0201_3FFF`. Offset bits 15:14 are ignored, so `0x0201_4000` to `0x0201_FFFF` reach the same words again; such an access is `NonContractualBehavior`. Offsets in the table below are from `0x0201_0000`:

|Offset|Register|Bits|Reset|Reads and writes|
|---|---|---|---|---|
|`0x000`|`ENABLE_TABLES`|`en_dynamic_routing` (1), `en_address_translation` (0)|0|Storage|
|`0x004`|`CLK_GATING`|`clk_gating_hysteresis` (7:1), `clk_gating_enable` (0)|0|Storage|
|`0x008`, `0x00C`|`DEBUG_LAST_SRC_ADDR_LO`, `_HI`|31:0|-|Hardware state|
|`0x010`, `0x014`|`DEBUG_LAST_DEST_ADDR_LO`, `_HI`|31:0|-|Hardware state|
|`0x018`, `0x01C`|`DEBUG_LAST_TRANS_SRC_ADDR_LO`, `_HI`|31:0|-|Hardware state|
|`0x020`, `0x024`|`DEBUG_LAST_TRANS_DEST_ADDR_LO`, `_HI`|31:0|-|Hardware state|
|`0x028`|`DEBUG_LAST_TRANSLATION`|`dest_y` (23:18), `dest_x` (17:12), `src_y` (11:6), `src_x` (5:0)|-|Hardware state|
|`0x02C`|`DEBUG_MISC`|`no_match` (11), `more_than_one_match` (10), `routing_table_more_than_one_match` (9), `last_use_dimension_oder` (8), `last_routing_table_idx` (7:0)|-|Hardware state|
|`0x030 + 0x18 * e`, `e` from 0 to 15|`MASK_TABLE_ENTRY_e`|`translate_addr` (28), `table_offset` (27:18), `ep_id_size` (17:12), `ep_id_idx` (11:6), `mask` (5:0)|0x3F|Storage, bits 28:0|
|`0x038 + 0x18 * e`|`MASK_TABLE_EP_LO_e`|31:0|0xFFFFFFFF|Storage|
|`0x03C + 0x18 * e`|`MASK_TABLE_EP_HI_e`|31:0|0xFFFFFFFF|Storage|
|`0x040 + 0x18 * e`|`MASK_TABLE_BAR_LO_e`|31:0|0|Storage|
|`0x044 + 0x18 * e`|`MASK_TABLE_BAR_HI_e`|31:0|0|Storage|
|`0x200 + 4 * e`, `e` from 0 to 31|`ROUTING_TABLE_MATCH[e]`|13:0|0x3FFF|Storage, bits 13:0|
|`0x300 + 0x80 * e + 4 * w`, `e` and `w` from 0 to 31|Word `w` of dynamic routing table entry `e`|31:0|None|[Below](#dynamic-routing-table)|
|`0x2000 + 4 * n`, `n` from 0 to 1023|`ENDPOINT_TABLE_ENTRY[n]`|`y` (11:6), `x` (5:0)|None|Storage, bits 11:0|

Entry 0's mask table registers have no `_e` suffix (`MASK_TABLE_ENTRY`, `MASK_TABLE_EP_LO`, and so on). Every other word of `0x0201_0000` to `0x0201_3FFF`, among them `0x034 + 0x18 * e`, reads as `0xFFFF_FFFF`, and a store to it changes nothing.

The endpoint table and the dynamic routing table have no reset value: a load of a word that no store has written returns an `UnpredictableValue`.

### Dynamic routing table

The dynamic routing table has 32 entries of 32 words, and the tables share one staging buffer of 31 words. A store to word `w` of an entry, for `w` from 0 to 30, writes word `w` of the staging buffer, not of the entry. A store to word 31 of entry `e` writes the whole entry: its words 0 to 30 take the staging buffer's words 0 to 30, and its word 31 the stored value. The store also writes the stored value to the staging buffer's word 0.

So to write an entry, store its words 0 to 30 and then its word 31. A load reads the entry, not the staging buffer.
