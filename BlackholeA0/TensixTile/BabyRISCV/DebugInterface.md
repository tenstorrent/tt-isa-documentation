# GDB/Debug Interface

This document is shared with the Wormhole tree; see [`DebugInterface.md` in the Wormhole tree](../../../WormholeB0/TensixTile/BabyRISCV/DebugInterface.md). The functionality is similar, but not identical, between Wormhole and Blackhole; the differences known so far are below.

## Clock gating

The debug interface can't reach RISCV T<sub>i</sub> while its [clock gater](../ClockGating.md#idle-riscv-cores) has stopped its clock: a read of one of its `DR` registers doesn't complete (`RISCV_DEBUG_REG_RISC_DBG_STATUS_0` never shows it done) for as long as the clock stays stopped, as the access doesn't wake the core. A debugger should clear bit 10 + i of `RISCV_DEBUG_REG_CG_CTRL_EN` before using the debug interface on RISCV T<sub>i</sub>, and keep it clear until it's done.

## Single-step

Due to a hardware bug (TEN-2323), it takes two single-step commands ([bit 1 of `DR(1)`](../../../WormholeB0/TensixTile/BabyRISCV/DebugInterface.md#resuming-execution)) to execute one instruction: the first leaves the core paused at the same `pc`, and the second executes the instruction and pauses at the next one. A debugger should issue the command twice per instruction it means to step.
