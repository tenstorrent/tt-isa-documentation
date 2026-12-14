# `SFPCONFIG` (Manipulate Vector Unit configuration)

**Summary:** In its simplest mode, `SFPCONFIG` moves values to `LReg[11]` through `LReg[14]`. In the next mode up, `SFPCONFIG` manipulates `LaneConfig`. In its most complex modes, it manipulates `LoadMacroConfig`, which is used by the `SFPLOADMACRO` instruction.

All of this state is described as having 32 lanes for the purpose of exposition, but `SFPCONFIG` always takes input from just the first 8 lanes, and vertically broadcasts 8 lanes up to 32 lanes.

On Quasar, `SFPCONFIG` also sets [`LutCoefficients`](VectorUnit.md#lut-coefficients), which [`SFPLUT`](SFPLUT.md) and [`SFPLUTFP32`](SFPLUTFP32.md) read.

**Backend execution unit:** [Vector Unit (SFPU)](VectorUnit.md)

This document also describes Quasar.

## Syntax

```c
TT_SFPCONFIG(/* u16 */ Imm16, /* u4 */ VD, /* u4 */ Mod1)
```

## Encoding

![](../../Diagrams/Out/Bits32_SFPCONFIG.svg)

## Cross-lane data movement pattern

When `MOD1_IMM16_IS_VALUE` is specified, the value (usually) comes from `Imm16`. In other cases, it comes from `LReg[0]`:

![](../../Diagrams/Out/CrossLane_SFPCONFIG.svg)

## Functional model

```c
if (TTArchitecture == Quasar) {
  if ((Mod1 & 6) && VD >= 9 && VD <= 14) UnsupportedFunctionality();
  if ((Mod1 & 6) && VD <= 7) {
    // Changes nothing: these cases ignore MOD1_BITWISE_OR and the like.
    NonContractualBehavior();
  }
}
for (unsigned Lane = 0; Lane < 32; ++Lane) {
  if (Mod1 & MOD1_IMM16_IS_LANE_MASK) {
    // Software should generally avoid taking this branch if also
    // setting MOD1_IMM16_IS_VALUE, as that can cause Imm16 to be
    // used for both purposes simultaneously.
    if (!Imm16.Bit[(Lane & 7) * 2]) continue;
  }
  if (UseLaneFlagsForLaneEnable[Lane & 7]) {
    if (!LaneFlags[Lane & 7]) continue;
  }

  switch (VD) {
  case 0: case 1: case 2: case 3:
    // Write to LoadMacroConfig::InstructionTemplate.
    // Not enough Imm16 bits to specify a 32-bit instruction, so these
    // cases completely ignore MOD1_IMM16_IS_VALUE. Note that executing an
    // instruction with VD set to 12+i will write the instruction bits to
    // InstructionTemplate[i], which can be more efficient than using SFPCONFIG
    // (this requires DISABLE_BACKDOOR_LOAD to be false, which is the default).
    LoadMacroConfig[Lane].InstructionTemplate[VD] = LReg[0][Lane & 7].u32;
    break;
  case 4: case 5: case 6: case 7: {
    // Write to LoadMacroConfig::Sequence.
    uint32_t Value = (Mod1 & MOD1_IMM16_IS_VALUE) ? Imm16 : LReg[0][Lane & 7].u32;
    LoadMacroConfig[Lane].Sequence[VD - 4] = Value;
    break; }
  case 8: {
    // Write or manipulate LoadMacroConfig::Misc.
    uint12_t Value = (Mod1 & MOD1_IMM16_IS_VALUE) ? Imm16 : LReg[0][Lane & 7].u32;
    switch (Mod1 & 6) {
    case 0:                LoadMacroConfig[Lane].Misc  = Value; break;
    case MOD1_BITWISE_OR:  LoadMacroConfig[Lane].Misc |= Value; break;
    case MOD1_BITWISE_AND: LoadMacroConfig[Lane].Misc &= Value; break;
    case MOD1_BITWISE_XOR: LoadMacroConfig[Lane].Misc ^= Value; break;
    }
    break; }
  case 9: case 10:
    if (TTArchitecture == Quasar) {
      // Write to LutCoefficients. Not enough Imm16 bits to specify a
      // 32-bit value, so these cases completely ignore MOD1_IMM16_IS_VALUE.
      LutCoefficients[Lane][VD - 9] = LReg[0][Lane & 7].u32;
    } else {
      // Current silicon is seen to do nothing, but this is not verified
      UnsupportedFunctionality();
    }
    break;
  case 11: case 12: case 13: case 14: {
    // Write to LReg[VD].
    uint32_t Value;
    if (Mod1 & MOD1_IMM16_IS_VALUE) {
      // Not enough Imm16 bits to specify a 32-bit float, so
      // use a "default" value rather than trying to use Imm16.
      switch (VD) {
      case 11: Value = 0xBF800000; break; // -1.0f
      case 12: Value = 0x3B000000; break; // 1.0f / 512.0f
      case 13: Value = 0xBF2CC4C7; break; // -0.67487759f
      case 14: Value = 0xBEB08FF9; break; // -0.34484843f
      }
    } else {
      Value = LReg[0][Lane & 7].u32;
    }
    LReg[VD][Lane].u32 = Value;
    break; }
  case 15: {
    // Write or manipulate LaneConfig.
    uint18_t Original = LaneConfig[Lane];
    uint18_t Value = (Mod1 & MOD1_IMM16_IS_VALUE) ? Imm16 : LReg[0][Lane & 7].u32;
    switch (Mod1 & 6) {
    case 0:                LaneConfig[Lane]  = Value; break;
    case MOD1_BITWISE_OR:  LaneConfig[Lane] |= Value; break;
    case MOD1_BITWISE_AND: LaneConfig[Lane] &= Value; break;
    case MOD1_BITWISE_XOR: LaneConfig[Lane] ^= Value; break;
    }
    if (Mod1 & MOD1_IMM16_IS_VALUE) {
      // Not enough Imm16 bits to reach the high bits of LaneConfig, so put
      // the high bits back to what they were to start with.
      LaneConfig[Lane] |= Original & ~0xffff;
    }
    break; }
  }
}
```

Supporting definitions:
```c
#define MOD1_IMM16_IS_VALUE     1
#define MOD1_BITWISE_OR         2
#define MOD1_BITWISE_AND        4
#define MOD1_BITWISE_XOR        6
#define MOD1_IMM16_IS_LANE_MASK 8
```

## `LaneConfig`

```c
uint18_t LaneConfig[32] = {0}; // Indexed by lane; LaneConfig[Lane].Field is the field of the table below
```

`SFPCONFIG` writes lanes `Lane`, `Lane + 8`, `Lane + 16` and `Lane + 24` alike, so `LaneConfig[Lane]` always equals `LaneConfig[Lane & 7]`.

|First&nbsp;bit|#&nbsp;Bits|Name|Purpose|
|--:|--:|---|---|
|0|1|`ENABLE_FP16A_INF`|Controls how [`SFPLOAD`](../../WormholeB0/TensixTile/TensixCoprocessor/SFPLOAD.md) interprets [FP16 bit patterns](../../WormholeB0/TensixTile/TensixCoprocessor/FloatBitPatterns.md#fp16) that can mean infinity|
|1|1|`DISABLE_BACKDOOR_LOAD`|If `false`, instructions with `VD ≥ 12` (other than `SFPCONFIG` and `SFPLOADMACRO`) are treated as writes (of the instruction bits) to `LoadMacroConfig.InstructionTemplate[VD - 12]`; software should set to `true` if it wants to execute [`SFPSTORE`](../../WormholeB0/TensixTile/TensixCoprocessor/SFPSTORE.md) or [`SFPSWAP`](SFPSWAP.md) with `VD ≥ 12`|
|2|1|`ENABLE_DEST_INDEX`|If `true`, causes [`SFPSWAP`](SFPSWAP.md) to perform `argmin` and `argmax` rather than `min` and `max`; while this bit is set, instructions other than `SFPLOAD`, `SFPLOADI`, `SFPSWAP`, or `SFPTRANSP` that write `LReg[4..7]` are `UnsupportedFunctionality` due to Wormhole/Blackhole HW erratum `TEN-2932` (fixed in Quasar)|
|3|1|`CAPTURE_DEFAULT_DEST_INDEX`|If both this and `ENABLE_DEST_INDEX` are `true`, causes [`SFPLOAD`](../../WormholeB0/TensixTile/TensixCoprocessor/SFPLOAD.md) to perform a 2<sup>nd</sup> `LReg` write containing the `Dst` index|
|4|1|`BLOCK_DEST_WR_FROM_SFPU`|If `true`, [`SFPSTORE`](../../WormholeB0/TensixTile/TensixCoprocessor/SFPSTORE.md) will not write to `Dst`|
|5|1|`BLOCK_SFPU_RD_FROM_DEST`|If `true`, [`SFPLOAD`](../../WormholeB0/TensixTile/TensixCoprocessor/SFPLOAD.md) will not write to `LReg`|
|6|1|`DEST_RD_COL_EXCHANGE`|If `true`, [`SFPLOAD`](../../WormholeB0/TensixTile/TensixCoprocessor/SFPLOAD.md) always loads from odd columns of `Dst`|
|7|1|`DEST_WR_COL_EXCHANGE`|If `true`, [`SFPSTORE`](../../WormholeB0/TensixTile/TensixCoprocessor/SFPSTORE.md) always stores to odd columns of `Dst`|
|8|1|`EXCHANGE_SRCB_SRCC`|If `true`, causes [`SFPSWAP`](SFPSWAP.md) to invert the comparison result (thus computing `max` and `min` rather than `min` and `max`)|
|9|2|`BLOCK_DEST_MOV`|Used to disable individual columns during [`MOVA2D`](../../WormholeB0/TensixTile/TensixCoprocessor/MOVA2D.md), [`MOVB2D`](../../WormholeB0/TensixTile/TensixCoprocessor/MOVB2D.md), [`MOVD2A`](../../WormholeB0/TensixTile/TensixCoprocessor/MOVD2A.md), and [`MOVD2B`](../../WormholeB0/TensixTile/TensixCoprocessor/MOVD2B.md) instructions|
|11|1|Reserved||
|12|4|`ROW_MASK`|Used as part of [`IsLaneEnabled`](VectorUnit.md#lane-predication-masks)|
|16|2|Reserved||

## `LoadMacroConfig`

See [`SFPLOADMACRO`](../../WormholeB0/TensixTile/TensixCoprocessor/SFPLOADMACRO.md#functional-model) for a description of `LoadMacroConfig`.

## Instruction scheduling

If `SFPCONFIG` is used to change the value of `LaneConfig.DISABLE_BACKDOOR_LOAD`, the next Vector Unit (SFPU) instruction sees an `UnpredictableValue()` of `LaneConfig.DISABLE_BACKDOOR_LOAD`: in every lane the old value, or in every lane the new value, depending on issue timing. So the next instruction with `VD ≥ 12` is either written to `LoadMacroConfig.InstructionTemplate[VD - 12]` or executed. For example, it sees the old value when both instructions come back to back from the replay buffer, and the new value when a Tensix `NOP` comes between them. If this would cause a difference in instruction behavior, software should insert an [`SFPNOP`](SFPNOP.md) instruction immediately after `SFPCONFIG`.
