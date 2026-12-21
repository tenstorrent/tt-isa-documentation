# `SFPADDI` (Vectorized floating-point addition using BF16 immediate)

**Summary:** Performs lanewise FP32 `VD += BF16ToFP32(Imm16)`, or on Blackhole `VD = BF16ToFP32(Imm16) ± VD`.

**Backend execution unit:** [Vector Unit (SFPU)](VectorUnit.md), MAD sub-unit

On Quasar, `Mod1` can also take `VD`'s value from `LReg[LReg[7] & 15]`, and negating `VD` is a reserved modifier.

## Syntax

```c
TT_SFPADDI(/* u16 */ Imm16, /* u4 */ VD, /* u4 */ Mod1)
```

## Encoding

![](../../Diagrams/Out/Bits32_SFPADDI.svg)

## Functional model

```c
uint4_t ReservedMod1 = TTArchitecture == Wormhole ? 7 : TTArchitecture == Blackhole ? 5 : 3;
if ((Mod1 & ReservedMod1) != 0) { // Reserved instruction modifiers
  NonContractualBehavior();
  // Current silicon behavior (not architecturally guaranteed); on Quasar, SFPMAD_MOD1_NEGATE_VC still negates
  Mod1 &= ~(TTArchitecture == Quasar ? 1 : ReservedMod1);
}
lanewise {
  if (VD < 12 || LaneConfig[Lane].DISABLE_BACKDOOR_LOAD) {
    if (LaneEnabled) {
      uint32_t vc = (Mod1 & SFPADDI_MOD1_INDIRECT_VC) != 0 ? LReg[7].u32 & 15 : VD;
      uint32_t c = LReg[vc].u32;
      if ((Mod1 & SFPMAD_MOD1_NEGATE_VC) != 0) { c ^= 0x80000000; } // Never set on Wormhole
      uint32_t a = BF16ToFP32(Imm16);
      uint32_t d = MAD(a, 0x3f800000, c, false); // compute a * 1.0 + c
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
#define SFPMAD_MOD1_NEGATE_VC 2
#define SFPADDI_MOD1_INDIRECT_VC 4 // Quasar only
#define SFPMAD_MOD1_INDIRECT_VD 8

uint32_t BF16ToFP32(uint16_t x) {
  return uint32_t(x) << 16;
}
```

`MAD` is defined in [Vector Unit MAD arithmetic](VectorUnitMAD.md#functional-model).

## IEEE754 conformance / divergence

As per [`SFPMAD`](SFPMAD.md#ieee754-conformance--divergence).

## Instruction scheduling

On Wormhole, if `SFPADDI` is used, software must ensure that on the next cycle, the Vector Unit (SFPU) does not execute an instruction which reads from any location written to by the `SFPADDI`. An [`SFPNOP`](SFPNOP.md) instruction can be inserted to ensure this.

On Blackhole and Quasar, as per [`SFPMAD`](SFPMAD.md#instruction-scheduling).
