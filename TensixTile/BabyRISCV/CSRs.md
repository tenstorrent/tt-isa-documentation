# CSRs

This document describes Blackhole, but for its [Quasar](#quasar) section.

The baby RISCV cores recognize the following CSRs:

|Address|Name|Specification|Notes|
|---|---|---|---|
|`0x003`|`fcsr`|`F` Extension|Hardware ignores rounding mode bits, and floating-point instructions never set the exception flag bits. All eight bits can be written and read back.|
|`0x008`|`vstart`|`V` Extension|Read-only, always zero. Not strictly conformant, as should be writable. Hardware never takes an interrupt in the middle of a vector instruction, so it would be conformant if this was writable but subsequently executing a vector instruction with non-zero `vstart` caused an illegal instruction exception.|
|`0x009`|`vxsat`|`V` Extension||
|`0x00a`|`vxrm`|`V` Extension||
|`0x300`|`mstatus`|Machine-level&nbsp;ISA|Read-only, always `0x80006600` (indicating FP register state and vector register state permanently dirty). Non-conformant, as not writable.|
|`0x301`|`misa`|Machine-level&nbsp;ISA|Read-only, always `0x40201123` (indicating RV32IMABFV). Non-conformant, as each of `A` / `B` / `F` / `V` are at best only partially implemented, and bit 23 should be set to indicate presence of non-standard extensions.|
|`0x320`|`mcountinhibit`|Machine-level&nbsp;ISA|Non-conformant, as cannot be used to inhibit incrementing of `mcycle` or `minstret` counters (but can be used to inhibit other counters). Due to a hardware bug, bit 3 inhibits `mhpmcounter4` as well as `mhpmcounter3`. See [performance counters](#performance-counters).|
|`0x323`|`mhpmevent3`|Machine-level&nbsp;ISA|See [performance counters](#performance-counters).|
|`0x324`|`mhpmevent4`|Machine-level&nbsp;ISA|See [performance counters](#performance-counters).|
|`0x7c0`|`cfg0`|Custom|Various configuration / chicken bits.|
|`0x7c1`|`pmacfg0`|Custom||
|`0x7c2`|`pmacfg1`|Custom||
|`0x7c3`|`cfg1`|Custom|Scratch CSR; software can use for any purpose.|
|`0x7c4`|`hwa_mask`|Custom|Scratch CSR; software can use for any purpose.|
|`0x7c5`|`hwa_cfg`|Custom|Scratch CSR; software can use for any purpose.|
|`0x7c6`|`vgsrc`|Custom|Scratch CSR; software can use for any purpose.|
|`0xb00`|`mcycle`|Machine-level&nbsp;ISA|See `mcycleh` for high bits.|
|`0xb02`|`minstret`|Machine-level&nbsp;ISA|See `minstreth` for high bits.|
|`0xb03`|`mhpmcounter3`|Machine-level&nbsp;ISA|See `mhpmcounter3h` for high bits. See `mhpmevent3` for event selector.|
|`0xb04`|`mhpmcounter4`|Machine-level&nbsp;ISA|See `mhpmcounter4h` for high bits. See `mhpmevent4` for event selector.|
|`0xb80`|`mcycleh`|Machine-level&nbsp;ISA||
|`0xb82`|`minstreth`|Machine-level&nbsp;ISA||
|`0xb83`|`mhpmcounter3h`|Machine-level&nbsp;ISA||
|`0xb84`|`mhpmcounter4h`|Machine-level&nbsp;ISA||
|`0xbc0`|`tt_cfg_qstatus`|Custom|Tensix coprocessor frontend status, and Vector Unit (SFPU) conditional execution status|
|`0xbc1`|`tt_cfg_bstatus`|Custom|Tensix coprocessor busy status|
|`0xbc2`|`tt_cfg_sstatus0`|Custom|RISCV B and RISCV NC: Zero; a scratch CSR only while [`cfg0`](#cfg0) bit 29 (`DisTTStatusReg`) is set.<br/>Elsewhere: STREAM_CURR_PHASE_REG_INDEX of some NoC Overlay stream.|
|`0xbc3`|`tt_cfg_sstatus1`|Custom|RISCV B and RISCV NC: Zero; a scratch CSR only while [`cfg0`](#cfg0) bit 29 (`DisTTStatusReg`) is set.<br/>Elsewhere: STREAM_CURR_PHASE_REG_INDEX of some NoC Overlay stream.|
|`0xbc4`|`tt_cfg_sstatus2`|Custom|RISCV B and RISCV NC: Zero; a scratch CSR only while [`cfg0`](#cfg0) bit 29 (`DisTTStatusReg`) is set.<br/>Elsewhere: STREAM_CURR_PHASE_REG_INDEX of some NoC Overlay stream.|
|`0xbc5`|`tt_cfg_sstatus3`|Custom|RISCV B and RISCV NC: Zero; a scratch CSR only while [`cfg0`](#cfg0) bit 29 (`DisTTStatusReg`) is set.<br/>Elsewhere: STREAM_CURR_PHASE_REG_INDEX of some NoC Overlay stream.|
|`0xbc6`|`tt_cfg_sstatus4`|Custom|RISCV B and RISCV NC: Zero; a scratch CSR only while [`cfg0`](#cfg0) bit 29 (`DisTTStatusReg`) is set.<br/>Elsewhere: STREAM_NUM_MSGS_RECEIVED_REG_INDEX of some NoC Overlay stream.|
|`0xbc7`|`tt_cfg_sstatus5`|Custom|RISCV B and RISCV NC: Zero; a scratch CSR only while [`cfg0`](#cfg0) bit 29 (`DisTTStatusReg`) is set.<br/>Elsewhere: STREAM_NUM_MSGS_RECEIVED_REG_INDEX of some NoC Overlay stream.|
|`0xbc8`|`tt_cfg_sstatus6`|Custom|RISCV B and RISCV NC: Zero; a scratch CSR only while [`cfg0`](#cfg0) bit 29 (`DisTTStatusReg`) is set.<br/>Elsewhere: STREAM_NUM_MSGS_RECEIVED_REG_INDEX of some NoC Overlay stream.|
|`0xbc9`|`tt_cfg_sstatus7`|Custom|RISCV B and RISCV NC: Zero; a scratch CSR only while [`cfg0`](#cfg0) bit 29 (`DisTTStatusReg`) is set.<br/>Elsewhere: STREAM_NUM_MSGS_RECEIVED_REG_INDEX of some NoC Overlay stream.|
|`0xbca`|`intp_restore_pc`|Custom|Copy of the `pc` to which `mret` will return. As it is just a copy, writing to it does not affect `mret` (and due to a hardware bug, interrupt handlers cannot perform CSR writes, so its writability is a moot point).|
|`0xc00`|`cycle`|Zicntr|Read/write alias of `mcycle`. Not strictly conformant, as should be a read-only alias.|
|`0xc02`|`instret`|Zicntr|Read/write alias of `minstret`. Not strictly conformant, as should be a read-only alias.|
|`0xc20`|`vl`|`V` Extension|Not strictly conformant, as writable using regular CSR instructions in addition to `vset{i}vl{i}` instructions.|
|`0xc21`|`vtype`|`V` Extension|Not strictly conformant, as writable using regular CSR instructions in addition to `vset{i}vl{i}` instructions. A CSR instruction that writes `vtype` also writes `vl`, as `vsetivli` would: AVL is the instruction's bits [19:15] (the register number of `rs1`, not its value, or the immediate), and VLMAX comes from the LMUL (bits [2:0]) and SEW (bits [4:3]; bit 5 is ignored) of the instruction's operand, not of the new value of `vtype` (they differ for `csrrs` and `csrrc`), for VLEN 128. An operand whose LMUL and SEW give no VLMAX (SEW 64, LMUL `0b100`, or SEW 32 with LMUL 1/8) makes `vl` `UnpredictableValue`.|
|`0xc22`|`vlenb`|`V` Extension|Value is initially `16`. Not strictly conformant, as should be read-only (writes have no effect on vector execution; they only affect the value observed by subsequent CSR reads).|
|`0xc80`|`cycleh`|Zicntr|Read/write alias of `mcycleh`. Not strictly conformant, as should be a read-only alias.|
|`0xc82`|`instreth`|Zicntr|Read/write alias of `minstreth`. Not strictly conformant, as should be a read-only alias.|
|`0xf14`|`mhartid`|Machine&#8209;level&nbsp;ISA|Read-only, always zero. Non-conformant, as should be unique per hart.|

A CSR instruction naming any other address, such as `mhpmcounter5` or `mhpmevent5`, does not raise an exception: reads
return zero, and writes have no effect.

Of the six CSR instructions, only `csrrs` with `rs1` of `x0` (as in the `csrr` pseudo-instruction) reads its CSR without writing it. Not strictly conformant: `csrrc` with `rs1` of `x0`, and `csrrsi` and `csrrci` with an immediate of zero, also write the CSR, with its value unchanged. This matters where a write has an effect beyond the value written: for example, any of them naming `vtype` also writes `vl`, as described in the table above.

## Performance counters

`mcycle` increments every cycle, and `minstret` increments once per instruction retired. Both are 64 bits wide, and
neither can be stopped by `mcountinhibit`.

`mhpmcounter3` and `mhpmcounter4` are 64-bit event counters, each with a 65<sup>th</sup> bit which software cannot read
directly. All of `mhpmcounter3`, `mhpmcounter4`, `mhpmevent3`, `mhpmevent4` and `mcountinhibit` are zero at reset.
`mhpmevent3` selects the events counted by `mhpmcounter3`, and `mhpmevent4` those counted by `mhpmcounter4`. Each
`mhpmevent` consists of eight 4-bit fields, one per group of events:

|First&nbsp;bit|#&nbsp;Bits|Event group|
|--:|--:|---|
|0|4|Branch predictor and fetch addresses|
|4|4|Instruction fetch|
|8|4|Decode, part 1|
|12|4|Decode, part 2|
|16|4|Execute|
|20|4|Load/Store Unit|
|24|4|`tt_cfg_*status*` CSRs|
|28|4|Memory requests|

A field value of `0` selects nothing from that group; a value `i` between `1` and `15` selects event `i` of the group
(listed below). In any cycle in which at least one of the selected events occurs, the counter increments by one: the
selected events are OR-ed together, so a counter never increments by more than one per cycle. The counters' behavior,
as pseudocode run once per cycle:

```c
bool Selected(uint32_t mhpmevent, uint16_t events[8]) {
  for (unsigned g = 0; g < 8; ++g) {
    uint4_t i = (mhpmevent >> (g * 4)) & 15;
    if (i != 0 && ((events[g] >> i) & 1)) return true;
  }
  return false;
}

// mcountinhibit bit 3 gates both counters (hardware bug)
bool enabled = (mhpmevent3 != 0 || mhpmevent4 != 0) && !(mcountinhibit & (1u << 3));
if (enabled && Selected(mhpmevent3, events)) {
  // A carry out of the low 64 bits sets bit64; a carry out of bit64 wraps the whole 65 bits to zero
  if (!(cfg0.DisPmcWrapArnd && mhpmcounter3.bit64)) mhpmcounter3 += 1;
}
if (enabled && !(mcountinhibit & (1u << 4)) && Selected(mhpmevent4, events)) {
  if (!(cfg0.DisPmcWrapArnd && mhpmcounter4.bit64)) mhpmcounter4 += 1;
}
```

Note that bit 3 of `mcountinhibit` stops both counters, due to a hardware bug: software can stop `mhpmcounter4` alone
by setting bit 4, but cannot stop `mhpmcounter3` alone. All 32 bits of `mcountinhibit`, `mhpmevent3` and `mhpmevent4`
are writable and read back what was written; bits of `mcountinhibit` other than 3 and 4 have no effect. An [interrupt handler](../PIC.md#interrupt-handlers) must not access `mcountinhibit`, `mhpmevent3` or `mhpmevent4`: doing so is `UndefinedBehavior` (in practice the CSR instruction never completes).

The 65<sup>th</sup> bit of a counter is set whenever the counter carries out of its low 64 bits, whether or not
`DisPmcWrapArnd` is set. Writes to `mhpmcounter3` / `mhpmcounter3h` (or `mhpmcounter4` / `mhpmcounter4h`) leave it
unchanged; short of another 2<sup>64</sup> increments, only a read of `mhpmcounter3h` (or `mhpmcounter4h`) while
`PmcClrOnRd` is set clears it. While
`DisPmcWrapArnd` is set, a counter whose 65<sup>th</sup> bit is set doesn't count at all, even after software has
written new values to its low 64 bits: a counter which wrapped at any point before `DisPmcWrapArnd` was set stays
frozen until a `PmcClrOnRd` read of its high half.

While `PmcClrOnRd` is set:
* A CSR instruction naming `mhpmcounter3`, `mhpmcounter4`, `mhpmcounter3h` or `mhpmcounter4h` clears the named half
  of the counter, whether or not it writes a register, and any value it writes to the counter is ignored: `csrw` to
  these CSRs sets the named half to zero rather than to the written value.
* The clearing repeats in every cycle until the next instruction reaches the execute stage, so events which occur in
  the few cycles after the read are not counted. A sequence of such reads therefore undercounts slightly; reading
  without `PmcClrOnRd` and taking the difference between two reads does not.

The events in each group are:

|Group|Event&nbsp;index|Counts|
|---|--:|---|
|Branch predictor and fetch addresses|1|Cycles in which the fetch address can't advance, for any reason|
|Branch predictor and fetch addresses|2|Cycles in which the fetch address is held because decode can't accept more instructions|
|Branch predictor and fetch addresses|3|Cycles in which the fetch address is held because instruction memory can't accept a request|
|Branch predictor and fetch addresses|4|Cycles in which the fetch address is held because the fetch address queue is full (or about to be)|
|Branch predictor and fetch addresses|5|Cycles in which the fetch address is held because the branch prediction queue is full (or about to be)|
|Branch predictor and fetch addresses|6|Branch target buffer hits|
|Branch predictor and fetch addresses|7|Fetched `jalr` instructions|
|Branch predictor and fetch addresses|8|Fetched `jal` instructions|
|Branch predictor and fetch addresses|9|Fetched conditional branch instructions|
|Instruction fetch|1|Cycles in which no instruction passes from fetch to decode|
|Instruction fetch|2|Cycles in which fetch has an instruction which decode can't accept|
|Instruction fetch|3|Cycles in which fetch has an instruction, and the load queue is full|
|Instruction fetch|4|Cycles in which fetch has an instruction, and the Load/Store Unit's skid buffer is full|
|Instruction fetch|5|Cycles in which an instruction fetch request is stalled|
|Instruction fetch|6|Cycles in which an instruction fetch request is stalled because instruction memory can't accept it|
|Decode, part 1|1|Cycles in which decode has an instruction which it can't dispatch, for any reason|
|Decode, part 1|2|Cycles in which decode has an instruction which it can't dispatch because an execution unit can't accept it|
|Decode, part 1|3|Cycles in which decode has no instruction|
|Decode, part 1|4|Cycles in which decode waits for an earlier instruction to retire, as required by `SyncAllOps`, `DisCsrSync` or `DisMultiMemLdOps`|
|Decode, part 1|5|Cycles in which decode waits for a register operand|
|Decode, part 1|6|Cycles in which decode waits for an integer register operand|
|Decode, part 1|7|Cycles in which decode waits for a floating-point register operand|
|Decode, part 1|8|Cycles in which decode waits for a vector register operand|
|Decode, part 1|9|Cycles in which an operand is forwarded|
|Decode, part 1|10|Load instructions dispatched (integer, floating-point and atomic)|
|Decode, part 1|11|Store instructions dispatched (integer and floating-point)|
|Decode, part 1|12|Vector load instructions dispatched|
|Decode, part 1|13|Vector store instructions dispatched|
|Decode, part 1|14|Multiply instructions dispatched|
|Decode, part 1|15|Divide and remainder instructions dispatched|
|Decode, part 2|1|CSR instructions, `ecall` and `ebreak` dispatched|
|Decode, part 2|2|Base integer instructions dispatched|
|Decode, part 2|3|"M" instructions dispatched|
|Decode, part 2|4|"Zaamo" instructions dispatched|
|Decode, part 2|5|"Zba" and "Zbb" instructions dispatched|
|Decode, part 2|6|Single-precision `F` instructions dispatched|
|Decode, part 2|7|"Zfh" instructions dispatched|
|Decode, part 2|8|`vset{i}vl{i}` instructions dispatched|
|Decode, part 2|9|Vector integer instructions dispatched|
|Decode, part 2|10|Vector fixed-point instructions dispatched|
|Decode, part 2|11|Vector floating-point instructions dispatched|
|Decode, part 2|12|Vector load and store instructions dispatched|
|Decode, part 2|13|`.ttinsn` instructions dispatched|
|Decode, part 2|14|Vector instructions replayed|
|Decode, part 2|15|Instructions dispatched whose encoding is all zeros|
|Execute|1|Cycles in which execute has an instruction which can't proceed|
|Execute|2|Cycles in which execute has no instruction|
|Execute|3|Branch mispredictions of any kind, plus redirects to an interrupt handler|
|Execute|4|Taken branches and jumps for which the branch predictor made no prediction|
|Execute|5|Taken branches and jumps which the branch predictor predicted not taken (branches predicted taken but not taken are not included)|
|Execute|6|Conditional branches predicted taken with the wrong target|
|Execute|7|`jal` and `jalr` instructions predicted taken with the wrong target|
|Execute|8|Instructions retired (the same as `minstret`)|
|Load/Store Unit|1|Cycles in which the Load/Store Unit has a request it can't issue|
|Load/Store Unit|2|Cycles in which a load waits for memory to accept it|
|Load/Store Unit|3|Cycles in which the load queue is full|
|Load/Store Unit|4|Cycles in which a store waits because the store queue is full|
|Load/Store Unit|5|Cycles in which the skid buffer is full|
|Load/Store Unit|6|`fence` instructions|
|Load/Store Unit|7|Cycles in which a load waits for its data|
|Load/Store Unit|8|Results leaving the load queue (approximately one per instruction)|
|Load/Store Unit|9|Cycles in which a store takes the data interface ahead of a waiting load|
|Load/Store Unit|10|Loads which hit a store still in the store queue|
|Load/Store Unit|11|Never counts|
|Load/Store Unit|12|Load instructions (not including vector loads, atomics or `fence`)|
|Load/Store Unit|13|Store instructions (not including vector stores)|
|Load/Store Unit|14|Vector load instructions|
|Load/Store Unit|15|Vector store instructions|
|`tt_cfg_*status*` CSRs|1 to 8|Cycles in which `tt_cfg_sstatus7` (for index 1) down to `tt_cfg_sstatus0` (for index 8) is non-zero|
|`tt_cfg_*status*` CSRs|9|Cycles in which `tt_cfg_bstatus` is non-zero|
|`tt_cfg_*status*` CSRs|10|Cycles in which `tt_cfg_qstatus` is non-zero|
|Memory requests|1|Cycles in which a memory request from the Load/Store Unit waits to be accepted|
|Memory requests|2|Cycles in which a read of a local register is outstanding|
|Memory requests|3|Cycles in which a read of a mailbox is outstanding|
|Memory requests|4|Cycles in which a read of L1 is outstanding|
|Memory requests|5|Cycles in which a read of a Tensix backend configuration register is outstanding|
|Memory requests|6|Cycles in which a read of a Tensix GPR is outstanding|
|Memory requests|7|Cycles in which a read of a TDMA-RISC register is outstanding|
|Memory requests|8|Cycles in which a read of a PC buffer is outstanding|
|Memory requests|9|Accesses to local data RAM|
|Memory requests|10|Writes to the Tensix instruction buffer|
|Memory requests|11|Writes to the Tensix instruction buffer which push more than one instruction|
|Memory requests|12|Read requests to L1|
|Memory requests|13|Read requests to L1 which are served by the L0 data cache|
|Memory requests|14|Instruction cache accesses|
|Memory requests|15|Instruction cache hits|

Event indices not listed never count.

## `cfg0`

|First&nbsp;bit|#&nbsp;Bits|Name|Purpose|
|--:|--:|---|---|
|0|1|`DisLdBufByp`|If set, load instructions will wait (in EX1) for the store queue to be empty before entering the Load/Store Unit (if the tail of the store queue is a store to L1, the duration of this wait can depend on `StMergeTimer`)|
|1|1|`DisBp`|If set, the branch predictor is disabled|
|2|1|`DisIcPrefetch`|If set, this core's instruction cache prefetcher is disabled even if `RISC_PREFETCH_CTRL` enables it. If clear, the prefetcher is on only if [`RISC_PREFETCH_CTRL`](InstructionCache.md#prefetcher) enables it, which it does not at reset|
|3|1|`DisLowCash`|If set, the L0 data cache is disabled|
|4|1|`DisableDataEcc`||
|5|2|Reserved|Mutable, but no effect on execution|
|7|1|`DisPmcWrapArnd`|If set, `mhpmcounter3` and `mhpmcounter4` stop counting while the 65<sup>th</sup> bit of the counter is set. See [performance counters](#performance-counters)|
|8|1|`PmcClrOnRd`|If set, reading any of `mhpmcounter3` or `mhpmcounter4` or `mhpmcounter3h` or `mhpmcounter4h` will also write zero to whichever CSR was read, and reading `mhpmcounter3h` or `mhpmcounter4h` will also write zero to the 65<sup>th</sup> bit of the containing counter. See [performance counters](#performance-counters)|
|9|1|`SyncAllOps`|If set, once any RISCV instruction leaves the frontend, the next instruction will not leave the frontend until the previous instruction has retired|
|10|1|`DisCsrSync`|If clear, once an `csrrw` / `csrrs` / `csrrc` / `csrrwi` / `csrrsi` / `csrrci` / `vsetvl` / `vsetvli` / `vsetivli` / `fence` / `ecall` / `ebreak` instruction leaves the frontend, the next instruction will not leave the frontend until the previous instruction has retired|
|11|1|`DisVec128b`||
|12|1|`DisStMerge`|If clear, the store queue can coalesce temporally adjacent stores, provided that they target the same 16-byte aligned region of L1, and the starting byte addresses of the two stores are within ±4 of each other|
|13|5|`StMergeTimer`|Provided that `DisStMerge` is clear, the number of cycles to wait after an L1 store instruction to see whether it can coalesce with the next store instruction|
|18|1|`DisTriscCache`|If clear, adjacent `.ttinsn` instructions can be macro-fused to form an instruction which pushes up to four Tensix instructions in a single RISCV clock cycle. Setting it while fusion is in use can hang the RISCV unless software follows the rule in [`.ttinsn` instruction set extension](PushTensixInstruction.md#ttinsn-instruction-set-extension)|
|19|1|`DisMultiMemLdOps`||
|20|1|`DisRegForwarding`|If set, the operand forwarding network is disabled, meaning that instructions can only leave the frontend once their dependencies have retired|
|21|3|Reserved|Mutable, but no effect on execution|
|24|1|`DisLowCachePeriodicFlush`|If clear, every request which goes through the L0 data cache has approximately a 0.8% chance of causing the entire L0 data cache to be flushed|
|25|1|Reserved|Mutable, but no effect on execution|
|26|2|`BpHistSel`||
|28|1|`EnRespOrderFifo`||
|29|1|`DisTTStatusReg`|If set, the values in the various `tt_cfg_*status*` CSRs are frozen: their values can be changed using CSR instructions, but hardware will not otherwise change them. If clear, hardware sets each of them from its source every cycle, so a value written by a CSR instruction is gone by the next instruction. RISCV B and RISCV NC can use `tt_cfg_sstatus0` through `tt_cfg_sstatus7` as scratch CSRs only while this bit is set|
|30|1|`EnBFloat`|If set, "Zfh" instructions (such as `fadd.h`) operate on BF16 values rather than FP16 values, with two exceptions: `fcvt.h.s` still produces an FP16 value, and `fcvt.s.h` does not convert a BF16 value correctly (it treats the BF16 exponent as an FP16 exponent, so the result is not the operand's value). To widen BF16 to FP32, shift its bits left by 16 instead (e.g. `fmv.x.h`, `slli`, `fmv.w.x`)|
|31|1|`EnBFloatRTNE`|Provided that `EnBFloat` is set, provides a static rounding mode for BF16 instructions: RTZ when clear, RTNE when set. When set, `fcvt.w.h` and `fcvt.wu.h` mis-round small values: a BF16 value whose magnitude is below 0.5 (biased exponent 95 to 125) and whose mantissa is nonzero converts to 1 (or -1 for `fcvt.w.h` when negative) instead of 0|

At reset, all fields are initialized to zero/clear, except for `StMergeTimer`, which is initialized to `16`.

## `pmacfg0` and `pmacfg1`

Both of these CSRs are 32 bits wide, but only the low bit of each is meaningful. If the low bit of _either_ (or both) is set, then all load and store instructions become strongly ordered, and behave as if a `fence` instruction was inserted immediately before them.

The high 31 bits of these CSRs were _intended_ to be used to specify an aligned address space range, but due to a hardware bug, the range selection always selects the entire address space. As such, the utility of these CSRs is significantly reduced.

## `tt_cfg_qstatus`

|First&nbsp;bit|#&nbsp;Bits|Name|Purpose|
|--:|--:|---|---|
|0|11|`tensix_issue_queue_status`|RISCV T<sub>i</sub>: Thread-specific bitmask of instruction types, bit set if at least one instruction of that type has been pushed by RISCV T<sub>i</sub> and is still occupying queue space somewhere in the Tensix frontend<br/>Elsewhere: Copy of `or_reduced_tensix_issue_queue_status`|
|11|1|`sfpu_cc`|`true` if at least one Vector Unit (SFPU) lane is currently enabled. If making use of this bit, software is responsible for ensuring sufficient synchronization: it needs to ensure that all relevant Vector Unit (SFPU) instructions have finished executing, and that the lane enable state has been given enough time to propagate to this CSR|
|12|1|Reserved||
|13|11|`or_reduced_tensix_issue_queue_status`|Bitmask of instruction types, bit set if at least one instruction of that type has been pushed by any RISCV T<sub>i</sub> and is still occupying queue space somewhere in the Tensix frontend||
|24|1|`sfpu_cc`|Copy of bit 11|
|25|7|Reserved||

The 11-bit bitmasks consist of:
|Bit&nbsp;index|Instruction type|
|--:|---|
|0|`REPLAY` (provided that `Exec` is `true`, or `Load` is `false`)|
|1|`MOP` (does not include `MOP_CFG`)|
|2|Scalar Unit (ThCon)|
|3|Mover|
|4|Unpacker|
|5|Packer|
|6|Configuration Unit|
|7|Sync Unit|
|8|Miscellaneous Unit, Mover, Scalar Unit (ThCon), Packer, or Unpacker|
|9|Vector Unit (SFPU)|
|10|Matrix Unit (FPU)|

## `tt_cfg_bstatus`

|First&nbsp;bit|#&nbsp;Bits|Name|Purpose|
|--:|--:|---|---|
|0|11|`tensix_busy_status`|RISCV T<sub>i</sub>: Thread-specific bitmask of instruction types, bit set if at least one instruction of that type has been pushed by RISCV T<sub>i</sub> and is still occupying queue space somewhere in the Tensix frontend, or at least one instruction of that type was generated by RISCV T<sub>i</sub> and is executing in the backend<br/>Elsewhere: Copy of `or_reduced_tensix_busy_status`|
|11|11|`or_reduced_tensix_busy_status`|Bitmask of instruction types, bit set if at least one instruction of that type has been pushed by any RISCV T<sub>i</sub> and is still occupying queue space somewhere in the Tensix frontend, or at least one instruction of that type was generated by any RISCV T<sub>i</sub> and is executing in the backend|
|22|10|Reserved||

The 11-bit bitmasks have the same layout as for `tt_cfg_qstatus` above.

Due to a hardware bug, bit 8 of these bitmasks does not report backend work as the table above says. An instruction for the Miscellaneous Unit, Mover, Scalar Unit (ThCon), Packer or Unpacker sets bit 8 while it is still occupying queue space in the frontend, as in `tt_cfg_qstatus`, but not while it executes in the backend. Instead, the backend part of bit 8 of `tensix_busy_status` follows one unit busy with RISCV T<sub>0</sub>'s instructions, a different one for each thread:

|Thread|Backend part of bit 8|
|---|---|
|RISCV T<sub>0</sub>|Scalar Unit (ThCon) busy with RISCV T<sub>0</sub>'s instructions|
|RISCV T<sub>1</sub>|Unpacker 0 busy with RISCV T<sub>0</sub>'s instructions|
|RISCV T<sub>2</sub>|Unpacker 1 busy with RISCV T<sub>0</sub>'s instructions|

So the backend part of bit 8 of `or_reduced_tensix_busy_status` (bit 19, and bit 8 as RISCV B and RISCV NC see it) is set while RISCV T<sub>0</sub>'s Scalar Unit or unpacker work executes, and never for packer or Mover work, nor for any other thread's work. Software that needs to know whether these units are busy should test bits 2 through 5 (Scalar Unit, Mover, Unpacker, Packer), or bits 13 through 16 for all threads together, rather than bit 8 or bit 19. This is erratum TEN-3029.

## Quasar

On Quasar, the baby RISCV cores (RISCV T0 through T3) recognize the following CSRs:

|Address|Name|Specification|Notes|
|---|---|---|---|
|`0x003`|`fcsr`|`F` Extension|Bits 7 through 5 are the rounding mode and bits 4 through 0 the exception flags, as the standard specifies; all eight can be written and read back. Bits 31 through 8 read as zero.|
|`0x009`|`vxsat`|`V` Extension|Present on all four cores, though vector instructions are `UnsupportedFunctionality`.|
|`0x00a`|`vxrm`|`V` Extension|Present on all four cores, though vector instructions are `UnsupportedFunctionality`.|
|`0x300`|`mstatus`|Machine-level&nbsp;ISA|Read-only, always `0x80006600`. Non-conformant, as not writable.|
|`0x301`|`misa`|Machine-level&nbsp;ISA|Read-only, always `0x40201123` (indicating RV32IMABFV), on all four cores. Non-conformant, as each of `A` / `B` / `V` is at best only partially implemented, and bit 23 should be set to indicate presence of non-standard extensions.|
|`0x320`|`mcountinhibit`|Machine-level&nbsp;ISA|All 32 bits can be written and read back.|
|`0x323`|`mhpmevent3`|Machine-level&nbsp;ISA|All 32 bits can be written and read back.|
|`0x324`|`mhpmevent4`|Machine-level&nbsp;ISA|All 32 bits can be written and read back.|
|`0x7c0`|`cfg0`|Custom|Various configuration / chicken bits. Bit 29 is `DisTTStatusReg` (see `0xbc0` to `0xbc9`).|
|`0x7c1`|`pmacfg0`|Custom||
|`0x7c2`|`pmacfg1`|Custom||
|`0x7c3`|`cfg1`|Custom|Bit 1 set turns off the stack limit check, and bit 2 set turns off the address check (see [instruction set](InstructionSet.md#quasar)). The other bits are configuration bits.|
|`0x7c4`|`hwa_mask`|Custom|Scratch CSR; software can use for any purpose.|
|`0x7c5`|`hwa_cfg`|Custom|Scratch CSR; software can use for any purpose.|
|`0x7c6`|`vgsrc`|Custom|Scratch CSR; software can use for any purpose.|
|`0x7d0` to `0x7d9`|-|Custom|Configuration registers.|
|`0xb00`|`mcycle`|Machine-level&nbsp;ISA|See `mcycleh` for high bits.|
|`0xb02`|`minstret`|Machine-level&nbsp;ISA|See `minstreth` for high bits.|
|`0xb03`|`mhpmcounter3`|Machine-level&nbsp;ISA|See `mhpmcounter3h` for high bits.|
|`0xb04`|`mhpmcounter4`|Machine-level&nbsp;ISA|See `mhpmcounter4h` for high bits.|
|`0xb80`|`mcycleh`|Machine-level&nbsp;ISA||
|`0xb82`|`minstreth`|Machine-level&nbsp;ISA||
|`0xb83`|`mhpmcounter3h`|Machine-level&nbsp;ISA||
|`0xb84`|`mhpmcounter4h`|Machine-level&nbsp;ISA||
|`0xbc0` to `0xbc9`|-|Custom|While `cfg0` bit 29 (`DisTTStatusReg`) is clear, reads return status from the Tensix coprocessor, and a write is overwritten in the next cycle. While it is set, these are scratch CSRs. As status, `0xbc2` is the index of the core's Tensix coprocessor within the tile (0 to 3), and `0xbc3` is the index of the core (`i` for RISCV T<sub>i</sub>).|
|`0xbca`|`intp_restore_pc`|Custom|Copy of the `pc` to which an interrupt handler returns. A write stores an `UnpredictableValue`.|
|`0xbcb`|-|Custom|The `pc` of a recently retired instruction; which one is `UnpredictableValue`.|
|`0xbcc`|-|Custom|Read-only.|
|`0xbcd`|-|Custom|Read-only: the `pc` of the last load or store which failed the stack limit check, or zero if none has. If two consecutive instructions failed it, either one's `pc` (`UnpredictableValue`).|
|`0xbce`|-|Custom|Read-only: the `pc` of the last load or store which failed the address check (or would have, while the check is turned off), or zero if none has. If two consecutive instructions failed it, either one's `pc` (`UnpredictableValue`).|
|`0xbcf`|-|Custom|Read-only. Zero until a load times out, then an `UnpredictableValue`: the `pc` of an instruction near the load, not necessarily the load's own.|
|`0xbd0`|-|Custom|Write-only; reads return zero.|
|`0xc00`|`cycle`|Zicntr|Alias of `mcycle`.|
|`0xc02`|`instret`|Zicntr|Alias of `minstret`.|
|`0xc20`|`vl`|`V` Extension|Writable using regular CSR instructions. Reads return bits 7 through 0 of the value written.|
|`0xc21`|`vtype`|`V` Extension|Writable using regular CSR instructions. A CSR instruction that writes `vtype` also makes `vl` an `UnpredictableValue`.|
|`0xc22`|`vlenb`|`V` Extension|Value is initially `16`. Not strictly conformant, as should be read-only.|
|`0xc80`|`cycleh`|Zicntr|Alias of `mcycleh`.|
|`0xc82`|`instreth`|Zicntr|Alias of `minstreth`.|
|`0xf14`|`mhartid`|Machine&#8209;level&nbsp;ISA|Read-only: the index of the core (`i` for RISCV T<sub>i</sub>), the same in each Tensix coprocessor of the tile. Non-conformant, as should be unique per hart.|

A CSR instruction naming any other address does not raise an exception: reads return zero, and writes have no effect. This includes `fflags` (`0x001`) and `frm` (`0x002`), which the `F` Extension specifies as views of `fcsr`: software must read and write the flags and the rounding mode through `fcsr`. As on Blackhole, of the six CSR instructions, only `csrrs` with `rs1` of `x0` reads its CSR without writing it.
