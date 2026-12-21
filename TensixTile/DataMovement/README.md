# Data movement

This document describes Quasar.

Beside its four Tensix coprocessors, each Quasar Tensix tile has eight data-movement cores, the tile's NoC interface (NIU) and router, and the logic around them, together called the overlay. The data-movement cores are 64-bit RISC-V cores sharing an L2 cache. Each has a [RoCC unit](RoCC.md): the custom instructions through which it drives the NoC command buffers and the [address generators](AddressGenerator.md), and reaches the [fast dispatch sideband (FDS)](FastDispatchSideband.md).

The data-movement cores see the Tensix coprocessors' [tile counters](../TensixCoprocessor/SyncUnit.md#tile-counters) through [copies in the overlay](TileCounters.md), kept in step by the [tile counter remapper](../TileCounterRemapper.md).

## Memory map

Each data-movement core sees the same memory map:

|Address range|Contents|
|---|---|
|`0x0000_0000` to `0x003F_FFFF`|L1 (4 MiB)|
|`0x0040_0000` to `0x007F_FFFF`|L1 again (not otherwise described here)|
|`0x0180_0000 + 0x1_0000 * n` to `0x0180_B3FF + 0x1_0000 * n`|Tensix coprocessor `n`'s local registers, for `n` from 0 to 3: the [local registers](../TensixCoprocessor/LocalRegisters.md) its RISCV T cores reach at `0x0080_0000` to `0x0080_B3FF`|
|`0x0184_0000` to `0x0184_1FFF`|[Global registers](../GlobalRegisters.md): global semaphores, general scratch registers, the error detection and correction (EDC) bus interface unit|
|`0x0184_2000` to `0x0184_2203`|[Tile counter remapper](../TileCounterRemapper.md#registers)|
|`0x0200_0000` to `0x0201_FFFF`|The registers of the [NoC interface unit (NIU)](NIU.md) and its NoC address translation tables|
|`0x0300_0000` to `0x0300_0353`|[Cluster controller](ClusterController.md)|
|`0x0300_3000 + 0x400 * n` to `0x0300_33FF + 0x400 * n`|The overlay's copy of Tensix coprocessor `n`'s [tile counters](TileCounters.md) 0 to 15|
|`0x0300_4000` to `0x0300_9FFF`|The RoCC units' [register files](RoCC.md#register-files)|
|`0x0300_A000` to `0x0300_A103`|The debug module's registers (not described here)|
|`0x0301_0000` to `0x0301_904F`|The tile's system management network node (not described here)|
|`0x0302_0000` to `0x0302_0B0B`|Clock and voltage control (not described here)|
|`0x0380_0000` to `0x03BF_FFFF`|Not described here|
|Any other address from `0x0300_0000` to `0x03FF_FFFF`|A load returns `0xDEADBEEF`; a store is ignored|
|`0x0400_0000` to `0x0BFF_FFFF`|The cores' own devices: interrupt controllers, timers, watchdogs, the L2 cache controller (not described here)|

The RISCV T cores also reach `0x0184_0000` to `0x0184_2203` and `0x0200_0000` to `0x03FF_FFFF` at the same addresses. Addresses the table does not list are not described here.

The FDS's registers are not in this map: the [FDS](FastDispatchSideband.md) is reached only by a RoCC instruction.
