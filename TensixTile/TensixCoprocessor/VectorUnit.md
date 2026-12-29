# Vector Unit (SFPU)

The Vector Unit (SFPU) performs arithmetic and manipulation on 32-bit floating-point values or 32-bit integers in [`LReg`](LReg.md). It can be considered as a general-purpose SIMD engine, consisting of 32 lanes of 32 bits.

The IPC and latency columns describe Wormhole and Blackhole. A row marked with chip names describes only those chips, and a "Quasar:" line gives what Quasar does where it differs.

> [!TIP]
> Compared to Wormhole, the Vector Unit (SFPU) in Blackhole gains new `SFPARECIP`, `SFPGT`, `SFPLE`, `SFPMUL24` instructions, new modes of the existing `SFPCAST`, `SFPPUSHC`, and `SFPSTOCHRND` instructions, small enhancements to the existing `SFPAND`, `SFPMAD`, `SFPOR`, and `SFPSHFT` instructions, small changes to the existing `SFPLOAD` and `SFPSTORE` instructions, and bugfixes to the existing `SFPPOPC` and `SFPSHFT2` instructions. It also clocks at 1.35 GHz rather than 1 GHz.

## Instructions

**FP32 arithmetic instructions, operating lanewise**

| Instruction | IPC | Latency | Approximate semantics (see instruction page for full details) |
|---|---|---|---|
| [`SFPADDI`](SFPADDI.md) | 1 | 2 cycles | `VD += BF16ToFP32(Imm16)` |
| [`SFPADD`](SFPADD.md) | 1 | 2 cycles | `VD =      VB + VC`<br/>Blackhole and Quasar: `VD =      ±VB ± VC` |
| [`SFPMAD`](SFPMAD.md) | 1 | 2 cycles | `VD = VA * VB + VC`<br/>Blackhole and Quasar: `VD = VA * ±VB ± VC` |
| [`SFPMUL`](SFPMUL.md) | 1 | 2 cycles | `VD = VA * VB`<br/>Blackhole and Quasar: `VD = VA * ±VB` |
| [`SFPMULI`](SFPMULI.md) | 1 | 2 cycles | `VD *= BF16ToFP32(Imm16)` |
| [`SFPLUT`](SFPLUT.md)&nbsp;(§) | 1 | 2 cycles | `VD = Lut8ToFp32(LReg[i] >> 8) * Abs(LReg[3]) + Lut8ToFp32(LReg[i])`<br/>Where `i` is `0` or `1` or `2`, depending on the magnitude of `LReg[3]` |
| [`SFPLUTFP32`](SFPLUTFP32.md)&nbsp;(†)&nbsp;(§) | 1 | 2 cycles | `VD = LReg[i] * Abs(LReg[3]) + LReg[4+i]`<br/>Where `i` is `0` or `1` or `2`, depending on the magnitude of `LReg[3]` |
| [`SFPLUTFP32`](SFPLUTFP32.md)&nbsp;(†)&nbsp;(§) | 1 | 2 cycles | `VD = Lut16ToFp32(LReg[i] >> 16) * Abs(LReg[3]) + Lut16ToFp32(LReg[i])`<br/>Where `i` is `0` or `1` or `2`, depending on the magnitude of `LReg[3]` |
| [`SFPLUTFP32`](SFPLUTFP32.md)&nbsp;(†)&nbsp;(§) | 1 | 2 cycles | `VD = Lut16ToFp32(LReg[i] >> j) * Abs(LReg[3]) + Lut16ToFp32(LReg[4+i] >> j)`<br/>Where, depending on the magnitude of `LReg[3]`, `i` is `0` or `1` or `2`, and `j` is `0` or `16` |
| [`SFPSWAP`](SFPSWAP.md)&nbsp;(†) | ≤ 1 | 2 cycles | `VD = Min(VC, VD)` and<br/>`VC = Max(VC, VD)` (simultaneous assignments)<br/>Quasar, with `Fp32`: -0 equals +0, and a NaN is neither smaller nor larger |
| [`SFPMOV`](SFPMOV.md)&nbsp;(†) | 1 | 1 cycle | `VD = -VC` |
| [`SFPSETSGN`](SFPSETSGN.md)&nbsp;(†) | 1 | 1 cycle | `VD = Abs(VC)` or `VD = -Abs(VC)` |
| [`SFPABS`](SFPABS.md)&nbsp;(†) | 1 | 1 cycle | `VD = Abs(VC)`, or `VD = VC` when `VC` is NaN |
| [`SFPARECIP`](SFPARECIP.md)&nbsp;(Blackhole) | 1 | 1 cycle | `VD = Approximate(1.0 / VC)` or<br/>`VD = VB ≤ -0 ? Approximate(1.0 / Abs(VC)) : VC` or<br/><code>VD = Approximate(e<sup>Abs(VC)</sup>) * (VC ≤ -0 ? -1 : +1)</code> |
| [`SFPNONLINEAR`](SFPNONLINEAR.md)&nbsp;(Quasar) |  |  | `VD = Approximate(1.0 / VC)` or<br/>`VD = VC.Sign ? Approximate(1.0 / VC) : VC` or<br/>`VD = Max(VC, 0)` or<br/>`VD = Approximate(Sqrt(VC))` or<br/><code>VD = Approximate(e<sup>VC</sup>)</code> or<br/>`VD = Approximate(Tanh(VC))` |
| [`SFPGT`](SFPGT.md)&nbsp;(†)&nbsp;(Blackhole) | 1 | 1 cycle | Set per-lane flags based on `VD >  VC`, where -NaN &lt; -Inf &lt; ... &lt; -0 &lt; +0 &lt; ... &lt; +Inf &lt; +NaN |
| [`SFPLE`](SFPLE.md)&nbsp;(†)&nbsp;(Blackhole) | 1 | 1 cycle | Set per-lane flags based on `VD <= VC`, where -NaN &lt; -Inf &lt; ... &lt; -0 &lt; +0 &lt; ... &lt; +Inf &lt; +NaN |
| [`SFPGT`](SFPGT.md)&nbsp;(†)&nbsp;(Quasar) |  |  | With `Fp32`: set per-lane flags based on `VD >  VC`, where -0 == +0 and every comparison with a NaN is false |
| [`SFPLE`](SFPLE.md)&nbsp;(†)&nbsp;(Quasar) |  |  | With `Fp32`: set per-lane flags based on `VD <= VC`, where -0 == +0 and every comparison with a NaN is false |
| [`SFPLZ`](SFPLZ.md)&nbsp;(†) | 1 | 1 cycle | Set per-lane flags based on `VC != 0` or `VC == 0` |
| [`SFPSETCC`](SFPSETCC.md)&nbsp;(†) | 1 | 1 cycle | Provided that `VC` is neither negative zero nor any kind of NaN:<br/>Set per-lane flags based on `VC < 0` or `VC != 0` or `VC >= 0` or `VC == 0` |

**FP32 field manipulation instructions (sign, exponent, mantissa), operating lanewise**

| Instruction | IPC | Latency | Approximate semantics (see instruction page for full details) |
|---|---|---|---|
| [`SFPDIVP2`](SFPDIVP2.md)&nbsp;(†) | 1 | 1 cycle | `VD = {VC.Sign, VC.Exp + Imm8, VC.Mant}`, or `VD = VC` when `VC` is NaN/Inf |
| [`SFPDIVP2`](SFPDIVP2.md)&nbsp;(†) | 1 | 1 cycle | `VD = {VC.Sign,          Imm8, VC.Mant}` |
| [`SFPSETEXP`](SFPSETEXP.md) | 1 | 1 cycle | `VD = {VC.Sign, VD.Mant & 255, VC.Mant}` or<br/>`VD = {VC.Sign, VD.Exp       , VC.Mant}` or<br/>`VD = {VC.Sign,          Imm8, VC.Mant}` |
| [`SFPSETMAN`](SFPSETMAN.md) | 1 | 1 cycle | `VD = {VC.Sign, VC.Exp       , VD.Mant}` or<br/>`VD = {VC.Sign, VC.Exp       , Imm12 << 11}` |
| [`SFPSETSGN`](SFPSETSGN.md)&nbsp;(†) | 1 | 1 cycle | `VD = {VD.Sign, VC.Exp       , VC.Mant}` or<br/>`VD = {   Imm1, VC.Exp       , VC.Mant}` |
| [`SFPEXMAN`](SFPEXMAN.md) | 1 | 1 cycle | `VD = {      0,         !Imm1, VC.Mant}` |
| [`SFPEXEXP`](SFPEXEXP.md) | 1 | 1 cycle | `VD = VC.Exp` or `VD = VC.Exp - 127` (‡) |
| [`SFPSETCC`](SFPSETCC.md)&nbsp;(†) | 1 | 1 cycle | Set flags based on `VC.Sign` |

**Two's complement integer arithmetic instructions, operating lanewise**

| Instruction | IPC | Latency | Approximate semantics (see instruction page for full details) |
|---|---|---|---|
| [`SFPMUL24`](SFPMUL24.md)&nbsp;(†)&nbsp;(Blackhole,&nbsp;Quasar) | 1 | 2 cycles | `VD = (VA * VB) & 0x7fffff` or<br/>`VD = ((VA & 0x7fffff) * (VB & 0x7fffff)) >> 23` |
| [`SFPIADD`](SFPIADD.md) | 1 | 1 cycle | `VD = VC ± VD` or `VD = VC ± Imm11` (‡) |
| [`SFPABS`](SFPABS.md)&nbsp;(†) | 1 | 1 cycle | `VD = Abs(VC)`, or `VD = VC` when `VC` is -2<sup>31</sup><br/>Quasar: <code>VD = 2<sup>31</sup>-1</code> when `VC` is -2<sup>31</sup> |
| [`SFPCAST`](SFPCAST.md)&nbsp;(†)&nbsp;(Blackhole) | 1 | 1 cycle | `VD = Abs(VC)`, or `VD = VC` when `VC` is -2<sup>31</sup> |
| [`SFPSETCC`](SFPSETCC.md)&nbsp;(†) | 1 | 1 cycle | Set per-lane flags based on `VC < 0` or `VC != 0` or `VC >= 0` or `VC == 0` |
| [`SFPGT`](SFPGT.md)&nbsp;(†)&nbsp;(Quasar) |  |  | `VD = VD >  VC ? -1 : 0` (‡) |
| [`SFPLE`](SFPLE.md)&nbsp;(†)&nbsp;(Quasar) |  |  | `VD = VD <= VC ? -1 : 0` (‡) |
| [`SFPSWAP`](SFPSWAP.md)&nbsp;(†)&nbsp;(Quasar) |  |  | `VD = Min(VC, VD)` and<br/>`VC = Max(VC, VD)` (simultaneous assignments) |

**Sign-magnitude integer arithmetic instructions, operating lanewise**

| Instruction | IPC | Latency | Approximate semantics (see instruction page for full details) |
|---|---|---|---|
| [`SFPMUL24`](SFPMUL24.md)&nbsp;(†)&nbsp;(Blackhole,&nbsp;Quasar) | 1 | 2 cycles | `VD = (Abs(VA) * Abs(VB)) & 0x7fffff` or<br/>`VD = ((Abs(VA) & 0x7fffff) * (Abs(VB) & 0x7fffff)) >> 23` |
| [`SFPGT`](SFPGT.md)&nbsp;(†)&nbsp;(Blackhole) | 1 | 1 cycle | <code>VD = VD >  VC ? -(2<sup>31</sup>-1) : +0</code>, where -0 &lt; +0 (‡) |
| [`SFPLE`](SFPLE.md)&nbsp;(†)&nbsp;(Blackhole) | 1 | 1 cycle | <code>VD = VD <= VC ? -(2<sup>31</sup>-1) : +0</code>, where -0 &lt; +0 (‡) |
| [`SFPMOV`](SFPMOV.md)&nbsp;(†) | 1 | 1 cycle | `VD = -VC` |
| [`SFPSETSGN`](SFPSETSGN.md)&nbsp;(†) | 1 | 1 cycle | `VD = Abs(VC)` or `VD = -Abs(VC)` |
| [`SFPSTOCHRND`](SFPSTOCHRND.md#reduce-range-of-sign-magnitude-integer)&nbsp;(†) | 1 | 1 cycle | `VD = Min(Round(Abs(VC) >> (VB % 32)), 255)` or<br/>`VD = Min(Round(Abs(VC) >> Imm5), 255)` |
| [`SFPSTOCHRND`](SFPSTOCHRND.md#reduce-range-of-sign-magnitude-integer)&nbsp;(†) | 1 | 1 cycle | `VD = Clamp(Round(VC >> (VB % 32)), ±127)` or<br/>`VD = Clamp(Round(VC >> Imm5), ±127)` |
| [`SFPLZ`](SFPLZ.md)&nbsp;(†) | 1 | 1 cycle | Set per-lane flags based on `VC != 0` or `VC == 0` |
| [`SFPSETCC`](SFPSETCC.md)&nbsp;(†) | 1 | 1 cycle | Provided that `VC` is not negative zero:<br/>Set per-lane flags based on `VC < 0` or `VC != 0` or `VC >= 0` or `VC == 0` |
| [`SFPSWAP`](SFPSWAP.md)&nbsp;(†)&nbsp;(Wormhole,&nbsp;Blackhole) | ≤ 1 | 2 cycles | `VD = Min(VC, VD)` and<br/>`VC = Max(VC, VD)` (simultaneous assignments) |

**Bit manipulation instructions (32 bits, unsigned), operating lanewise**

| Instruction | IPC | Latency | Approximate semantics (see instruction page for full details) |
|---|---|---|---|
| [`SFPAND`](SFPAND.md) | 1 | 1 cycle | `VD &= VC`<br/>[Blackhole](SFPAND.md): `VD = VB & VC` |
| [`SFPOR`](SFPOR.md) | 1 | 1 cycle | `VD \|= VC`<br/>[Blackhole](SFPOR.md): `VD = VB \| VC` |
| [`SFPXOR`](SFPXOR.md) | 1 | 1 cycle | `VD ^= VC` |
| [`SFPNOT`](SFPNOT.md) | 1 | 1 cycle | `VD = ~VC` |
| [`SFPLZ`](SFPLZ.md)&nbsp;(†) | 1 | 1 cycle | `VD = CountLeadingZeros(VC)` (‡) |
| [`SFPSHFT`](SFPSHFT.md) | 1 | 1 cycle | `VD = VD << ( VC % 32)` or `VD = VD <<  Imm5` or<br/>`VD = VD >> (-VC % 32)` or `VD = VD >> -Imm5`<br/>[Blackhole](SFPSHFT.md): `VD = VD <<  ( VC % 32)` or `VD = VC <<   Imm5` or<br/>`VD = VD >>  (-VC % 32)` or `VD = VC >>  -Imm5` or<br/>`VD = VD >>> (-VC % 32)` or `VD = VC >>> -Imm5`<br/>Quasar: a shift of 32 or more places gives 0, or all ones for an arithmetic right shift of a negative value |
| [`SFPSHFT2`](SFPSHFT2.md)&nbsp;(†) | 1 | 1 cycle | `VD = VB << ( VC % 32)` or<br/>`VD = VB >> (-VC % 32)`<br/>Quasar: `VD = VD << VC` or `VD = VD >> -VC`, or `VD = 0` when `VC` is outside -31 to 31 |

**Data type conversion instructions, operating lanewise**

| Instruction | IPC | Latency | Approximate semantics (see instruction page for full details) |
|---|---|---|---|
| [`SFPCAST`](SFPCAST.md) | 1 | 1 cycle | `VD = SignMag32ToFp32(VC)` |
| [`SFPCAST`](SFPCAST.md)&nbsp;(†)&nbsp;(Blackhole) | 1 | 1 cycle | `VD = SignMag32ToInt32(VC)`, or <code>VD = -2<sup>31</sup></code> when `VC` is -0 |
| [`SFPCAST`](SFPCAST.md)&nbsp;(†)&nbsp;(Blackhole) | 1 | 1 cycle | `VD = Int32ToSignMag32(VC)`, or `VD = -0` when `VC` is -2<sup>31</sup> |
| [`SFPCAST`](SFPCAST.md)&nbsp;(†)&nbsp;(Quasar) |  |  | `VD = SignMag32ToInt32(VC)`, or `VD = 0` when `VC` is -0 |
| [`SFPCAST`](SFPCAST.md)&nbsp;(†)&nbsp;(Quasar) |  |  | `VD = Int32ToSignMag32(VC)`, or <code>VD = -(2<sup>31</sup>-1)</code> when `VC` is -2<sup>31</sup> |
| [`SFPCAST`](SFPCAST.md)&nbsp;(†)&nbsp;(Quasar) |  |  | `VD = Fp32ToSignMag32(Round(VC))`, saturating at ±(2<sup>31</sup>-1), rounding to nearest with ties to even after truncation to 8 fraction bits, or stochastically |
| [`SFPSTOCHRND`](SFPSTOCHRND.md#reduce-floating-point-precision)&nbsp;(†) | 1 | 1 cycle | `VD = Fp32ToBf16(VC) << 16` or<br/>`VD = Fp32ToTf32(VC)` |
| [`SFPSTOCHRND`](SFPSTOCHRND.md#convert-floating-point-to-integer)&nbsp;(†) | 1 | 1 cycle | `VD = Fp32ToInt32(Min(Abs(VC), 255))` or<br/>`VD = Fp32ToInt32(Min(Abs(VC), 65535))` |
| [`SFPSTOCHRND`](SFPSTOCHRND.md#convert-floating-point-to-integer)&nbsp;(†) | 1 | 1 cycle | `VD = Fp32ToSignMag32(Clamp(VC, ±127))` or<br/>`VD = Fp32ToSignMag32(Clamp(VC, ±32767))` |
| [`SFPLOADI`](SFPLOADI.md) | 1 | 1 cycle | `VD = Bf16ToFp32(Imm16)` or<br/>`VD = Fp16ToFp32(Imm16)` or<br/>`VD = Imm16` or<br/>`VD = ±Imm15` or<br/>`VD.High16 = Imm16` or<br/>`VD.Low16 = Imm16` |

**Data movement instructions**

| Instruction | IPC | Latency | Approximate semantics (see instruction page for full details) |
|---|---|---|---|
| [`SFPLOAD`](SFPLOAD.md) | 1 | 1 cycle | `VD = Dst[R:R+4, 0:15:2]` or `VD = Dst[R:R+4, 1:16:2]`<br/>Quasar: can also load from `SrcS` |
| [`SFPSTORE`](SFPSTORE.md) | 1 | 1 cycle | `Dst[R:R+4, 0:15:2] = VD` or `Dst[R:R+4, 1:16:2] = VD`<br/>Quasar: can also store to `SrcS` |
| [`SFPLOADMACRO`](SFPLOADMACRO.md) | 1 | Complex | Like `SFPLOAD`, then schedule up to four additional vector instructions |
| [`SFPMOV`](SFPMOV.md)&nbsp;(†) | 1 | 1 cycle | `VD = VC` |
| [`SFPCONFIG`](SFPCONFIG.md)&nbsp;(†) | 1 | 1 cycle | `VD = Broadcast(LReg[0][0:8])` (when 11 ≤ `VD` ≤ 14) |
| [`SFPSWAP`](SFPSWAP.md)&nbsp;(†) | ≤ 1 | 2 cycles | `VD = VC` and<br/>`VC = VD` (simultaneous assignments) |
| [`SFPTRANSP`](SFPTRANSP.md) | 1 | 1 cycle | Within each column, transpose rows of `LReg[0:4]` and of `LReg[4:8]` |
| [`SFPSHFT2`](SFPSHFT2.md)&nbsp;(†) | ≤ 1 | 2 cycles | `VD = RotateLanesRight(VC)` or<br/>`VD = ShiftLanesRight(VC)` |
| [`SFPSHFT2`](SFPSHFT2.md)&nbsp;(†) | 1 | 1 cycle | `LReg[0] = LReg[1]` and<br/>`LReg[1] = LReg[2]` and<br/>`LReg[2] = LReg[3]` and<br/>`LReg[3] = Zeroes` (simultaneous assignments) |
| [`SFPSHFT2`](SFPSHFT2.md)&nbsp;(†) | 1 | 1 cycle | `LReg[0] = LReg[1]` and<br/>`LReg[1] = LReg[2]` and<br/>`LReg[2] = LReg[3]` and<br/>`LReg[3] = {LReg[0][8:32], Zeroes[0:8]}` (simultaneous assignments) |
| [`SFPSHFT2`](SFPSHFT2.md)&nbsp;(†) | ≤ 1 | 2 cycles | `LReg[0] = LReg[1]` and<br/>`LReg[1] = LReg[2]` and<br/>`LReg[2] = LReg[3]` and<br/>`LReg[3] = RotateLanesRight(VC)` (simultaneous assignments) |

**Conditional execution instructions**

| Instruction | IPC | Latency | Approximate semantics (see instruction page for full details) |
|---|---|---|---|
| [`SFPENCC`](SFPENCC.md) | 1 | 1 cycle | Enable or disable conditional execution |
| [`SFPSETCC`](SFPSETCC.md)&nbsp;(†) | 1 | 1 cycle | Set per-lane flags based on `VC < 0` or `VC != 0` or `VC >= 0` or `VC == 0` |
| [`SFPPUSHC`](SFPPUSHC.md) | 1 | 1 cycle | Push flags onto flag stack<br/>Blackhole and Quasar: Push flags onto flag stack or mutate top of flag stack |
| [`SFPCOMPC`](SFPCOMPC.md) | 1 | 1 cycle | SIMT mapping of `else` in context of `if` / `else` |
| [`SFPPOPC`](SFPPOPC.md) | 1 | 1 cycle | Pop or peek flag stack |

**Other instructions**

| Instruction | IPC | Latency | Approximate semantics (see instruction page for full details) |
|---|---|---|---|
| [`SFPCONFIG`](SFPCONFIG.md)&nbsp;(†) | 1 | ≤&nbsp;2&nbsp;cycles | `Configuration = Broadcast(LReg[0][0:8])` or `Configuration = Imm16`<br/>Quasar: also `LutCoefficients` |
| [`SFPMOV`](SFPMOV.md)&nbsp;(†) | 1 | 1 cycle | `VD = Configuration` |
| [`SFPMOV`](SFPMOV.md)&nbsp;(†) | 1 | 1 cycle | `VD = AdvancePRNG()` |
| [`SFPNOP`](SFPNOP.md) | 1 | 1 cycle | Causes no effects<br/>Quasar: can hand on a `Dst` bank and `SrcS` banks |

(†) This row is describing one possible mode or interpretation of the instruction; other rows describe its other modes or interpretations.

(‡) Can also set per-lane flags.

(§) On Quasar, [`LutCoefficients[Lane][0]`](#lut-coefficients), `LutCoefficients[Lane][1]` and `LReg[11]` take the place of `LReg[0]`, `LReg[1]` and `LReg[2]`, and `LReg[12]`, `LReg[13]` and `LReg[14]` that of `LReg[4]`, `LReg[5]` and `LReg[6]`.

## Sub-units

The Vector Unit (SFPU) is composed of five sub-units: load, simple, MAD, round, and store. The Vector Unit (SFPU) can only accept one instruction per cycle from the outside world, so by default four fifths of the Vector Unit (SFPU) is always idle. To have more than one sub-unit active at a time, [`SFPLOADMACRO`](SFPLOADMACRO.md) needs to be used.

## Late writes (Blackhole)

On Blackhole, [`SFPMAD`](SFPMAD.md) and the other instructions whose instruction scheduling is as per `SFPMAD` write their result a cycle late, and the automatic stalling misses some reads of that result by the instruction on the next cycle ([details](SFPMAD.md#instruction-scheduling)). The instruction descriptions check those reads against:

```c
uint8_t LateWritten[32] = {0};     // Bit i set: the instruction on the previous cycle wrote this lane's LReg[i] late
uint8_t LateWrittenNext[32] = {0}; // Bit i set: the instruction on this cycle writes this lane's LReg[i] late
```

At the start of every cycle, `LateWritten` takes the value of `LateWrittenNext`, and `LateWrittenNext` becomes 0. An instruction which writes `LReg[i]` late sets bit `i` of `LateWrittenNext` in each lane it writes, and an instruction whose read the automatic stalling misses gives an `UnpredictableValue()` result when that read (where its functional model makes it) meets a bit of `LateWritten`, as the functional models of most of them show ([`SFPARECIP`](SFPARECIP.md), [`SFPCONFIG`](SFPCONFIG.md), [`SFPSWAP`](SFPSWAP.md) and [`SFPSHFT2`](SFPSHFT2.md) give it only in [`SFPMAD`'s table](SFPMAD.md#instruction-scheduling)).

### Automatic stalling (Blackhole)

On Blackhole, the thread stalls for one cycle before issuing a Vector Unit (SFPU) instruction other than [`SFPNOP`](SFPNOP.md) when the Vector Unit instruction on the previous cycle is [`SFPSWAP`](SFPSWAP.md), or [`SFPSHFT2`](SFPSHFT2.md) with `Mod1` of 2, 3 or 4, or writes late an `LReg` that this instruction reads, as the table below gives both. The stalling decides from the two instructions' fields alone: not from the contents of any `LReg`, not from which lanes are enabled, and not from whether the instruction's mode, or a `VD` of 8 or more, means that it never makes the read or the write. A field of 8 to 15 names no `LReg` in this table, as only `LReg[0]` through `LReg[7]` are written late. Only the Vector Unit instruction on the previous cycle counts, and an instruction the thread stalls before reads after the late write has landed, so none of its reads is missed: after a cycle in which the Vector Unit starts no instruction (a stall, or a cycle in which the thread issues an instruction for another unit, such as a Tensix [`NOP`](NOP.md)), `LateWritten` is 0 and the next Vector Unit instruction does not stall, even after `SFPSWAP` or `SFPSHFT2`. A read that the table leaves out, of an `LReg` the instruction on the previous cycle wrote late, is a read the automatic stalling misses.

| Instruction | `LReg`s it reads, as the stalling sees them | `LReg`s it writes late |
|---|---|---|
| [`SFPMAD`](SFPMAD.md), [`SFPADD`](SFPADD.md), [`SFPMUL`](SFPMUL.md), [`SFPMUL24`](SFPMUL24.md) | `VA`, `VB` and `VC`; with `SFPMAD_MOD1_INDIRECT_VD`, `LReg[7]` too; with `SFPMAD_MOD1_INDIRECT_VA`, `LReg[0]` through `LReg[7]` | `VD`; with `SFPMAD_MOD1_INDIRECT_VD`, `LReg[0]` through `LReg[7]` |
| [`SFPMULI`](SFPMULI.md), [`SFPADDI`](SFPADDI.md) | `VD`; with `SFPMAD_MOD1_INDIRECT_VD`, `LReg[7]` too | `VD`; with `SFPMAD_MOD1_INDIRECT_VD`, `LReg[0]` through `LReg[7]` |
| [`SFPLUT`](SFPLUT.md) | `LReg[0]` through `LReg[3]`; with `SFPLUT_MOD0_INDIRECT_VD`, `LReg[7]` too | `VD`; with `SFPLUT_MOD0_INDIRECT_VD`, `LReg[0]` through `LReg[7]` |
| [`SFPLUTFP32`](SFPLUTFP32.md) | `LReg[0]` through `LReg[6]`; with `SFPLUTFP32_MOD1_INDIRECT_VD` set in `Mod1Mirror`, `LReg[0]` through `LReg[7]` | `VD`; with `SFPLUTFP32_MOD1_INDIRECT_VD` set in `Mod1Mirror`, `LReg[0]` through `LReg[7]` |
| [`SFPSTORE`](SFPSTORE.md) | `VD` | None |
| [`SFPIADD`](SFPIADD.md), [`SFPSHFT`](SFPSHFT.md), [`SFPMOV`](SFPMOV.md), [`SFPABS`](SFPABS.md), [`SFPNOT`](SFPNOT.md), [`SFPLZ`](SFPLZ.md), [`SFPCAST`](SFPCAST.md), [`SFPSETCC`](SFPSETCC.md), [`SFPDIVP2`](SFPDIVP2.md), [`SFPEXEXP`](SFPEXEXP.md), [`SFPEXMAN`](SFPEXMAN.md) | `VC` | None |
| [`SFPAND`](SFPAND.md), [`SFPOR`](SFPOR.md), [`SFPXOR`](SFPXOR.md), [`SFPLE`](SFPLE.md), [`SFPGT`](SFPGT.md) | `VC` and `VD` | None |
| [`SFPSETEXP`](SFPSETEXP.md), [`SFPSETMAN`](SFPSETMAN.md), [`SFPSETSGN`](SFPSETSGN.md) | `VC`; with bit 0 of `Mod1` set (`_MOD1_ARG_IMM`), `VD` too | None |
| [`SFPARECIP`](SFPARECIP.md) | `VC`; with `Mod1` of 1 (`SFPARECIP_MOD1_COND_RECIP`), `VD` too | None |
| [`SFPSTOCHRND`](SFPSTOCHRND.md) | `VC`; unless bit 3 of the instruction (`UseImm5`, which the floating-point flavors leave 0) is set, `VB` too | None |
| [`SFPSHFT2`](SFPSHFT2.md) | With `Mod1` of 0: `LReg[1]` through `LReg[3]`; 1: `LReg[0]` through `LReg[3]`; 5: `VC` and `VD`; 6: `VD`; any other: none | None |
| [`SFPTRANSP`](SFPTRANSP.md) | `LReg[0]` through `LReg[7]` | None |
| Any other, e.g. [`SFPLOAD`](SFPLOAD.md), [`SFPLOADI`](SFPLOADI.md), [`SFPSWAP`](SFPSWAP.md), [`SFPCONFIG`](SFPCONFIG.md) | None | None |

## Instruction scheduling

On Quasar, the [rules of `SFPMAD`](SFPMAD.md#instruction-scheduling) for the Vector Unit (SFPU) instruction after one that writes an `LReg` a cycle late, where the automatic stalling misses a read of that `LReg` or a write of half of it, are a function over the Wait Gate's [instruction history](WaitGate.md#instruction-history): `LRegAfterLateWrite` returns `LaterUnpredictable` when the `LReg` that `Later` reads is `UnpredictableValue()`, and `KeptHalfUnpredictable` when the half of it that `Later` should keep is. Only an unrelated Vector Unit instruction between the two orders them, from whichever thread, and only when it was issued after `Earlier` and before `Later` as `IssuedAfter` says; an instruction for another unit, such as a Tensix [`NOP`](NOP.md) or a [`STALLWAIT`](STALLWAIT.md), doesn't count.

```c
enum LRegRace : uint2_t {
  InOrder,               // As if Earlier finished before Later started
  LaterUnpredictable,    // The LReg that Later reads is UnpredictableValue in every lane
  KeptHalfUnpredictable, // The half of the LReg that Later should keep is UnpredictableValue
};

// The LRegs among LReg[0] through LReg[7] that Insn writes a cycle late (bit i: LReg[i]): its LReg[VD] for an
// instruction under SFPMAD's next-cycle rule, or all eight with an indirect VD.
uint8_t LateLRegWrites(const IssuedInstruction& Insn);

// The LRegs among LReg[0] through LReg[7] that Insn reads in a way the automatic stalling doesn't see (SFPMAD's table).
uint8_t UnseenLRegReads(const IssuedInstruction& Insn);

// The LRegs among LReg[0] through LReg[7] that Insn writes half of, keeping the other half: SFPLOADI where its
// functional model's HalfWidth is true, SFPLOAD with MOD0_FMT_HI16_ONLY or MOD0_FMT_LO16_ONLY.
uint8_t HalfLRegWrites(const IssuedInstruction& Insn);

// The LRegs among LReg[0] through LReg[7] that Insn reads or writes.
uint8_t LRegAccesses(const IssuedInstruction& Insn);

// Whether a Vector Unit instruction that accesses none of the LRegs Earlier writes late was issued after Earlier and
// before Later, as IssuedAfter says.
bool UnrelatedVectorUnitInstructionBetween(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  for (const auto& Thread : Issued) {
    for (const auto& Insn : Thread) {
      if (BlockMaskBits(Insn.Opcode) == 0x100 && (LRegAccesses(Insn) & LateLRegWrites(Earlier)) == 0 &&
          IssuedAfter(Insn, Earlier) && IssuedAfter(Later, Insn)) {
        return true;
      }
    }
  }
  return false;
}

LRegRace LRegAfterLateWrite(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  if (TTArchitecture == Quasar) {
    if ((LateLRegWrites(Earlier) & UnseenLRegReads(Later)) != 0 &&
        !UnrelatedVectorUnitInstructionBetween(Earlier, Later)) {
      return LaterUnpredictable;
    }
    if ((LateLRegWrites(Earlier) & HalfLRegWrites(Later)) != 0 &&
        !UnrelatedVectorUnitInstructionBetween(Earlier, Later)) {
      return KeptHalfUnpredictable;
    }
  }
  return InOrder;
}
```

## `lanewise`

In instruction descriptions, `lanewise` itself is shorthand for `for (unsigned Lane = 0; Lane < 32; ++Lane)`, and then various shorthands apply _within_ a `lanewise` block:

|Syntax|Shorthand for|
|---|---|
|`LReg[i]`|`LReg[i][Lane]`|
|`LaneEnabled`|`LaneEnabled[Lane]`|
|`LaneFlags`|`LaneFlags[Lane]`|
|`UseLaneFlagsForLaneEnable`|`UseLaneFlagsForLaneEnable[Lane]`|
|`FlagStack`|`FlagStack[Lane]`|
|`LaneConfig`|`LaneConfig[Lane]`|
|`LoadMacroConfig`|`LoadMacroConfig[Lane]`|
|`LateWritten`|`LateWritten[Lane]`|
|`LateWrittenNext`|`LateWrittenNext[Lane]`|
|`AdvancePRNG()`|`AdvancePRNG(Lane)`|

## Lane Predication Masks

```c
bool LaneFlags[32] = {false};
bool UseLaneFlagsForLaneEnable[32] = {false};
struct FlagStackEntry {
  bool LaneFlags;
  bool UseLaneFlagsForLaneEnable;
};
struct {
  FlagStackEntry Entries[8] = UnpredictableValue(); // no power-on reset value
  uint4_t Ptr = 0; // Number of entries in use (see below for values above 8)

  bool IsEmpty() { return Ptr == 0; }
  uint32_t Size() { return Ptr; }
  FlagStackEntry Top() {
    if (Ptr == 0) { return {.LaneFlags = false, .UseLaneFlagsForLaneEnable = false}; }
    return Entries[(Ptr + 7) % 8];
  }
  void ReplaceTop(FlagStackEntry e) { Entries[(Ptr + 7) % 8] = e; } // Ptr == 0 replaces Entries[7]
  void Push(FlagStackEntry e) { Entries[Ptr % 8] = e; Ptr += 1; }    // Ptr == 15 wraps to 0
  void Pop() { Ptr -= 1; }                                            // Ptr == 0 wraps to 15
} FlagStack[32];
```

Software must not push onto a full stack, pop from an empty one, or (on Blackhole and Quasar) replace the top of an empty one; the instruction descriptions mark each of these as `NonContractualBehavior`, and current hardware does what the definitions above say. While `Ptr` is above 8, everything [`SFPPUSHC`](SFPPUSHC.md), [`SFPPOPC`](SFPPOPC.md), [`SFPCOMPC`](SFPCOMPC.md) and (on Blackhole and Quasar) the stack-mutating modes of [`SFPLE`](SFPLE.md) and [`SFPGT`](SFPGT.md) do with the stack is likewise `NonContractualBehavior`, as defined above.

Software is encouraged to set `UseLaneFlagsForLaneEnable` to `true` and then always leave it as `true`, though it doesn't have to.

In instruction descriptions, `LaneEnabled[Lane]` is shorthand for `IsLaneEnabled(Lane)`, whose definition is:

```c
bool IsLaneEnabled(uint32_t Lane) {
  if (LaneConfig[Lane & 7].ROW_MASK.Bit[Lane / 8]) {
    return false;
  } else if (UseLaneFlagsForLaneEnable[Lane]) {
    return LaneFlags[Lane];
  } else {
    return true;
  }
}
```

[`SFPENCC`](SFPENCC.md) changes `UseLaneFlagsForLaneEnable`. `LaneFlags` can be set by the [`SFPENCC`](SFPENCC.md), [`SFPSETCC`](SFPSETCC.md), [`SFPIADD`](SFPIADD.md), [`SFPLZ`](SFPLZ.md), and [`SFPEXEXP`](SFPEXEXP.md) instructions, and on Blackhole and Quasar also by [`SFPLE`](SFPLE.md) and [`SFPGT`](SFPGT.md).

The `FlagStack` is used by the [`SFPPUSHC`](SFPPUSHC.md), [`SFPPOPC`](SFPPOPC.md), and [`SFPCOMPC`](SFPCOMPC.md) instructions. Compilers are encouraged to map SIMT `if` / `else` onto this stack. Some kinds of non-uniform control flow can also be accommodated using the `SFPMAD_MOD1_INDIRECT_VA` and/or `SFPMAD_MOD1_INDIRECT_VD` mode flags of the [`SFPMAD`](SFPMAD.md), [`SFPMULI`](SFPMULI.md), and [`SFPADDI`](SFPADDI.md) instructions (and on Blackhole [`SFPMUL24`](SFPMUL24.md)).

## LUT coefficients

Only Quasar has these coefficients.

```c
uint32_t LutCoefficients[32][2] = {0}; // Quasar only
```

[`SFPCONFIG`](SFPCONFIG.md) writes `LutCoefficients` from `LReg[0]`, lanes `Lane`, `Lane + 8`, `Lane + 16` and `Lane + 24` alike, and [`SFPLUT`](SFPLUT.md) and [`SFPLUTFP32`](SFPLUTFP32.md) read it. No other instruction reads or writes it.

## PRNG

Some modes of the [`SFPMOV`](SFPMOV.md), [`SFPCAST`](SFPCAST.md), and [`SFPSTOCHRND`](SFPSTOCHRND.md) instructions make use of a hardware PRNG, the behavior of which is:

```c
uint32_t PRNGState[32]; // On Quasar, 0 after reset

uint32_t StepPRNG(uint32_t State) {
  uint32_t Taps = std::popcount(State & (TTArchitecture == Quasar ? 0xC0000401u : 0x80200003u));
  return (~Taps << 31) | (State >> 1);
}

uint32_t AdvancePRNG(uint32_t Lane) {
  if (TTArchitecture == Quasar && IsPRNGOverridden(Lane)) {
    // Held at the override's value: the read returns its next state, and the state stays at the value.
    PRNGState[Lane] = Config.PRNG_SEED_OVERRIDE_DATA_seed_override;
    return StepPRNG(PRNGState[Lane]);
  }
  PRNGState[Lane] = StepPRNG(PRNGState[Lane]);
  return PRNGState[Lane];
}

bool IsPRNGOverridden(uint32_t Lane) { // Quasar only
  return Config.PRNG_SEED_OVERRIDE_CTRL_override_en
      && (Config.PRNG_SEED_OVERRIDE_CTRL_prng_id & 0x1ff) == 128 + 2 * Lane;
}
```

On Quasar, the seed override holds one lane's PRNG. While the override is enabled and names that lane's PRNG (`IsPRNGOverridden`), a write of either override word sets that lane's state to `Config.PRNG_SEED_OVERRIDE_DATA_seed_override` at once, as `AdvancePRNG` shows; when `override_en` is cleared, the lane continues from that value. Any other value of `prng_id` holds no Vector Unit lane. Writing `PRNG_SEED_Seed_Val` while `override_en` is set is `UnsupportedFunctionality`.

Writing to `Config.PRNG_SEED_Seed_Val_ADDR32` (see [backend configuration](BackendConfiguration.md#special-cases)) seeds every lane's PRNG, though each lane ends up with a different state:

```c
uint32_t StepSeederPRNG(uint32_t State) { // Quasar's seeder has its own LFSR
  uint32_t Taps = std::popcount(State & 0xD0A00001u);
  return (~Taps << 31) | (State >> 1);
}

void SeedPRNGs(uint32_t Seed) {
  for (unsigned Lane = 0; Lane < 32; ++Lane) {
    uint32_t Steps = (TTArchitecture == Quasar ? 192 : TTArchitecture == Blackhole ? 97 : 96) - 2 * Lane;
    uint32_t S = Seed;
    for (unsigned i = 0; i < Steps; ++i) {
      S = TTArchitecture == Quasar ? StepSeederPRNG(S) : StepPRNG(S);
    }
    PRNGState[Lane] = S;
  }
}
```

On Wormhole and Blackhole, the seeding is not instantaneous: the hardware hands out the lanes' seeds one at a time, lane 31 first and lane 0 last. Until a lane's seed arrives, `AdvancePRNG` returns values from that lane's old state, and the seed then replaces whatever state that left, so software must wait at least the time given below for its chip after writing `PRNG_SEED_Seed_Val` before any instruction that uses the PRNG.

On Wormhole, lane 31 takes its seed almost at once and lane 0 about 64 cycles after the write, so software must wait at least 100 cycles. The same write also seeds the PRNGs used for stochastic rounding outside the Vector Unit, later in the same sweep; writing `PRNG_SEED_Seed_Val` again within about 250 cycles of the previous write leaves every PRNG's state as an `UnpredictableValue()`.

On Blackhole, lane 31 takes its seed about 280 cycles after the write and lane 0 about 780, so software must wait at least 800 cycles. The same write also seeds the PRNGs used for stochastic rounding outside the Vector Unit, the last of them about 1800 cycles after the write; writing `PRNG_SEED_Seed_Val` again before then leaves every PRNG's state as an `UnpredictableValue()`.

On Wormhole, a lane takes its seed only if the Vector Unit's clock is running when the lane's turn comes, and the seeding does not start that clock. While Tensix clock gating (`CG_CTRL_EN`) is enabled and the Vector Unit is idle, the gated clock is stopped, so lanes whose turn comes then keep their old state: with the Vector Unit idle throughout, no lane is seeded at all, at any hysteresis. To seed every lane, software should either disable clock gating of the Vector Unit for the duration, or keep the Vector Unit busy with a dense stream of instructions from the write until the seeding is done (for example, writing `PRNG_SEED_Seed_Val` and then issuing 600 consecutive `SFPNOP` instructions from the same thread). Sparser streams seed only the lanes whose turn happens to come while the clock runs.

The statistical properties of this PRNG are poor, so software is encouraged to build its own PRNG if high quality randomness is required.

## Sticky flags

This section describes Quasar.

The Vector Unit has four sticky flags, which software reads in bits 0 to 3 of the local register `STICKY_BITS`, at `0x0080_0088` in each TRISC's address space (the register's other bits belong to other units and are not described here):

```c
uint4_t StickyFlags = 0; // Quasar only: bit 0 overflow, bit 1 denormal, bit 2 infinity, bit 3 NaN
```

Instructions only set flags. In each lane that is enabled as the instruction begins, it sets the flags the table below gives, whichever `LReg` it writes (one that ignores writes included). A store to `STICKY_BITS` that writes its byte 0 sets `StickyFlags` to bits 0 to 3 of the value stored, so storing 0 clears all four. A load or store of `STICKY_BITS` is `NonContractualBehavior`: its flags are shared by all four threads, and a contract would put flag tracking on every Matrix Unit, Vector Unit and pack operation in a conforming simulator.

|Instructions|Overflow (bit 0)|Denormal (bit 1)|Infinity (bit 2)|NaN (bit 3)|
|---|---|---|---|---|
|[`SFPMAD`](SFPMAD.md), [`SFPADD`](SFPADD.md), [`SFPMUL`](SFPMUL.md), [`SFPADDI`](SFPADDI.md), [`SFPMULI`](SFPMULI.md), [`SFPLUT`](SFPLUT.md), [`SFPLUTFP32`](SFPLUTFP32.md)|The result of [`MAD`](VectorUnitMAD.md) is infinite and none of its three inputs is|`MAD` flushed its result to zero from below the normal range ([details](VectorUnitMAD.md#sticky-flags))|The result of `MAD` is infinite|The result of `MAD` is NaN|
|[`SFPIADD`](SFPIADD.md)|The addition or subtraction overflows as a signed 32-bit integer||||
|[`SFPDIVP2`](SFPDIVP2.md), [`SFPSETEXP`](SFPSETEXP.md), [`SFPSETMAN`](SFPSETMAN.md), [`SFPSETSGN`](SFPSETSGN.md)||The result's exponent field is 0 and its mantissa nonzero|The result is infinite|The result is NaN|
|[`SFPNONLINEAR`](SFPNONLINEAR.md)|||The result is infinite|The result is NaN|
|[`SFPABS`](SFPABS.md) with `SFPABS_MOD1_FLOAT`, [`SFPCAST`](SFPCAST.md) with `SFPCAST_MOD1_FP32_TO_SM32_RNE` or `SFPCAST_MOD1_FP32_TO_SM32_STOCH`, [`SFPSTOCHRND`](SFPSTOCHRND.md) from FP32 ([to FP16](SFPSTOCHRND.md#reduce-floating-point-precision) or [to an integer](SFPSTOCHRND.md#convert-floating-point-to-integer))|||`VC` is infinite|`VC` is NaN|
|[`SFPLE`](SFPLE.md), [`SFPGT`](SFPGT.md) with `Fp32`|||`VC` or `VD` is infinite, and neither is NaN|`VC` or `VD` is NaN|

No other instruction sets a flag: neither `SFPSWAP` nor `SFPMUL24`, though both use the MAD sub-unit, nor `SFPABS` of -2<sup>31</sup> in integer mode, nor `SFPCAST`'s saturation with `SFPCAST_MOD1_INT32_TO_SM32`.
