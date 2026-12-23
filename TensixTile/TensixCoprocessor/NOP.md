# `NOP` (Do nothing)

**Summary:** Does nothing. On Wormhole and Blackhole, it also delays the issuing thread's next Tensix instruction by one cycle. Note that this Tensix `NOP` instruction is not the same as a RISCV `nop` instruction.

**Backend execution unit:** [Miscellaneous Unit](MiscellaneousUnit.md), on Wormhole and Blackhole. On Quasar, a `NOP` leaves its thread's instruction buffer without going to any unit.

## Syntax

```c
TTI_NOP
```

## Encoding

![](../../Diagrams/Out/Bits32_NOP.svg)

## Functional model

```c
if (TTArchitecture == Quasar && Insn.Bits[23:0] != 0) {
  UnsupportedFunctionality();
}
// Causes no effects
```

Of the waits that hold instructions at the [Wait Gate](WaitGate.md), only one whose block mask has all nine bits set holds a `NOP`.

## Performance

On Wormhole and Blackhole, this instruction executes in a single cycle.
