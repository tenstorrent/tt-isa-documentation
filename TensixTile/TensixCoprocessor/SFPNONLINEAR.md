# `SFPNONLINEAR` (Vectorized approximate nonlinear functions)

**Summary:** Performs one of a handful of lanewise FP32 functions: approximate reciprocal (`1/x`), approximate reciprocal of negative numbers only, ReLU (`max(x, 0)`), approximate square root, approximate exponential (<code>e<sup>x</sup></code>) or approximate hyperbolic tangent. Each approximation comes from a small table, without any floating-point arithmetic; software may wish to refine the result with other instructions (for example a few Newton-Raphson iterations), or to reduce the input range first.

Wormhole and Blackhole do not have this instruction. On Blackhole, its opcode is [`SFPARECIP`](SFPARECIP.md).

**Backend execution unit:** [Vector Unit (SFPU)](VectorUnit.md)

## Syntax

```c
TT_SFPNONLINEAR(/* u4 */ VC, /* u4 */ VD, /* u4 */ Mod1)
```

## Encoding

![](../../Diagrams/Out/Bits32_SFPNONLINEAR.svg)

Bits 23 through 12 are reserved: setting any of them is `UnsupportedFunctionality`.

## Functional model

```c
if (Mod1 > SFPNONLINEAR_MOD1_TANH) { // Reserved instruction modifiers
  NonContractualBehavior();
  Mod1 = SFPNONLINEAR_MOD1_TANH; // Current silicon behavior (not architecturally guaranteed)
}
if (VD < 8) {
  lanewise {
    if (LaneEnabled) {
      uint32_t x = LReg[VC].u32; // FP32
      switch (Mod1) {
      case SFPNONLINEAR_MOD1_RECIP:     x = ApproxRecipQuasar(x); break;
      case SFPNONLINEAR_MOD1_NEG_RECIP: if (x >> 31) { x = ApproxRecipQuasar(x); } break; // -0 gives -Infinity
      case SFPNONLINEAR_MOD1_RELU:      x = ApproxReLU(x); break;
      case SFPNONLINEAR_MOD1_SQRT:      x = ApproxSqrt(x); break;
      case SFPNONLINEAR_MOD1_EXP:       x = ApproxExpQuasar(x); break;
      case SFPNONLINEAR_MOD1_TANH:      x = ApproxTanh(x); break;
      }
      LReg[VD].u32 = x; // FP32
    }
  }
}
```

Supporting definitions:
```c
#define SFPNONLINEAR_MOD1_RECIP     0
#define SFPNONLINEAR_MOD1_NEG_RECIP 1
#define SFPNONLINEAR_MOD1_RELU      2
#define SFPNONLINEAR_MOD1_SQRT      3
#define SFPNONLINEAR_MOD1_EXP       4
#define SFPNONLINEAR_MOD1_TANH      5

uint32_t ApproxRecipQuasar(uint32_t x) {
  static const uint8_t LUT[128] = {
    127, 125, 123, 121, 119, 117, 116, 114, 112, 110, 109, 107, 105, 104, 102, 100,
    99, 97, 96, 94, 93, 91, 90, 88, 87, 85, 84, 83, 81, 80, 79, 77,
    76, 75, 74, 72, 71, 70, 69, 68, 66, 65, 64, 63, 62, 61, 60, 59,
    58, 57, 56, 55, 54, 53, 52, 51, 50, 49, 48, 47, 46, 45, 44, 43,
    42, 41, 40, 40, 39, 38, 37, 36, 35, 35, 34, 33, 32, 31, 31, 30,
    29, 28, 28, 27, 26, 25, 25, 24, 23, 23, 22, 21, 21, 20, 19, 19,
    18, 17, 17, 16, 15, 15, 14, 14, 13, 12, 12, 11, 11, 10, 9, 9,
    8, 8, 7, 7, 6, 5, 5, 4, 4, 3, 3, 2, 2, 1, 1, 0
  };
  uint32_t Sign = x & 0x80000000u;
  uint32_t Exp = (x >> 23) & 0xff;
  if (Exp == 0) {
    return Sign | 0x7f800000u; // Zero or denormal: Infinity of the same sign
  } else if (Exp == 255) {
    return (x & 0x7fffff) ? x : Sign; // NaN passes; Infinity gives zero of the same sign
  } else if (Exp >= 253) {
    return Sign; // Zero of the same sign
  }
  return Sign | ((253 - Exp) << 23) | (uint32_t(LUT[(x >> 16) & 0x7f]) << 16);
}

uint32_t ApproxReLU(uint32_t x) {
  bool IsNaN = ((x >> 23) & 0xff) == 255 && (x & 0x7fffff) != 0;
  return ((x >> 31) && !IsNaN) ? 0 : x; // A negative NaN passes
}

uint32_t ApproxSqrt(uint32_t x) {
  // A linear piece for each of 24 segments of an 11-bit mantissa M, by its top five bits: Base + M * Slope / 512.
  // The 8 zero entries never occur.
  static const uint16_t Base[32] = {
    0, 0, 0, 0, 0, 0, 0, 0, 512, 543, 572, 600, 627, 653, 677, 701,
    724, 746, 768, 789, 810, 830, 849, 868, 887, 905, 923, 941, 958, 975, 991, 1008
  };
  static const uint16_t Slope[32] = {
    0, 0, 0, 0, 0, 0, 0, 0, 512, 483, 458, 437, 418, 401, 387, 374,
    362, 351, 341, 332, 324, 316, 309, 302, 296, 290, 284, 279, 274, 269, 265, 260
  };
  uint32_t Exp = (x >> 23) & 0xff;
  if (x >> 31) {
    return Exp == 0 ? 0x80000000u : 0xff800001u; // Negative zero or denormal: -0; any other negative input
  } else if (Exp == 255) {
    return x; // +Infinity and NaN pass
  } else if (Exp == 0) {
    return 0; // Zero and denormals
  }
  uint32_t M = (x >> 14) & 0x1ff;
  M = (Exp & 1) ? (0x200 | M) : (0x400 | (M << 1)); // Halving the exponent shifts an even exponent's mantissa
  uint32_t Segment = M >> 6;
  uint32_t P = ((((M * Slope[Segment]) & 0xfffff) >> 9) + Base[Segment]) & 0x7ff;
  return (((Exp + 127) >> 1) << 23) | ((P & 0x3ff) << 13);
}

uint32_t ApproxExpQuasar(uint32_t x) {
  static const uint16_t LUT[256] = {
    0, 11, 22, 33, 45, 56, 67, 78, 90, 101, 112, 124, 135, 147, 158, 170,
    181, 193, 205, 216, 228, 240, 251, 263, 275, 287, 299, 311, 323, 335, 347, 359,
    371, 383, 395, 407, 419, 432, 444, 456, 469, 481, 493, 506, 518, 531, 543, 556,
    568, 581, 594, 607, 619, 632, 645, 658, 671, 684, 696, 709, 723, 736, 749, 762,
    775, 788, 801, 815, 828, 841, 855, 868, 882, 895, 909, 922, 936, 950, 963, 977,
    991, 1004, 1018, 1032, 1046, 1060, 1074, 1088, 1102, 1116, 1130, 1144, 1159, 1173, 1187, 1201,
    1216, 1230, 1245, 1259, 1274, 1288, 1303, 1317, 1332, 1347, 1362, 1376, 1391, 1406, 1421, 1436,
    1451, 1466, 1481, 1496, 1511, 1527, 1542, 1557, 1572, 1588, 1603, 1619, 1634, 1650, 1665, 1681,
    1697, 1712, 1728, 1744, 1760, 1776, 1791, 1807, 1823, 1840, 1856, 1872, 1888, 1904, 1920, 1937,
    1953, 1969, 1986, 2002, 2019, 2036, 2052, 2069, 2086, 2102, 2119, 2136, 2153, 2170, 2187, 2204,
    2221, 2238, 2255, 2272, 2290, 2307, 2324, 2342, 2359, 2377, 2394, 2412, 2430, 2447, 2465, 2483,
    2501, 2518, 2536, 2554, 2572, 2590, 2609, 2627, 2645, 2663, 2682, 2700, 2718, 2737, 2755, 2774,
    2793, 2811, 2830, 2849, 2868, 2887, 2905, 2924, 2943, 2963, 2982, 3001, 3020, 3039, 3059, 3078,
    3098, 3117, 3137, 3156, 3176, 3196, 3215, 3235, 3255, 3275, 3295, 3315, 3335, 3355, 3376, 3396,
    3416, 3436, 3457, 3477, 3498, 3518, 3539, 3560, 3581, 3601, 3622, 3643, 3664, 3685, 3706, 3727,
    3749, 3770, 3791, 3813, 3834, 3856, 3877, 3899, 3920, 3942, 3964, 3986, 4008, 4030, 4052, 4074
  };
  bool Neg = x >> 31;
  uint32_t Exp = (x >> 23) & 0xff;
  if (Exp < 117) {
    return 0x3f800000u; // |x| < 2^-10, zeros and denormals included: 1.0
  } else if (Exp > 133) {
    if (Neg) { return 0; } // x <= -2^7, -Infinity and negative NaN: zero
    return Exp == 255 ? x : 0x7f800000u; // x >= 2^7: +Infinity; NaN passes
  }
  // x * log2(e) in fixed point (11819 is log2(e) * 2^13), from the top 15 bits of the mantissa.
  uint32_t P = ((0x4000 | ((x >> 9) & 0x3fff)) * 11819) >> 13;
  uint32_t T = Exp > 127 ? (P << (Exp - 127)) & 0x3fffff : P >> (127 - Exp);
  T = (T >> 5) & 0x1ffff;
  T = (T >> 1) + (T & 1); // 8 integer and 8 fraction bits, rounded
  uint32_t K = T >> 8;
  uint32_t R = T & 0xff;
  bool Borrow = Neg && R != 0;
  int32_t Exp2 = Neg ? 127 - int32_t(K) - Borrow : 127 + int32_t(K);
  if (Borrow) { R = 256 - R; }
  uint32_t E = uint32_t(Exp2) & 0x1ff;
  if (E > 254) {
    return Neg ? 0 : 0x7f800000u;
  } else if (E == 0) {
    return 0;
  }
  return (E << 23) | (uint32_t(LUT[R]) << 11); // LUT[R] is 2^(R / 256) - 1, to 12 bits
}

uint32_t ApproxTanh(uint32_t x) {
  // A linear piece for each of 48 segments, by the low three exponent bits and the top three mantissa bits: exponent
  // 120 + OutExp, mantissa OutMan + (the next seven mantissa bits) * Slope / 1024. The 16 zero entries never occur.
  static const uint8_t OutExp[64] = {
    6, 6, 6, 6, 6, 6, 6, 6, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 2, 3, 3, 3, 3, 3, 3, 3,
    3, 4, 4, 4, 4, 4, 4, 4, 4, 5, 5, 5, 5, 5, 5, 5,
    5, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6
  };
  static const uint16_t OutMan[64] = {
    952, 981, 998, 1009, 1015, 1019, 1022, 1023, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 1023, 127, 254, 381, 509, 635, 762, 889,
    1015, 121, 246, 371, 495, 619, 741, 863, 984, 99, 217, 332, 445, 555, 663, 768,
    870, 21, 112, 198, 278, 351, 419, 480, 537, 635, 715, 779, 831, 873, 905, 931
  };
  static const uint16_t Slope[64] = {
    230, 141, 86, 52, 32, 19, 12, 7, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 2041, 1019, 1018, 1017, 1015, 1014, 1012, 1010,
    2014, 1003, 998, 993, 987, 981, 974, 967, 1912, 940, 922, 903, 883, 862, 840, 818,
    1565, 734, 685, 636, 587, 540, 495, 451, 782, 639, 517, 415, 331, 263, 208, 164
  };
  uint32_t Sign = x & 0x80000000u;
  uint32_t Exp = (x >> 23) & 0xff;
  if ((Exp == 255 && (x & 0x7fffff) != 0) || Exp < 123) {
    return x; // NaN, and |x| < 2^-4 (zeros and denormals included), pass
  } else if (Exp > 128) {
    return Sign | 0x3f800000u; // |x| >= 2^2 and Infinity: ±1.0
  }
  uint32_t i = (x >> 20) & 0x3f;
  uint32_t KM = (Slope[i] * ((x >> 13) & 0x7f)) & 0x3ffff;
  uint32_t M = (OutMan[i] + (KM >> 10)) & 0x7ff;
  uint32_t E = (OutExp[i] + (M >> 10)) & 7;
  uint32_t Hi = (M & 0x400) ? (M >> 1) & 0x1ff : M & 0x3ff;
  uint32_t Lo = (M & 0x400) ? ((M & 1) << 9) | ((KM >> 1) & 0x1ff) : KM & 0x3ff;
  return Sign | 0x3c000000u | (E << 23) | (Hi << 13) | (Lo << 3);
}
```

## Instruction scheduling

The automatic stalling after [`SFPMAD`](SFPMAD.md#instruction-scheduling) and the other instructions which write their result a cycle late does not see the read of `VC` when `Mod1` is 4 or 5 (or 8, 9, 12 or 13): if the Vector Unit (SFPU) instruction right before `SFPNONLINEAR` is such an instruction and writes `VC`, that `LReg` is `UnpredictableValue()` in every lane when `SFPNONLINEAR` executes. An [`SFPNOP`](SFPNOP.md) or any unrelated Vector Unit (SFPU) instruction in between is sufficient.
