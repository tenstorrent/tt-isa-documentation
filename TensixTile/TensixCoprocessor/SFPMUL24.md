# `SFPMUL24` (Vectorized multiply of 23-bit integers)

**Summary:** Performs lanewise multiplication of the low 23 bits of `VA` and `VB`, returning either the low 23 bits or high 23 bits of their product. In some modes, the `VA` and/or `VD` indices from the instruction bits are ignored, and instead come from the low four bits of `LReg[7]` (which allows these bits to potentially differ between lanes). Due to how the floating-point datapath is reused for `SFPMUL24`, on Blackhole an exotic shift/add-like operation (`Mul24ShiftAdd` below) follows the multiply when the exponent field of `LReg[VC]` is not zero. This is `NonContractualBehavior`, so software should turn this operation into a no-op by always setting `VC == 9` (which refers to the constant zero; see the definition of [`LReg[9]`](LReg.md)). On Quasar, `LReg[VC]` changes nothing: no `Mul24ShiftAdd` follows the multiply.

Wormhole does not have this instruction.

**Backend execution unit:** [Vector Unit (SFPU)](VectorUnit.md), MAD sub-unit

> [!TIP]
> This instruction is new in Blackhole. Note that the multiply is 23b * 23b, even though the opcode name suggests a 24b multiply.

## Syntax

```c
TT_SFPMUL24(/* u4 */ VA, /* u4 */ VB, /* u4 */ VC, /* u4 */ VD, /* u4 */ Mod1)
```

## Encoding

![](../../Diagrams/Out/Bits32_SFPMUL24.svg)

## Functional model

```c
if (Mod1.Bit[1]) { // Reserved instruction modifier
  NonContractualBehavior();
  Mod1 &= ~2; // Current silicon behavior (not architecturally guaranteed)
}
lanewise {
  if (VD < 12 || LaneConfig[Lane].DISABLE_BACKDOOR_LOAD) {
    if (LaneEnabled) {
      uint32_t va = (Mod1 & SFPMUL24_MOD1_INDIRECT_VA) != 0 ? LReg[7].u32 & 15 : VA;
      uint32_t a = LReg[va].u32;
      uint32_t b = LReg[VB].u32;
      uint32_t c = LReg[VC].u32;
      uint32_t d = Mul23(a, b, Mod1 & SFPMUL24_MOD1_UPPER);
      if (TTArchitecture == Blackhole && (c.Bits[30:23]) != 0) {
        // The floating-point datapath, reused, adds c to the product; no known usage
        NonContractualBehavior();
        d = Mul24ShiftAdd(d, c);
      }
      uint32_t vd;
      if ((Mod1 & SFPMUL24_MOD1_INDIRECT_VD) != 0 && VD != 16) {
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
#define SFPMUL24_MOD1_UPPER 1
#define SFPMUL24_MOD1_INDIRECT_VA 4
#define SFPMUL24_MOD1_INDIRECT_VD 8

uint32_t Mul23(uint32_t a, uint32_t b, bool Upper) {
  uint64_t Product = uint64_t(a.Bits[22:0]) * b.Bits[22:0];
  return Upper ? Product.Bits[45:23] : Product.Bits[22:0];
}

uint32_t Mul24ShiftAdd(uint32_t p_m, uint32_t z) {
  uint32_t z_e = z.Bits[30:23];
  if (z_e) {
    uint32_t p_e = 129;
    uint32_t r_e = p_e > z_e ? p_e : z_e;
    uint32_t s = (r_e - z_e) & 31;
    uint32_t z_m = (1u << 23) + z.Bits[22:0];
    uint32_t z_m_grs = z_m << 3;
    p_m >>= (r_e - p_e) & 31;
    uint32_t z_m_shifted = z_m_grs >> s;
    if (z_m_shifted != 0) {
      p_m += z_m_shifted;
      p_m += (((z_m_shifted << s) ^ z_m_grs) > 0xffff) << 16;
      p_m &= 0x7fffff;
    }
  }
  return p_m;
}
```

## Instruction scheduling

As per [`SFPMAD`](SFPMAD.md#instruction-scheduling).
