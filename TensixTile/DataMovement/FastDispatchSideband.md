# Fast dispatch sideband (FDS)

This document describes Quasar.

The fast dispatch sideband (FDS) carries short dispatch signals between a Quasar Tensix tile and the chip's dispatch engines. On the Tensix tile side it is a register file that the tile's [data-movement cores](README.md) reach only through a RoCC instruction, not by address: custom-2 (opcode `0x5B`) with `funct7` 36. With `rd` given (`funct3` 6: `.insn r 0x5B, 6, 36, rd, rs1, x0`), it reads the register at the address in `rs1` into `rd`, zero-extended from 32 bits; without (`funct3` 3: `.insn r 0x5B, 3, 36, x0, rs1, rs2`), it writes the low 32 bits of `rs2` to the register at the address in `rs1`. The eight data-movement cores' FDS accesses take turns at one port.

The address is the low 32 bits of `rs1`, of which the FDS decodes bits 8 to 0: bits 31 to 9 are ignored. An address that names no register below, including one whose bits 1 and 0 are not both zero, reads as zero, and a write to it changes nothing. Every register resets to zero.

|Address|Register|Bits|
|---|---|---|
|`0x000 + 4 * i`, `i` from 0 to 2|`dispatch_to_tensix[i]`|3:0|
|`0x00C`|`tensix_to_dispatch`|3:0|
|`0x010`|`filter_count_threshold`|31:0|
|`0x014 + 4 * i`, `i` from 0 to 15|`groupID_status[i]` (read only)|2:0|
|`0x054 + 4 * i`, `i` from 0 to 15|`groupID_enable[i]`|2:0|
|`0x094 + 4 * i`, `i` from 0 to 15|`groupID_count_threshold[i]`|7:0|
|`0x0D4 + 4 * i`, `i` from 0 to 15|`groupID_count[i]`|7:0|
|`0x114`|`interrupt_enable`|15:0|
|`0x118`|`auto_dispatch_en`|0|
|`0x11C`|`auto_dispatch_cycle_count`|31:0|
|`0x120`|`auto_dispatch_outbox_address`|31:0|
|`0x124`|`auto_dispatch_fifo_full` (read only)|0|

A write stores its bits within each register's field; the other bits read as zero. Writes and reads of these registers behave as storage, except:
* `dispatch_to_tensix[i]` holds what the dispatch engines last sent, `groupID_status[i]` and `groupID_count[i]` are set by what they send, and `auto_dispatch_fifo_full` shows the auto-dispatch FIFO's state: a read of one of these returns the hardware's value, which this page does not describe.
* With `auto_dispatch_en` 0, a write to `tensix_to_dispatch` sends its value to the dispatch engines.
* With `auto_dispatch_en` 1, a write whose whole 32-bit address equals `auto_dispatch_outbox_address` goes to the auto-dispatch FIFO instead of a register, and waits while the FIFO is full.

What the stored registers configure (the group counts' enables and thresholds, the interrupts, the filter and the auto-dispatch period) is not described here.
