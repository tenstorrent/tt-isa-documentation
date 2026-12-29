# Push Tensix Instruction

This document describes Wormhole and Blackhole, but for its [Quasar](#quasar) section.

The baby RISCV cores can push Tensix instructions to the [Tensix coprocessor](../TensixCoprocessor/README.md) (and indeed this is the _only_ way of getting instructions to the coprocessor; the coprocessor does not fetch instructions by itself). The coprocessor contains three separate threads of execution, with one instruction stream per thread. RISCV T0 can push instructions to Tensix thread T0, RISCV T1 can push instructions to Tensix thread T1, RISCV T2 can push instructions to Tensix thread T2, RISCV B can push instructions to any Tensix thread, and RISCV NC cannot push instructions.

Tensix instructions are 32 bits wide, and instructions are pushed by performing a RISCV `sw` instruction, where the 32-bit value being "stored" is the instruction to push. The combination of store address and executing RISCV determines where the instruction is pushed to:
<table><thead><tr><th>Store Address</th><th>RISCV B</th><th>RISCV T0</th><th>RISCV T1</th><th>RISCV T2</th></tr></thead>
<tr><td><code>INSTRN_BUF_BASE</code><br/><code>0xFFE4_0000</code></td><td>Push to Tensix T0</td><td>Push to Tensix T0</td><td>Push to Tensix T1</td><td>Push to Tensix T2</td></tr>
<tr><td><code>INSTRN1_BUF_BASE</code><br/><code>0xFFE5_0000</code></td><td>Push to Tensix T1</td><td colspan="3">Do not use; attempting to store here will hang the RISCV</td></tr>
<tr><td><code>INSTRN2_BUF_BASE</code><br/><code>0xFFE6_0000</code></td><td>Push to Tensix T2</td><td colspan="3">Do not use; attempting to store here will hang the RISCV</td></tr></table>

These addresses are for stores only: a load from any of them is never answered, so the RISCV hangs. This is `UndefinedBehavior`.

Instructions are pushed into FIFOs (fixed-capacity queues) within the Tensix coprocessor's frontend, from which the coprocessor will pop as instructions progress through the coprocessor. Attempting to push into a full FIFO will cause hardware to automatically stall the RISCV until FIFO space becomes available. The various RISCVs push to different FIFOs within the Tensix coprocessor's frontend, as shown in the frontend-focused diagram:

![](../../Diagrams/Out/TensixFrontend.svg)

On Blackhole:

![](../../Diagrams/Out/TensixFrontend_BH.svg)

On Blackhole, the very first FIFO has a capacity of 32 instructions, but this capacity can only be hit by starting with 28 instructions and pushing four instructions in a single cycle via `.ttinsn` fusion. Once the FIFO contains more than 28 instructions, it needs to drop back down to 28 instructions before it'll accept any more. Furthermore, due to restrictions imposed by Auto TTSync's tracking machinery, the capacity of the downstream FIFOs is only additive to the first FIFO when MOP expansion or replay expansion happens. These restrictions are in effect even when Auto TTSync is turned off.

## Quasar

On Quasar, RISCV T<sub>i</sub> (i from 0 to 3) pushes instructions to Tensix thread T<sub>i</sub> only, by storing to the 4 KiB window `0x0080F000` through `0x0080FFFF` with bit 10 of the address clear: `0x0080F000` through `0x0080F3FF`, or `0x0080F800` through `0x0080FBFF`. An `sw` there pushes one instruction, whichever word it addresses, except a [`RESOURCEDECL`](../TensixCoprocessor/RESOURCEDECL.md), which acts only through an address with bits 3:2 clear. A store with bit 10 set pushes nothing: it reaches the [replay buffer and mutexes](../TensixCoprocessor/REPLAY.md#riscv-access-on-quasar), bit 11 ignored. `sb` and `sh` stores to the push ranges are `NonContractualBehavior`: on current hardware, one that writes the lowest byte of a 32-bit word pushes one instruction, the byte or halfword stored repeated to fill 32 bits, and one that doesn't pushes nothing. A load from any part of the window reads the replay buffer and mutexes, as if bit 10 of its address were set and bit 11 clear. [`.ttinsn`](InstructionSet.md#quasar) pushes to the core's own thread in the same way.

Each thread's instructions then pass through, in order:

![](../../Diagrams/Out/TensixFrontend_Quasar.svg)


|Buffer|Capacity|Between|
|---|---|---|
|MOP buffer|32 instructions|The store and the [MOP Expander](../TensixCoprocessor/MOPExpander.md), both within RISCV T<sub>i</sub>|
|Instruction FIFO|8 instructions|The MOP Expander and the [Replay Expander](../TensixCoprocessor/REPLAY.md)|
|Instruction buffer|2 instructions|The Replay Expander and the [Wait Gate](../TensixCoprocessor/WaitGate.md)|

What limits pushes is not the buffers' sizes but RISCV T<sub>i</sub>'s tracking of the instructions it pushes, the tracking that [`REPLAY`](../TensixCoprocessor/REPLAY.md#instruction-scheduling) and [`RESOURCEDECL`](../TensixCoprocessor/RESOURCEDECL.md) describe: it has room for 30. Each tracked instruction takes a place when it is pushed, and once 30 places are taken (for example by one instruction held at the Wait Gate and 29 behind it), the next push of an instruction that takes a place waits, and RISCV T<sub>i</sub> with it, until a place is given back; instructions that take no place are still pushed meanwhile:

|Pushed|Place given back|
|---|---|
|Any instruction not listed below|When it leaves the instruction buffer: as it passes the Wait Gate, or for `PUSH_TILES` and `POP_TILES`, as it enters its [queue](../TensixCoprocessor/SyncUnit.md#tile-counters)|
|`MOP`, or `REPLAY` with `Load` clear|When the last instruction it expands to leaves the instruction buffer; the instructions it expands to take no place|
|`REPLAY` with `Load` set and `Exec` clear, and the next `Count` instructions pushed after it|Take no place|
|`REPLAY` with `Load` set and `Exec` set|Never (a hardware bug); the instructions it loads take a place each, as any other|
|`MOP_CFG`, `RESOURCEDECL`|Take no place|

A push also waits while the MOP buffer holds 29 or more instructions, which can happen only when some of them take no place. A push is complete once its instruction is in the MOP buffer.

RISCV T0 through T3 also fuse [`.ttinsn`](#ttinsn-instruction-set-extension) instructions, as Blackhole's RISCV T0 / T1 / T2 do. Each core's bundle cache (16 entries on RISCV T0 and T2, 32 on RISCV T1 and T3) records a `.ttinsn` together with the up to three `.ttinsn` instructions at the addresses right after it, under the first one's address, and a later fetch of that address pushes all of them. `DisTriscCache` ([`cfg0`](CSRs.md) bit 18) turns this off. An entry keeps its instructions when the code at its addresses changes: `fence.i` does not clear the bundle cache, while a reset, setting `DisTriscCache`, or writing 1 to the core's bit of the debug register `RISCV_IC_INVALIDATE` (bit 3 - i for RISCV T<sub>i</sub>, so bit 0 is RISCV T3's; it also clears the core's instruction cache) does. Due to a hardware bug, when the bundle cache is busy it can also record an entry holding a `.ttinsn` from further along the code in place of the one that follows, and then every fetch of that address pushes the wrong Tensix instruction. Which fetches do this depends on timing software cannot control, so on Quasar software should set `DisTriscCache` before its first `.ttinsn` and leave it set.

## `.ttinsn` instruction set extension

As pushing Tensix instructions is extremely common, the Tenstorrent RISCV assembler permits the syntax `.ttinsn IMM32` as a shorthand for storing the compile-time constant 32-bit value `IMM32` to address `INSTRN_BUF_BASE`. This syntax is only permitted when `IMM32` is less than `0xC0000000u`, but this is always true for valid Tensix instructions. The baby RISCV cores then implement a custom RISCV extension allowing `.ttinsn IMM32` to be encoded as a single 32-bit RISCV instruction, with the semantics of `.ttinsn IMM32` being _exactly_ identical to an `sw` instruction storing the value `IMM32` to address `INSTRN_BUF_BASE`. On Blackhole, furthermore, sequences of up to four adjacent `.ttinsn` instructions can be fused together by the RISCV T0 / T1 / T2 instruction caches and executed in a single cycle (this allows four Tensix instructions to be queued up per thread per cycle, but the maximum dequeue rate is only one instruction per thread per cycle).

The encoding of `.ttinsn IMM32` is `IMM32` rotated left by two bits, so thanks to the `0xC0000000u` constraint its low two bits are `0b00`, `0b01` or `0b10`, never `0b11`. This lands in encoding space that many _other_ RISCV designs use for the RISCV "C"(ompressed) instruction set extension, but the baby RISCV cores do not implement the "C"(ompressed) instruction set extension; they instead treat every instruction whose low two bits are not `0b11` as a 32-bit `.ttinsn` instruction, which stores the value `TtInsnValue(Insn)` to `INSTRN_BUF_BASE` (`0xFFE40000`):

```c
uint32_t TtInsnEncoding(uint32_t Imm32) { // Requires Imm32 < 0xC0000000u
  return (Imm32 << 2) | (Imm32 >> 30);
}

uint32_t TtInsnValue(uint32_t Insn) { // For any Insn with (Insn & 3) != 3
  return (Insn >> 2) | (Insn << 30);
}
```

For the purposes of [RISCV memory ordering](MemoryOrdering.md), a `.ttinsn` instruction is _exactly_ identical to an `sw` instruction. On Blackhole, if fusion is performed, a fused sequence of up to four `.ttinsn` instructions still behaves like a single store instruction for ordering purposes, albeit storing up to 128 bits rather than just 32 bits (similar to the vector stores performable by RISCV T2, and also similar to coalesced stores to L1).

On Blackhole, if fusion is enabled (`DisTriscCache` in [`cfg0`](CSRs.md) is clear) and any of the instructions that a [`REPLAY`](../TensixCoprocessor/REPLAY.md) instruction with `Load` set and `Exec` clear is loading into the replay buffer are pushed as part of a fused sequence, the Tensix-TRISC sync unit's tracking of in-flight instructions becomes inconsistent; this is `UndefinedBehavior`. As fusion only takes effect when a sequence of `.ttinsn` instructions is executed for a second or subsequent time, the problem typically appears only inside loops. Software which loads the replay buffer using `.ttinsn` instructions should disable fusion.

On Blackhole, setting `DisTriscCache` (turning fusion off) while fusion is in use is hazardous, because the RISCV's instruction fetch runs ahead of execution: by the time the CSR write takes effect, fetch can be up to 16 instructions past it (more if `DisCsrSync` is set). If, in the cycle that the write takes effect, fetch has just reached the start of a fusable sequence of `.ttinsn` instructions that it already executed since `DisTriscCache` was last clear (whether reached in program order or along a path the branch predictor predicted), then for as long as `DisTriscCache` stays set, every subsequent fetch goes to the instruction just after that sequence. The instructions fetched before then still execute, as does the first instruction fetched after the branch predictor's mistake when any of them was mispredicted, and then the RISCV executes the instruction just after the sequence over and over again (if that instruction is a `.ttinsn`, every execution pushes it along with up to three stale Tensix instructions from the earlier fusion). Unless one of the instructions which did execute clears `DisTriscCache` again, in which case execution carries on from the instruction just after the sequence rather than from where the program was, only a reset recovers the RISCV. This is `UndefinedBehavior`. Whether it happens depends on exactly where fetch is in that one cycle, which software can't control, so software should instead make sure that it can't: when `DisCsrSync` is clear, it suffices that none of the 16 instructions following the CSR instruction which sets `DisTriscCache` is a branch or a jump, or a `.ttinsn` instruction which has executed since `DisTriscCache` was last clear, and that branch prediction is already off when fetch reaches them: `DisBp` set by a CSR instruction at least 16 instructions before the one which sets `DisTriscCache` (it can be cleared again right after). Turning prediction off matters even with no branch in sight, because the branch predictor can predict any instruction as a taken branch: it identifies an instruction by a hash of its address, and its entries stay valid when the code at that address changes (for example when another program is loaded there), so an entry left by an earlier branch can send fetch from any of the 16 instructions to a `.ttinsn` sequence elsewhere. Setting `DisBp` with only a few instructions between it and the write to `DisTriscCache` is not enough, as fetch can be up to 16 instructions past the CSR instruction which sets `DisBp` by the time it takes effect. In particular, setting `DisTriscCache` within the last few instructions of a loop whose body contains `.ttinsn` instructions is not safe, even in the loop's final iteration, as fetch can follow the loop's backward branch as predicted. Clearing `DisTriscCache` has no such hazard, nor does setting it before any `.ttinsn` instruction has executed with it clear (as at boot).

On Blackhole, the Tensix-TRISC sync unit tracks every instruction which RISCV T0 / T1 / T2 pushes, whether or not [Auto TTSync](AutoTTSync.md) is enabled, except `MOP_CFG`, `RESOURCEDECL`, a `REPLAY` with `Load` set and `Exec` clear, and the next `Count` instructions which that RISCV pushes after such a `REPLAY`. It stops tracking an instruction once that instruction has passed the Wait Gate, or for `MOP` and for `REPLAY` with `Load` clear, once the last instruction of its expansion has. Pushes stall while it is tracking 29 or more instructions. Accordingly, the following are `UndefinedBehavior`, as they can leave instructions tracked forever (and so eventually stall RISCV forever) or make the tracking inconsistent:
* A `MOP` whose expansion is empty: template 1 with an outer loop count of zero, or with an inner loop count of zero and `StartOp` and `EndOp0` both `NOP` (whatever `EndOp1` is).
* A `MOP` whose expansion ends with a `REPLAY` with `Load` set.
* A `REPLAY` with `Load` set and `Exec` clear, unless either RISCV T0 / T1 / T2 pushes it and then pushes the `Count` instructions it loads, one store each and none of them `MOP` or `MOP_CFG`, or RISCV B pushes it and every instruction it loads. In particular, such a `REPLAY` with `Count` of zero pushed by RISCV T0 / T1 / T2.

## Words that aren't Tensix instructions

Pushing a word whose opcode (its high eight bits) isn't the opcode of any Tensix instruction is `UndefinedBehavior`. In particular, nothing in the coprocessor ever accepts a word with opcode `0x00`, whatever its low 24 bits: it stays at the front of its thread's FIFO for good, so that thread executes nothing more (the other threads carry on), and once the FIFO fills, the next push stalls RISCV. While such a word waits there, hardware also drops writes, whether from RISCV or over the NoC, to most of the [tile control / debug / status registers](../TileControlDebugStatus.md): `RISCV_DEBUG_REG_SOFT_RESET_0`, the clock gating hysteresis (on Blackhole, the clock gating and the TRISC and NCRISC reset PC), debug bus and performance counter controls, and `RISCV_DEBUG_REG_INSTRN_BUF_CTRL0` among them. So not even a soft reset recovers the tile; only a reset of the whole chip does. Reads of those registers still work.

Such a word is easy to produce by accident: if a macro builds an instruction as `(Opcode << 24) + Params` without parentheses around `Params`, then an argument such as `3 << 19` shifts the opcode out of the word, leaving opcode `0x00`.

## Memory ordering

`sw` (or `.ttinsn`) instructions to push Tensix instructions follow the usual [RISCV memory ordering](MemoryOrdering.md) rules for stores, with the added twist that the instruction's write-request counts as processed once the instruction has been pushed onto a FIFO in the coprocessor's frontend. If a RISCV core wants to wait for an instruction to have finished executing, rather than just wait for it to have been pushed, then additional mechanisms are required, for example [TTSync](TTSync.md) (on Blackhole, [Auto TTSync](AutoTTSync.md) or [Manual TTSync](TTSync.md)).

Software must take particular care when mixing `sw` (or `.ttinsn`) instructions which push Tensix instructions with `sw` instructions which change coprocessor configuration.

## Debug registers

Three debug registers relating to pushing Tensix instructions exist in the "Tile control / debug / status registers" memory region.

### `RISCV_DEBUG_REG_INSTRN_BUF_STATUS`

This read-only register provides some visibility into the status of the FIFO before the Replay Expander:

|Bit index|Meaning|
|--:|---|
|0|`false` if the FIFO before the T0 Replay Expander is full, `true` otherwise.|
|1|`false` if the FIFO before the T1 Replay Expander is full, `true` otherwise.|
|2|`false` if the FIFO before the T2 Replay Expander is full, `true` otherwise.|
|3|Reserved, always zero.|
|4|`true` if the FIFO before the T0 Replay Expander is empty, `false` otherwise.|
|5|`true` if the FIFO before the T1 Replay Expander is empty, `false` otherwise.|
|6|`true` if the FIFO before the T2 Replay Expander is empty, `false` otherwise.|
|≥ 7|Reserved, always zero.|

### `RISCV_DEBUG_REG_INSTRN_BUF_CTRL0` (and `RISCV_DEBUG_REG_INSTRN_BUF_CTRL1`)

Any access to `RISCV_DEBUG_REG_INSTRN_BUF_CTRL0` or `RISCV_DEBUG_REG_INSTRN_BUF_CTRL1` is `UnsupportedFunctionality`.

`RISCV_DEBUG_REG_INSTRN_BUF_CTRL0` can be used to push Tensix instructions via the debug bus, though this comes at the cost of preventing RISCV from pushing instructions via normal means. This provides a mechanism for low-level external agents to push Tensix instructions prior to bringing the RISCV cores online, for example to issue [`RMWCIB`](../TensixCoprocessor/RMWCIB.md) instructions that set [Tensix backend configuration](../TensixCoprocessor/BackendConfiguration.md#special-cases) fields relating to RISCV execution.

|Bit&nbsp;index|Purpose|
|--:|---|
|0|If set to `true`, the debug bus has control of the FIFO before the T0 Replay Expander. While the debug bus has control, normal pushes from RISCV B and RISCV T0 into this FIFO are discarded, and neither RISCV waits.|
|1|If set to `true`, the debug bus has control of the FIFO before the T1 Replay Expander. While the debug bus has control, normal pushes from RISCV B and RISCV T1 into this FIFO are discarded, and neither RISCV waits.|
|2|If set to `true`, the debug bus has control of the FIFO before the T2 Replay Expander. While the debug bus has control, normal pushes from RISCV B and RISCV T2 into this FIFO are discarded, and neither RISCV waits.|
|3|Reserved.|
|4|When the debug bus has control of the FIFO before the T0 Replay Expander, the value in `RISCV_DEBUG_REG_INSTRN_BUF_CTRL1` is pushed onto said FIFO whenever software changes the value of this bit from `false` to `true`. A push while said FIFO is full is discarded.|
|5|When the debug bus has control of the FIFO before the T1 Replay Expander, the value in `RISCV_DEBUG_REG_INSTRN_BUF_CTRL1` is pushed onto said FIFO whenever software changes the value of this bit from `false` to `true`. A push while said FIFO is full is discarded.|
|6|When the debug bus has control of the FIFO before the T2 Replay Expander, the value in `RISCV_DEBUG_REG_INSTRN_BUF_CTRL1` is pushed onto said FIFO whenever software changes the value of this bit from `false` to `true`. A push while said FIFO is full is discarded.|
|7|Reserved.|
|≥ 8|Reserved, always zero.|
