# Tensix Tile

The pages in this directory are shared across architectures: each one describes Wormhole,
Blackhole and Quasar together, says where they differ, and says which of them lack
the instruction or feature it describes. A page that describes only some of them says which
near its top. The [Wormhole](../WormholeB0/README.md) and [Blackhole](../BlackholeA0/README.md)
pages link here, and the instruction list is in
[the Tensix Coprocessor page](TensixCoprocessor/README.md).

## Contents

On Wormhole and Blackhole, each Tensix tile contains:
  * [1464 KiB (Wormhole) or 1536 KiB (Blackhole) of RAM called L1](L1.md)
  * [5x "Baby" RISCV cores](BabyRISCV/README.md): RV32IM on Wormhole, with [more extensions](BabyRISCV/InstructionSet.md) on Blackhole
  * 2x NoC connections ([Wormhole](../WormholeB0/NoC/README.md), [Blackhole](../BlackholeA0/NoC/README.md)) allowing the local RISCV cores to access data in other tiles, and allowing other tiles to access data from this tile
  * 1x NoC overlay ([Wormhole](../WormholeB0/NoC/Overlay/README.md), [Blackhole](../BlackholeA0/NoC/Overlay/README.md)) - a little coprocessor that can assist with NoC transactions
  * [1x Tensix coprocessor](TensixCoprocessor/README.md) - a big AI coprocessor, itself containing:
    * [2x Unpacker](TensixCoprocessor/Unpackers/README.md), for moving data from L1 into the coprocessor
    * [1x Matrix Unit (FPU)](TensixCoprocessor/MatrixUnit.md), for performing low precision matrix multiply-accumulate operations and some other matrix operations
    * [1x Vector Unit (SFPU)](TensixCoprocessor/VectorUnit.md), for performing 32-wide SIMD operations on 32-bit lanes, including FP32 multiply-accumulate operations
    * [1x Scalar Unit (ThCon)](TensixCoprocessor/ScalarUnit.md), for performing integer scalar operations and 128-bit memory operations against L1 (including atomics)
    * [Packers](TensixCoprocessor/Packers/README.md), for moving data from the coprocessor back to L1: four on Wormhole, and on Blackhole one packer with four `Dst` read interfaces
  * A variety of little utility devices, mainly for the benefit of the RISCV cores: [the mover](Mover.md), [mailboxes](BabyRISCV/Mailboxes.md), [TDMA-RISC](TDMA-RISC.md), [the debug timestamper](DebugTimestamper.md), and the [PIC](PIC.md).

On Quasar, each Tensix tile contains L1, [data-movement cores](DataMovement/README.md) with the tile's NoC interface and overlay, and four Tensix coprocessors, each with:
  * [4x "Baby" RISCV cores](BabyRISCV/README.md#quasar), RISCV T0 through T3, each pushing instructions to its own thread of the coprocessor
  * [1x Tensix coprocessor](TensixCoprocessor/README.md), itself containing:
    * [3x Unpacker](TensixCoprocessor/Unpackers/README.md#quasar)
    * [1x Matrix Unit (FPU)](TensixCoprocessor/MatrixUnit.md)
    * [1x Vector Unit (SFPU)](TensixCoprocessor/VectorUnit.md)
    * [1x Scalar Unit (ThCon)](TensixCoprocessor/ScalarUnit.md)
    * [2x Packer](TensixCoprocessor/Packers/README.md#quasar)

Quasar does not have a mover. A Quasar tile's parts connect as follows:

![](../Diagrams/Out/TensixTile_Quasar.svg)

Each coprocessor's debug and control registers, PIC, local data RAMs and L1 client registers are its [local registers](TensixCoprocessor/LocalRegisters.md). The coprocessors and the data-movement cores share the tile's [global registers](GlobalRegisters.md), among them the global semaphores. The data-movement cores see each coprocessor's [tile counters](TensixCoprocessor/SyncUnit.md#tile-counters) through the overlay, by way of the [tile counter remapper](TileCounterRemapper.md). What is inside each Tensix coprocessor is shown in [the Tensix Coprocessor page's block diagrams](TensixCoprocessor/README.md#block-diagrams). On Wormhole and Blackhole, a tile has a single Tensix coprocessor, and those diagrams show it together with the tile's L1 and NoC data paths.

It is expected that the programmer will provide code for the RISCV cores to execute. High performance will be achieved by having that code oversee the operation of the NoC and the Tensix coprocessor. One very natural division of labour is to have two RISCV cores oversee the NoC and three RISCV cores oversee the Tensix coprocessor. The RISCV cores are not intended to achieve high performance on their own; they are intended to oversee the other components that _actually_ drive performance.

> [!TIP]
> Compared to Wormhole, some of the major upgrades to Tensix tiles in Blackhole are: higher clock speed, more L1 bandwidth, enhanced RISCV instruction set, and a few new Vector Unit (SFPU) instructions.
