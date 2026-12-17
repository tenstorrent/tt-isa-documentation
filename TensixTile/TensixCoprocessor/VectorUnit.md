# Vector Unit (SFPU)

The Vector Unit (SFPU) performs arithmetic and manipulation on 32-bit floating-point values or 32-bit integers in [`LReg`](LReg.md). It can be considered as a general-purpose SIMD engine, consisting of 32 lanes of 32 bits.

The IPC and latency columns describe Wormhole and Blackhole. A row marked with chip names describes only those chips, and a "Quasar:" line gives what Quasar does where it differs.

> [!TIP]
> Compared to Wormhole, the Vector Unit (SFPU) in Blackhole gains new `SFPARECIP`, `SFPGT`, `SFPLE`, `SFPMUL24` instructions, new modes of the existing `SFPCAST`, `SFPPUSHC`, and `SFPSTOCHRND` instructions, small enhancements to the existing `SFPAND`, `SFPMAD`, `SFPOR`, and `SFPSHFT` instructions, small changes to the existing `SFPLOAD` and `SFPSTORE` instructions, and bugfixes to the existing `SFPPOPC` and `SFPSHFT2` instructions. It also clocks at 1.35 GHz rather than 1 GHz.

## Instructions

<table>
<thead><tr><th colspan="4" align="left">FP32 arithmetic instructions, operating lanewise</th></tr></thead>
<thead><tr><th>Instruction</th><th>IPC</th><th>Latency</th><th>Approximate semantics (see instruction page for full details)</th></tr></thead>
<tr><td><a href="SFPADDI.md"><code>SFPADDI</code></a></td><td>1</td><td>2 cycles</td><td><code>VD += BF16ToFP32(Imm16)</code></td></tr>
<tr><td><a href="SFPADD.md"><code>SFPADD</code></a></td><td>1</td><td>2 cycles</td><td><code>VD =      VB + VC</code><br/>Blackhole and Quasar: <code>VD =      ±VB ± VC</code></td></tr>
<tr><td><a href="SFPMAD.md"><code>SFPMAD</code></a></td><td>1</td><td>2 cycles</td><td><code>VD = VA * VB + VC</code><br/>Blackhole and Quasar: <code>VD = VA * ±VB ± VC</code></td></tr>
<tr><td><a href="SFPMUL.md"><code>SFPMUL</code></a></td><td>1</td><td>2 cycles</td><td><code>VD = VA * VB</code><br/>Blackhole and Quasar: <code>VD = VA * ±VB</code></td></tr>
<tr><td><a href="SFPMULI.md"><code>SFPMULI</code></a></td><td>1</td><td>2 cycles</td><td><code>VD *= BF16ToFP32(Imm16)</code></td></tr>
<tr><td><a href="SFPLUT.md"><code>SFPLUT</code></a>&nbsp;(§)</td><td>1</td><td>2 cycles</td><td><code>VD = Lut8ToFp32(LReg[i] &gt;&gt; 8) * Abs(LReg[3]) + Lut8ToFp32(LReg[i])</code><br/>Where <code>i</code> is <code>0</code> or <code>1</code> or <code>2</code>, depending on the magnitude of <code>LReg[3]</code></td></tr>
<tr><td><a href="SFPLUTFP32.md"><code>SFPLUTFP32</code></a>&nbsp;(†)&nbsp;(§)</td><td>1</td><td>2 cycles</td><td><code>VD = LReg[i] * Abs(LReg[3]) + LReg[4+i]</code><br/>Where <code>i</code> is <code>0</code> or <code>1</code> or <code>2</code>, depending on the magnitude of <code>LReg[3]</code></td></tr>
<tr><td><a href="SFPLUTFP32.md"><code>SFPLUTFP32</code></a>&nbsp;(†)&nbsp;(§)</td><td>1</td><td>2 cycles</td><td><code>VD = Lut16ToFp32(LReg[i] &gt;&gt; 16) * Abs(LReg[3]) + Lut16ToFp32(LReg[i])</code><br/>Where <code>i</code> is <code>0</code> or <code>1</code> or <code>2</code>, depending on the magnitude of <code>LReg[3]</code></td></tr>
<tr><td><a href="SFPLUTFP32.md"><code>SFPLUTFP32</code></a>&nbsp;(†)&nbsp;(§)</td><td>1</td><td>2 cycles</td><td><code>VD = Lut16ToFp32(LReg[i] &gt;&gt; j) * Abs(LReg[3]) + Lut16ToFp32(LReg[4+i] &gt;&gt; j)</code><br/>Where, depending on the magnitude of <code>LReg[3]</code>, <code>i</code> is <code>0</code> or <code>1</code> or <code>2</code>, and <code>j</code> is <code>0</code> or <code>16</code></td></tr>
<tr><td><a href="SFPSWAP.md"><code>SFPSWAP</code></a>&nbsp;(†)</td><td>≤ 1</td><td>2 cycles</td><td><code>VD = Min(VC, VD)</code> and<br/><code>VC = Max(VC, VD)</code> (simultaneous assignments)<br/>Quasar, with <code>Fp32</code>: -0 equals +0, and a NaN is neither smaller nor larger</td></tr>
<tr><td><a href="SFPMOV.md"><code>SFPMOV</code></a>&nbsp;(†)</td><td>1</td><td>1 cycle</td><td><code>VD = -VC</code></td></tr>
<tr><td><a href="SFPSETSGN.md"><code>SFPSETSGN</code></a>&nbsp;(†)</td><td>1</td><td>1 cycle</td><td><code>VD = Abs(VC)</code> or <code>VD = -Abs(VC)</code></td></tr>
<tr><td><a href="SFPABS.md"><code>SFPABS</code></a>&nbsp;(†)</td><td>1</td><td>1 cycle</td><td><code>VD = Abs(VC)</code>, or <code>VD = VC</code> when <code>VC</code> is NaN</td></tr>
<tr><td><a href="SFPARECIP.md"><code>SFPARECIP</code></a>&nbsp;(Blackhole)</td><td>1</td><td>1 cycle</td><td><code>VD = Approximate(1.0 / VC)</code> or<br/><code>VD = VB ≤ -0 ? Approximate(1.0 / Abs(VC)) : VC</code> or<br/><code>VD = Approximate(e<sup>Abs(VC)</sup>) * (VC ≤ -0 ? -1 : +1)</code></td></tr>
<tr><td><a href="SFPNONLINEAR.md"><code>SFPNONLINEAR</code></a>&nbsp;(Quasar)</td><td></td><td></td><td><code>VD = Approximate(1.0 / VC)</code> or<br/><code>VD = VC.Sign ? Approximate(1.0 / VC) : VC</code> or<br/><code>VD = Max(VC, 0)</code> or<br/><code>VD = Approximate(Sqrt(VC))</code> or<br/><code>VD = Approximate(e<sup>VC</sup>)</code> or<br/><code>VD = Approximate(Tanh(VC))</code></td></tr>
<tr><td><a href="SFPGT.md"><code>SFPGT</code></a>&nbsp;(†)&nbsp;(Blackhole)</td><td>1</td><td>1 cycle</td><td>Set per-lane flags based on <code>VD &gt;  VC</code>, where -NaN < -Inf < ... < -0 < +0 < ... < +Inf < +NaN</td></tr>
<tr><td><a href="SFPLE.md"><code>SFPLE</code></a>&nbsp;(†)&nbsp;(Blackhole)</td><td>1</td><td>1 cycle</td><td>Set per-lane flags based on <code>VD &lt;= VC</code>, where -NaN < -Inf < ... < -0 < +0 < ... < +Inf < +NaN</td></tr>
<tr><td><a href="SFPGT.md"><code>SFPGT</code></a>&nbsp;(†)&nbsp;(Quasar)</td><td></td><td></td><td>With <code>Fp32</code>: set per-lane flags based on <code>VD &gt;  VC</code>, where -0 == +0 and every comparison with a NaN is false</td></tr>
<tr><td><a href="SFPLE.md"><code>SFPLE</code></a>&nbsp;(†)&nbsp;(Quasar)</td><td></td><td></td><td>With <code>Fp32</code>: set per-lane flags based on <code>VD &lt;= VC</code>, where -0 == +0 and every comparison with a NaN is false</td></tr>
<tr><td><a href="SFPLZ.md"><code>SFPLZ</code></a>&nbsp;(†)</td><td>1</td><td>1 cycle</td><td>Set per-lane flags based on <code>VC != 0</code> or <code>VC == 0</code></td></tr>
<tr><td><a href="SFPSETCC.md"><code>SFPSETCC</code></a>&nbsp;(†)</td><td>1</td><td>1 cycle</td><td>Provided that <code>VC</code> is neither negative zero nor any kind of NaN:<br/>Set per-lane flags based on <code>VC &lt; 0</code> or <code>VC != 0</code> or <code>VC &gt;= 0</code> or <code>VC == 0</code></td></tr>
<thead><tr><th colspan="4" align="left">FP32 field manipulation instructions (sign, exponent, mantissa), operating lanewise</th></tr></thead>
<thead><tr><th>Instruction</th><th>IPC</th><th>Latency</th><th>Approximate semantics (see instruction page for full details)</th></tr></thead>
<tr><td><a href="SFPDIVP2.md"><code>SFPDIVP2</code></a>&nbsp;(†)</td><td>1</td><td>1 cycle</td><td><code>VD = {VC.Sign, VC.Exp + Imm8, VC.Mant}</code>, or <code>VD = VC</code> when <code>VC</code> is NaN/Inf</td></tr>
<tr><td><a href="SFPDIVP2.md"><code>SFPDIVP2</code></a>&nbsp;(†)</td><td>1</td><td>1 cycle</td><td><code>VD = {VC.Sign,          Imm8, VC.Mant}</code></td></tr>
<tr><td><a href="SFPSETEXP.md"><code>SFPSETEXP</code></a></td><td>1</td><td>1 cycle</td><td><code>VD = {VC.Sign, VD.Mant &amp; 255, VC.Mant}</code> or<br/><code>VD = {VC.Sign, VD.Exp       , VC.Mant}</code> or<br/><code>VD = {VC.Sign,          Imm8, VC.Mant}</code></td></tr>
<tr><td><a href="SFPSETMAN.md"><code>SFPSETMAN</code></a></td><td>1</td><td>1 cycle</td><td><code>VD = {VC.Sign, VC.Exp       , VD.Mant}</code> or<br/><code>VD = {VC.Sign, VC.Exp       , Imm12 &lt;&lt; 11}</code></td></tr>
<tr><td><a href="SFPSETSGN.md"><code>SFPSETSGN</code></a>&nbsp;(†)</td><td>1</td><td>1 cycle</td><td><code>VD = {VD.Sign, VC.Exp       , VC.Mant}</code> or<br/><code>VD = {   Imm1, VC.Exp       , VC.Mant}</code></td></tr>
<tr><td><a href="SFPEXMAN.md"><code>SFPEXMAN</code></a></td><td>1</td><td>1 cycle</td><td><code>VD = {      0,         !Imm1, VC.Mant}</code></td></tr>
<tr><td><a href="SFPEXEXP.md"><code>SFPEXEXP</code></a></td><td>1</td><td>1 cycle</td><td><code>VD = VC.Exp</code> or <code>VD = VC.Exp - 127</code> (‡)</td></tr>
<tr><td><a href="SFPSETCC.md"><code>SFPSETCC</code></a>&nbsp;(†)</td><td>1</td><td>1 cycle</td><td>Set flags based on <code>VC.Sign</code></td></tr>
<thead><tr><th colspan="4" align="left">Two's complement integer arithmetic instructions, operating lanewise</th></tr></thead>
<thead><tr><th>Instruction</th><th>IPC</th><th>Latency</th><th>Approximate semantics (see instruction page for full details)</th></tr></thead>
<tr><td><a href="SFPMUL24.md"><code>SFPMUL24</code></a>&nbsp;(†)&nbsp;(Blackhole,&nbsp;Quasar)</td><td>1</td><td>2 cycles</td><td><code>VD = (VA * VB) &amp; 0x7fffff</code> or<br/><code>VD = ((VA &amp; 0x7fffff) * (VB &amp; 0x7fffff)) &gt;&gt; 23</code></td></tr>
<tr><td><a href="SFPIADD.md"><code>SFPIADD</code></a></td><td>1</td><td>1 cycle</td><td><code>VD = VC ± VD</code> or <code>VD = VC ± Imm11</code> (‡)</td></tr>
<tr><td><a href="SFPABS.md"><code>SFPABS</code></a>&nbsp;(†)</td><td>1</td><td>1 cycle</td><td><code>VD = Abs(VC)</code>, or <code>VD = VC</code> when <code>VC</code> is -2<sup>31</sup><br/>Quasar: <code>VD = 2<sup>31</sup>-1</code> when <code>VC</code> is -2<sup>31</sup></td></tr>
<tr><td><a href="SFPCAST_IntAbs.md"><code>SFPCAST</code></a>&nbsp;(†)&nbsp;(Blackhole)</td><td>1</td><td>1 cycle</td><td><code>VD = Abs(VC)</code>, or <code>VD = VC</code> when <code>VC</code> is -2<sup>31</sup></td></tr>
<tr><td><a href="SFPSETCC.md"><code>SFPSETCC</code></a>&nbsp;(†)</td><td>1</td><td>1 cycle</td><td>Set per-lane flags based on <code>VC &lt; 0</code> or <code>VC != 0</code> or <code>VC &gt;= 0</code> or <code>VC == 0</code></td></tr>
<tr><td><a href="SFPGT.md"><code>SFPGT</code></a>&nbsp;(†)&nbsp;(Quasar)</td><td></td><td></td><td><code>VD = VD &gt;  VC ? -1 : 0</code> (‡)</td></tr>
<tr><td><a href="SFPLE.md"><code>SFPLE</code></a>&nbsp;(†)&nbsp;(Quasar)</td><td></td><td></td><td><code>VD = VD &lt;= VC ? -1 : 0</code> (‡)</td></tr>
<tr><td><a href="SFPSWAP.md"><code>SFPSWAP</code></a>&nbsp;(†)&nbsp;(Quasar)</td><td></td><td></td><td><code>VD = Min(VC, VD)</code> and<br/><code>VC = Max(VC, VD)</code> (simultaneous assignments)</td></tr>
<thead><tr><th colspan="4" align="left">Sign-magnitude integer arithmetic instructions, operating lanewise</th></tr></thead>
<thead><tr><th>Instruction</th><th>IPC</th><th>Latency</th><th>Approximate semantics (see instruction page for full details)</th></tr></thead>
<tr><td><a href="SFPMUL24.md"><code>SFPMUL24</code></a>&nbsp;(†)&nbsp;(Blackhole,&nbsp;Quasar)</td><td>1</td><td>2 cycles</td><td><code>VD = (Abs(VA) * Abs(VB)) &amp; 0x7fffff</code> or<br/><code>VD = ((Abs(VA) &amp; 0x7fffff) * (Abs(VB) &amp; 0x7fffff)) &gt;&gt; 23</code></td></tr>
<tr><td><a href="SFPGT.md"><code>SFPGT</code></a>&nbsp;(†)&nbsp;(Blackhole)</td><td>1</td><td>1 cycle</td><td><code>VD = VD &gt;  VC ? -(2<sup>31</sup>-1) : +0</code>, where -0 < +0 (‡)</td></tr>
<tr><td><a href="SFPLE.md"><code>SFPLE</code></a>&nbsp;(†)&nbsp;(Blackhole)</td><td>1</td><td>1 cycle</td><td><code>VD = VD &lt;= VC ? -(2<sup>31</sup>-1) : +0</code>, where -0 < +0 (‡)</td></tr>
<tr><td><a href="SFPMOV.md"><code>SFPMOV</code></a>&nbsp;(†)</td><td>1</td><td>1 cycle</td><td><code>VD = -VC</code></td></tr>
<tr><td><a href="SFPSETSGN.md"><code>SFPSETSGN</code></a>&nbsp;(†)</td><td>1</td><td>1 cycle</td><td><code>VD = Abs(VC)</code> or <code>VD = -Abs(VC)</code></td></tr>
<tr><td><a href="SFPSTOCHRND_IntInt.md"><code>SFPSTOCHRND</code></a>&nbsp;(†)</td><td>1</td><td>1 cycle</td><td><code>VD = Min(Round(Abs(VC) &gt;&gt; (VB % 32)), 255)</code> or<br/><code>VD = Min(Round(Abs(VC) &gt;&gt; Imm5), 255)</code></td></tr>
<tr><td><a href="SFPSTOCHRND_IntInt.md"><code>SFPSTOCHRND</code></a>&nbsp;(†)</td><td>1</td><td>1 cycle</td><td><code>VD = Clamp(Round(VC &gt;&gt; (VB % 32)), ±127)</code> or<br/><code>VD = Clamp(Round(VC &gt;&gt; Imm5), ±127)</code></td></tr>
<tr><td><a href="SFPLZ.md"><code>SFPLZ</code></a>&nbsp;(†)</td><td>1</td><td>1 cycle</td><td>Set per-lane flags based on <code>VC != 0</code> or <code>VC == 0</code></td></tr>
<tr><td><a href="SFPSETCC.md"><code>SFPSETCC</code></a>&nbsp;(†)</td><td>1</td><td>1 cycle</td><td>Provided that <code>VC</code> is not negative zero:<br/>Set per-lane flags based on <code>VC &lt; 0</code> or <code>VC != 0</code> or <code>VC &gt;= 0</code> or <code>VC == 0</code></td></tr>
<tr><td><a href="SFPSWAP.md"><code>SFPSWAP</code></a>&nbsp;(†)&nbsp;(Wormhole,&nbsp;Blackhole)</td><td>≤ 1</td><td>2 cycles</td><td><code>VD = Min(VC, VD)</code> and<br/><code>VC = Max(VC, VD)</code> (simultaneous assignments)</td></tr>
<thead><tr><th colspan="4" align="left">Bit manipulation instructions (32 bits, unsigned), operating lanewise</th></tr></thead>
<thead><tr><th>Instruction</th><th>IPC</th><th>Latency</th><th>Approximate semantics (see instruction page for full details)</th></tr></thead>
<tr><td><a href="SFPAND.md"><code>SFPAND</code></a></td><td>1</td><td>1 cycle</td><td><code>VD &amp;= VC</code><br/><a href="SFPAND.md">Blackhole</a>: <code>VD = VB &amp; VC</code></td></tr>
<tr><td><a href="SFPOR.md"><code>SFPOR</code></a></td><td>1</td><td>1 cycle</td><td><code>VD |= VC</code><br/><a href="SFPOR.md">Blackhole</a>: <code>VD = VB | VC</code></td></tr>
<tr><td><a href="SFPXOR.md"><code>SFPXOR</code></a></td><td>1</td><td>1 cycle</td><td><code>VD ^= VC</code></td></tr>
<tr><td><a href="SFPNOT.md"><code>SFPNOT</code></a></td><td>1</td><td>1 cycle</td><td><code>VD = ~VC</code></td></tr>
<tr><td><a href="SFPLZ.md"><code>SFPLZ</code></a>&nbsp;(†)</td><td>1</td><td>1 cycle</td><td><code>VD = CountLeadingZeros(VC)</code> (‡)</td></tr>
<tr><td><a href="SFPSHFT.md"><code>SFPSHFT</code></a></td><td>1</td><td>1 cycle</td><td><code>VD = VD &lt;&lt; ( VC % 32)</code> or <code>VD = VD &lt;&lt;  Imm5</code> or<br/><code>VD = VD &gt;&gt; (-VC % 32)</code> or <code>VD = VD &gt;&gt; -Imm5</code><br/><a href="SFPSHFT.md">Blackhole</a>: <code>VD = VD &lt;&lt;  ( VC % 32)</code> or <code>VD = VC &lt;&lt;   Imm5</code> or<br/><code>VD = VD &gt;&gt;  (-VC % 32)</code> or <code>VD = VC &gt;&gt;  -Imm5</code> or<br/><code>VD = VD &gt;&gt;&gt; (-VC % 32)</code> or <code>VD = VC &gt;&gt;&gt; -Imm5</code><br/>Quasar: a shift of 32 or more places gives 0, or all ones for an arithmetic right shift of a negative value</td></tr>
<tr><td><a href="SFPSHFT2.md"><code>SFPSHFT2</code></a>&nbsp;(†)</td><td>1</td><td>1 cycle</td><td><code>VD = VB &lt;&lt; ( VC % 32)</code> or<br/><code>VD = VB &gt;&gt; (-VC % 32)</code><br/>Quasar: <code>VD = VD &lt;&lt; VC</code> or <code>VD = VD &gt;&gt; -VC</code>, or <code>VD = 0</code> when <code>VC</code> is outside -31 to 31</td></tr>
<thead><tr><th colspan="4" align="left">Data type conversion instructions, operating lanewise</th></tr></thead>
<thead><tr><th>Instruction</th><th>IPC</th><th>Latency</th><th>Approximate semantics (see instruction page for full details)</th></tr></thead>
<tr><td><a href="SFPCAST.md"><code>SFPCAST</code></a></td><td>1</td><td>1 cycle</td><td><code>VD = SignMag32ToFp32(VC)</code></td></tr>
<tr><td><a href="SFPCAST_IntInt.md"><code>SFPCAST</code></a>&nbsp;(†)&nbsp;(Blackhole)</td><td>1</td><td>1 cycle</td><td><code>VD = SignMag32ToInt32(VC)</code>, or <code>VD = -2<sup>31</sup></code> when <code>VC</code> is -0</td></tr>
<tr><td><a href="SFPCAST_IntInt.md"><code>SFPCAST</code></a>&nbsp;(†)&nbsp;(Blackhole)</td><td>1</td><td>1 cycle</td><td><code>VD = Int32ToSignMag32(VC)</code>, or <code>VD = -0</code> when <code>VC</code> is -2<sup>31</sup></td></tr>
<tr><td><a href="SFPCAST.md"><code>SFPCAST</code></a>&nbsp;(†)&nbsp;(Quasar)</td><td></td><td></td><td><code>VD = SignMag32ToInt32(VC)</code>, or <code>VD = 0</code> when <code>VC</code> is -0</td></tr>
<tr><td><a href="SFPCAST.md"><code>SFPCAST</code></a>&nbsp;(†)&nbsp;(Quasar)</td><td></td><td></td><td><code>VD = Int32ToSignMag32(VC)</code>, or <code>VD = -(2<sup>31</sup>-1)</code> when <code>VC</code> is -2<sup>31</sup></td></tr>
<tr><td><a href="SFPCAST.md"><code>SFPCAST</code></a>&nbsp;(†)&nbsp;(Quasar)</td><td></td><td></td><td><code>VD = Fp32ToSignMag32(Round(VC))</code>, saturating at ±(2<sup>31</sup>-1), rounding to nearest with ties to even or stochastically</td></tr>
<tr><td><a href="SFPSTOCHRND_FloatFloat.md"><code>SFPSTOCHRND</code></a>&nbsp;(†)</td><td>1</td><td>1 cycle</td><td><code>VD = Fp32ToBf16(VC) &lt;&lt 16</code> or<br/><code>VD = Fp32ToTf32(VC)</code></td></tr>
<tr><td><a href="SFPSTOCHRND_FloatInt.md"><code>SFPSTOCHRND</code></a>&nbsp;(†)</td><td>1</td><td>1 cycle</td><td><code>VD = Fp32ToInt32(Min(Abs(VC), 255))</code> or<br/><code>VD = Fp32ToInt32(Min(Abs(VC), 65535))</code></td></tr>
<tr><td><a href="SFPSTOCHRND_FloatInt.md"><code>SFPSTOCHRND</code></a>&nbsp;(†)</td><td>1</td><td>1 cycle</td><td><code>VD = Fp32ToSignMag32(Clamp(VC, ±127))</code> or<br/><code>VD = Fp32ToSignMag32(Clamp(VC, ±32767))</code></td></tr>
<tr><td><a href="SFPLOADI.md"><code>SFPLOADI</code></a></td><td>1</td><td>1 cycle</td><td><code>VD = Bf16ToFp32(Imm16)</code> or<br/><code>VD = Fp16ToFp32(Imm16)</code> or<br/><code>VD = Imm16</code> or<br/><code>VD = ±Imm15</code> or<br/><code>VD.High16 = Imm16</code> or<br/><code>VD.Low16 = Imm16</code></td></tr>
<thead><tr><th colspan="4" align="left">Data movement instructions</th></tr></thead>
<thead><tr><th>Instruction</th><th>IPC</th><th>Latency</th><th>Approximate semantics (see instruction page for full details)</th></tr></thead>
<tr><td><a href="SFPLOAD.md"><code>SFPLOAD</code></a></td><td>1</td><td>1 cycle</td><td><code>VD = Dst[R:R+4, 0:15:2]</code> or <code>VD = Dst[R:R+4, 1:16:2]</code><br/>Quasar: can also load from <code>SrcS</code></td></tr>
<tr><td><a href="SFPSTORE.md"><code>SFPSTORE</code></a></td><td>1</td><td>1 cycle</td><td><code>Dst[R:R+4, 0:15:2] = VD</code> or <code>Dst[R:R+4, 1:16:2] = VD</code><br/>Quasar: can also store to <code>SrcS</code></td></tr>
<tr><td><a href="SFPLOADMACRO.md"><code>SFPLOADMACRO</code></a></td><td>1</td><td>Complex</td><td>Like <code>SFPLOAD</code>, then schedule up to four additional vector instructions</td></tr>
<tr><td><a href="SFPMOV.md"><code>SFPMOV</code></a>&nbsp;(†)</td><td>1</td><td>1 cycle</td><td><code>VD = VC</code></td></tr>
<tr><td><a href="SFPCONFIG.md"><code>SFPCONFIG</code></a>&nbsp;(†)</td><td>1</td><td>1 cycle</td><td><code>VD = Broadcast(LReg[0][0:8])</code> (when 11 ≤ <code>VD</code> ≤ 14)</td></tr>
<tr><td><a href="SFPSWAP.md"><code>SFPSWAP</code></a>&nbsp;(†)</td><td>≤ 1</td><td>2 cycles</td><td><code>VD = VC</code> and<br/><code>VC = VD</code> (simultaneous assignments)</td></tr>
<tr><td><a href="SFPTRANSP.md"><code>SFPTRANSP</code></a></td><td>1</td><td>1 cycle</td><td>Within each column, transpose rows of <code>LReg[0:4]</code> and of <code>LReg[4:8]</code></td></tr>
<tr><td><a href="SFPSHFT2.md"><code>SFPSHFT2</code></a>&nbsp;(†)</td><td>≤ 1</td><td>2 cycles</td><td><code>VD = RotateLanesRight(VC)</code> or<br/><code>VD = ShiftLanesRight(VC)</code></td></tr>
<tr><td><a href="SFPSHFT2.md"><code>SFPSHFT2</code></a>&nbsp;(†)</td><td>1</td><td>1 cycle</td><td><code>LReg[0] = LReg[1]</code> and<br/><code>LReg[1] = LReg[2]</code> and<br/><code>LReg[2] = LReg[3]</code> and<br/><code>LReg[3] = Zeroes</code> (simultaneous assignments)</td></tr>
<tr><td><a href="SFPSHFT2.md"><code>SFPSHFT2</code></a>&nbsp;(†)</td><td>1</td><td>1 cycle</td><td><code>LReg[0] = LReg[1]</code> and<br/><code>LReg[1] = LReg[2]</code> and<br/><code>LReg[2] = LReg[3]</code> and<br/><code>LReg[3] = {LReg[0][8:32], Zeroes[0:8]}</code> (simultaneous assignments)</td></tr>
<tr><td><a href="SFPSHFT2.md"><code>SFPSHFT2</code></a>&nbsp;(†)</td><td>≤ 1</td><td>2 cycles</td><td><code>LReg[0] = LReg[1]</code> and<br/><code>LReg[1] = LReg[2]</code> and<br/><code>LReg[2] = LReg[3]</code> and<br/><code>LReg[3] = RotateLanesRight(VC)</code> (simultaneous assignments)</td></tr>
<thead><tr><th colspan="4" align="left">Conditional execution instructions</th></tr></thead>
<thead><tr><th>Instruction</th><th>IPC</th><th>Latency</th><th>Approximate semantics (see instruction page for full details)</th></tr></thead>
<tr><td><a href="SFPENCC.md"><code>SFPENCC</code></a></td><td>1</td><td>1 cycle</td><td>Enable or disable conditional execution</td></tr>
<tr><td><a href="SFPSETCC.md"><code>SFPSETCC</code></a>&nbsp;(†)</td><td>1</td><td>1 cycle</td><td>Set per-lane flags based on <code>VC &lt; 0</code> or <code>VC != 0</code> or <code>VC &gt;= 0</code> or <code>VC == 0</code></td></tr>
<tr><td><a href="SFPPUSHC.md"><code>SFPPUSHC</code></a></td><td>1</td><td>1 cycle</td><td>Push flags onto flag stack<br/>Blackhole and Quasar: Push flags onto flag stack or mutate top of flag stack</td></tr>
<tr><td><a href="SFPCOMPC.md"><code>SFPCOMPC</code></a></td><td>1</td><td>1 cycle</td><td>SIMT mapping of <code>else</code> in context of <code>if</code> / <code>else</code></td></tr>
<tr><td><a href="SFPPOPC.md"><code>SFPPOPC</code></a></td><td>1</td><td>1 cycle</td><td>Pop or peek flag stack</td></tr>
<thead><tr><th colspan="4" align="left">Other instructions</th></tr></thead>
<thead><tr><th>Instruction</th><th>IPC</th><th>Latency</th><th>Approximate semantics (see instruction page for full details)</th></tr></thead>
<tr><td><a href="SFPCONFIG.md"><code>SFPCONFIG</code></a>&nbsp;(†)</td><td>1</td><td>≤&nbsp;2&nbsp;cycles</td><td><code>Configuration = Broadcast(LReg[0][0:8])</code> or <code>Configuration = Imm16</code><br/>Quasar: also <code>LutCoefficients</code></td></tr>
<tr><td><a href="SFPMOV.md"><code>SFPMOV</code></a>&nbsp;(†)</td><td>1</td><td>1 cycle</td><td><code>VD = Configuration</code></td></tr>
<tr><td><a href="SFPMOV.md"><code>SFPMOV</code></a>&nbsp;(†)</td><td>1</td><td>1 cycle</td><td><code>VD = AdvancePRNG()</code></td></tr>
<tr><td><a href="SFPNOP.md"><code>SFPNOP</code></a></td><td>1</td><td>1 cycle</td><td>Causes no effects<br/>Quasar: can hand on a <code>Dst</code> bank and <code>SrcS</code> banks</td></tr>
</table>

(†) This row is describing one possible mode or interpretation of the instruction; other rows describe its other modes or interpretations.

(‡) Can also set per-lane flags.

(§) On Quasar, [`LutCoefficients[Lane][0]`](#lut-coefficients), `LutCoefficients[Lane][1]` and `LReg[11]` take the place of `LReg[0]`, `LReg[1]` and `LReg[2]`, and `LReg[12]`, `LReg[13]` and `LReg[14]` that of `LReg[4]`, `LReg[5]` and `LReg[6]`.

## Sub-units

The Vector Unit (SFPU) is composed of five sub-units: load, simple, MAD, round, and store. The Vector Unit (SFPU) can only accept one instruction per cycle from the outside world, so by default four fifths of the Vector Unit (SFPU) is always idle. To have more than one sub-unit active at a time, [`SFPLOADMACRO`](SFPLOADMACRO.md) needs to be used.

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
  unsigned Size() { return Ptr; }
  FlagStackEntry Top() {
    if (Ptr == 0) return {.LaneFlags = false, .UseLaneFlagsForLaneEnable = false};
    return Entries[(Ptr + 7) % 8];
  }
  void ReplaceTop(FlagStackEntry e) { Entries[(Ptr + 7) % 8] = e; } // Ptr == 0 replaces Entries[7]
  void Push(FlagStackEntry e) { Entries[Ptr % 8] = e; Ptr += 1; }    // Ptr == 15 wraps to 0
  void Pop() { Ptr -= 1; }                                            // Ptr == 0 wraps to 15
} FlagStack[32];
```

Each lane's stack holds eight entries. Software must not push onto a full stack, pop from an empty one, or (on Blackhole and Quasar) replace the top of an empty one; the instruction descriptions mark each of these as `NonContractualBehavior`, and current hardware does what the definitions above say. While `Ptr` is above 8, everything [`SFPPUSHC`](SFPPUSHC.md), [`SFPPOPC`](SFPPOPC.md), [`SFPCOMPC`](SFPCOMPC.md) and (on Blackhole and Quasar) the stack-mutating modes of [`SFPLE`](SFPLE.md) and [`SFPGT`](SFPGT.md) do with the stack is likewise `NonContractualBehavior`, as defined above.

Software is encouraged to set `UseLaneFlagsForLaneEnable` to `true` and then always leave it as `true`, though it doesn't have to.

In instruction descriptions, `LaneEnabled[Lane]` is shorthand for `IsLaneEnabled(Lane)`, whose definition is:

```c
bool IsLaneEnabled(unsigned Lane) {
  if (LaneConfig[Lane & 7].ROW_MASK.Bit[Lane / 8]) {
    return false;
  } else if (UseLaneFlagsForLaneEnable[Lane]) {
    return LaneFlags[Lane];
  } else {
    return true;
  }
}
```

`UseLaneFlagsForLaneEnable` is initially `false`, but once changed to `true` using [`SFPENCC`](SFPENCC.md), `LaneFlags` is used to drive `LaneEnabled` (per the definition of `IsLaneEnabled` above). In turn, `LaneFlags` can be set by the [`SFPENCC`](SFPENCC.md), [`SFPSETCC`](SFPSETCC.md), [`SFPIADD`](SFPIADD.md), [`SFPLZ`](SFPLZ.md), and [`SFPEXEXP`](SFPEXEXP.md) instructions, and on Blackhole and Quasar also by [`SFPLE`](SFPLE.md) and [`SFPGT`](SFPGT.md).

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
uint32_t PRNGState[32];

uint32_t StepPRNG(uint32_t State) {
  uint32_t Taps = std::popcount(State & (TTArchitecture == Quasar ? 0xC0000401u : 0x80200003u));
  return (~Taps << 31) | (State >> 1);
}

uint32_t AdvancePRNG(unsigned Lane) {
  if (TTArchitecture == Quasar && IsPRNGOverridden(Lane)) {
    // Held at the override's value: the read returns its next state, and the state stays at the value.
    PRNGState[Lane] = Config.PRNG_SEED_OVERRIDE_DATA_seed_override;
    return StepPRNG(PRNGState[Lane]);
  }
  PRNGState[Lane] = StepPRNG(PRNGState[Lane]);
  return PRNGState[Lane];
}

bool IsPRNGOverridden(unsigned Lane) { // Quasar only
  return Config.PRNG_SEED_OVERRIDE_CTRL_override_en
      && (Config.PRNG_SEED_OVERRIDE_CTRL_prng_id & 0x1ff) == 128 + 2 * Lane;
}
```

On Quasar, the seed override holds one lane's PRNG: while `Config.PRNG_SEED_OVERRIDE_CTRL_override_en` is set and the low nine bits of `Config.PRNG_SEED_OVERRIDE_CTRL_prng_id` are `128 + 2 * Lane`, that lane's state is `Config.PRNG_SEED_OVERRIDE_DATA_seed_override`, as `AdvancePRNG` shows, and a write of either override word sets it so at once. When `override_en` is cleared, the lane continues from that value. Any other value of `prng_id` holds no Vector Unit lane. Writing `PRNG_SEED_Seed_Val` while `override_en` is set is `UnsupportedFunctionality`.

Writing to `Config.PRNG_SEED_Seed_Val_ADDR32` (see [backend configuration](BackendConfiguration.md#special-cases)) seeds every lane's PRNG, though each lane ends up with a different state:

```c
uint32_t StepSeederPRNG(uint32_t State) { // Quasar's seeder has its own LFSR
  uint32_t Taps = std::popcount(State & 0xD0A00001u);
  return (~Taps << 31) | (State >> 1);
}

void SeedPRNGs(uint32_t Seed) {
  for (unsigned Lane = 0; Lane < 32; ++Lane) {
    unsigned Steps = (TTArchitecture == Quasar ? 192 : TTArchitecture == Blackhole ? 97 : 96) - 2 * Lane;
    uint32_t S = Seed;
    for (unsigned i = 0; i < Steps; ++i) {
      S = TTArchitecture == Quasar ? StepSeederPRNG(S) : StepPRNG(S);
    }
    PRNGState[Lane] = S;
  }
}
```

On Wormhole, the seeding is not instantaneous: the hardware hands out the lanes' seeds one at a time, lane 31 first, almost at once, and lane 0 last, about 64 cycles after the write. Until a lane's seed arrives, `AdvancePRNG` returns values from that lane's old state, and the seed then replaces whatever state that left, so software must wait at least 100 cycles after writing `PRNG_SEED_Seed_Val` before any instruction that uses the PRNG. The same write also seeds the PRNGs used for stochastic rounding outside the Vector Unit, later in the same sweep; writing `PRNG_SEED_Seed_Val` again within about 250 cycles of the previous write leaves every PRNG's state as an `UnpredictableValue()`.

On Blackhole, the seeding is not instantaneous: the hardware hands out the lanes' seeds one at a time, lane 31 first, about 280 cycles after the write, and lane 0 last, about 780 cycles after it. Until a lane's seed arrives, `AdvancePRNG` returns values from that lane's old state, and the seed then replaces whatever state that left, so software must wait at least 800 cycles after writing `PRNG_SEED_Seed_Val` before any instruction that uses the PRNG. The same write also seeds the PRNGs used for stochastic rounding outside the Vector Unit, the last of them about 1800 cycles after the write; writing `PRNG_SEED_Seed_Val` again before then leaves every PRNG's state as an `UnpredictableValue()`.

On Wormhole, a lane takes its seed only if the Vector Unit's clock is running when the lane's turn comes, and the seeding does not start that clock. While Tensix clock gating (`CG_CTRL_EN`) is enabled and the Vector Unit is idle, the gated clock is stopped, so lanes whose turn comes then keep their old state: with the Vector Unit idle throughout, no lane is seeded at all, at any hysteresis. To seed every lane, software should either disable clock gating of the Vector Unit for the duration, or keep the Vector Unit busy with a dense stream of instructions from the write until the seeding is done (for example, writing `PRNG_SEED_Seed_Val` and then issuing 600 consecutive `SFPNOP` instructions from the same thread). Sparser streams seed only the lanes whose turn happens to come while the clock runs.

The statistical properties of this PRNG are poor, so software is encouraged to build its own PRNG if high quality randomness is required.

## Sticky flags

This section describes Quasar.

The Vector Unit has four sticky flags, which software reads in bits 0 to 3 of the local register `STICKY_BITS`, at `0x0080_0088` in each TRISC's address space (the register's other bits belong to other units and are not described here):

```c
uint4_t StickyFlags = 0; // Quasar only: bit 0 overflow, bit 1 denormal, bit 2 infinity, bit 3 NaN
```

Instructions only set flags. In each lane that is enabled as the instruction begins, it sets the flags the table below gives, whichever `LReg` it writes (one that ignores writes included). A store to `STICKY_BITS` that writes its byte 0 sets `StickyFlags` to bits 0 to 3 of the value stored, so storing 0 clears all four. `STICKY_BITS` is a debug register with no known software use, and its flags are shared by all four threads, so software should not rely on them: a load or store of `STICKY_BITS` is `NonContractualBehavior`.

|Instructions|Overflow (bit 0)|Denormal (bit 1)|Infinity (bit 2)|NaN (bit 3)|
|---|---|---|---|---|
|[`SFPMAD`](SFPMAD.md), [`SFPADD`](SFPADD.md), [`SFPMUL`](SFPMUL.md), [`SFPADDI`](SFPADDI.md), [`SFPMULI`](SFPMULI.md), [`SFPLUT`](SFPLUT.md), [`SFPLUTFP32`](SFPLUTFP32.md)|The result of [`MAD`](VectorUnitMAD.md) is infinite and none of its three inputs is|`MAD` flushed its result to zero from below the normal range ([details](VectorUnitMAD.md#sticky-flags))|The result of `MAD` is infinite|The result of `MAD` is NaN|
|[`SFPIADD`](SFPIADD.md)|The addition or subtraction overflows as a signed 32-bit integer||||
|[`SFPDIVP2`](SFPDIVP2.md), [`SFPSETEXP`](SFPSETEXP.md), [`SFPSETMAN`](SFPSETMAN.md), [`SFPSETSGN`](SFPSETSGN.md)||The result's exponent field is 0 and its mantissa nonzero|The result is infinite|The result is NaN|
|[`SFPNONLINEAR`](SFPNONLINEAR.md)|||The result is infinite|The result is NaN|
|[`SFPABS`](SFPABS.md) with `SFPABS_MOD1_FLOAT`, [`SFPCAST`](SFPCAST.md) with `SFPCAST_MOD1_FP32_TO_SM32_RNE` or `SFPCAST_MOD1_FP32_TO_SM32_STOCH`, [`SFPSTOCHRND`](SFPSTOCHRND.md) from FP32 ([to FP16](SFPSTOCHRND_FloatFloat.md) or [to an integer](SFPSTOCHRND_FloatInt.md))|||`VC` is infinite|`VC` is NaN|
|[`SFPLE`](SFPLE.md), [`SFPGT`](SFPGT.md) with `Fp32`|||`VC` or `VD` is infinite, and neither is NaN|`VC` or `VD` is NaN|

No other instruction sets a flag: neither `SFPSWAP` nor `SFPMUL24`, though both use the MAD sub-unit, nor `SFPABS` of -2<sup>31</sup> in integer mode, nor `SFPCAST`'s saturation with `SFPCAST_MOD1_INT32_TO_SM32`.
