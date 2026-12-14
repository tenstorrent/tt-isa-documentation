# `SETC16` (Write 16 bits to thread-specific backend configuration)

**Summary:** Write 16 bits to thread-specific backend configuration. Writes are always performed against the configuration bank specific to the thread issuing the instruction.

On Blackhole, setting `CFG_STATE_ID_StateID` to 1 (so that the thread's instructions use `Config[1]`) is `UnsupportedFunctionality`, and its use is strongly discouraged: keep every thread at state 0, programming `Config[0]` alone.

Quasar does not have this instruction.

**Backend execution unit:** [Configuration Unit](../../WormholeB0/TensixTile/TensixCoprocessor/ConfigurationUnit.md)

## Syntax

```c
TT_SETC16(/* u8 */ CfgIndex, /* u16 */ NewValue)
```

## Encoding

![](../../Diagrams/Out/Bits32_SETC16.svg)

## Functional model

```c
if (CfgIndex >= THD_STATE_SIZE) {
  if (TTArchitecture == Blackhole && CfgIndex == 128) {
    // Writes CFG_STATE_ID_StateID, but Auto TTSync does not see the change.
    UndefinedBehavior();
  }
  NonContractualBehavior();
  if (TTArchitecture == Wormhole) {
    // Current silicon behavior (not architecturally guaranteed): only the low 6 bits of CfgIndex are used. Where they
    // are below THD_STATE_SIZE, ThreadConfig[CurrentThread][CfgIndex % 64] is written as by an in-range SETC16, except
    // that writing the UNPACK_MISC_CFG_CfgContextCntReset fields this way does not reset the unpacker configuration
    // context counters (see "Special cases" in BackendConfiguration.md); otherwise nothing is written.
    if ((CfgIndex % 64) < THD_STATE_SIZE) {
      ThreadConfig[CurrentThread][CfgIndex % 64].Value = NewValue;
    }
  } else {
    // Current silicon behavior (not architecturally guaranteed): CfgIndex 129 through 128 + THD_STATE_SIZE - 1
    // write ThreadConfig[CurrentThread][CfgIndex - 128], but without the immediate effects that a write of that
    // index has (see "Special cases" in Blackhole's BackendConfiguration.md); other values write nothing.
    if (CfgIndex > 128 && CfgIndex < 128 + THD_STATE_SIZE) {
      ThreadConfig[CurrentThread][CfgIndex - 128].Value = NewValue;
    }
  }
  return;
}

if (TTArchitecture == Blackhole && CfgIndex == CFG_STATE_ID_StateID_ADDR32
    && ((NewValue & CFG_STATE_ID_StateID_MASK) >> CFG_STATE_ID_StateID_SHAMT) != 0) {
  UnsupportedFunctionality(); // Configuration state 1
  // The model below continues to describe this form
}
ThreadConfig[CurrentThread][CfgIndex].Value = NewValue;
```

Note that `CfgIndex` values line up exactly with the `Name_ADDR32` constants in `cfg_defines.h`, but only for the `// Registers for THREAD` section of `cfg_defines.h` (use [`WRCFG`](WRCFG.md) for all other sections of `cfg_defines.h`).

## Instruction scheduling

Matrix Unit (FPU) and Vector Unit (SFPU) instructions read `DEST_TARGET_REG_CFG_MATH_Offset` and `ADDR_MOD_DST_SEC[i]` as they leave the issuing thread, so a `SETC16` of these fields needs no `STALLWAIT` before or after it: instructions ahead of the `SETC16` in the thread's instruction stream use the old value, even while they are still executing, and the instruction right after it uses the new value.

On Wormhole, `CFG_STATE_ID_StateID` is different: a Matrix Unit (FPU) instruction picks its `Config` bank by the thread's `CFG_STATE_ID_StateID` when it starts executing, not when it is issued, so if the Matrix Unit instruction just before a `SETC16` of `CFG_STATE_ID_StateID` is still waiting behind earlier Matrix Unit work, it uses the configuration (data formats, `ALU_ACC_CTRL_Fp32_enabled` and so on) of the bank the `SETC16` selects. To switch banks without affecting instructions already issued, first use `STALLWAIT` with block B7 and conditions C7 and C14.

On Blackhole, when `CfgIndex == CFG_STATE_ID_StateID_ADDR32`, some scheduling restrictions apply to work around hardware bugs in [Auto TTSync](../../BlackholeA0/TensixTile/BabyRISCV/AutoTTSync.md):
1. After coming out of reset, `TT_SETC16(CFG_STATE_ID_StateID_ADDR32, x)` needs to be executed for _some_ `x`.
2. The RISCV frontend can fuse together up to four adjacent `.ttinsn` instructions. If any instruction within a fused bundle is `TT_SETC16(CFG_STATE_ID_StateID_ADDR32, x)`, software must ensure that any instructions after it in the bundle do not depend upon the value `x`.
