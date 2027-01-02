# PCBufs

This document describes Wormhole and Blackhole. Quasar does not have these PCBufs, as it has no RISCV B.

There are three PCBufs within each Tensix tile: all PCBufs start from RISCV B, and then one PCBuf goes to each of RISCV T0 / T1 / T2. PCBufs cannot be accessed by RISCV NC nor by the NoC nor by the Tensix coprocessor. Each PCBuf is a FIFO queue of 32-bit values, along with 10 bits of configuration. Each FIFO queue can hold up to 16 32-bit values; attempting to push more values than this will cause the writes to sit in shared buffers within the RISCV B memory subsystem. If those shared buffers become full, RISCV B will be stalled until space becomes available.

See also [Mailboxes](Mailboxes.md) for separate FIFO queues between RISCV cores.

The state of the three PCBufs is:

```c
struct {
  Fifo<uint32_t> FIFO;   // Holds up to 16 values
  bool OverrideEn;       // The configuration bits (see below)
  bool OverrideBusy;
  uint8_t OverrideValue;
} PCBuf[3];              // PCBuf[i] goes from RISCV B to RISCV Ti
```

## Memory map

The PCBufs are variously mapped into address space of RISCV B / T0 / T1 / T2:

| | `PCBuf[0]` | `PCBuf[1]` | `PCBuf[2]` |
|---|---|---|---|
| **RISCV B** | `PC_BUF_BASE` (RISCV B only)<br/>`0xFFE8_0000` to `0xFFE8_FFFF` | `PC1_BUF_BASE` (RISCV B only)<br/>`0xFFE9_0000` to `0xFFE9_FFFF` | `PC2_BUF_BASE` (RISCV B only)<br/>`0xFFEA_0000` to `0xFFEA_FFFF` |
| **RISCV T<sub>i</sub>** | `PC_BUF_BASE` (RISCV T0 only)<br/>`0xFFE8_0000` to `0xFFE8_0003` | `PC_BUF_BASE` (RISCV T1 only)<br/>`0xFFE8_0000` to `0xFFE8_0003` | `PC_BUF_BASE` (RISCV T2 only)<br/>`0xFFE8_0000` to `0xFFE8_0003` |

The behavior of a memory access against a PCBuf depends on the issuing RISCV and whether the access is a read or a write:

<table><thead><tr><th/><th>Write Behavior</th><th>Read Behavior</th></tr></thead>
<tr><th>RISCV B</th><td><pre><code>uint8_t Word = (Addr &gt;&gt; 2) &amp; 0xFF;
if (Word == 1 || Word == 2) {
  return; // Discarded
}
while (PCBuf[i].FIFO.IsFull()) {
  wait;
}
PCBuf[i].FIFO.Push(write_value);</code></pre></td><td><pre><code>while (true) {
  if (PCBuf[i].OverrideEn &amp;&amp; PCBuf[i].OverrideBusy) {
    return 0;
  }
  if (PCBuf[i].FIFO.IsEmpty()
      &amp;&amp; RISCVTWaitingOnPCBuf(i) // RISCV T<sub>i</sub> is waiting on a read from PC_BUF_BASE
      &amp;&amp; !TensixHasInFlightInstructions(i)) {
    return 0;
  }
  wait;
}</code></pre></td></tr>
<tr><th>RISCV T<sub>i</sub></th><td>Write is discarded</td><td><pre><code>while (PCBuf[i].FIFO.IsEmpty()) {
  if (PCBuf[i].OverrideEn) {
    return PCBuf[i].OverrideValue;
  }
  wait;
}
return PCBuf[i].FIFO.Pop();</code></pre></td></tr>
</table>

RISCV B should push with writes to `PC_BUF_BASE`, `PC1_BUF_BASE` or `PC2_BUF_BASE` exactly: a write 4 or 8 bytes past one of them (or past any 1 KiB boundary within its range) is discarded.

Note that the `wait`s in the above happen within the memory subsystem; they prevent the memory region in question from processing the next request, but they do not _necessarily_ prevent the issuing RISCV from executing some more RISCV instructions.

The RISCV B read behavior is particularly interesting, as it waits for all three of:
1. `PCBuf[i].FIFO.IsEmpty()`, i.e. for RISCV T<sub>i</sub> to have popped all the values pushed by RISCV B.
2. RISCV T<sub>i</sub> to be performing a read against <code>PC_BUF_BASE</code> and be blocked waiting due to `PCBuf[i].FIFO` being empty.
3. Tensix T<sub>i</sub> to be idle, i.e. for the Tensix coprocessor to not have any in-flight instructions from Tensix thread T<sub>i</sub>. This is the same thing that RISCV T<sub>i</sub> can wait for via the [`CoprocessorDoneCheck` of TTSync](TTSync.md#coprocessordonecheck) (on Blackhole, called Manual TTSync).

For the Tensix scheduling rules, such a load followed by a push that RISCV B makes to a Tensix thread (or to a PCBuf, whose RISCV T then pushes) once it has the load's result ([memory ordering](MemoryOrdering.md#enforcing-stronger-ordering): an instruction that uses the result, or on Blackhole a `fence`) is a [hand-over through RISCV B](../TensixCoprocessor/WaitGate.md#instruction-history): every instruction thread T<sub>i</sub> issued before the load is done before the pushed instruction starts.

On Blackhole, while RISCV T<sub>i</sub> is blocked on a read of an empty PCBuf, its clock can be stopped; see [idle RISCV cores](../ClockGating.md#idle-riscv-cores).

## Memory ordering

When writing to a PCBuf, it is usually the case that the programmer wants the PCBuf write-request to be processed _after_ all earlier write-requests have been processed. When reading from a PCBuf, it is usually the case that the programmer wants the PCBuf read-response to be obtained _before_ any later memory requests are emitted. Neither of these things happen by default; see [memory ordering](MemoryOrdering.md) for details on how to avoid race conditions and ensure that they do happen.

## Configuration bits

Any access to `RISCV_DEBUG_REG_TRISC_PC_BUF_OVERRIDE` is `UnsupportedFunctionality`. The configuration bits for all three PCBufs sit in the `RISCV_DEBUG_REG_TRISC_PC_BUF_OVERRIDE` register, within the "Tile control / debug / status registers" memory region, with the bits of that register mapped as:

|Starting bit index|Type|Name|
|--:|---|---|
|0|`bool`|`PCBuf[0].OverrideEn`|
|1|`bool`|`PCBuf[0].OverrideBusy`|
|2|`uint8`|`PCBuf[0].OverrideValue`|
|10|`bool`|`PCBuf[1].OverrideEn`|
|11|`bool`|`PCBuf[1].OverrideBusy`|
|12|`uint8`|`PCBuf[1].OverrideValue`|
|20|`bool`|`PCBuf[2].OverrideEn`|
|21|`bool`|`PCBuf[2].OverrideBusy`|
|22|`uint8`|`PCBuf[2].OverrideValue`|
|30|`bool`|Reserved|
|31|`bool`|Reserved|

Note that the `OverrideEn` and `OverrideBusy` configuration can also affect [TTSync](TTSync.md) (on Blackhole, called Manual TTSync).
