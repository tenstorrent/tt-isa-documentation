# `SFPMAD` (Vectorized floating-point multiply then add)

**Summary:** Performs lanewise FP32 `VD = VA * VB + VC`, or on Blackhole and Quasar `VD = ±(VA * VB) ± VC`. In some modes, the `VA` and/or `VD` indices from the instruction bits are ignored, and instead come from the low four bits of `LReg[7]` (which allows these bits to potentially differ between lanes).

**Backend execution unit:** [Vector Unit (SFPU)](VectorUnit.md), MAD sub-unit

Quasar computes as Blackhole does, except that a product whose exponent overflows, added to an infinity of the opposite sign, gives NaN.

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
if (TTArchitecture == Wormhole && (Mod1 & 3) != 0) { // Reserved instruction modifiers on Wormhole
  NonContractualBehavior();
  Mod1 &= ~3; // Current silicon behavior (not architecturally guaranteed)
}
lanewise {
  if (VD < 12 || LaneConfig[Lane].DISABLE_BACKDOOR_LOAD) {
    if (LaneEnabled) {
      uint32_t va = (Mod1 & SFPMAD_MOD1_INDIRECT_VA) != 0 ? LReg[7].u32 & 15 : VA;
      uint32_t a = LReg[va].u32;
      uint32_t b = LReg[VB].u32;
      uint32_t c = LReg[VC].u32;
      if ((Mod1 & SFPMAD_MOD1_NEGATE_VA) != 0) { a ^= 0x80000000; } // Never set on Wormhole
      if ((Mod1 & SFPMAD_MOD1_NEGATE_VC) != 0) { c ^= 0x80000000; } // Never set on Wormhole
      uint32_t d = MAD(a, b, c, false); // compute a * b + c
      uint32_t vd;
      if ((Mod1 & SFPMAD_MOD1_INDIRECT_VD) != 0 && VD != 16) {
        vd = LReg[7].u32 & 15;
      } else {
        vd = VD;
      }
      if (vd < 8 || vd == 16) {
        LReg[vd].u32 = d;
      }
      if (TTArchitecture == Blackhole && vd < 8) {
        LateWrittenNext = 1u << vd; // See "Late writes" in VectorUnit.md
      }
    }
  }
}
```

Supporting definitions:

```c
#define SFPMAD_MOD1_NEGATE_VA 1 // Not on Wormhole
#define SFPMAD_MOD1_NEGATE_VC 2 // Not on Wormhole
#define SFPMAD_MOD1_INDIRECT_VA 4
#define SFPMAD_MOD1_INDIRECT_VD 8
```

`MAD` is defined in [Vector Unit MAD arithmetic](VectorUnitMAD.md#functional-model).

## IEEE754 conformance / divergence

Denormal inputs are treated as if they were zero.

If any input is NaN or ±Infinity, then the result will be NaN or ±Infinity, following the usual IEEE754 rules. If a NaN is emitted, then on Wormhole the least significant bit of the mantissa is guaranteed to be set; other bits of the mantissa might or might not be set, and the sign bit might or might not be set. On Blackhole and Quasar, it is always the canonical NaN with bit pattern `0x7fc00000`.

The multiply and the add are _partially_ fused, but not _completely_ fused: the result of the multiplication is kept in higher precision than FP32, but is not kept in the infinite precision required to be a completely fused operation. A single rounding step is performed, with the rounding mode always round to nearest with ties to even. If multiplying by one or adding zero, then the partially fused operation is equivalent to a standalone add or standalone multiply (handling of denormals, and on Wormhole of negative zero, notwithstanding).

On Wormhole, if the output (before rounding) is denormal or negative zero, it'll be flushed to positive zero. On Blackhole and Quasar, if the output (after rounding) is denormal, it'll be flushed to sign-preserved zero.

On Blackhole and Quasar, a finite product whose exponent overflows (`ExpA + ExpB - 127` reaches 255, in [`MAD`](VectorUnitMAD.md#functional-model)) counts as an infinity, so the result is that infinity even where `VA * VB + VC` is finite. On Quasar, added to an infinity of the opposite sign, it gives NaN (on Blackhole, that infinity).

[Vector Unit MAD arithmetic](VectorUnitMAD.md) gives the exact arithmetic, bit for bit.

## Instruction scheduling

On Blackhole, `SFPMAD` requires two cycles to compute its result, and on Wormhole and Quasar it writes its result a cycle late. These rules cover the next Vector Unit (SFPU) instruction after it, from any thread: one with no other Vector Unit instruction issued between them, as [`IssuedAfter`](WaitGate.md#instruction-history) orders them. A Tensix `NOP` or other instruction for another unit between them doesn't count:

| Situation | Chips | Result | Avoided by |
|---|---|---|---|
| It reads a location the `SFPMAD` writes | Wormhole | No stall: it reads the old value, so what it computes from that location is `UnpredictableValue()` | A Vector Unit (SFPU) instruction between them that accesses none of the locations the `SFPMAD` writes, e.g. an [`SFPNOP`](SFPNOP.md) |
| It reads an `LReg` the `SFPMAD` writes | Blackhole, Quasar | The thread stalls for one cycle, and the read gets the new value | Nothing needed |
| The `SFPMAD` uses `SFPMAD_MOD1_INDIRECT_VA` | Blackhole | The stall logic assumes that the `SFPMAD` reads every `LReg`, which can decrease performance | Nothing needed |
| The `SFPMAD` uses `SFPMAD_MOD1_INDIRECT_VD` | Blackhole, Quasar | The stall logic assumes that the `SFPMAD` writes every `LReg` (on Quasar, every one of `LReg[0]` through `LReg[7]`), which can decrease performance | Nothing needed |
| The `SFPMAD` is part of an [`SFPLOADMACRO`](SFPLOADMACRO.md) sequence, and the instruction consumes its output | Blackhole | No stall: what it computes from that output is `UnpredictableValue()` | A gap of at least one cycle between them |
| [`SFPLOADMACRO`](SFPLOADMACRO.md#what-quasars-sub-units-execute) schedules the `SFPMAD` | Quasar | No stall: the instruction reads the old value of the `LReg` the `SFPMAD` writes, and its own write to that `LReg` replaces the `SFPMAD`'s | Nothing needed |
| It reads an `LReg` the `SFPMAD` writes, in a way the table below lists | Blackhole, Quasar | No stall, due to a hardware bug: what it computes from that `LReg` is `UnpredictableValue()` (on Quasar, that `LReg` is `UnpredictableValue()` in every lane) | A Vector Unit (SFPU) instruction between them that accesses none of the `LReg`s the `SFPMAD` writes, e.g. an [`SFPNOP`](SFPNOP.md) |

The other instructions which write their result a cycle late follow the same rules: [`SFPLUT`](SFPLUT.md), [`SFPLUTFP32`](SFPLUTFP32.md), [`SFPMULI`](SFPMULI.md), [`SFPADDI`](SFPADDI.md), [`SFPMUL24`](SFPMUL24.md) (Blackhole, Quasar), [`SFPADD`](SFPADD.md) and [`SFPMUL`](SFPMUL.md).

On Blackhole, which reads and late writes of each instruction the stall logic sees is in the [Vector Unit's table](VectorUnit.md#automatic-stalling-blackhole).

On Quasar, the rows below on reads the stalling misses and on writes of half an `LReg` are also a function over the instruction history, [`LRegAfterLateWrite`](VectorUnit.md#instruction-scheduling).

> [!CAUTION]
> The reads the automatic stalling does not see:
>
> | Instruction | Blackhole | Quasar |
> |---|---|---|
> | [`SFPAND`](SFPAND.md), [`SFPOR`](SFPOR.md) | With `SFPAND_MOD1_USE_VB` / `SFPOR_MOD1_USE_VB`: the stall logic ignores the modifier, so it thinks they always read `VD` and never `VB` | With bit 0 of `Mod1` set (reserved on Quasar): the read of `VB`, unless `VB` is also `VC` or `VD` |
> | [`SFPARECIP`](SFPARECIP.md) | With `SFPARECIP_MOD1_COND_RECIP`: the stall logic thinks it reads `VD`, whereas it reads `VB` | |
> | [`SFPIADD`](SFPIADD.md) | The read of `VD` | Without `SFPIADD_MOD1_ARG_IMM`: the read of `VD` |
> | [`SFPSHFT`](SFPSHFT.md) | The read of `VD`, unless both `SFPSHFT_MOD1_ARG_IMM` and `SFPSHFT_MOD1_ARG_IMM_USE_VC` are used | The read of `VD`, unless both `SFPSHFT_MOD1_ARG_IMM` and `SFPSHFT_MOD1_ARG_IMM_USE_VC` are used |
> | [`SFPCONFIG`](SFPCONFIG.md) | The read of `LReg[0]` | The read of `LReg[0]` |
> | [`SFPSETEXP`](SFPSETEXP.md), [`SFPSETMAN`](SFPSETMAN.md), [`SFPSETSGN`](SFPSETSGN.md) | The stall logic has `_MOD1_ARG_IMM` backwards: it thinks they read `VD` when it is used (they don't), and misses their read of `VD` when it isn't | Without `_MOD1_ARG_IMM`: the read of `VD` |
> | [`SFPSWAP`](SFPSWAP.md) | Every mode _except_ `SFPSWAP_MOD1_SWAP`: these read `VC` and `VD` during their 1<sup>st</sup> cycle to compare them, and again during their 2<sup>nd</sup> cycle if they need to be swapped; the stall logic misses the 1<sup>st</sup> cycle's reads (it misses them with `SFPSWAP_MOD1_SWAP` too, but that mode uses only the reads of its 2<sup>nd</sup> cycle, which get the late write's value) | The reads of `VC` and `VD` |
> | [`SFPSHFT2`](SFPSHFT2.md) | With `SFPSHFT2_MOD1_SUBVEC_SHFLROR1_AND_COPY4`, `SFPSHFT2_MOD1_SUBVEC_SHFLROR1` or `SFPSHFT2_MOD1_SUBVEC_SHFLSHR1`: the read of `VC` (it misses `SFPSHFT2_MOD1_SUBVEC_SHFLROR1_AND_COPY4`'s reads of `LReg[1]` through `LReg[3]` too, but those get the late write's value). With `SFPSHFT2_MOD1_SHFT_LREG` or `SFPSHFT2_MOD1_SHFT_IMM`: the stall logic thinks it reads `VD`, whereas it reads `VB` (with `SFPSHFT2_MOD1_SHFT_IMM`, `LReg[Imm12 & 15]`) | The reads its page lists |
> | [`SFPNONLINEAR`](SFPNONLINEAR.md) | | With `Mod1` 4, 5, 8, 9, 12 or 13: the read of `VC` |
> | [`SFPLOADI`](SFPLOADI.md#instruction-scheduling) with `SFPLOADI_MOD0_UPPER` or `SFPLOADI_MOD0_LOWER`, [`SFPLOAD`](SFPLOAD.md#instruction-scheduling) with `MOD0_FMT_HI16_ONLY` or `MOD0_FMT_LO16_ONLY` | These write half of `LReg[VD]` and preserve the other half, but if `SFPMAD` wrote the same `LReg`, the half that should be preserved is instead an `UnpredictableValue()` | As their pages say |

A Matrix Unit (FPU) instruction pushed right behind an [`SFPSTORE`](SFPSTORE.md) that this stall holds back can access `Dst` before the `SFPSTORE` does; see [`Dst`](Dst.md#blackhole).

## Performance

Each `SFPMAD` instruction can perform 32 FP32 multiplications and 32 FP32 additions, for 64 FP32 operations total. Running at Wormhole's standard 1 GHz clock rate, this gives 0.064 TFLOP/s (per Vector Unit), and at Blackhole's standard 1.35 GHz, 0.0864 TFLOP/s. To hit this number whilst simultaneously moving data in and out of the Vector Unit (SFPU), [`SFPLOADMACRO`](SFPLOADMACRO.md) needs to be used.
