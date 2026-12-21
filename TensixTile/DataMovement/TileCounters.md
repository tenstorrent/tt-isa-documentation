# Tile counters

This document describes Quasar.

The tile's overlay holds a copy of [tile counters](../TensixCoprocessor/SyncUnit.md#tile-counters) 0 to 15 of each of the four Tensix coprocessors, which the tile's [data-movement cores](README.md) use. A copy's counter has the same `Posted`, `Acked` and `Capacity` as a coprocessor's, and changes by the same `UpdateTileCounter`. Every update of a copy also goes to the [tile counter remapper](../TileCounterRemapper.md), which by default applies it to the same counter of the coprocessor too, and the other way around, so the two copies of a counter agree.

## Registers

Register `r` of counter `c` of coprocessor `j`'s copy is at `0x0300_3000 + 0x400 * j + 0x40 * c + 4 * r`, for `j` from 0 to 3, `c` from 0 to 15 and `r` from 0 to 7. Address bit 5 is ignored: the same register is also at `0x20` above. The data-movement cores reach them with 32-bit loads and stores. A store to register `r` is `UpdateTileCounter(c, r, Data & 0xFFFF)`, on copy `j`: bits 31 through 16 of the data are ignored, as is the data of a reset (register 1), and a store to register 0, 5, 6 or 7 changes nothing. A load returns a 16-bit value, zero-extended:

|Register `r`|Store|Load|
|---|---|---|
|0|Nothing|0|
|1|Reset `Posted` and `Acked`|0|
|2|`Posted += Data`|`TilesAvailable(c)`|
|3|`Acked += Data`|`SpaceAvailable(c)`|
|4|`Capacity = Data`|`Capacity`|
|5|Nothing|`Posted`|
|6|Nothing|`Acked`|
|7|Nothing|The counter's error bit: 0 unless an update was `UndefinedBehavior`|

A data-movement core also reaches these registers with a [RoCC instruction](RoCC.md#instructions): custom-2 (opcode `0x5B`) with `funct7` 35 and the register's address in `rs1`. `.insn r 0x5B, 3, 35, x0, rs1, rs2` is a store of `rs2` to that address, and `.insn r 0x5B, 6, 35, rd, rs1, x0` a load from it into `rd`. With `rs1` outside `0x0300_3000` to `0x0300_3FFF`, the instruction is `UndefinedBehavior`: it can wait forever.
