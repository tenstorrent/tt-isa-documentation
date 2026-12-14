# `RMWCIB` (Write up to 8 bits to thread-agnostic backend configuration)

**Summary:** Write up to 8 bits to thread-agnostic backend configuration. The current thread's `CFG_STATE_ID_StateID` determines which configuration bank is written to. This instruction cannot be used to write to `ThreadConfig` (see [`SETC16`](../../WormholeB0/TensixTile/TensixCoprocessor/SETC16.md) for that).

**Backend execution unit:** [Configuration Unit](../../WormholeB0/TensixTile/TensixCoprocessor/ConfigurationUnit.md)

This document also describes Quasar. On Quasar, there is a single configuration state, so `RMWCIB` always writes `Config[0]`.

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
if (Index4 >= (CFG_STATE_SIZE*4)) {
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

Note that `Index4` values line up exactly with the `Name_ADDR32` constants in `cfg_defines.h`, though be aware that the `// Registers for THREAD` section of `cfg_defines.h` is for indexing into `ThreadConfig` rather than `Config` (see [`SETC16`](../../WormholeB0/TensixTile/TensixCoprocessor/SETC16.md) for that).

## Instruction scheduling

This section describes Wormhole and Blackhole.

On Wormhole, a Matrix Unit (FPU) instruction reads `ALU_ACC_CTRL_Zero_Flag_disabled_src` when it starts executing, not when it is issued, so if it is still waiting behind earlier Matrix Unit work, an `RMWCIB` of the flag issued after it can change how it treats `SrcA` and `SrcB` datums whose exponent is zero. To change the flag without affecting instructions already issued, first use `STALLWAIT` with block B7 and conditions C7 and C14. The instruction right after the `RMWCIB` uses the new value.

On Wormhole, the `SrcA` and `SrcB` data formats (`ALU_FORMAT_SPEC_REG0_SrcA` and `ALU_FORMAT_SPEC_REG1_SrcB`, or `ALU_FORMAT_SPEC_REG_SrcA_val` when `ALU_FORMAT_SPEC_REG_SrcA_override` is set) are read the same way, so the same `STALLWAIT` is needed before an `RMWCIB` of them whenever the last Matrix Unit instruction before the `RMWCIB` might still be waiting behind earlier Matrix Unit work, even if a few other instructions (such as `NOP`s or Vector Unit instructions) come between them. Without it, that instruction can use the old formats, the new ones, or some of each, so what it writes is an `UnpredictableValue()`. Matrix Unit arithmetic instructions read `ALU_ACC_CTRL_Fp32_enabled`, `ALU_ACC_CTRL_INT8_math_enabled` and `ALU_ROUNDING_MODE_Fpu_srnd_en` the same way, with the same need for the `STALLWAIT` and the same `UnpredictableValue()` without it; so does `ZEROACC` in mode 0, where `ALU_ACC_CTRL_Fp32_enabled` and `ALU_ACC_CTRL_INT8_math_enabled` decide which row's valid bit it clears. `ALU_ACC_CTRL_Zero_Flag_disabled_dst` is read the same way, and as the next Matrix Unit instruction's reads of `Dst` rows that are not valid use the value the instruction before it read, an `RMWCIB` of it without the `STALLWAIT` makes what that next instruction reads from such rows an `UnpredictableValue()`.

On Wormhole, this also holds across threads: a semaphore does not order an `RMWCIB` after another thread's Matrix Unit instruction. If thread A issues a Matrix Unit instruction, then (possibly after a few other instructions) a `SEMPOST`, and thread B's `RMWCIB` of these fields waits at a `SEMWAIT` for that semaphore, the `RMWCIB` can still reach thread A's instruction while it waits behind earlier Matrix Unit work. Thread B needs the same `STALLWAIT` before the `RMWCIB`.

On Blackhole, Matrix Unit (FPU) instructions take `ALU_ACC_CTRL_Zero_Flag_disabled_src` from the configuration as they are issued, so changing it with `RMWCIB` needs no `STALLWAIT` before or after: Matrix Unit instructions ahead of the `RMWCIB` in the thread's instruction stream use the old value, even while they wait behind earlier Matrix Unit work or for their `SrcA` / `SrcB` bank, and the instruction right after it uses the new value.

The same holds for `ALU_FORMAT_SPEC_REG0_SrcA` (used when `DISABLE_IMPLIED_SRCA_FMT` is set) and `ALU_ACC_CTRL_Fp32_enabled`, which software changes with `RMWCIB` between `MOVD2B` / `MOVB2D` / `MOVA2D` instructions to move the high and low halves of 32-bit `Dst` datums separately: each instruction uses the values written before it in the thread's instruction stream. `ALU_ACC_CTRL_INT8_math_enabled`, `ALU_ROUNDING_MODE_Fpu_srnd_en` and `ALU_ACC_CTRL_Zero_Flag_disabled_dst` are also taken as the instruction is issued.

## Performance

This section describes Wormhole and Blackhole.

This instruction executes in a single cycle, though if the Configuration Unit is busy with other instructions, it might have to wait at the Wait Gate until the Configuration Unit can accept it.
