# `COMMIT_SHADOW` (Copy shadow configuration words to `Config`)

**Summary:** On Quasar, copies the [shadow copy](BackendConfiguration.md#riscv-access-on-quasar) of the 128-bit configuration registers that `ForceCommit` names into `Config[0]`. Bit `r` of `ForceCommit` names words `4 * r` through `4 * r + 3`, so the 20 bits cover words 0 through 79, the words that have a shadow copy.

This instruction is `NonContractualBehavior`; it has no known usage.

Wormhole and Blackhole do not have this instruction.

**Backend execution unit:** [Configuration Unit](ConfigurationUnit.md)

## Syntax

```c
TT_COMMIT_SHADOW(/* u20 */ ForceCommit)
```

## Encoding

![](../../Diagrams/Out/Bits32_COMMIT_SHADOW.svg)

Bits 23 through 20 are reserved: setting any of them is `NonContractualBehavior`, and current hardware ignores them.

## Functional model

```c
NonContractualBehavior(); // No known usage
for (unsigned r = 0; r < 20; ++r) {
  if ((ForceCommit >> r) & 1) {
    for (unsigned j = 4 * r; j < 4 * r + 4; ++j) {
      Config[0][j] = ShadowConfig[j];
    }
  }
}
```

The shadow copy holds what RISCV stores sent to it, and otherwise its value from reset, 0; a store through the live window, or through the low window when it isn't held back as [backend configuration](BackendConfiguration.md#riscv-access-on-quasar) describes, does not reach it. So unless a RISCV store went to the shadow copy, `COMMIT_SHADOW` sets every word of the named registers to 0, whatever any thread or instruction had written there.
