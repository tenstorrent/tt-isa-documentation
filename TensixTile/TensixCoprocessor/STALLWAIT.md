# `STALLWAIT` (Limit thread execution until assorted conditions met)

**Summary:** One or more assorted conditions are selected using a bitmask, and one or more blocked instructions are selected using another bitmask. The issuing thread can continue execution until one of the blocked instructions is reached, at which point execution of the thread is paused until all of the selected conditions are simultaneously met.

A `BlockMask` of zero, or no condition selected (a `ConditionMask` of zero on Wormhole and Blackhole), is `NonContractualBehavior`; it has no known usage.

**Backend execution unit:** [Sync Unit](SyncUnit.md)

> [!TIP]
> Blackhole renumbers the condition mask bits slightly as compared to Wormhole, and Quasar selects up to three conditions by index instead of by mask. Software is encouraged to use architecture-specific defines to abstract away the differences.

## Syntax

```c
TT_STALLWAIT(/* u9 */ BlockMask, /* u15 */ ConditionMask)
```

On Quasar, the syntax is instead:

```c
TT_STALLWAIT(/* u9 */ BlockMask, /* u5 */ ConditionIndex2, /* u5 */ ConditionIndex1, /* u5 */ ConditionIndex0)
```

## Encoding

![](../../Diagrams/Out/Bits32_STALLWAIT.svg)

On Blackhole, `ConditionMask` is a `u13` rather than a `u15`, giving this encoding:

![](../../Diagrams/Out/Bits32_STALLWAIT_BH.svg)

On Quasar, `ConditionIndex0` is bits 4 through 0, `ConditionIndex1` bits 9 through 5, `ConditionIndex2` bits 14 through 10 and `BlockMask` bits 23 through 15.

## Functional model

The instruction is considered complete once the following happens:
```c
if (TTArchitecture == Quasar) {
  // First waits at the Wait Gate while the thread has a latched wait instruction
  bool Reserved0 = QuasarIndexIsReserved(ConditionIndex0);
  bool Reserved1 = QuasarIndexIsReserved(ConditionIndex1);
  bool Reserved2 = QuasarIndexIsReserved(ConditionIndex2);
  if (Reserved0 || Reserved1 || Reserved2) {
    NonContractualBehavior(); // A reserved index selects nothing, as 0 does
  }
  uint21_t Selected = QuasarConditionOfIndex(ConditionIndex0) | QuasarConditionOfIndex(ConditionIndex1) | QuasarConditionOfIndex(ConditionIndex2);
  if (Selected == 0 || BlockMask == 0) {
    NonContractualBehavior(); // No condition selected, or a block mask of zero: no known usage
  }
  WaitGate[CurrentThread].LatchedWaitInstruction.Opcode = STALLWAIT;
  WaitGate[CurrentThread].LatchedWaitInstruction.ConditionMask = Selected ? Selected : 0x3F;
  WaitGate[CurrentThread].LatchedWaitInstruction.BlockMask = BlockMask ? BlockMask : (1u << 6);
  WaitGate[CurrentThread].LatchedWaitInstruction.SemaphoreMask = 0;
  return;
}
if (ConditionMask == 0 || BlockMask == 0) {
  NonContractualBehavior(); // A mask of zero: no known usage
}
if ((TTArchitecture == Blackhole) && (ConditionMask & (1u << 6))) {
  NonContractualBehavior(); // Blackhole's C6: no known usage
}
if ((TTArchitecture == Blackhole) && (ConditionMask & (1u << 9))) {
  UnsupportedFunctionality(); // Blackhole's C9: no known usage
  // The model continues to describe this condition
}

WaitGate[CurrentThread].LatchedWaitInstruction.Opcode = STALLWAIT;
WaitGate[CurrentThread].LatchedWaitInstruction.ConditionMask = ConditionMask ? ConditionMask : (TTArchitecture == Blackhole ? 0x0F : 0x7F);
WaitGate[CurrentThread].LatchedWaitInstruction.BlockMask = BlockMask ? BlockMask : (1u << 6);
WaitGate[CurrentThread].LatchedWaitInstruction.SemaphoreMask = 0;
```

Supporting definitions:
```c
bool QuasarIndexIsReserved(uint5_t Index) {
  return Index >= 24 || (Index <= 11 && Index != 1 && (Index & 1));
}

uint21_t QuasarConditionOfIndex(uint5_t Index) {
  if (Index == 0 || QuasarIndexIsReserved(Index)) return 0;
  if (Index <= 12) return 1u << (Index >> 1); // 1 selects C0, 2 C1, 4 C2, 6 C3, 8 C4, 10 C5, 12 C6
  return 1u << (Index - 4);                  // 13 selects C9, 14 C10, ... 23 C19
}
```

The Wait Gate then evaluates the latched wait instruction every cycle, forgetting it once its conditions are met; instructions it blocks can pass from the next cycle on (on Wormhole and Quasar, the [Wait Gate](WaitGate.md)'s functional model has the details). The new latched wait instruction takes effect immediately, so the instruction immediately after `STALLWAIT` is always subject to the block mask for at least one cycle, even if the condition(s) are met immediately.

If a thread presents a `STALLWAIT` instruction whilst it already has a latched wait instruction, then `STALLWAIT` does not execute until the previously latched wait instruction has been forgotten, so a `STALLWAIT` never replaces a latched wait instruction. Instructions after the `STALLWAIT` wait behind it. On Wormhole, [`SEMWAIT`](SEMWAIT.md) does _not_ behave this way; see its description for details. On Blackhole and Quasar, [`SEMWAIT`](SEMWAIT.md) (and, on Blackhole, [`STREAMWAIT`](STREAMWAIT.md)) behave this way too, so a new wait instruction never replaces a latched one.

## Block mask

The block mask consists of nine bits, named B0 (least significant bit) through B8 (most significant bit). The approximate meaning of each bit is:

||Approximate meaning|
|---|---|
|**B0**|Block thread from starting new [Miscellaneous Unit](MiscellaneousUnit.md), [Mover](XMOV.md), [Scalar Unit (ThCon)](ScalarUnit.md), [Packer](Packers/README.md), or Unpacker instructions|
|**B1**|Block thread from starting new [Sync Unit](SyncUnit.md) instructions|
|**B2**|Block thread from starting new [Packer](Packers/README.md) instructions|
|**B3**|Block thread from starting new Unpacker instructions|
|**B4**|Block thread from starting new [Mover](XMOV.md) instructions|
|**B5**|Block thread from starting new [Scalar Unit (ThCon)](ScalarUnit.md) instructions|
|**B6**|Block thread from starting new [Matrix Unit (FPU)](MatrixUnit.md) instructions|
|**B7**|Block thread from starting new [Configuration Unit](ConfigurationUnit.md) instructions|
|**B8**|Block thread from starting new Vector Unit (SFPU) instructions|

The exact set of instructions blocked from starting by each bit, on Wormhole and Blackhole, is:

<table><thead><tr><th>Instruction</th><th>B0</th><th>B1</th><th>B2</th><th>B3</th><th>B4</th><th>B5</th><th>B6</th><th>B7</th><th>B8</th></tr></thead>
<tr><th align="left"><code>ADDDMAREG</code></th><td align="center">❌</td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td><td></td></tr>
<tr><th align="left"><code>ADDRCRXY</code></th><td align="center">❌</td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td></tr>
<tr><th align="left"><code>ADDRCRZW</code></th><td align="center">❌</td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td></tr>
<tr><th align="left"><code>APOOL3S1</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td></tr>
<tr><th align="left"><code>APOOL3S2</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td></tr>
<tr><th align="left"><code>ATCAS</code></th><td align="center">❌</td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td><td></td></tr>
<tr><th align="left"><code>ATGETM</code></th><td></td><td align="center">❌</td><td></td><td></td><td></td><td></td><td></td><td></td><td></td></tr>
<tr><th align="left"><code>ATINCGET</code></th><td align="center">❌</td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td><td></td></tr>
<tr><th align="left"><code>ATINCGETPTR</code></th><td align="center">❌</td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td><td></td></tr>
<tr><th align="left"><code>ATRELM</code></th><td></td><td align="center">❌</td><td></td><td></td><td></td><td></td><td></td><td></td><td></td></tr>
<tr><th align="left"><code>ATSWAP</code></th><td align="center">❌</td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td><td></td></tr>
<tr><th align="left"><code>BITWOPDMAREG</code></th><td align="center">❌</td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td><td></td></tr>
<tr><th align="left"><code>CFGSHIFTMASK</code> (Blackhole)</th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td></tr>
<tr><th align="left"><code>CLEARDVALID</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td></tr>
<tr><th align="left"><code>CLREXPHIST</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td></tr>
<tr><th align="left"><code>CMPDMAREG</code></th><td align="center">❌</td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td><td></td></tr>
<tr><th align="left"><code>CONV3S1</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td></tr>
<tr><th align="left"><code>CONV3S2</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td></tr>
<tr><th align="left"><code>DMANOP</code></th><td align="center">❌</td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td><td></td></tr>
<tr><th align="left"><code>DOTPV</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td></tr>
<tr><th align="left"><code>ELWADD</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td></tr>
<tr><th align="left"><code>ELWMUL</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td></tr>
<tr><th align="left"><code>ELWSUB</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td></tr>
<tr><th align="left"><code>FLUSHDMA</code></th><td align="center">❌</td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td><td></td></tr>
<tr><th align="left"><code>GAPOOL</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td></tr>
<tr><th align="left"><code>GATESRCRST</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td></tr>
<tr><th align="left"><code>GMPOOL</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td></tr>
<tr><th align="left"><code>INCADCXY</code></th><td align="center">❌</td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td></tr>
<tr><th align="left"><code>INCADCZW</code></th><td align="center">❌</td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td></tr>
<tr><th align="left"><code>INCRWC</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td></tr>
<tr><th align="left"><code>LOADIND</code></th><td align="center">❌</td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td><td></td></tr>
<tr><th align="left"><code>LOADREG</code></th><td align="center">❌</td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td><td></td></tr>
<tr><th align="left"><code>MFCONV3S1</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td></tr>
<tr><th align="left"><code>MOP</code></th><td align="center" colspan="9">N/A: Processed by MOP Expander, so never reaches the Wait Gate</td></tr>
<tr><th align="left"><code>MOP_CFG</code></th><td align="center" colspan="9">N/A: Processed by MOP Expander, so never reaches the Wait Gate</td></tr>
<tr><th align="left"><code>MOVA2D</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td></tr>
<tr><th align="left"><code>MOVB2A</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td></tr>
<tr><th align="left"><code>MOVB2D</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td></tr>
<tr><th align="left"><code>MOVD2A</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td></tr>
<tr><th align="left"><code>MOVD2B</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td></tr>
<tr><th align="left"><code>MOVDBGA2D</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td></tr>
<tr><th align="left"><code>MPOOL3S1</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td></tr>
<tr><th align="left"><code>MPOOL3S2</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td></tr>
<tr><th align="left"><code>MULDMAREG</code></th><td align="center">❌</td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td><td></td></tr>
<tr><th align="left"><code>MVMUL</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td></tr>
<tr><th align="left"><code>NOP</code></th><td align="center" colspan="9">Special case: ❌ if all bits of the block mask are set</td></tr>
<tr><th align="left"><code>PACR</code></th><td align="center">❌</td><td></td><td align="center">❌</td><td></td><td></td><td></td><td></td><td></td><td></td></tr>
<tr><th align="left"><code>PACR_SETREG</code></th><td align="center">❌</td><td></td><td align="center">❌</td><td></td><td></td><td></td><td></td><td></td><td></td></tr>
<tr><th align="left"><code>RDCFG</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td></tr>
<tr><th align="left"><code>REG2FLOP</code></th><td align="center">❌</td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td><td></td></tr>
<tr><th align="left"><code>REPLAY</code></th><td align="center" colspan="9">N/A: Processed by Replay Expander, so never reaches the Wait Gate</td></tr>
<tr><th align="left"><code>RESOURCEDECL</code> (Blackhole)</th><td align="center" colspan="9">N/A: Processed by Auto TTSync, so never reaches the Wait Gate</td></tr>
<tr><th align="left"><code>RMWCIB</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td></tr>
<tr><th align="left"><code>RSTDMA</code></th><td align="center">❌</td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td></tr>
<tr><th align="left"><code>SEMGET</code></th><td></td><td align="center">❌</td><td></td><td></td><td></td><td></td><td></td><td></td><td></td></tr>
<tr><th align="left"><code>SEMINIT</code></th><td></td><td align="center">❌</td><td></td><td></td><td></td><td></td><td></td><td></td><td></td></tr>
<tr><th align="left"><code>SEMPOST</code></th><td></td><td align="center">❌</td><td></td><td></td><td></td><td></td><td></td><td></td><td></td></tr>
<tr><th align="left"><code>SEMWAIT</code> on Wormhole</th><td></td><td align="center">❌</td><td></td><td></td><td></td><td></td><td></td><td></td><td></td></tr>
<tr><th align="left"><code>SEMWAIT</code> on Blackhole</th><td align="center">❌</td><td align="center">❌</td><td align="center">❌</td><td align="center">❌</td><td align="center">❌</td><td align="center">❌</td><td align="center">❌</td><td align="center">❌</td><td align="center">❌</td></tr>
<tr><th align="left"><code>SETADC</code></th><td align="center">❌</td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td></tr>
<tr><th align="left"><code>SETADCXX</code></th><td align="center">❌</td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td></tr>
<tr><th align="left"><code>SETADCXY</code></th><td align="center">❌</td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td></tr>
<tr><th align="left"><code>SETADCZW</code></th><td align="center">❌</td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td></tr>
<tr><th align="left"><code>SETC16</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td></tr>
<tr><th align="left"><code>SETDMAREG</code></th><td align="center">❌</td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td><td></td></tr>
<tr><th align="left"><code>SETDVALID</code></th><td align="center">❌</td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td></tr>
<tr><th align="left"><code>SETRWC</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td></tr>
<tr><th align="left"><code>SFPABS</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPADD</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPADDI</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPAND</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPARECIP</code> (Blackhole)</th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPCAST</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPCOMPC</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPCONFIG</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPDIVP2</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPENCC</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPEXEXP</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPEXMAN</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPGT</code> (Blackhole)</th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPIADD</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPLE</code> (Blackhole)</th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPLOAD</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPLOADI</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPLOADMACRO</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPLUT</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPLUTFP32</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPLZ</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPMAD</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPMOV</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPMUL</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPMUL24</code> (Blackhole)</th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPMULI</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPNOP</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPNOT</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPOR</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPPOPC</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPPUSHC</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPSETCC</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPSETEXP</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPSETMAN</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPSETSGN</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPSHFT</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPSHFT2</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPSTOCHRND</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPSTORE</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPSWAP</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPTRANSP</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SFPXOR</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td></tr>
<tr><th align="left"><code>SHIFTDMAREG</code></th><td align="center">❌</td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td><td></td></tr>
<tr><th align="left"><code>SHIFTXA</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td></tr>
<tr><th align="left"><code>SHIFTXB</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td></tr>
<tr><th align="left"><code>STALLWAIT</code></th><td align="center">❌</td><td align="center">❌</td><td align="center">❌</td><td align="center">❌</td><td align="center">❌</td><td align="center">❌</td><td align="center">❌</td><td align="center">❌</td><td align="center">❌</td></tr>
<tr><th align="left"><code>STOREIND</code></th><td align="center">❌</td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td><td></td></tr>
<tr><th align="left"><code>STOREREG</code></th><td align="center">❌</td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td><td></td></tr>
<tr><th align="left"><code>STREAMWAIT</code> (Blackhole)</th><td align="center">❌</td><td align="center">❌</td><td align="center">❌</td><td align="center">❌</td><td align="center">❌</td><td align="center">❌</td><td align="center">❌</td><td align="center">❌</td><td align="center">❌</td></tr>
<tr><th align="left"><code>STREAMWRCFG</code> (Blackhole)</th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td></tr>
<tr><th align="left"><code>SUBDMAREG</code></th><td align="center">❌</td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td><td></td></tr>
<tr><th align="left"><code>TRNSPSRCB</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td></tr>
<tr><th align="left"><code>UNPACR</code></th><td align="center">❌</td><td></td><td></td><td align="center">❌</td><td></td><td></td><td></td><td></td><td></td></tr>
<tr><th align="left"><code>UNPACR_NOP</code></th><td align="center">❌</td><td></td><td></td><td align="center">❌</td><td></td><td></td><td></td><td></td><td></td></tr>
<tr><th align="left"><code>WRCFG</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td></tr>
<tr><th align="left"><code>XMOV</code></th><td align="center">❌</td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td><td></td><td></td></tr>
<tr><th align="left"><code>ZEROACC</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td></tr>
<tr><th align="left"><code>ZEROSRC</code></th><td></td><td></td><td></td><td></td><td></td><td></td><td align="center">❌</td><td></td><td></td></tr></table>

On Quasar, the exact set of instructions blocked from starting by each bit is:

|Block bits|Instructions|
|---|---|
|B0|`INC_DST_TILE_FACE_ROW_IDX`, `INC_SRC_TILE_FACE_ROW_IDX`, `SETDVALID`, `SET_DST_TILE_FACE_ROW_IDX`, `SET_SRC_TILE_FACE_ROW_IDX`|
|B0, B2|`PACR0_FACE`, `PACR0_FACE_INC`, `PACR0_ROW`, `PACR0_ROW_INC`, `PACR0_TILE`, `PACR0_TILE_INC`, `PACR1_FACE`, `PACR1_FACE_INC`, `PACR1_ROW`, `PACR1_ROW_INC`, `PACR1_TILE`, `PACR1_TILE_INC`, `PACR_STRIDE`, `PACR_UNTILIZE`, `RV_PACR`|
|B0, B3|`RV_UNPACR`, `UNPACR0_FACE`, `UNPACR0_FACE_INC`, `UNPACR0_ROW`, `UNPACR0_ROW_INC`, `UNPACR0_STRIDE`, `UNPACR0_TILE`, `UNPACR0_TILE_INC`, `UNPACR1_FACE`, `UNPACR1_FACE_INC`, `UNPACR1_ROW`, `UNPACR1_ROW_INC`, `UNPACR1_STRIDE`, `UNPACR1_TILE`, `UNPACR1_TILE_INC`, `UNPACR2_FACE`, `UNPACR2_FACE_INC`, `UNPACR2_ROW`, `UNPACR2_ROW_INC`, `UNPACR2_STRIDE`, `UNPACR2_TILE`, `UNPACR2_TILE_INC`, `UNPACR_DEST_FACE`, `UNPACR_DEST_FACE_INC`, `UNPACR_DEST_ROW`, `UNPACR_DEST_ROW_INC`, `UNPACR_DEST_STRIDE`, `UNPACR_DEST_TILE`, `UNPACR_DEST_TILE_INC`, `UNPACR_NOP`, `UNPACR_TILE_MISC`, `UNPACR_TILIZE`|
|B0, B5|`ADDGPR`, `ATCAS`, `ATINCGET`, `ATINCGETPTR`, `ATSWAP`, `BITWOPGPR`, `CMPGPR`, `DMANOP`, `LOADIND`, `LOADREG`, `MULGPR`, `SETGPR`, `SHIFTGPR`, `STOREIND`, `STOREREG`, `SUBGPR`|
|B1|`ATGETM`, `ATRELM`, `SEMGET`, `SEMINIT`, `SEMPOST`, `SEMWAIT`, `STALLWAIT`, `WAIT_FREE`, `WAIT_TILES`|
|B6|`CLEARDVALID`, `ELWADD`, `ELWADDDI`, `ELWMUL`, `ELWMULDI`, `ELWSUB`, `ELWSUBDI`, `GAPOOL`, `GMPOOL`, `INCRWC`, `MOVA2D`, `MOVB2A`, `MOVB2D`, `MOVD2A`, `MOVD2B`, `MOVDBGA2D`, `MOVDBGB2D`, `MVMUL`, `MVMULDI`, `SETRWC`, `SHIFTXB`, `ZEROACC`, `ZEROSRC`|
|B7|`CFGSHIFTMASK`, `CFGSHIFTMASK_BUT_ALIAS_BIT_8_OF_CFG_REG_ADDR_WITH_LSB_OF_OPCODE`, `COMMIT_SHADOW`, `RDCFG`, `RMWCIB0`, `RMWCIB0_BUT_ALIAS_BIT_8_OF_CFG_REG_ADDR_WITH_LSB_OF_OPCODE`, `RMWCIB1`, `RMWCIB1_BUT_ALIAS_BIT_8_OF_CFG_REG_ADDR_WITH_LSB_OF_OPCODE`, `RMWCIB2`, `RMWCIB2_BUT_ALIAS_BIT_8_OF_CFG_REG_ADDR_WITH_LSB_OF_OPCODE`, `RMWCIB3`, `RMWCIB3_BUT_ALIAS_BIT_8_OF_CFG_REG_ADDR_WITH_LSB_OF_OPCODE`, `RV_WRCFG`, `WRCFG`|
|B8|`SFPABS`, `SFPADD`, `SFPADDI`, `SFPAND`, `SFPCAST`, `SFPCOMPC`, `SFPCONFIG`, `SFPDIVP2`, `SFPENCC`, `SFPEXEXP`, `SFPEXMAN`, `SFPGT`, `SFPIADD`, `SFPLE`, `SFPLOAD`, `SFPLOADI`, `SFPLOADMACRO`, `SFPLUT`, `SFPLUTFP32`, `SFPLZ`, `SFPMAD`, `SFPMOV`, `SFPMUL`, `SFPMUL24`, `SFPMULI`, `SFPNONLINEAR`, `SFPNOP`, `SFPNOT`, `SFPOR`, `SFPPOPC`, `SFPPUSHC`, `SFPSETCC`, `SFPSETEXP`, `SFPSETMAN`, `SFPSETSGN`, `SFPSHFT`, `SFPSHFT2`, `SFPSTORE`, `SFPSWAP`, `SFPTRANSP`, `SFPXOR`, `SFP_STOCH_RND`|
|Only all nine bits together|`HALT`, `NOP`|
|None, not even all nine bits together|`MOP_CFG`, `POP_TILES`, `PUSH_TILES`|

On Quasar, also:
* B4 blocks nothing, as Quasar has no mover.
* `MOP` and `REPLAY` are processed by the MOP Expander and the Replay Expander, so never reach the Wait Gate. Neither does a [`RESOURCEDECL`](RESOURCEDECL.md) that RISCV pushes: its Tensix-TRISC sync unit takes it, so no wait holds it back. A `RESOURCEDECL` from the MOP Expander or the replay buffer stops the thread instead (`UndefinedBehavior`).
* `PUSH_TILES` and `POP_TILES` leave the thread for their own queues without passing the Wait Gate, so they pass any latched wait: only an earlier instruction of the same thread that is still held keeps them back.
* An `UNPACR_NOP` with bits 9 and 8 both set, and an `UNPACR_TILE_MISC` with bits 23 through 21 all set, reach no unpacker: only B0 holds them.
* `RV_PACR` and `RV_UNPACR` pass the Wait Gate on B0 alone, and then wait at instruction issue while B2 (`RV_PACR`) or B3 (`RV_UNPACR`) is latched.
* Unless `CHICKEN_BITS.disable_forced_cfg_thcon_parallelization` is set, B7 holds nothing while any thread's Scalar Unit (ThCon) is busy, and B5 holds nothing while a Configuration Unit instruction is in progress. So a block mask with B7 does not keep a Configuration Unit instruction behind the wait's conditions while any thread runs a Scalar Unit instruction; a block mask of `0x1FF` is not affected.

As the blocking happens at the Wait Gate, and instructions pass through the Wait Gate in order, once the first blocked instruction reaches the Wait Gate, no instructions of any kind can pass through the Wait Gate until the `STALLWAIT`'s conditions are met.

If multiple block bits are set in the block mask, then an instruction will be blocked if it is blocked by _any_ of the selected block bits. In particular, if all block bits are set, then all instructions will be blocked from passing through the Wait Gate: the `STALLWAIT` will be the last instruction executed by the thread until the selected conditions are met.

## Condition mask

The condition mask's bits are numbered differently on each chip.

### Wormhole

The condition mask consists of 15 bits, named C0 (least significant bit) through C14 (most significant bit). The meaning of each bit is:

||Keep on waiting and blocking if...|
|---|---|
|**C0**|The Scalar Unit (ThCon) is still executing an instruction from the current thread, or has any memory requests still outstanding for the current thread.|
|**C1**|The current thread has an instruction in any stage of Unpacker 0's pipeline.|
|**C2**|The current thread has an instruction in any stage of Unpacker 1's pipeline.|
|**C3**|The current thread has an instruction in any stage of Packer 0's pipeline.|
|**C4**|The current thread has an instruction in any stage of Packer 1's pipeline.|
|**C5**|The current thread has an instruction in any stage of Packer 2's pipeline.|
|**C6**|The current thread has an instruction in any stage of Packer 3's pipeline.|
|**C7**|The current thread has an instruction in any stage of the Matrix Unit (FPU) pipeline. If the Matrix Unit (FPU) is being concurrently used by multiple threads, this _might_ wait longer than strictly necessary.|
|**C8**|`SrcA[Unpackers[0].SrcBank].AllowedClient != SrcClient::Unpackers`|
|**C9**|`SrcB[Unpackers[1].SrcBank].AllowedClient != SrcClient::Unpackers`|
|**C10**|`SrcA[MatrixUnit.SrcABank].AllowedClient != SrcClient::MatrixUnit`|
|**C11**|`SrcB[MatrixUnit.SrcBBank].AllowedClient != SrcClient::MatrixUnit`|
|**C12**|The mover has any memory requests still outstanding (from any thread or from TDMA-RISC).|
|**C13**|The RISCV T core associated with the current Tensix thread has a memory read-request or write-request against Tensix GPRs or Tensix configuration or TDMA-RISC that has been emitted from the RISCV core but not yet processed.|
|**C14**|The current thread has an instruction in any stage of the Vector Unit (SFPU) pipeline. If the Vector Unit (SFPU) is being concurrently used by multiple threads, this _might_ wait longer than strictly necessary.|

If multiple condition bits are set in the condition mask, then the `STALLWAIT` instruction will remain latched if _any_ of the selected conditions indicate "keep on waiting" - the instruction will only be forgotten once _all_ of the conditions are simultaneously met.

||Notes|
|---|---|
|**C0**|Can be used after `LOADIND` or `LOADREG` or `ATINCGET` to ensure that the memory request has completed and that the destination GPR contains the result.|
|**C1, C2**|The block mask should include bit B3 (or B0) to prevent new instructions from this thread flowing into the unpackers. Once the condition is met, the L1 reads of this thread's earlier `UNPACR`s on those unpackers have all been performed, including those of an `UNPACR` that was still waiting for its `SrcA` or `SrcB` bank, so a later write to those bytes cannot change what they unpack: a `PACR` the `STALLWAIT` held, or another agent's write once it sees a write made by an instruction the `STALLWAIT` held (e.g. a `STOREREG` to a stream register). Before then, an `UNPACR` can read its L1 input at any time between being issued and finishing, and the unpacker reads ahead while it waits for a bank, so bytes overwritten in that window can reach `SrcA` or `SrcB` (or `Dst`, for an unpack to `Dst`) as a mix of old and new values.|
|**C3, C4, C5, C6**|The block mask should include bit B2 (or B0) to prevent new instructions from this thread flowing into the packers. C5 and C6 can be met while the last one or two 16-byte L1 writes of Packer 2's or Packer 3's output are still on their way to L1, where other L1 traffic on the tile can hold them up, so a reader that gets there soon after can see the old bytes: an `UNPACR` held by a `STALLWAIT` on C3 through C6, or a RISCV load issued once it sees a GPR written by an instruction that `STALLWAIT` held. For a BFP output format the last write includes the exponent section's bytes, so a stale exponent puts a whole group of 16 datums wrong. No number of `NOP`s between the `STALLWAIT` and the reader is known to be enough, and a BFP output needs more than FP32. Writing a stream register with `STOREREG` behind the `STALLWAIT`, and starting the reader once another core sees it change, is not enough either: for a BFP output, the last row of Packer 3's output can still be read with its old exponent.|
|**C7**|The block mask should include bit B6 to prevent new instructions from this thread flowing into the Matrix Unit (FPU).|
|**C8, C9**|The condition does not see the bank hand-over of an `UNPACR` with `FlipSrc` from the current thread until that `UNPACR` leaves the unpacker's pipeline: a `STALLWAIT` right after it can find the condition met on `Unpackers[i].SrcBank` as it was before the hand-over. Selecting C1 (or C2) as well makes the `STALLWAIT` wait for the hand-over.|
|**C8, C9**|Rarely needed, as unpack instructions automatically wait for this condition.|
|**C10, C11**|Rarely needed, as Matrix Unit (FPU) instructions which read from `SrcA` or `SrcB` automatically wait for this condition.|
|**C12**|The block mask should include bit B4 (or B0) to prevent new `XMOV` instructions from this thread flowing into the mover. This won't prevent other threads (or TDMA-RISC) from issuing new instructions to the mover though, and those new instructions will cause this thread to continue to wait. When the mover is writing to L1, C12 can be met while its last 16-byte write is still on its way to L1, where other L1 traffic on the tile can hold it up, so a reader that gets there at once can see the old bytes (writes to Tensix Backend Configuration or RISCV NC Instruction RAM have landed by then). The mover-busy bit of TDMA-RISC's status register is the same signal.|
|**C13**|If a RISCV T core issues an `sw` against Tensix GPRs or Tensix Backend Configuration or TDMA-RISC, and then issues an `sw` for a `STALLWAIT` instruction with C13 set, any Tensix instructions blocked by that `STALLWAIT` are guaranteed to execute _after_ the original `sw` has been processed.|
|**C14**|The block mask should include bit B8 to prevent new instructions from this thread flowing into the Vector Unit (SFPU).|

### Blackhole

The condition mask consists of 13 bits, named C0 (least significant bit) through C12 (most significant bit). The meaning of each bit is:

||Keep on waiting and blocking if...|
|---|---|
|**C0**|The Scalar Unit (ThCon) is still executing an instruction from the current thread, or has any memory requests still outstanding for the current thread.|
|**C1**|The current thread has an instruction in any stage of Unpacker 0's pipeline.|
|**C2**|The current thread has an instruction in any stage of Unpacker 1's pipeline.|
|**C3**|The current thread has an instruction in any stage of the Packer pipeline.|
|**C4**|The current thread has an instruction in any stage of the Matrix Unit (FPU) pipeline. If the Matrix Unit (FPU) is being concurrently used by multiple threads, this _might_ wait longer than strictly necessary.|
|**C5**|`SrcA[Unpackers[0].SrcBank].AllowedClient != SrcClient::Unpackers`|
|**C6**|`SrcB[Unpackers[1].SrcBank].AllowedClient != SrcClient::Unpackers`|
|**C7**|`SrcA[MatrixUnit.SrcABank].AllowedClient != SrcClient::MatrixUnit`|
|**C8**|`SrcB[MatrixUnit.SrcBBank].AllowedClient != SrcClient::MatrixUnit`|
|**C9**|The mover has any memory requests still outstanding (from any thread or from TDMA-RISC).|
|**C10**|The RISCV T core associated with the current Tensix thread has a memory read-request or write-request against Tensix GPRs or Tensix configuration or TDMA-RISC that has been emitted from the RISCV core but not yet processed.|
|**C11**|The current thread has an instruction in any stage of the Vector Unit (SFPU) pipeline. If the Vector Unit (SFPU) is being concurrently used by multiple threads, this _might_ wait longer than strictly necessary.|
|**C12**|Any thread has an instruction in any stage of the Configuration Unit pipeline.|

If multiple condition bits are set in the condition mask, then the `STALLWAIT` instruction will remain latched if _any_ of the selected conditions indicate "keep on waiting" - the instruction will only be forgotten once _all_ of the conditions are simultaneously met.

Condition C6 is `NonContractualBehavior` and condition C9 is `UnsupportedFunctionality`; they have no known usage.

||Notes|
|---|---|
|**C0**|Can be used after `LOADIND` or `LOADREG` or `ATINCGET` to ensure that the memory request has completed and that the destination GPR contains the result. On Blackhole, also needed between a Scalar Unit instruction and a subsequent instruction at another unit which consumes its result; see [Scalar Unit (ThCon)](ScalarUnit.md).|
|**C1, C2**|The block mask should include bit B3 (or B0) to prevent new instructions from this thread flowing into the unpackers. Once the condition is met, the L1 reads of this thread's earlier `UNPACR`s on those unpackers have all been performed, including those of an `UNPACR` that was still waiting for its `SrcA` or `SrcB` bank, so a later write to those bytes cannot change what they unpack: a `PACR` the `STALLWAIT` held, or another agent's write once it sees a write made by an instruction the `STALLWAIT` held (e.g. a `STOREREG` to a stream register). Before then, an `UNPACR` can read its L1 input at any time between being issued and finishing, and the unpacker reads ahead while it waits for a bank, so bytes overwritten in that window can reach `SrcA` or `SrcB` (or `Dst`, for an unpack to `Dst`) as a mix of old and new values.|
|**C3**|The block mask should include bit B2 (or B0) to prevent new instructions from this thread flowing into the packers. Once the condition is met, the L1 writes of this thread's earlier `PACR`s have landed, accumulations under `Pack_L1_Acc` included: an `UNPACR` held by the same `STALLWAIT` (bit B3 or B0) reads the packed data, and so does a RISCV core or the NoC reading those bytes after it sees a write made by an instruction the `STALLWAIT` held (e.g. a `STOREREG` to a stream register). Without the wait, an `UNPACR` issued right after a `PACR` can read L1 before the `PACR` has written it.|
|**C4**|The block mask should include bit B6 to prevent new instructions from this thread flowing into the Matrix Unit (FPU).|
|**C5, C6**|Rarely needed, as unpack instructions automatically wait for this condition. The condition does not see the bank hand-over of an `UNPACR` with `FlipSrc` from the current thread until that `UNPACR` leaves the unpacker's pipeline: a `STALLWAIT` right after it can find the condition met on `Unpackers[i].SrcBank` as it was before the hand-over. Selecting C1 (or C2) as well makes the `STALLWAIT` wait for the hand-over.|
|**C7, C8**|Rarely needed, as Matrix Unit (FPU) instructions which read from `SrcA` or `SrcB` automatically wait for this condition.|
|**C9**|The block mask should include bit B4 (or B0) to prevent new `XMOV` instructions from this thread flowing into the mover. This won't prevent other threads (or TDMA-RISC) from issuing new instructions to the mover though, and those new instructions will cause this thread to continue to wait.|
|**C10**|If a RISCV T core issues an `sw` against Tensix GPRs or Tensix Backend Configuration or TDMA-RISC, and then issues an `sw` for a `STALLWAIT` instruction with C10 set, any Tensix instructions blocked by that `STALLWAIT` are guaranteed to execute _after_ the original `sw` has been processed. Rarely needed, as Auto TTSync should handle all such cases.|
|**C11**|The block mask should include bit B8 to prevent new instructions from this thread flowing into the Vector Unit (SFPU).|
|**C12**|The block mask should include bit B7 to prevent new instructions from this thread flowing into the Configuration Unit. This won't prevent other threads from issuing new Configuration Unit instructions though, and those new instructions will cause this thread to continue to wait.|

### Quasar

On Quasar, the latched condition mask has 21 bits, C0 through C20, shared by every wait instruction ([`SEMWAIT`](SEMWAIT.md) latches C7 and C8, [`WAIT_TILES`](WAIT_TILES.md) and [`WAIT_FREE`](WAIT_FREE.md) C20). `STALLWAIT` sets the bits its three condition indices select (index 0 selects nothing; if none selects anything, C0 through C5):

|Condition|Index|Keep on waiting and blocking if...|
|---|---|---|
|**C0**|1|The Scalar Unit (ThCon) still has work from the current thread.|
|**C1**|2|The current thread has an instruction in any stage of Unpacker 0's pipeline.|
|**C2**|4|The current thread has an instruction in any stage of Unpacker 1's pipeline.|
|**C3**|6|The current thread has an instruction in any stage of Unpacker 2's pipeline.|
|**C4**|8|The current thread has an instruction in any stage of Packer 0's pipeline.|
|**C5**|10|The current thread has an instruction in any stage of Packer 1's pipeline.|
|**C6**|12|The current thread has a Matrix Unit (FPU) instruction, or a `CLEARDVALID`, `INCRWC`, `SETRWC`, `ZEROACC` or `ZEROSRC`, in flight.|
|**C7**|-|Any semaphore `SemaphoreMask` selects has `Value == 0` ([`SEMWAIT`](SEMWAIT.md) only).|
|**C8**|-|Any semaphore `SemaphoreMask` selects has `Value >= Max` ([`SEMWAIT`](SEMWAIT.md) only).|
|**C9**|13|`SrcA[Unpackers[0].SrcBank].AllowedClient != SrcClient::Unpackers`|
|**C10**|14|`SrcB[Unpackers[1].SrcBank].AllowedClient != SrcClient::Unpackers`|
|**C11**|15|The `SrcS` bank Unpacker 2 writes next still holds data not yet handed on (its data-valid bit is set).|
|**C12**|16|The `SrcS` bank Packer 1 reads next has not yet been handed to it.|
|**C13**|17|`SrcA[MatrixUnit.SrcABank].AllowedClient != SrcClient::MatrixUnit`|
|**C14**|18|`SrcB[MatrixUnit.SrcBBank].AllowedClient != SrcClient::MatrixUnit`|
|**C15**|19|The `SrcS` bank the Vector Unit (SFPU) reads next holds no data yet (its data-valid bit is clear).|
|**C16**|20|Never: Quasar has no mover.|
|**C17**|21|The RISCV T core associated with the current Tensix thread has a write-request against Tensix configuration that has been emitted from the RISCV core but not yet processed.|
|**C18**|22|The current thread has issued a Vector Unit (SFPU) instruction since the Vector Unit was last idle. So an `SFPLOADMACRO` schedule still running counts for every thread that issued a Vector Unit instruction since then.|
|**C19**|23|Any thread has an instruction in any stage of the Configuration Unit pipeline.|
|**C20**|-|`TileCountForWait(TileCounter, Opcode == WAIT_TILES) < NumTiles`, for the latched wait's `TileCounter` and `NumTiles` ([`WAIT_TILES`](WAIT_TILES.md) and [`WAIT_FREE`](WAIT_FREE.md) only; see [tile counters](SyncUnit.md#tile-counters)).|

Indices 3, 5, 7, 9, 11 and 24 through 31 are reserved: each selects nothing, as 0 does, and is `NonContractualBehavior`. C0 through C6, C17 and C18 are per thread; C9 through C15 and C19 are shared by all threads.

||Notes|
|---|---|
|**C1 to C5**|The block mask should include bit B3 (or B0) for the unpackers, B2 (or B0) for the packers, to prevent new instructions from this thread flowing into them.|
|**C6**|The block mask should include bit B6 to prevent new instructions from this thread flowing into the Matrix Unit (FPU).|
|**C18**|The block mask should include bit B8 to prevent new instructions from this thread flowing into the Vector Unit (SFPU).|
|**C19**|The block mask should include bit B7 to prevent new instructions from this thread flowing into the Configuration Unit. This won't prevent other threads from issuing new Configuration Unit instructions though, and those new instructions will cause this thread to continue to wait.|
