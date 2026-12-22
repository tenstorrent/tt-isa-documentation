# Tile control / debug / status registers

This document describes Wormhole and Blackhole, but for its [Quasar](#quasar) section.

An assortment of interesting registers exist in the address space starting at address `RISCV_DEBUG_REGS_START_ADDR` (`0xFFB12000`), which are accessible to every RISCV core and to external clients via the NoC. Amongst other things, this region of the address space includes:
* [Soft reset](SoftReset.md) (`RISCV_DEBUG_REG_SOFT_RESET_0`, and on Blackhole `RISCV_DEBUG_REG_DISABLE_RESET`, `RISCV_DEBUG_REG_TRISC_RESET_PC_OVERRIDE` et al.)
* [The debug timestamper](DebugTimestamper.md) (`RISCV_DEBUG_REG_WALL_CLOCK_L`, `RISCV_DEBUG_REG_WALL_CLOCK_H`, `RISCV_DEBUG_REG_TIMESTAMP` et al.)
* A watchdog timer (`RISCV_DEBUG_REG_WDT`, `RISCV_DEBUG_REG_WDT_CNTL`, `RISCV_DEBUG_REG_WDT_STATUS`), which counts down as [in Ethernet tiles](../WormholeB0/EthernetTile/CycleCounters.md#the-32-bit-counter); on Blackhole it is one source of [hardware IRQ 3](PIC.md#hardware-irqs)
* [The RISCV GDB/Debug Interface](BabyRISCV/DebugInterface.md#debug-register-access) (`RISCV_DEBUG_REG_RISC_DBG_CNTL_0`, `RISCV_DEBUG_REG_RISC_DBG_CNTL_1`, `RISCV_DEBUG_REG_RISC_DBG_STATUS_0`, `RISCV_DEBUG_REG_RISC_DBG_STATUS_1`)
* [The debug daisychain](DebugDaisychain.md) (`RISCV_DEBUG_REG_DBG_BUS_CNTL_REG`, `RISCV_DEBUG_REG_DBG_RD_DATA`, `RISCV_DEBUG_REG_DBG_L1_MEM_REG2` et al.)
* [PCBuf and TTSync configuration](BabyRISCV/PCBufs.md#configuration-bits) (`RISCV_DEBUG_REG_TRISC_PC_BUF_OVERRIDE`)
* [Debug access to the Tensix instruction FIFOs](BabyRISCV/PushTensixInstruction.md#debug-registers) (`RISCV_DEBUG_REG_INSTRN_BUF_STATUS`, `RISCV_DEBUG_REG_INSTRN_BUF_CTRL0`, `RISCV_DEBUG_REG_INSTRN_BUF_CTRL1`)
* [Read-only debug access to Tensix backend configuration](TensixCoprocessor/BackendConfiguration.md#debug-registers) (`RISCV_DEBUG_REG_CFGREG_RD_CNTL`, `RISCV_DEBUG_REG_CFGREG_RDDATA`)
* On Blackhole, [clock gating](ClockGating.md) enables and hysteresis (`RISCV_DEBUG_REG_CG_CTRL_EN`, `RISCV_DEBUG_REG_CG_CTRL_HYST0` et al., `RISCV_DEBUG_REG_DEST_CG_CTRL`)

## Quasar

On Quasar, each Tensix coprocessor has its own debug and control registers, among its [local registers](TensixCoprocessor/LocalRegisters.md#debug-and-control-registers): its RISCV T cores reach them at `0x0080_0000` to `0x0080_03B3`, and the data-movement cores at `0x0180_0000 + 0x1_0000 * n` onwards for coprocessor `n`. Amongst other things, they include:
* [Soft reset](SoftReset.md#quasar) (`SOFT_RESET_0`, `TRISC_RESET_PC_OVERRIDE`, `TRISC0_RESET_PC` to `TRISC3_RESET_PC`)
* [Clock gating](ClockGating.md#quasar) enables and hysteresis (`CG_CTRL_EN`, `CG_CTRL_HYST0` to `CG_CTRL_HYST2`)
* A 64-bit [wall clock](TensixCoprocessor/LocalRegisters.md#debug-and-control-registers) (`WALL_CLOCK_0`, `WALL_CLOCK_1`, `WALL_CLOCK_1_AT`)
* The [mailboxes](BabyRISCV/Mailboxes.md) between RISCV T0 to T3 (`TRISC_MAILBOX[m]`)
* The [stack limit](BabyRISCV/InstructionSet.md#quasar) shared by RISCV T0 to T3 (`DBG_TRISC_STACK_LIMIT`)
* [Instruction cache and bundle cache invalidation](BabyRISCV/PushTensixInstruction.md#quasar) (`RISCV_IC_INVALIDATE`)
* [Error reports](PIC.md#error-reports) (`ERR_MASK`, `ERR_DATA`)
* A [watchdog timer](PIC.md#watchdog-timer) (`WATCHDOG_TIMER`, `WDT_CNTL`, `WDT_STATUS`)
* Performance counters and debug features, which are not described here
