# `SFPSWAP` (Vectorized swap or min+max or argmin+argmax)

**Summary:** In its simplest mode, `SFPSWAP` swaps the contents of two vectors. In the next mode up, it takes two vectors of FP32 or two vectors of 32-bit sign-magnitude integers, simultaneously computes the lanewise minimum and lanewise maximum, and returns both vectors. In its most complex mode, it can be used for argmin+argmax: conditionally swap a pair of vectors (lanewise) based on the results of comparing a different pair of vectors (lanewise).

> [!TIP]
> Compared to Wormhole and Blackhole, `SFPSWAP` in Quasar compares two's complement integers, or with `Fp32` set FP32 values in which -0 equals +0 and a NaN is neither smaller nor larger than anything. Values that compare equal are never swapped by min lanes and always swapped by max lanes. `Mod1` of 9 or more is `UnsupportedFunctionality`.

**Backend execution unit:** [Vector Unit (SFPU)](VectorUnit.md)

This document also describes Quasar.

## Syntax

```c
TT_SFPSWAP(0, /* u4 */ VC, /* u4 */ VD, /* u4 */ Mod1)
```

On Quasar, the syntax is instead:

```c
TT_SFPSWAP(/* u1 */ Fp32, /* u4 */ VC, /* u4 */ VD, /* u4 */ Mod1)
```

## Encoding

![](../../Diagrams/Out/Bits32_SFPSWAP.svg)

On Quasar, bit 12 is `Fp32`, and bits 23 through 13 are reserved.

## Functional model

```c
if (TTArchitecture == Quasar && Mod1 > SFPSWAP_MOD1_SUBVEC_MIN3_MAX012) {
  UnsupportedFunctionality();
}
uint32_t VDGetsMin;
switch (Mod1) {
case SFPSWAP_MOD1_SWAP:            /* VDGetsMin not used */    break; // Unconditional swap of VD and VC.
case SFPSWAP_MOD1_VEC_MIN_MAX:        VDGetsMin = 0xffffffffu; break; // In all lanes, VD = min and VC = max.
case SFPSWAP_MOD1_SUBVEC_MIN01_MAX23: VDGetsMin = 0x0000ffffu; break; // In first 16 lanes, VD = min and VC = max, opposite in last 16 lanes.
case SFPSWAP_MOD1_SUBVEC_MIN02_MAX13: VDGetsMin = 0x00ff00ffu; break;
case SFPSWAP_MOD1_SUBVEC_MIN03_MAX12: VDGetsMin = 0xff0000ffu; break; // In first 8 lanes and last 8 lanes, VD = min and VC = max, opposite in middle 16 lanes.
case SFPSWAP_MOD1_SUBVEC_MIN0_MAX123: VDGetsMin = 0x000000ffu; break; // In first 8 lanes, VD = min and VC = max, opposite in other 24 lanes.
case SFPSWAP_MOD1_SUBVEC_MIN1_MAX023: VDGetsMin = 0x0000ff00u; break;
case SFPSWAP_MOD1_SUBVEC_MIN2_MAX013: VDGetsMin = 0x00ff0000u; break;
case SFPSWAP_MOD1_SUBVEC_MIN3_MAX012: VDGetsMin = 0xff000000u; break;
case 9:                               VDGetsMin = 0x00000000u; break; // In all lanes, VD = max and VC = min; no enum currently defined for this mode
default:     NonContractualBehavior(); VDGetsMin = 0x00000000u; break; // In all lanes, VD = max and VC = min; current silicon behavior (not architecturally guaranteed)
}
for (unsigned Lane = 0; Lane < 32; ++Lane) {
  // NB: All operations are lanewise; explicit Lane indexing is done
  // because in some modes, one bit of VDGetsMin is used per lane.
  if (VD < 12 || LaneConfig[Lane].DISABLE_BACKDOOR_LOAD) {
    if (LaneEnabled[Lane]) {
      uint32_t VCVal = LReg[VC][Lane].u32;
      uint32_t VDVal = LReg[VD][Lane].u32;
      bool ShouldSwap;
      if (Mod1 == SFPSWAP_MOD1_SWAP) {
        // Unconditional swap.
        ShouldSwap = true;
      } else {
        // Min+max or argmin+argmax, implemented as a conditional swap. Note that
        // equal values are not always left alone: on Wormhole and Blackhole, max
        // lanes swap equal positive values, and min lanes swap equal negative
        // values; on Quasar, max lanes swap all equal values.
        if (TTArchitecture == Quasar) {
          ShouldSwap = QuasarIsSmaller(VCVal, VDVal, Fp32);
        } else {
          ShouldSwap = SignMagIsSmaller(VCVal, VDVal) || ((VCVal == VDVal) && (VCVal & 0x80000000));
        }
        if (!VDGetsMin.Bit[Lane]) {
          ShouldSwap = !ShouldSwap;
        }
        if (LaneConfig[Lane].EXCHANGE_SRCB_SRCC) {
          ShouldSwap = !ShouldSwap;
        }
      }
      if (ShouldSwap) {
        if (LaneConfig[Lane].ENABLE_DEST_INDEX) {
          uint4_t VCA = 4 + (VC & 3);
          uint4_t VDA = 4 + (VD & 3);
          uint32_t VCAVal = LReg[VCA][Lane].u32;
          uint32_t VDAVal = LReg[VDA][Lane].u32;
          // If VC/VD in LReg[0] ... LReg[3], write min+max results there as
          // part of doing argmin+argmax.
          if (VC < 4) LReg[VC][Lane].u32 = VDVal;
          if (VD < 4) LReg[VD][Lane].u32 = VCVal;
          // Then the argmin+argmax part: perform a conditional swap in
          // LReg[4] ... LReg[7] based on the VC/VD comparison.
          LReg[VCA][Lane].u32 = VDAVal;
          if (VD < 8) LReg[VDA][Lane].u32 = VCAVal; // Rides on the write of VD, which VD >= 8 doesn't make
        } else {
          // Unconditional swap or write min+max results.
          if (VC < 8) LReg[VC][Lane].u32 = VDVal;
          if (VD < 8) LReg[VD][Lane].u32 = VCVal;
        }
      }
    }
  }
}
```

Supporting definitions:
```c
#define SFPSWAP_MOD1_SWAP               0
#define SFPSWAP_MOD1_VEC_MIN_MAX        1
#define SFPSWAP_MOD1_SUBVEC_MIN01_MAX23 2
#define SFPSWAP_MOD1_SUBVEC_MIN02_MAX13 3
#define SFPSWAP_MOD1_SUBVEC_MIN03_MAX12 4
#define SFPSWAP_MOD1_SUBVEC_MIN0_MAX123 5
#define SFPSWAP_MOD1_SUBVEC_MIN1_MAX023 6
#define SFPSWAP_MOD1_SUBVEC_MIN2_MAX013 7
#define SFPSWAP_MOD1_SUBVEC_MIN3_MAX012 8

bool SignMagIsSmaller(uint32_t C, uint32_t D) {
  // This treats C and D as sign-magnitude integers and determines
  // whether C is less than D. If C and D are instead FP32, this
  // still determines whether C is less than D, using the total
  // order where -NaN < -Inf < ... < -0 < +0 < ... < +Inf < +NaN.

  // For purposes of exposition, remap sign-mag -0 ... -(2^31-1)
  // to two's-comp -1 ... -2^31, then perform two's-comp comparison.
  C ^= (uint32_t)((int32_t)C >> 30) >> 1;
  D ^= (uint32_t)((int32_t)D >> 30) >> 1;
  return (int32_t)C < (int32_t)D;
}

bool QuasarIsSmaller(uint32_t C, uint32_t D, bool Fp32) {
  if (!Fp32) {
    return (int32_t)C < (int32_t)D; // Two's complement integers
  }
  // FP32, where a NaN is unordered (neither smaller nor larger than anything),
  // and -0 equals +0.
  if ((C & 0x7fffffff) > 0x7f800000 || (D & 0x7fffffff) > 0x7f800000) {
    return false;
  }
  if (((C | D) & 0x7fffffff) == 0) {
    return false;
  }
  return SignMagIsSmaller(C, D);
}
```

## Instruction scheduling

If `SFPSWAP` is used, then on the next cycle, the only instruction that the Vector Unit (SFPU) can accept is `SFPNOP`. If a thread presents any other Vector Unit (SFPU) instruction, then hardware will automatically stall the thread for one cycle. As such, software does not _need_ to insert an `SFPNOP` instruction after `SFPSWAP`, but if it does regardless, the sequence of `SFPSWAP` and `SFPNOP` only requires two cycles rather than three.

On Wormhole, that stall does not cover everything, though: if the next Vector Unit (SFPU) instruction after `SFPSWAP` is [`SFPSTOCHRND`](SFPSTOCHRND.md) or [`SFPSHFT2`](SFPSHFT2.md) (except with `Mod1` of 3), its write and the `SFPSWAP`'s second write can collide and corrupt `LReg` contents, and if the `SFPSWAP` wrote `LReg[7]` and the next instruction writes to `LReg[LReg[7] & 15]` (the indirect `VD` modes of [`SFPMAD`](SFPMAD.md), [`SFPMULI`](SFPMULI.md), [`SFPADDI`](SFPADDI.md), [`SFPLUT`](SFPLUT.md) and [`SFPLUTFP32`](SFPLUTFP32.md)), it can take that index from `LReg[7]` as it was before the `SFPSWAP`. Likewise, if the next Vector Unit (SFPU) instruction writes only half of `LReg[VC]` or `LReg[VD]` ([`SFPLOADI`](SFPLOADI.md) with `Mod0` of 8 or 10, or [`SFPLOAD`](../../WormholeB0/TensixTile/TensixCoprocessor/SFPLOAD.md) with `Mod0` of 14 or 15), the half it should leave alone is overwritten too (with zeros, for these modes); while `LaneConfig.ENABLE_DEST_INDEX` is set, the same goes for `LReg[4 + (VC & 3)]` and, if `VD < 8`, `LReg[4 + (VD & 3)]`. Software must insert an `SFPNOP` between `SFPSWAP` and any of these. Without it: after `SFPSTOCHRND`, or `SFPSHFT2` with `Mod1` of 5 or more, with a `VD` below 8, the `SFPSWAP`'s `LReg[VC]` (if `VC < 8`), the next instruction's `LReg[VD]`, `LReg[(VD | VC) & 3]` and `LReg[((VD | VC) & 3) + 4]` are `UnpredictableValue` in every lane, and so is `LReg[4 + (VC & 3)]` in each lane whose `LaneConfig.ENABLE_DEST_INDEX` is set; after `SFPSHFT2` with `Mod1` of 0, 1 or 2, `LReg[0]` through `LReg[3]` are `UnpredictableValue` in every lane; and an indirect `VD` leaves an `UnpredictableValue` in both the `LReg` that `LReg[7] & 15` named before the `SFPSWAP` and the one it names after it (where below 8), in each lane. The half that a half write should leave alone is `UnpredictableValue`.

On Blackhole, that stall is all the instruction after `SFPSWAP` needs: its writes never collide with the `SFPSWAP`'s second write, whether it is [`SFPSTOCHRND`](SFPSTOCHRND.md), [`SFPSHFT2`](SFPSHFT2.md), an instruction whose `VD` comes from `LReg[7]`, or a write of half an `LReg`, so no `SFPNOP` is needed before any of these.

On Quasar, likewise, that stall is all the instruction after `SFPSWAP` needs. But `SFPSWAP`'s reads of `VC` and `VD` are not seen by the automatic stalling that follows [`SFPMAD`](SFPMAD.md#instruction-scheduling) and the other instructions which write their result a cycle late: if the Vector Unit (SFPU) instruction right before `SFPSWAP` is such an instruction and writes `VC` or `VD`, that `LReg` is `UnpredictableValue()` in every lane when `SFPSWAP` executes. An [`SFPNOP`](SFPNOP.md) or any unrelated Vector Unit (SFPU) instruction in between is sufficient.

> [!CAUTION]
> On Blackhole, automatic stalling does not apply to `SFPSWAP` instructions executed as part of an [`SFPLOADMACRO`](../../WormholeB0/TensixTile/TensixCoprocessor/SFPLOADMACRO.md) sequence. When constructing such sequences, software should be aware that `SFPSWAP` executes for two cycles: it reads `VC` and `VD` on its 1<sup>st</sup> cycle to compare them, and then if a swap is to be performed, the 2<sup>nd</sup> cycle involves reading `VC` and `VD` again and then writing them (swapped around).

> [!CAUTION]
> On Blackhole, in all modes except `SFPSWAP_MOD1_SWAP`, the reads `SFPSWAP` performs during its 1<sup>st</sup> cycle are not seen by the automatic stalling that follows [`SFPMAD`](SFPMAD.md#instruction-scheduling) and the other instructions which write their result a cycle late. If `SFPSWAP` is issued on the cycle right after such an instruction writes to `VC` or `VD`, it compares the value from before that write, but moves the value that was written, so the result of the comparison can be wrong: in each lane where the value from before the write would make the comparison go the other way, everything that `SFPSWAP` writes is an `UnpredictableValue()` (in every lane, if the write was by an instruction which an [`SFPLOADMACRO`](../../WormholeB0/TensixTile/TensixCoprocessor/SFPLOADMACRO.md) sequence scheduled). Whether the two instructions issue on consecutive cycles depends on timing as well as on the instruction sequence, so software must ensure a gap of at least one cycle between them; an [`SFPNOP`](SFPNOP.md) or any unrelated Vector Unit (SFPU) instruction in between is sufficient.
