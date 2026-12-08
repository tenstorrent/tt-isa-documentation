# GDB/Debug Interface

This document is shared with the Wormhole tree; see [`DebugInterface.md` in the Wormhole tree](../../../WormholeB0/TensixTile/BabyRISCV/DebugInterface.md). The functionality is similar, but not identical, between Wormhole and Blackhole; the differences known so far are below.

## Clock gating

The debug interface can't reach RISCV T<sub>i</sub> while its [clock gater](../ClockGating.md#idle-riscv-cores) has stopped its clock: a read of one of its `DR` registers doesn't complete (`RISCV_DEBUG_REG_RISC_DBG_STATUS_0` never shows it done) for as long as the clock stays stopped, as the access doesn't wake the core. A debugger should clear bit 10 + i of `RISCV_DEBUG_REG_CG_CTRL_EN` before using the debug interface on RISCV T<sub>i</sub>, and keep it clear until it's done.
