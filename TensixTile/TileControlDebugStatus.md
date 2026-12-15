# Tile control / debug / status registers

This document describes Wormhole and Blackhole.

An assortment of interesting registers exist in the address space starting at address `RISCV_DEBUG_REGS_START_ADDR` (`0xFFB12000`), which are accessible to every RISCV core and to external clients via the NoC. Amongst other things, this region of the address space includes:
* [Soft reset](SoftReset.md) (`RISCV_DEBUG_REG_SOFT_RESET_0`, and on Blackhole `RISCV_DEBUG_REG_DISABLE_RESET`, `RISCV_DEBUG_REG_TRISC_RESET_PC_OVERRIDE` et al.)
* [The debug timestamper](DebugTimestamper.md) (`RISCV_DEBUG_REG_WALL_CLOCK_L`, `RISCV_DEBUG_REG_WALL_CLOCK_H`, `RISCV_DEBUG_REG_TIMESTAMP` et al.)
* A watchdog timer (`RISCV_DEBUG_REG_WDT`, `RISCV_DEBUG_REG_WDT_CNTL`, `RISCV_DEBUG_REG_WDT_STATUS`), which counts down as [in Ethernet tiles](../WormholeB0/EthernetTile/CycleCounters.md#the-32-bit-counter); on Blackhole it is one source of [hardware IRQ 3](../BlackholeA0/TensixTile/PIC.md#hardware-irqs)
* [The RISCV GDB/Debug Interface](../WormholeB0/TensixTile/BabyRISCV/DebugInterface.md#debug-register-access) (`RISCV_DEBUG_REG_RISC_DBG_CNTL_0`, `RISCV_DEBUG_REG_RISC_DBG_CNTL_1`, `RISCV_DEBUG_REG_RISC_DBG_STATUS_0`, `RISCV_DEBUG_REG_RISC_DBG_STATUS_1`)
* [The debug daisychain](../WormholeB0/TensixTile/DebugDaisychain.md) (`RISCV_DEBUG_REG_DBG_BUS_CNTL_REG`, `RISCV_DEBUG_REG_DBG_RD_DATA`, `RISCV_DEBUG_REG_DBG_L1_MEM_REG2` et al.)
* [PCBuf and TTSync configuration](BabyRISCV/PCBufs.md#configuration-bits) (`RISCV_DEBUG_REG_TRISC_PC_BUF_OVERRIDE`)
* [Debug access to the Tensix instruction FIFOs](BabyRISCV/PushTensixInstruction.md#debug-registers) (`RISCV_DEBUG_REG_INSTRN_BUF_STATUS`, `RISCV_DEBUG_REG_INSTRN_BUF_CTRL0`, `RISCV_DEBUG_REG_INSTRN_BUF_CTRL1`)
* [Read-only debug access to Tensix backend configuration](TensixCoprocessor/BackendConfiguration.md#debug-registers) (`RISCV_DEBUG_REG_CFGREG_RD_CNTL`, `RISCV_DEBUG_REG_CFGREG_RDDATA`)
* On Blackhole, [clock gating](../BlackholeA0/TensixTile/ClockGating.md) enables and hysteresis (`RISCV_DEBUG_REG_CG_CTRL_EN`, `RISCV_DEBUG_REG_CG_CTRL_HYST0` et al., `RISCV_DEBUG_REG_DEST_CG_CTRL`)
