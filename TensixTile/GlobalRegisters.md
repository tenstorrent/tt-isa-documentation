# Global registers

This document describes Quasar.

A Quasar Tensix tile's global registers are shared by its four Tensix coprocessors and its [data-movement cores](DataMovement/README.md). The RISCV T cores and the data-movement cores reach them at the same addresses, `0x0184_0000` to `0x0184_1FFF`:

|Address range|Contents|
|---|---|
|`0x0184_0000` to `0x0184_07FF`|[Global semaphores](#global-semaphores)|
|`0x0184_1000` to `0x0184_103F`|[Error detection and correction (EDC) bus interface unit](#error-detection-and-correction-edc-bus-interface-unit)|
|`0x0184_1080` to `0x0184_10FF`|[General scratch registers](#general-scratch-registers)|

The [tile counter remapper](TileCounterRemapper.md#registers)'s registers follow, at `0x0184_2000` to `0x0184_2203`. Any other address from `0x0184_0000` to `0x0184_1FFF` is `UnsupportedFunctionality`: a load of it returns `0xDEADBEEF`, and a store to it changes nothing.

Every register here is a 32-bit word, reached by 32-bit loads and stores. A store narrower than 32 bits is `NonContractualBehavior`.

Loads of these registers pass through a router that they share with other loads, and four or more loads in flight there at the same time is `UndefinedBehavior` (see [local registers](TensixCoprocessor/LocalRegisters.md#hardware-bug-four-or-more-register-reads-in-flight)).

## Global semaphores

There are 32 global semaphores, each a 16-bit value. Semaphore `i` has sixteen words, at `0x0184_0000 + 0x40 * i + 4 * o` for `o` from 0 to 15. Every load of one of them returns the semaphore's value from before the load, zero-extended, and some loads and stores also change the value:

|`o`|Load|Store of `x`|
|---|---|---|
|0|Leaves the value unchanged|Sets the value to `x & 0xFFFF`|
|1|Get of 1|Post of `x & 0xFFFF`|
|2 to 7|Get of `o`|Changes nothing|
|8|Leaves the value unchanged|Changes nothing|
|9 to 15|Post of `o - 8`|Changes nothing|

A get of `n` subtracts `n` from the value, unless the value is less than `n`, in which case the value is unchanged. A post of `n` adds `n` to the value, unless the sum is more than `0xFFFF`, in which case the value is unchanged. Each semaphore resets to zero.

A get that leaves the value unchanged because the value is less than `n`, a post that leaves it unchanged because the sum is more than `0xFFFF`, and a post or failed get on a semaphore that no store at `o = 0` has set since reset, are reported as errors, through the coprocessors' [PICs](PIC.md#error-reports).

## Error detection and correction (EDC) bus interface unit

The EDC bus interface unit is the tile's end of the ring on which the tile's error detection logic reports errors. Its registers are:

|Address|Register|Bits|Reset|Reads and writes|
|---|---|---|---|---|
|`0x0184_1000`|`ID`|`EDC_VERSION` (31:16), `EDC_BIU_ID` (7:0)|0|Reads as zero; a store changes nothing|
|`0x0184_1004`|`STAT`|`FATAL_ERR` (18), `CRIT_ERR` (17), `COR_ERR` (16), `REQ_PKT_SENT` (8), `RSP_PKT_RCVD` (0)|-|Hardware state|
|`0x0184_1008`|`CTRL`|`INIT` (31), `RSVD` (0)|0|Storage, bits 31 and 0|
|`0x0184_100C`|`IRQ_EN`|`FATAL_ERR_IEN` (11), `CRIT_ERR_IEN` (10), `COR_ERR_IEN` (9), `REQ_PKT_SENT_IEN` (4), `RSP_PKT_RCVD_IEN` (0)|0|Storage, bits 11:9, 4 and 0|
|`0x0184_1010`|`RSP_HDR0`|`TGT_ID` (31:16), `CMD` (15:12), `PYLD_LEN` (11:8), `CMD_OPT` (7:0)|-|Hardware state|
|`0x0184_1014`|`RSP_HDR1`|`DATA1` (31:24), `DATA0` (23:16), `SRC_ID` (15:0)|-|Hardware state|
|`0x0184_1018` + 4 * `k`, `k` from 0 to 3|`RSP_DATA[k]`|31:0|-|Hardware state|
|`0x0184_1028`|`REQ_HDR0`|`TGT_ID` (31:16), `CMD` (15:12), `PYLD_LEN` (11:8), `CMD_OPT` (7:0)|0|Storage|
|`0x0184_102C`|`REQ_HDR1`|`DATA1` (31:24), `DATA0` (23:16), `SRC_ID` (15:0)|0|Storage, but see below|
|`0x0184_1030` + 4 * `k`, `k` from 0 to 3|`REQ_DATA[k]`|31:0|0|Storage, but see below|

_Storage_ means a store writes the register's bits (the others read as zero), and a load returns what was last written, or the reset value until then. _Hardware state_ means the hardware sets the register: what a load returns, and what a store does, are not described here. `CTRL.INIT` has no effect.

A store to the request word that ends the request's payload sends the request on the ring, which is not described here: `REQ_HDR1` if `REQ_HDR0.PYLD_LEN` is 0 or 1, else `REQ_DATA[(PYLD_LEN - 2) / 4]`, rounding down. A store to any other request word only writes it.

## General scratch registers

There are 32 general scratch registers, `GSR[i]` at `0x0184_1080 + 4 * i` for `i` from 0 to 31. Each is 32 bits of storage: a store writes it, and a load returns what was last written. Each resets to zero.
