# `MOP_CFG` (Provide 16 bits of configuration for next `MOP`)

**Summary:** [`MOP`](MOP.md) instructions using template 0 usually want to specify a 32-bit mask, but the `MOP` instruction only has space for 16 bits of the mask (8 bits on Quasar). `MOP_CFG` is used prior to such a `MOP` to specify the high 16 bits of the mask (the high 24 bits on Quasar).

**Frontend execution unit:** [MOP Expander](MOPExpander.md)

## Syntax

```c
TT_MOP_CFG(/* u16 */ MaskHi)
```

On Quasar, the syntax is instead:

```c
TT_MOP_CFG(/* u24 */ MaskHi)
```

## Encoding

![](../../Diagrams/Out/Bits32_MOP_CFG.svg)

On Wormhole and Blackhole, bits 23 through 16 are read by nothing; setting them is `NonContractualBehavior`.

On Quasar, `MaskHi` is bits 23 through 0.

## Functional model

See [MOP Expander's functional model](MOPExpander.md#functional-model).
