# `ATCAS` (L1 atomic compare and set)

**Summary:** Block execution of the Tensix thread until a 32-bit field in L1 contains a particular 4-bit value, then atomically change that field to contain a new 4-bit value. The instruction completes execution once the Scalar Unit has received confirmation that the change has been made in L1, at which point the thread's next instruction can execute. Note that the Scalar Unit remains busy for the duration of the instruction, and that repeated requests are made through the ThCon L1 access port until the comparison succeeds, making this a fairly heavyweight instruction - the facilities of the Sync Unit should be used instead where possible.

On Wormhole and Blackhole, this instruction is `UnsupportedFunctionality` and its use is strongly discouraged: it has no known usage.

**Backend execution unit:** [Scalar Unit (ThCon)](ScalarUnit.md)

## Syntax

```c
TT_ATCAS(0, /* u4 */ SetVal, /* u4 */ CmpVal, /* u2 */ Ofs, 0, /* u6 */ AddrReg)
```

On Quasar, the syntax is instead:

```c
TT_ATCAS(/* u4 */ SetVal, /* u4 */ CmpVal, /* u2 */ Ofs, /* u6 */ AddrReg)
```

## Encoding

![](../../Diagrams/Out/Bits32_ATCAS.svg)

## Functional model

```c
if (TTArchitecture <= Blackhole) {
  UnsupportedFunctionality(); // No known usage
}
if (TTArchitecture == Quasar && (Insn.Bits[23:22] != 0 || Insn.Bits[11:6] != 0)) {
  UnsupportedFunctionality();
}
retry:

uint32_t Addr = GPRs[CurrentThread][AddrReg] * 16 + Ofs * 4;
if (Addr >= TENSIX_SRAM_SIZE) { UndefinedBehavior(); } // Address must be in L1 (4 MiB on Quasar)
if (TTArchitecture == Quasar && GPRs[CurrentThread][AddrReg] >= TENSIX_SRAM_SIZE / 16) { UndefinedBehavior(); }
uint32_t* L1Address = (uint32_t*)Addr;

atomic {
  if (*L1Address != CmpVal) {
    goto retry; // Comparison failed
  }
  *L1Address = SetVal;
}
```

## Performance

This section describes Wormhole and Blackhole.

This instruction takes at least 15 cycles to execute, possibly longer if there is L1 access port or bank contention. If the comparison fails, each subsequent attempt takes another 15 (or more) cycles, until the comparison eventually succeeds.
