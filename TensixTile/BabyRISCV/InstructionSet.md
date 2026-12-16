# Instruction Set

This document describes Blackhole and Quasar, but for its [summary for compilers](#summary-for-compilers), which covers Wormhole, Blackhole and Quasar. Sections and lists that describe one chip say so.

On Blackhole, the "baby" RISCV cores implement 32-bit RISCV with some extensions:
* RV32I Base Integer Instruction Set, Version 2.1, with three minor caveats:
  * `ebreak` triggers a debug pause, in the same fashion as a hardware breakpoint
  * `ecall` does nothing
  * `fence` is conformant for device input and memory reads and memory writes, but not for all cases of device output
* `M` Extension for Integer Multiplication and Division, Version 2.0
* "Zicsr" Extension for Control and Status Register (CSR) Instructions, Version 2.0
* "Zaamo" Extension for Atomic Memory Operations (part of `A` Extension for Atomic Instructions, Version 2.1)
* "Zba" Extension for Address Generation (part of `B` Extension for Bit Manipulation, Version 1.0.0)
* "Zbb" Extension for Basic Bit Manipulation (part of `B` Extension for Bit Manipulation, Version 1.0.0)
* Miscellaneous additional bit manipulation instructions:
  * `pack` and `brev8` as specified in "Zbkb"
  * `grevi` as specified in Bitmanip 0.94-draft
* `.ttinsn` for efficiently pushing static instructions to the Tensix coprocessor (implemented everywhere, but only useful in babies which actually have Tensix coprocessor instruction push in their address space)
* Some, but not all, of "Zicntr" Extension for Base Counters and Timers, Version 2.0:
  * `cycle` and `instret` are available, but `time` is not
* Some, but not all, of `F` Extension for Single-Precision Floating-Point, Version 2.2:
  * Rounding mode bits are ignored; rounding mode is always RNE (round to nearest, ties to even). This includes `fcvt.w.s` and `fcvt.wu.s`: when software is compiled with the `F` extension enabled, a C cast from `float` to an integer type becomes `fcvt.w.s ..., rtz`, which on this hardware rounds to nearest even instead of truncating (e.g. 2.7 becomes 3, and -2.5 becomes -2).
  * `fflags` and `frm` CSRs are not implemented (though `fcsr` _is_, and contains all the relevant bits)
  * Floating-point instructions never set any of the exception flags in `fcsr`: the flags read back as whatever software last wrote to `fcsr` (zero after reset), whether or not an instruction was inexact, overflowed, or was invalid
  * `fdiv.s` and `fsqrt.s` are not implemented: executing either never completes, and the core hangs
  * `fadd.s` / `fsub.s` / `fmul.s` _are_ implemented, but treat denormal inputs as zero, and flush denormals to zero on output
  * `fmadd.s` / `fmsub.s` / `fnmsub.s` / `fnmadd.s` _will execute_, but treat denormal inputs as zero, and flush denormals to zero on output, [and have semantics somewhere between separate multiply/add and fused multiply/add](../TensixCoprocessor/VectorUnitMAD.md) (i.e. even aside from denormals, they do _not_ conform to the IEEE754 definition of fused multiply/add)
* Some, but not all, of "Zfh" Extension for Half-Precision Floating-Point, Version 1.0:
  * Same caveats as for `F` Extension above (for `.h` instructions as for `.s` instructions)
  * Also a custom CSR bit for switching these instructions to operate on BF16 values rather than FP16 values
* RISCV B and RISCV NC only: `mret` instruction for returning from interrupt handlers (encoded as per Machine-Level ISA, Version 1.13, but privilege levels as described therein are not implemented)
* RISCV T2 only: some, but not all, of `V` Standard Extension for Vector Operations, Version 1.0 (on the other babies, a vector instruction never completes and the core hangs, except `vsetvli`, `vsetivli` and `vsetvl`, which set `vtype` and `vl` as on RISCV T2):
  * Vector registers are 16 bytes wide, maximum element length is 32 bits
  * `vcsr` CSR is not implemented (though `vxsat` and `vxrm` _are_, and contain the relevant bits)
  * The `vta` and `vma` bits of `vtype` are ignored (this is conformant, as execution always has semantics of "undisturbed")
  * No `vill` bit in `vtype`
  * `vsetvli`, `vsetivli` and `vsetvl` with an SEW and LMUL for which the standard would set `vill` (SEW 64, an LMUL of `0b100`, or SEW 32 with an LMUL of 1/8) leave `vl` and `rd` holding `UnpredictableValue`; otherwise they set `vl` and `rd` to the smaller of AVL and VLMAX, with VLMAX computed for 16-byte vector registers
  * `vdiv` / `vdivu` / `vrem` / `vremu` are not implemented (i.e. no integer division / remainder)
  * `vfdiv` / `vfrdiv` / `vfsqrt` / `vfrsqrt7` / `vfrec7` are not implemented (i.e. no floating-point division / square root / reciprocal)
  * Floating-point vector instructions have the same caveats as their scalar equivalents regarding rounding, denormals, and [FMA semantics](../TensixCoprocessor/VectorUnitMAD.md).

## Base Instruction Set

The majority of base instructions do not require any commentary, as they conform to the standard and the standard exactly ties down their semantics. The minor exceptions are `ebreak`, `ecall` and `fence`.

`ecall` does nothing: there are no exceptions or traps.

`ebreak` triggers a debug pause, in the same fashion as a hardware breakpoint. This will pause the RISCV core, and requires some other entity (for example a debugger running on the host) to resume it.

`fence` instructions are specified as having eight mode bits: `PI`, `PO`, `PR`, `PW`, `SI`, `SO`, `SR`, `SW`. The babies ignore these bits, and instead execute all `fence` instructions in the strongest possible manner supported by the hardware. On Blackhole:
* Once a `fence` instruction leaves the frontend, the next instruction will not leave the frontend until the `fence` instruction has retired (though the `DisCsrSync` CSR configuration bit can disable this).
* A `fence` instruction will not enter the Load/Store Unit until the store queue has been drained and all in-flight loads have determined their result value (even if that value hasn't yet been committed to the register file).
* When a `fence` instruction enters the Load/Store Unit, the entire L0 data cache will be flushed.
* As is the case for all memory instructions, `fence` instructions leave the frontend in program order, enter the Load/Store Unit in program order, and retire in program order.

On Quasar, a `fence` instruction waits until the store queue has been drained and all in-flight loads have completed, and invalidates the L0 data cache.

On both, the gap in `fence` semantics is stores: ensuring that the store queue has been drained merely ensures that the write requests have been sent on their way to their final destination - it doesn't ensure that the write requests have actually reached their final destination and been processed. In particular, reordering can still occur between two requests if they target two different memory regions.

## Zicsr

See [CSRs](CSRs.md) for details of the implemented CSRs.

## Zaamo

"Zaamo" provides `amoadd.w`, `amoswap.w`, `amoxor.w`, `amoor.w`, `amoand.w`, `amomin.w`, `amomax.w`, `amominu.w`, and `amomaxu.w` instructions. These instructions can only target the local L1; they cannot be used against MMIO memory locations, nor against the local data RAM (an atomic instruction there is never answered and the core hangs, which is `UndefinedBehavior`), nor against the address space of other tiles (though note that the NoC can be instructed to perform atomic operations on the L1 of remote tiles within the same ASIC). On Quasar, an atomic instruction against any address other than L1 is `UndefinedBehavior`. These instructions have `aq` and `rl` bits; on Blackhole, the exact value of these bits has no effect: the babies always execute these instructions as if both bits were set (which is conformant with the specification, though comes with a slight performance cost).

The `A` Extension for Atomic Instructions, Version 2.1, is comprised of "Zalrsc" and "Zaamo". The babies only implement "Zaamo"; they do _not_ implement "Zalrsc" (i.e. there is no support for load-reserved `lr.w` nor store-conditional `sc.w`). On Quasar, `lr.w` and `sc.w` are `UndefinedBehavior`.

## Bit Manipulation

Quasar's cores implement the same bit manipulation instructions as Blackhole's.

"Zba" provides three instructions: `sh1add`, `sh2add`, and `sh3add`.

"Zbb" provides a variety of bit manipulation instructions: `andn`, `clz`, `cpop`, `ctz`, `max`, `maxu`, `min`, `minu`, `orc.b`, `orn`, `rev8`, `rol`, `ror`, `rori`, `sext.b`, `sext.h`, `xnor`, and `zext.h`.

The `B` Extension for Bit Manipulation, Version 1.0.0, is comprised of "Zba" and "Zbb" and "Zbs". The babies implement "Zba" and "Zbb", but they do not implement "Zbs". The same chapter of the standard defines some additional extensions, which the babies mostly do not implement:
* "Zbc" (carry-less multiplication): not implemented.
* "Zbkb" (cryptography): partially overlaps with "Zbb", so the overlapping instructions are implemented (`rol`, `ror`, `rori`, `andn`, `orn`, `xorn`, `rev8`). Of the remaining instructions, `pack` and `brev8` _are_ implemented, but `packh` and `zip` and `unzip` are _not_.
* "Zbkc" (carry-less multiplication for cryptography): not implemented.
* "Zbkx" (crossbar permutations): not implemented.

The `B` Extension for Bit Manipulation, Version 1.0.0, does _not_ specify a `grevi` instruction. Such an instruction was present in draft versions of the standard (such as Bitmanip 0.94-draft), but did not make it to version 1.0.0 of the standard; the babies implement it as per the draft version. `grevi rd, rs1, shamt` sets `rd` to `GeneralizedReverse(rs1, shamt)`:
```c
uint32_t GeneralizedReverse(uint32_t x, uint5_t shamt) {
  if (shamt & 1)  x = ((x & 0x55555555) << 1) | ((x >> 1) & 0x55555555);
  if (shamt & 2)  x = ((x & 0x33333333) << 2) | ((x >> 2) & 0x33333333);
  if (shamt & 4)  x = ((x & 0x0F0F0F0F) << 4) | ((x >> 4) & 0x0F0F0F0F);
  if (shamt & 8)  x = ((x & 0x00FF00FF) << 8) | ((x >> 8) & 0x00FF00FF);
  if (shamt & 16) x = (x << 16) | (x >> 16);
  return x;
}
```
It provides a superset of the functionality of `rev8` and `brev8`: `rev8` is `grevi` with a `shamt` of 24, and `brev8` is `grevi` with a `shamt` of 7. For the avoidance of doubt, there are some other instructions which didn't make it to version 1.0.0 of the standard, but `grevi` is the only such instruction implemented by the babies.

## `V` Standard Extension for Vector Operations

On Quasar, vector instructions are `UnsupportedFunctionality`, on all four cores. The rest of this section describes Blackhole.

RISCV T2 has some, but not all, of `V` Standard Extension for Vector Operations, Version 1.0. See [camel-cdr's RVV benchmark](https://camel-cdr.github.io/rvv-bench-results/tt_t2/index.html) for performance measurements. Some high-level findings from that benchmark include:
* Most vector instructions suffer from a false dependency bug on the destination register (as if the instruction was masked with undisturbed semantics). This is especially visible when LMUL is 8, as then the dependency is on the entire destination group.
* Fractional LMUL suffers from a false dependency bug (as if LMUL was greater than one), meaning that careful register assignment is required to avoid poor performance when using fractional LMUL.
* LMUL greater than one is handled by splitting an instruction into multiple micro-ops.
* Some instructions are then split _again_ into one micro-op per element.

## Quasar

On Quasar, each Tensix coprocessor has four baby RISCV cores, RISCV T0 through T3, and RISCV T<sub>i</sub> pushes instructions to Tensix thread T<sub>i</sub>. They implement 32-bit RISCV with these extensions:
* RV32I Base Integer Instruction Set, Version 2.1, with the caveats for `ebreak`, `ecall` and `fence` in [base instruction set](#base-instruction-set)
* `M` Extension for Integer Multiplication and Division, Version 2.0
* "Zicsr" Extension for Control and Status Register (CSR) Instructions, Version 2.0; see [CSRs](CSRs.md)
* "Zaamo" Extension for Atomic Memory Operations, for L1 only, without "Zalrsc" (see [Zaamo](#zaamo))
* "Zba" and "Zbb", and the miscellaneous bit manipulation instructions `pack`, `brev8` and `grevi` (see [bit manipulation](#bit-manipulation))
* [`.ttinsn`](PushTensixInstruction.md#ttinsn-instruction-set-extension), which pushes to the core's own Tensix thread
* Some, but not all, of "Zicntr": `cycle` and `instret` are available, but `time` is not
* `F` Extension for Single-Precision Floating-Point, Version 2.2: IEEE 754 arithmetic, with all five rounding modes (static and dynamic), denormals, canonical NaNs and fused multiply-add as the standard specifies, except:
  * `fdiv.s` and `fsqrt.s` are not implemented. Each writes `0x00000000` to its destination register and sets no flags, whatever its operands and rounding mode, which is `NonContractualBehavior`: divide and take square roots in software instead.
  * `fflags` and `frm` CSRs are not implemented (reads return zero, and writes have no effect), though `fcsr` _is_, and contains all the relevant bits
  * `fcvt.w.s` and `fcvt.wu.s` never set the invalid flag (NV): a conversion of a NaN, an infinity or an out-of-range value returns the value the standard specifies and sets no flag at all. Valid conversions set the inexact flag (NX) as the standard specifies.
  * Underflow is detected before rounding, rather than after rounding as the standard requires: a result whose exact value is smaller in magnitude than the smallest normal number, but which rounds to the smallest normal number, sets the underflow flag (UF) here. Results are not affected, nor are any other flags.
  * A `csrr` of `fcsr` immediately after `fadd.s`, `fsub.s`, `fmul.s` or one of the multiply-add instructions does not see the flags that instruction sets; with at least one other instruction between them, it does. Other floating-point instructions set their flags in time for the very next instruction.
  * The rounding mode encodings `0b101` and `0b110`, which the standard reserves, and dynamic rounding with `frm` set to `0b101`, `0b110` or `0b111`, do not raise an exception. Their use is `NonContractualBehavior`: `0b110` rounds to odd, and `0b101` and `0b111` round toward zero.
* "Zfh" Extension for Half-Precision Floating-Point, Version 1.0, with the same caveats as for `F` (for `.h` instructions as for `.s` instructions). As `fdiv.h` and `fsqrt.h` write `0x00000000`, which is not a NaN-boxed half-precision value, a subsequent `.h` instruction reading that register sees the canonical NaN.
* "Zfbfmin" Extension for Scalar BF16 Converts, Version 1.0, with the same caveats as for `F` regarding flags
* Vector instructions are `UnsupportedFunctionality` (see [`V`](#v-standard-extension-for-vector-operations))

The cores do not implement `D`, `Q`, `C`, "Zbs" (though [`misa`](CSRs.md) has its `B` bit set), "Zbc" or "Zifencei" (`fence.i` executes as `fence` does, which is `NonContractualBehavior`). The compressed instruction encoding space is used by `.ttinsn` instead.

The cores cannot fault: there are no exceptions or traps. An instruction which the cores do not implement is `UndefinedBehavior`.

Misaligned memory accesses do not fault either, and are handled as on Blackhole, which is `NonContractualBehavior`:
* A misaligned load (`lh`, `lhu`, `lw`, `flw`) reads from its address rounded down to a multiple of its size.
* A misaligned atomic reads and writes the 4 bytes at its address rounded down to a multiple of 4.
* A misaligned store (`sh`, `sw`, `fsw`) of `N` bytes to address `A` writes those of the bytes `A` to `A + N - 1` that lie within the aligned 16-byte block of L1 containing `A` (within the aligned 4-byte word containing `A` for the local data RAM), and the byte at address `X` receives byte `X % N` of the value, as an aligned store would place it. Bytes past the end of the block or word are not written.

Misaligned accesses to any other address are `UndefinedBehavior`.

Every load and store (but not atomic instructions) also passes through two checks within the core, each of which can be turned off in [`cfg1`](CSRs.md):
* The stack limit check: a load or store whose base register is `x2` (`sp`) fails if its address is below the stack limit, the register `DBG_TRISC_STACK_LIMIT` at address `0x0080_0254`, which all four cores share and which is `0xFFFF` at reset. The stack should therefore be placed at addresses of `0x1_0000` and above (the local data RAM is), or the limit lowered, or the check turned off.
* The address check: a load or store fails if its address lies outside the core's two configurable windows of L1 and outside the tile's ranges of memory-mapped registers. At reset, the windows cover all of L1.

The address checked is the address the instruction computes, before a misaligned access is rounded down. A load or store that fails either check never leaves the core: a store writes nothing, and a load writes zero to its destination register (`0xFFFF_0000` for `flh`, the NaN-boxed zero), and execution continues. The instruction's `pc` is recorded in a [CSR](CSRs.md).

## Summary for compilers

What a compiler or other toolchain needs to know about each architecture's baby RISCV cores, with links to the details:

||Wormhole|Blackhole|Quasar|
|---|---|---|---|
|**Standard extensions**|RV32IM ([details](README.md#instruction-set))|RV32IM, "Zicsr", "Zaamo", "Zba", "Zbb", and parts of "Zicntr", `F` and "Zfh" ([details](#instruction-set)); RISCV T2 also has part of `V`|RV32IMF, "Zicsr", "Zaamo", "Zba", "Zbb", "Zfh", "Zfbfmin", and part of "Zicntr" ([details](#quasar))|
|**Closest `-march`**|`rv32im`|`rv32im_zicsr_zaamo_zba_zbb`, and `f_zfh` only within the limits below|`rv32imf_zicsr_zaamo_zba_zbb_zfh_zfbfmin`, within the limits below|
|**Other instructions**|[`.ttinsn`](PushTensixInstruction.md#ttinsn-instruction-set-extension)|`.ttinsn`, `pack`, `brev8` and `grevi` ([details](#bit-manipulation))|As Blackhole|
|**Compressed instructions (`C`)**|Not implemented: `.ttinsn` uses their encoding space|As Wormhole|As Wormhole|
|**Exceptions and traps**|None: an instruction the cores do not implement is `UndefinedBehavior`, rather than something a trap handler could emulate|As Wormhole|As Wormhole|
|**`ecall` and `ebreak`**|Both trigger a debug pause|`ebreak` triggers a debug pause, and `ecall` does nothing|As Blackhole|
|**`fence`**|Executes as if it were `nop`|Mode bits ignored; ordering as strong as the hardware can give, though not for all device output ([details](#base-instruction-set))|As Blackhole ([details](#base-instruction-set))|
|**`fence.i`**|Not implemented|Executes as `fence` does (`NonContractualBehavior`)|As Blackhole|
|**Misaligned loads and stores**|No fault: rounded down to an aligned address (`NonContractualBehavior`)|No fault: loads rounded down, stores written within an aligned block (`NonContractualBehavior`; [details](README.md#loadstore-unit-1))|As Blackhole ([details](#quasar))|
|**Atomics**|None|"Zaamo", against L1 only; no `lr.w` or `sc.w`|As Blackhole|
|**Floating-point arithmetic**|None|Not IEEE 754: `fdiv` and `fsqrt` hang the core; the rounding mode is ignored and always RNE; no exception flags are ever set; add, multiply and multiply-add flush denormals to zero, and multiply-add is not fused|IEEE 754, except that `fdiv` and `fsqrt` write zero, `fcvt.w` and `fcvt.wu` never set the invalid flag, and underflow is detected before rounding|
|**Floating-point CSRs**|None|`fcsr` only; no `fflags` or `frm`|As Blackhole|
|**`mhartid`**|No CSRs|Always zero|The core's index, 0 to 3|

For code generation, this means:
* On Blackhole and Quasar, a compiler with `F` or "Zfh" enabled must not emit `fdiv.s`, `fsqrt.s`, `fdiv.h` or `fsqrt.h`, and should call software routines instead.
* On Blackhole and Quasar, the pseudo-instructions `frflags`, `fsflags`, `fsflagsi`, `frrm`, `fsrm` and `fsrmi` access `fflags` or `frm`, which do not exist: use `frcsr` and `fscsr` (`fcsr` holds the flags in bits 4 through 0 and the rounding mode in bits 7 through 5).
* On Blackhole, a C cast from `float` to an integer type compiled as `fcvt.w.s ..., rtz` rounds to nearest even instead of truncating.
* On Quasar, a load or store through `sp` below the stack limit (`0xFFFF` at reset) is dropped: a store writes nothing and a load returns zero (see [the stack limit check](#quasar)).
* On every architecture, nothing traps, so an unimplemented instruction cannot be emulated, and a misaligned access cannot be split up by a trap handler: the compiler must not emit either.
