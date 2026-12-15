# GDB/Debug Interface

This document is shared with the Wormhole tree; see [`DebugInterface.md` in the Wormhole tree](../../../WormholeB0/TensixTile/BabyRISCV/DebugInterface.md). The functionality is similar, but not identical, between Wormhole and Blackhole; the differences known so far are below.

## Clock gating

The debug interface can't reach RISCV T<sub>i</sub> while its [clock gater](../ClockGating.md#idle-riscv-cores) has stopped its clock: a read of one of its `DR` registers doesn't complete (`RISCV_DEBUG_REG_RISC_DBG_STATUS_0` never shows it done) for as long as the clock stays stopped, as the access doesn't wake the core. A debugger should clear bit 10 + i of `RISCV_DEBUG_REG_CG_CTRL_EN` before using the debug interface on RISCV T<sub>i</sub>, and keep it clear until it's done.

## Commands

Bits 0 to 15 of [`DR(1)`](../../../WormholeB0/TensixTile/BabyRISCV/DebugInterface.md#command-and-control-bitmask) are commands, and a write should set at most one of them. Bits 0 to 7 are as on Wormhole; bit 8 is [different](#flush), and bits 9 to 15 are new:

|Bit&nbsp;index|Command|
|--:|---|
|8|[Flush](#flush)|
|9|CSR read: the CSR numbered `DR(2)` bits 0 to 11 is copied to `DR(4)`|
|10|CSR write: `DR(3)` is written to the CSR numbered `DR(2)` bits 0 to 11, as `csrrw` would write it (a read-only or unimplemented CSR ignores it)|
|11|FP register read: `f` register `DR(2)` bits 0 to 4 is copied to `DR(4)`|
|12|FP register write: `DR(3)` is written to `f` register `DR(2)` bits 0 to 4|
|13,&nbsp;14|Vector register read and write (RISCV T2)|
|15|Read of the core's internal debug bus; the value is implementation-specific|

Like bits 3 to 7, these take effect only while the core is paused; written while it runs, they are ignored. `DR(4)` holds a read's result until the core runs again: while it runs or single-steps, the data of its loads is written to `DR(4)`, so `DR(4)` should be read right after the read command.

## Reading `pc`

A `pc` read reports the address of the last instruction that left the Load/Store Unit, not of the next one: after a pause due to an `ebreak` or a breakpoint, `pc` is the address of the `ebreak` or of the breakpoint's instruction, and after a [trigger pause](../../../WormholeB0/TensixTile/BabyRISCV/DebugInterface.md#trigger-pause), of whichever instruction retired last. The next instruction is at `pc + 4` unless that instruction is a branch or jump. Bit 5 of `DR(2)` is what selects `pc` (`DR(2) = 32`); with it clear, bits 0 to 4 select the GPR.

A GPR write never changes `pc`: `DR(2) = 32` writes `x0`, which is discarded. To continue elsewhere, use a [flush](#flush).

## Flush

Bit 8 of `DR(1)` (writing `pc` on Wormhole) aborts all in-flight instructions and restarts instruction fetch at the address in `DR(3)`, which must be a multiple of 4. It works with or without slow execution mode, and needs no other bit. The core stays paused: no instruction retires until a single-step or resumption.

A flush also resets every CSR to its reset value, as it resets the part of the core that holds them; GPRs, FP registers and memory keep their values, and `pc` reads still report the last retired instruction until the next one retires. A debugger that resumes after a flush should write back, after the flush, any CSR it needs to keep (for example `cfg0`).

A flush doesn't clear the [instruction cache](../../../TensixTile/BabyRISCV/InstructionCache.md). To execute instruction words written to memory (for example an `ebreak` written as a software breakpoint), invalidate the instruction cache first (write the core's bit to [`RISCV_IC_INVALIDATE_InvalidateAll`](../../../TensixTile/TensixCoprocessor/BackendConfiguration.md)), then flush.

## Changing state before resuming

Instructions already in the pipeline at a pause might have read their GPR, FP and CSR operands and their memory data, so writes made while paused are not reliably seen by the next few instructions. After a flush, no instruction executes until the core is single-stepped or resumed, so writes made between a flush and the resumption are seen by every instruction. A debugger that changes registers or memory and resumes should:
1. Read `pc`, and make any memory reads.
2. Flush to the next instruction's address (`pc + 4`, or the target of a branch or jump at `pc`).
3. Make the GPR, FP register, CSR and memory writes, and write back the CSRs the flush reset.
4. Resume.

A CSR write made without a flush can also act as a set or clear of bits instead of a write: an in-flight `csrrs` or `csrrc` in the execute stage turns it into one.

Reads have a similar caveat: a CSR instruction writes its CSR as it executes, before it retires, so a CSR read while paused can already show the write of the next instruction or the one after it (in slow execution mode). After a flush, CSR reads show the reset values and the debugger's own writes.

## Breakpoints, memory watchpoints and `ebreak`

As on Wormhole, a breakpoint or `ebreak` pauses the core after its instruction retires. On Blackhole:
* Only `ebreak` (any `rd` and `rs1`) pauses the core; `ecall` doesn't.
* A memory watchpoint compares the access's own address with `DR(10 + i)`, whatever its width or alignment: a watchpoint on `0x40` sees neither `lw` from `0x41` nor `sb` to `0x41`, while one on `0x41` sees both. An atomic instruction is both a read and a write.
* In slow execution mode, a load or atomic instruction that hits a memory watchpoint pauses the core before it retires (`pc` reads the instruction before it, though the load has already read memory), and a store that hits one pauses the core once it leaves the store queue, after it retires: a few more instructions that access no memory can retire first (and an `ebreak` right after the store pauses the core itself).
* An `ebreak` that is also a breakpoint's instruction sets only bit 3 of `DR(0)`.
* An instruction retired by a single-step never pauses the core and sets none of bits 1, 2 and 8 to 15 of `DR(0)`; bit 3 is set if it was an `ebreak`. After a single-step that retired nothing, or a [trigger pause](../../../WormholeB0/TensixTile/BabyRISCV/DebugInterface.md#trigger-pause), bit 3 can be set without an `ebreak` having retired (for example when the next instruction is one).

## Reading and writing memory

A memory read returns the aligned 32-bit word containing the address in `DR(2)`. Due to a hardware bug, the read's response is also written into the Load/Store Unit's retire-order queue, into whichever entry the memory stage's current request names, and marks that entry as complete: an instruction in flight can then retire with the read's data as its result, or an empty entry can retire as if it were an instruction at address 0. Resuming or single-stepping after a memory read, with no flush between them, is therefore `UndefinedBehavior`: the core can lose instructions or continue from the wrong place. A flush after the memory read empties the queue again, so a debugger should always [flush](#flush) after its memory reads and before resuming or single-stepping. A memory write stores `DR(3)` as `sw` would at the address in `DR(2)`: if that address isn't a multiple of 4, the bytes from it to the end of its 16-byte L1 line (4-byte word in the local data RAM) are written, the byte at address `a` getting byte `a % 4` of `DR(3)`, and the rest of the word is not written.

## Single-step

Each single-step command ([bit 1 of `DR(1)`](../../../WormholeB0/TensixTile/BabyRISCV/DebugInterface.md#resuming-execution)) lets at most one instruction retire. In slow execution mode, due to a hardware bug (TEN-2323), it usually takes two single-step commands to execute one instruction: the first leaves the core paused at the same `pc`, and the second executes the instruction and pauses at the next one. Out of slow execution mode, each single-step after the first following a flush retires one instruction. A debugger should read `pc` after each single-step to see whether an instruction retired. A single-step that retires nothing can still send out the next instruction's memory access: if the next instruction is a store, its write can reach memory before the store retires, and if it is a load, it can read memory then, and its read watchpoint, if any, never hits.
