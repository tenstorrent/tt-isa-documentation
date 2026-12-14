# `SFPMAD` (Vectorized floating-point multiply then add)

**Summary:** Performs lanewise FP32 `VD = VA * VB + VC`, or on Blackhole and Quasar `VD = ±(VA * VB) ± VC`. In some modes, the `VA` and/or `VD` indices from the instruction bits are ignored, and instead come from the low four bits of `LReg[7]` (which allows these bits to potentially differ between lanes).

**Backend execution unit:** [Vector Unit (SFPU)](VectorUnit.md), MAD sub-unit

This document also describes Quasar. Quasar computes as Blackhole does, except that a product whose exponent overflows, added to an infinity of the opposite sign, gives NaN.

> [!TIP]
> Compared to Wormhole, some of the major upgrades to `SFPMAD` in Blackhole are: `SFPMAD_MOD1_NEGATE_VA` and `SFPMAD_MOD1_NEGATE_VC` modifiers, improved edge-case handling of NaNs and of negative zero, and automatic instruction scheduling.

## Syntax

```c
TT_SFPMAD(/* u4 */ VA, /* u4 */ VB, /* u4 */ VC, /* u4 */ VD, /* u4 */ Mod1)
```

## Encoding

![](../../Diagrams/Out/Bits32_SFPMAD.svg)

## Functional model

```c
if (TTArchitecture == Wormhole && (Mod1 & 3)) { // Reserved instruction modifiers on Wormhole
  NonContractualBehavior();
  Mod1 &= ~3; // Current silicon behavior (not architecturally guaranteed)
}
lanewise {
  if (VD < 12 || LaneConfig[Lane].DISABLE_BACKDOOR_LOAD) {
    if (LaneEnabled) {
      unsigned va = Mod1 & SFPMAD_MOD1_INDIRECT_VA ? LReg[7].u32 & 15 : VA;
      uint32_t a = LReg[va].u32;
      uint32_t b = LReg[VB].u32;
      uint32_t c = LReg[VC].u32;
      if (Mod1 & SFPMAD_MOD1_NEGATE_VA) a ^= 0x80000000; // Never set on Wormhole
      if (Mod1 & SFPMAD_MOD1_NEGATE_VC) c ^= 0x80000000; // Never set on Wormhole
      uint32_t d = TTArchitecture == Wormhole ? fma_model_wh(a, b, c) : fma_model_bh(a, b, c); // compute a * b + c
      if (TTArchitecture == Quasar && ProductOverflowMeetsOppositeInfinity(a, b, c)) {
        d = 0x7fc00000;
      }
      unsigned vd;
      if ((Mod1 & SFPMAD_MOD1_INDIRECT_VD) && VD != 16) {
        vd = LReg[7].u32 & 15;
      } else {
        vd = VD;
      }
      if (vd < 8 || vd == 16) {
        LReg[vd].u32 = d;
      }
    }
  }
}
```

Supporting definitions:

```c
#define SFPMAD_MOD1_NEGATE_VA 1 // Blackhole only
#define SFPMAD_MOD1_NEGATE_VC 2 // Blackhole only
#define SFPMAD_MOD1_INDIRECT_VA 4
#define SFPMAD_MOD1_INDIRECT_VD 8

// Whether a and b are finite with ExpA + ExpB - 127 >= 255, and c is an infinity of the sign opposite to a * b's
bool ProductOverflowMeetsOppositeInfinity(uint32_t a, uint32_t b, uint32_t c) {
  uint32_t ExpA = (a >> 23) & 0xff;
  uint32_t ExpB = (b >> 23) & 0xff;
  bool Finite = ExpA != 0xff && ExpB != 0xff;
  return Finite && ExpA + ExpB >= 382 && (c & 0x7fffffff) == 0x7f800000 && ((a ^ b ^ c) >> 31);
}
```

## IEEE754 conformance / divergence

Denormal inputs are treated as if they were zero.

If any input is NaN or ±Infinity, then the result will be NaN or ±Infinity, following the usual IEEE754 rules. If a NaN is emitted, then on Wormhole the least significant bit of the mantissa is guaranteed to be set; other bits of the mantissa might or might not be set, and the sign bit might or might not be set. On Blackhole and Quasar, it is always the canonical NaN with bit pattern `0x7fc00000`.

The multiply and the add are _partially_ fused, but not _completely_ fused: the result of the multiplication is kept in higher precision than FP32, but is not kept in the infinite precision required to be a completely fused operation. A single rounding step is performed, with the rounding mode always round to nearest with ties to even. If multiplying by one or adding zero, then the partially fused operation is equivalent to a standalone add or standalone multiply (handling of denormals, and on Wormhole of negative zero, notwithstanding).

On Wormhole, if the output (before rounding) is denormal or negative zero, it'll be flushed to positive zero. On Blackhole and Quasar, if the output (after rounding) is denormal, it'll be flushed to sign-preserved zero.

On Quasar, a finite product whose exponent overflows counts as an infinity when added to an infinity of the opposite sign, so the result is NaN (on Blackhole, it is that infinity).

A [bit-perfect software model](../../Miscellaneous/FMA/README.md) is provided for anyone either trying to exactly reproduce the hardware behavior or trying to understand exactly where and how it diverges from IEEE754.

## Instruction scheduling

On Wormhole, if `SFPMAD` is used, software must ensure that on the next cycle, the Vector Unit (SFPU) does not execute an instruction which reads from any location written to by the `SFPMAD`. An [`SFPNOP`](SFPNOP.md) instruction can be inserted to ensure this.

On Blackhole, `SFPMAD` requires two cycles to compute its result. If `SFPMAD` is used, hardware will ensure that on the next cycle, the Vector Unit (SFPU) does not execute an instruction which reads from any location written to by the `SFPMAD`. If a thread presents a Vector Unit (SFPU) instruction which wants to read from such a location, then hardware will automatically stall the thread for one cycle. If `SFPMAD_MOD1_INDIRECT_VA` is used, the stalling logic conservatively assumes that `SFPMAD` reads from every `LReg`. Similarly, if `SFPMAD_MOD1_INDIRECT_VD` is used, the stalling logic conservatively assumes that `SFPMAD` writes to every `LReg`. This can lead to decreased performance when these modifiers are used.

> [!CAUTION]
> Automatic stalling does not apply to `SFPMAD` instructions executed as part of an [`SFPLOADMACRO`](../../WormholeB0/TensixTile/TensixCoprocessor/SFPLOADMACRO.md) sequence. When constructing such sequences, software must ensure a gap of at least one cycle between the `SFPMAD` instruction and any instruction consuming the output of `SFPMAD`.

> [!CAUTION]
> Due to hardware bugs, a handful of cases are not detected by the automatic stalling logic:
> * `SFPAND` when `SFPAND_MOD1_USE_VB` is used: the stalling logic ignores `SFPAND_MOD1_USE_VB`, and therefore thinks that `SFPAND` always reads from `VD` and never reads from `VB`.
> * `SFPOR` when `SFPOR_MOD1_USE_VB` is used: the stalling logic ignores `SFPOR_MOD1_USE_VB`, and therefore thinks that `SFPOR` always reads from `VD` and never reads from `VB`.
> * `SFPARECIP` when `SFPARECIP_MOD1_COND_RECIP` is used: the stalling logic thinks that `SFPARECIP` reads from `VD` in this mode, whereas it actually reads from `VB`.
> * `SFPIADD`: the stalling logic does not realize that `SFPIADD` reads from `VD`.
> * `SFPSHFT`: the stalling logic does not realize that `SFPSHFT` reads from `VD`.
> * `SFPCONFIG`: the stalling logic does not realize that `SFPCONFIG` can read from `LReg[0]`.
> * [`SFPSETEXP`](SFPSETEXP.md), [`SFPSETMAN`](SFPSETMAN.md) and [`SFPSETSGN`](SFPSETSGN.md) without their `_MOD1_ARG_IMM` modifier: the stalling logic has the modifier backwards, so it thinks that these instructions read from `VD` when `_MOD1_ARG_IMM` is used (they don't), and doesn't realize that they read from `VD` when it isn't.
> * `SFPSWAP` in all modes _except_ `SFPSWAP_MOD1_SWAP`: these modes read from `VC` and `VD` during their 1<sup>st</sup> cycle to compare them, and then read them _again_ during their 2<sup>nd</sup> cycle if they need to be swapped, but the stalling logic does not realize that any reads are performed during the 1<sup>st</sup> cycle.
> * `SFPSHFT2` when `SFPSHFT2_MOD1_SUBVEC_SHFLROR1_AND_COPY4` or `SFPSHFT2_MOD1_SUBVEC_SHFLROR1` or `SFPSHFT2_MOD1_SUBVEC_SHFLSHR1` are used: the stalling logic does not realize that these modes of `SFPSHFT2` read anything.
> * `SFPSHFT2` when `SFPSHFT2_MOD1_SHFT_LREG` or `SFPSHFT2_MOD1_SHFT_IMM` are used: the stalling logic thinks that these modes of `SFPSHFT2` read from `VD` whereas they actually read from `VB`.
> * [`SFPLOADI`](SFPLOADI.md) with `SFPLOADI_MOD0_UPPER` or `SFPLOADI_MOD0_LOWER`, and [`SFPLOAD`](../../WormholeB0/TensixTile/TensixCoprocessor/SFPLOAD.md) with `MOD0_FMT_HI16_ONLY` or `MOD0_FMT_LO16_ONLY`: these write half of `LReg[VD]` and preserve the other half, but if `SFPMAD` wrote the same `LReg`, the half that should be preserved is instead an `UnpredictableValue()`.
>
> If `SFPMAD` is followed by one of the above cases, with `SFPMAD` writing to a location which is not detected by the automatic stalling logic, software must ensure a gap of at least one cycle between `SFPMAD` and the consuming instruction. An [`SFPNOP`](SFPNOP.md) instruction can be inserted to ensure this.

A Matrix Unit (FPU) instruction pushed right behind an [`SFPSTORE`](../../WormholeB0/TensixTile/TensixCoprocessor/SFPSTORE.md) that this stall holds back can access `Dst` before the `SFPSTORE` does; see [`Dst`](../../WormholeB0/TensixTile/TensixCoprocessor/Dst.md#blackhole).

## Performance

Each `SFPMAD` instruction can perform 32 FP32 multiplications and 32 FP32 additions, for 64 FP32 operations total. Running at Wormhole's standard 1 GHz clock rate, this gives 0.064 TFLOP/s (per Vector Unit), and at Blackhole's standard 1.35 GHz, 0.0864 TFLOP/s. To hit this number whilst simultaneously moving data in and out of the Vector Unit (SFPU), [`SFPLOADMACRO`](../../WormholeB0/TensixTile/TensixCoprocessor/SFPLOADMACRO.md) needs to be used.
