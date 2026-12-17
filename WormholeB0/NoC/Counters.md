# NIU Counters

Each NIU contains an array of counters, which software can use to monitor the status of requests that it has issued. They are presented as an array of 32-bit values, [starting at address `NIU_BASE + 0x200`](MemoryMap.md):

|Index|Name|Counter width|
|--:|---|---|
|0|`NIU_MST_ATOMIC_RESP_RECEIVED`|32 bits (will eventually wrap around)|
|1|`NIU_MST_WR_ACK_RECEIVED`|32 bits (will eventually wrap around)|
|2|`NIU_MST_RD_RESP_RECEIVED`|32 bits (will eventually wrap around)|
|3|`NIU_MST_RD_DATA_WORD_RECEIVED`|32 bits (will eventually wrap around); reading it is `UnsupportedFunctionality`|
|4|`NIU_MST_CMD_ACCEPTED`|32 bits (will eventually wrap around)|
|5|`NIU_MST_RD_REQ_SENT`|32 bits (will eventually wrap around)|
|6|`NIU_MST_NONPOSTED_ATOMIC_SENT`|32 bits (will eventually wrap around)|
|7|`NIU_MST_POSTED_ATOMIC_SENT`|32 bits (will eventually wrap around)|
|8|`NIU_MST_NONPOSTED_WR_DATA_WORD_SENT`|32 bits (will eventually wrap around)|
|9|`NIU_MST_POSTED_WR_DATA_WORD_SENT`|32 bits (will eventually wrap around)|
|10|`NIU_MST_NONPOSTED_WR_REQ_SENT`|32 bits (will eventually wrap around)|
|11|`NIU_MST_POSTED_WR_REQ_SENT`|32 bits (will eventually wrap around)|
|12|`NIU_MST_NONPOSTED_WR_REQ_STARTED`|32 bits (will eventually wrap around)|
|13|`NIU_MST_POSTED_WR_REQ_STARTED`|32 bits (will eventually wrap around)|
|14|`NIU_MST_RD_REQ_STARTED`|32 bits (will eventually wrap around)|
|15|`NIU_MST_NONPOSTED_ATOMIC_STARTED`|32 bits (will eventually wrap around)|
|16<br/>to&nbsp;31|`NIU_MST_REQS_OUTSTANDING_ID(i)`<br/>For `0 ≤ i ≤ 15`|8 bits each, wrapping modulo 256 (gets incremented as requests are issued and decremented as responses arrive, so it overflows if software has too many outstanding requests, and it can also wrap below zero, or fail to return to zero, whenever the responses arriving at this NIU don't match the increments made here: see [the reasons for clearing these counters](#clear-niu-transaction-id-counters))<br/>On Blackhole, can be used to drive [interrupts](../../BlackholeA0/NoC/Interrupts.md)|
|32<br/>to&nbsp;47|`NIU_MST_WRITE_REQS_OUTGOING_ID(i)`<br/>For `0 ≤ i ≤ 15`|8 bits each (gets both incremented and decremented, so will only overflow or underflow if software has too many outstanding requests)|
|48|`NIU_SLV_ATOMIC_RESP_SENT`|32 bits (will eventually wrap around)|
|49|`NIU_SLV_WR_ACK_SENT`|32 bits (will eventually wrap around)|
|50|`NIU_SLV_RD_RESP_SENT`|32 bits (will eventually wrap around)|
|51|`NIU_SLV_RD_DATA_WORD_SENT`|32 bits (will eventually wrap around)|
|52|`NIU_SLV_REQ_ACCEPTED`|32 bits (will eventually wrap around)|
|53|`NIU_SLV_RD_REQ_RECEIVED`|32 bits (will eventually wrap around)|
|54|`NIU_SLV_NONPOSTED_ATOMIC_RECEIVED`|32 bits (will eventually wrap around)|
|55|`NIU_SLV_POSTED_ATOMIC_RECEIVED`|32 bits (will eventually wrap around)|
|56|`NIU_SLV_NONPOSTED_WR_DATA_WORD_RECEIVED`|32 bits (will eventually wrap around)|
|57|`NIU_SLV_POSTED_WR_DATA_WORD_RECEIVED`|32 bits (will eventually wrap around)|
|58|`NIU_SLV_NONPOSTED_WR_REQ_RECEIVED`|32 bits (will eventually wrap around)|
|59|`NIU_SLV_POSTED_WR_REQ_RECEIVED`|32 bits (will eventually wrap around)|
|60|`NIU_SLV_NONPOSTED_WR_REQ_STARTED`|32 bits (will eventually wrap around)|
|61|`NIU_SLV_POSTED_WR_REQ_STARTED`|32 bits (will eventually wrap around)|

Various counters are incremented (or occasionally decremented) at various points in the lifetime of a NoC request, with this varying based on the type of request. See below sections for details.

> [!WARNING]
> If software initiates an NIU request [by writing to `NOC_CMD_CTRL`](MemoryMap.md#noc_cmd_ctrl) and then immediately reads from an NIU counter, [RISCV memory ordering](../../TensixTile/BabyRISCV/MemoryOrdering.md) rules should be consulted to ensure that the read and the write are not reordered. On Blackhole, even when they are not reordered, the counter increments described below as happening "as software writes to `NOC_CMD_CTRL`" happen a few cycles after the write reaches the NIU, so a counter read issued right behind the write can still see the old value. To ensure correct ordering in this particular scenario, it suffices to read back from `NOC_CMD_CTRL` (on Blackhole, and use the value read) before performing the first counter read.

> [!NOTE]
> On Blackhole, when the [NIU request FIFOs](../../BlackholeA0/NoC/MemoryMap.md#niu-request-fifos) are enabled, the increments described below as happening "as software writes to `NOC_CMD_CTRL`" instead happen as the request leaves its FIFO and is initiated, which can be much later. Requests still waiting in a FIFO are not included in any counter.

The counters described below as incremented "by the number of data flits" count the blocks of `FlitBytes` spanned by the packet's data at its destination, aligned to `FlitBytes`: a packet of `n` bytes destined for address `a` (its `NOC_RET_ADDR`, for both reads and writes) has `DataFlits(a, n)` data flits, so on Wormhole a 64-byte packet has 2 or 3 data flits depending on `a`, and on Blackhole a 100-byte packet does. Requests longer than `MaxPacketBytes`, the largest packet payload, are split into `NumPackets(NOC_AT_LEN_BE)` packets (see [automatic request splitting](#automatic-request-splitting)):

```c
unsigned FlitBytes = TTArchitecture == Wormhole ? 32 : 64;
unsigned MaxPacketBytes = 256 * FlitBytes; // 8192 bytes on Wormhole, 16384 on Blackhole

unsigned DataFlits(uint64_t a, uint64_t n) {
  return ((a % FlitBytes) + n + FlitBytes - 1) / FlitBytes;
}

unsigned NumPackets(uint64_t Length) {
  return Length == 0 ? 1 : (Length + MaxPacketBytes - 1) / MaxPacketBytes;
}
```

## Atomic requests

At the initiating NIU, as software writes to `NOC_CMD_CTRL`:
* If `NOC_CMD_RESP_MARKED` is set, increment `NIU_MST_REQS_OUTSTANDING_ID(NOC_PACKET_TRANSACTION_ID)`.

At the initiating NIU, as the virtual channel number for the first hop from the NIU to the router is assigned:
* Increment `NIU_MST_CMD_ACCEPTED`.
* If `NOC_CMD_RESP_MARKED` is set, increment `NIU_MST_NONPOSTED_ATOMIC_STARTED`.
* Revert the relevant `NOC_CMD_CTRL` back to `0`.

At the initiating NIU, as the atomic request packet leaves the NIU:
* If `NOC_CMD_RESP_MARKED` is set, increment `NIU_MST_NONPOSTED_ATOMIC_SENT`. Otherwise increment `NIU_MST_POSTED_ATOMIC_SENT`.

At each `NOC_TARG_ADDR` NIU, as the request arrives at the NIU:
* Increment `NIU_SLV_REQ_ACCEPTED`.
* If `NOC_CMD_RESP_MARKED` is set, increment `NIU_SLV_NONPOSTED_ATOMIC_RECEIVED`. Otherwise increment `NIU_SLV_POSTED_ATOMIC_RECEIVED`.

**Remainder only if `NOC_CMD_RESP_MARKED` is set:**

At each `NOC_TARG_ADDR` NIU, as L1 completes the atomic operation:
* Increment `NIU_SLV_ATOMIC_RESP_SENT`.

At the `NOC_RET_ADDR` NIU, for each response packet, after the write to L1 has completed:
* Increment `NIU_MST_ATOMIC_RESP_RECEIVED`.
* Decrement `NIU_MST_REQS_OUTSTANDING_ID(NOC_PACKET_TRANSACTION_ID)`.

## Read requests

At the initiating NIU, as software writes to `NOC_CMD_CTRL`:
* Increment `NIU_MST_REQS_OUTSTANDING_ID(NOC_PACKET_TRANSACTION_ID)` by `NumPackets(NOC_AT_LEN_BE)`.

At the initiating NIU, as the virtual channel number for the first hop from the NIU to the router is assigned:
* Increment `NIU_MST_CMD_ACCEPTED`.
* Increment `NIU_MST_RD_REQ_STARTED`.
* Revert the relevant `NOC_CMD_CTRL` back to `0` (or, if `NOC_AT_LEN_BE > MaxPacketBytes`, leave `NOC_CMD_CTRL` as `1` but decrement `NOC_AT_LEN_BE` by `MaxPacketBytes` and increment both of `NOC_TARG_ADDR_LO` and `NOC_RET_ADDR_LO` by `MaxPacketBytes` - see [automatic request splitting](#automatic-request-splitting)).

At the initiating NIU, as the read request packet leaves the NIU:
* Increment `NIU_MST_RD_REQ_SENT`.

At the `NOC_TARG_ADDR` NIU, as each read request arrives at the NIU:
* Increment `NIU_SLV_REQ_ACCEPTED`.
* Increment `NIU_SLV_RD_REQ_RECEIVED`.

At the `NOC_TARG_ADDR` NIU, after the data reads from L1 or register space are complete:
* Increment `NIU_SLV_RD_RESP_SENT`.
* Increment `NIU_SLV_RD_DATA_WORD_SENT` by the number of data flits.

At the `NOC_RET_ADDR` NIU, after the data writes to L1 or register space are complete:
* Increment `NIU_MST_RD_RESP_RECEIVED`.
* Increment `NIU_MST_RD_DATA_WORD_RECEIVED` by the number of data flits.
* Decrement `NIU_MST_REQS_OUTSTANDING_ID(NOC_PACKET_TRANSACTION_ID)`.

## Write requests with `NOC_CMD_WR_INLINE=true`

At the initiating NIU, as software writes to `NOC_CMD_CTRL`:
* If `NOC_CMD_RESP_MARKED` is set, increment `NIU_MST_REQS_OUTSTANDING_ID(NOC_PACKET_TRANSACTION_ID)`.

At the initiating NIU, as the virtual channel number for the first hop from the NIU to the router is assigned:
* Increment `NIU_MST_CMD_ACCEPTED`.
* If `NOC_CMD_RESP_MARKED` is set, increment `NIU_MST_NONPOSTED_WR_REQ_STARTED` and `NIU_MST_NONPOSTED_WR_REQ_SENT`. Otherwise increment `NIU_MST_POSTED_WR_REQ_STARTED` and `NIU_MST_POSTED_WR_REQ_SENT`.
* Revert the relevant `NOC_CMD_CTRL` back to `0`.

At each `NOC_TARG_ADDR` NIU, as the request arrives at the NIU:
* Increment `NIU_SLV_REQ_ACCEPTED`.
* If `NOC_CMD_RESP_MARKED` is set, increment `NIU_SLV_NONPOSTED_WR_REQ_STARTED` and `NIU_SLV_NONPOSTED_WR_REQ_RECEIVED` and `NIU_SLV_NONPOSTED_WR_DATA_WORD_RECEIVED`. Otherwise increment `NIU_SLV_POSTED_WR_REQ_STARTED` and `NIU_SLV_POSTED_WR_REQ_RECEIVED` and `NIU_SLV_POSTED_WR_DATA_WORD_RECEIVED`.

**Remainder only if `NOC_CMD_RESP_MARKED` is set:**

At each `NOC_TARG_ADDR` NIU, after the data writes to L1 or register space are complete:
* Increment `NIU_SLV_WR_ACK_SENT`.

At the initiating NIU, for each received write acknowledgement, as the packet arrives at the NIU:
* Increment `NIU_MST_WR_ACK_RECEIVED`.
* Decrement `NIU_MST_REQS_OUTSTANDING_ID(NOC_PACKET_TRANSACTION_ID)`.

## Write requests with `NOC_CMD_WR_INLINE=false`

At the initiating NIU, as software writes to `NOC_CMD_CTRL`:
* If `NOC_CMD_RESP_MARKED` is set, increment `NIU_MST_REQS_OUTSTANDING_ID(NOC_PACKET_TRANSACTION_ID)` by `NOC_CMD_WR_BE ? 1 : NumPackets(NOC_AT_LEN_BE)`.
* Increment `NIU_MST_WRITE_REQS_OUTGOING_ID(NOC_PACKET_TRANSACTION_ID)` by `NOC_CMD_WR_BE ? 1 : NumPackets(NOC_AT_LEN_BE)`.

At the initiating NIU, as the virtual channel number for the first hop from the NIU to the router is assigned:
* Increment `NIU_MST_CMD_ACCEPTED`.
* If `NOC_CMD_RESP_MARKED` is set, increment `NIU_MST_NONPOSTED_WR_REQ_STARTED`. Otherwise increment `NIU_MST_POSTED_WR_REQ_STARTED`.
* Revert the relevant `NOC_CMD_CTRL` back to `0` (or, if `!NOC_CMD_WR_BE && NOC_AT_LEN_BE > MaxPacketBytes`, leave `NOC_CMD_CTRL` as `1` but decrement `NOC_AT_LEN_BE` by `MaxPacketBytes` and increment both of `NOC_TARG_ADDR_LO` and `NOC_RET_ADDR_LO` by `MaxPacketBytes` - see [automatic request splitting](#automatic-request-splitting)).

At the initiating NIU, before the data reads from L1 or register space are complete:
* If `NOC_CMD_RESP_MARKED` is set, increment `NIU_MST_NONPOSTED_WR_REQ_SENT` by one and `NIU_MST_NONPOSTED_WR_DATA_WORD_SENT` by the number of data flits. Otherwise increment `NIU_MST_POSTED_WR_REQ_SENT` by one and `NIU_MST_POSTED_WR_DATA_WORD_SENT` by the number of data flits.

At the initiating NIU, after the data reads from L1 or register space are complete:
* Decrement `NIU_MST_WRITE_REQS_OUTGOING_ID(NOC_PACKET_TRANSACTION_ID)` by one.

At each `NOC_RET_ADDR` NIU, as the request arrives at the NIU:
* Increment `NIU_SLV_REQ_ACCEPTED`.
* If `NOC_CMD_RESP_MARKED` is set, increment `NIU_SLV_NONPOSTED_WR_REQ_STARTED`. Otherwise increment `NIU_SLV_POSTED_WR_REQ_STARTED`.

At each `NOC_RET_ADDR` NIU, as each data flit arrives at the NIU:
* If `NOC_CMD_RESP_MARKED` is set, increment `NIU_SLV_NONPOSTED_WR_DATA_WORD_RECEIVED`. Otherwise increment `NIU_SLV_POSTED_WR_DATA_WORD_RECEIVED`.
* For the last data flit: If `NOC_CMD_RESP_MARKED` is set, increment `NIU_SLV_NONPOSTED_WR_REQ_RECEIVED`. Otherwise increment `NIU_SLV_POSTED_WR_REQ_RECEIVED`.

**Remainder only if `NOC_CMD_RESP_MARKED` is set:**

At each `NOC_RET_ADDR` NIU, after the data writes to L1 or register space are complete:
* Increment `NIU_SLV_WR_ACK_SENT`.

At `NOC_TARG_ADDR` NIU, for each received write acknowledgement, as the packet arrives at the NIU:
* Increment `NIU_MST_WR_ACK_RECEIVED`.
* Decrement `NIU_MST_REQS_OUTSTANDING_ID(NOC_PACKET_TRANSACTION_ID)`.

## Broadcast write requests

On Blackhole, a broadcast write request (`NOC_CMD_BRCST_PACKET`) counts at the initiating NIU as a write request does (above): the increments made as software writes to `NOC_CMD_CTRL`, as the virtual channel is assigned, and as the request leaves are made once per request packet, not once per recipient. The steps at each `NOC_RET_ADDR` NIU happen at each tile in the rectangle that [receives the broadcast](README.md#broadcast-receivers) (the initiating tile excluded unless `NOC_CMD_BRCST_SRC_INCLUDE` is set), and nowhere else; so if `NOC_CMD_RESP_MARKED` is set, each receiving tile sends one write acknowledgement per request packet, and for each of them the initiating NIU increments `NIU_MST_WR_ACK_RECEIVED` and decrements `NIU_MST_REQS_OUTSTANDING_ID(NOC_PACKET_TRANSACTION_ID)`. For a non-posted broadcast of `NOC_AT_LEN_BE` bytes to `N` receiving tiles, with `P = NumPackets(NOC_AT_LEN_BE)` request packets:
* `NIU_MST_WR_ACK_RECEIVED` increases by `P × N` in all.
* `NIU_MST_REQS_OUTSTANDING_ID(NOC_PACKET_TRANSACTION_ID)` increases by `P` as software writes to `NOC_CMD_CTRL` and decreases by `P × N` as the acknowledgements arrive, so with more than one receiving tile it ends below where it started, wrapping modulo 256.

So on Blackhole the way to wait for a non-posted broadcast to complete is to wait for `NIU_MST_WR_ACK_RECEIVED` to reach its value from before the request plus `P × N`, where `N` counts only the tiles that receive (tiles opted out by the broadcast masks, such as DRAM tiles and fused-off Tensix tiles in the rectangle, and tiles that [`NOC_BRCST_EXCLUDE`](../../BlackholeA0/NoC/MemoryMap.md#noc_brcst_exclude) leaves out, send nothing). `NIU_MST_REQS_OUTSTANDING_ID` of a transaction ID that a broadcast used doesn't return to zero, so waiting for it to reach zero is wrong until it is [cleared](#clear-niu-transaction-id-counters). A posted broadcast increments none of these counters and returns no acknowledgements. A non-posted broadcast atomic request on Blackhole counts the same way: each receiving tile performs the atomic on its own L1 and sends one response, and for each the initiating NIU increments `NIU_MST_ATOMIC_RESP_RECEIVED` and decrements `NIU_MST_REQS_OUTSTANDING_ID(NOC_PACKET_TRANSACTION_ID)`, which therefore ends `N - 1` below where it started; every response writes its 32-bit result to the same `NOC_RET_ADDR`, so which tile's result software reads there depends on the order the responses arrive.

For example, on Blackhole, a Tensix tile at (1, 2) sends a non-posted 2048-byte broadcast write on NoC #0 (coordinate translation off) with transaction ID 3 to the rectangle from (0, 3) to (1, 6), which holds four DRAM tiles in column 0 and four Tensix tiles in column 1. With the masks firmware sets, column 0 is opted out, so `N = 4` and `P = 1`: the four Tensix tiles receive the data, `NIU_MST_WR_ACK_RECEIVED` increases by 4, and `NIU_MST_REQS_OUTSTANDING_ID(3)` goes from 0 to 1 and then to `0xFD`. Three such requests on ID 3 increase `NIU_MST_WR_ACK_RECEIVED` by 12 and take `NIU_MST_REQS_OUTSTANDING_ID(3)` from 0 to `0xF7`. If the column 0 mask bits were cleared, the four DRAM tiles would also write the data to GDDR6 and acknowledge: `N = 8`, and one request takes `NIU_MST_REQS_OUTSTANDING_ID(3)` from 0 to `0xF9`.

## Clear NIU transaction ID counters

If software writes the value `new_val` to `NOC_CLEAR_OUTSTANDING_REQ_CNT` (`NIU_BASE + 0x050`; on Blackhole, `NIU_BASE + 0x0060`), then the following happens:
```c
for (unsigned i = 0; i < 16; ++i) {
  if (new_val.Bit[i]) {
    NIU_MST_REQS_OUTSTANDING_ID(i) = 0;
  }
}
```

There are a few reasons why software might wish to clear counters in this manner:
1. It is performing a NoC transaction where the read response or write acknowledgement is sent to an NIU other than the originating NIU, as this will cause counter increments at the originating NIU, but counter decrements at the other NIU, leaving both NIUs with non-zero counters.
2. It is performing a NoC transaction with both `NOC_CMD_BRCST_PACKET` and `NOC_CMD_RESP_MARKED` set, as this will cause one counter increment per request packet when the request is initiated, but a counter decrement for _every_ acknowledgement received, likely leaving the counter non-zero (on Blackhole, one acknowledgement per request packet from every receiving tile, so non-zero whenever more than one tile receives; see [broadcast write requests](#broadcast-write-requests)).

## Automatic request splitting

Each individual NoC packet can contain up to 256 data flits, and as each flit consists of 256 bits (32 bytes) on Wormhole or 512 bits (64 bytes) on Blackhole, this means that the maximum packet payload, `MaxPacketBytes`, is 8192 bytes on Wormhole and 16384 bytes on Blackhole. If software wishes to transfer more than `MaxPacketBytes`, then the transfer needs to be split into multiple packets. Software can either do this itself, or rely on hardware to do it. If relying on hardware to do it:
* `NOC_AT_LEN_BE` should be set to the total length in bytes.
* Both of `NOC_TARG_ADDR_LO` and `NOC_RET_ADDR_LO` need to be aligned to `FlitBytes` (32 byte boundaries on Wormhole, 64 on Blackhole).
* After writing `1` to `NOC_CMD_CTRL` of the relevant request initiator, software must not write to `NOC_CMD_CTRL` of _any_ request initiator (at the same NIU) until `NOC_CMD_CTRL` of the relevant request initiator reverts back to `0`. If software breaks this rule, the other initiator's request can be held back until later, unrelated requests have been initiated, and a later request from any initiator can then wait indefinitely; only an NIU reset recovers. On Blackhole, with the [request FIFOs](../../BlackholeA0/NoC/MemoryMap.md#niu-request-fifos) enabled, the rule doesn't apply: no request leaves its FIFO until every packet of the split request has been initiated.
* Each packet after the first is sent with `NOC_AT_LEN_BE` decreased and `NOC_TARG_ADDR_LO` and `NOC_RET_ADDR_LO` increased by `MaxPacketBytes` per packet before it. Only these low 32 bits of the addresses change: nothing carries into `NOC_TARG_ADDR_MID` or `NOC_RET_ADDR_MID`. On Wormhole, software reads the initiator's registers stepped this way: once `NOC_CMD_CTRL` reverts to `0`, they hold the last packet's values. On Blackhole, software's registers keep the values it wrote, and the stepped values are in the initiator's copies of what was last sent, at `NIU_BASE + 0x80` onwards (in the same order as the registers); `NOC_AT_LEN_BE_1` and `NOC_AT_LEN_BE` there step as one 64-bit length.
* Counters are incremented and decremented as they normally would be for a sequence of individual requests, except that the initial increments of `NIU_MST_REQS_OUTSTANDING_ID` and `NIU_MST_WRITE_REQS_OUTGOING_ID` (if applicable) are done all at once rather than one at a time. If software is relying on these counters, it needs to be aware that these counters are only 8 bits wide, so a large increment could cause overflow. In practice, this limits the maximum total length to 255 packets of `MaxPacketBytes`: just under 2 MiB on Wormhole, just under 4 MiB on Blackhole.
