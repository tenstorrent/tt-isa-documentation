# PIC

The PIC (programmable interrupt controller) can:
* Track 32 different software IRQs, which software can atomically raise and/or clear.
* Track 4 different hardware IRQs, which hardware can atomically raise, and software can atomically clear.
* Interrupt RISCV B and/or RISCV NC in response to an IRQ, with the `pc` of the interrupt handler configurable per IRQ.

> [!TIP]
> Blackhole features three different styles of PIC: this page describes the PIC found in Tensix tiles, then Ethernet tiles have a different style of PIC, and L2CPU tiles have yet another style of PIC. All three are substantially different to the PIC found in Wormhole.

## Software IRQs

Each of the 32 software IRQs has a 32-bit MMIO register associated with it, `SW_INT[i]`, and software IRQ `i` is raised while `SW_INT[i]` is non-zero:

```c
uint32_t SW_INT[32]; // Initially zero

void WriteSwInt(unsigned i, uint32_t Value) {
  SW_INT[i] = Value; // A non-zero value raises the IRQ, zero clears it
}

uint32_t ReadSwInt(unsigned i) {
  uint32_t Value = SW_INT[i];
  SW_INT[i] = 0; // Atomically with the read, so the IRQ is cleared
  return Value;
}
```

Software can assign any purpose to the 32 software IRQs, and assign any meaning to the non-zero values. Alternatively, it can ignore the concept of interrupts entirely and instead use these MMIO addresses as atomic single-slot queues.

## Hardware IRQs

The four hardware IRQs are:

|Index|Raised by|
|--:|---|
|0|NoC Overlay when [`STREAM_BLOB_AUTO_CFG_DONE_REG_INDEX`](../NoC/Overlay/LoadConfigurationFromL1.md) non-zero|
|1|NoC #0 NIU when any `NIU_MST_REQS_OUTSTANDING_ID(i)` counter changes from positive to zero ([subject to appropriate NIU configuration](../NoC/Interrupts.md))|
|2|NoC #1 NIU when any `NIU_MST_REQS_OUTSTANDING_ID(i)` counter changes from positive to zero ([subject to appropriate NIU configuration](../NoC/Interrupts.md))|
|3|The watchdog timer (`RISCV_DEBUG_REG_WDT` and its [control bits](../../WormholeB0/EthernetTile/CycleCounters.md#the-32-bit-counter)), while bit 2 of `RISCV_DEBUG_REG_WDT_CNTL` is set, or while bit 1 of `RISCV_DEBUG_REG_WDT_CNTL` is set and `RISCV_DEBUG_REG_WDT_STATUS` reads `1`, or the tile's ECC and parity checking, when it detects an error: a single-bit or double-bit error on any L1 access that reads the stored data (a read, partial write or atomic by a RISCV core, the Tensix coprocessor or the NoC, or the ECC scrubber's own accesses), a parity error in a RISCV core's local data memory or instruction memory, or a parity or ECC error in a NoC NIU (in all cases subject to appropriate configuration)|

Each of these hardware IRQs has a 32-bit MMIO register associated with it, `HW_INT[i]`: reading from it returns `1` while the IRQ is raised and `0` otherwise, and writes to it are ignored.

Each hardware IRQ has a different way of clearing it, which will involve software addressing the underlying reason for the hardware IRQ having been raised.

> [!CAUTION]
> Due to a hardware bug, the ECC scrubber's row counter wraps after row 4095 rather than after row 3071, the last populated row, so the scrubber also reads rows 3072 to 4095, which have no memory behind them, and reports false single-bit and double-bit errors from them on every Tensix tile. Row `r` is the 512 bytes of L1 at addresses `r * 512` to `r * 512 + 511`, so rows 3072 to 4095 are addresses `0x180000` to `0x1FFFFF`, and a NoC read of those addresses reports the same false errors. A handler for hardware IRQ 3 should therefore ignore errors whose row is 3072 or above.

> [!CAUTION]
> Due to a hardware bug, after a cold boot an L1 error can be logged at the wrong location. Each row is 32 words of 16 bytes, one per bank: word `w` of row `r` is at address `r * 512 + w * 16`. Partial writes, atomics and the ECC scrubber read the word they access through a path that keeps one error flag per word position, and these flags have no reset, so after power-on some of them are set; chip resets and warm reboots leave them as they are. While any flag is set, an error in a word whose position is above the lowest set flag's is logged at that flag's position instead, in the row its bank last accessed: usually a word being written, in a populated row. A false error from rows 3072 to 4095 then looks like an error in a populated row, which the check above can't recognize. The first error detected on that path clears all 32 flags, for example from a partial write into row 3072 or above, or from the ECC scrubber reaching row 3072. Software can therefore clear them before enabling hardware IRQ 3 by storing 4 bytes into each of the 32 words of row 3072 (addresses `0x180000` to `0x1801F0`, in steps of 16 bytes); one store that detects an error is enough, and storing into every word leaves margin. An aligned 16-byte write doesn't clear them, because it doesn't read the word first.

> [!CAUTION]
> An L1 error raises hardware IRQ 3, and is counted, only if it is in a different word from the last error logged. So when only double-bit errors raise IRQ 3, a double-bit error in a word that has already logged a single-bit error raises nothing and isn't counted, and the corruption goes unreported. Setting bit 20 of `RISCV_DEBUG_REG_ECC_CTRL` (`0xFFB1_21D0`) makes every L1 error of an enabled kind raise IRQ 3, wherever it is. It doesn't enable single-bit or double-bit errors by itself, and it doesn't change what is counted or logged, so that double-bit error still leaves the double-bit count as it was. The same bit also enables the NoC NIU error interrupts, which still need the NIU to enable those errors.

> [!NOTE]
> A NoC NIU error raises hardware IRQ 3 when the NIU's signal for it turns on: when one of the [NIU's error counters](../NoC/MemoryMap.md#niu-error-counters) becomes non-zero while its enable bit in [`NIU_CFG_0`](../NoC/MemoryMap.md#niu_cfg_0) is set (bits 9 to 11), or when that bit is set while the counter is already non-zero. Either of the tile's two NIUs can do this. Bits 21, 22 and 23 of `RISCV_DEBUG_REG_ECC_CTRL` enable the three kinds of NIU error (memory parity, single-bit header, double-bit header) for IRQ 3, and bit 20 enables all three. Further errors don't raise IRQ 3 again while the signal stays on, so a handler should clear the NIU's counter (through its `ECC_CTRL`) before it clears IRQ 3 by setting bit 5 of `RISCV_DEBUG_REG_ECC_CTRL`; IRQ 3 stays clear for as long as bit 5 is set. While bits 3:0 of `RISCV_DEBUG_REG_ECC_CTRL` are `4`, bits 0 to 2 of `RISCV_DEBUG_REG_ECC_STATUS` (`0xFFB1_21D4`) show the three signals (memory parity, single-bit header, double-bit header), each the OR of the two NIUs' signals.

## Memory Map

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

## Interrupt handlers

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
