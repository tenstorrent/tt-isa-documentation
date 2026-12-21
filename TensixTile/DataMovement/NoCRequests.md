# NoC requests from the NIU's register sets

This document describes Quasar.

A data-movement core or a RISCV T core starts a NoC request by storing a value with bit 0 set to the `CMD_CTRL` register of one of the four register sets of the [NoC interface unit (NIU)](NIU.md#master-control-registers). The NIU then takes the set's words at offsets `0x000` to `0x05F` (`TARG_ADDR_LO` to `BYTE_ENABLE[7]`; `W[0]` to `W[23]` below) as they are at that store, and sends the request from its own copy of them. The set's registers keep the values software wrote. `CMD_CTRL`'s bit 0 reads as 1 until the request has left the NIU; software should wait for it to read as 0 before writing the set again.

This page describes unicast requests between L1 addresses of Tensix tiles. Requests to other kinds of tile or to other addresses, multicast requests (`CMD_LO`'s `cmd_brcst_bit`), NoC coordinate translation, the acknowledgements and responses, and the NIU's counters are not described here. The data-movement cores' [RoCC units](RoCC.md) issue NoC requests too, through their command buffers; those are not described here either.

## Request kinds

`CMD_LO`'s bits 0 to 4 give the kind of request:

```c
enum NoCRequestKind { NoCRead, NoCAtomic, NoCWrite, NoCInlineWrite, NoCByteEnableWrite };

NoCRequestKind NoCRequestKindOf(uint32_t CMD_LO) {
  if (CMD_LO.Bit[0] && CMD_LO.Bit[1]) {
    UnsupportedFunctionality(); // cmd_at_cpy_bit and cmd_rw_bit both set
  }
  if (CMD_LO.Bit[8] && !(8 <= ((CMD_LO >> 14) & 0xf) && ((CMD_LO >> 14) & 0xf) <= 11)) {
    UndefinedBehavior(); // Path reservation on a request VC other than 8 to 11
  }
  if (CMD_LO.Bit[10]) {
    UndefinedBehavior(); // Dynamic routing: a register set has no routing list to send
  }
  if (!CMD_LO.Bit[0] && !CMD_LO.Bit[1] && !CMD_LO.Bit[5]) {
    UnsupportedFunctionality(); // A read without cmd_resp_marked_bit
  }
  if (!CMD_LO.Bit[0] && CMD_LO.Bit[1] && !CMD_LO.Bit[3] && CMD_LO.Bit[4]) {
    UnsupportedFunctionality(); // A write with cmd_wr_inline_64_bit but not cmd_wr_inline_bit
  }
  if (CMD_LO.Bit[0]) {
    return NoCAtomic;
  } else if (!CMD_LO.Bit[1]) {
    return NoCRead;
  } else if (CMD_LO.Bit[3]) {
    return NoCInlineWrite;
  } else if (CMD_LO.Bit[2]) {
    return NoCByteEnableWrite;
  } else {
    return NoCWrite;
  }
}
```

The other bits of `CMD_LO`:

|Bit(s)|Field|Effect|
|---|---|---|
|5|`cmd_resp_marked_bit`|Set: the request is answered (a read always is). Clear: a posted write or atomic|
|6|`cmd_brcst_bit`|Multicast (not described here)|
|7|`cmd_linked_bit`|Not described here|
|8|`cmd_path_reserve`|Path reservation, for multicast; `UndefinedBehavior` on a request VC other than 8 to 11|
|9|`cmd_mem_rd_drop_ack`|Changes nothing described on this page|
|10|`cmd_dyna_routing_en`|`UndefinedBehavior`|
|11|`cmd_l1_acc_at_en`|L1 accumulation (not described here)|
|12|`cmd_flush_bit`|Changes nothing described on this page|
|13|`cmd_snoop_bit`|Changes nothing described on this page|
|19:14|`cmd_static_vc`|The request VC|
|25:20|`resp_static_vc`|The response VC|
|30:26|`cmd_port_req_mask`|Ignored: the NIU chooses its own ports|

The VCs change none of the bytes described below.

## Destination bytes

|Kind|Data comes from|Data goes to|
|---|---|---|
|`NoCRead`|`TARG_ADDR_MID:LO` in the tile at `TARG_ADDR_HI`'s coordinates|`RET_ADDR_MID:LO` in the tile at `RET_ADDR_HI`'s coordinates|
|`NoCWrite`, `NoCByteEnableWrite`|`TARG_ADDR_MID:LO` in the issuing tile|`RET_ADDR_MID:LO` in the tile at `RET_ADDR_HI`'s coordinates|
|`NoCInlineWrite`|`INLINE_DATA_HI:INLINE_DATA_LO`|`TARG_ADDR_MID:LO` in the tile at `TARG_ADDR_HI`'s coordinates|
|`NoCAtomic`|`AT_DATA`|The 16-byte L1 line holding `TARG_ADDR_MID:LO` in the tile at `TARG_ADDR_HI`'s coordinates (see [Atomics](#atomics))|

`AT_LEN` is the number of bytes. A read or write longer than 64 KiB goes as several packets 64 KiB apart, and the two addresses need no common alignment. Once the request has completed, the destination byte at L1 address `a` holds what `NoCDestinationByteOf` gives, for a request whose source and destination bytes don't overlap (what an overlapping request within one tile writes is not described here):

```c
enum NoCByteKind { NoCByteKept, NoCByteCopied, NoCByteImmediate };

struct NoCDestinationByte {
  NoCByteKind Kind; // Kept: unchanged. Copied: the source byte at L1 address Source. Immediate: Value.
  uint64_t Source;
  uint8_t Value;
};

// For every kind but NoCAtomic
NoCDestinationByte NoCDestinationByteOf(uint32_t W[24], uint64_t a) {
  NoCRequestKind Kind = NoCRequestKindOf(W[6]);
  uint64_t TargAddr = (uint64_t)W[1] << 32 | W[0];
  uint64_t RetAddr = (uint64_t)W[4] << 32 | W[3];
  uint32_t Length = W[10];
  NoCDestinationByte Kept = {.Kind = NoCByteKept, .Source = 0, .Value = 0};
  if (Kind == NoCInlineWrite) {
    if (Length == 0 || TargAddr % 16 + Length > 256) {
      UndefinedBehavior(); // An inline write of 0 bytes, or past its 256-byte flit
    }
    if (a < TargAddr || a - TargAddr >= Length) {
      return Kept;
    }
    uint64_t i = a - TargAddr;
    uint64_t Data = (uint64_t)W[15] << 32 | W[14];
    return {.Kind = NoCByteImmediate, .Source = 0, .Value = i < 8 ? (Data >> (8 * i)) & 0xff : 0};
  }
  if (Kind == NoCByteEnableWrite) {
    if (Length != 256 || TargAddr % 256 != 0 || RetAddr % 256 != 0) {
      UndefinedBehavior(); // Not 256 bytes between 256-byte-aligned addresses
    }
    // BYTE_ENABLE[0] bit 0 enables destination byte 0, BYTE_ENABLE[7] bit 31 byte 255
    uint256_t Mask = (uint256_t)W[23] << 224 | (uint256_t)W[22] << 192 | (uint256_t)W[21] << 160 |
                     (uint256_t)W[20] << 128 | (uint256_t)W[19] << 96 | (uint256_t)W[18] << 64 |
                     (uint256_t)W[17] << 32 | W[16];
    if (a < RetAddr || a - RetAddr >= 256 || !(Mask >> (a - RetAddr)).Bit[0]) {
      return Kept;
    }
    return {.Kind = NoCByteCopied, .Source = TargAddr + (a - RetAddr), .Value = 0};
  }
  // NoCRead or NoCWrite
  if (Length == 0) {
    UndefinedBehavior(); // A read or write of 0 bytes
  }
  if (a < RetAddr || a - RetAddr >= Length) {
    return Kept;
  }
  return {.Kind = NoCByteCopied, .Source = TargAddr + (a - RetAddr), .Value = 0};
}
```

## Atomics

An atomic acts on the 16-byte L1 line holding `TARG_ADDR_MID:LO`. The L1 gets `AT_LEN`'s bits 15:0 as its instruction, and as its data `AT_DATA` in the line's word 0 and zeros in words 1 to 3, so an instruction that takes its data from word 1, 2 or 3 gets zero. What each instruction does to the line is not described here.

A non-posted atomic's response writes a 32-bit result to the 4 bytes at `RET_ADDR_MID:LO & ~3` of the tile at `RET_ADDR_HI`'s coordinates. Given the line as it was before the atomic (`Line`, byte `k` of the line in bits `8 * k + 7` to `8 * k`):

```c
uint32_t NoCAtomicResult(uint32_t AT_LEN, uint128_t Line) {
  uint32_t Opcode = (AT_LEN >> 12) & 0xf;
  if (Opcode >= 0xb) {
    UndefinedBehavior(); // A non-posted one is never answered; after a posted one, the tile's next read never completes
  }
  if (Opcode == 8) {
    return UnpredictableValue(); // PARTIALW's result is not the line's
  }
  uint32_t j = AT_LEN & 3;
  if (j == 2) {
    // Hardware bug: word 2 comes out shifted left one bit, with word 1's top bit in its bit 0
    return (Line >> 63) & 0xffffffff;
  }
  return (Line >> (32 * j)) & 0xffffffff;
}
```

## The registers once sent

Once `CMD_CTRL`'s bit 0 reads as 0 again, the set's `SENT_*` registers hold the header of the last packet the NIU sent. For a read or a write of `P` packets (`P` is 1 for the other kinds):

|Register|Value|
|---|---|
|`SENT_TARG_ADDR_LO`, `SENT_RET_ADDR_LO`|`TARG_ADDR_LO` and `RET_ADDR_LO` plus `(P - 1) * 0x10000`, modulo 2<sup>32</sup> (no carry into `_MID`)|
|`SENT_TARG_ADDR_MID`, `SENT_RET_ADDR_MID`|As written|
|`SENT_TARG_ADDR_HI`, `SENT_RET_ADDR_HI`|The coordinates (bits 23:0 of `TARG_ADDR_HI` and `RET_ADDR_HI`); bits 31:24 read as zero|
|`SENT_CMD_LO`|As written, but bits 30:26: the ports the NIU chose (not described here)|
|`SENT_CMD_HI`, `SENT_BRCST_HI`|As written|
|`SENT_BRCST_LO`|As written, but bit 0: the request VC's bit of `VC_DIM_ORDER`|
|`SENT_AT_LEN`|`AT_LEN - (P - 1) * 0x10000`|
|`SENT_L1_ACC_AT_INSTRN`|`L1_ACC_AT_INSTRN`'s bits 15:0|
|`SENT_SEC_CTRL`|Bits 15:8 as written; bits 7:0 not described here|
|`SENT_AT_DATA`, `SENT_INLINE_DATA_LO`, `SENT_BYTE_ENABLE[0]`|Bits 31:0 of the request's data (below)|
|`SENT_INLINE_DATA_HI`, `SENT_BYTE_ENABLE[1]`|Bits 63:32 of the request's data|
|`SENT_BYTE_ENABLE[i]`, `i` from 2 to 7|Bits `32 * i + 31` to `32 * i` of the request's data|

The request's data is `AT_DATA` (zero-extended) for an atomic, `INLINE_DATA_HI:INLINE_DATA_LO` for an inline write, `BYTE_ENABLE[7]` to `BYTE_ENABLE[0]` for a byte-enable write, and zero otherwise.
