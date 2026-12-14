# `UNPACR` (Increment context counter)

**Summary:** When in `MultiContextMode`, [`UNPACR` (Move datums from L1 to `SrcA` or `SrcB` or `Dst`)](UNPACR_Regular.md) can use a counter to quickly switch between multiple distinct sets of configuration. This instruction increments said counter.

Quasar does not have `UNPACR`.

**Backend execution unit:** [Unpackers](../../WormholeB0/TensixTile/TensixCoprocessor/Unpackers/README.md)

## Syntax

```c
TT_OP_UNPACR(/* u1 */ WhichUnpacker,
             0,
             true,
             0,
             0,
             false,
             false,
             false,
             false,
             false,
             false,
             false)
```

## Encoding

![](../../Diagrams/Out/Bits32_UNPACR_IncrementContextCounter.svg)

## Functional model

```c
uint1_t StateID = ThreadConfig[CurrentThread].CFG_STATE_ID_StateID;
auto& ConfigState = Config[StateID];
auto& CurrentUnpacker = Unpackers[WhichUnpacker];

uint3_t LastContext = (1 << ConfigState.THCON_SEC[WhichUnpacker].Context_count) - 1;
if (TTArchitecture == Blackhole && ConfigState.THCON_SEC[WhichUnpacker].REG2_Context_count_non_log2_en) {
  LastContext = ConfigState.THCON_SEC[WhichUnpacker].REG2_Context_count_non_log2;
}
uint3_t Counter = CurrentUnpacker.ContextCounter[CurrentThread];
CurrentUnpacker.ContextCounter[CurrentThread] = Counter >= LastContext ? 0 : Counter + 1;
```
