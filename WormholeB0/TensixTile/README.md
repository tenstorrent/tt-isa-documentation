# Tensix Tile

Each Tensix tile contains:
  * [1464 KiB of RAM called L1](../../TensixTile/L1.md)
  * [5x "Baby" RISCV (RV32IM) cores](../../TensixTile/BabyRISCV/README.md)
  * [2x NoC connections](../NoC/README.md) allowing the local RISCV cores to access data in other tiles, and allowing other tiles to access data from this tile
  * [1x NoC overlay](../NoC/Overlay/README.md) - a little coprocessor that can assist with NoC transactions
  * [1x Tensix coprocessor](../../TensixTile/TensixCoprocessor/README.md) - a big AI coprocessor, itself containing:
    * [2x Unpacker](../../TensixTile/TensixCoprocessor/Unpackers/README.md), for moving data from L1 into the coprocessor
    * [1x Matrix Unit (FPU)](../../TensixTile/TensixCoprocessor/MatrixUnit.md), for performing low precision matrix multiply-accumulate operations and some other matrix operations
    * [1x Vector Unit (SFPU)](../../TensixTile/TensixCoprocessor/VectorUnit.md), for performing 32-wide SIMD operations on 32-bit lanes, including FP32 multiply-accumulate operations
    * [1x Scalar Unit (ThCon)](../../TensixTile/TensixCoprocessor/ScalarUnit.md), for performing integer scalar operations and 128-bit memory operations against L1 (including atomics)
    * [4x Packer](../../TensixTile/TensixCoprocessor/Packers/README.md), for moving data from the coprocessor back to L1
  * A variety of little utility devices, mainly for the benefit of the RISCV cores: [the mover](../../TensixTile/Mover.md), [mailboxes](../../TensixTile/BabyRISCV/Mailboxes.md), [TDMA-RISC](../../TensixTile/TDMA-RISC.md), [the debug timestamper](../../TensixTile/DebugTimestamper.md), and the [PIC](../../TensixTile/PIC.md).

It is expected that the programmer will provide code for the RISCV cores to execute. High performance will be achieved by having that code oversee the operation of the NoC and the Tensix coprocessor. One very natural division of labour is to have two RISCV cores oversee the NoC and three RISCV cores oversee the Tensix coprocessor. The RISCV cores are not intended to achieve high performance on their own; they are intended to oversee the other components that _actually_ drive performance.
