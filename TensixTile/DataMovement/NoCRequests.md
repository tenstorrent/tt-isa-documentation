# NoC requests from the NIU's register sets

This document describes Quasar.

A data-movement core or a RISCV T core starts a NoC request by storing a value with bit 0 set to the `CMD_CTRL` register of one of the four register sets of the [NoC interface unit (NIU)](NIU.md#master-control-registers). The NIU then takes the set's words at offsets `0x000` to `0x05F` (`TARG_ADDR_LO` to `BYTE_ENABLE[7]`; `W[0]` to `W[23]` below) as they are at that store, and sends the request from its own copy of them. The set's registers keep the values software wrote. `CMD_CTRL`'s bit 0 reads as 1 until the request has left the NIU; software should wait for it to read as 0 before writing the set again.

This page describes requests between L1 addresses of Tensix tiles, unicast and [multicast](#multicast). Requests to other kinds of tile or to other addresses, and NoC coordinate translation, are not described here; [Counters](#counters) gives what each request counts. The data-movement cores' [RoCC units](RoCC.md#issuing-noc-requests) issue the same NoC requests from their command buffers.

## Request kinds

`CMD_LO`'s bits 0 to 4 give the kind of request:

```c
enum NoCRequestKind : uint3_t { NoCRead, NoCAtomic, NoCWrite, NoCInlineWrite, NoCByteEnableWrite };

NoCRequestKind NoCRequestKindOf(uint32_t CMD_LO) {
  if (CMD_LO.Bit[0] && CMD_LO.Bit[1]) {
    UnsupportedFunctionality(); // cmd_at_cpy_bit and cmd_rw_bit both set
  }
  if (CMD_LO.Bit[8] && !(8 <= CMD_LO.Bits[17:14] && CMD_LO.Bits[17:14] <= 11)) {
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
|6|`cmd_brcst_bit`|[Multicast](#multicast)|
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
enum NoCByteKind : uint2_t { NoCByteKept, NoCByteCopied, NoCByteImmediate };

struct NoCDestinationByte {
  NoCByteKind Kind; // Kept: unchanged. Copied: the source byte at L1 address Source. Immediate: Value.
  uint64_t Source;
  uint8_t Value;
};

// For every kind but NoCAtomic
NoCDestinationByte NoCDestinationByteOf(uint32_t W[24], uint64_t a) {
  NoCRequestKind Kind = NoCRequestKindOf(W[6]);
  uint64_t TargAddr = uint64_t(W[1]) << 32 | W[0];
  uint64_t RetAddr = uint64_t(W[4]) << 32 | W[3];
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
    uint64_t Data = uint64_t(W[15]) << 32 | W[14];
    return {.Kind = NoCByteImmediate, .Source = 0, .Value = i < 8 ? (Data >> (8 * i)) & 0xff : 0};
  }
  if (Kind == NoCByteEnableWrite) {
    if (Length != 256 || TargAddr % 256 != 0 || RetAddr % 256 != 0) {
      UndefinedBehavior(); // Not 256 bytes between 256-byte-aligned addresses
    }
    // BYTE_ENABLE[0] bit 0 enables destination byte 0, BYTE_ENABLE[7] bit 31 byte 255
    uint256_t Mask = uint256_t(W[23]) << 224 | uint256_t(W[22]) << 192 | uint256_t(W[21]) << 160 |
                     uint256_t(W[20]) << 128 | uint256_t(W[19]) << 96 | uint256_t(W[18]) << 64 |
                     uint256_t(W[17]) << 32 | W[16];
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

An atomic acts on the 16-byte L1 line holding `TARG_ADDR_MID:LO`. The L1 gets `AT_LEN`'s bits 15:0 as its instruction, and as its data `AT_DATA` in the line's word 0 and zeros in words 1 to 3, so an instruction that takes its data from word 1, 2 or 3 gets zero. What each instruction other than [accumulation](#accumulation) does to the line is not described here.

A non-posted atomic's response writes a 32-bit result to the 4 bytes at `RET_ADDR_MID:LO & ~3` of the tile at `RET_ADDR_HI`'s coordinates. Given the line as it was before the atomic (`Line`, byte `k` of the line in bits `8 * k + 7` to `8 * k`):

```c
uint32_t NoCAtomicResult(uint32_t AT_LEN, uint128_t Line) {
  uint32_t Opcode = AT_LEN.Bits[15:12];
  if (Opcode >= 0xb) {
    UndefinedBehavior(); // A non-posted one is never answered; after a posted one, the tile's next read never completes
  }
  if (Opcode == 8) {
    return UnpredictableValue(); // PARTIALW's result is not the line's
  }
  uint32_t j = AT_LEN & 3;
  if (j == 2) {
    // Hardware bug: word 2 comes out shifted left one bit, with word 1's top bit in its bit 0
    return Line.Bits[94:63];
  }
  return Line.Bits(32 * j, 32);
}
```

### Accumulation

An atomic whose `AT_LEN` has bits 15:12 equal to 9 adds `AT_DATA` into the line, lane by lane, with the additions of a packer's [L1 accumulation](../TensixCoprocessor/Packers/Accumulation.md#quasar). `AT_LEN`'s bit 3 must be set, and its bits 2:0 (`Fmt`) give the format. The line becomes:

```c
uint128_t NoCAccumulateLine(uint32_t AT_LEN, uint32_t AT_DATA, uint128_t Line) {
  uint32_t Fmt = AT_LEN.Bits[2:0];
  if (!AT_LEN.Bit[3] || Fmt == 4 || Fmt == 5) {
    UnsupportedFunctionality();
  }
  uint128_t Data = AT_DATA; // In word 0; words 1 to 3 are zero
  uint128_t Result = 0;
  if (Fmt == 0 || Fmt == 3) {
    // 4x FP32 or 4x sign-magnitude INT32
    for (unsigned i = 0; i < 4; ++i) {
      uint32_t L1 = Line.Bits(32 * i, 32);
      uint32_t Datum = Data.Bits(32 * i, 32);
      uint32_t Sum = Fmt == 0 ? L1AccumulateFP32(L1, Datum) : QuasarL1AccumulateINT32(L1, Datum);
      Result |= uint128_t(Sum) << (32 * i);
    }
  } else if (Fmt == 1 || Fmt == 2) {
    // 8x FP16 or 8x BF16
    for (unsigned i = 0; i < 8; ++i) {
      uint16_t Sum = QuasarL1Accumulate16(Fmt == 1, Line.Bits(16 * i, 16), Data.Bits(16 * i, 16));
      Result |= uint128_t(Sum) << (16 * i);
    }
  } else {
    // 16x sign-magnitude INT8 or 16x UINT8
    for (unsigned i = 0; i < 16; ++i) {
      uint8_t L1 = Line.Bits(8 * i, 8);
      uint8_t Datum = Data.Bits(8 * i, 8);
      uint8_t Sum = Fmt == 6 ? QuasarL1AccumulateINT8(L1, Datum) : L1AccumulateUINT8(L1, Datum);
      Result |= uint128_t(Sum) << (8 * i);
    }
  }
  return Result;
}
```

`AT_DATA` goes to word 0 whichever word of the line `TARG_ADDR_MID:LO` names, and all 16 bytes of the line are written back, so every lane outside word 0 has zero added to it. That leaves normal numbers, infinities and every UINT8 lane unchanged, but changes some lanes that hold other data: in FP32, FP16 or BF16, a denormal (for example a small integer's bit pattern) or -0 becomes +0, and a NaN becomes the positive quiet NaN (`0x7fc00000`, `0x7e00` or `0x7fc0`); in sign-magnitude INT32 or INT8, -0 becomes +0. Software that accumulates FP or sign-magnitude data this way should keep words 1 to 3 of the line free of other data.

A non-posted accumulation's result is word `Fmt & 3` of the line as it was before, as `NoCAtomicResult` gives.

## Multicast

A write, byte-enable write, inline write or atomic with `CMD_LO`'s `cmd_brcst_bit` set is a multicast: it goes to every NIU in a rectangle of the NoC, less those it excludes and those that opt out. Each NIU that receives it gets what a unicast request to that NIU would deliver: the bytes of [Destination bytes](#destination-bytes) for a write (every packet of one longer than 64 KiB), or the atomic of [Atomics](#atomics) on the line in its own L1. A multicast read is `UnsupportedFunctionality`.

The rectangle is in `RET_ADDR_HI` for a write or a byte-enable write, and in `TARG_ADDR_HI` for an inline write or an atomic: end X in bits 5:0, end Y in bits 11:6, start X in bits 17:12, start Y in bits 23:18. `BRCST_LO` and `BRCST_HI` hold its exclusions, and `NODE_ID`'s bits 11:0 are the issuing NIU's own coordinates:

```c
struct NoCMulticastTarget {
  int32_t StartX;
  int32_t StartY;
  int32_t EndX;
  int32_t EndY;
  uint64_t Brcst; // BRCST_HI:BRCST_LO
  int32_t OwnX;   // The issuing NIU's coordinates
  int32_t OwnY;
};

NoCMulticastTarget NoCMulticastTargetOf(uint32_t W[24], uint32_t NODE_ID) {
  NoCRequestKind Kind = NoCRequestKindOf(W[6]);
  uint32_t Rect = Kind == NoCAtomic || Kind == NoCInlineWrite ? W[2] : W[5];
  return {.StartX = Rect.Bits[17:12], .StartY = Rect.Bits[23:18], .EndX = Rect.Bits[5:0],
          .EndY = Rect.Bits[11:6], .Brcst = uint64_t(W[9]) << 32 | W[8], .OwnX = NODE_ID.Bits[5:0],
          .OwnY = NODE_ID.Bits[11:6]};
}
```

Two kinds of exclusion leave NIUs of the rectangle out. The quadrant exclusion (`quad_excl_enable`) starts, on each axis, at the rectangle's start plus `quad_excl_coord_x` or `quad_excl_coord_y`, and covers from there to the rectangle's end (`quad_excl_dir_x` or `quad_excl_dir_y` set) or from the rectangle's start to there (clear); it leaves out the NIUs it covers on both axes. A strided exclusion, on each axis whose keep and skip counts are both non-zero, counts from the rectangle's start: `keep` coordinates are kept, the next `skip` are left out, and so on. The issuing NIU's own copy obeys both:

```c
int32_t NoCQuadStart(int32_t Start, uint32_t Coord) {
  return (Start + Coord) % 64;
}

bool NoCMulticastExcluded(NoCMulticastTarget T, int32_t X, int32_t Y) {
  uint64_t B = T.Brcst;
  int32_t QuadX = NoCQuadStart(T.StartX, B.Bits[17:12]);
  int32_t QuadY = NoCQuadStart(T.StartY, B.Bits[23:18]);
  bool InX = B.Bit[24] ? QuadX <= X && X <= T.EndX : T.StartX <= X && X <= QuadX;
  bool InY = B.Bit[25] ? QuadY <= Y && Y <= T.EndY : T.StartY <= Y && Y <= QuadY;
  bool Quad = B.Bit[11] && InX && InY;
  int32_t KeepX = B.Bits[27:26];
  int32_t SkipX = B.Bits[29:28];
  int32_t KeepY = B.Bits[31:30];
  int32_t SkipY = B.Bits[33:32];
  bool StridedX = KeepX != 0 && SkipX != 0 && (X - T.StartX) % (KeepX + SkipX) >= KeepX;
  bool StridedY = KeepY != 0 && SkipY != 0 && (Y - T.StartY) % (KeepY + SkipY) >= KeepY;
  return Quad || StridedX || StridedY;
}
```

Each NIU can also opt out of every multicast, through its own `BROADCAST_ROW_DISABLE` and `BROADCAST_COL_DISABLE` (each 64 bits, `[1]:[0]`). Despite their names, the first is indexed by the NIU's X coordinate and the second by its Y:

```c
bool NoCOptedOut(uint64_t ROW_DISABLE, uint64_t COL_DISABLE, int32_t X, int32_t Y) {
  return (ROW_DISABLE >> X).Bit[0] || (COL_DISABLE >> Y).Bit[0];
}
```

The NIU at (`X`, `Y`) receives the multicast if `NoCMulticastReceives` gives true, where `OptedOut` is `NoCOptedOut` of that NIU's own two masks. The issuing NIU receives its own copy only with `brcst_src_include` (`BRCST_LO`'s bit 1), whatever its own masks hold:

```c
bool NoCMulticastReceives(NoCMulticastTarget T, int32_t X, int32_t Y, bool OptedOut) {
  bool Inside = T.StartX <= X && X <= T.EndX && T.StartY <= Y && Y <= T.EndY && !NoCMulticastExcluded(T, X, Y);
  return X == T.OwnX && Y == T.OwnY ? Inside && T.Brcst.Bit[1] : Inside && !OptedOut;
}
```

On a NoC of `SizeX` by `SizeY` nodes, with `Receivers` the number of NIUs that receive it, a multicast must keep these rules:

```c
void NoCCheckMulticast(uint32_t CMD_LO, NoCMulticastTarget T, int32_t SizeX, int32_t SizeY, int32_t Receivers) {
  if (T.StartX >= SizeX || T.EndX >= SizeX || T.StartY >= SizeY || T.EndY >= SizeY) {
    UndefinedBehavior(); // A corner outside the NoC
  }
  if (T.StartX > T.EndX || T.StartY > T.EndY) {
    UndefinedBehavior(); // A start past the end: the NoC doesn't wrap around
  }
  if (T.Brcst.Bits[10:2] != 0) {
    UndefinedBehavior(); // BRCST_LO's bits 10:2 not zero
  }
  if (T.Brcst.Bit[11]) {
    int32_t QuadX = NoCQuadStart(T.StartX, T.Brcst.Bits[17:12]);
    int32_t QuadY = NoCQuadStart(T.StartY, T.Brcst.Bits[23:18]);
    if (!(T.StartX <= QuadX && QuadX <= T.EndX && T.StartX < T.EndX) ||
        !(T.StartY <= QuadY && QuadY <= T.EndY && T.StartY < T.EndY)) {
      UndefinedBehavior(); // A quadrant exclusion that doesn't start inside a rectangle wider than one node
    }
  }
  if (NoCRequestKindOf(CMD_LO) == NoCRead) {
    UnsupportedFunctionality(); // A multicast read
  }
  bool Alone = T.StartX == T.OwnX && T.EndX == T.OwnX && T.StartY == T.OwnY && T.EndY == T.OwnY;
  if (Alone && !(T.Brcst.Bit[1] && !CMD_LO.Bit[8])) {
    UndefinedBehavior(); // Only the issuing NIU, unless with brcst_src_include and without path reservation
  }
  if (Receivers == 0) {
    UnsupportedFunctionality(); // No NIU receives it
  }
}
```

`BRCST_HI`'s bits 31:2 change nothing described on this page.

A non-posted atomic multicast gets one response from each NIU that receives it, each writing that NIU's result (`NoCAtomicResult` of its own line) to the same 4 bytes at `RET_ADDR_MID:LO & ~3` of the tile at `RET_ADDR_HI`'s coordinates. The responses arrive in an order the NoC's timing sets, so if the results differ, which of them the 4 bytes end up holding is `UnpredictableValue`.

## The registers once sent

Once `CMD_CTRL`'s bit 0 reads as 0 again, the set's `SENT_*` registers hold the header of the last packet the NIU sent. For a read or a write of `P` packets (`P` is 1 for the other kinds):

|Register|Value|
|---|---|
|`SENT_TARG_ADDR_LO`, `SENT_RET_ADDR_LO`|`TARG_ADDR_LO` and `RET_ADDR_LO` plus `(P - 1) * 0x10000`, modulo 2<sup>32</sup> (no carry into `_MID`)|
|`SENT_TARG_ADDR_MID`, `SENT_RET_ADDR_MID`|As written|
|`SENT_TARG_ADDR_HI`, `SENT_RET_ADDR_HI`|The coordinates (bits 23:0 of `TARG_ADDR_HI` and `RET_ADDR_HI`); bits 31:24 read as zero|
|`SENT_CMD_LO`|As written, but bits 30:26: the ports the NIU chose (not described here)|
|`SENT_CMD_HI`, `SENT_BRCST_HI`|As written|
|`SENT_BRCST_LO`|As written, but bit 0: the request VC's bit of `VC_DIM_ORDER`; for a multicast, bits 10:2 are not described here|
|`SENT_AT_LEN`|`AT_LEN - (P - 1) * 0x10000`|
|`SENT_L1_ACC_AT_INSTRN`|`L1_ACC_AT_INSTRN`'s bits 15:0|
|`SENT_SEC_CTRL`|Bits 15:8 as written; bits 7:0 not described here|
|`SENT_AT_DATA`, `SENT_INLINE_DATA_LO`, `SENT_BYTE_ENABLE[0]`|Bits 31:0 of the request's data (below)|
|`SENT_INLINE_DATA_HI`, `SENT_BYTE_ENABLE[1]`|Bits 63:32 of the request's data|
|`SENT_BYTE_ENABLE[i]`, `i` from 2 to 7|Bits `32 * i + 31` to `32 * i` of the request's data|

The request's data is `AT_DATA` (zero-extended) for an atomic, `INLINE_DATA_HI:INLINE_DATA_LO` for an inline write, `BYTE_ENABLE[7]` to `BYTE_ENABLE[0]` for a byte-enable write, and zero otherwise.

## Counters

The [status words](NIU.md#register-window) at `0x0200_0200 + 4 * i`, `i` from 0 to 61, are the NIU's counters, which the hardware sets. Words 16 to 47 count modulo 256, and the others modulo 2<sup>32</sup>.

Once a request has completed (every packet sent and, if answered, every response or acknowledgement arrived), the counters of the issuing NIU and of each NIU that receives it have changed by the amounts below. A request to the issuing tile itself, or a multicast whose issuer receives its own copy, changes the issuing NIU's counters by the sum of both tables. For a read or a non-posted atomic, these are the amounts when `RET_ADDR_HI` gives the issuing NIU's coordinates; otherwise they are not described here.

In the tables, `P` is the number of packets: for a read or a write, 1 if `AT_LEN` is at most 64 KiB, else `AT_LEN` divided by 64 KiB, rounded up; 1 for the other kinds. `F` is the number of data flits: for a read or a write, the sum over its packets of `(d % 16 + n + 255) / 256`, for a packet of `n` bytes whose first destination byte is at L1 address `d`; 1 for a byte-enable write. `R` is the number of NIUs that receive the request: 1 for a unicast request. `T` is `CMD_HI`'s bits 3:0, the transaction ID. A dash is no change, and so is a counter the table doesn't list (`NIU_MST_ID_OUTGOING_WRITES_COUNT[0]` to `[15]` among them).

At the issuing NIU:

|Word|Counter|Read|Write, byte-enable write|Inline write|Atomic|
|---|---|---|---|---|---|
|0|`NIU_MST_ATOMIC_RESP_RECEIVED`|-|-|-|`R` if non-posted|
|1|`NIU_MST_WR_ACK_RECEIVED`|-|`P * R` if non-posted|`R` if non-posted|-|
|2|`NIU_MST_RD_RESP_RECEIVED`|`P`|-|-|-|
|3|`NIU_MST_RD_DATA_WORD_RECEIVED`|`F`|-|-|-|
|4|`NIU_MST_CMD_ACCEPTED`|`P`|`P`|1|1|
|5|`NIU_MST_RD_REQ_SENT`|`P`|-|-|-|
|6|`NIU_MST_NON_POSTED_ATOMIC_SENT`|-|-|-|1 if non-posted|
|7|`NIU_MST_POSTED_ATOMIC_SENT`|-|-|-|1 if posted|
|8|`NIU_MST_NON_POSTED_WR_DATA_WORD_SENT`|-|`F` if non-posted|-|-|
|9|`NIU_MST_POSTED_WR_DATA_WORD_SENT`|-|`F` if posted|-|-|
|10|`NIU_MST_NON_POSTED_WR_REQ_SENT`|-|`P` if non-posted|1 if non-posted|-|
|11|`NIU_MST_POSTED_WR_REQ_SENT`|-|`P` if posted|1 if posted|-|
|12|`NIU_MST_NON_POSTED_WR_REQ_STARTED`|-|`P` if non-posted|1 if non-posted|-|
|13|`NIU_MST_POSTED_WR_REQ_STARTED`|-|`P` if posted|1 if posted|-|
|14|`NIU_MST_RD_REQ_STARTED`|`P`|-|-|-|
|15|`NIU_MST_NON_POSTED_ATOMIC_STARTED`|-|-|-|1 if non-posted|
|16 + `T`|`NIU_MST_ID_TRANSACTION_COUNT[T]`|-|`P * (1 - R)` if non-posted|`1 - R` if non-posted|`1 - R` if non-posted|

At each NIU that receives the request (the one at `TARG_ADDR_HI`'s coordinates for a read):

|Word|Counter|Read|Write, byte-enable write|Inline write|Atomic|
|---|---|---|---|---|---|
|48|`NIU_SLV_ATOMIC_RESP_SENT`|-|-|-|1 if non-posted|
|49|`NIU_SLV_WR_ACK_SENT`|-|`P` if non-posted|1 if non-posted|-|
|50|`NIU_SLV_RD_RESP_SENT`|`P`|-|-|-|
|51|`NIU_SLV_RD_DATA_WORD_SENT`|`F`|-|-|-|
|52|`NIU_SLV_REQ_ACCEPTED`|`P`|`P`|1|1|
|53|`NIU_SLV_RD_REQ_RECEIVED`|`P`|-|-|-|
|54|`NIU_SLV_NON_POSTED_ATOMIC_RECEIVED`|-|-|-|1 if non-posted|
|55|`NIU_SLV_POSTED_ATOMIC_RECEIVED`|-|-|-|1 if posted|
|56|`NIU_SLV_NON_POSTED_WR_DATA_WORD_RECEIVED`|-|`F` if non-posted|1 if non-posted|-|
|57|`NIU_SLV_POSTED_WR_DATA_WORD_RECEIVED`|-|`F` if posted|1 if posted|-|
|58|`NIU_SLV_NON_POSTED_WR_REQ_RECEIVED`|-|`P` if non-posted|1 if non-posted|-|
|59|`NIU_SLV_POSTED_WR_REQ_RECEIVED`|-|`P` if posted|1 if posted|-|
|60|`NIU_SLV_NON_POSTED_WR_REQ_STARTED`|-|`P` if non-posted|1 if non-posted|-|
|61|`NIU_SLV_POSTED_WR_REQ_STARTED`|-|`P` if posted|1 if posted|-|

So a non-posted multicast to more than one NIU leaves `NIU_MST_ID_TRANSACTION_COUNT[T]` below where it started: software waiting for one to complete should wait for `NIU_MST_WR_ACK_RECEIVED` (or `NIU_MST_ATOMIC_RESP_RECEIVED`) to grow by the amount above, counting only the NIUs that receive it.
