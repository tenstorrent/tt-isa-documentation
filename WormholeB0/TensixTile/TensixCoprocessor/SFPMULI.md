# `SFPMULI` (Vectorized floating-point multiply using BF16 immediate)

**Summary:** Performs lanewise FP32 `VD *= BF16ToFP32(Imm16)`, or on Blackhole `VD = ±VD * BF16ToFP32(Imm16) + 0`. On Blackhole, the embedded `+ 0` causes negative zero to become positive zero.

**Backend execution unit:** [Vector Unit (SFPU)](VectorUnit.md), MAD sub-unit

## Syntax

```c
TT_SFPMULI(/* u16 */ Imm16, /* u4 */ VD, /* u4 */ Mod1)
```

## Encoding

![](../../../Diagrams/Out/Bits32_SFPMULI.svg)

## Functional model

```c
uint4_t ReservedMod1 = TTArchitecture == Blackhole ? 5 : 7;
if (Mod1 & ReservedMod1) { // Reserved instruction modifiers
  NonContractualBehavior {
    Mod1 &= ~ReservedMod1; // Current silicon behavior (not architecturally guaranteed)
  }
}
unsigned VC = VD;
lanewise {
  if (VD < 12 || LaneConfig[Lane].DISABLE_BACKDOOR_LOAD) {
    if (LaneEnabled) {
      float c = LReg[VC].f32;
      if (Mod1 & SFPMAD_MOD1_NEGATE_VC) c = -c; // Blackhole only (a reserved bit on Wormhole)
      float d = BF16ToFP32(Imm16) * c + 0.0;
      unsigned vd;
      if ((Mod1 & SFPMAD_MOD1_INDIRECT_VD) && VD != 16) {
        vd = LReg[7].u32 & 15;
      } else {
        vd = VD;
      }
      if (vd < 8 || vd == 16) {
        LReg[vd].f32 = d;
      }
    }
  }
}
```

Supporting definitions:

```c
#define SFPMAD_MOD1_NEGATE_VC 2
#define SFPMAD_MOD1_INDIRECT_VD 8

float BF16ToFP32(uint16_t x) {
  return std::bit_cast<float>(uint32_t(x) << 16);
}
```

## IEEE754 conformance / divergence

As per `SFPMAD` ([Wormhole](SFPMAD.md#ieee754-conformance--divergence), [Blackhole](../../../BlackholeA0/TensixTile/TensixCoprocessor/SFPMAD.md#ieee754-conformance--divergence)).

## Instruction scheduling

On Wormhole, if `SFPMULI` is used, software must ensure that on the next cycle, the Vector Unit (SFPU) does not execute an instruction which reads from any location written to by the `SFPMULI`. An [`SFPNOP`](SFPNOP.md) instruction can be inserted to ensure this.

On Blackhole, as per [`SFPMAD` in the Blackhole tree](../../../BlackholeA0/TensixTile/TensixCoprocessor/SFPMAD.md#instruction-scheduling).
