# `MOP` (Execute pre-programmed macro-op sequence)

**Summary:** The MOP Expander removes this instruction from the instruction stream, and replaces it with a different sequence of instructions (up to 32639 on Wormhole). The sequence is based on one of two possible templates; template 0 uses a mixture of pre-programmed configuration and `Count1` and `MaskLo`, whereas template 1 uses pre-programmed configuration (on Quasar, its loop counts can also come from the instruction). On Wormhole and Blackhole, RISCV B cannot use this instruction, as the point where it pushes instructions is after the MOP Expander. On Quasar, the configuration comes from one of two banks, and `Done` either marks the last `MOP` to use its bank or selects the bank; see [MOP Expander](MOPExpander.md#configuration).

**Frontend execution unit:** [MOP Expander](MOPExpander.md)

## Syntax

```c
TT_MOP(/* u1 */ Template, /* u7 */ Count1, /* u16 */ MaskLo)
```

On Quasar, the syntax is instead:

```c
TT_MOP(/* u1 */ Template, /* u1 */ Done, /* u7 */ Count1, /* u15 */ MaskLo)
```

## Encoding

![](../../../Diagrams/Out/Bits32_MOP.svg)

On Quasar, `Done` takes bit 22 and the other fields move down, giving this encoding:

![](../../../Diagrams/Out/Bits32_MOP_Quasar.svg)

## Functional model

See [MOP Expander's functional model](MOPExpander.md#functional-model).
