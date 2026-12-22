# Data-movement cores' devices

This document describes Quasar.

Besides the tile's registers, the [data-movement cores](README.md) reach devices of their own at `0x0400_0000` to `0x0BFF_FFFF`, which the RISCV T cores do not reach:

|Address range|Device|
|---|---|
|`0x0400_0000 + 0x1000 * n` to `0x0400_0FFF + 0x1000 * n`|[Bus error unit](#bus-error-units) of core `n`, for `n` from 0 to 7|
|`0x0400_8000 + 0x1000 * n` to `0x0400_8FFF + 0x1000 * n`|[Watchdog](#watchdogs) `n`, for `n` from 0 to 7|
|`0x0401_0000` to `0x0401_0FFF`|[L2 cache controller](#l2-cache-controller)|
|`0x0401_1000` to `0x0401_1FFF`|The [debug module](DebugModule.md#the-cores-side)'s window for a core in debug mode|
|`0x0402_0000` to `0x0402_FFFF`|[Core-local interruptor (CLINT)](#core-local-interruptor-clint)|
|`0x0800_0000` to `0x0BFF_FFFF`|[Platform-level interrupt controller (PLIC)](#platform-level-interrupt-controller-plic)|

An access to any other address from `0x0401_2000` to `0x07FF_FFFF` is `UnsupportedFunctionality`.

The devices' registers are 64 bits wide: each 32-bit word is the low half (address bit 2 clear) or the high half of one, and a store writes only the bytes it stores. Within a device's range, a word that the tables below do not list reads as zero, and a store to it changes nothing, which software should not rely on (`NonContractualBehavior`).

## Bus error units

Bus error unit `n` is core `n`'s. Accessing it while core `n` is held in reset is `UndefinedBehavior`. Its registers, at their offsets from the unit's base address:

|Offset|Register|Bits|Reset|
|---|---|---|---|
|`0x00`|`cause`|2:0|0|
|`0x08`|`value`|51:0 (bits 51:32 at `0x0C`)|Not reset|
|`0x10`|`enable`|7, 6, 5, 2, 1|`0xE6`|
|`0x18`|`plic_interrupt`|7, 6, 5, 2, 1|0|
|`0x20`|`accrued`|7, 6, 5, 2, 1|0|
|`0x28`|`local_interrupt`|7, 6, 5, 2, 1|0|

A load of `enable`, `plic_interrupt` or `local_interrupt` returns what was last stored. What the core's caches report in `cause`, `value` and `accrued`, and the interrupts that the unit raises, are not described here.

## Watchdogs

Each watchdog has these registers, at their offsets from its base address:

|Offset|Register|Contents|Reset|
|---|---|---|---|
|`0x00`|`CTRL`|`wdogscale` (3:0), `wdogrsten` (8), `wdogzerocmp` (9), `wdogenalways` (12), `wdogcoreawake` (13), `wdogip0` (28)|0|
|`0x08`|`COUNT`|`wdogcount` (30:0)|0|
|`0x10`|`SCALED_COUNT`|Bits 15:0 of `wdogcount >> wdogscale` (read only)|0|
|`0x18`|`FEED`|Reads as zero|0|
|`0x1C`|`KEY`|1 while the watchdog is unlocked, else 0 (read only)|0|
|`0x20`|`CMP`|`wdogcmp0` (15:0)|`0x1000`|

A store of `0x0051_F15E` to `KEY` unlocks the watchdog, and any other store to `KEY` locks it. A store to `CTRL`, `COUNT` (either half), `SCALED_COUNT`, `FEED` or `CMP` also locks it, after taking effect if the watchdog was unlocked: the store writes `CTRL`, `COUNT` or `CMP`, and a store of `0x0D09_F00D` to `FEED` sets `COUNT` to zero. While the watchdog is locked, those stores change nothing else. A store to any other word of the watchdog leaves it unlocked. So every change takes a store to `KEY` first.

The count advances while `wdogenalways` is set, or while `wdogcoreawake` is set and core `n` is out of reset; its rate is not described here. The watchdog fires while `SCALED_COUNT >= CMP`, including at once after a store that makes it so: `wdogip0` is set, and a store to `CTRL` clears it once the watchdog no longer fires. `wdogip0` is source `65 + n` of the [PLIC](#sources). What `wdogzerocmp` and `wdogrsten` do when the watchdog fires is not described here.

## L2 cache controller

The L2 cache controller's registers, at their offsets from `0x0401_0000`:

|Offset|Register|Contents|
|---|---|---|
|`0x000`|`Configuration`|Reads `0x0606_0804`: 4 banks of 2<sup>6</sup> sets, 8 ways, 64-byte lines|
|`0x200`|`FLUSH64`|See [caches](README.md#caches); reads as zero|
|`0x280`|`INVALIDATE64`|Reads as zero|
|`0x340`|`INVALIDATEFLUSHDIRTY`|See [caches](README.md#caches); reads as zero|
|`0x240`, `0x2C0`|`FLUSH32`, `INVALIDATE32`|Not described here; read as zero|
|`0x300`|`FullInvalidate`|An 8-bit count, reset 0|

`FLUSH64`, `INVALIDATE64` and `INVALIDATEFLUSHDIRTY` act only on a 64-bit store: a 32-bit store to either half changes nothing (`NonContractualBehavior`). What a 64-bit store to `INVALIDATE64` does is not described here. A store to `Configuration` changes nothing. A store to `FullInvalidate` XORs bits 7:0 of the stored value into the count, and a load returns the count. What happens when the count becomes `0xFF` is not described here.

## Core-local interruptor (CLINT)

The CLINT's registers:

|Address|Register|Contents|Reset|
|---|---|---|---|
|`0x0402_0000 + 4 * h`|`msip` of core `h` (0 to 7)|Bit 0: core `h`'s machine software interrupt|0|
|`0x0402_4000 + 8 * h`|`mtimecmp` of core `h`|64 bits: core `h`'s timer interrupt compare value|Not reset|
|`0x0402_BFF8`|`mtime`|64 bits: a count of the real-time clock's ticks|-|

A load of `mtimecmp` before it is stored returns an `UnpredictableValue`. The rate of `mtime`, and what a store to it does, are not described here.

## Platform-level interrupt controller (PLIC)

The PLIC takes 80 interrupt sources, numbered 1 to 80, and has 8 contexts: context `c` is core `c`'s machine mode. Its registers:

|Address|Register|Contents|
|---|---|---|
|`0x0800_0000 + 4 * s`|Priority of source `s` (1 to 80)|Bits 2:0|
|`0x0800_1000 + 4 * j`|Pending, word `j` (0 to 2)|Bit `i` is source `32 * j + i` (read only)|
|`0x0800_2000 + 0x80 * c + 4 * j`|Enables of context `c`, word `j` (0 to 2)|Bit `i` enables source `32 * j + i` in context `c`|
|`0x0820_0000 + 0x1000 * c`|Threshold of context `c`|Bits 2:0|
|`0x0820_0004 + 0x1000 * c`|Claim and complete of context `c`|A source number|

The priorities, enables and thresholds are not reset: a load of one before it is stored returns an `UnpredictableValue`. In the enables, bit 0 of word 0 and bits 31:17 of word 2 (no source) read as zero. A store to the pending words changes nothing.

A source that turns on becomes pending, whether or not any context enables it, and stays pending after it turns off. A load of context `c`'s claim word returns the pending source, enabled in context `c`, with the highest priority (the lowest number among equal priorities), and clears its pending bit, or returns 0 if no such source is pending. The threshold does not stop a claim: a source whose priority equals the threshold is claimed too. The source then stays claimed until a store of its number to the claim word of a context that enables it completes it: while it is claimed, it does not become pending again, so a source that turns on and off during that time is lost. Once it is completed, a source that is still on becomes pending again at once. A store of the number of a source that the context does not enable, or of a number outside 1 to 80, changes nothing. How the PLIC interrupts the core, and the effect of the threshold on that, are not described here.

### Sources

|Source|Raised by|
|--:|---|
|16 to 31|[FDS](FastDispatchSideband.md) groups 0 to 15|
|33|The [accessible region check](L1Paths.md#accessible-region)|
|65 to 72|Watchdogs 0 to 7 (`wdogip0`)|
|73 to 80|Bus error units 0 to 7|
|34 to 56|Never pending|
|Others|Not described here|
