# PIC

This document describes Wormhole and Blackhole, but for its [Quasar](#quasar) section.

## Wormhole

The PIC (programmable interrupt controller) can:
* Track 11 different IRQs, allowing hardware to atomically raise an IRQ, and allowing software to atomically clear an IRQ.
* Optionally stop RISCV NC's clock when there are no IRQs pending (or, in Ethernet tiles, optionally stop RISCV E's clock).

> [!NOTE]
> There is no support in Wormhole for actually interrupting any RISCV core in response to an IRQ. Instead, RISCV cores need to poll for pending IRQs. In the case of RISCV NC or RISCV E, this polling can optionally be combined with stopping of the RISCV clock when there are no IRQs pending.

The PIC is held in reset whenever RISCV NC is in [soft reset](SoftReset.md#riscv-soft-reset) (bit 18 of `RISCV_DEBUG_REG_SOFT_RESET_0`, which is set from power-on): while it is, writes to the PIC's registers have no effect and reads of them return their reset values, and each time RISCV NC enters soft reset, every PIC register returns to its reset value.

### IRQs

The 11 recognized IRQs are:

|Index|Raised by|Enabled if|
|--:|---|---|
|0 - 3|NoC Overlay [stream 0 - 3, upon phase start or phase end or both](../WormholeB0/NoC/Overlay/README.md#stream-state-machine)|`PIC_ENABLE.Bit[i]` and<br/>`PIC_STREAM_IRQ_TYPE[i] != 0`|
|4 - 7|NoC Overlay [stream 8 - 11, upon phase start or phase end or both](../WormholeB0/NoC/Overlay/README.md#stream-state-machine)|`PIC_ENABLE.Bit[i]` and<br/>`PIC_STREAM_IRQ_TYPE[i] != 0`|
|8 - 15|Not used|`PIC_ENABLE.Bit[i]`|
|16|NoC Overlay when [`STREAM_BLOB_AUTO_CFG_DONE_REG_INDEX`](../WormholeB0/NoC/Overlay/LoadConfigurationFromL1.md) non-zero|`PIC_ENABLE.Bit[16]`|
|17|[Debug timestamper](DebugTimestamper.md) when `bufs0_full` (not available in Ethernet tiles)|`PIC_ENABLE.Bit[17]`|
|18|[Debug timestamper](DebugTimestamper.md) when `bufs1_full` (not available in Ethernet tiles)|`PIC_ENABLE.Bit[18]`|
|19 - 31|Not used|Never|

All IRQs are edge triggered: when the relevant condition transitions from `false` to `true`, the IRQ will be added to the pending set if it is enabled. Once software subsequently clears it from the pending set, it'll only be added again when it next transitions from `false` to `true`. Software accesses the pending set via `PIC_STATUS`.

### Clock gating

The local RISCV NC or RISCV E will have its clock running if any of the following happened in the previous `PIC_CLKGT.HYST` cycles:
* `PIC_CLKGT.GATING_ENABLED` was `false` (which is its default value).
* `PIC_CLKGT.FORCE_ACTIVE` was `true`.
* Any IRQ was pending (i.e. reading from `PIC_STATUS` would have returned a non-zero value).
* Any agent performed a read or write against any of the PIC's memory-mapped registers.
* Assorted other miscellaneous events (i.e. this is not an exhaustive list).

If software wishes to stop the clock other than when servicing IRQs, it should:
1. Set `PIC_CLKGT.HYST` to a suitable value (the default value is 3 cycles, which is slightly aggressive, but may be suitable).
2. Set `PIC_CLKGT.GATING_ENABLED` to `true` and `PIC_CLKGT.FORCE_ACTIVE` to `false`.
3. Before clearing bits in `PIC_STATUS`, set `PIC_CLKGT.FORCE_ACTIVE` to `true`.
4. After servicing the cleared bits of `PIC_STATUS`, set `PIC_CLKGT.FORCE_ACTIVE` back to `false`.

Note that software is free to use the IRQ raising and clearing features of the PIC without having to use the clock gating features.

### Memory Map

|Name|Address|Software access|Purpose|
|---|---|---|---|
|`PIC_STATUS`|`0xFFB1_3000`|Read to query,<br/>write to clear|Bitmask of pending IRQs|
|`PIC_NEXT_IRQ`|`0xFFB1_3004`|Read only<br/>(but with side effects)|Repeated reads iterate through the indices of pending IRQs|
|`PIC_ENABLE`|`0xFFB1_3008`|Read / write|Bitmask of enabled IRQs|
|`PIC_CLKGT_EN`|`0xFFB1_300C`|Some bits read only, others read / write|[Clock gating](#clock-gating)|
|`PIC_CLKGT_HYST`|`0xFFB1_3010`|Read / write|[Clock gating](#clock-gating)|
|`PIC_STREAM_IRQ_TYPE[i]`|<code>0xFFB1_3014&nbsp;+&nbsp;i*4</code><br/>(for `0 ≤ i < 8`)|Read / write|Controls whether phase start or phase end (or both) should raise an IRQ|

#### `PIC_STATUS`

`PIC_STATUS` is the bitmask of pending IRQs. Reading it has no side effects, and writing to it atomically clears the written bits:

```c
uint19_t PIC_STATUS = 0; // Bits 19 - 31 read as zero

void WritePicStatus(uint32_t Value) {
  PIC_STATUS &= ~Value;
}
```

It is expected that software will read from `PIC_STATUS`, and if the returned value is non-zero, write the value back to `PIC_STATUS` and then service all of the set bits.

#### `PIC_NEXT_IRQ`

If `PIC_STATUS` is non-zero, then reading from `PIC_NEXT_IRQ` will return the _index_ of one of the set bits. Reading from `PIC_NEXT_IRQ` does not affect `PIC_STATUS` in any way, but reading from `PIC_NEXT_IRQ` _does_ affect some internal state relating to `PIC_NEXT_IRQ`: if multiple bits of `PIC_STATUS` are set, then repeated reads of `PIC_NEXT_IRQ` will iterate through the set bits.

If `PIC_STATUS` is zero, then reading from `PIC_NEXT_IRQ` will return zero. When IRQ #0 is enabled, this causes a read result of zero to be ambiguous: it can mean that `PIC_STATUS` is zero, or it can mean that the least significant bit of `PIC_STATUS` is set.

#### `PIC_ENABLE`

`PIC_ENABLE` is the bitmask of enabled IRQs; software sets the bits of the IRQs it cares about. Writing to it also clears, from `PIC_STATUS`, every IRQ that the write disables:

```c
uint19_t PIC_ENABLE = 0; // Bits 19 - 31 of a write are ignored, and read as zero

void WritePicEnable(uint32_t Value) {
  PIC_ENABLE = Value;
  PIC_STATUS &= PIC_ENABLE;
}
```

An IRQ cleared this way becomes pending again only when its condition next transitions from `false` to `true` while it is enabled; enabling it again does not restore it.

#### `PIC_CLKGT_EN`

|First&nbsp;bit|#&nbsp;Bits|Name|Purpose|
|--:|--:|---|---|
|0|1|`PIC_CLKGT.GATING_ENABLED`|Set to `true` to enable clock gating (when `false`, gating is disabled, i.e. the clock is always running).|
|1|7|Reserved|Writes ignored, reads as zero.|
|8|1|`PIC_CLKGT.FORCE_ACTIVE`|When clock gating is enabled, set to `true` to force the clock to be running. No effect when `PIC_CLKGT.GATING_ENABLED` is `false`, nor when `PIC_CLKGT.HYST` is zero (the clock then runs only in cycles in which some agent accesses the PIC's memory-mapped registers or one of the assorted other events happens).|
|9|7|Reserved|Writes ignored, reads as zero.|
|16|1|`PIC_CLKGT.ACTIVE`|Read-only. Reads as `true` if the local RISCV NC / E clock is running, `false` otherwise. The local RISCV NC / E will always observe `true`; it is only other agents who are able to observe `false`.|
|17|15|Reserved|Writes ignored, reads as zero.|

#### `PIC_CLKGT_HYST`

|First&nbsp;bit|#&nbsp;Bits|Name|Purpose|
|--:|--:|---|---|
|0|7|`PIC_CLKGT.HYST`|The number of cycles for which the clock should remain running after an interesting event|
|7|25|Reserved|Writes ignored, reads as zero|

#### `PIC_STREAM_IRQ_TYPE`

There are eight copies of this register; `PIC_STREAM_IRQ_TYPE[0]` through `PIC_STREAM_IRQ_TYPE[3]` correspond to NoC Overlay streams 0 through 3, whereas `PIC_STREAM_IRQ_TYPE[4]` through `PIC_STREAM_IRQ_TYPE[7]` correspond to streams 8 through 11. Other stream numbers are not able to raise IRQs.

|First&nbsp;bit|#&nbsp;Bits|Name|Purpose|
|--:|--:|---|---|
|0|1|Phase start|If `true`, when the corresponding stream starts a phase, an IRQ is raised|
|1|1|Phase end|If `true`, when the corresponding stream ends a phase, an IRQ is raised|
|2|30|Reserved|Writes ignored, reads as zero|

Note that `PIC_ENABLE.Bit[i]` needs to be set in addition to `PIC_STREAM_IRQ_TYPE[i]`.

## Blackhole

The PIC (programmable interrupt controller) can:
* Track 32 different software IRQs, which software can atomically raise and/or clear.
* Track 4 different hardware IRQs, which hardware can atomically raise, and software can atomically clear.
* Interrupt RISCV B and/or RISCV NC in response to an IRQ, with the `pc` of the interrupt handler configurable per IRQ.

> [!TIP]
> Blackhole features three different styles of PIC: this page describes the PIC found in Tensix tiles, then Ethernet tiles have a different style of PIC, and L2CPU tiles have yet another style of PIC. All three are substantially different to the PIC found in Wormhole.

### Software IRQs

Each of the 32 software IRQs has a 32-bit MMIO register associated with it, `SW_INT[i]`, and software IRQ `i` is raised while `SW_INT[i]` is non-zero:

```c
uint32_t SW_INT[32]; // Initially zero

void WriteSwInt(uint32_t i, uint32_t Value) {
  SW_INT[i] = Value; // A non-zero value raises the IRQ, zero clears it
}

uint32_t ReadSwInt(uint32_t i) {
  uint32_t Value = SW_INT[i];
  SW_INT[i] = 0; // Atomically with the read, so the IRQ is cleared
  return Value;
}
```

Software can assign any purpose to the 32 software IRQs, and assign any meaning to the non-zero values. Alternatively, it can ignore the concept of interrupts entirely and instead use these MMIO addresses as atomic single-slot queues.

### Hardware IRQs

The four hardware IRQs are:

|Index|Raised by|
|--:|---|
|0|NoC Overlay when [`STREAM_BLOB_AUTO_CFG_DONE_REG_INDEX`](../WormholeB0/NoC/Overlay/LoadConfigurationFromL1.md) non-zero|
|1|NoC #0 NIU when any `NIU_MST_REQS_OUTSTANDING_ID(i)` counter changes from positive to zero ([subject to appropriate NIU configuration](../BlackholeA0/NoC/Interrupts.md))|
|2|NoC #1 NIU when any `NIU_MST_REQS_OUTSTANDING_ID(i)` counter changes from positive to zero ([subject to appropriate NIU configuration](../BlackholeA0/NoC/Interrupts.md))|
|3|The watchdog timer (`RISCV_DEBUG_REG_WDT` and its [control bits](../WormholeB0/EthernetTile/CycleCounters.md#the-32-bit-counter)), while bit 2 of `RISCV_DEBUG_REG_WDT_CNTL` is set, or while bit 1 of `RISCV_DEBUG_REG_WDT_CNTL` is set and `RISCV_DEBUG_REG_WDT_STATUS` reads `1`, or the tile's ECC and parity checking, when it detects an error: a single-bit or double-bit error on any L1 access that reads the stored data (a read, partial write or atomic by a RISCV core, the Tensix coprocessor or the NoC, or the ECC scrubber's own accesses), a parity error in a RISCV core's local data memory or instruction memory, or a parity or ECC error in a NoC NIU (in all cases subject to appropriate configuration)|

Each of these hardware IRQs has a 32-bit MMIO register associated with it, `HW_INT[i]`: reading from it returns `1` while the IRQ is raised and `0` otherwise, and writes to it are ignored.

Each hardware IRQ has a different way of clearing it, which will involve software addressing the underlying reason for the hardware IRQ having been raised.

> [!CAUTION]
> Due to a hardware bug, the ECC scrubber's row counter wraps after row 4095 rather than after row 3071, the last populated row, so the scrubber also reads rows 3072 to 4095, which have no memory behind them, and reports false single-bit and double-bit errors from them on every Tensix tile. Row `r` is the 512 bytes of L1 at addresses `r * 512` to `r * 512 + 511`, so rows 3072 to 4095 are addresses `0x180000` to `0x1FFFFF`, and a NoC read of those addresses reports the same false errors. A handler for hardware IRQ 3 should therefore ignore errors whose row is 3072 or above.

> [!CAUTION]
> Due to a hardware bug, after a cold boot an L1 error can be logged at the wrong location. Each row is 32 words of 16 bytes, one per bank: word `w` of row `r` is at address `r * 512 + w * 16`. Partial writes, atomics and the ECC scrubber read the word they access through a path that keeps one error flag per word position, and these flags have no reset, so after power-on some of them are set; chip resets and warm reboots leave them as they are. While any flag is set, an error in a word whose position is above the lowest set flag's is logged at that flag's position instead, in the row its bank last accessed: usually a word being written, in a populated row. A false error from rows 3072 to 4095 then looks like an error in a populated row, which the check above can't recognize. The first error detected on that path clears all 32 flags, for example from a partial write into row 3072 or above, or from the ECC scrubber reaching row 3072. Software can therefore clear them before enabling hardware IRQ 3 by storing 4 bytes into each of the 32 words of row 3072 (addresses `0x180000` to `0x1801F0`, in steps of 16 bytes); one store that detects an error is enough, and storing into every word leaves margin. An aligned 16-byte write doesn't clear them, because it doesn't read the word first.

> [!CAUTION]
> An L1 error raises hardware IRQ 3, and is counted, only if it is in a different word from the last error logged. So when only double-bit errors raise IRQ 3, a double-bit error in a word that has already logged a single-bit error raises nothing and isn't counted, and the corruption goes unreported. Setting bit 20 of `RISCV_DEBUG_REG_ECC_CTRL` (`0xFFB1_21D0`) makes every L1 error of an enabled kind raise IRQ 3, wherever it is. It doesn't enable single-bit or double-bit errors by itself, and it doesn't change what is counted or logged, so that double-bit error still leaves the double-bit count as it was. The same bit also enables the NoC NIU error interrupts, which still need the NIU to enable those errors.

> [!NOTE]
> A NoC NIU error raises hardware IRQ 3 when the NIU's signal for it turns on: when one of the [NIU's error counters](../BlackholeA0/NoC/MemoryMap.md#niu-error-counters) becomes non-zero while its enable bit in [`NIU_CFG_0`](../BlackholeA0/NoC/MemoryMap.md#niu_cfg_0) is set (bits 9 to 11), or when that bit is set while the counter is already non-zero. Either of the tile's two NIUs can do this. Bits 21, 22 and 23 of `RISCV_DEBUG_REG_ECC_CTRL` enable the three kinds of NIU error (memory parity, single-bit header, double-bit header) for IRQ 3, and bit 20 enables all three. Further errors don't raise IRQ 3 again while the signal stays on, so a handler should clear the NIU's counter (through its `ECC_CTRL`) before it clears IRQ 3 by setting bit 5 of `RISCV_DEBUG_REG_ECC_CTRL`; IRQ 3 stays clear for as long as bit 5 is set. While bits 3:0 of `RISCV_DEBUG_REG_ECC_CTRL` are `4`, bits 0 to 2 of `RISCV_DEBUG_REG_ECC_STATUS` (`0xFFB1_21D4`) show the three signals (memory parity, single-bit header, double-bit header), each the OR of the two NIUs' signals.

### Memory Map

|Name|Address|Software access|Purpose|
|---|---|---|---|
|`BRISC_SW_INT_EN`|`0xFFB1_3000`|Read / write|Bitmask of enabled software IRQs for RISCV B (i.e. which IRQs cause interrupts)|
|`BRISC_HW_INT_EN`|`0xFFB1_3004`|Read / write|Bitmask of enabled hardware IRQs for RISCV B (i.e. which IRQs cause interrupts)|
|`BRISC_INT_NO`|`0xFFB1_3008`|Read only|If RISCV B has been interrupted, the index of the software IRQ responsible for that, or 32 plus the index of the hardware IRQ responsible for that|
|`NCRISC_SW_INT_EN`|`0xFFB1_300C`|Read / write|Bitmask of enabled software IRQs for RISCV NC (i.e. which IRQs cause interrupts)|
|`NCRISC_HW_INT_EN`|`0xFFB1_3010`|Read / write|Bitmask of enabled hardware IRQs for RISCV NC (i.e. which IRQs cause interrupts)|
|`NCRISC_INT_NO`|`0xFFB1_3014`|Read only|If RISCV NC has been interrupted, the index of the software IRQ responsible for that, or 32 plus the index of the hardware IRQ responsible for that|
|`SW_INT[i]`|<code>0xFFB1_3018&nbsp;+&nbsp;i*4</code><br/>(for `0 ≤ i < 32`)|Read / write|One 32-bit register per software IRQ, used to raise or query/clear the IRQ|
|`HW_INT[i]`|<code>0xFFB1_3098&nbsp;+&nbsp;i*4</code><br/>(for `0 ≤ i < 4`)|Read only|One 32-bit register per hardware IRQ, used to query the IRQ|
|`SW_INT_PC[i]`|<code>0xFFB1_30A8&nbsp;+&nbsp;i*4</code><br/>(for `0 ≤ i < 32`)|Read / write|One 32-bit register per software IRQ, containing the `pc` of the interrupt handler|
|`HW_INT_PC[i]`|<code>0xFFB1_3128&nbsp;+&nbsp;i*4</code><br/>(for `0 ≤ i < 4`)|Read / write|One 32-bit register per hardware IRQ, containing the `pc` of the interrupt handler|

### Interrupt handlers

If an IRQ is raised, and the relevant bit of `BRISC_SW_INT_EN` or `BRISC_HW_INT_EN` is set, then RISCV B will be interrupted (unless it is already running an interrupt handler). The current `pc` will be saved to an internal register within RISCV B, and then `pc` will be set to the relevant entry of `SW_INT_PC` or `HW_INT_PC`. The interrupt handler is expected to:
1. Save any other RISCV execution state which it intends to modify (for example by decrementing `sp` and then storing to the newly allocated stack space).
2. If the same handler is configured to handle multiple different IRQs, read from `BRISC_INT_NO` to determine which IRQ the handler was invoked for. Note that hardware will hold the value of `BRISC_INT_NO` constant for the duration of the interrupt handler.
3. Read from the appropriate `SW_INT[i]` or `HW_INT[i]`, and if the result is non-zero, handle the IRQ. Note that the result can be zero if the IRQ was cleared _after_ the interrupt handler was invoked but _before_ the handler had time to read from `SW_INT[i]` or `HW_INT[i]`. The handler is free to read from other `SW_INT[j]` or `HW_INT[j]` if it has reason to believe that they might be raised, and if so, it should handle IRQs when such a read returns a non-zero value.
4. Restore any modified RISCV execution state.
5. Execute an `mret` instruction.

The same applies to RISCV NC, just using `NCRISC_SW_INT_EN` and `NCRISC_HW_INT_EN` and `NCRISC_INT_NO`.

If a particular IRQ is enabled for both RISCV B and RISCV NC, then raising that IRQ can potentially invoke the same interrupt handler on both RISCV B and RISCV NC. Whichever one reads from `SW_INT[i]` or `HW_INT[i]` first will observe a non-zero value and get the chance to handle the IRQ.

Interrupt handlers do not nest: once one has been invoked, another will not be invoked until the previous one executes `mret`. When there are multiple enabled raised IRQs, fair round-robin arbitration is used to choose which handler to invoke.

Soft reset does not end an interrupt handler. If RISCV B is put in soft reset while it is running an interrupt handler, `BRISC_INT_NO` keeps its value, and as soon as RISCV B leaves soft reset it is interrupted again, with `pc` set to the relevant entry of `SW_INT_PC` or `HW_INT_PC`. Soft reset does clear `BRISC_SW_INT_EN` and `BRISC_HW_INT_EN`, which then read as zero and ignore writes for as long as RISCV B is held in soft reset, but it leaves `SW_INT_PC` and `HW_INT_PC` unchanged, so setting that entry to the address of code that executes `mret` before releasing RISCV B from soft reset lets it return from the handler and continue from its reset `pc` without being interrupted again. The same applies to RISCV NC, with its own soft reset, `NCRISC_INT_NO`, `NCRISC_SW_INT_EN` and `NCRISC_HW_INT_EN`.

> [!CAUTION]
> Due to a hardware bug, interrupt handlers cannot write to CSRs: `csrrw` / `csrrs` / `csrrc` / `csrrwi` / `csrrsi` / `csrrci` instructions can be used by a handler to _read_ from CSRs, but cannot write to CSRs. The exceptions are `mhpmevent3`, `mhpmevent4` and `mcountinhibit`, which a handler cannot access at all: any CSR instruction naming one of them, a read included, is `UndefinedBehavior` (in practice it never completes, so the handler hangs). The performance counters themselves (`mhpmcounter3`, `mhpmcounter4` and their high halves) can be read.

> [!CAUTION]
> Due to a hardware bug, an `mret` can be skipped: if the branch predictor holds an entry that matches the address of the `mret` and predicts it taken, the `mret` is treated as a mispredicted non-branch instruction and execution continues at the following instruction, still inside the interrupt handler. Following the `mret` with a jump back to it (for example `1: mret; j 1b`) avoids this: the first attempt removes the predictor entry, so the second `mret` returns.

## Quasar

On Quasar, each RISCV T core of each Tensix coprocessor has a PIC of its own, which can interrupt the core in response to 4 software IRQs and 15 hardware IRQs. Its registers are among the coprocessor's [local registers](TensixCoprocessor/LocalRegisters.md#pic-registers): RISCV T<sub>c</sub>'s are at `0x0080_0400 + 0x100 * c`, with `SW_INT_ENABLE`, `HW_INT_ENABLE`, `INT_NUMBER`, `SW_INT_TRIGGER`, `HW_INT_STATUS`, `HW_INT_CONFIG`, the handler addresses `SW_IVT[i]` and `HW_IVT[j]`, and `EXTRA[j]`.

### Interrupt handlers

While software IRQ `i` is pending and bit `i` of `SW_INT_ENABLE` is set, or hardware IRQ `j` is pending and bit `j` of `HW_INT_ENABLE` is set, the core is interrupted, as on Blackhole: its `pc` is saved within the core and set to `SW_IVT[i]` or `HW_IVT[j]`. While the handler runs, `INT_NUMBER` reads `i` for software IRQ `i` and `4 + j` for hardware IRQ `j`; outside a handler it reads 0. Handlers do not nest: the next one is invoked only after the current one executes `mret`, and when several enabled IRQs are pending they are taken one at a time, in round-robin order.

The handler must clear its IRQ before `mret`, by reading `SW_INT_TRIGGER` for a software IRQ or `HW_INT_STATUS` for a hardware one. That read returns every pending IRQ of its kind, and clears only the one whose handler is running. A handler that returns without that read is invoked again for the same IRQ straight after its `mret`.

Putting RISCV T<sub>c</sub> into [soft reset](SoftReset.md#quasar) clears its `SW_INT_ENABLE`, `HW_INT_ENABLE` and `HW_INT_CONFIG`, which then read as zero and ignore stores for as long as it is held; its handler addresses `SW_IVT[i]` and `HW_IVT[j]` keep their values.

### Software IRQs

Writing `SW_INT_TRIGGER` makes software IRQ `i` pending for each bit `i` that is written as 1 and is set in `SW_INT_ENABLE`. A bit written as 1 while its enable is clear is dropped: setting the enable afterwards doesn't make that IRQ pending.

### Hardware IRQs

Each hardware IRQ becomes pending when its source turns on while bit `j` of `HW_INT_ENABLE` is set. One that turns on while that bit is clear is not delivered when the bit is later set. Bit 3 of `HW_INT_CONFIG` must be left clear: with it set, a single error report kept interrupting the core after every `mret`, so that the core made no other progress. Setting it is `UndefinedBehavior`, and what the other bits of `HW_INT_CONFIG` do is not described here.

|Index|Raised by|
|--:|---|
|0|A Tensix instruction that the core pushed being taken from its thread's instruction buffer; `EXTRA[0]` then holds the core's `pc` at that time, which can be a few instructions past the push|
|3|An [error report](#error-reports)|
|8|The [watchdog timer](#watchdog-timer)|
|9|A configuration write that a [watchpoint](TensixCoprocessor/BackendConfiguration.md#special-cases) covers|
|Others|Not described here|

### Watchdog timer

Each Tensix coprocessor has one watchdog timer, whose interrupt is hardware IRQ 8 of all four of its RISCV T cores' PICs. Its registers:

|Address|Name|Reset|Contents|
|---|---|---|---|
|`0x0080_00C0`|`WATCHDOG_TIMER`|`0xFFFF_FFFF`|The counter|
|`0x0080_00C4`|`WDT_CNTL`|`0`|Bit 0: count; bit 1: interrupt on expiry; bit 2: interrupt now|
|`0x0080_00C8`|`WDT_STATUS`|`0`|Bit 0: expired|

A store of a nonzero value to `WATCHDOG_TIMER` sets the counter to it and clears `WDT_STATUS`; a store of 0 changes nothing. While bit 0 of `WDT_CNTL` is set, the counter goes down by one every clock cycle (the cycles that the [wall clock](TensixCoprocessor/LocalRegisters.md#debug-and-control-registers) counts) until it reaches 0, where it stays; with the bit clear it keeps its value. `WDT_STATUS` reads 1 while the counter is 0 and bit 0 of `WDT_CNTL` is set, so clearing that bit clears it too.

The interrupt is on while `WDT_STATUS` is 1 and bit 1 of `WDT_CNTL` is set, or while bit 2 of `WDT_CNTL` is set. Each time it turns on, it is delivered to every RISCV T core with bit 8 of `HW_INT_ENABLE` set; it is not delivered again until it has turned off, so a handler that does not stop the watchdog (for example by storing a new count to `WATCHDOG_TIMER`) is invoked only once per expiry. Setting bit 1 of `WDT_CNTL` after the counter has reached 0 delivers it at once.

### Error reports

Errors detected in the Tensix coprocessor are reported through hardware IRQ 3 of its RISCV T cores: every one of them with bit 3 of `HW_INT_ENABLE` set is interrupted, not only the core whose instruction caused the error. An error is reported only if its source's bit is set in `ERR_MASK` (`0x0080_02B0`), which is 0 at reset:

|`ERR_MASK` bit|Source|
|--:|---|
|`i`, from 0 to 3|The load and store checks of RISCV T<sub>i</sub>|
|`4 + i`, from 4 to 7|Invalid instructions in thread `i`|
|8|The unpackers and packers|
|11|The Tensix semaphores|
|12|The global semaphores|
|14|The tile counters|
|9, 10, 13|Sources not described here|

`EXTRA[3]` and `ERR_DATA` (`0x0080_02B4`) then describe the error: bits 13 to 8 of `EXTRA[3]` give the block that reported it, and bits 7 to 0 the error within the block.

|Block|Error index|Error|`ERR_DATA`|
|--:|--:|---|---|
|`i`, for RISCV T<sub>i</sub>|31|A load or store failed the core's [stack limit check](BabyRISCV/InstructionSet.md#quasar)|The failing instruction's `pc`|
|`i`, for RISCV T<sub>i</sub>|40|A load or store failed the core's [address check](BabyRISCV/InstructionSet.md#quasar)|The failing instruction's `pc`|
|`35 - i`, for thread `i`|The instruction's opcode (bits 31 to 24)|RISCV T<sub>i</sub> pushed an instruction whose opcode no Tensix instruction has|The instruction|
|`5 + u`, for unpacker `u` (0 to 2)|0|An unpack whose formats are not a legal pair (`QuasarUnpackPairIsLegal` in the [unpackers' functional model](TensixCoprocessor/Unpackers/README.md#functional-model-of-an-unpack-on-quasar))|0|
|`5 + u`|1|An unpack whose [buffer descriptor](TensixCoprocessor/BufferDescriptors.md) has a nonzero `L1Limit` below its `L1Base`|0|
|`5 + u`|2|An unpack whose buffer descriptor has a tile shape that `TileShapeIsLegal` rejects, or an MX format with the 16x1x1 shape (for a tilize, any shape but 16x16x4)|0|
|`8 + p`, for packer `p` (0 or 1)|0, 1, 2|A pack with the same three faults, in the same order (`QuasarPackPairIsLegal` for the formats)|0|
|12|`SemaphoreError.Kind`|A [Tensix semaphore error](TensixCoprocessor/SyncUnit.md#semaphores), for example 2 for a post to a semaphore that no `SEMINIT` has initialized|`SemaphoreError.Which`|
|13|2|A post to a [global semaphore](GlobalRegisters.md#global-semaphores) that has not been set since reset|`1 << s`, for global semaphore `s`|
|13|3|A get of `n` from a global semaphore that has not been set since reset, whose value is less than `n`|`1 << s`|
|13|4|A post to a global semaphore that would take it past `0xFFFF`|`1 << s`|
|13|5|A get of `n` from a global semaphore whose value is less than `n`|`1 << s`|
|15|0|An update of [tile counter](TensixCoprocessor/SyncUnit.md#tile-counters) `c` that is `UndefinedBehavior`, which sets its error bit|`1 << c`|

Other blocks and errors are not described here.

The other errors in the table are reported once, when they happen: if the source's bit in `ERR_MASK` is clear at that time, the error is lost. Three kinds instead stay reported until software clears their cause, and are delivered once their bit in `ERR_MASK` is set, even if it was clear when the error happened:

|Error|Stays reported until|
|---|---|
|A Tensix semaphore error|A [`SEMINIT`](TensixCoprocessor/SEMINIT.md) clears `SemaphoreError.Valid`|
|A global semaphore error|A store at `o = 0` sets that semaphore|
|A tile counter error|A store to the counter's register 1 resets it|

Such an error interrupts the cores once, not again after each `mret`, and while it stays reported, the errors that are reported once are lost.
