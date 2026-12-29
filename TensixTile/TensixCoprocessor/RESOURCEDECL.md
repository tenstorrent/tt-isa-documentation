# `RESOURCEDECL` (Declare what an instruction class touches)

**Summary:** On Quasar, changes which resources (`Config` reads and writes, GPR reads and writes) one class of Tensix instructions counts as touching, for the instructions that the same RISCV pushes after it. This is what decides which RISCV accesses to `Config` and the GPRs wait for earlier pushed instructions, and the other way around. RISCV T<sub>i</sub> pushes it with an `sw`; it is consumed as it is pushed and never reaches the Wait Gate.

This instruction is `NonContractualBehavior`; it has no known usage.

On Blackhole, `RESOURCEDECL` belongs to [Auto TTSync](../BabyRISCV/AutoTTSync.md) instead, and is not described here.

**Backend execution unit:** None

## Syntax

```c
TT_RESOURCEDECL(/* u4 */ LingerTime, /* u10 */ Resources, /* u5 */ OpClass)
```

## Encoding

![](../../Diagrams/Out/Bits32_RESOURCEDECL.svg)

## Functional model

When RISCV T<sub>i</sub> pushes it to Tensix thread T<sub>i</sub>:

```c
NonContractualBehavior(); // No known usage
uint32_t Class = OpClass & 15;
if (Class != 15) {
  DeclaredResources[CurrentThread][Class] = Resources & 15;
}
```

Where `DeclaredResources` holds, for each Tensix thread and class, four bits: bit 0 for reading `Config`, bit 1 for writing `Config`, bit 2 for reading GPRs, and bit 3 for writing GPRs:

```c
uint8_t DeclaredResources[4][15]; // Bits 3:0
```

After reset, and until `RESOURCEDECL` changes them, they are:

|Class|Instructions|Resources after reset|
|---|---|---|
|0|Every instruction not listed below|Reads `Config`|
|1|`ATCAS`, `ATGETM`, `ATINCGET`, `ATINCGETPTR`, `ATRELM`, `ATSWAP`|Reads and writes GPRs|
|2|`CFGSHIFTMASK`, `RMWCIB0` to `RMWCIB3`, and their `_BUT_ALIAS_` forms|Reads and writes `Config`|
|3|`ADDGPR`, `BITWOPGPR`, `CMPGPR`, `MULGPR`, `SETGPR`, `SHIFTGPR`, `SUBGPR`|Reads and writes GPRs|
|4|`LOADIND`, `STOREIND`|Reads and writes GPRs|
|5|`LOADREG`|Writes GPRs|
|6|`MOP`|All four|
|7|`PACR*`, `RV_PACR`|Reads `Config`|
|8|`RDCFG`|Reads `Config`, writes GPRs|
|9|`REPLAY`|All four|
|10|`RV_WRCFG`|Writes `Config`|
|11|`COMMIT_SHADOW`|Reads and writes `Config`|
|12|`STOREREG`|Reads GPRs|
|13|`UNPACR*`, `RV_UNPACR`|Reads `Config`|
|14|`WRCFG`|Writes `Config`, reads GPRs|
|None|`NOP`|None|

Each instruction that RISCV T<sub>i</sub> pushes counts as touching the resources its class has at the moment it is pushed: a later `RESOURCEDECL` does not change an instruction already pushed. A `MOP` or `REPLAY` counts with its own class, not with those of the instructions it expands to. A RISCV T<sub>i</sub> load or store of `Config` (through either [window](BackendConfiguration.md#riscv-access-on-quasar)) or of its [GPRs](ScalarUnit.md#riscv-access-to-gprs) conflicts with a pushed instruction if one of the two writes something the other reads or writes. The RISCV access waits until every earlier pushed instruction it conflicts with, and every instruction pushed before that one, has left the thread's instruction buffer; and a pushed instruction waits to leave the instruction buffer until the earlier RISCV accesses it conflicts with have been performed. Leaving the instruction buffer comes before the instruction writes anything, so a RISCV load of a GPR that such an instruction writes returns an `UnpredictableValue` (in practice the value from before the write); to see the write, RISCV waits for the instruction to finish, for example with [`CoprocessorDoneCheck`](../BabyRISCV/TTSync.md#quasar). So declaring fewer resources for a class than its instructions touch removes this ordering for them, and declaring more makes RISCV wait for instructions that do not need it.

The descriptions of RISCV access to `Config` and the GPRs elsewhere assume the resources after reset.

RISCV T<sub>i</sub> can push a `RESOURCEDECL` through any address of its [push ranges](../BabyRISCV/PushTensixInstruction.md#quasar) whose bits 3:2 are clear, so through the push address plus 16 as well as the push address itself. An `sw` holding a `RESOURCEDECL` at an address there with bits 3:2 not both clear (the push address plus 4, 8, 12 or 20, for example) changes nothing and pushes nothing; this is `NonContractualBehavior`.

## Undefined behavior

* Pushing `RESOURCEDECL` with [`.ttinsn`](../BabyRISCV/InstructionSet.md#quasar): such a push can carry other instruction words beside it, and the declaration can then apply to only some of the instructions pushed later.
* Pushing `RESOURCEDECL` while a [`REPLAY`](REPLAY.md) is loading the instructions pushed after it.
* A `RESOURCEDECL` reaching Tensix thread T<sub>i</sub> from the MOP Expander or the replay buffer: on current hardware, the thread stops at it and runs nothing after it.
