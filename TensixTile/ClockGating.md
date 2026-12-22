# Clock gating

This document describes Blackhole, but for its [Quasar](#quasar) section.

Most blocks in a Tensix tile have a clock gater, which stops the block's clock while the block is idle and starts it again when the block has work to do. Each gater has an enable bit: while it is `false`, the block's clock runs all the time. Each also has a hysteresis: the number of cycles the block must have been idle before its clock stops. Apart from `Dst`'s, every enable on this page is `false` after reset, so none of these blocks has its clock stopped until software or firmware sets the enables.

The NIU and the router have their own enables, in [`NIU_CFG_0`](../BlackholeA0/NoC/MemoryMap.md#niu_cfg_0) and [`ROUTER_CFG_0`](../BlackholeA0/NoC/MemoryMap.md#router_cfg_0), and [bit 12 of `NIU_CFG_0`](../BlackholeA0/NoC/MemoryMap.md#tile-clock-disable) stops the clock of almost the whole tile regardless of whether it is idle.

## `RISCV_DEBUG_REG_CG_CTRL_EN`

**Address:** `0xFFB1_2244`

|Bit index|Clock gater enabled|
|--:|---|
|0|Tensix register blocks|
|1|Matrix Unit (FPU)|
|2|Matrix Unit tiles|
|3|Vector Unit (SFPU)|
|4|[Mover](Mover.md)|
|5|Packers|
|6|Unpacker 0|
|7|Unpacker 1|
|8|XSearch|
|9|Scalar Unit (ThCon)|
|10|RISCV T0|
|11|RISCV T1|
|12|RISCV T2|
|13|L1 return path|
|14|Tensix instruction frontend (shared by all three threads)|
|15|L1 banks|
|16|`SrcB`|
|≥17|No effect|

All 32 bits can be written and read back. The reset value is `0`.

## `RISCV_DEBUG_REG_CG_CTRL_HYST0` to `RISCV_DEBUG_REG_CG_CTRL_HYST2`

**Addresses:** `0xFFB1_2070`, `0xFFB1_2074` and `0xFFB1_207C`

Each byte holds the hysteresis, in cycles, of the gaters of one or more of the blocks above; only the low 7 bits of each byte are used. The reset value of every byte is 16.

|Register|Bits 0-7|Bits 8-15|Bits 16-23|Bits 24-31|
|---|---|---|---|---|
|`RISCV_DEBUG_REG_CG_CTRL_HYST0`|Tensix register blocks|Matrix Unit (FPU)|Mover|Packers|
|`RISCV_DEBUG_REG_CG_CTRL_HYST1`|Unpackers|XSearch|Scalar Unit (ThCon)|RISCV T0 / T1 / T2|
|`RISCV_DEBUG_REG_CG_CTRL_HYST2`|L1 return path|Tensix instruction frontend|L1 banks|`SrcB`|

### Hysteresis of the Tensix instruction frontend

The Tensix instruction frontend's gater also clocks the [Sync Unit](TensixCoprocessor/SyncUnit.md), which takes RISCV T<sub>i</sub>'s writes to [`SemaphoreAccess`](TensixCoprocessor/SyncUnit.md#riscv-access-to-semaphores). While that gater is enabled, its hysteresis must be at least 1. At 0, the frontend's clock runs only in cycles in which something kicks it, such as an instruction being pushed, however busy the RISCV T cores are, and a `SemaphoreAccess` write made while the clock is stopped completes without taking effect: the semaphore keeps its old value. So with that gater enabled at hysteresis 0, the value of a semaphore after a `SemaphoreAccess` write to it is `UnpredictableValue`. At 1 or more, a running RISCV T core keeps the clock going, so no such write is lost, including one made right after the core wakes from a park on its PCBuf (see [idle RISCV cores](#idle-riscv-cores)).

## `RISCV_DEBUG_REG_DEST_CG_CTRL`

**Address:** `0xFFB1_2240`

|First&nbsp;bit|#&nbsp;Bits|Purpose|
|--:|--:|---|
|0|8|Hysteresis of the `Dst` gaters; only the low 7 bits are used|
|8|24|Enables of the 24 clock gaters of `Dst`|

The reset value is `0xFFFF_FF01`: unlike the other gaters on this page, the `Dst` gaters are enabled from reset, with a hysteresis of 1. Writing `0` disables them.

While they are enabled, a [`MOVA2D`](TensixCoprocessor/MOVA2D.md) or [`MOVB2D`](TensixCoprocessor/MOVB2D.md) that writes the low halves of `Dst32b` rows with a 16-bit `Dst` configured can lose its writes; see those pages.

## `RISCV_TDMA_REG_CLK_GATE_EN`

Bits 0 to 6 of [`RISCV_TDMA_REG_CLK_GATE_EN`](TDMA-RISC.md) (`0xFFB1_1024`) are further enables, each ORed with an enable in `RISCV_DEBUG_REG_CG_CTRL_EN`, except for bit 6, which has none:

|Bit index|Clock gater enabled|Same as `RISCV_DEBUG_REG_CG_CTRL_EN` bit|
|--:|---|--:|
|0|Packers|5|
|1|XSearch|8|
|2|Scalar Unit (ThCon)|9|
|3|Mover|4|
|4|Unpacker 0|6|
|5|Unpacker 1|7|
|6|TDMA-RISC interface|None|

Their reset value is `0`.

## Idle RISCV cores

The clock gater of RISCV T<sub>i</sub> (enabled by bit 10 + i of `RISCV_DEBUG_REG_CG_CTRL_EN`) stops the core's clock while the core is blocked on a read of its [PCBuf](BabyRISCV/PCBufs.md) (`PC_BUF_BASE`) with that PCBuf's FIFO empty, and its instruction fetch has gone quiet. A core spinning in a loop, e.g. polling a mailbox or L1, keeps its clock running. To park RISCV T<sub>i</sub> with its clock stopped, have it load from `PC_BUF_BASE` and follow the load with at least one instruction that is not a branch or jump: a jump directly after the load keeps the instruction fetch busy, and the clock never stops. With a hysteresis of 2, the clock stops about 35 to 55 cycles after the load. RISCV B pushing a value to that PCBuf completes the load, and the core continues. While the clock is stopped, the [debug interface](BabyRISCV/DebugInterface.md#clock-gating) can't reach the core either.

A RISCV T core held in [soft reset](SoftReset.md#riscv-soft-reset) keeps its clock running, whatever the enables say, so that its reset takes effect. It also counts as busy for the Tensix instruction frontend's gater, so while any of the three is held in soft reset, that clock doesn't stop either. To have the clocks of unused RISCV T cores and of the frontend stop, release the cores from soft reset and park them as above.

RISCV NC has no clock gater: its clock runs whenever the tile's clock runs.

## Quasar

On Quasar, each Tensix coprocessor has its own clock gaters, and its RISCV T cores reach their registers at the addresses below. The registers not described here (among them the `Dst` gaters' `DEST_CG_CTRL`, at `0x0080_0114`) are left as they come out of reset.

### `CG_CTRL_EN`

**Address:** `0x0080_0118`

|Bit index|Clock gater enabled|
|--:|---|
|0|Tensix register blocks|
|1|Matrix Unit (FPU)|
|3|Packer 0|
|4|Packer 1|
|5|Unpacker 0|
|6|Unpacker 1|
|7|Unpacker 2|
|9|Scalar Unit (ThCon)|
|10 + i|RISCV T<sub>i</sub>, for i from 0 to 3|
|15|Tensix instruction frontend|
|18, 20|Matrix Unit tiles|
|19|Vector Unit (SFPU)|
|2, 8, 14, 16, 17, ≥21|No effect|

The reset value is `0`, so no clock is stopped until software or firmware sets these enables.

### `CG_CTRL_HYST0` to `CG_CTRL_HYST2`

**Addresses:** `0x0080_0048`, `0x0080_004C` and `0x0080_0054`

As on Blackhole, each byte holds the hysteresis, in cycles, of one gater; only the low 7 bits of each byte are used, and the reset value of every byte is 16.

|Register|Bits 0-7|Bits 8-15|Bits 16-23|Bits 24-31|
|---|---|---|---|---|
|`CG_CTRL_HYST0`|Tensix register blocks|Matrix Unit (FPU)|Not described here|Packers|
|`CG_CTRL_HYST1`|Unpackers|No effect|Scalar Unit (ThCon)|RISCV T0 / T1 / T2 / T3|
|`CG_CTRL_HYST2`|No effect|Tensix instruction frontend|No effect|No effect|

The Matrix Unit's gater also clocks `SrcA`'s banks. With the gaters enabled, three hysteresis values below their reset value let instructions and reads misbehave, as the next three sections describe; the reset values, 16, avoid all three.

### Data-movement clock gaters

The tile's [data-movement cores](DataMovement/README.md) and the logic around them have clock gaters of their own, set through the [cluster controller](DataMovement/ClusterController.md): each bit of `clock_gating` (`0x0300_00CC`) enables one gater, and bits 6 to 0 of `clock_gating_hyst` (`0x0300_00D0`) hold the hysteresis that they all use. `clock_gating` resets to 0, so every gater starts disabled, and `clock_gating_hyst` to 8.

|Bit index|Clock gater enabled|
|--:|---|
|0|[RoCC units](DataMovement/RoCC.md) and their command buffers|
|1|iDMA|
|2|Cluster controller|
|3|Context switch|
|4|Low-level kernel (LLK) interface|
|5|Snoop path|
|7|The iDMA's L1 client|
|8|The data-movement cores' L1 client|

With every gater enabled and the hysteresis at 8, 2 or 1, cached and uncached loads and stores, an iDMA copy, a NoC write to the core's own tile and cluster controller accesses give the same results as with the gaters disabled. A hysteresis of 0 with bit 0 set is `UndefinedBehavior`: a NoC write that a command buffer then issues can stay unsent for good ([operation 61](DataMovement/RoCC.md#command-buffer-instructions) keeps counting it), even after the gaters are disabled again. With any other single gater enabled, a hysteresis of 0 changed none of those results.

### Hardware bug: waiting for `SrcA` after an `UNPACR_NOP` gives it over

With the register blocks' gater enabled (bit 0 of `CG_CTRL_EN`) and its hysteresis below 6 (bits 0-6 of `CG_CTRL_HYST0`), an [`UNPACR_NOP`](TensixCoprocessor/UNPACR_NOP.md#quasar) that gives a `SrcA` bank to the Matrix Unit can leave a [`STALLWAIT`](TensixCoprocessor/STALLWAIT.md#quasar) waiting for that bank with condition C13 (index 17, the Matrix Unit's `SrcA` bank not yet given to it) for good, in any thread, if nothing else is running at the time. The bank is given over a few cycles after the `UNPACR_NOP` executes, and those cycles count on the register blocks' clock, which nothing then keeps running: the clock stops before the bank is given over, and the waiting `STALLWAIT` does not start it again. A Matrix Unit instruction waiting for the same bank does start it, as does any other work in flight (for example an unpack into `SrcB`), and a bank given over by an unpack rather than by `UNPACR_NOP` is not affected.

To avoid the bug, keep that hysteresis at 6 or more, or else don't follow an `UNPACR_NOP` that gives `SrcA` over with nothing but a `STALLWAIT` on that condition: issue the Matrix Unit instruction that needs the bank, which waits for it itself, or make sure other work is in flight. Otherwise whether the `STALLWAIT` ends is `UndefinedBehavior`.

### Hardware bug: an unpack right behind an `UNPACR_NOP` clear of `SrcA`

With the Matrix Unit's gater enabled (bit 1 of `CG_CTRL_EN`) and its hysteresis at 2 (bits 8-14 of `CG_CTRL_HYST0`), the first write into `SrcA` after an [`UNPACR_NOP`](TensixCoprocessor/UNPACR_NOP.md#quasar) clear of its unpacker's bank (to zero or to negative infinity) can be lost: an unpack right behind the clear loses the first 128 bytes it writes (rows 0 to 3 of a BF16 or FP16 face, rows 0 and 1 of a TF32 one, or all 8 rows of an INT8 one), and those rows keep the clear's value. The clear takes four cycles of the bank's clock, during which the bank drops writes, but the clear keeps that clock running for only two of them; at hysteresis 2 the clock stops before the clear is done, and the next write, which starts the clock again, arrives while the clear is still running. At hysteresis 3 or more the clear finishes first (4 or more leaves a cycle of margin).

No instruction order dependably avoids the bug at hysteresis 2: work that clocks the Matrix Unit between the clear and the unpack (such as an `SFPNOP`) can help in some orders and not in others, and `NOP`s and `STALLWAIT`s don't clock it. So with that gater enabled, keep its hysteresis at 3 or more; at 2, the value of the rows the unpack writes first is `UndefinedBehavior`.

### Hardware bug: reading a stopped RISCV T core's local data RAM

With the gater of RISCV T<sub>i</sub> enabled (bit 10 + i of `CG_CTRL_EN`) and the RISCV T cores' hysteresis at 2 (bits 24-30 of `CG_CTRL_HYST1`), a read of RISCV T<sub>i</sub>'s local data RAM (its window in the [memory map](BabyRISCV/README.md#memory-map)) by anything other than RISCV T<sub>i</sub> itself (another RISCV T core, the Scalar Unit, the NoC or a debugger) while RISCV T<sub>i</sub>'s clock is stopped returns its data, but the next such read never completes: its reader waits for good. The read starts RISCV T<sub>i</sub>'s clock, which runs only for the hysteresis, and at 2 it stops with the read's response still signalled; the next read's response is then lost. Writes are not affected. Whether a core's clock is stopped is a matter of timing, and an idle core's clock stops even while it spins in a loop, so at hysteresis 3 or more, or with that core's gater disabled, every read completes, and at 2 any read of another RISCV T core's local data RAM can be the one that hangs.

To avoid the bug, with the RISCV T cores' gaters enabled keep their hysteresis at 3 or more; at 2, whether a read of RISCV T<sub>i</sub>'s local data RAM by anything but RISCV T<sub>i</sub> completes is `UndefinedBehavior`.
