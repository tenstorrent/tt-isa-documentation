# NIU Memory Map

Each NIU ([NoC](README.md) interface unit) has an assortment of command and configuration and status registers mapped into the address space of the containing tile. Each tile will contain two NIUs; NIU #0 will be connected to a NoC #0 router, and NIU #1 will be connected to a NoC #1 router. The two NIUs are identical, other than which NoC they're part of and where in the address space they are presented. The base address for where they are presented (`NIU_BASE`) is:

|Tile type|`NIU_BASE` for NoC #0|`NIU_BASE` for NoC #1|
|---|---|---|
|Tensix or Ethernet|`0x0000_0000_FFB2_0000`|`0x0000_0000_FFB3_0000`|
|DRAM|`0x0000_0000_FFB2_0000`|`0x0000_0000_FFB3_0000`|
|Empty, when accessed through NoC #0|`0x0000_0000_FFB2_0000` or<br/>`0x0000_0000_FFB3_0000`|Cannot access|
|Empty, when accessed through NoC #1|Cannot access|`0x0000_0000_FFB2_0000` or<br/>`0x0000_0000_FFB3_0000`|
|Other, when accessed through NoC #0|`0xFFFF_FFFF_FFB2_0000` or<br/>`0xFFFF_FFFF_FFB3_0000`|Cannot access|
|Other, when accessed through NoC #1|Cannot access|`0xFFFF_FFFF_FFB2_0000` or<br/>`0xFFFF_FFFF_FFB3_0000`|

The high-level contents at this address are:

|Address range start|Example address range|Contents|Software access|
|---|---|---|---|
|`NIU_BASE + 0x0000`|`0xFFB2_0000` to `0xFFB2_0043`|[NIU request initiator](#niu-request-initiators) #0|Read / write|
|`NIU_BASE + 0x0044`|`0xFFB2_0044` to `0xFFB2_004B`|[NIU identification details](#niu-identification-details)|Read only|
|`NIU_BASE + 0x0050`|`0xFFB2_0050` to `0xFFB2_005F`|[NIU error counters](#niu-error-counters)|Read only, or write only|
|`NIU_BASE + 0x0060`|`0xFFB2_0060` to `0xFFB2_0063`|[Clear NIU transaction ID counters](../../WormholeB0/NoC/Counters.md#clear-niu-transaction-id-counters)|Write only|
|`NIU_BASE + 0x0064`|`0xFFB2_0064` to `0xFFB2_006B`|[NIU request FIFO status](#niu-request-fifos)|Read only|
|`NIU_BASE + 0x0100`|`0xFFB2_0100` to `0xFFB2_017F`|[NIU and NoC router configuration](#niu-and-noc-router-configuration)|Read / write|
|`NIU_BASE + 0x0200`|`0xFFB2_0200` to `0xFFB2_02FF`|[NIU counters](Counters.md)|Read only|
|`NIU_BASE + 0x0300`|`0xFFB2_0300` to `0xFFB2_0377`|NoC router debug information|Read only|
|`NIU_BASE + 0x0378`|`0xFFB2_0378` to `0xFFB2_037F`|[NIU interrupt status](#interrupt-status)|Read only|
|`NIU_BASE + 0x0380`|`0xFFB2_0380` to `0xFFB2_03FF`|NIU debug information|Read only|
|`NIU_BASE + 0x0400`|`0xFFB2_0400` to `0xFFB2_04FF`|[NIU security fence](#niu-security-fence) configuration; in DRAM tiles, the NoC can't reach it while bit 15 of [`NIU_CFG_0`](#niu_cfg_0) is set (see [Security and Isolation at the System Level](../../SystemSecurity.md#on-chip-fences-are-not-an-isolation-boundary))|Read / write|
|`NIU_BASE + 0x0500`|`0xFFB2_0500` to `0xFFB2_05FF`|NoC router per-port per-VC packet counters|Read only|
|`NIU_BASE + 0x0800`|`0xFFB2_0800` to `0xFFB2_0843`|[NIU request initiator](#niu-request-initiators) #1|Read / write|
|`NIU_BASE + 0x0844`|`0xFFB2_0844` to `0xFFB2_084B`|[NIU identification details](#niu-identification-details) (again)|Read only|
|`NIU_BASE + 0x0864`|`0xFFB2_0864` to `0xFFB2_086B`|[NIU request FIFO status](#niu-request-fifos) (again)|Read only|
|`NIU_BASE + 0x1000`|`0xFFB2_1000` to `0xFFB2_102B`|[NIU request initiator](#niu-request-initiators) #2|Read / write|
|`NIU_BASE + 0x1044`|`0xFFB2_1044` to `0xFFB2_104B`|[NIU identification details](#niu-identification-details) (again)|Read only|
|`NIU_BASE + 0x1064`|`0xFFB2_1064` to `0xFFB2_106B`|[NIU request FIFO status](#niu-request-fifos) (again)|Read only|
|`NIU_BASE + 0x1800`|`0xFFB2_1800` to `0xFFB2_182B`|[NIU request initiator](#niu-request-initiators) #3|Read / write|
|`NIU_BASE + 0x1844`|`0xFFB2_1844` to `0xFFB2_184B`|[NIU identification details](#niu-identification-details) (again)|Read only|
|`NIU_BASE + 0x1864`|`0xFFB2_1864` to `0xFFB2_186B`|[NIU request FIFO status](#niu-request-fifos) (again)|Read only|

An NIU decodes only the low 13 bits of an address in its 64 KiB window, so `NIU_BASE + 0x2000` through `NIU_BASE + 0xFFFF` repeat `NIU_BASE + 0x0000` through `NIU_BASE + 0x1FFF`; within that, `NIU_BASE + 0x0180` through `NIU_BASE + 0x01FF` repeat the configuration registers at `NIU_BASE + 0x0100` through `NIU_BASE + 0x017F`. Accessing a register through one of these other addresses is `NonContractualBehavior`; software should use the addresses given here.

:warning: Due to a hardware bug in Blackhole (BH-50), a DRAM tile answers only one NoC read of its NIU registers at a time: if a second read of them arrives while the first is outstanding, the second gets the first's data (both responses arrive, and both count as received). Software reading a DRAM tile's NIU registers over the NoC should wait for each read's response before issuing the next.

## NIU Request Initiators

Each NIU has four request initiators, starting at addresses `NIU_BASE + i * NOC_CMD_BUF_OFFSET` (`0 ≤ i ≤ 3`). The four initiators are functionally identical, so software is free to use any initiator for any purpose, though it can avoid the need to repeatedly reprogram certain registers by statically assigning particular purposes to particular initiators.

|Name|Example Address|Contents|
|---|---|---|
|[`NOC_TARG_ADDR_LO`](#noc_targ_addr-and-noc_ret_addr)|`0xFFB2_0000`|Low 32 bits of "target" memory address|
|[`NOC_TARG_ADDR_MID`](#noc_targ_addr-and-noc_ret_addr)|`0xFFB2_0004`|High 32 bits of "target" memory address (should be zero when the "target" tile only has a 32-bit address space)|
|[`NOC_TARG_ADDR_HI`](#noc_targ_addr-and-noc_ret_addr)|`0xFFB2_0008`|The "target" [X/Y coordinates](Coordinates.md)|
|[`NOC_RET_ADDR_LO`](#noc_targ_addr-and-noc_ret_addr)|`0xFFB2_000C`|Low 32 bits of "return" memory address|
|[`NOC_RET_ADDR_MID`](#noc_targ_addr-and-noc_ret_addr)|`0xFFB2_0010`|High 32 bits of "return" memory address (should be zero when the "return" tile only has a 32-bit address space)|
|[`NOC_RET_ADDR_HI`](#noc_targ_addr-and-noc_ret_addr)|`0xFFB2_0014`|The "return" [X/Y coordinates](Coordinates.md)|
|[`NOC_PACKET_TAG`](#noc_packet_tag)|`0xFFB2_0018`|Transaction ID (4 bits) and uncommonly set request flags|
|[`NOC_CTRL`](#noc_ctrl)|`0xFFB2_001C`|Request type (2 bits) and commonly set request flags|
|[`NOC_AT_LEN_BE`](#noc_at_len_be)|`0xFFB2_0020`|Depending on the request type, either contains [the atomic opcode and operands](Atomics.md), or the length (in bytes) of a read or write, or a byte-enable mask for short writes|
|`NOC_AT_LEN_BE_1`|`0xFFB2_0024`|High 32 bits of `NOC_AT_LEN_BE`, to form either a 64-bit length or a 64-bit byte-enable mask|
|`NOC_AT_DATA`|`0xFFB2_0028`|For inline writes, and most types of atomics, contains the 32 bits of immediate data|
|[`NOC_BRCST_EXCLUDE`](#noc_brcst_exclude)|`0xFFB2_002C`|For broadcast requests, additional configuration allowing for non-rectangular broadcasts (24 bits: the high 8 bits are not stored and always read as zero)|
|`NOC_SEC_CTRL`|`0xFFB2_0034`|Security field sent with each request (32 bits, zero after reset): bits 31:4 are sent as written, but bits 3:0 are not; in their place, every request from the NIU carries the NIU's own level, `SEC_FENCE_MASTER_LEVEL` (see [NIU security fence](#niu-security-fence))|
|[`NOC_CMD_CTRL`](#noc_cmd_ctrl)|`0xFFB2_0040`|Writing `1` to the low bit indicates that software wishes to initiate a request using the fields of this initiator; hardware will transition the bit back to `0` once the request has been initiated|

> [!WARNING]
> Software can only use the NIU request initiators in Tensix tiles, Ethernet tiles, and DRAM tiles. Software can also cause the PCI Express tile and L2CPU tiles to send NoC requests, but the mechanism for doing so is different to the mechanism described here. Software can cause NoC requests to be sent _to_ other types of tile, and receive responses _from_ those tiles, but it cannot initiate NoC requests _at_ those tiles.

### `NOC_CTRL`

This field contains the request type and some commonly set request flags:

|First&nbsp;bit|#&nbsp;Bits|Name|Purpose|
|--:|--:|---|---|
|0|2|Request type|`NOC_CMD_RD` (`0`) for read requests<br/>`NOC_CMD_AT` (`1`) for atomic requests<br/>`NOC_CMD_WR` (`2`) for write requests<br/>The value `3` is reserved and should not be used<br/><br/>:warning: `NOC_CMD_AT` requires that the request be destined for the L1 of a Tensix tile or Ethernet tile|
|2|1|`NOC_CMD_WR_BE`|For write requests, `true` if `NOC_AT_LEN_BE` and `NOC_AT_LEN_BE_1` contain a 64-bit byte-enable mask (and hence the write is at most 64 bytes), or `false` if `NOC_AT_LEN_BE` contains a length (and hence the write is between 1 and 16384 bytes); ignored for other types of request|
|3|1|`NOC_CMD_WR_INLINE`|For write requests, `true` if `NOC_AT_DATA` contains the data to be written, `false` otherwise (in which case `NOC_TARG_ADDR` contains the address of the data in the initiator's address space); ignored for other types of request<br/><br/>:warning: `NOC_CMD_WR_INLINE` requires that the request be destined for a Tensix tile or an Ethernet tile<br/><br/>:warning: Due to a hardware bug in Blackhole, `NOC_CMD_WR_INLINE` should not be used when the destination is an L1 address (it remains safe to use for MMIO addresses): if the L1 port for the inline write's 16 bytes is busy (with another core's access, or the NIU's own writes to that bank) at the moment the write becomes ready to perform, the receiving NIU stops accepting requests on that NoC, and only a reset recovers it, so an inline write to an L1 address is `UndefinedBehavior`. [Atomic requests](Atomics.md) to L1, posted or not, and ordinary write requests (including a 4-byte write from L1, which is how software usually stands in for an inline write) are not affected|
|4|1|`NOC_CMD_RESP_MARKED`|For write requests and atomic requests, `false` if the request is posted (i.e. a response / acknowledgement will not be sent), `true` otherwise (i.e. a response / acknowledgement is desired); ignored for read requests (they always generate a response)<br/><br/>:warning: Due to a hardware bug, the value that an atomic request's response writes back can be wrong if other atomics reach the target tile's L1 through the same NoC at about the same time; see [Atomic Requests](../../WormholeB0/NoC/Atomics.md#hardware-bug-blackhole-a-response-can-carry-the-wrong-result)|
|5|1|`NOC_CMD_BRCST_PACKET`|`false` if the request is unicast, `true` if the request is broadcast; should always be `false` for read requests|
|6|1|`NOC_CMD_VC_LINKED`|`false` if the request is the sole request in a transaction or the final request in a multi-request transaction; `true` if the request is part of a multi-request transaction but is not the final request in the transaction. If this flag is used, then: <ul><li>The next request issued by the NIU will be part of the same transaction as the request with `NOC_CMD_VC_LINKED` set on it.</li><li>All requests in the transaction must be to the same destination tile, or for broadcast, to the same destination rectangle (and using the same value of `NOC_CMD_BRCST_XY`). Failure to comply with this requirement will lead to complete NoC failure.</li><li>The NIU will be unable to initiate requests on any virtual channel number other than the one used for the transaction. Attempting to initiate a request with an incompatible virtual channel number will cause virtual channel number assignment to continuously fail, leaving the NIU unable to initiate any requests.</li><li>All NoC routers along the path (or, for broadcast, the tree) taken by the request will not allow the chosen virtual channel numbers to be used by any other transactions until the last request in the transaction has finished passing through them.</li><li>The NoC Overlay in the tile will be unable to initiate any requests until the last request in the transaction has been initiated. The converse is true when the NoC Overlay is in the middle of a multi-request transaction: the regular NIU request initiators will be unable to initiate any requests.</li></ul>Given all this, if software initiates a request with `NOC_CMD_VC_LINKED` set to `true`, it is responsible for promptly completing the transaction by initiating a request with it set to `false`.|
|7|1|`NOC_CMD_VC_STATIC`|`true` if software dictates the class bits and buddy bit of the virtual channel number for all hops (see bits 13/14/15 of this register); `false` if the initiating NIU dynamically chooses the class bits and buddy bit for the initial hop to the router and any router along the path can dynamically flip the buddy bit|
|8|1|`NOC_CMD_PATH_RESERVE`|For broadcast requests that are the first (or sole) request in a transaction, `true` if all routers along the path need to reserve virtual channel numbers for the transaction before any data leaves the initiating NIU, `false` otherwise; ignored for other types of request. When this is `true`, broadcasts take longer to happen, but when it is `false`, software is responsible for ensuring that its traffic patterns do not cause deadlocks<br/><br/>:warning: Due to a hardware bug, a broadcast with `NOC_CMD_PATH_RESERVE` set can lose a flit and hang the NoC if its reservation is refused at a router two or more hops past the initiating tile's router, which happens when another broadcast (with or without path reservation, from any initiator) holds the virtual channel that the reservation needs there. Whether the request is posted (`NOC_CMD_RESP_MARKED`) makes no difference. Broadcasts with `NOC_CMD_PATH_RESERVE` set to `false` are not affected, though the deadlock rule above applies to them. Software that sets `NOC_CMD_PATH_RESERVE` should keep other broadcasts off the routers that its broadcast passes through while it is in flight, e.g. by waiting for each broadcast to be acknowledged before starting another one that isn't linked to it|
|9|1|`NOC_CMD_MEM_RD_DROP_ACK`|For outgoing write requests, `true` if the NoC Overlay does not require a notification of when the request data has finished leaving the NIU, `false` if it does require a notification|
|10|3|Reserved|Software should always write `0` to these bits|
|13|1|`NOC_CMD_STATIC_VC`|When `NOC_CMD_VC_STATIC` is set, the buddy bit; ignored when `NOC_CMD_VC_STATIC` is not set|
|14|2|`NOC_CMD_STATIC_VC`|When `NOC_CMD_VC_STATIC` is set, the class bits (which must be either `0b00` or `0b01` for unicast requests, and must be `0b10` for multicast requests); ignored when `NOC_CMD_VC_STATIC` is not set|
|16|1|`NOC_CMD_BRCST_XY`|When `NOC_CMD_BRCST_PACKET` is set, `0` if the broadcast should use [X as the major axis](../../WormholeB0/NoC/RoutingPaths.md#broadcast-routes-x-as-major-axis), or `1` if it should use [Y as the major axis](../../WormholeB0/NoC/RoutingPaths.md#broadcast-routes-y-as-major-axis); ignored in other cases|
|17|1|`NOC_CMD_BRCST_SRC_INCLUDE`|When `NOC_CMD_BRCST_PACKET` is set and the initiating NIU is part of the recipient rectangle, `true` if the NIU should indeed be a recipient of the packet, or `false` if the initiating NIU should be excluded from the recipient rectangle; ignored in other cases<br/><br/>:warning: A broadcast whose rectangle contains only the initiating tile never completes unless `NOC_CMD_BRCST_SRC_INCLUDE` is `true` and `NOC_CMD_PATH_RESERVE` is `false`: nothing is written, no acknowledgement comes back, and every later broadcast from the same NIU (posted or not) stays stuck behind it. Unicast requests from that NIU, and requests from other tiles to that tile, still work, but if `NOC_CMD_PATH_RESERVE` was also `true`, other tiles' path-reserving broadcasts through that tile's router can get stuck too. Such a broadcast is `UndefinedBehavior`; a request that should only reach the initiating tile can be a unicast write to itself instead.|
|18|9|Reserved|Software should always write `0` to these bits|
|27|4|`NOC_CMD_ARB_PRIORITY`|When set to value `i`, if this request is at a router and contending for virtual channel number assignment against some other request, and that other request has priority `j`, then this request will always have priority if `0 < j < i`. When set to a value other than `0`, software is responsible for ensuring that its traffic patterns do not cause deadlocks|
|31|1|`NOC_CMD_L1_ACC_AT_EN`|For read requests and write requests, `true` if the request's eventual L1 write should be an atomic accumulate rather than a plain write<br/><br/>:warning: Due to a hardware bug, this functionality cannot be safely used, meaning that this bit should always be set to `false`|

### `NOC_TARG_ADDR` and `NOC_RET_ADDR`

The meaning of `NOC_TARG_ADDR` and `NOC_RET_ADDR` differs depending on the request type:

|Request type|Packet flow|
|---|---|
|Atomic request|An atomic request packet consisting of a single flit travels from the initiating NIU to `NOC_TARG_ADDR`, and then if `NOC_CMD_RESP_MARKED` was set to `true`, an atomic response packet consisting of a single flit travels back to `NOC_RET_ADDR`. Software is strongly encouraged to set the [X/Y coordinates](Coordinates.md) within `NOC_RET_ADDR_HI` to those of the initiating NIU, and the memory addresses within `NOC_TARG_ADDR` and `NOC_RET_ADDR` must both point to somewhere in L1.|
|Read request|A read request packet consisting of a single flit travels from the initiating NIU to `NOC_TARG_ADDR`, and then a read response packet (consisting of multiple flits) containing the data travels back to `NOC_RET_ADDR`. Software is strongly encouraged to set the [X/Y coordinates](Coordinates.md) within `NOC_RET_ADDR_HI` to those of the initiating NIU.|
|Write request with `NOC_CMD_WR_INLINE=true`|A write request packet consisting of a single flit travels from the initiating NIU to `NOC_TARG_ADDR`, and then if `NOC_CMD_RESP_MARKED` was set to `true`, a write acknowledgement packet consisting of a single flit travels back to the initiating NIU. Note that `NOC_RET_ADDR` is not used at all.|
|Write request with `NOC_CMD_WR_INLINE=false`|The initiating NIU reads data from the memory address within `NOC_TARG_ADDR`, and a write request packet (consisting of multiple flits) containing that data travels from the initiating NIU to `NOC_RET_ADDR`. If `NOC_CMD_RESP_MARKED` was set to `true`, a write acknowledgement packet consisting of a single flit travels back to the NIU at the [X/Y coordinates](Coordinates.md) within `NOC_TARG_ADDR_HI`. Software is strongly encouraged to set the [X/Y coordinates](Coordinates.md) within `NOC_TARG_ADDR_HI` to those of the initiating NIU.|

Expressed differently:

|Request type|Data comes from|Data written to|Acknowledgement sent to|
|---|---|---|---|
|Atomic request|`NOC_AT_DATA` or some bits within `NOC_AT_LEN_BE`|L1 memory address and [X/Y coordinates](Coordinates.md) of `NOC_TARG_ADDR` (atomic operation happens here)|L1 memory address and [X/Y coordinates](Coordinates.md) of `NOC_RET_ADDR` (when `NOC_CMD_RESP_MARKED` is set)|
|Read request|Memory address and [X/Y coordinates](Coordinates.md) of `NOC_TARG_ADDR`|Memory address and [X/Y coordinates](Coordinates.md) of `NOC_RET_ADDR`|[X/Y coordinates](Coordinates.md) of `NOC_RET_ADDR_HI`|
|Write request with `NOC_CMD_WR_INLINE=true`|`NOC_AT_DATA`|Memory address and [X/Y coordinates](Coordinates.md) of `NOC_TARG_ADDR`|[X/Y coordinates](Coordinates.md) of initiating NIU (when `NOC_CMD_RESP_MARKED` is set)|
|Write request with `NOC_CMD_WR_INLINE=false`|Memory address of `NOC_TARG_ADDR` (at the initiating NIU)|Memory address and [X/Y coordinates](Coordinates.md) of `NOC_RET_ADDR`|[X/Y coordinates](Coordinates.md) of `NOC_TARG_ADDR_HI` (when `NOC_CMD_RESP_MARKED` is set)|

Some [alignment requirements](../../WormholeB0/NoC/Alignment.md) apply to the `LO` bits.

For unicast request packets, and all types of response packet, the `HI` bits contain:

|First&nbsp;bit|#&nbsp;Bits|Contents|
|--:|--:|---|
|0|6|[X coordinate](Coordinates.md)|
|6|6|[Y coordinate](Coordinates.md)|
|12|12|Reserved (do not affect the request or response in any way)|
|24|8|Reserved (ignored by hardware, and not stored: these bits always read as zero)|

For broadcast request packets (which are allowed for atomic requests and write requests), the `HI` bits instead contain:

|First&nbsp;bit|#&nbsp;Bits|Contents|
|--:|--:|---|
|0|6|[EndX coordinate](Coordinates.md)|
|6|6|[EndY coordinate](Coordinates.md)|
|12|6|[StartX coordinate](Coordinates.md)|
|18|6|[StartY coordinate](Coordinates.md)|
|24|8|Reserved (ignored by hardware, and not stored: these bits always read as zero)|

When `StartX ≤ EndX`, the X span of the broadcast is all `x` such that `StartX ≤ x ≤ EndX`. When `StartX > EndX`, the X span of the broadcast is all `x` such that `x ≤ EndX || StartX ≤ x`. Similarly, when `StartY ≤ EndY`, the Y span of the broadcast is all `y` such that `StartY ≤ y ≤ EndY`, and when `StartY > EndY`, the Y span of the broadcast is all `y` such that `y ≤ EndY || StartY ≤ y`. The broadcast rectangle is then the product of the X span and the Y span. Note that individual NIUs can opt out of receiving broadcast packets, and firmware will configure things such that all NIUs are opted out, other than those in Tensix tiles (some products contain Tensix tiles which are fused off for yield reasons, and any such tiles will also be opted out). When [coordinate translation](Coordinates.md#coordinate-translation) is enabled, all four of `StartX` / `EndX` / `StartY` / `EndY` will be translated to NoC coordinates, and _then_ the X / Y spans determined.

### `NOC_AT_LEN_BE`

The meaning of `NOC_AT_LEN_BE` differs depending on the request type:

|Request type|Meaning of `NOC_AT_LEN_BE`|
|---|---|
|Atomic request|[Atomic opcode and operands](Atomics.md) in some bits, with other bits ignored|
|Read request|Number of bytes to read from `NOC_TARG_ADDR` and write to `NOC_RET_ADDR`; the minimum allowed value is 1 byte, and the maximum allowed value for a single request is 16384 bytes when `NOC_TARG_ADDR` and `NOC_RET_ADDR` are both L1 addresses, whereas the only allowed value is 4 bytes when either is an MMIO address<br/><br/>:warning: A read request with `NOC_AT_LEN_BE` set to `0` whose `NOC_RET_ADDR` is a multiple of 64 never completes when a Tensix tile answers it: that tile's NIU sends data without end, which the initiating NIU keeps writing to its L1 from `NOC_RET_ADDR` upward, and the answering NIU serves no other read request. Only a reset recovers either NIU, so such a request is `UndefinedBehavior`. When `NOC_RET_ADDR` is not a multiple of 64, the request completes and writes nothing|
|Write request with `NOC_CMD_WR_BE=false` and `NOC_CMD_WR_INLINE=false`|Number of bytes to read from the memory address within `NOC_TARG_ADDR` and write to `NOC_RET_ADDR`; the maximum allowed value for a single request is 16384 bytes when `NOC_TARG_ADDR` and `NOC_RET_ADDR` are both L1 addresses, whereas the only allowed value is 4 bytes when either is an MMIO address (†)|
|Write request with `NOC_CMD_WR_BE=true` and `NOC_CMD_WR_INLINE=false`|When `NOC_RET_ADDR` is an L1 address: at most 64 bytes will be read from `NOC_TARG_ADDR` and written to `NOC_RET_ADDR`, both of which should be 64-byte aligned; bit `i` of `NOC_AT_LEN_BE` enables byte `i` and bit `i` of `NOC_AT_LEN_BE_1` byte `32 + i`<br/>When `NOC_RET_ADDR` is an MMIO address (†): `NOC_AT_LEN_BE` is ignored; a 32-bit store to `NOC_RET_ADDR` will be performed|
|Write request with `NOC_CMD_WR_INLINE=true`|When `NOC_TARG_ADDR` is an L1 address: due to a hardware bug in Blackhole, write requests with `NOC_CMD_WR_INLINE=true` to L1 addresses are not safe and should be avoided (they can stop the receiving NIU; see `NOC_CMD_WR_INLINE` above)<br/>When `NOC_TARG_ADDR` is an MMIO address (†): `NOC_AT_LEN_BE` is ignored; a 32-bit store of `NOC_AT_DATA` to `NOC_TARG_ADDR` will be performed|

> (†) A handful of MMIO addresses within the NoC Overlay address range are special: they sit within the address range normally used for MMIO, and are wired to MMIO logic rather than to plain SRAM, but up to 64 bytes can be written to them at once, and rules similar to those of L1 writes are used to determine the length of the write.

### `NOC_BRCST_EXCLUDE`

For broadcast requests, this field removes tiles from the broadcast rectangle: a strided pattern along either axis, a quadrant of the rectangle, or any combination. A tile that any of them excludes doesn't receive the broadcast (it neither writes the data nor acknowledges), and the broadcast completes without it. The field applies to the initiating tile's own copy (`NOC_CMD_BRCST_SRC_INCLUDE`) too. Coordinates are the NoC's own, as for the rectangle.

|First&nbsp;bit|#&nbsp;Bits|Contents|
|--:|--:|---|
|0|2|X keep (strided exclusion along X)|
|2|2|X skip|
|4|2|Y keep (strided exclusion along Y)|
|6|2|Y skip|
|8|6|Quadrant exclusion's X coordinate|
|14|6|Quadrant exclusion's Y coordinate|
|20|1|Quadrant exclusion's X direction|
|21|1|Quadrant exclusion's Y direction|
|22|1|Quadrant exclusion enable|
|23|1|Lets routers skip forwarding the broadcast along a row or column whose tiles the quadrant exclusion all excludes; it changes no recipient|
|24|8|Reserved (not stored: these bits always read as zero)|

**Strided exclusion:** when an axis's keep and skip are both non-zero, coordinates along that axis are counted from the rectangle's start coordinate on that axis (`StartX` or `StartY`, count 0) upwards, and the first keep of them receive, the next skip don't, then the next keep receive, and so on; a tile is excluded if its X or its Y is skipped. The count is the distance from the start coordinate modulo 64, not modulo the NoC's size, so in a span that wraps past the NoC's last coordinate (`StartX > EndX` or `StartY > EndY`) the pattern does not restart at coordinate 0 as it would around a ring: e.g. with `StartY = 10` on Blackhole's 12 rows, row 0 is counted as 54, not 2. For example, a broadcast to the rectangle from (1, 2) to (7, 2) with X keep 1 and X skip 1 reaches x = 1, 3, 5 and 7, and with X keep 2 and X skip 1, x = 1, 2, 4, 5 and 7.

**Quadrant exclusion:** when bit 22 is set, a tile is excluded if both its X and its Y are in the exclusion's ranges. With the X direction set, the X range runs from the exclusion's X coordinate up to `EndX`, and with it clear, from `StartX` up to the exclusion's X coordinate, each wrapping past the NoC's last coordinate where the end is below the start; the same for Y. For example, a broadcast to the rectangle from (1, 2) to (6, 7) with the exclusion's coordinates (4, 5) and both directions set leaves out the corner from (4, 5) to (6, 7), nine tiles, and reaches the other 27.

### `NOC_PACKET_TAG`

This field contains some uncommonly set request flags:

|First&nbsp;bit|#&nbsp;Bits|Name|Purpose|
|--:|--:|---|---|
|0|6|Stream ID|When `DeliverToReceiverOverlay` is `true`, the stream ID within the NoC Overlay to deliver the packet to|
|6|1|`DeliverToReceiverOverlay`|When write requests have this flag set to `true`, the packet will be delivered to the receiver's NoC Overlay (in addition to being written to the receiver's address space as per normal). If software does not know what value to use for this flag, it should use `false`|
|7|1|First packet of message flag|When `DeliverToReceiverOverlay` is `true`, this flag is delivered to the receiver's NoC Overlay as part of the packet|
|8|1|Last packet of message flag|When `DeliverToReceiverOverlay` is `true`, this flag is delivered to the receiver's NoC Overlay as part of the packet|
|9|1|`NOC_PACKET_TAG_HEADER_STORE`|If a posted write request has this flag set to `true`, then the receiver will write the first 128 bits of the packet's data to the address `NOC_AT_DATA << 4` (in addition to writing all of the packet's data to `NOC_RET_ADDR` as per normal)|
|10|4|`NOC_PACKET_TRANSACTION_ID`|Affects which [counters](Counters.md) are incremented when software writes to `NOC_CMD_CTRL` and are then later decremented|
|14|2|Reserved||
|16|16|Reserved|Writes to these bits are ignored; they always read as zero|

### `NOC_CMD_CTRL`

Software instructs the NIU to initiate a NoC request by writing details of the request to the _other_ fields of the initiator, and then writing to `NOC_CMD_CTRL` with the low bit set. This will immediately cause the NIU to:
* Increment the `NIU_MST_REQS_OUTSTANDING_ID` and `NIU_MST_WRITE_REQS_OUTGOING_ID` [counters](Counters.md), if appropriate for the configured request.
* If coordinate translation is enabled, apply coordinate translation to the X and Y coordinates in `NOC_TARG_ADDR_HI` and `NOC_RET_ADDR_HI` and use the resultant coordinates for the request (at this point Wormhole would also write the translated coordinates back to the MMIO registers, but Blackhole does not: the registers retain the original values provided by software).
* Append the initiator to an internal queue of initiators waiting to have a virtual channel number assigned to them.

If the queue referenced in the final step above has any initiators in it, then hardware will continuously try to assign a virtual channel number to the initiator at the front of the queue. Until this assignment has happened, software must not write to any fields of the initiator. Once this assignment happens, hardware will clear the low bit of `NOC_CMD_CTRL`, at which point software is free to reconfigure the initiator again and instruct another request through it. Given all this, it is recommended that software always checks the low bit of `NOC_CMD_CTRL` before writing to any fields of the initiator.

Initiating a request changes none of the initiator's other fields, whether or not the request FIFOs are enabled: reading any of them returns the value software last wrote to it, so software can save an initiator's fields and later restore them. Of each field's 32 bits, `NOC_TARG_ADDR_HI`, `NOC_RET_ADDR_HI` and `NOC_BRCST_EXCLUDE` store the low 24 and `NOC_PACKET_TAG` the low 16; the rest always read as zero, and setting them in `NOC_TARG_ADDR_HI` or `NOC_RET_ADDR_HI` is `NonContractualBehavior`.

The above is the behavior with the request FIFOs disabled (bit 16 of [`NIU_CFG_0`](#niu_cfg_0) clear, the default). With them enabled, writes to `NOC_CMD_CTRL` instead go through a FIFO; see [NIU request FIFOs](#niu-request-fifos).

## NIU Request FIFOs

When bit 16 of [`NIU_CFG_0`](#niu_cfg_0) is set, each of the four request initiators has a FIFO of up to 16 requests in front of it. Writing to `NOC_CMD_CTRL` with the low bit set then captures the current values of the initiator's other fields as a request and appends it to the initiator's FIFO, and software can reprogram the initiator and write to `NOC_CMD_CTRL` again straight away, without waiting for the low bit of `NOC_CMD_CTRL` to clear. Requests leave the FIFOs one at a time across all four initiators, and each is then initiated as [described above](#noc_cmd_ctrl), using the field values it was captured with. Each FIFO's requests leave in the order they were appended, but the FIFOs take turns, so a request can leave ahead of requests appended earlier to another initiator's FIFO; software needing two requests to leave in order (for the [ordering properties of two packets](../../WormholeB0/NoC/Ordering.md#ordering-properties-of-two-packets)) should initiate both from the same initiator, or wait for the first to leave its FIFO before initiating the second.

|Name|Example Address|Contents|
|---|---|---|
|`CMD_BUF_AVAIL`|`0xFFB2_0064`|Bits `8*i` through `8*i+7` give the number of free entries (`0` through `16`) in the FIFO of initiator `i`, so `0x1010_1010` means all four FIFOs are empty. Reads as zero when the FIFOs are disabled.|
|`CMD_BUF_OVFL`|`0xFFB2_0068`|Bit `i` is set if a write to `NOC_CMD_CTRL` of initiator `i` has been discarded because its FIFO was full. It stays set until software writes `1` to bit 4 of `DEBUG_COUNTER_RESET`. Reads as zero when the FIFOs are disabled.|

With the FIFOs enabled, software needs to be aware of the following:
* **A write to `NOC_CMD_CTRL` when the initiator's FIFO is full is discarded**: the request is never sent and never counted, and nothing but `CMD_BUF_OVFL` records that it happened. Software must check that the initiator's byte of `CMD_BUF_AVAIL` is non-zero before each write to `NOC_CMD_CTRL` (or otherwise know that the FIFO has room, e.g. by never having more than 16 requests queued on it).
* The low bit of `NOC_CMD_CTRL` only reflects the request currently being initiated. It reads as `0` while other requests are still waiting in the FIFO, including between one request and the next, so it cannot be used to tell whether the FIFO has drained.
* The `NIU_MST_REQS_OUTSTANDING_ID` and `NIU_MST_WRITE_REQS_OUTGOING_ID` [counters](Counters.md) are incremented as a request leaves the FIFO and is initiated, not as software writes to `NOC_CMD_CTRL`. A request still waiting in a FIFO is not included in any counter, so a counter can read as zero while a request on its transaction ID is still queued. To wait for requests to complete, software should first read `CMD_BUF_AVAIL` until every FIFO that could hold such a request is empty, and only then (as a separate step, issuing the first counter read only after the `CMD_BUF_AVAIL` value has been returned and tested) read the counters. A request is counted a few cycles after it leaves its FIFO, so a counter read issued alongside the `CMD_BUF_AVAIL` read (e.g. both loaded and then tested together in one loop) can be too early.
* A RISCV load from `CMD_BUF_AVAIL` doesn't overlap an earlier store to `NOC_CMD_CTRL` or `NIU_CFG_0`, so under the usual [RISCV memory ordering](../../TensixTile/BabyRISCV/MemoryOrdering.md) rules it can be processed before that store: while the store is waiting in the store queue behind earlier stores (even a single one), the load goes ahead of it. It then shows the FIFOs as they were before the store, e.g. zero right after a store that enables them. To read `CMD_BUF_AVAIL` after such a store, first read back the register that was stored to (`NIU_CFG_0` or `NOC_CMD_CTRL`), or execute a `fence`: either makes the store's write-request go out before the `CMD_BUF_AVAIL` read-request, and the NIU processes them in that order.

> [!WARNING]
> Writes to `NOC_CMD_CTRL` also pass through the FIFOs while they are disabled, and one made while a request from another initiator is still being initiated can leave a stale entry behind in its initiator's FIFO (up to 16 per initiator). Nothing shows these while the FIFOs are disabled (`CMD_BUF_AVAIL` reads as zero). Enabling the FIFOs does not send them, but the next write to `NOC_CMD_CTRL` of any initiator after enabling them does: each stale entry is then initiated as a request again, a second copy (with the same field values) of the earlier request that left it, alongside the new request. Only an NIU reset removes them, so software should enable the FIFOs before initiating any requests, or check that `CMD_BUF_AVAIL` reads as `0x1010_1010` straight after enabling them (ordering that read after the enabling store, as above).

## NIU Identification Details

A pair of read-only 32-bit registers provide details about the NIU and what it is attached to.

|Name|Example Address|Purpose|
|---|---|---|
|[`NOC_NODE_ID`](#noc_node_id)|`0xFFB2_0044`|Provides details about the NIU, the attached router, and the containing NoC|
|[`NOC_ENDPOINT_ID`](#noc_endpoint_id)|`0xFFB2_0048`|Uniquely identifies each NIU within an ASIC|

### `NOC_NODE_ID`

|First&nbsp;bit|#&nbsp;Bits|Contents|
|--:|--:|---|
|0|6|NIU's [X coordinate](Coordinates.md), which in practice will always be between `0` and `16`|
|6|6|NIU's [Y coordinate](Coordinates.md), which in practice will always be between `0` and `11`|
|12|7|Number of NIUs in each row of the NoC (also known as the width of the NoC). This value will be the same at all NIUs, and in practice is always `17`|
|19|7|Number of NIUs in each column of the NoC (also known as the height of the NoC). This value will be the same at all NIUs, and in practice is always `12`|
|26|1|If `true`, the dateline bit of the virtual circuit number can flip when packets transit through the outbound X port of the router attached to this NIU|
|27|1|If `true`, the dateline bit of the virtual circuit number can flip when packets transit through the outbound Y port of the router attached to this NIU|
|28|1|If `true`, unicast packet routes always perform all movement in the X axis before any movement in the Y axis. If `false`, unicast packet routes always perform all movement in the Y axis before any movement in the X axis. This value will be the same at all NIUs within a NoC, and in practice is always `true` at all NoC #0 NIUs and `false` at all NoC #1 NIUs|
|29|3|Reserved (always zero)|

If coordinate translation is enabled (see bit 14 of `NIU_CFG_0`), the software might also want to know the X and Y coordinates of the NIU in translated space. It can find these in `NOC_ID_LOGICAL`.

### `NOC_ENDPOINT_ID`

Most NIUs within a given ASIC have distinct values for `NOC_ENDPOINT_ID`, and the values can be inspected to determine what kind of tile is attached to the NIU:

|First&nbsp;bit|#&nbsp;Bits|Contents|Values|
|--:|--:|---|---|
|0|8|Tile index|Tensix tiles: a value between `0` and `139`<br/>Ethernet tiles: a value between `0` and `13`<br/>DRAM tiles: group index rather than tile index, i.e. a value between `0` and `7`<br/>L2CPU tiles: a value between `0` and `3`<br/>PCIe tile: always `2`<br/>ARC tile: always `0`<br/>Security tile: always `0`|
|8|16|Tile type|<code>0x0100</code> - Tensix tile<br/><code>0x0200</code> - Ethernet tile<br/><code>0x0300</code> - PCIe tile<br/><code>0x0500</code> - ARC tile<br/><code>0x0800</code> - DRAM tile<br/><code>0x0901</code> - L2CPU tile<br/><code>0x0A00</code> - Security tile|
|24|8|NoC index|`0` for all NoC #0 NIUs<br/>`1` for all NoC #1 NIUs (most of the time)|

> [!NOTE]
> Wormhole had a unique `NOC_ENDPOINT_ID` value for every NIU within a given ASIC. Unfortunately, the same is not true for Blackhole: it sometimes reuses `NOC_ENDPOINT_ID` values: both PCIe tiles have the same ID, all DRAM tiles within the same group have the same ID, and many empty tiles have the same ID.

## NIU Error Counters

Request initiator #0 of each NIU also holds three error counters, and a register through which software can clear them or add to them. The other three request initiators have nothing at these offsets.

|Name|Example Address|Software access|Contents|
|---|---|---|---|
|`NUM_MEM_PARITY_ERR`|`0xFFB2_0050`|Read only|Number of parity errors detected in the NIU's memories|
|`NUM_HEADER_1B_ERR`|`0xFFB2_0054`|Read only|Number of single-bit errors in packet headers that the attached router's ports detected and corrected|
|`NUM_HEADER_2B_ERR`|`0xFFB2_0058`|Read only|Number of double-bit errors in packet headers that the attached router's ports detected|
|`ECC_CTRL`|`0xFFB2_005C`|Write only|Clears or increments the counters (see below); reads as zero|

Each counter is 16 bits wide, with the high 16 bits of the register reading as zero, and is zero after reset. Writes to the counters are ignored. A write to `ECC_CTRL` does the following (errors that the hardware detects in the same cycle are counted as well):

```c
uint16_t ErrorCount[3]; // NUM_MEM_PARITY_ERR, NUM_HEADER_1B_ERR, NUM_HEADER_2B_ERR

void WriteEccCtrl(uint32_t new_val) {
  for (unsigned j = 0; j < 3; ++j) {
    if (new_val.Bit[j]) { ErrorCount[j] = 0; }     // Clear
    if (new_val.Bit[3 + j]) { ErrorCount[j] += 1; } // Count one forced error
  }
}
```

## NIU Security Fence

Each NIU's security fence configuration sits at `NIU_BASE + 0x400` to `NIU_BASE + 0x4FF`, and only NoC requests reach it: a RISCV core loading from these addresses in its own tile reads zero. Its registers are:

|Name|Example Address|Software access|Contents|
|---|---|---|---|
|`SEC_FENCE_RANGE[i]`|<code>0xFFB2_0400&nbsp;+&nbsp;i*4</code><br/>(for `0 ≤ i < 32`)|Read / write|Eight address ranges, four 32-bit words each|
|`SEC_FENCE_ATTR[i]`|<code>0xFFB2_0480&nbsp;+&nbsp;i*4</code><br/>(for `0 ≤ i < 8`)|Read / write|One 32-bit word of attributes per range|
|`SEC_FENCE_MASTER_LEVEL`|`0xFFB2_04A0`|Read / write|The level that every request from this NIU carries in the low 4 bits of its security field, in place of bits 3:0 of [`NOC_SEC_CTRL`](#niu-request-initiators) (4 bits; the high 28 bits are not stored and always read as zero)|
|`SEC_FENCE_VIOLATION_FIFO_STATUS`|`0xFFB2_04A4`|Read only|Status of the fence's record of refused requests (`0x0000_0100` after reset)|
|`SEC_FENCE_VIOLATION_FIFO_RDDATA`|`0xFFB2_04A8`|Read only|The fence's record of refused requests|
|`SEC_FENCE_DEFAULT_ATTR`|`0xFFB2_04EC`|Read / write|Attributes of the default range (9 bits; the high 23 bits are not stored and always read as zero)|
|`SEC_FENCE_DEFAULT_RANGE[i]`|<code>0xFFB2_04F0&nbsp;+&nbsp;i*4</code><br/>(for `0 ≤ i < 4`)|Read / write|The default range, four 32-bit words|

All of these are zero after reset unless noted, and the other words in the window read as zero.

:warning: Due to a hardware bug, a read of any of the four `SEC_FENCE_DEFAULT_RANGE` words returns `SEC_FENCE_DEFAULT_RANGE[0]`, so writes to the other three words (which do not change the first) cannot be read back.

## NIU and NoC Router Configuration

Each NIU has a handful of configuration registers in its memory map. Some of the bits in these registers have a particular purpose, and then the remaining bits in them are available for general use by software.

|Name|Example Address|Size|
|---|---|---|
|[`NIU_CFG_0`](#niu_cfg_0)|`0xFFB2_0100`|Low 17 bits have particular purpose,<br/>high 15 bits available for general use|
|[`ROUTER_CFG_0`](#router_cfg_0)|`0xFFB2_0104`|Low 19 bits have particular purpose,<br/>high 13 bits available for general use|
|[`ROUTER_CFG_1`](#router_cfg_1)|`0xFFB2_0108`|Low 17 bits have particular purpose,<br/>high 15 bits available for general use|
|`ROUTER_CFG_2`|`0xFFB2_010C`|All 32 bits available for general use|
|[`ROUTER_CFG_3`](#router_cfg_3)|`0xFFB2_0110`|Low 12 bits have particular purpose,<br/>high 20 bits available for general use|
|`ROUTER_CFG_4`|`0xFFB2_0114`|All 32 bits available for general use|
|[`NOC_X_ID_TRANSLATE_TABLE_0`](Coordinates.md#translation-algorithm)|`0xFFB2_0118`|160-bit lookup table split across 6x 32-bit registers|
|[`NOC_Y_ID_TRANSLATE_TABLE_0`](Coordinates.md#translation-algorithm)|`0xFFB2_0130`|160-bit lookup table split across 6x 32-bit registers|
|[`NOC_ID_LOGICAL`](#noc_id_logical)|`0xFFB2_0148`|Low 12 bits have particular purpose,<br/>high 20 bits available for general use|
|[`NOC_ID_TRANSLATE_COL_MASK`](Coordinates.md#translation-algorithm)|`0xFFB2_0150`|All 32 bits have particular purpose|
|[`NOC_ID_TRANSLATE_ROW_MASK`](Coordinates.md#translation-algorithm)|`0xFFB2_0154`|All 32 bits have particular purpose|
|[`DDR_COORD_TRANSLATE_TABLE_0`](Coordinates.md#translation-algorithm)|`0xFFB2_0158`|160-bit lookup table (plus 2 extra bits), split across 6x 32-bit registers|
|[`DDR_COORD_TRANSLATE_COL_SWAP`](Coordinates.md#translation-algorithm)|`0xFFB2_0170`|All 32 bits have particular purpose|
|`DEBUG_COUNTER_RESET`|`0xFFB2_0174`|Writing `1` to bit 4 clears [`CMD_BUF_OVFL`](#niu-request-fifos)|
|[`NIU_TRANS_COUNT_RTZ_CFG`](#niu_trans_count_rtz_cfg)|`0xFFB2_0178`|17 non-contiguous bits have particular purpose|
|[`NIU_TRANS_COUNT_RTZ_CLR`](#niu_trans_count_rtz_clr)|`0xFFB2_017C`|Zero bits of storage, writes instead clear bits of [`NIU_TRANS_COUNT_RTZ_SOURCE`](#niu_trans_count_rtz_source)|

### `NIU_CFG_0`

|First&nbsp;bit|#&nbsp;Bits|Contents|
|--:|--:|---|
|0|1|NIU clock gating enable; if set to `true`, the NIU's clock stops while the NIU is idle, and restarts when it has work to do|
|1|8|Reserved; software should preserve the values of these bits when modifying other bits (their reset value makes `NIU_CFG_0` read `0x0000_0004` after reset)|
|9|3|Error signal enables, one per [NIU error counter](#niu-error-counters): bit 9 for `NUM_MEM_PARITY_ERR`, bit 10 for `NUM_HEADER_1B_ERR`, bit 11 for `NUM_HEADER_2B_ERR`. While a bit is set and its counter is non-zero, the NIU signals that kind of error to its tile; in a Tensix tile, the signal can raise [hardware IRQ 3](../../TensixTile/PIC.md#hardware-irqs)|
|12|1|Tile clock disable; if set to `true`, then the tile attached to the NIU will be disabled (firmware will set this to `true` for fused-off tiles); see [tile clock disable](#tile-clock-disable)|
|13|1|Double store disable; has no effect in Tensix tiles and Ethernet tiles, but if set to `true` in other types of tile, the tile will ignore the `NOC_PACKET_TAG_HEADER_STORE` flag|
|14|1|Coordinate translation enable; if set to `true`, various other registers [define a coordinate translation scheme](Coordinates.md#coordinate-translation)|
|15|1|AXI subordinate enable; only has an effect in DRAM tiles, where it switches the NoC-visible address space between being GDDR-based and being RISCV/L1-based; while it is set, NoC accesses to the NIU security fence don't reach the fence (see [Security and Isolation at the System Level](../../SystemSecurity.md#on-chip-fences-are-not-an-isolation-boundary))<br/><br/>Either way, the NoC can't reach the DRAM tile's RISCV local data RAM (`0xFFB0_0000` to `0xFFB0_1FFF`).<br/><br/>:warning: Due to a hardware bug in Blackhole (BH-56), while this bit is set, NoC read requests that the DRAM tile itself initiates never receive their responses (its write requests work)|
|16|1|Request FIFO enable; see [NIU request FIFOs](#niu-request-fifos)|
|17|15|Available for general use|

#### Tile clock disable

In a Tensix tile, setting bit 12 of `NIU_CFG_0` stops the clock of the tile's RISCV cores, its Tensix coprocessor, its L1 and its NoC overlay. The NIUs and the router keep running: traffic passing through the tile's router is unaffected, and the NIUs' own registers (including `NIU_CFG_0`) can still be read and written over either NoC, so a NoC write that clears the bit turns the tile back on. Nothing is lost while the clock is off: L1 contents and the state of the RISCV cores and the coprocessor are kept, and once the bit is cleared the cores continue from where they stopped, with no reset needed.

That holds only if nothing addressed the tile while its clock was off. Any other access to such a tile, i.e. to its L1 or to its RISCV-side registers (e.g. `RISCV_DEBUG_REG_WALL_CLOCK_L`), is `UndefinedBehavior`: it is never answered (no response and no error), clearing the bit doesn't complete it, and the NIU it came through can stay stuck for later requests. A read of a RISCV-side register also holds the tile's one register path for both NoCs, after which the write that would clear the bit is never processed either. A broadcast whose rectangle includes the tile never completes, and its other recipients get only part of the data, with or without path reservation; since the broadcast opt-out masks ([`ROUTER_CFG_1`](#router_cfg_1), [`ROUTER_CFG_3`](#router_cfg_3)) work per column and per row, a tile whose clock is off has to be in an opted-out column or row, or outside every rectangle that is used. See also [Security and Isolation at the System Level](../../SystemSecurity.md).

### `ROUTER_CFG_0`

|First&nbsp;bit|#&nbsp;Bits|Contents|
|--:|--:|---|
|0|1|Router clock gating enable; if set to `true`, the router's clock stops while the router is idle, and restarts when it has work to do|
|1|18|Reserved; software should preserve the values of these bits when modifying other bits (their reset value makes `ROUTER_CFG_0` read `0x0000_5804` after reset)|
|19|13|Available for general use|

### `ROUTER_CFG_1`

|First&nbsp;bit|#&nbsp;Bits|Contents|
|--:|--:|---|
|0|17|Broadcast opt-out mask for columns|
|17|15|Available for general use|

Any given NIU will use one bit out of the first seventeen bits, based on its X coordinate. If that bit is set, then the NIU is opted-out from receiving broadcast packets. The same mask should be set at all NIUs (most of the time this is just a convenience for software, but at the PCI Express tile the entire mask needs to be accurate). Firmware will configure this mask such that only Tensix tiles receive broadcasts.

### `ROUTER_CFG_3`

|First&nbsp;bit|#&nbsp;Bits|Contents|
|--:|--:|---|
|0|12|Broadcast opt-out mask for rows|
|12|20|Available for general use|

Any given NIU will use one bit out of the first twelve bits, based on its Y coordinate. If that bit is set, then the NIU is opted-out from receiving broadcast packets. The same mask should be set at all NIUs (most of the time this is just a convenience for software, but at the PCI Express tile the entire mask needs to be accurate). Firmware will configure this mask such that only Tensix tiles receive broadcasts.

### `NOC_ID_LOGICAL`

|First&nbsp;bit|#&nbsp;Bits|Contents|
|--:|--:|---|
|0|6|NIU's X coordinate, in translated space|
|6|6|NIU's Y coordinate, in translated space|
|12|20|Available for general use|

Upon initial ASIC power-on, this register will contain the [X and Y coordinates](Coordinates.md) of the NIU, in NoC coordinate space (i.e. between `0` and `16` for X and between `0` and `11` for Y). When firmware configures the coordinate translation tables, firmware will also update this register to contain the preferred X and Y coordinates of the NIU [in translated space](Coordinates.md#coordinate-translation).

### `NIU_TRANS_COUNT_RTZ_CFG`

|First&nbsp;bit|#&nbsp;Bits|Name|Purpose|
|--:|--:|---|---|
|0|16|`NIU_TRANS_COUNT_RTZ_CFG_INT_ENABLE`|Bitmask of which [`NIU_TRANS_COUNT_RTZ_SOURCE`](#niu_trans_count_rtz_source) bits cause an IRQ (and hence, if enabled at the [PIC](../../TensixTile/PIC.md#blackhole), an interrupt). Bit `i` relates to bit `i` of `NIU_TRANS_COUNT_RTZ_SOURCE`, which relates to the `NIU_MST_REQS_OUTSTANDING_ID(i)` [counter](Counters.md).|
|16|12|Reserved|
|28|1|`NIU_TRANS_COUNT_RTZ_CFG_RC_DISABLE`|Controls the semantics of reading from [`NIU_TRANS_COUNT_RTZ_NUM`](#niu_trans_count_rtz_num).|
|29|3|Reserved|

### `NIU_TRANS_COUNT_RTZ_CLR`

Writing the value `X` to `NIU_TRANS_COUNT_RTZ_CLR` atomically performs `NIU_TRANS_COUNT_RTZ_SOURCE &= ~X`. In particular, software can clear [`NIU_TRANS_COUNT_RTZ_SOURCE`](#niu_trans_count_rtz_source) by reading from `NIU_TRANS_COUNT_RTZ_SOURCE` and then immediately writing the returned value to `NIU_TRANS_COUNT_RTZ_CLR`.

Reading from `NIU_TRANS_COUNT_RTZ_CLR` always returns zero.

## Interrupt status

Two read-only registers in the memory map are useful for handling [NIU interrupts](Interrupts.md). They are closely related to the read/write [`NIU_TRANS_COUNT_RTZ_CFG`](#niu_trans_count_rtz_cfg) register and the write-only [`NIU_TRANS_COUNT_RTZ_CLR`](#niu_trans_count_rtz_clr) register which live together elsewhere in the memory map.

|Name|Example Address|Purpose|
|---|---|---|
|[`NIU_TRANS_COUNT_RTZ_NUM`](#niu_trans_count_rtz_num)|`0xFFB2_0378`|Index of which counter caused an interrupt|
|[`NIU_TRANS_COUNT_RTZ_SOURCE`](#niu_trans_count_rtz_source)|`0xFFB2_037C`|Bitmask of which `NIU_MST_REQS_OUTSTANDING_ID` [counters](Counters.md) have had a positive-to-zero transition (bits are sticky until explicitly cleared)|

### `NIU_TRANS_COUNT_RTZ_SOURCE`

Writing to `NIU_TRANS_COUNT_RTZ_SOURCE` has no effect. Instead, hardware will set bit `i` of `NIU_TRANS_COUNT_RTZ_SOURCE` whenever the `NIU_MST_REQS_OUTSTANDING_ID(i)` [counter](Counters.md) changes from positive to zero. Regardless of what subsequently happens to `NIU_MST_REQS_OUTSTANDING_ID(i)`, bit `i` will remain set until software clears it, which it can do by either:
* Writing to [`NIU_TRANS_COUNT_RTZ_CLR`](#niu_trans_count_rtz_clr)
* Reading from `NIU_TRANS_COUNT_RTZ_NUM` (when the `NIU_TRANS_COUNT_RTZ_CFG_RC_DISABLE` bit of [`NIU_TRANS_COUNT_RTZ_CFG`](#niu_trans_count_rtz_cfg) is clear)

If `NIU_TRANS_COUNT_RTZ_SOURCE & NIU_TRANS_COUNT_RTZ_CFG_INT_ENABLE` is non-zero, the [PIC](../../TensixTile/PIC.md#blackhole)'s NoC NIU IRQ will be raised. See [NIU Interrupts](Interrupts.md) for a step-by-step walkthrough of setting this up.

### `NIU_TRANS_COUNT_RTZ_NUM`

If `NIU_TRANS_COUNT_RTZ_SOURCE & NIU_TRANS_COUNT_RTZ_CFG_INT_ENABLE` is non-zero, reading from `NIU_TRANS_COUNT_RTZ_NUM` will return the index of one of the bits set in that value. Otherwise, reading from `NIU_TRANS_COUNT_RTZ_NUM` will return zero.

Reading from `NIU_TRANS_COUNT_RTZ_NUM` triggers an additional side effect:
* If the `NIU_TRANS_COUNT_RTZ_CFG_RC_DISABLE` bit of [`NIU_TRANS_COUNT_RTZ_CFG`](#niu_trans_count_rtz_cfg) is clear: the bit in [`NIU_TRANS_COUNT_RTZ_SOURCE`](#niu_trans_count_rtz_source) corresponding to the returned value will be cleared.
* If the `NIU_TRANS_COUNT_RTZ_CFG_RC_DISABLE` bit of [`NIU_TRANS_COUNT_RTZ_CFG`](#niu_trans_count_rtz_cfg) is set: the bit in [`NIU_TRANS_COUNT_RTZ_SOURCE`](#niu_trans_count_rtz_source) corresponding to the returned value will be left unchanged, but the next read from `NIU_TRANS_COUNT_RTZ_NUM` might return a different bit index.

Writing to `NIU_TRANS_COUNT_RTZ_NUM` has no effect.
