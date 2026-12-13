# `SFPMULI` (Vectorized floating-point multiply using BF16 immediate)

**Summary:** Performs lanewise FP32 `VD *= BF16ToFP32(Imm16)`, or on Blackhole `VD = ±VD * BF16ToFP32(Imm16) + 0`. On Blackhole, the embedded `+ 0` causes negative zero to become positive zero.

**Backend execution unit:** [Vector Unit (SFPU)](VectorUnit.md), MAD sub-unit

This document also describes Quasar. On Quasar, a zero result keeps the sign of the product, `Mod1` can also take `VD`'s value from `LReg[LReg[7] & 15]`, and negating `VD` is a reserved modifier.

## Syntax

```c
TT_SFPMULI(/* u16 */ Imm16, /* u4 */ VD, /* u4 */ Mod1)
```

## Encoding

![](../../../Diagrams/Out/Bits32_SFPMULI.svg)

## Functional model

```c
uint4_t ReservedMod1 = TTArchitecture == Wormhole ? 7 : TTArchitecture == Blackhole ? 5 : 3;
if (Mod1 & ReservedMod1) { // Reserved instruction modifiers
  NonContractualBehavior();
  // Current silicon behavior (not architecturally guaranteed); on Quasar, SFPMAD_MOD1_NEGATE_VC still negates
  Mod1 &= ~(TTArchitecture == Quasar ? 1 : ReservedMod1);
}
lanewise {
  if (VD < 12 || LaneConfig[Lane].DISABLE_BACKDOOR_LOAD) {
    if (LaneEnabled) {
      unsigned vc = Mod1 & SFPMULI_MOD1_INDIRECT_VC ? LReg[7].u32 & 15 : VD;
      uint32_t c = LReg[vc].u32;
      if (Mod1 & SFPMAD_MOD1_NEGATE_VC) c ^= 0x80000000; // Never set on Wormhole
      uint32_t a = BF16ToFP32(Imm16);
      uint32_t d = TTArchitecture == Wormhole ? fma_model_wh(a, c, 0) : fma_model_bh(a, c, 0); // compute a * c + 0.0
      if (TTArchitecture == Quasar && (d & 0x7fffffff) == 0) {
        d = (a ^ c) & 0x80000000; // A zero result has the sign of the product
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
#define SFPMAD_MOD1_NEGATE_VC 2
#define SFPMULI_MOD1_INDIRECT_VC 4 // Quasar only
#define SFPMAD_MOD1_INDIRECT_VD 8

uint32_t BF16ToFP32(uint16_t x) {
  return uint32_t(x) << 16;
}
```

## IEEE754 conformance / divergence

As per [`SFPMAD`](SFPMAD.md#ieee754-conformance--divergence), except that on Quasar a zero result has the sign of the product, a denormal result flushed to zero included.

## Instruction scheduling

On Wormhole, if `SFPMULI` is used, software must ensure that on the next cycle, the Vector Unit (SFPU) does not execute an instruction which reads from any location written to by the `SFPMULI`. An [`SFPNOP`](SFPNOP.md) instruction can be inserted to ensure this.

On Blackhole, as per [`SFPMAD`](SFPMAD.md#instruction-scheduling).
