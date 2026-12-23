# `ATSWAP` (L1 128b store at 16b granularity)

**Summary:** Write up to 128 bits from GPRs to L1, using a mask to specify which 16-bit granules get written. The instruction completes execution as soon as the write-request has been sent towards L1, at which point the thread's next instruction can execute. Note that until the write-request subsequently reaches L1, clients other than the Scalar Unit will not observe the write.

On Wormhole and Blackhole, this instruction is `UnsupportedFunctionality` and its use is strongly discouraged: it has no known usage.

**Backend execution unit:** [Scalar Unit (ThCon)](ScalarUnit.md)

## Syntax

```c
TT_ATSWAP(0, /* u8 */ Mask, /* u6 */ DataReg, /* u6 */ AddrReg)
```

There is no syntax to specify `/* u1 */ SingleDataReg`; if a non-zero value is desired for this field, the raw encoding must be used.

On Quasar, the syntax is the same without the leading `0`.

## Encoding

![](../../Diagrams/Out/Bits32_ATSWAP.svg)

On Quasar, bit 22 is not `SingleDataReg`.

## Functional model

The instruction is considered complete once the following happens:
```c
if (TTArchitecture <= Blackhole) {
  UnsupportedFunctionality(); // No known usage
}
if (TTArchitecture == Quasar && (Insn.Bits[23:22] != 0 || Insn.Bits[13:12] != 0 || DataReg.Bits[1:0] != 0)) {
  UnsupportedFunctionality();
}
uint32_t Addr = GPRs[CurrentThread][AddrReg] * 16;
if (Addr >= TENSIX_SRAM_SIZE) { UndefinedBehavior(); } // Address must be in L1 (4 MiB on Quasar)
if (TTArchitecture == Quasar && GPRs[CurrentThread][AddrReg] >= TENSIX_SRAM_SIZE / 16) { UndefinedBehavior(); }
uint16_t* L1Address = (uint16_t*)Addr;

uint16_t ToWrite[8];
if (SingleDataReg) {
  memset(ToWrite, 0, 16);
  memcpy((uint8_t*)ToWrite + (DataReg & 3) * 4, &GPRs[CurrentThread][DataReg], 4);
} else {
  memcpy(ToWrite, &GPRs[CurrentThread][DataReg & 0x3c], 16); // Four consecutive GPRs
}
```
The values from the above are captured, and then at some later point in time, the following happens:
```c
atomic {
  for (unsigned i = 0; i < 8; ++i) {
    if (Mask.Bit[i]) {
      L1Address[i] = ToWrite[i];
    }
  }
}
```
Note that nothing gets written back to `GPRs[CurrentThread][DataReg]` - the "swap" in the instruction name is a misnomer.

## Performance

This section describes Wormhole and Blackhole.

The instruction occupies the Scalar Unit (ThCon) for at least three cycles, possibly longer in the case of contention for GPR reads. However, due to limits on the number of in-flight L1 requests from the Scalar Unit, sustained throughput is (at best) one `ATSWAP` instruction every 12 cycles. The instruction executes as an atomic at the L1 access port; if a mask of `0xff` is used, then a non-atomic store would be more efficient.
