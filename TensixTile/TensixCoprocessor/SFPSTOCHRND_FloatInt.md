# `SFPSTOCHRND` (Vectorized convert floating-point to bounded sign-magnitude integer)

**Summary:** Operating lanewise, starts with FP32, rounds that to an integer (can be stochastic or round to nearest with ties away from zero, or on Blackhole and Quasar round to zero †), then does one of:
* Clamp to -127 through +127.
* Clamp to -32767 through +32767.
* Take absolute value, then clamp to 0 through 255.
* Take absolute value, then clamp to 0 through 65535.

The result is a 32-bit sign-magnitude integer, though if the absolute value was taken, the result can be interpreted as any kind of integer. This flavour of `SFPSTOCHRND` is intended to be used prior to certain modes of an [`SFPSTORE`](../../WormholeB0/TensixTile/TensixCoprocessor/SFPSTORE.md) instruction:

|`SFPSTOCHRND` Mode|Resultant range|Matching `SFPSTORE` Mode|
|---|---|---|
|`SFPSTOCHRND_MOD1_FP32_TO_INT8`|±127|`MOD0_FMT_INT8`|
|`SFPSTOCHRND_MOD1_FP32_TO_UINT8`|0 - 255|`MOD0_FMT_INT8` or `MOD0_FMT_INT8_COMP`|
|`SFPSTOCHRND_MOD1_FP32_TO_INT16`|±32767|`MOD0_FMT_INT16`|
|`SFPSTOCHRND_MOD1_FP32_TO_UINT16`|0 - 65535|`MOD0_FMT_UINT16` or `MOD0_FMT_LO16_ONLY`|

(†) Due to a hardware bug, inputs in range `|x| < 0.5` are always rounded deterministically (and thus to zero), even when stochastic rounding is requested. Due to a hardware bug, stochastic rounding of inputs in range `|x| ≥ 0.5` has a slight bias towards increasing the magnitude rather than being 50:50, and can even sometimes increase the magnitude of values which do not require rounding. On Blackhole, the latter bug also means that round to zero does not always round to zero. The functional model faithfully describes all the buggy behaviors.

> [!TIP]
> The round to zero mode is new in Blackhole, though a hardware bug means that the three FP32 magnitudes `0.9999998807907` / `0.9999999403954` / `1.999999880791` (`0x3f7ffffe` / `0x3f7fffff` / `0x3fffffff`), of either sign, incorrectly round away from zero, to a magnitude of 1, 1 and 2 respectively, rather than toward zero. These are the only inputs whose discarded bits are all ones. Software that needs exact round to zero can clear the two lowest bits of the input first, e.g. `SFPAND` with `SFPAND_MOD1_USE_VB` and an `LReg` holding `0xfffffffc` into a temporary: those bits are always discarded (or the input saturates either way), so the result is otherwise unchanged and the discarded bits are never all ones.

> [!TIP]
> On Quasar, round to nearest has ties to even, round to zero is exact, and stochastic rounding rounds up only when the discarded bits exceed the PRNG's (inputs with `|x| < 0.5` still become zero). A `RoundingMode` of 3 rounds stochastically there (`NonContractualBehavior`). The signed results keep the input's sign even when the magnitude is zero, and NaN becomes zero rather than maximum magnitude.

**Backend execution unit:** [Vector Unit (SFPU)](VectorUnit.md), round sub-unit

This document also describes Quasar.

## Syntax

```c
TT_SFP_STOCH_RND(/* u2 */ RoundingMode, 0, 9,
                 /* u4 */ VC, /* u4 */ VD, /* u3 */ Mod1)
```

> [!NOTE]
> `VB` is not used by this flavor of `SFPSTOCHRND`, but on Blackhole the automatic stalling logic treats it as an input, as it is for the [integer flavor](SFPSTOCHRND_IntInt.md) without `UseImm5`. If `VB` names an `LReg` that the previous instruction is still writing (e.g. the result of an [`SFPMAD`](SFPMAD.md)), the instruction stalls for a cycle for no reason. Software should set `VB` to 9: the stalling logic never stalls on `LReg[8]` through `LReg[15]`, which no instruction writes late. Setting `VB` equal to `VC` also avoids the false stall, since the stall then coincides with the real dependency on `VC`, but 9 is the canonical choice. Wormhole does not stall on `LReg` dependencies (software spaces an [`SFPMAD`](SFPMAD.md) and a reader of its result itself), so on Wormhole the value of `VB` has no effect; 9 keeps one rule across chips.

## Encoding

![](../../Diagrams/Out/Bits32_SFPSTOCHRND.svg)

On Wormhole, `RoundingMode` is a single bit (bit 21), so it is either `SFPSTOCHRND_RND_NEAREST` or `SFPSTOCHRND_RND_STOCH`. On Blackhole and Quasar it is two bits wide, giving this encoding:

![](../../Diagrams/Out/Bits32_SFPSTOCHRND_BH.svg)

On Quasar, bit 23 is reserved: setting it is `NonContractualBehavior`, and nothing reads it.

## Functional model

```c
bool KeepSign;
uint32_t MaxMagnitude;
switch (Mod1) {
case SFPSTOCHRND_MOD1_FP32_TO_INT8  : KeepSign = true ; MaxMagnitude =   127; break;
case SFPSTOCHRND_MOD1_FP32_TO_UINT8 : KeepSign = false; MaxMagnitude =   255; break;
case SFPSTOCHRND_MOD1_FP32_TO_INT16 : KeepSign = true ; MaxMagnitude = 32767; break;
case SFPSTOCHRND_MOD1_FP32_TO_UINT16: KeepSign = false; MaxMagnitude = 65535; break;
default:
  // Is some other flavour of SFPSTOCHRND; see other pages for details.
  return;
}
if (TTArchitecture == Quasar && RoundingMode == 3) {
  NonContractualBehavior(); // Rounds as SFPSTOCHRND_RND_STOCH does
}

lanewise {
  if (VD < 12 || LaneConfig.DISABLE_BACKDOOR_LOAD) {
    if (LaneEnabled) {
      uint32_t PRNGBits = AdvancePRNG() & 0x7fffff;
      uint32_t c = LReg[VC].u32; // FP32.
      uint32_t Sign = KeepSign ? (c & 0x80000000u) : 0;
      int32_t Exp = ((c >> 23) & 0xff) - 127;
      uint64_t Mag;
      if (TTArchitecture == Quasar) {
        // The sign is kept whatever the magnitude, zero included.
        if (Exp == 128) {
          // Infinity becomes maximum magnitude; NaN becomes zero.
          Mag = (c & 0x7fffff) ? 0 : MaxMagnitude;
        } else if (Exp < -1) {
          // |x| < 0.5 always becomes zero.
          Mag = 0;
        } else if (Exp >= (MaxMagnitude > 255 ? 16 : 8)) {
          // |x| ≥ 2**16 (16-bit results) or 2**8 (8-bit results) always becomes maximum magnitude.
          Mag = MaxMagnitude;
        } else {
          uint32_t Value = 0x800000 | (c & 0x7fffff);
          uint32_t Shift = 23 - Exp; // 8 to 24 fraction bits
          uint32_t Rem = Value & ((1u << Shift) - 1);
          uint32_t Half = 1u << (Shift - 1);
          bool RoundUp;
          Mag = Value >> Shift;
          if (RoundingMode & 1) { // Stochastic (3 behaves as SFPSTOCHRND_RND_STOCH)
            RoundUp = (((uint64_t)Rem << 23) >> Shift) > PRNGBits;
          } else if (RoundingMode == SFPSTOCHRND_RND_ZERO) {
            RoundUp = false;
          } else { // To nearest, ties to even
            RoundUp = Rem > Half || (Rem == Half && (Mag & 1));
          }
          if (RoundUp) Mag += 1;
          if (Mag > MaxMagnitude) Mag = MaxMagnitude;
        }
      } else {
        switch (RoundingMode) {
        case SFPSTOCHRND_RND_NEAREST: PRNGBits = 0x400000; break;
        case SFPSTOCHRND_RND_ZERO:    PRNGBits = 0x7fffff; break; // Blackhole
        }
        if (Exp < -1) {
          // |x| < 0.5 always becomes zero.
          Mag = 0;
          Sign = 0;
        } else if (Exp >= 16) {
          // |x| ≥ 2**16 always becomes maximum magnitude, as does NaN.
          Mag = MaxMagnitude;
        } else {
          Mag = 0x800000 | (c & 0x7fffff);
          Mag = (Exp >= 0) ? Mag << Exp : Mag >> -Exp;
          Mag = (Mag >> 23) + ((Mag & 0x7fffff) >= PRNGBits);
          if (Mag > MaxMagnitude) Mag = MaxMagnitude;
          if (Mag == 0) Sign = 0;
        }
      }
      if (VD < 8 || VD == 16) {
        LReg[VD].u32 = Sign + Mag; // Sign-magnitude integer.
      }
    }
  }
}
```

Supporting definitions:
```c
#define SFPSTOCHRND_MOD1_FP32_TO_UINT8  2
#define SFPSTOCHRND_MOD1_FP32_TO_INT8   3
#define SFPSTOCHRND_MOD1_FP32_TO_UINT16 6
#define SFPSTOCHRND_MOD1_FP32_TO_INT16  7

#define SFPSTOCHRND_RND_NEAREST 0
#define SFPSTOCHRND_RND_STOCH 1
#define SFPSTOCHRND_RND_ZERO 2  // Blackhole and Quasar only
```
