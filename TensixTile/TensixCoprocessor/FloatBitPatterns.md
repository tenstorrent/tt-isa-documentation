# Floating-point bit patterns

The Tensix coprocessor does not entirely conform to IEEE 754. For the various floating-point formats supported by arithmetic instructions within the coprocessor, this page outlines the IEEE 754 interpretation of various bit patterns, along with the coprocessor interpretation of those bit patterns.

Software running on the host system will generally expect IEEE 754 interpretation of various bit patterns, so to bridge the gap between the interpretations, software may want to perform a pre-processing step before presenting data to the coprocessor, and similarly perform a post-processing step after receiving data back from the coprocessor. This is especially true for FP16 data.

The tables give each unit's interpretation; the Matrix Unit (FPU) has a column for Wormhole and Blackhole and one for Quasar, and the Vector Unit (SFPU) column holds for all three chips except where it says otherwise. Quasar has FP8 and MX formats in place of BFP; see [Quasar](#quasar).

## FP32

<table><thead><tr><th>Sign</th><th>Exp&nbsp;(8b)</th><th>Mant&nbsp;(23b)</th><th>IEEE 754</th><th>Vector Unit (SFPU)</th><th>Matrix Unit (FPU), Wormhole and Blackhole</th><th>Matrix Unit (FPU), Quasar</th></tr></thead>
<tr><td>0</td><td>255</td><td>Non-zero</td><td colspan="2">+NaN</td><td>(1 + Mant/2<sup>23</sup>) * 2<sup>Exp-127</sup> (†)</td><td>+NaN</td></tr>
<tr><td>0</td><td>255</td><td>0</td><td colspan="2">+Infinity</td><td>(1 + Mant/2<sup>23</sup>) * 2<sup>Exp-127</sup> (‡)</td><td>+Infinity</td></tr>
<tr><td>0</td><td>1 - 254</td><td>Any</td><td colspan="4">(1 + Mant/2<sup>23</sup>) * 2<sup>Exp-127</sup></td></tr>
<tr><td>0</td><td>0</td><td>Non-zero</td><td>(0 + Mant/2<sup>23</sup>) * 2<sup>-126</sup></td><td colspan="3">+0 (†)</td></tr>
<tr><td>0</td><td>0</td><td>0</td><td colspan="4">+0</td></tr>
<tr><td>1</td><td>0</td><td>0</td><td>-0</td><td colspan="2">-0 (†)</td><td>-0</td></tr>
<tr><td>1</td><td>0</td><td>Non-zero</td><td>-(0 + Mant/2<sup>23</sup>) * 2<sup>-126</sup></td><td colspan="3">-0 (†)</td></tr>
<tr><td>1</td><td>1 - 254</td><td>Any</td><td colspan="4">-(1 + Mant/2<sup>23</sup>) * 2<sup>Exp-127</sup></td></tr>
<tr><td>1</td><td>255</td><td>0</td><td colspan="2">-Infinity</td><td>-(1 + Mant/2<sup>23</sup>) * 2<sup>Exp-127</sup> (‡)</td><td>-Infinity</td></tr>
<tr><td>1</td><td>255</td><td>Non-zero</td><td colspan="2">-NaN</td><td>-(1 + Mant/2<sup>23</sup>) * 2<sup>Exp-127</sup> (†)</td><td>-NaN (†)</td></tr></table>

(†) Arithmetic instructions will never produce this bit pattern as an output, but if this bit pattern is presented as an input, it'll be interpreted as shown.

(‡) In some contexts, this bit pattern behaves similarly to ±Infinity, as Wormhole's and Blackhole's Matrix Unit (FPU) will output this bit pattern for values whose magnitude is too large to represent.

On Blackhole and Quasar, the Vector Unit (SFPU)'s arithmetic can produce -0, as it flushes a result below the normal range to a zero of the same sign (see [`SFPMAD`](SFPMAD.md)).

When the Vector Unit (SFPU) emits a NaN value on Wormhole, the mantissa will be _some_ non-zero value: the least significant bit of the mantissa will always be set, and the remaining bits may or may not be set. On Blackhole and Quasar, it is always the canonical NaN with bit pattern `0x7fc00000`.

## TF32

There is no IEEE 754 specification for this type, but one can be reasonably inferred by starting with IEEE 754 FP32 and then truncating the mantissa down to 10 bits.

<table><thead><tr><th>Sign</th><th>Exp&nbsp;(8b)</th><th>Mant&nbsp;(10b)</th><th>Truncated IEEE 754 FP32</th><th>Matrix Unit (FPU), Wormhole and Blackhole</th><th>Matrix Unit (FPU), Quasar</th></tr></thead>
<tr><td>0</td><td>255</td><td>Non-zero</td><td>+NaN</td><td>(1 + Mant/2<sup>10</sup>) * 2<sup>Exp-127</sup> (†)</td><td>+NaN</td></tr>
<tr><td>0</td><td>255</td><td>0</td><td>+Infinity</td><td>(1 + Mant/2<sup>10</sup>) * 2<sup>Exp-127</sup> (‡)</td><td>+Infinity</td></tr>
<tr><td>0</td><td>1 - 254</td><td>Any</td><td colspan="3">(1 + Mant/2<sup>10</sup>) * 2<sup>Exp-127</sup></td></tr>
<tr><td>0</td><td>0</td><td>Non-zero</td><td>(0 + Mant/2<sup>10</sup>) * 2<sup>-126</sup></td><td colspan="2">+0 (†)</td></tr>
<tr><td>0</td><td>0</td><td>0</td><td colspan="3">+0</td></tr>
<tr><td>1</td><td>0</td><td>0</td><td>-0</td><td>-0 (†)</td><td>-0</td></tr>
<tr><td>1</td><td>0</td><td>Non-zero</td><td>-(0 + Mant/2<sup>10</sup>) * 2<sup>-126</sup></td><td colspan="2">-0 (†)</td></tr>
<tr><td>1</td><td>1 - 254</td><td>Any</td><td colspan="3">-(1 + Mant/2<sup>10</sup>) * 2<sup>Exp-127</sup></td></tr>
<tr><td>1</td><td>255</td><td>0</td><td>-Infinity</td><td>-(1 + Mant/2<sup>10</sup>) * 2<sup>Exp-127</sup> (‡)</td><td>-Infinity</td></tr>
<tr><td>1</td><td>255</td><td>Non-zero</td><td>-NaN</td><td>-(1 + Mant/2<sup>10</sup>) * 2<sup>Exp-127</sup> (†)</td><td>-NaN (†)</td></tr></table>

(†) Arithmetic instructions will never produce this bit pattern as an output, but if this bit pattern is presented as an input, it'll be interpreted as shown.

(‡) In some contexts, this bit pattern behaves similarly to ±Infinity, as Wormhole's and Blackhole's Matrix Unit (FPU) will output this bit pattern for values whose magnitude is too large to represent.

## BF16

There is no IEEE 754 specification for this type, but one can be reasonably inferred by starting with IEEE 754 FP32 and then truncating the mantissa down to 7 bits.

<table><thead><tr><th>Sign</th><th>Exp&nbsp;(8b)</th><th>Mant&nbsp;(7b)</th><th>Truncated IEEE 754 FP32</th><th>Vector Unit (SFPU)</th><th>Matrix Unit (FPU), Wormhole and Blackhole</th><th>Matrix Unit (FPU), Quasar</th></tr></thead>
<tr><td>0</td><td>255</td><td>Non-zero</td><td colspan="2">+NaN</td><td>(1 + Mant/2<sup>7</sup>) * 2<sup>Exp-127</sup> (†)</td><td>+NaN</td></tr>
<tr><td>0</td><td>255</td><td>0</td><td colspan="2">+Infinity</td><td>(1 + Mant/2<sup>7</sup>) * 2<sup>Exp-127</sup> (‡)</td><td>+Infinity</td></tr>
<tr><td>0</td><td>1 - 254</td><td>Any</td><td colspan="4">(1 + Mant/2<sup>7</sup>) * 2<sup>Exp-127</sup></td></tr>
<tr><td>0</td><td>0</td><td>Non-zero</td><td>(0 + Mant/2<sup>7</sup>) * 2<sup>-126</sup></td><td colspan="3">+0 (†)</td></tr>
<tr><td>0</td><td>0</td><td>0</td><td colspan="4">+0</td></tr>
<tr><td>1</td><td>0</td><td>0</td><td>-0</td><td colspan="2">-0 (†)</td><td>-0</td></tr>
<tr><td>1</td><td>0</td><td>Non-zero</td><td>-(0 + Mant/2<sup>7</sup>) * 2<sup>-126</sup></td><td colspan="3">-0 (†)</td></tr>
<tr><td>1</td><td>1 - 254</td><td>Any</td><td colspan="4">-(1 + Mant/2<sup>7</sup>) * 2<sup>Exp-127</sup></td></tr>
<tr><td>1</td><td>255</td><td>0</td><td colspan="2">-Infinity</td><td>-(1 + Mant/2<sup>7</sup>) * 2<sup>Exp-127</sup> (‡)</td><td>-Infinity</td></tr>
<tr><td>1</td><td>255</td><td>Non-zero</td><td colspan="2">-NaN</td><td>-(1 + Mant/2<sup>7</sup>) * 2<sup>Exp-127</sup> (†)</td><td>-NaN (†)</td></tr></table>

(†) Arithmetic instructions will never produce this bit pattern as an output, but if this bit pattern is presented as an input, it'll be interpreted as shown.

(‡) In some contexts, this bit pattern behaves similarly to ±Infinity, as Wormhole's and Blackhole's Matrix Unit (FPU) will output this bit pattern for values whose magnitude is too large to represent.

## FP16

<table><thead><tr><th>Sign</th><th>Exp&nbsp;(5b)</th><th>Mant&nbsp;(10b)</th><th>IEEE 754</th><th>Vector Unit (SFPU), Wormhole and Blackhole</th><th>Matrix Unit (FPU), Wormhole and Blackhole</th><th>Matrix Unit (FPU), Quasar</th></tr></thead>
<tr><td>0</td><td>31</td><td>1023</td><td>+NaN</td><td>(1 + Mant/2<sup>10</sup>) * 2<sup>Exp-15</sup> or +Infinity</td><td>(1 + Mant/2<sup>10</sup>) * 2<sup>Exp-15</sup> (‡)</td><td>+NaN</td></tr>
<tr><td>0</td><td>31</td><td>1 - 1022</td><td>+NaN</td><td colspan="2">(1 + Mant/2<sup>10</sup>) * 2<sup>Exp-15</sup></td><td>+NaN</td></tr>
<tr><td>0</td><td>31</td><td>0</td><td>+Infinity</td><td colspan="2">(1 + Mant/2<sup>10</sup>) * 2<sup>Exp-15</sup></td><td>+Infinity</td></tr>
<tr><td>0</td><td>1 - 30</td><td>Any</td><td colspan="4">(1 + Mant/2<sup>10</sup>) * 2<sup>Exp-15</sup></td></tr>
<tr><td>0</td><td>0</td><td>Non-zero</td><td>(0 + Mant/2<sup>10</sup>) * 2<sup>-14</sup></td><td><a href="SFPLOADI.md"><code>SFPLOADI</code></a>: (1 + Mant/2<sup>10</sup>) * 2<sup>Exp-15</sup><br/><a href="SFPLOAD.md"><code>SFPLOAD</code></a>: (0 + Mant/2<sup>10</sup>) * 2<sup>-126</sup> (*)</td><td colspan="2">+0 (†)</td></tr>
<tr><td>0</td><td>0</td><td>0</td><td>+0</td><td><a href="SFPLOADI.md"><code>SFPLOADI</code></a>: (1 + Mant/2<sup>10</sup>) * 2<sup>Exp-15</sup><br/><a href="SFPLOAD.md"><code>SFPLOAD</code></a> and <a href="SFPSTORE.md"><code>SFPSTORE</code></a>: +0</td><td colspan="2">+0</td></tr>
<tr><td>1</td><td>0</td><td>0</td><td>-0</td><td><a href="SFPLOAD.md"><code>SFPLOAD</code></a> and <a href="SFPSTORE.md"><code>SFPSTORE</code></a>: -0<br/><a href="SFPLOADI.md"><code>SFPLOADI</code></a>: -(1 + Mant/2<sup>10</sup>) * 2<sup>Exp-15</sup></td><td>-0 (†)</td><td>-0</td></tr>
<tr><td>1</td><td>0</td><td>Non-zero</td><td>-(0 + Mant/2<sup>10</sup>) * 2<sup>-14</sup></td><td><a href="SFPLOAD.md"><code>SFPLOAD</code></a>: -(0 + Mant/2<sup>10</sup>) * 2<sup>-126</sup> (*)<br/><a href="SFPLOADI.md"><code>SFPLOADI</code></a>: -(1 + Mant/2<sup>10</sup>) * 2<sup>Exp-15</sup></td><td colspan="2">-0 (†)</td></tr>
<tr><td>1</td><td>1 - 30</td><td>Any</td><td colspan="4">-(1 + Mant/2<sup>10</sup>) * 2<sup>Exp-15</sup></td></tr>
<tr><td>1</td><td>31</td><td>0</td><td>-Infinity</td><td colspan="2">-(1 + Mant/2<sup>10</sup>) * 2<sup>Exp-15</sup></td><td>-Infinity</td></tr>
<tr><td>1</td><td>31</td><td>1 - 1022</td><td>-NaN</td><td colspan="2">-(1 + Mant/2<sup>10</sup>) * 2<sup>Exp-15</sup></td><td>-NaN (†)</td></tr>
<tr><td>1</td><td>31</td><td>1023</td><td>-NaN</td><td>-(1 + Mant/2<sup>10</sup>) * 2<sup>Exp-15</sup> or -Infinity</td><td>-(1 + Mant/2<sup>10</sup>) * 2<sup>Exp-15</sup> (‡)</td><td>-NaN (†)</td></tr></table>

(†) Arithmetic instructions will never produce this bit pattern as an output, but if this bit pattern is presented as an input, it'll be interpreted as shown.

(‡) In some contexts, this bit pattern behaves similarly to ±Infinity, as Wormhole's and Blackhole's Matrix Unit (FPU) will output this bit pattern for values whose magnitude is too large to represent (as will [`SFPSTORE`](SFPSTORE.md)), and [`SFPLOAD`](SFPLOAD.md) can optionally be configured to interpret this bit pattern as ±Infinity.

(*) This will become an FP32 denormal, which subsequent arithmetic instructions within the Vector Unit (SFPU) will interpret as zero.

## BFP

Wormhole and Blackhole have BFP formats; Quasar does not (it has [MX formats](#mx-formats) instead). The coprocessor's packers and unpackers support a variety of block float formats, which are collectively called BFP formats. These consist of either 8 or 4 or 2 bits per datum, where the most significant bit is a sign bit and the remaining bits are a magnitude. Exponents are separate, with each group of 16 datums sharing a common 8-bit exponent (though BFP8a/BFP4a/BFP2a only use the low five bits of the exponent and expect the high three bits to be zero).

### BFP8 and BFP8a

<table><thead><tr><th>Sign</th><th>Exp</th><th>Mag&nbsp;(7b)</th><th>BFP8 Meaning</th><th>BFP8a Meaning</th></tr></thead>
<tr><td>0</td><td>Any</td><td>1 - 127</td><td>Mag/2<sup>6</sup> * 2<sup>Exp-127</sup></td><td>Mag/2<sup>6</sup> * 2<sup>Exp-15</sup></td></tr>
<tr><td>0</td><td>Any</td><td>0</td><td>+0</td><td>+0</td></tr>
<tr><td>1</td><td>Any</td><td>1 - 127</td><td>-Mag/2<sup>6</sup> * 2<sup>Exp-127</sup></td><td>-Mag/2<sup>6</sup> * 2<sup>Exp-15</sup></td></tr>
<tr><td>1</td><td>Any</td><td>0</td><td>-2<sup>128</sup> or -Infinity</td><td>-2<sup>16</sup></td></tr></table>

### BFP4 and BFP4a

<table><thead><tr><th>Sign</th><th>Exp</th><th>Mag&nbsp;(3b)</th><th>BFP4 Meaning</th><th>BFP4a Meaning</th></tr></thead>
<tr><td>0</td><td>Any</td><td>1 - 7</td><td>Mag/2<sup>2</sup> * 2<sup>Exp-127</sup></td><td>Mag/2<sup>2</sup> * 2<sup>Exp-15</sup></td></tr>
<tr><td>0</td><td>Any</td><td>0</td><td>+0</td><td>+0</td></tr>
<tr><td>1</td><td>Any</td><td>1 - 7</td><td>-Mag/2<sup>2</sup> * 2<sup>Exp-127</sup></td><td>-Mag/2<sup>2</sup> * 2<sup>Exp-15</sup></td></tr>
<tr><td>1</td><td>Any</td><td>0</td><td>-2<sup>128</sup> or -Infinity</td><td>-2<sup>16</sup></td></tr></table>

### BFP2 and BFP2a

<table><thead><tr><th>Sign</th><th>Exp</th><th>Mag&nbsp;(1b)</th><th>BFP2 Meaning</th><th>BFP2a Meaning</th></tr></thead>
<tr><td>0</td><td>Any</td><td>1</td><td>2<sup>Exp-127</sup></td><td>2<sup>Exp-15</sup></td></tr>
<tr><td>0</td><td>Any</td><td>0</td><td>+0</td><td>+0</td></tr>
<tr><td>1</td><td>Any</td><td>1</td><td>-2<sup>Exp-127</sup></td><td>-2<sup>Exp-15</sup></td></tr>
<tr><td>1</td><td>Any</td><td>0</td><td>-2<sup>128</sup> or -Infinity</td><td>-2<sup>16</sup></td></tr></table>

### Conversion routines

The unpackers convert BFP8 / BFP4 / BFP2 to BF16 with `BFP8ToBF16`, and BFP8a / BFP4a / BFP2a to FP16 with `BFP8aToFP16`, both in [`UNPACR`'s functional model](UNPACR_Regular.md#functional-model), which also gives the datums that Blackhole converts differently and what happens when the exponent leaves FP16's range.

## Quasar

On Quasar, the Matrix Unit (FPU) treats the all-ones exponent as IEEE 754 does (its column above). Infinity times zero and Infinity minus Infinity give NaN, and every NaN it emits is the one pattern with a clear sign bit and all exponent and mantissa bits set (`0x7fffffff` in FP32 layout). A result below the normal range is a zero of its sign, and one too large to represent is ±Infinity. The exact rules, including how a NaN is recognized in each fidelity phase, are in [Matrix Unit arithmetic](MatrixUnitArithmetic.md#quasar). The Vector Unit (SFPU) interprets FP32 bit patterns as on Blackhole (see [`SFPMAD`](SFPMAD.md)); how [`SFPLOAD`](SFPLOAD.md) reads FP16 on Quasar is on its page.

Quasar's L1 formats add two FP8 formats and the OCP microscaling (MX) formats, which the unpackers convert to the register formats and the packers produce.

### FP8

<table><thead><tr><th>Format</th><th>Sign, exponent, mantissa</th><th>Bias</th><th>All-ones exponent</th><th>Zero exponent</th></tr></thead>
<tr><td>FP8 E5M2</td><td>1, 5, 2</td><td>15</td><td>±Infinity (mantissa 0) or NaN, as IEEE 754</td><td>denormal (0 + Mant/2<sup>2</sup>) * 2<sup>-14</sup></td></tr>
<tr><td>FP8 E4M3</td><td>1, 4, 3</td><td>7</td><td>NaN for mantissa 7 (`S.1111.111`); other mantissas are finite, (1 + Mant/2<sup>3</sup>) * 2<sup>8</sup>; no infinity</td><td>denormal (0 + Mant/2<sup>3</sup>) * 2<sup>-6</sup></td></tr></table>

The unpackers keep denormals of both formats, except that an FP8 E5M2 denormal becomes a zero of its sign when the unpacker's output format is FP16.

### MX formats

An MX format stores a block of 32 datums with one shared 8-bit scale `Scale`, which multiplies each element by 2<sup>Scale-127</sup>. A `Scale` of 255 makes every datum of its block NaN.

<table><thead><tr><th>Format</th><th>Element</th><th>Element meaning</th></tr></thead>
<tr><td>MXFP8 E5M2</td><td>sign, 5-bit exponent, 2-bit mantissa</td><td>as FP8 E5M2: bias 15, ±Infinity and NaN</td></tr>
<tr><td>MXFP8 E4M3</td><td>sign, 4-bit exponent, 3-bit mantissa</td><td>as FP8 E4M3: bias 7, NaN `S.1111.111` only</td></tr>
<tr><td>MXFP6 E3M2</td><td>sign, 3-bit exponent, 2-bit mantissa</td><td>bias 3, no infinity or NaN</td></tr>
<tr><td>MXFP6 E2M3</td><td>sign, 2-bit exponent, 3-bit mantissa</td><td>bias 1, no infinity or NaN</td></tr>
<tr><td>MXFP4</td><td>sign, 2-bit exponent, 1-bit mantissa</td><td>bias 1, no infinity or NaN</td></tr>
<tr><td>MXINT8</td><td>8-bit two's complement integer <code>k</code></td><td>k/2<sup>6</sup></td></tr>
<tr><td>MXINT4</td><td>4-bit two's complement integer <code>k</code></td><td>k/2<sup>2</sup></td></tr>
<tr><td>MXINT2</td><td>sign bit, magnitude bit</td><td>±1 for magnitude 1, a zero of its sign for magnitude 0</td></tr></table>

In the float elements, a zero exponent gives a denormal, (0 + Mant/2<sup>m</sup>) * 2<sup>1-Bias</sup> for an `m`-bit mantissa. Each 6-bit element takes a byte, in its high six bits. When the unpackers convert an MX datum, a scaled value below the normal range of the output format becomes a zero of its sign, and one above its range becomes ±Infinity.

In MXINT8 and MXINT4, the most negative element (`0x80`, `0x8`) does not mean -128 or -8: it is -0, as is MXINT2's `0b10`. With `FMT_CTRL_MXINT_NEGZERO_EQ_NEGINF` set, the unpackers read those elements as -Infinity instead, and the packers write -Infinity as them.
