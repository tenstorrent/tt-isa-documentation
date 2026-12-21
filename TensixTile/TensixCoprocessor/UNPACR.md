# `UNPACR`

**Summary:** Issue work to one unpacker. Bits 1 and 13 of the instruction select its mode:
* Bits 1 and 13 both `0`: [move datums from L1 to `SrcA` or `SrcB` or `Dst`](UNPACR_Regular.md), the primary mode, which has a page of its own.
* Bit 1 `0` and bit 13 `1`: [increment the context counter](#incrementing-the-context-counter).
* Bit 1 `1`: [flush the decompression row start cache](#flushing-the-decompression-row-start-cache).

Quasar does not have this instruction.

**Backend execution unit:** [Unpackers](Unpackers/README.md)

## Syntax

The syntax of the primary mode is on [its page](UNPACR_Regular.md#syntax); the other two modes are:

```c
// Increment the context counter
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

// Flush the decompression row start cache
TT_OP_UNPACR(/* u1 */ WhichUnpacker,
             0,
             false,
             0,
             0,
             /* bool */ MultiContextMode,
             false,
             false,
             false,
             false,
             false,
             true,
             false)
```

## Encoding

Incrementing the context counter; flushing the decompression row start cache:

![](../../Diagrams/Out/Bits32_UNPACR_IncrementContextCounter.svg)
![](../../Diagrams/Out/Bits32_UNPACR_FlushCache.svg)

## Incrementing the context counter

When in `MultiContextMode`, [`UNPACR` (Move datums from L1 to `SrcA` or `SrcB` or `Dst`)](UNPACR_Regular.md) can use a counter to quickly switch between multiple distinct sets of configuration. This mode increments that counter.

### Functional model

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

## Flushing the decompression row start cache

Flush the cache which unpacker input address generators use for determining the byte-level start/end points within compressed data. Software might need to use this between [`UNPACR` (Move datums from L1 to `SrcA` or `SrcB` or `Dst`)](UNPACR_Regular.md) instructions if performing decompression as part of unpacking, and it is rapidly reusing the memory containing compressed data.

### Functional model

The cache is not modelled, so no functional model is provided. The physical manifestation of Wormhole has four one-entry caches per unpacker. When `MultiContextMode` is `true`, all four are cleared. Otherwise, just the cache for the current thread is cleared.
