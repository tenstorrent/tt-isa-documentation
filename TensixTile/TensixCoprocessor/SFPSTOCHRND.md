# `SFPSTOCHRND` (Vectorized rounding to fewer bits)

**Summary:** Operating lanewise, rounds `LReg[VC]` to a narrower value by one of three conversions, which `Mod1` selects. Rounding can be stochastic (†), round to nearest (ties away from zero, or ties to even on Quasar), or, on Blackhole and Quasar only, round to zero (†). Each conversion is intended to be used prior to an [`SFPSTORE`](SFPSTORE.md) instruction:

|`Mod1`|Conversion|Result|Matching `SFPSTORE` Mode|
|---|---|---|---|
|`SFPSTOCHRND_MOD1_FP32_TO_FP16A` (0)|[FP32 precision](#reduce-floating-point-precision)|FP32 with 10 bits of mantissa|`MOD0_FMT_FP16` or `MOD0_FMT_FP32`|
|`SFPSTOCHRND_MOD1_FP32_TO_FP16B` (1)|[FP32 precision](#reduce-floating-point-precision)|FP32 with 7 bits of mantissa|`MOD0_FMT_BF16`, `MOD0_FMT_FP16` or `MOD0_FMT_FP32`|
|`SFPSTOCHRND_MOD1_FP32_TO_UINT8` (2)|[FP32 to integer](#convert-floating-point-to-integer)|0 - 255|`MOD0_FMT_INT8` or `MOD0_FMT_INT8_COMP`|
|`SFPSTOCHRND_MOD1_FP32_TO_INT8` (3)|[FP32 to integer](#convert-floating-point-to-integer)|±127|`MOD0_FMT_INT8`|
|`SFPSTOCHRND_MOD1_INT32_TO_UINT8` (4)|[Integer range](#reduce-range-of-sign-magnitude-integer)|0 - 255|`MOD0_FMT_INT8`|
|`SFPSTOCHRND_MOD1_INT32_TO_INT8` (5)|[Integer range](#reduce-range-of-sign-magnitude-integer)|±127|`MOD0_FMT_INT8`|
|`SFPSTOCHRND_MOD1_FP32_TO_UINT16` (6)|[FP32 to integer](#convert-floating-point-to-integer)|0 - 65535|`MOD0_FMT_UINT16` or `MOD0_FMT_LO16_ONLY`|
|`SFPSTOCHRND_MOD1_FP32_TO_INT16` (7)|[FP32 to integer](#convert-floating-point-to-integer)|±32767|`MOD0_FMT_INT16`|

**Backend execution unit:** [Vector Unit (SFPU)](VectorUnit.md), round sub-unit

## Reduce floating-point precision

`Mod1` 0 and 1 reduce the mantissa precision of an FP32 value down from 23 bits to 10 bits or 7 bits. The discarded mantissa bits are used for rounding. Various extreme floating-point values are also normalized away:
* Denormals become positive zero.
* Negative zero becomes positive zero.
* -NaN becomes negative infinity.
* +NaN becomes positive infinity.

These modes are intended to be used prior to an [`SFPSTORE`](SFPSTORE.md) instruction:
* `SFPSTORE` with `MOD0_FMT_BF16`: If the mantissa precision is reduced to 7 bits, a store with `MOD0_FMT_BF16` will be exact.
* `SFPSTORE` with `MOD0_FMT_FP16`: If the mantissa precision is reduced to either 7 or 10 bits, a store with `MOD0_FMT_FP16` will suffer no loss of mantissa precision (though there will be loss of exponent range: magnitudes below 2<sup>-14</sup> become zero, and magnitudes of 2<sup>17</sup> or more saturate to exponent 31 with an all-ones mantissa, as `SFPSTORE` describes).
* `SFPSTORE` with `MOD0_FMT_FP32`: If the mantissa precision is reduced to either 7 or 10 bits, a store with `MOD0_FMT_FP32` will be exact, and any subsequent conversion to TF32 will also be exact.

(†) On Wormhole and Blackhole, due to a hardware bug, stochastic rounding has a slight bias towards increasing the magnitude rather than being 50:50, and can even sometimes increase the magnitude of values which do not require rounding. On Blackhole, due to another hardware bug, rounding toward zero sometimes incorrectly rounds away from zero. The functional model faithfully describes all the buggy behaviors; the corrected logic would have `>` instead of `>=` when comparing `DiscardedBits` and `PRNGBits` (and thus also initialize `PRNGBits` with `0x3fffff` rather than `0x400000` for the `SFPSTOCHRND_RND_NEAREST` case).

> [!TIP]
> The round to zero mode is new in Blackhole, though a hardware bug means that it rounds away from zero, by one unit in the last place kept, whenever the discarded mantissa bits are all ones: `(x & 0x1fff) == 0x1fff` for `SFPSTOCHRND_MOD1_FP32_TO_FP16A`, `(x & 0xffff) == 0xffff` for `SFPSTOCHRND_MOD1_FP32_TO_FP16B`. The carry can reach the exponent, and ±`0x7f7fffff` becomes ±infinity. Software that needs exact round to zero can clear the two lowest bits of the input first, e.g. `SFPAND` with `SFPAND_MOD1_USE_VB` and an `LReg` holding `0xfffffffc` into a temporary: those bits are always discarded, so the result is otherwise unchanged and the discarded bits are never all ones.

> [!TIP]
> Quasar has none of these bugs: round to nearest has ties to even, round to zero is exact, and stochastic rounding rounds up only when the discarded bits exceed the PRNG's, so a value that needs no rounding is never changed. A `RoundingMode` of 3 rounds stochastically there (`NonContractualBehavior`). Quasar also handles the extreme values differently: a denormal or zero becomes a zero of its own sign (or the smallest normal number, if rounding carries into the hidden bit), and NaN becomes a NaN of its own sign with only the top mantissa bit set.

## Convert floating-point to integer

`Mod1` 2, 3, 6 and 7 start with FP32, round that to an integer, then clamp to -127 through +127 or -32767 through +32767, or take the absolute value and then clamp to 0 through 255 or 0 through 65535. The result is a 32-bit sign-magnitude integer, though if the absolute value was taken, the result can be interpreted as any kind of integer.

(†) Due to a hardware bug, inputs in range `|x| < 0.5` are always rounded deterministically (and thus to zero), even when stochastic rounding is requested. On Wormhole and Blackhole, due to a hardware bug, stochastic rounding of inputs in range `|x| ≥ 0.5` has a slight bias towards increasing the magnitude rather than being 50:50, and can even sometimes increase the magnitude of values which do not require rounding. On Blackhole, the latter bug also means that round to zero does not always round to zero. The functional model faithfully describes all the buggy behaviors.

> [!TIP]
> The round to zero mode is new in Blackhole, though a hardware bug means that the three FP32 magnitudes `0.9999998807907` / `0.9999999403954` / `1.999999880791` (`0x3f7ffffe` / `0x3f7fffff` / `0x3fffffff`), of either sign, incorrectly round away from zero, to a magnitude of 1, 1 and 2 respectively, rather than toward zero. These are the only inputs whose discarded bits are all ones. Software that needs exact round to zero can clear the two lowest bits of the input first, e.g. `SFPAND` with `SFPAND_MOD1_USE_VB` and an `LReg` holding `0xfffffffc` into a temporary: those bits are always discarded (or the input saturates either way), so the result is otherwise unchanged and the discarded bits are never all ones.

> [!TIP]
> On Quasar, round to nearest has ties to even, round to zero is exact, and stochastic rounding rounds up only when the discarded bits exceed the PRNG's (inputs with `|x| < 0.5` still become zero). A `RoundingMode` of 3 rounds stochastically there (`NonContractualBehavior`). The signed results keep the input's sign even when the magnitude is zero, and NaN becomes zero rather than maximum magnitude.

## Reduce range of sign-magnitude integer

`Mod1` 4 and 5 start with a 32-bit sign-magnitude integer, shift the magnitude right by `Imm5` (with `UseImm5`) or by `LReg[VB] & 31` (the discarded bits are used for rounding), then either clamp to the range -127 through +127 or take the absolute value and then clamp to the range 0 through 255. The result remains a 32-bit sign-magnitude integer, though if the absolute value was taken, the result can be interpreted as any kind of integer.

(†) On Wormhole and Blackhole, due to a hardware bug, stochastic rounding has a slight bias towards increasing the magnitude rather than being 50:50, and can even sometimes increase the magnitude of values which do not require rounding. On Blackhole, the same bug also means that round to zero does not always round to zero. The functional model faithfully describes the buggy behavior; the corrected logic would have `> PRNGBits` instead of `>= PRNGBits`.

> [!TIP]
> The round to zero mode is new in Blackhole, though a hardware bug causes it to sometimes be incorrect when the descaling involves a shift right by more than 22 bits.

> [!TIP]
> On Quasar, round to nearest has ties to even (with a shift of 31, the bit that decides a tie is the sign bit), round to zero is exact, and stochastic rounding rounds up only when the discarded bits, aligned to 23 bits as in the functional model, exceed the PRNG's. A `RoundingMode` of 3 rounds stochastically there (`NonContractualBehavior`). `SFPSTOCHRND_MOD1_INT32_TO_INT8` keeps the input's sign even when the magnitude is zero.

## Syntax

```c
TT_SFP_STOCH_RND(/* u2 */ RoundingMode,
                 /* u5 */ Imm5,
                 /* u4 */ VB,
                 /* u4 */ VC,
                 /* u4 */ VD,
               ((/* bool */ UseImm5) << 3) +
                 /* u3 */ Mod1)
```

> [!NOTE]
> In the modes other than `Mod1` 4 and 5, `Imm5` and `UseImm5` are 0 and `VB` is not used, but on Blackhole the automatic stalling logic treats `VB` as an input, as it is for `Mod1` 4 and 5 without `UseImm5`. If `VB` names an `LReg` that the previous instruction is still writing (e.g. the result of an [`SFPMAD`](SFPMAD.md)), the instruction stalls for a cycle for no reason. Software should set `VB` to 9: the stalling logic never stalls on `LReg[8]` through `LReg[15]`, which no instruction writes late. Setting `VB` equal to `VC` also avoids the false stall, since the stall then coincides with the real dependency on `VC`, but 9 is the canonical choice. Wormhole does not stall on `LReg` dependencies (software spaces an [`SFPMAD`](SFPMAD.md) and a reader of its result itself), so on Wormhole the value of `VB` has no effect; 9 keeps one rule across chips.
>
> In `Mod1` 4 and 5 with `UseImm5` set, `VB` is not used either, and software should set it to 9 too. No false stall arises in these two modes either way: with `UseImm5` Blackhole's automatic stalling logic does not look at `VB`, and without it `VB` is a real input.

## Encoding

![](../../Diagrams/Out/Bits32_SFPSTOCHRND.svg)
![](../../Diagrams/Out/Bits32_SFPSTOCHRNDi.svg)

On Wormhole, `RoundingMode` is a single bit (bit 21), so it is either `SFPSTOCHRND_RND_NEAREST` or `SFPSTOCHRND_RND_STOCH`. On Blackhole and Quasar it is two bits wide, giving these encodings:

![](../../Diagrams/Out/Bits32_SFPSTOCHRND_BH.svg)
![](../../Diagrams/Out/Bits32_SFPSTOCHRNDi_BH.svg)

## Functional model

```c
if (TTArchitecture == Quasar && Insn.Bit[23]) {
  NonContractualBehavior(); // A bit that nothing reads
}
if (TTArchitecture == Quasar && RoundingMode == 3) {
  NonContractualBehavior(); // Rounds as SFPSTOCHRND_RND_STOCH does
}
if (TTArchitecture != Quasar && (Imm5 != 0 || UseImm5) &&
    !(Mod1 in {SFPSTOCHRND_MOD1_INT32_TO_UINT8, SFPSTOCHRND_MOD1_INT32_TO_INT8})) {
  NonContractualBehavior(); // Fields that only Mod1 4 and 5 read
}

lanewise {
  if (VD < 12 || LaneConfig.DISABLE_BACKDOOR_LOAD) {
    if (LaneEnabled) {
      uint32_t PRNGBits = AdvancePRNG() & 0x7fffff; // 23 bits
      if (TTArchitecture != Quasar) {
        switch (RoundingMode) {
        case SFPSTOCHRND_RND_NEAREST: PRNGBits = 0x400000; break;
        case SFPSTOCHRND_RND_ZERO:    PRNGBits = 0x7fffff; break; // Blackhole
        }
      }
      uint32_t c = LReg[VC].u32;
      uint32_t d;
      switch (Mod1) {
      case SFPSTOCHRND_MOD1_FP32_TO_FP16A:
      case SFPSTOCHRND_MOD1_FP32_TO_FP16B: {
        uint32_t x = c; // FP32.
        if (TTArchitecture == Quasar) {
          uint32_t Sign = x & 0x80000000u;
          uint32_t Exp = x.Bits[30:23];
          uint32_t Man = x & 0x7fffff;
          if (Exp == 255) {
            // Infinity stays infinity; NaN becomes a NaN with only the top mantissa bit set. Both keep their sign.
            x = Sign | 0x7f800000u;
            if (Man != 0) { x |= 0x400000; }
          } else {
            // Keep 10 (FP16A) or 7 (FP16B) bits of mantissa precision; a denormal or zero has no hidden bit.
            uint32_t Discard = Mod1 == SFPSTOCHRND_MOD1_FP32_TO_FP16A ? 13 : 16;
            uint32_t Mag = Man;
            if (Exp != 0) { Mag |= 0x800000; }
            uint32_t DiscardedBits = Mag & ((1u << Discard) - 1);
            uint32_t Half = 1u << (Discard - 1);
            bool RoundUp;
            if (RoundingMode.Bit[0]) { // Stochastic (3 behaves as SFPSTOCHRND_RND_STOCH)
              RoundUp = DiscardedBits > (PRNGBits >> (23 - Discard));
            } else if (RoundingMode == SFPSTOCHRND_RND_ZERO) {
              RoundUp = false;
            } else { // To nearest, ties to even
              RoundUp = DiscardedBits > Half || (DiscardedBits == Half && Mag.Bit[Discard]);
            }
            uint32_t Kept = ((Exp << 24) | Mag) - DiscardedBits;
            if (RoundUp) { Kept += 1u << Discard; }
            if (Exp == 0) {
              // Zero of the same sign, or the smallest normal number if rounding carried into the hidden bit.
              x = Sign | (Kept & 0x800000);
            } else if ((Kept >> 24) == 255) {
              x = Sign | 0x7f800000u; // Rounding carried into an exponent of 255: infinity.
            } else {
              x = Sign | ((Kept >> 24) << 23) | (Kept & 0x7fffff);
            }
          }
        } else {
          uint32_t Exp = x.Bits[30:23];
          if (Exp == 0) {
            // Denormal or zero? Becomes zero.
            x = 0;
          } else if (Exp == 255) {
            // +Infinity or +NaN? Becomes +Infinity.
            // -Infinity or -NaN? Becomes -Infinity.
            x &= 0xff800000u;
          } else if (Mod1 == SFPSTOCHRND_MOD1_FP32_TO_FP16A) {
            // Keep 10 bits of mantissa precision, discard 13 bits (use them for rounding).
            uint32_t DiscardedBits = x & 0x1fff;
            x -= DiscardedBits;
            if (DiscardedBits >= (PRNGBits >> 10)) { x += 0x2000; }
          } else /* Mod1 == SFPSTOCHRND_MOD1_FP32_TO_FP16B */ {
            // Keep 7 bits of mantissa precision, discard 16 bits (use them for rounding).
            uint32_t DiscardedBits = x & 0xffff;
            x -= DiscardedBits;
            if (DiscardedBits >= (PRNGBits >> 7)) { x += 0x10000; }
          }
        }
        d = x; // FP32.
        break; }
      case SFPSTOCHRND_MOD1_INT32_TO_UINT8:
      case SFPSTOCHRND_MOD1_INT32_TO_INT8: {
        uint32_t Sign = c & 0x80000000u;
        uint32_t Shift = UseImm5 ? Imm5 : (LReg[VB].u32 & 31);
        uint64_t Mag;
        if (TTArchitecture == Quasar) {
          uint32_t Rem = c & 0x7fffffffu & ((1u << Shift) - 1);
          bool RoundUp;
          Mag = (c & 0x7fffffffu) >> Shift;
          if (RoundingMode.Bit[0]) { // Stochastic (3 behaves as SFPSTOCHRND_RND_STOCH)
            RoundUp = (((uint64_t(Rem) << 23) >> Shift) & 0x7fffff) > PRNGBits;
          } else if (RoundingMode == SFPSTOCHRND_RND_ZERO || Shift == 0) {
            RoundUp = false;
          } else { // To nearest, ties to even; with a Shift of 31, the "even" test reads the sign bit
            uint32_t Half = 1u << (Shift - 1);
            RoundUp = Rem > Half || (Rem == Half && c.Bit[Shift]);
          }
          if (RoundUp) { Mag += 1; }
          if (Mod1 == SFPSTOCHRND_MOD1_INT32_TO_UINT8) {
            if (Mag > 255) { Mag = 255; }
            Sign = 0;
          } else /* Mod1 == SFPSTOCHRND_MOD1_INT32_TO_INT8 */ {
            if (Mag > 127) { Mag = 127; } // The sign is kept whatever the magnitude, zero included.
          }
        } else {
          Mag = c & 0x7fffffffu;
          Mag <<= 23;
          Mag >>= Shift;
          if (c != 0) { // +0 is never rounded up, even when PRNGBits is 0 (-0 can be)
            Mag = (Mag >> 23) + ((Mag & 0x7fffff) >= PRNGBits);
          }
          if (Mod1 == SFPSTOCHRND_MOD1_INT32_TO_UINT8) {
            if (Mag > 255) { Mag = 255; }
            Sign = 0;
          } else /* Mod1 == SFPSTOCHRND_MOD1_INT32_TO_INT8 */ {
            if (Mag > 127) { Mag = 127; }
            if (Mag == 0) { Sign = 0; }
          }
        }
        d = Sign + Mag; // Sign-magnitude integer.
        break; }
      case SFPSTOCHRND_MOD1_FP32_TO_UINT8:
      case SFPSTOCHRND_MOD1_FP32_TO_INT8:
      case SFPSTOCHRND_MOD1_FP32_TO_UINT16:
      case SFPSTOCHRND_MOD1_FP32_TO_INT16: {
        bool KeepSign;
        uint32_t MaxMagnitude;
        switch (Mod1) {
        case SFPSTOCHRND_MOD1_FP32_TO_INT8  : KeepSign = true ; MaxMagnitude =   127; break;
        case SFPSTOCHRND_MOD1_FP32_TO_UINT8 : KeepSign = false; MaxMagnitude =   255; break;
        case SFPSTOCHRND_MOD1_FP32_TO_INT16 : KeepSign = true ; MaxMagnitude = 32767; break;
        case SFPSTOCHRND_MOD1_FP32_TO_UINT16: KeepSign = false; MaxMagnitude = 65535; break;
        }
        uint32_t Sign = KeepSign ? (c & 0x80000000u) : 0;
        int32_t Exp = c.Bits[30:23] - 127;
        uint64_t Mag;
        if (TTArchitecture == Quasar) {
          // The sign is kept whatever the magnitude, zero included.
          if (Exp == 128) {
            // Infinity becomes maximum magnitude; NaN becomes zero.
            Mag = (c & 0x7fffff) != 0 ? 0 : MaxMagnitude;
          } else if (Exp < -1) {
            // |x| < 0.5 always becomes zero.
            Mag = 0;
          } else if (Exp >= (MaxMagnitude > 255 ? 16 : 8)) {
            // |x| ≥ 2^16 (16-bit results) or 2^8 (8-bit results) always becomes maximum magnitude.
            Mag = MaxMagnitude;
          } else {
            uint32_t Value = 0x800000 | (c & 0x7fffff);
            uint32_t Shift = 23 - Exp; // 8 to 24 fraction bits
            uint32_t Rem = Value & ((1u << Shift) - 1);
            uint32_t Half = 1u << (Shift - 1);
            bool RoundUp;
            Mag = Value >> Shift;
            if (RoundingMode.Bit[0]) { // Stochastic (3 behaves as SFPSTOCHRND_RND_STOCH)
              RoundUp = ((uint64_t(Rem) << 23) >> Shift) > PRNGBits;
            } else if (RoundingMode == SFPSTOCHRND_RND_ZERO) {
              RoundUp = false;
            } else { // To nearest, ties to even
              RoundUp = Rem > Half || (Rem == Half && Mag.Bit[0]);
            }
            if (RoundUp) { Mag += 1; }
            if (Mag > MaxMagnitude) { Mag = MaxMagnitude; }
          }
        } else {
          if (Exp < -1) {
            // |x| < 0.5 always becomes zero.
            Mag = 0;
            Sign = 0;
          } else if (Exp >= 16) {
            // |x| ≥ 2^16 always becomes maximum magnitude, as does NaN.
            Mag = MaxMagnitude;
          } else {
            Mag = 0x800000 | (c & 0x7fffff);
            Mag = (Exp >= 0) ? Mag << Exp : Mag >> -Exp;
            Mag = (Mag >> 23) + ((Mag & 0x7fffff) >= PRNGBits);
            if (Mag > MaxMagnitude) { Mag = MaxMagnitude; }
            if (Mag == 0) { Sign = 0; }
          }
        }
        d = Sign + Mag; // Sign-magnitude integer.
        break; }
      }
      if (VD < 8 || VD == 16) {
        LReg[VD].u32 = d;
      }
    }
  }
}
```

Supporting definitions:
```c
#define SFPSTOCHRND_MOD1_FP32_TO_FP16A  0
#define SFPSTOCHRND_MOD1_FP32_TO_FP16B  1
#define SFPSTOCHRND_MOD1_FP32_TO_UINT8  2
#define SFPSTOCHRND_MOD1_FP32_TO_INT8   3
#define SFPSTOCHRND_MOD1_INT32_TO_UINT8 4
#define SFPSTOCHRND_MOD1_INT32_TO_INT8  5
#define SFPSTOCHRND_MOD1_FP32_TO_UINT16 6
#define SFPSTOCHRND_MOD1_FP32_TO_INT16  7

#define SFPSTOCHRND_RND_NEAREST 0
#define SFPSTOCHRND_RND_STOCH 1
#define SFPSTOCHRND_RND_ZERO 2  // Blackhole and Quasar only
```
