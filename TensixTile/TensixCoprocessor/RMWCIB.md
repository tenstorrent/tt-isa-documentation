# `RMWCIB` (Write up to 8 bits to thread-agnostic backend configuration)

**Summary:** Write up to 8 bits to thread-agnostic backend configuration. The current thread's `CFG_STATE_ID_StateID` determines which configuration bank is written to. This instruction cannot be used to write to `ThreadConfig` (see [`SETC16`](SETC16.md) for that).

**Backend execution unit:** [Configuration Unit](ConfigurationUnit.md)

On Quasar, there is a single configuration state, so `RMWCIB` always writes `Config[0]`.

## Syntax

```c
TT_RMWCIB0(/* u8 */ Mask, /* u8 */ NewValue, /* u8 */ Index4)
TT_RMWCIB1(/* u8 */ Mask, /* u8 */ NewValue, /* u8 */ Index4)
TT_RMWCIB2(/* u8 */ Mask, /* u8 */ NewValue, /* u8 */ Index4)
TT_RMWCIB3(/* u8 */ Mask, /* u8 */ NewValue, /* u8 */ Index4)
```

Note that `/* u2 */ Index1` is specified as the digit at the end of the instruction name.

On Quasar, the syntax is instead the following, again with `Index1` the digit in the instruction name, and `Index4` either `Index4Low` (first form) or `256 + Index4Low` (second form):

```c
TT_RMWCIB0(/* u8 */ Index4Low, /* u8 */ Mask, /* u8 */ NewValue)
TT_RMWCIB0_BUT_ALIAS_BIT_8_OF_CFG_REG_ADDR_WITH_LSB_OF_OPCODE(/* u8 */ Index4Low, /* u8 */ Mask, /* u8 */ NewValue)
```

## Encoding

![](../../Diagrams/Out/Bits32_RMWCIB.svg)

On Quasar, the encoding differs: `NewValue` is bits 7 through 0, `Mask` bits 15 through 8 and `Index4Low` bits 23 through 16, and the opcode in bits 31 through 24 is `0xB2 + 2 * Index1`, plus 1 for the second form (whose opcode's lowest bit is bit 8 of `Index4`).

## Functional model

```c
if (Index4 >= (CFG_STATE_SIZE * 4)) {
  NonContractualBehavior();
  return; // Current silicon writes nothing and has no other effect (not architecturally guaranteed)
}

uint1_t StateID = 0; // Quasar has a single configuration state
if (TTArchitecture <= Blackhole) {
  StateID = ThreadConfig[CurrentThread].CFG_STATE_ID_StateID;
}
// Byte Index1 of the word
uint32_t Shift = Index1 * 8;
uint32_t Mask32 = Mask;
uint32_t NewValue32 = NewValue;
atomic {
  uint32_t OldValue = Config[StateID][Index4];
  Config[StateID][Index4] = ((NewValue32 & Mask32) << Shift) | (OldValue & ~(Mask32 << Shift));
}
```

Note that `Index4` values line up exactly with the `Name_ADDR32` constants in `cfg_defines.h`, though be aware that the `// Registers for THREAD` section of `cfg_defines.h` is for indexing into `ThreadConfig` rather than `Config` (see [`SETC16`](SETC16.md) for that).

## Instruction scheduling

On Wormhole, Matrix Unit (FPU) instructions read the fields in the Wormhole rows when they start executing, not when they are issued, so an `RMWCIB` of one of them can reach a Matrix Unit instruction issued before it that is still waiting behind earlier Matrix Unit work, even if a few other instructions (such as `NOP`s or Vector Unit instructions) come between them. On Blackhole, they take the fields in the last row from the configuration as they are issued.

| Situation | Chips | Result | Avoided by |
|---|---|---|---|
| `RMWCIB` of `ALU_ACC_CTRL_Zero_Flag_disabled_src` reaching an earlier Matrix Unit (FPU) instruction | Wormhole | It can change how that instruction treats `SrcA` and `SrcB` datums whose exponent is zero | `STALLWAIT` with block B7 and conditions C7 and C14 first; the instruction right after the `RMWCIB` uses the new value |
| `RMWCIB` of the `SrcA` or `SrcB` data format (`ALU_FORMAT_SPEC_REG0_SrcA` and `ALU_FORMAT_SPEC_REG1_SrcB`, or `ALU_FORMAT_SPEC_REG_SrcA_val` when `ALU_FORMAT_SPEC_REG_SrcA_override` is set) reaching an earlier Matrix Unit instruction | Wormhole | It can use the old formats, the new ones, or some of each: what it writes is an `UnpredictableValue()` | As above |
| `RMWCIB` of `ALU_ACC_CTRL_Fp32_enabled`, `ALU_ACC_CTRL_INT8_math_enabled` or `ALU_ROUNDING_MODE_Fpu_srnd_en` reaching an earlier Matrix Unit arithmetic instruction, or a `ZEROACC` in mode 0 (the first two decide which row's valid bit it clears) | Wormhole | What it writes is an `UnpredictableValue()` | As above |
| `RMWCIB` of `ALU_ACC_CTRL_Zero_Flag_disabled_dst` reaching an earlier Matrix Unit instruction | Wormhole | The next Matrix Unit instruction's reads of `Dst` rows that are not valid use the value the instruction before it read: what it reads from such rows is an `UnpredictableValue()` | As above |
| Thread A issues a Matrix Unit instruction, then (possibly after a few other instructions) a `SEMPOST`, and thread B's `RMWCIB` of these fields waits at a `SEMWAIT` for that semaphore | Wormhole | The semaphore does not order them: the `RMWCIB` can still reach thread A's instruction while it waits behind earlier Matrix Unit work | Thread A's `STALLWAIT` on C7 and C14 before its `SEMPOST`, holding it (block bit B1): conditions C7 and C14 only see the current thread's instructions |
| `RMWCIB` of `ALU_ACC_CTRL_Zero_Flag_disabled_src`, `ALU_FORMAT_SPEC_REG0_SrcA` (used when `DISABLE_IMPLIED_SRCA_FMT` is set), `ALU_ACC_CTRL_Fp32_enabled`, `ALU_ACC_CTRL_INT8_math_enabled`, `ALU_ROUNDING_MODE_Fpu_srnd_en` or `ALU_ACC_CTRL_Zero_Flag_disabled_dst` | Blackhole | Matrix Unit instructions ahead of it in the thread's instruction stream use the old value, even while they wait behind earlier Matrix Unit work or for their `SrcA` / `SrcB` bank, and the instruction right after it uses the new value | No `STALLWAIT` before or after |

On Wormhole, `ConfigWriteAfterMatrixUnit` is the Wormhole rows, and the same rules for [`WRCFG`](WRCFG.md#instruction-scheduling) and for a [`SETC16`](SETC16.md#instruction-scheduling) of `CFG_STATE_ID_StateID`, as a function over the Wait Gate's instruction history, in the terms of the [Configuration Unit](ConfigurationUnit.md#instruction-scheduling): `Earlier` is a Matrix Unit instruction and `Later` a write of one of these fields (`MatrixUnitConfig`), issued after it by the same thread or another. The earlier Matrix Unit work that `Earlier` can wait behind can come from any thread, so every Matrix Unit instruction counts until a [`STALLWAIT`](STALLWAIT.md) on C7 and C14 in its own thread, issued after it, holds `Later` (block bit B7) or, with `Later` on another thread, holds the [`SEMPOST`](SEMPOST.md) or [`SEMGET`](SEMGET.md) that hands over to it.

```c
ConfigRace ConfigWriteAfterMatrixUnit(const IssuedInstruction& Earlier, const IssuedInstruction& Later) {
  if (TTArchitecture == Wormhole && BlockMaskBits(Earlier.Opcode) == 0x040 && Later.MatrixUnitConfig &&
      !(WaitedFor(Earlier, 7, Later) && WaitedFor(Earlier, 14, Later))) {
    return EarlierUnpredictable;
  }
  return InOrder;
}
```

On Blackhole, `ALU_FORMAT_SPEC_REG0_SrcA` and `ALU_ACC_CTRL_Fp32_enabled` are what software changes with `RMWCIB` between `MOVD2B` / `MOVB2D` / `MOVA2D` instructions to move the high and low halves of 32-bit `Dst` datums separately: each instruction uses the values written before it in the thread's instruction stream.

## Performance

This section describes Wormhole and Blackhole.

This instruction executes in a single cycle, though if the Configuration Unit is busy with other instructions, it might have to wait at the Wait Gate until the Configuration Unit can accept it.
