# Paths to L1

This document describes Quasar.

A [data-movement core](README.md) reaches its tile's 4 MiB of [L1](../L1.md) at three ranges of addresses, each reaching L1 byte `a` at its start plus `a`:

|Address range|Path|
|---|---|
|`0x0000_0000` to `0x003F_FFFF`|Through the core's [caches](README.md#caches), then the data-movement cores' memory port|
|`0x0040_0000` to `0x007F_FFFF`|Through the memory port, without the caches|
|`0x0380_0000` to `0x03BF_FFFF`|Through the [L1 window](#l1-window), without the caches|

## L1 window

A load or store at `0x0380_0000 + a` reaches L1 byte `a`, through a port to L1 of the overlay's register crossbar rather than the memory port. Loads and stores of 8, 16, 32 and 64 bits all work, and a store writes only the bytes it stores. Hence the L1 window reaches the same bytes as the uncached addresses `0x0040_0000 + a`, but stores through it take no part in the [accessible region](#accessible-region) check.

Loads and stores of the L1 window by the RISCV T cores or the NoC are not described here.

## Accessible region

Three [cluster controller](ClusterController.md) registers check writes through the memory port against a range of L1:

|Address|Register|Bits|Reset|
|---|---|---|---|
|`0x0300_0348`|`overlay_chicken_bits`|`l1_region_en` (0): enables the check|0|
|`0x0300_034C`|`l1_accessible_region`|`end_addr` (31:16), `start_addr` (15:0): the range, in 64-byte lines|`0xFFFF_0000`|
|`0x0300_0350`|`l1_region_error`|`error_addr` (16:1, read only), `error` (0)|0|

The writes through the memory port are the data-movement cores' stores to the uncached addresses, and the caches' write-backs of lines to L1 (so a store through the cached addresses is checked when its line is written back, for instance by `FLUSH64`). Each such write of L1 byte `Addr` does this, and then writes L1 whatever the check found:

```c
void L1RegionCheck(uint32_t Addr) {
  uint16_t Line = Addr / 64;
  if (overlay_chicken_bits.l1_region_en && !l1_region_error.error) {
    if (Line < l1_accessible_region.start_addr || Line >= l1_accessible_region.end_addr) {
      l1_region_error.error_addr = Line;
      l1_region_error.error = true;
    }
  }
}
```

So `error_addr` keeps the first line outside the range, until software clears `error`. A store to `l1_region_error` writes `error` and leaves `error_addr` unchanged. While `error` is set, the data-movement cores' [platform-level interrupt controller (PLIC)](Devices.md#platform-level-interrupt-controller-plic) has its source 33 pending.

The check sees only the memory port: stores through the [L1 window](#l1-window), [iDMA](RoCC.md#idma) copies and NoC writes to L1 don't change `l1_region_error`, inside the range or not.

## Address hashing

The [cluster controller](ClusterController.md)'s `t6_l1_csr.GROUP_HASH_*` registers rearrange which bytes of L1 the data-movement cores' addresses reach, on every path above; they don't change which bytes the NoC reaches. At their reset values they rearrange nothing. While they rearrange something, a data-movement core and another client, the NoC for instance, reach different bytes at the same address. For example, after these stores:

|Register|Value|
|---|---|
|`t6_l1_csr.GROUP_HASH_FN0_MASK` (`0x0300_0204`)|`0x3F_FC00`|
|`t6_l1_csr.GROUP_HASH_FN0_MATCH` (`0x0300_0208`)|`0x28_1000`|
|`t6_l1_csr.GROUP_HASH_FN0_ADDR4` (`0x0300_020C`)|`0x1010`|
|`t6_l1_csr.GROUP_HASH_FN_CTRL` (`0x0300_0200`)|1 (`HASH_FN0_EN`)|

a data-movement core's load of L1 byte `0x28_1000 + a`, for `a` from 0 to `0x3F`, returns the byte that a NoC write stored at `0x28_1000 + (a ^ 0x10)`, while the core's code and data elsewhere in L1 are reached as before. What other values of these registers do is not described here.
