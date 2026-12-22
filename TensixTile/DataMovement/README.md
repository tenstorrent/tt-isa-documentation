# Data movement

This document describes Quasar.

Beside its four Tensix coprocessors, each Quasar Tensix tile has eight data-movement cores, the tile's NoC interface (NIU) and router, and the logic around them, together called the overlay. The data-movement cores are 64-bit RISC-V cores sharing an L2 cache. Each has a [RoCC unit](RoCC.md): the custom instructions through which it drives the NoC command buffers and the [address generators](AddressGenerator.md), and reaches the [fast dispatch sideband (FDS)](FastDispatchSideband.md).

The data-movement cores see the Tensix coprocessors' [tile counters](../TensixCoprocessor/SyncUnit.md#tile-counters) through [copies in the overlay](TileCounters.md), kept in step by the [tile counter remapper](../TileCounterRemapper.md).

## Memory map

Each data-movement core sees the same memory map:

|Address range|Contents|
|---|---|
|`0x0000_0000` to `0x003F_FFFF`|L1 (4 MiB), through the [caches](#caches)|
|`0x0040_0000` to `0x007F_FFFF`|L1 again, without the [caches](#caches): an address here reaches L1 at the address less `0x0040_0000` (see [paths to L1](L1Paths.md))|
|`0x0180_0000 + 0x1_0000 * n` to `0x0180_B3FF + 0x1_0000 * n`|Tensix coprocessor `n`'s local registers, for `n` from 0 to 3: the [local registers](../TensixCoprocessor/LocalRegisters.md) its RISCV T cores reach at `0x0080_0000` to `0x0080_B3FF`|
|`0x0184_0000` to `0x0184_1FFF`|[Global registers](../GlobalRegisters.md): global semaphores, general scratch registers, the error detection and correction (EDC) bus interface unit|
|`0x0184_2000` to `0x0184_2203`|[Tile counter remapper](../TileCounterRemapper.md#registers)|
|`0x0200_0000` to `0x0201_FFFF`|The registers of the [NoC interface unit (NIU)](NIU.md), through which the cores send [NoC requests](NoCRequests.md), and its NoC address translation tables|
|`0x0300_0000` to `0x0300_0353`|[Cluster controller](ClusterController.md)|
|`0x0300_3000 + 0x400 * n` to `0x0300_33FF + 0x400 * n`|The overlay's copy of Tensix coprocessor `n`'s [tile counters](TileCounters.md) 0 to 15|
|`0x0300_4000` to `0x0300_9FFF`|The RoCC units' [register files](RoCC.md#register-files)|
|`0x0300_A000` to `0x0300_A103`|The [debug module](DebugModule.md)'s registers|
|`0x0301_0000` to `0x0301_904F`|The tile's [system management network node](SystemManagementNetwork.md)|
|`0x0302_0000` to `0x0302_0B0B`|Clock and voltage control (not described here)|
|`0x0380_0000` to `0x03BF_FFFF`|L1 again, through the overlay's [L1 window](L1Paths.md#l1-window): an address here reaches L1 at the address less `0x0380_0000`|
|Any other address from `0x0300_0000` to `0x03FF_FFFF`|A load returns `0xDEADBEEF`; a store is ignored|
|`0x0400_0000` to `0x0BFF_FFFF`|The cores' [own devices](Devices.md): bus error units, watchdogs, the L2 cache controller, the [debug module](DebugModule.md#the-cores-side)'s window for a core in debug mode, the interrupt controllers and timers|

The RISCV T cores also reach `0x0184_0000` to `0x0184_2203` and `0x0200_0000` to `0x03FF_FFFF` at the same addresses. Addresses the table does not list are not described here.

The FDS's registers are not in this map: the [FDS](FastDispatchSideband.md) is reached only by a RoCC instruction.

## Caches

Each data-movement core has a data cache of its own, and the eight cores share an L2 cache. Both are write-back. A core's loads and stores of L1 at `0x0000_0000` to `0x003F_FFFF` go through its data cache and the L2 cache, and those at `0x0040_0000` to `0x007F_FFFF` reach L1 directly. Hence, through the cached addresses:
* A store reaches L1 only when its line is written back from the caches.
* A load can return a value that the caches hold from before L1 changed, for example by a store through the uncached addresses.

Software manages the caches with these operations, each on the line holding address `a`. A line is 64 bytes, aligned.

|Operation|Effect|
|---|---|
|A 64-bit store of `a` to `0x0401_0200` (`FLUSH64`)|Writes the line back to L1 if the core's data cache or the L2 cache holds it modified, and removes it from both|
|A 64-bit store of `a` to `0x0401_0340` (`INVALIDATEFLUSHDIRTY`)|The same: a later load through the cached addresses reads the line from L1|
|`cflush.d.l1 rs1` (`0xFC00_0073` with `a` in `rs1`)|Writes the line back from the core's data cache to the L2 cache only, not to L1|
|`cdiscard.d.l1 rs1` (`0xFC20_0073` with `a` in `rs1`)|Removes the line from the core's data cache without writing it back: a modified line's stores are lost; the L2 cache keeps what it holds|

Software follows each of these with a `fence` before it relies on the effect.
