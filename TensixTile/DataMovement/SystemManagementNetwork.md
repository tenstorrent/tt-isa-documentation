# System management network node

This document describes Quasar.

Each Quasar Tensix tile has a node of the chip's system management network (SMN), through which the tile's resets, clocks, memory timing and harvesting, its node coordinates and its NoC security settings are configured. The tile's own requesters (the [data-movement cores](README.md), the RISCV T cores and the NoC) also reach the node's registers, at `0x0301_0000` to `0x0301_904F` in the data-movement cores' [memory map](README.md#memory-map). What the registers configure, and the network's own transactions, are not described here.

## Access

The node's registers are 64 bits wide. A 32-bit load or store reaches the low half of a register (address bit 2 clear) or its high half (bit 2 set), and a store writes only the bytes it stores.

|Address range|Contents|
|---|---|
|`0x0301_0000` to `0x0301_00C7`|The node's [master registers](#master-registers)|
|`0x0301_2000` to `0x0301_248F`|Address translation registers, which this node does not have: a load returns zero and a store changes nothing|
|`0x0301_3000` to `0x0301_300F`|The master's command buffer|
|`0x0301_4000` to `0x0301_4FFF`|The master's command data queue|
|`0x0301_5000` to `0x0301_503F`|The master's response descriptor queue|
|`0x0301_6000` to `0x0301_600F`|The master's response data queue|
|`0x0301_7000` to `0x0301_704F`, `0x0301_7100` to `0x0301_714F`|The [mailbox](#mailbox)'s two ports|
|`0x0301_7800` to `0x0301_7A3F`|The node's [slave registers](#slave-registers)|
|`0x0301_8000` to `0x0301_8137`|The node's [NoC and security registers](#noc-and-security-registers)|

A store to the command buffer or the command data queue sends a command on the network, and a load from a response queue takes a response from it; neither is described here. A load from the command buffer or the command data queue, and a store to a response queue, are `NonContractualBehavior`: the load returns the error word below, and the store changes nothing.

Any other address from `0x0301_0000` to `0x0301_904F` answers with an error: a load returns `0xBADCAB1E` if bit 2 of its address is clear and `0xCA11AB1E` if it is set, and a store changes nothing. The data-movement core that made the access gets no fault: a load simply returns the error word.

In the tables below, _Storage_ means a store writes the register's bits that software can write, and a load returns what was last written, or the reset value until then. _Hardware state_ means the hardware sets some of the register's bits: what a load returns is not described here. A _command_ bit acts once when written with 1, which is not described here, and reads as 0. A register in the tables is at the address given (its low half) and the address plus 4 (its high half).

## Master registers

|Address|Register|Reset|Reads and writes|
|---|---|---|---|
|`0x0301_0000`|`SMN_MST_CTRL`|0x100010000|Storage, but bits 24, 0: command|
|`0x0301_0008`|`SMN_MST_CMD_TIMEOUT`|0xFFFFFFFF|Storage|
|`0x0301_0010`|`SMN_MST_RESP_TIMEOUT`|0xFFFFFFFF|Storage|
|`0x0301_0018`|`SMN_MST_RESP_INT_THD`|0|Storage|
|`0x0301_0020`|`SMN_MST_STATUS`|0|Hardware state|
|`0x0301_0028`|`SMN_MST_CMD_DESC_QUEUE_STATUS`|2|Hardware state|
|`0x0301_0030`|`SMN_MST_CMD_DATA_QUEUE_STATUS`|2|Hardware state|
|`0x0301_0038`|`SMN_MST_RESP_DESC_QUEUE_STATUS`|2|Hardware state|
|`0x0301_0040`|`SMN_MST_RESP_DATA_QUEUE_STATUS`|2|Hardware state|
|`0x0301_0048`|`SMN_MST_OUTST_DESC_QUEUE_STATUS`|2|Hardware state|
|`0x0301_0050`|`SMN_MST_ERROR_STATUS`|0|Hardware state|
|`0x0301_0058`|`SMN_MST_EXP_DESC_HDR`|0|Hardware state|
|`0x0301_0060`|`SMN_MST_EXP_DESC_CMD`|0|Hardware state|
|`0x0301_0068`|`SMN_MST_EXP_DESC_ADDR`|0|Hardware state|
|`0x0301_0070`|`SMN_MST_EXP_DESC_EOF`|0|Hardware state|
|`0x0301_0078`|`SMN_MST_RECVD_DESC_HDR`|0|Hardware state|
|`0x0301_0080`|`SMN_MST_RECVD_DESC_CMD`|0|Hardware state|
|`0x0301_0088`|`SMN_MST_RECVD_DESC_ADDR`|0|Hardware state|
|`0x0301_0090`|`SMN_MST_RECVD_DESC_EOF`|0|Hardware state|
|`0x0301_0098`|`SMN_MST_INT_ENABLE`|0|Storage|
|`0x0301_00A0`|`SMN_MST_INT_STATUS`|0|Hardware state|
|`0x0301_00A8`|`SMN_MST_INT_STATUS_RAW`|0x180|Hardware state|
|`0x0301_00B0`|`SMN_MST_INT_CLEAR`|0|Storage, but bits 9:0: command|
|`0x0301_00B8`|`SMN_FRAME_CNT`|0|Hardware state|
|`0x0301_00C0`|`SMN_FRAME_ERR_CNT`|0|Hardware state|

## Mailbox

The mailbox carries 64-bit words between its two ports, `p` = 0 at `0x0301_7000` and `p` = 1 at `0x0301_7100`, through two first-in-first-out queues of 16 words each: port `p` pushes onto queue `p` and pops from queue `1 - p`. Each port has ten 64-bit registers, register `r` at `0x0301_7000 + 0x100 * p + 8 * r`:

|`r`|Register|Load|Store|
|--:|---|---|---|
|0|`SMN_MBOXW`|Returns `0xFEEDC0DE` (high half 0)|Pushes the bytes stored, with every other byte of the word 0, onto queue `p`|
|1|`SMN_MBOXR`|Pops queue `1 - p`, and returns the half of the popped word that it addresses: each load pops a word, so a 32-bit load gets only half of one|`NonContractualBehavior`: changes nothing|
|2|`SMN_MBOX_STATUS`|`empty` (bit 0): queue `1 - p` is empty; `full` (bit 1): queue `p` holds 16 words; `wfifol` (bit 2): queue `p` holds more words than `SMN_MBOX_WIRQT`; `rfifol` (bit 3): queue `1 - p` holds more than `SMN_MBOX_RIRQT`|`NonContractualBehavior`: changes nothing|
|3|`SMN_MBOX_ERROR`|Returns `read_error` (bit 0) and `write_error` (bit 1), and clears both|`NonContractualBehavior`: changes nothing|
|4|`SMN_MBOX_WIRQT`|Returns the threshold|Sets the threshold (bits 3:0) to the value stored, or to 15 if the value stored is 16 or more|
|5|`SMN_MBOX_RIRQT`|Returns the threshold|Likewise|
|6|`SMN_MBOX_IRQS`|Returns `wtirq` (bit 0), `rtirq` (bit 1) and `eirq` (bit 2)|With byte 0 stored, clears the bits stored as 1|
|7|`SMN_MBOX_IRQEN`|Returns the enables (bits 2:0)|With byte 0 stored, sets the enables to bits 2:0|
|8|`SMN_MBOX_IRQP`|Returns `SMN_MBOX_IRQS & SMN_MBOX_IRQEN`, the mailbox's interrupt|`NonContractualBehavior`: changes nothing|
|9|`SMN_MBOX_CTRL`|Returns 0|With byte 0 stored, empties queue `1 - p` if bit 1 is stored as 1, and queue `p` if bit 0 is|

The thresholds, the interrupt bits and their enables reset to 0, and both queues to empty. `wtirq` becomes set whenever `wfifol` is set, and `rtirq` whenever `rfifol` is set, and each stays set until a store to `SMN_MBOX_IRQS` clears it.

A push onto a full queue is dropped, and sets `write_error` and `eirq`. A pop from an empty queue returns `0xFEEDDEAD` (high half 0), and sets `read_error` and `eirq`. Both also answer with an error, which reaches a data-movement core as the load's data, so each is `NonContractualBehavior`.

## Slave registers

|Address|Register|Reset|Reads and writes|
|---|---|---|---|
|`0x0301_7800` + 8 * `i`, `i` from 0 to 7|`SMN_SLV_SCRATCH_REG[i]`|0|Storage|
|`0x0301_7840` + 8 * `i`, `i` from 0 to 7|`SMN_SLV_EXT_STATUS[i]`|0|Hardware state|
|`0x0301_7880`|`SMN_SLV_EXT_ERROR`|0|Hardware state|
|`0x0301_7888`|`SMN_SLV_INT_CLEAR`|0|Storage, but bits 15:8, 0: command|
|`0x0301_7890`|`SMN_SLV_INT_ENABLE`|0|Storage|
|`0x0301_7898`|`SMN_SLV_INT_STATUS`|0|Hardware state|
|`0x0301_78A0`|`SMN_SLV_INT_STATUS_RAW`|0|Hardware state|
|`0x0301_78A8`|`SMN_NODE_CTRL`|0|Storage|
|`0x0301_78B0`|`SMN_SLV_CLK_CTRL`|0xFFFF0000|Storage|
|`0x0301_78B8`|`SMN_SLV_DEBUG`|0|Hardware state, but bit 32: command|
|`0x0301_78C0`|`SMN_SLV_ECC_ERR_CNT`|0|Hardware state, but bit 32: command|
|`0x0301_78C8`|`SMN_SLV_PARSER_TIMEOUT`|0xFFFFFFFF|Storage|
|`0x0301_78D0`|`SMN_SLV_AXI_TIMEOUT`|0xFFFFFFFF|Storage|
|`0x0301_78D8`|`SMN_SLV_ROUTER_TIMEOUT`|0xFFFFFFFF|Storage|
|`0x0301_78E0`|`SMN_SLV_FIREWALL_SMN2AXI_0_RANGE_RW`|3|Storage|
|`0x0301_78E8`|`SMN_SLV_FIREWALL_SMN2AXI_0_START_ADDR`|0x30178A8|Storage|
|`0x0301_78F0`|`SMN_SLV_FIREWALL_SMN2AXI_0_END_ADDR`|0x3020000|Storage|
|`0x0301_78F8`|`SMN_SLV_FIREWALL_SMN2AXI_1_RANGE_RW`|3|Storage|
|`0x0301_7900`|`SMN_SLV_FIREWALL_SMN2AXI_1_START_ADDR`|0x3010000|Storage|
|`0x0301_7908`|`SMN_SLV_FIREWALL_SMN2AXI_1_END_ADDR`|0x3017000|Storage|
|`0x0301_7910`|`SMN_SLV_FIREWALL_SMN2AXI_2_RANGE_RW`|0|Storage|
|`0x0301_7918`|`SMN_SLV_FIREWALL_SMN2AXI_2_START_ADDR`|0|Storage|
|`0x0301_7920`|`SMN_SLV_FIREWALL_SMN2AXI_2_END_ADDR`|0|Storage|
|`0x0301_7928`|`SMN_SLV_FIREWALL_SMN2AXI_3_RANGE_RW`|0|Storage|
|`0x0301_7930`|`SMN_SLV_FIREWALL_SMN2AXI_3_START_ADDR`|0|Storage|
|`0x0301_7938`|`SMN_SLV_FIREWALL_SMN2AXI_3_END_ADDR`|0|Storage|
|`0x0301_7940`|`SMN_SLV_FIREWALL_LOCAL_MST_0_RANGE_RW`|0|Storage|
|`0x0301_7948`|`SMN_SLV_FIREWALL_LOCAL_MST_0_START_ADDR`|0x30178A8|Storage|
|`0x0301_7950`|`SMN_SLV_FIREWALL_LOCAL_MST_0_END_ADDR`|0x3020000|Storage|
|`0x0301_7958`|`SMN_SLV_FIREWALL_LOCAL_MST_1_RANGE_RW`|0|Storage|
|`0x0301_7960`|`SMN_SLV_FIREWALL_LOCAL_MST_1_START_ADDR`|0|Storage|
|`0x0301_7968`|`SMN_SLV_FIREWALL_LOCAL_MST_1_END_ADDR`|0|Storage|
|`0x0301_7970`|`SMN_SLV_FIREWALL_LOCAL_MST_2_RANGE_RW`|0|Storage|
|`0x0301_7978`|`SMN_SLV_FIREWALL_LOCAL_MST_2_START_ADDR`|0|Storage|
|`0x0301_7980`|`SMN_SLV_FIREWALL_LOCAL_MST_2_END_ADDR`|0|Storage|
|`0x0301_7988`|`SMN_SLV_FIREWALL_LOCAL_MST_3_RANGE_RW`|0|Storage|
|`0x0301_7990`|`SMN_SLV_FIREWALL_LOCAL_MST_3_START_ADDR`|0|Storage|
|`0x0301_7998`|`SMN_SLV_FIREWALL_LOCAL_MST_3_END_ADDR`|0|Storage|
|`0x0301_79A0`|`SMN_SLV_AXI_MST_ISOLATE`|0|Storage|
|`0x0301_79A8`|`SMN_SLV_ROUTER_ERR_INJ`|0|Storage, but bits 8, 1: command|
|`0x0301_79B0`|`SMN_SLV_TILE_RESET`|0|Storage|
|`0x0301_79B8`|`SMN_SLV_TILE_CLKEN_FORCEREF`|0xFFFFFF|Storage|
|`0x0301_79C0`|`SMN_SLV_TILE_FREQ_SEL`|0x109|Storage|
|`0x0301_79C8`|`SMN_SLV_TILE_CLK_WAVE_CTRL`|0|Storage|
|`0x0301_79D0`|`SMN_SLV_TILE_CLK_STATUS`|0|Hardware state|
|`0x0301_79D8`|`SMN_SLV_TILE_HARVEST_PD`|0|Storage|
|`0x0301_79E0`|`SMN_SLV_TILE_MEM_CFG_RA1_UHD`|0xAA|Storage|
|`0x0301_79E8`|`SMN_SLV_TILE_MEM_CFG_RF1_UHD`|0xAA|Storage|
|`0x0301_79F0`|`SMN_SLV_TILE_MEM_CFG_RA1_HS`|0x22|Storage|
|`0x0301_79F8`|`SMN_SLV_TILE_MEM_CFG_RF1_HS`|0x22|Storage|
|`0x0301_7A00`|`SMN_SLV_TILE_MEM_CFG_RD2_HS`|0x45|Storage|
|`0x0301_7A08`|`SMN_SLV_TILE_MEM_CFG_RD2_UHS`|0x655|Storage|
|`0x0301_7A10`|`SMN_SLV_PLL_PERFORMANCE_LOCK`|0|Storage|
|`0x0301_7A18`|`SMN_SLV_REFCLK_BUMPPAD`|1|Storage|
|`0x0301_7A20`|`SMN_SLV_NODE_COORD_OVERRIDE`|0|Hardware state|
|`0x0301_7A28`|`SMN_SLV_TILE_MEM_CFG_RD2_HS_EMC`|0x45|Storage|
|`0x0301_7A30`|`SMN_SLV_TILE_MEM_CFG_RA1_UHD_EMC`|0xAA|Storage|
|`0x0301_7A38`|`SMN_SLV_FUSE_MVMUL_REDUCE`|0|Storage|

Four rules of the slave's local firewall can refuse the tile's own accesses to the address translation registers and to `0x0301_7000` and above. Rule `n`, from 0 to 3, applies to loads while bit 0 of `SMN_SLV_FIREWALL_LOCAL_MST_<n>_RANGE_RW` is set and to stores while bit 1 is set: a load or store at an address from `SMN_SLV_FIREWALL_LOCAL_MST_<n>_START_ADDR` (inclusive) to `SMN_SLV_FIREWALL_LOCAL_MST_<n>_END_ADDR` (exclusive; a value of 0 means no upper limit), each the low 38 bits of its register, answers with an error as above instead of reaching the register. Out of reset no rule applies.

## NoC and security registers

|Address|Register|Reset|Reads and writes|
|---|---|---|---|
|`0x0301_8000`|`SMN_NOC_SEC_X_Y`|0|Storage|
|`0x0301_8008`|`SMN_NOC_SEC_MESH_X_Y_ORIENTATION`|0|Storage|
|`0x0301_8010`|`SMN_NOC_SEC_ENDPOINT_ID`|0|Storage|
|`0x0301_8018`|`SMN_NOC_SEC_X_Y_DEFAULT`|0|Hardware state|
|`0x0301_8020`|`SMN_NOC_SEC_MESH_X_Y_ORIENTATION_DEFAULT`|0|Hardware state|
|`0x0301_8028`|`SMN_NOC_SEC_ENDPOINT_ID_DEFAULT`|0|Hardware state|
|`0x0301_8030`|`SMN_NOC_SEC_FENCE_ENABLE`|0|Storage|
|`0x0301_8038`|`SMN_NOC_SEC_SECURE_GROUP_ID`|0|Storage|
|`0x0301_8040`|`SMN_NOC_SEC_RANGE_START_0`|0|Storage|
|`0x0301_8048`|`SMN_NOC_SEC_RANGE_END_0`|0|Storage|
|`0x0301_8050`|`SMN_NOC_SEC_RANGE_START_1`|0|Storage|
|`0x0301_8058`|`SMN_NOC_SEC_RANGE_END_1`|0|Storage|
|`0x0301_8060`|`SMN_NOC_SEC_RANGE_START_2`|0|Storage|
|`0x0301_8068`|`SMN_NOC_SEC_RANGE_END_2`|0|Storage|
|`0x0301_8070`|`SMN_NOC_SEC_RANGE_START_3`|0|Storage|
|`0x0301_8078`|`SMN_NOC_SEC_RANGE_END_3`|0|Storage|
|`0x0301_8080`|`SMN_NOC_SEC_RANGE_START_4`|0|Storage|
|`0x0301_8088`|`SMN_NOC_SEC_RANGE_END_4`|0|Storage|
|`0x0301_8090`|`SMN_NOC_SEC_RANGE_START_5`|0|Storage|
|`0x0301_8098`|`SMN_NOC_SEC_RANGE_END_5`|0|Storage|
|`0x0301_80A0`|`SMN_NOC_SEC_RANGE_START_6`|0|Storage|
|`0x0301_80A8`|`SMN_NOC_SEC_RANGE_END_6`|0|Storage|
|`0x0301_80B0`|`SMN_NOC_SEC_RANGE_START_7`|0|Storage|
|`0x0301_80B8`|`SMN_NOC_SEC_RANGE_END_7`|0|Storage|
|`0x0301_80C0` + 8 * `i`, `i` from 0 to 7|`SMN_NOC_SEC_ATTRIBUTE[i]`|0|Storage|
|`0x0301_8100`|`SMN_NOC_SEC_MASTER_LEVEL`|0xFF0|Storage|
|`0x0301_8108`|`SMN_NOC_SEC_VIOLATION_FIFO_STATUS`|0|Hardware state|
|`0x0301_8110`|`SMN_NOC_SEC_VIOLATION_FIFO_RDDATA`|0|Hardware state|
|`0x0301_8118`|`SMN_NOC_SEC_DEFAULT_RANGE_ATTRIBUTE`|0|Storage|
|`0x0301_8120`|`SMN_NOC_SEC_DEFAULT_RANGE_START`|0x2000400|Storage|
|`0x0301_8128`|`SMN_NOC_SEC_DEFAULT_RANGE_END`|0x20004FF|Storage|
|`0x0301_8130`|`SMN_NOC_SEC_POP_VIOLATION_FIFO`|0|Storage, but bit 0: command|
