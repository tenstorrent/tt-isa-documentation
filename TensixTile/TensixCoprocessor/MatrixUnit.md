# Matrix Unit (FPU)

The Matrix Unit (FPU) performs arithmetic on low-precision (≤ 19-bit) matrices in [`SrcA` and `SrcB`](SrcASrcB.md), usually accumulating the results onto matrices in [`Dst`](Dst.md) (in either 16-bit or 32-bit precision). AI workloads are expected to make heavy use of the [`MVMUL`](MVMUL.md) instruction for matrix multiplication, though there is also [`GMPOOL`](GMPOOL.md) for performing `max` reduction along columns, and [`ELWMUL`](ELWMUL.md) / [`ELWADD`](ELWADD.md) / [`ELWSUB`](ELWSUB.md) for performing element-wise matrix arithmetic. Various data movement instructions also exist.

This document also describes Quasar, whose Matrix Unit has no [`DOTPV`](../../WormholeB0/TensixTile/TensixCoprocessor/DOTPV.md), [`SHIFTXA`](../../WormholeB0/TensixTile/TensixCoprocessor/SHIFTXA.md), [`TRNSPSRCB`](../../WormholeB0/TensixTile/TensixCoprocessor/TRNSPSRCB.md), [`GATESRCRST`](../../WormholeB0/TensixTile/TensixCoprocessor/GATESRCRST.md) or [`CLREXPHIST`](../../WormholeB0/TensixTile/TensixCoprocessor/CLREXPHIST.md) instruction and none of the [legacy instructions](#legacy-instructions). The latency and throughput figures below, and the [performance](#performance) figures, are not Quasar's.

The Vector Unit (SFPU) can be used instead of the Matrix Unit (FPU) when other operations are required, or when _all_ operands need 32-bit precision rather than just the accumulator, albeit the Vector Unit (SFPU) is not nearly as performant as the Matrix Unit (FPU).

Most Matrix Unit (FPU) instructions use [RWCs](RWCs.md) as part of specifying which rows of `Dst` and `SrcA` and `SrcB` to operate on, and which [fidelity phase](SrcASrcB.md#fidelity-phases-floating-point) to use. The RWCs can be incremented as part of the instruction, and software is encouraged to use this auto-increment functionality rather than spending cycles on standalone [`SETRWC`](SETRWC.md) and [`INCRWC`](INCRWC.md) instructions.

## Instructions

The majority of Matrix Unit (FPU) instructions can be organized based on where they read from and write/accumulate to:

<table><tr><th/><th>Reads <code>Dst</code></th><th>Reads <code>SrcA</code></th><th>Reads <code>SrcB</code></th><th>Reads nothing</th></tr>
<tr><th align="right">Accumulates onto <code>Dst</code></th><td colspan="3"><a href="MVMUL.md"><code>MVMUL</code></a>, <a href="../../WormholeB0/TensixTile/TensixCoprocessor/DOTPV.md"><code>DOTPV</code></a>, <a href="GAPOOL.md"><code>GAPOOL</code></a>, <a href="GMPOOL.md"><code>GMPOOL</code></a>, <a href="ELWMUL.md"><code>ELWMUL</code></a>, <a href="ELWADD.md"><code>ELWADD</code></a>, <a href="ELWSUB.md"><code>ELWSUB</code></a></td><td/></tr>
<tr><th align="right">Writes to <code>Dst</code></th><td/><td><a href="MOVA2D.md"><code>MOVA2D</code></a>, <a href="MOVDBGA2D.md"><code>MOVDBGA2D</code></a></td><td><a href="MOVB2D.md"><code>MOVB2D</code></a></td><td><a href="ZEROACC.md"><code>ZEROACC</code></a></td></tr>
<tr><th align="right">Writes to <code>SrcA</code></th><td><a href="MOVD2A.md"><code>MOVD2A</code></a></td><td><a href="../../WormholeB0/TensixTile/TensixCoprocessor/SHIFTXA.md"><code>SHIFTXA</code></a></td><td><a href="MOVB2A.md"><code>MOVB2A</code></a></td><td><a href="ZEROSRC.md"><code>ZEROSRC</code></a></td></tr>
<tr><th align="right">Writes to <code>SrcB</code></th><td><a href="MOVD2B.md"><code>MOVD2B</code></a></td><td/><td><a href="SHIFTXB.md"><code>SHIFTXB</code></a>, <a href="../../WormholeB0/TensixTile/TensixCoprocessor/TRNSPSRCB.md"><code>TRNSPSRCB</code></a></td><td><a href="ZEROSRC.md"><code>ZEROSRC</code></a></td></tr></table>

The remaining Matrix Unit (FPU) instructions which cannot be organized in this way are [`SETRWC`](SETRWC.md) and [`INCRWC`](INCRWC.md) for manipulating [RWCs](RWCs.md), and then the three oddball instructions [`CLEARDVALID`](CLEARDVALID.md), [`CLREXPHIST`](../../WormholeB0/TensixTile/TensixCoprocessor/CLREXPHIST.md), and [`GATESRCRST`](../../WormholeB0/TensixTile/TensixCoprocessor/GATESRCRST.md).

Instruction latency and throughput:

|Instruction(s)|Throughput (instructions per cycle)|Latency (cycles)|
|---|---|---|
|`MVMUL`, `DOTPV`, `GAPOOL`, `ELWMUL`|1 (†)|5|
|`GMPOOL`, `ELWADD`, `ELWSUB`|1|5|
|`SETRWC`, `INCRWC`, `CLEARDVALID`, `CLREXPHIST`, `GATESRCRST`|1|1|
|`SHIFTXA`, `ZEROACC`, `ZEROSRC`, `TRNSPSRCB`|1|1|
|`SHIFTXB`|0.5|2|
|`MOVD2A`|1|2 (‡)|
|`MOVA2D`, `MOVDBGA2D`, `MOVB2D`, `MOVB2A`|1|4 (‡)|

(†) If multiple fidelity phases are in use, then one instruction is required per fidelity phase, so the effective IPC decreases as the number of fidelity phases increases.

(‡) Only certain Matrix Unit (FPU) instructions can be used to hide this latency; see the relevant instruction pages for details.

Note that instructions in _other units_ can also interact with `Dst`, `SrcA`, and `SrcB`:

<table><tr><th/><th>Reads <code>Dst</code></th><th>Reads L1</th><th>Reads Tensix GPRs</th><th>Reads <code>LReg</code></th></tr>
<tr><th align="right">Writes to <code>Dst</code></th><td>Matrix Unit (FPU)</td><td>Unpacker 0</td><td/><td><a href="../../WormholeB0/TensixTile/TensixCoprocessor/SFPSTORE.md"><code>SFPSTORE</code></a></td></tr>
<tr><th align="right">Writes to <code>SrcA</code></th><td>Matrix Unit (FPU)</td><td>Unpacker 0</td><td><a href="../../WormholeB0/TensixTile/TensixCoprocessor/STOREIND_Src.md"><code>STOREIND</code> (<code>SrcA</code>)</a></td><td/></tr>
<tr><th align="right">Writes to <code>SrcB</code></th><td>Matrix Unit (FPU)</td><td>Unpacker 1</td><td><a href="../../WormholeB0/TensixTile/TensixCoprocessor/STOREIND_Src.md"><code>STOREIND</code> (<code>SrcB</code>)</a></td><td/></tr>
<tr><th align="right">Writes to L1</th><td>Packers 0-3</td><td>Packer 0, <a href="../../WormholeB0/TensixTile/TensixCoprocessor/XMOV.md"><code>XMOV</code></a><td><a href="../../WormholeB0/TensixTile/TensixCoprocessor/STOREIND_L1.md"><code>STOREIND</code> (L1)</a>, <a href="../../WormholeB0/TensixTile/TensixCoprocessor/ATSWAP.md"><code>ATSWAP</code></a></td><td/></tr>
<tr><th align="right">Accumulates onto L1</th><td>Packers 0-3</td><td>Packer 0</td><td><a href="../../WormholeB0/TensixTile/TensixCoprocessor/ATINCGET.md"><code>ATINCGET</code></a>, <a href="../../WormholeB0/TensixTile/TensixCoprocessor/ATINCGETPTR.md"><code>ATINCGETPTR</code></a></td><td/></tr>
<tr><th align="right">Writes to <code>LReg</code></th><td><a href="../../WormholeB0/TensixTile/TensixCoprocessor/SFPLOAD.md"><code>SFPLOAD</code></a>, <a href="../../WormholeB0/TensixTile/TensixCoprocessor/SFPLOADMACRO.md"><code>SFPLOADMACRO</code></a></td><td/><td/><td>Vector Unit (SFPU)</td></tr>
</table>

## Legacy instructions

The `MFCONV3S1`, `CONV3S1`, `CONV3S2`, `APOOL3S1`, and `APOOL3S2` instructions theoretically exist, and count as Matrix Unit (FPU) instructions for the purpose of [`STALLWAIT`](../../WormholeB0/TensixTile/TensixCoprocessor/STALLWAIT.md), but all they do is compute `Dst += 0`. They did something more interesting in earlier architectures, but were neutered for Wormhole rather than being fully removed.

A similar remark applies to `MPOOL3S1` and `MPOOL3S2`, albeit instead of computing `Dst += 0` they do something similar to what `GMPOOL` would do if `SrcA` was entirely zero. In any case, they are not useful instructions.

All of these behaviors are NonContractualBehaviors and these opcode values are likely to be repurposed in future implementations.

## Performance

The figures in this section are Wormhole-specific; relative ratios between instructions broadly apply to Blackhole, but absolute throughput and product-specific tile counts differ.

Theoretical maximum performance per Matrix Unit (FPU), running at Wormhole's standard 1 GHz clock rate:

|Instruction|1 Fidelity Phase|2 Fidelity Phases|3 Fidelity Phases|4 Fidelity Phases|
|---|---|---|---|---|
|`MVMUL`, `BroadcastSrcBRow==false`|4.096 TFLOP/s|2.048 TFLOP/s|1.366 TFLOP/s|1.024 TFLOP/s|
|`DOTPV`|4.096 TFLOP/s|2.048 TFLOP/s|1.366 TFLOP/s|1.024 TFLOP/s|
|`GAPOOL`|2.048 TFLOP/s|1.024 TFLOP/s|0.683 TFLOP/s|0.512 TFLOP/s|
|`MVMUL`, `BroadcastSrcBRow==true`|0.560 TFLOP/s|0.280 TFLOP/s|0.187 TFLOP/s|0.140 TFLOP/s|
|`ELWMUL`|0.256 TFLOP/s|0.128 TFLOP/s|0.085 TFLOP/s|0.064 TFLOP/s|
|`GMPOOL`|0.256 TFLOP/s|0.256 TFLOP/s|0.256 TFLOP/s|0.256 TFLOP/s|
|`ELWADD` / `ELWSUB`, `AddDst==true`|0.256 TFLOP/s|0.256 TFLOP/s|0.256 TFLOP/s|0.256 TFLOP/s|
|`ELWADD` / `ELWSUB`, `AddDst==false`|0.128 TFLOP/s|0.128 TFLOP/s|0.128 TFLOP/s|0.128 TFLOP/s|

Note that `GMPOOL` / `ELWADD` / `ELWSUB` do not need multiple fidelity phases, so the same number is quoted for all fidelity phase columns. Other instructions require a variable number of [fidelity phases](SrcASrcB.md#fidelity-phases-floating-point), depending on the data types in use and the desired precision. As a point of comparison, the Vector Unit (SFPU) instruction `SFPMAD` has a theoretical maximum performance of 0.064 TFLOP/s (per Vector Unit) at FP32 precision.

For integer types, the performance numbers are the same (just replace "TFLOP/s" with "TOP/s"), though [fidelity phases for integer types](SrcASrcB.md#fidelity-phases-integer) relate to the maximum magnitude of the inputs, so arbitrary 8-bit inputs require 4 fidelity phases. For integer inputs in the range -127 through +127, it is also possible to massage the data into floating-point form, and then just 2 fidelity phases are required (plus an occasional step to flush FP32 accumulators to INT32).

To calculate the performance of an entire Wormhole ASIC, multiply the above numbers by the number of Tensix tiles on the Wormhole ASIC, which depending on the product will be either 64 or 72 or 80. To then calculate the performance of an entire product, multiply by the number of Wormhole ASICs in the product (an n150 board will have 1 ASIC with 72 tiles, an n300 board will have 2 ASICs with 64 tiles each, and a Galaxy server will have 32 ASICs with 80 tiles each).

## Floating-point arithmetic

The instruction pages describe floating-point arithmetic with C `float` operations, as a rough guide. The exact arithmetic of `ELWADD`, `ELWSUB`, `ELWMUL`, `MVMUL`, `DOTPV` and `GAPOOL`, bit for bit, is in [Matrix Unit floating-point arithmetic](MatrixUnitArithmetic.md), for Quasar in its [Quasar section](MatrixUnitArithmetic.md#quasar), which the Quasar models of these instructions call.

## Pseudocode helpers

The following pseudocode routines are shared across the various opcodes in the matrix unit.

```c
uint19_t TruncateSrc(uint19_t x, uint4_t Fmt) {
  // On Wormhole (only), a Src datum is truncated on the way out of SrcA/B according to its own
  // data format. This applies both to the Matrix Unit's arithmetic inputs and to the move datapath
  // used by MOVA2D/MOVB2A/MOVB2D, and it uses each operand's own format rather than SrcAStyle.
  // It does not change whether the datum counts as zero: a datum whose exponent only this truncation
  // makes zero (an FP16-class Fmt, exponent bits 4:0 zero and 7:5 not) still enters the arithmetic as a
  // nonzero datum, with exponent 0, rather than as zero. Unpackers never write such a datum for those
  // formats.
  if (TTArchitecture == Wormhole) {
    if (Fmt in {FP16, FP8, BFP8a, INT8}) {
      x &= 0x7FF1F; // drop high 3 exp bits
    } else if (Fmt in {BFP4a, BFP2a}) {
      x &= 0x7F81F; // drop high 3 exp bits and low 3 man bits
    } else if (Fmt != TF32) {
      x &= 0x7F8FF; // drop low 3 man bits
    }
  }
  return x;
}

int32_t ReadSrcInt8(uint19_t x, bool FlushDenormals) {
  // Src holds INT8 as Sign,Mag(10b),Exp(8b)
  // The exponent is ignored below, which is only valid because every INT8 datum is expected to
  // carry the fixed raw exponent of 16 that unpackers give to this type (or 0 when the magnitude
  // is zero); see SrcASrcB.md. Hardware treats it as a real exponent and aligns the two operands of
  // an integer add against it before adding, so if datums with differing exponents are combined,
  // the result is scaled relative to what this function describes, and can be zero if the exponents
  // are far enough apart. Software must therefore only present INT8 datums in this form, and any
  // nonconforming INT8 datum value is UnsupportedFunctionality.
  if (FlushDenormals && !(x & 0xFF)) return 0;
  uint1_t Sign = x >> 18;
  uint10_t Mag = (x >> 8) & 0x3ff;
  return Sign ? -(int32_t)Mag : (int32_t)Mag;
}

int32_t DstDecodeInt32(uint32_t x) {
  x = DstDecodeFP32(x);
  int32_t result = x & 0x7FFFFFFF;
  if (x & 0x80000000) {
    result = -result;
  }
  return result;
}

// Caller must ensure x != INT32_MIN; the Dst INT32 range is +/-(2**31 - 1)
uint32_t DstEncodeInt32(int32_t x) {
  if (x & 0x80000000) {
    x = 0x80000000 | -x; // two's complement to sign/magnitude
  }
  return DstEncodeFP32(x);
}

int32_t SaturateAddInt32(int32_t x, int32_t y) {
  int64_t Result64 = int64_t(x) + int64_t(y);
  if (Result64 > 0x7FFFFFFFLL) {
    return 0x7FFFFFFFLL;
  } else if (Result64 < -0x7FFFFFFFLL) {
    return -0x7FFFFFFFLL;
  } else {
    return int32_t(Result64);
  }
}

float SrcAFidelityBits(float x, uint2_t FidelityPhase) {
  union {uint32_t u; float f;} bits;
  bits.f = x;
  if ((FidelityPhase & 1) == 0) {
    bits.u &= 0xfff80000; // Sign, Exp, implicit 1 of Man, next four Man bits.
    return bits.f;
  } else {
    bits.u &= 0xfff83fff; // Isolate the next five Man bits not consumed by prior branch.
    return x - bits.f;
  }
}

float SrcBFidelityBits(float x, uint2_t FidelityPhase) {
  union {uint32_t u; float f;} bits;
  bits.f = x;
  if ((FidelityPhase & 2) == 0) {
    bits.u &= 0xfffe0000; // Sign, Exp, implicit 1 of Man, next six Man bits.
    return bits.f;
  } else {
    bits.u &= 0xfffe1fff; // Isolate the next four Man bits not consumed by prior branch.
    return x - bits.f;
  }
}

// The following ReadDst*/WriteDst* helpers describe the conversion between floating-point Dst
// storage and a `float` value in approximate terms only. Real hardware performs more complex
// rounding in the narrowing cases, and handles infinities, NaNs, and denormals according to
// chip-specific rules rather than strict IEEE 754.
float ReadDstFP32(uint32_t x) {
  // No precision change; only the storage bit layout differs from natural FP32.
  return std::bit_cast<float>(DstDecodeFP32(x));
}

uint32_t WriteDstFP32(float f) {
  // No precision change; only the storage bit layout differs from natural FP32.
  return DstEncodeFP32(std::bit_cast<uint32_t>(f));
}

float ReadDstBF16(uint16_t x) {
  // Widen BF16 to FP32 by shifting into the high 16 bits.
  return std::bit_cast<float>(uint32_t(DstDecodeBF16(x)) << 16);
}

uint16_t WriteDstBF16(float f) {
  // Narrow FP32 to BF16 by truncating the low 16 bits. Approximate; real hardware rounds.
  return DstEncodeBF16(std::bit_cast<uint32_t>(f) >> 16);
}

float ReadDstFP16(uint16_t x) {
  // Widen FP16 to FP32 by rebiasing the exponent and shifting the mantissa.
  // Approximate; does not handle zero, denormals, infinities, or NaNs.
  uint16_t bits = DstDecodeFP16(x);
  uint32_t Sign = uint32_t(bits & 0x8000) << 16;
  uint32_t Exp  = (uint32_t((bits >> 10) & 0x1f) + (127 - 15)) << 23;
  uint32_t Man  = uint32_t(bits & 0x3ff) << 13;
  return std::bit_cast<float>(Sign | Exp | Man);
}

uint16_t WriteDstFP16(float f) {
  // Narrow FP32 to FP16 by rebiasing the exponent and truncating the mantissa.
  // Approximate; real hardware rounds, and handles overflow/underflow/zero/
  // denormals/infinities/NaNs differently.
  uint32_t bits = std::bit_cast<uint32_t>(f);
  uint16_t Sign = (bits >> 16) & 0x8000;
  uint16_t Exp  = (((bits >> 23) & 0xff) - (127 - 15)) << 10;
  uint16_t Man  = (bits >> 13) & 0x3ff;
  return DstEncodeFP16(Sign | Exp | Man);
}

// The following SrcDecode* helpers describe the conversion from a Src datum to a `float` value in
// approximate terms only. In hardware, infinities, NaNs, zeros, and denormals are handled per
// chip-specific rules rather than strict IEEE 754.
float SrcDecodeTF32(uint19_t x) {
  // Src holds TF32 as Sign(1),Man(10),Exp(8) with bias 127.
  uint32_t Sign = uint32_t(x >> 18) << 31;
  uint32_t Exp  = uint32_t(x & 0xff) << 23;
  uint32_t Man  = uint32_t((x >> 8) & 0x3ff) << 13;
  return std::bit_cast<float>(Sign | Exp | Man);
}

float SrcDecodeBF16(uint19_t x) {
  // BF16 in Src has the same layout as TF32 with the low 3 mantissa bits unused.
  return SrcDecodeTF32(x & 0x7F8FF);
}

float SrcDecodeFP16(uint19_t x) {
  // Src holds FP16 as Sign(1),Man(10),Zero(3),Exp(5) with bias 15.
  // Approximate; does not handle zero, denormals, infinities, or NaNs.
  uint32_t Sign = uint32_t(x >> 18) << 31;
  uint32_t Exp  = (uint32_t(x & 0x1f) + (127 - 15)) << 23;
  uint32_t Man  = uint32_t((x >> 8) & 0x3ff) << 13;
  return std::bit_cast<float>(Sign | Exp | Man);
}

uint16_t RemoveLowMantissa(uint19_t x) {
  // Input is Sign,Man(10b),Exp(8b)
  // Output is Sign,Man(7b),Exp(8b) with Man taken from high 7b of input Man

  // It is expected that the input will be Src-style BF16, and therefore that
  // the low 3b of the input Man is zero. The output is Dst-style BF16. If
  // the input is instead Src-style TF32, then the low three bits of mantissa
  // are discarded, but there is a MOV[A,B]2D code path which can later reattach
  // these low three bits to form a Dst-style FP32/TF32.

  uint19_t Sign = x & (1 << 18);
  uint19_t ManHi = x & (0x7f << 11);
  uint19_t Exp = x & 0xff;
  return (Sign >> 3) | (ManHi >> 3) | Exp;
}

uint16_t RemoveHighExponent(uint19_t x) {
  // Input is Sign,Man(10b),Exp(8b)
  // Output is Sign,Man(10b),Exp(5b) with Exp taken from low 5b of input Exp

  // It is expected that the input will be Src-style FP16, and therefore that
  // the high 3b of the input Exp is zero. The output is Dst-style FP16.

  uint19_t Sign = x & (1 << 18);
  uint19_t Man = x & (0x3ff << 8);
  uint19_t ExpLo = x & 0x1f;
  return (Sign >> 3) | (Man >> 3) | ExpLo;
}
```
