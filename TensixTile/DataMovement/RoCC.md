# RoCC

This document describes Quasar.

Each of a Quasar tile's eight [data-movement cores](README.md) has a RoCC unit, which the core drives with custom instructions. A core's RoCC unit holds:
* A read command buffer, a write command buffer and a simple command buffer, from which the core issues NoC transactions.
* A read [address generator](AddressGenerator.md) and a write address generator, which work with the read and write command buffers.
* An interface to the tile's [fast dispatch sideband (FDS)](FastDispatchSideband.md).

## Instructions

Every RoCC instruction is an R-type instruction: `.insn r opcode, funct3, funct7, rd, rs1, rs2`. `funct3` bit 2 says whether the instruction writes `rd`, bit 1 whether it reads `rs1`, and bit 0 whether it reads `rs2`. The opcode and `funct7` select the part of the RoCC unit:

|Opcode|`funct7`|Part|
|---|---|---|
|custom-0 (`0x0B`)|0 to 63|[Read command buffer](#command-buffer-instructions)|
|custom-0 (`0x0B`)|64 to 127|[Write command buffer](#command-buffer-instructions)|
|custom-1 (`0x2B`)|0 to 31|[Read address generator](AddressGenerator.md#instructions)|
|custom-1 (`0x2B`)|32 to 63|[Write address generator](AddressGenerator.md#instructions)|
|custom-1 (`0x2B`)|64 to 127|[Simple command buffer](#command-buffer-instructions)|
|custom-2 (`0x5B`)|35|The overlay's [tile counters](TileCounters.md)|
|custom-2 (`0x5B`)|36|[FDS](FastDispatchSideband.md) access|
|custom-2 (`0x5B`)|37 to 39|[Tiles-to-process thresholds](#tiles-to-process-counts)|

Other custom-2 instructions and custom-3 (`0x7B`) are not described here.

## Command buffer instructions

A command buffer instruction's `funct7 % 64` selects its operation:

|`funct7 % 64`|Operation|
|---|---|
|0 to 46|Register access: with `rs1`, writes `rs1` to the command buffer's [register](#command-buffer-registers) `funct7 % 64`; with `rd`, returns that register's value from before the write.|
|50, 51|With `rs1`: sets transaction ID `rs1`'s [tiles-to-process count](#tiles-to-process-counts) of writes (50) or of responses (51) to zero.|
|52|With `rd` and `rs1`: returns transaction ID `rs1`'s [tiles-to-process count](#tiles-to-process-counts) of iDMA packets.|
|53, 54|With `rd` and `rs1`: returns transaction ID `rs1`'s [tiles-to-process count](#tiles-to-process-counts) of writes (53) or of responses (54).|
|55|[Issue a write](#issuing-noc-requests), with `rs1` and optionally `rs2`.|
|56|[Issue a read](#issuing-noc-requests), with `rs1` and optionally `rs2`.|
|57|With `rd` and `rs1`: the number of [iDMA](#idma) packets with transaction ID `rs1` that haven't been acknowledged yet.|
|58|With `rd` and `rs1`: the iDMA's free space on request VC `rs1`. With no iDMA packet in flight it is 8 for VCs 0 to 7 and 0 for VCs 8 to 15.|
|59|Reset, with `funct3` 0: sets the command buffer's registers to their [reset values](#command-buffer-registers), except that `REQ_VC_SIZE`, `RESP_VC_BASE`, `RESP_VC_SIZE` and `TR_ID_SIZE` become zero, and `IE`, `PER_TR_ID_IE_0` to `PER_TR_ID_IE_2` and `DEBUG` bit 0 keep their values.|
|60|With `rd`: the number of responses still expected for requests with transaction ID `rs1` (one for each request packet that asks for a response; `MCAST_DESTS` for a [multicast](#atomics-and-multicast)), less those that have arrived. Without `rs1`, the transaction ID is `TR_ACK_TR_ID`'s (`TR_ID`'s for the simple command buffer).|
|61|With `rd`: the number of write packets with transaction ID `rs1` that haven't been sent yet. Without `rs1`, the transaction ID is `WR_SENT_TR_ID`'s (`TR_ID`'s for the simple command buffer).|
|62|With `rd` and `rs1`: the NIU's free space on request VC `rs1`. With no request in flight it is `0x22` for each of VCs 0 to 15; it is lower for a while after a request on that VC is issued.|
|63|[Issue a request](#issuing-noc-requests): with neither `rs1` nor `rs2`, from the registers as they are; with `rs1`, and optionally `rs2`, an inline write.|

The counts that 53, 54, 60 and 61 return are the core's: a request issued from any of its three command buffers counts in what all three return. 60 counts modulo 2<sup>16</sup>.

The simple command buffer takes operations 0 to 46 (on its [registers](#command-buffer-registers)), 53 to 56 and 59 to 63 as the others do. Its operations 49 to 52, 57 and 58, operation 49 of the other command buffers, and the forms not listed (58 and 62 without `rs1`, for instance), are not described here.

## Issuing NoC requests

An issue operation sends one NoC request, as [NoC requests from the NIU's register sets](NoCRequests.md) describes, built from the command buffer's registers:

|Request|From the command buffer|
|---|---|
|Kind|An [atomic](#atomics-and-multicast) if `MISC`'s `atomic_trans` (bit 10) is set and `write_trans` (bit 9) is clear; else a read if `write_trans` is clear; an inline write if `write_trans` and `inline_wr` (bit 2) are set; else a write|
|Answered|A read always; a write, inline write or atomic unless `MISC`'s `posted` (bit 1) is set|
|Source|A read: `SRC_ADDR` in the tile at `SRC_COORD`'s coordinates. A write: `SRC_ADDR` in the issuing tile. An inline write: the low `LEN_BYTES` bytes of `INLINE_DATA`|
|Destination|`DEST_ADDR` in the tile at `DEST_COORD`'s coordinates|
|Length|`LEN_BYTES`, in packets of at most `MAX_BYTES_IN_PACKET` bytes|
|Transaction ID|`TR_ID`|

The issue operation first writes some of the registers, which keep the values written:
* 63 with `rs1`: `INLINE_DATA` becomes `rs1`, and `MISC`'s `write_trans` and `inline_wr` are set. With `rs2` too, `LEN_BYTES` becomes `rs2`'s bits 59:57 plus 1, and, if `rs2`'s bit 60 is set, `DEST_COORD`'s `x` and `y` become `rs2`'s bits 37:32 and 43:38 and `DEST_ADDR` becomes `rs2`'s bits 31:0.
* 55 (write) with `rs1`: `LEN_BYTES` becomes `rs1`'s bits 63:32, `SRC_ADDR` its bits 31:0, `SRC_COORD`'s `x` and `y` the issuing tile's coordinates, and `MISC`'s `write_trans` is set. With `rs2` and its bit 60 set: `DEST_COORD`'s `x` and `y` become `rs2`'s bits 37:32 and 43:38, `DEST_ADDR` its bits 31:0, `PACKET_TAGS`'s `flush_bit` and `snoop_bit` its bits 63 and 62, and `MISC`'s `posted` its bit 61.
* 56 (read) with `rs1`: `LEN_BYTES` becomes `rs1`'s bits 63:32, `DEST_ADDR` its bits 31:0, `DEST_COORD`'s `x` and `y` the issuing tile's coordinates, and `MISC`'s `write_trans` is cleared. With `rs2` and its bit 60 set: `SRC_COORD`'s `x` and `y` become `rs2`'s bits 37:32 and 43:38, and `SRC_ADDR` its bits 31:0.

The other forms (55, 56 and 63 with `rs2`'s bit 60 clear, and `rs2`'s bits 63 to 61 for 56 and 63, for instance), and what the other registers change (the other `MISC` bits, the scatter registers, `L1_ACCUM_CFG`, `AXI_OPT_1` and `AXI_OPT_2` but for the [iDMA](#idma)'s zero mode), are not described here.

### Atomics and multicast

An atomic is the atomic of [NoC requests from the NIU's register sets](NoCRequests.md#atomics) with:
* `LEN_BYTES`'s bits 15:0 as the L1's instruction (`AT_LEN`), and `INLINE_DATA`'s bits 31:0 as its data (`AT_DATA`);
* the 16-byte L1 line holding `DEST_ADDR`, in the tile at `DEST_COORD`'s coordinates, as its target;
* if it is answered, `SRC_ADDR` in the tile at `SRC_COORD`'s coordinates as the address its response writes the result to (`NoCAtomicResult`).

A request with `MISC`'s `multicast` (bit 3) set is a multicast. If it is answered, it raises count 60 of its transaction ID by `MCAST_DESTS`, and each response that arrives lowers it by one, so `MCAST_DESTS` should be the number of NIUs that receive it: with a larger value the count never returns to zero, and with a smaller one it wraps. Which NIUs receive a multicast from a command buffer is not described here.

## Automatic increments

`AUTOINC`'s bits change some of the registers after operation 63 has issued a request from them (what they do with 55 and 56 is not described here):

|`AUTOINC` bit|Register|Change|
|---|---|---|
|`src_addr_inc_en` (0)|`SRC_ADDR`|Goes up by `LEN_BYTES`|
|`dest_addr_inc_en` (1)|`DEST_ADDR`|Goes up by `LEN_BYTES`|
|`trid_inc_en` (2)|`TR_ID`|Goes up by one, within `TR_ID_BASE` to `TR_ID_BASE + TR_ID_SIZE - 1`|
|`req_vc_inc_en` (3)|`REQ_VC`|Goes up by one for each packet, within `REQ_VC_BASE` to `REQ_VC_BASE + REQ_VC_SIZE - 1`; by one for each request if `req_vc_inc_on_entire_trans` (5) is also set|
|`resp_vc_inc_en` (4)|`RESP_VC`|Goes up by one for each request, within `RESP_VC_BASE` to `RESP_VC_BASE + RESP_VC_SIZE - 1`, if `resp_vc_inc_on_entire_trans` (6) is also set|

"Within `B` to `B + S - 1`" means the value after the change is `B + (V - B + n) % S`, for a value `V` from `B` to `B + S - 1` that goes up by `n`. With `MISC`'s `wrapping_en` (bit 8) set, `SRC_ADDR` and `DEST_ADDR` stay within `SRC_BASE` to `SRC_BASE + SRC_SIZE - 1` and `DEST_BASE` to `DEST_BASE + DEST_SIZE - 1` in the same way, and so do the request's own bytes: a request that runs past the end of either window continues at its base. `TR_ID` wraps whether `wrapping_en` is set or not. With `resp_vc_inc_en` set and `resp_vc_inc_on_entire_trans` clear, `RESP_VC` keeps its value.

## iDMA

With `MISC`'s `iDMA_en` (bit 16) and `write_trans` set, operation 63 copies `LEN_BYTES` bytes from `SRC_ADDR` to `DEST_ADDR` within the issuing tile's L1, through the tile's iDMA (a direct memory access engine) instead of the NoC, in packets of at most `MAX_BYTES_IN_PACKET` bytes. With `AXI_OPT_1`'s `src_protocol` (bits 62:60) set to 4, it writes zeros instead of the source bytes. The NIU's counters and counts 60 and 61 don't change: count 57 goes up by one for each packet and down by one when the packet is acknowledged, and the iDMA tiles-to-process count goes up by one then. These are the iDMA copies described here: within the issuing tile, with `SRC_COORD` and `DEST_COORD` giving its own coordinates. Copies to or from other tiles, the other issue operations and the other `MISC` bits with `iDMA_en` are not described here.

## Tiles-to-process counts

Each transaction ID has three tiles-to-process counts, shared by a core's three command buffers and left unchanged by their reset operation. The count of responses goes up by one for each response that arrives (a read packet's, a non-posted write packet's, or each of a multicast's); the count of writes goes up by one for each write packet sent, posted or not (not an inline write); the count of iDMA packets goes up by one for each [iDMA](#idma) packet acknowledged. Operations 54, 53 and 52 read them, and 51 and 50 set the first two to zero.

Each transaction ID also has three 16-bit thresholds, which custom-2 instructions with `funct7` 37, 38 and 39 reach: with `rs1` and `rs2`, the instruction sets transaction ID `rs1`'s threshold to `rs2`'s bits 15:0; with `rd` and `rs1`, it returns it. Every threshold resets to `0xFFFF`. What the thresholds and the counts drive (interrupts) is not described here.

## Register files

A RoCC unit's registers are also in the data-movement cores' [memory map](README.md#memory-map), in six register files of `0x200` bytes. Core `c`'s file `k` is at `0x0300_4000 + 0xC00 * c + 0x200 * k`, for `c` from 0 to 7:

|`k`|File|
|---|---|
|0|Read command buffer|
|1|Write command buffer|
|2|Read [address generator](AddressGenerator.md#registers)|
|3|Write address generator|
|4|Simple command buffer|
|5|Misc|

Every register is 64 bits: register `r` of a file is the word at byte offset `8 * r` (its low 32 bits) and the word at `8 * r + 4` (its high 32 bits). Any data-movement core reaches any core's register files with 32-bit loads and stores. A load or store of a core's register files while that core is held in reset never completes, which is `UndefinedBehavior`.

A load of a word past a file's last register is `UndefinedBehavior`: byte offsets `0x178` to `0x1FF` of a command buffer, `0xC8` to `0x1FF` of an address generator, `0x008` to `0x1FF` of the misc file. The misc file's two words at offsets `0x000` and `0x004` read as zero, and a store to them changes nothing.

## Command buffer registers

A store or a register access instruction writes the register's bits in the table; its other bits read as zero. Every register resets to the value in the table.

|`r`|Register|Bits|Reset|
|---|---|---|---|
|0|`IE`|`per_idma_vc_has_space_ie` (59:48), `per_vc_has_space_ie` (43:32), `vc_has_space_ie` (2), `wr_count_zero_ie` (1), `tr_count_zero_ie` (0)|0|
|1|`IP`|Interrupt pending bits (below)|0|
|2|`WR_SENT_TR_ID`|4:0|0|
|3|`TR_ACK_TR_ID`|4:0|0|
|4|`SRC_ADDR`|63:0|0|
|5|`SRC_BASE`|63:0|0|
|6|`SRC_SIZE`|63:0|0|
|7|`SRC_COORD`|`y` (11:6), `x` (5:0)|0|
|8|`DEST_ADDR`|63:0|0|
|9|`DEST_BASE`|63:0|0|
|10|`DEST_SIZE`|63:0|0|
|11|`DEST_COORD`|`mcast_start_y` (23:18), `mcast_start_x` (17:12), `y` (11:6), `x` (5:0)|0|
|12|`LEN_BYTES`|63:0|0|
|13|`REQ_VC`|3:0|0|
|14|`REQ_VC_BASE`|3:0|0|
|15|`REQ_VC_SIZE`|3:0|8|
|16|`RESP_VC`|3:0|0xC|
|17|`RESP_VC_BASE`|3:0|0xC|
|18|`RESP_VC_SIZE`|3:0|4|
|19|`TR_ID`|4:0|0|
|20|`TR_ID_BASE`|4:0|0|
|21|`TR_ID_SIZE`|4:0|0x1F|
|22|`MCAST_EXCLUDE`|`strided_skip_y` (22:21), `strided_keep_y` (20:19), `strided_skip_x` (18:17), `strided_keep_x` (16:15), `quad_excl_dir_y` (14), `quad_excl_dir_x` (13), `quad_excl_coord_y` (12:7), `quad_excl_coord_x` (6:1), `quad_excl_enable` (0)|0|
|23|`SCATTER_LIST_ADDR`|63:0|0|
|24|`SCATTER_BASE_ADDR`|63:0|0|
|25|`SCATTER_INDEX`|31:0|0|
|26|`SCATTER_TIMES`|31:0|0|
|27|`SCATTER_ADDR[0]`|63:0|0|
|28|`SCATTER_ADDR[1]`|63:0|0|
|29|`SCATTER_ADDR[2]`|63:0|0|
|30|`SCATTER_ADDR[3]`|63:0|0|
|31|`INLINE_DATA`|63:0|0|
|32|`MAX_BYTES_IN_PACKET`|17:0|0x10000|
|33|`MCAST_DESTS`|15:0|0|
|34|`L1_ACCUM_CFG`|`l1_atomic_operation` (15:12), `reserved` (11:4), `disable_sat` (3), `l1_atomic_fmt` (2:0)|0|
|35|`AXI_OPT_1`|`src_protocol` (62:60), `dst_protocol` (59:57)|0x1200000000000000|
|36|`AXI_OPT_2`|None|0|
|37|`AUTOINC`|`resp_vc_inc_on_entire_trans` (6), `req_vc_inc_on_entire_trans` (5), `resp_vc_inc_en` (4), `req_vc_inc_en` (3), `trid_inc_en` (2), `dest_addr_inc_en` (1), `src_addr_inc_en` (0)|0|
|38|`PACKET_TAGS`|`flush_bit` (1), `snoop_bit` (0)|0|
|39|`DEBUG`|`debug_assert_zero_size_reg` (0); bits 43:32, 2 and 1 are read only|0x80000000000|
|40|`MISC`|`path_res_disable` (18), `force_dim_routing` (17), `iDMA_en` (16), `l1_accum_en` (15), `scatter_list_has_xy` (14), `scatter_list_has_size` (13), `dis_linked_per_trans` (12), `byte_enable_trans` (11), `atomic_trans` (10), `write_trans` (9), `wrapping_en` (8), `scatter_list_to_dest_addr` (7), `scatter_list_en` (6), `src_include` (5), `multicast_mode` (4), `multicast` (3), `inline_wr` (2), `posted` (1), `linked` (0)|0x20|
|41|`PER_TR_ID_IE_0`|`irq_per_tr_id_wr_count_zero_ie` (63:32), `irq_per_tr_id_zero_ie` (31:0)|0|
|42|`PER_TR_ID_IE_1`|`irq_per_tr_id_tiles_to_process_ie` (63:32), `irq_per_tr_id_idma_zero_ie` (31:0)|0|
|43|`PER_TR_ID_IE_2`|`irq_per_tr_id_idma_tiles_to_process_ie` (63:32), `irq_per_tr_id_wr_tiles_to_process_ie` (31:0)|0|
|44|`PER_TR_ID_IP_0`|Interrupt pending bits (below)|0|
|45|`PER_TR_ID_IP_1`|Interrupt pending bits (below)|0|
|46|`PER_TR_ID_IP_2`|Interrupt pending bits (below)|0|

The simple command buffer has fewer registers, at the same `r`:

|`r`|Register|Bits|Reset|
|---|---|---|---|
|0|`IE`|`per_vc_has_space_ie` (43:32), `vc_has_space_ie` (2), `wr_count_zero_ie` (1), `tr_count_zero_ie` (0)|0|
|4|`SRC_ADDR`|63:0|0|
|7|`SRC_COORD`|`y` (11:6), `x` (5:0)|0|
|8|`DEST_ADDR`|63:0|0|
|11|`DEST_COORD`|`mcast_start_y` (23:18), `mcast_start_x` (17:12), `y` (11:6), `x` (5:0)|0|
|12|`LEN_BYTES`|63:0|0|
|13|`REQ_VC`|3:0|0|
|16|`RESP_VC`|3:0|0xC|
|19|`TR_ID`|4:0|0|
|22|`MCAST_EXCLUDE`|`strided_skip_y` (22:21), `strided_keep_y` (20:19), `strided_skip_x` (18:17), `strided_keep_x` (16:15), `quad_excl_dir_y` (14), `quad_excl_dir_x` (13), `quad_excl_coord_y` (12:7), `quad_excl_coord_x` (6:1), `quad_excl_enable` (0)|0|
|31|`INLINE_DATA`|63:0|0|
|33|`MCAST_DESTS`|15:0|0|
|38|`PACKET_TAGS`|`flush_bit` (1), `snoop_bit` (0)|0|
|39|`DEBUG`|`debug_assert_zero_size_reg` (0); bits 43:32, 2 and 1 are read only|0|
|40|`MISC`|`path_res_disable` (18), `force_dim_routing` (17), `dis_linked_per_trans` (12), `byte_enable_trans` (11), `atomic_trans` (10), `write_trans` (9), `src_include` (5), `multicast_mode` (4), `multicast` (3), `inline_wr` (2), `posted` (1), `linked` (0)|0x20|
|41|`PER_TR_ID_IE_0`|`irq_per_tr_id_wr_count_zero_ie` (63:32), `irq_per_tr_id_zero_ie` (31:0)|0|
|42|`PER_TR_ID_IE_1`|`irq_per_tr_id_tiles_to_process_ie` (63:32)|0|
|43|`PER_TR_ID_IE_2`|`irq_per_tr_id_wr_tiles_to_process_ie` (31:0)|0|

Its other registers from 0 to 46 hold no bits: they read as zero and a store changes nothing, except that `r` = 32 reads as `0x10000`. Its `IP` and `PER_TR_ID_IP_0` to `PER_TR_ID_IP_2` (`r` = 1 and 44 to 46) are interrupt pending bits, as in the other command buffers.

Reads and writes behave as storage, except:
* `IP` and `PER_TR_ID_IP_0` to `PER_TR_ID_IP_2` hold interrupt pending bits, which the hardware sets. While `IE` is zero, `IP` reads as zero and a store to it changes nothing; likewise `PER_TR_ID_IP_k` while `PER_TR_ID_IE_k` is zero. Otherwise what they read, and what a store to them does, are not described here.
* `DEBUG`'s read-only bits are set by the hardware; a store leaves them unchanged, and what a load returns in them is not described here.

What the registers configure is not described here, except for one rule. A transaction that asks for a response (a read, or a write or atomic that is not posted) while `RESP_VC` is below 12 is `UndefinedBehavior`. Of the NoC's sixteen virtual channels, only 12 to 15 carry responses. The target still takes such a request (a write's data lands), but its response never reaches the core, so the transaction stays outstanding, and the target's later responses of the same kind wait behind it: after such a read, no tile's read of the target completes, and after such a write or atomic, no tile's write to the target is acknowledged, until a reset. A posted write or atomic asks for no response and completes whatever `RESP_VC` is.
