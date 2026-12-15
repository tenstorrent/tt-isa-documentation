# NoC (Network on Chip)

Each NoC transaction consists of one or more packets. Each packet consists of one or more flits (exactly one header flit, followed by up to 256 data flits). Each flit consists of exactly 256 bits (32 bytes) on Wormhole, or 512 bits (64 bytes) on Blackhole.

Each NoC is a 2D torus of NoC routers and NIUs (NoC interface units). Packets initiate at an NIU, and terminate at an NIU, with routers moving packets between NIUs. The 2D torus is usually visualized as a 2D grid, where the left/right and top/bottom edges are connected to each other. NoC #0 is usually visualized as:

![](../../Diagrams/Out/NoC_0.svg)

On Blackhole:

![](../../Diagrams/Out/NoC_BH_0.svg)

NoC #1 connects the same set of tiles, but is physically separate from NoC #0, and flows in the opposite direction. It is usually visualized as:

![](../../Diagrams/Out/NoC_1.svg)

On Blackhole:

![](../../Diagrams/Out/NoC_BH_1.svg)

In [Tensix tiles](../../TensixTile/README.md) and Ethernet tiles, the NIU's data paths are connected to [the address space](../../TensixTile/BabyRISCV/README.md#memory-map) of the tile, and the NIU's control paths are [exposed as MMIO registers](MemoryMap.md) ([Blackhole](../../BlackholeA0/NoC/MemoryMap.md)) allowing the RISCV cores to initiate and monitor NoC transactions. The NoC overlay in these tiles can also initiate transactions (along with being informed of particular arriving write requests).

On Wormhole, in DRAM tiles, the NIU's data paths are connected to 2 GiB of GDDR6. Each 2 GiB of GDDR6 has six NIUs attached to it (three per NoC), and all six of the NIUs can access the entire 2 GiB. There are no control paths allowing the NIUs in DRAM tiles to initiate transactions; they exclusively respond as part of transactions initiated elsewhere.

On Blackhole, in DRAM tiles, the NIU's data paths are primarily connected to 4 GiB of GDDR6. These tiles also contain one baby RISCV core and a little piece of L1 for said core to use (as in Tensix tiles, "L1" is a misnomer here; this a plain RAM rather than any kind of cache). Each DRAM tile has its own RISCV core and L1, whereas the same 4 GiB of GDDR6 is common across groups of three DRAM tiles.

Due to a hardware bug in Blackhole (BH-35), the NoC can't reach the top 16 MiB of each 4 GiB of GDDR6: a NoC address in a DRAM tile whose bits 31:24 are all ones (`0xFF00_0000` to `0xFFFF_FFFF`, whatever bits 63:32 hold) goes to the tile's own registers, the [NIU registers](../../BlackholeA0/NoC/MemoryMap.md) at `0xFFB2_0000` and `0xFFB3_0000` among them, rather than to GDDR6. So only the low 4080 MiB of each 4 GiB is usable over the NoC ([PCI Express TLBs](../../BlackholeA0/PCIExpressTile/HostToDeviceTLBs.md) included), and software should not write into that top 16 MiB except to the registers documented there.

The PCI Express tile provides two-way translation between NoC transactions and PCIe transactions. In the host-to-device direction, a host-initiated PCIe transaction is first translated to an AXI transaction, which is then translated to a NoC transaction. In the device-to-host direction, a NoC transaction is translated to one or more AXI transactions (to satisfy the maximum transaction size constraint of AXI, and to ensure that AXI transaction addresses do not cross a 4K boundary), and then each AXI transaction is translated to one or more PCIe transactions (for example to satisfy the maximum transaction size constraint of PCIe). Software should generally expect that requests larger than 128 bytes are likely to end up as multiple PCIe transactions.

On Blackhole, in L2CPU tiles, the NIU setup is similar in nature to that of PCI Express tiles: the x280-to-NoC direction allows chunks of the NoC to be mapped into the address space seen by the RV64 code running on the x280 cores, and the NoC-to-x280 direction allows requests from outside the tile to interact with [the address space](../../BlackholeA0/L2CPUTile/MemoryMap.md) as seen by the x280 cores.

On Wormhole, the NIU in the ARC tile is connected to the ARC processor; on Blackhole, the NIUs in the ARC tile are connected to the ARC processor, and the NIUs in the Security tile are connected to the security processor. Customer software is unlikely to need to communicate with these NIUs.

Some coordinates in the 2D torus are "empty" tiles: these tiles still contain a router and an NIU, but the only things in the address space of the NIU are the control and status registers of the NIU itself. Customer software is unlikely to need to communicate with these NIUs.

There are various types of request packet:
* **Read**: Contiguous span of data from receiver's address space delivered back to (usually) initiator's address space
* **Write**: Data comes from initiator's address space or 32b immediate, is written to receiver's address space
  * On Wormhole, when length ≤ 16 bytes:
    * Can write any arbitrary subset of the 16 bytes (otherwise needs to be contiguous span)
    * Data can be 32b immediate (broadcasted 4 times to form 16 bytes, then arbitrary subset of the 16 actually written)
  * On Wormhole, when length ≤ 32 bytes:
    * Can write any arbitrary subset of the 32 bytes (otherwise needs to be contiguous span)
  * On Blackhole, when length is 4 bytes and target is an MMIO address in a Tensix or Ethernet tile: data can be 32b immediate
  * On Blackhole, when length ≤ 64 bytes: can write any arbitrary subset of the 64 bytes (otherwise needs to be contiguous span)
  * Optionally posted (i.e. receiver does _not_ send an acknowledgement packet in response once the write completes)
    * Optionally with first 128b of data stored to two separate addresses in receiver's L1
  * Optionally broadcast to a rectangle of multiple receivers (see [broadcast receivers](#broadcast-receivers) for which tiles in the rectangle receive)
  * Optionally have NoC overlay in receiver tile(s) notified of the write
* [**Atomic**](Atomics.md): Data is 32b immediate or two 4b immediates, acting on 128b in receiver's [L1](../../TensixTile/L1.md#atomics), 32b result delivered back to (usually) initiator's L1
  * Optionally posted (i.e. receiver does _not_ send a response packet containing acknowledgement and 32b of data)
  * Optionally broadcast to a rectangle of multiple receivers (see [broadcast receivers](#broadcast-receivers) for which tiles in the rectangle receive)

NoC hardware ensures deadlock freedom for most common types of transaction; however, software becomes partially responsible for this when certain advanced features are used:
  * Transactions containing more than one request packet (c.f. `NOC_CMD_VC_LINKED`)
  * Broadcast _without_ path reservations (c.f. `NOC_CMD_PATH_RESERVE`)
  * Arbitration priorities other than `0` (c.f. `NOC_CMD_ARB_PRIORITY`)

> [!TIP]
> Compared to Wormhole, some of the major upgrades to the NoC in Blackhole are: higher clock speed (1 GHz → 1.35 GHz), doubling of bandwidth per clock cycle (256 bits per flit → 512 bits per flit), and widening of addresses (36 bits → 64 bits). An unfortunate regression means that `NOC_CMD_WR_INLINE` can no longer safely be used to write to L1 addresses.

## Broadcast receivers

On Wormhole, broadcast receivers can only be Tensix tiles. On Blackhole:

A broadcast's rectangle can include tiles of any type. Each router decides, for the tile it is attached to, whether to pass the broadcast to that tile's NIU: it does not if the tile's X coordinate is set in that router's [`ROUTER_CFG_1`](../../BlackholeA0/NoC/MemoryMap.md#router_cfg_1) or its Y coordinate in that router's [`ROUTER_CFG_3`](../../BlackholeA0/NoC/MemoryMap.md#router_cfg_3) (coordinates in that NoC's own coordinate space). A tile that is opted out in this way neither writes the data nor sends an acknowledgement, and the broadcast completes without it; its router still forwards the broadcast through the tile, so the broadcast's tree, and with `NOC_CMD_PATH_RESERVE` its path reservation, still covers it. The initiating tile's own copy (`NOC_CMD_BRCST_SRC_INCLUDE`) turns back inside its NIU without passing its router, so that tile receives it whatever its own router's masks hold. Separately, [`NOC_BRCST_EXCLUDE`](../../BlackholeA0/NoC/MemoryMap.md#noc_brcst_exclude) can leave tiles of the rectangle out, a strided pattern or a quadrant, the initiating tile's copy included. A tile in the rectangle that is not opted out receives the broadcast whatever kind of tile it is: with the masks cleared, a DRAM tile in the rectangle writes the data to GDDR6 and, for a non-posted broadcast, acknowledges it.

Firmware sets the same masks at every router on both NoCs so that only Tensix tiles receive broadcasts: the DRAM columns and the column of the L2CPU, security and ARC tiles, the Ethernet row and the PCI Express row, and every fused-off (harvested) Tensix column. Firmware also turns a fused-off Tensix tile's clock off ([`NIU_CFG_0`](../../BlackholeA0/NoC/MemoryMap.md#niu_cfg_0) bit 12). A tile whose clock is off but which is not opted out stalls any broadcast whose rectangle holds it: every recipient gets part of the data and the broadcast never completes, with or without path reservation. So a rectangle may span DRAM, L2CPU, Ethernet, PCI Express and fused-off columns as long as their mask bits stay set, and software that changes these masks must keep them set.

With coordinate translation enabled, fused-off Tensix columns are moved to the end of the translated range, but a rectangle is a range of NoC coordinates, so one that spans translated columns either side of a fused-off column still covers that column on the die; the masks are what keep it silent.

The number of tiles that receive a non-posted broadcast is the number of acknowledgements it returns, which is what software must count to know it has completed: see [counters](Counters.md#broadcast-write-requests). Broadcasts with `NOC_CMD_PATH_RESERVE` have a further rule: while one is in flight, it must be the only broadcast passing through each router of its tree on that NoC (see the warning at [`NOC_CMD_PATH_RESERVE`](../../BlackholeA0/NoC/MemoryMap.md#noc_ctrl)).

### Broadcasts from PCI Express, L2CPU, DRAM and ARC tiles

Due to a hardware bug in Blackhole (BH-89), a broadcast write that enters the NoC through the AXI bridge of a PCI Express, L2CPU, DRAM or ARC tile (for example through a [PCI Express TLB](../../BlackholeA0/PCIExpressTile/HostToDeviceTLBs.md) or an [L2CPU TLB window](../../BlackholeA0/L2CPUTile/TLBWindows.md)) must not have that tile inside its rectangle: if it does, the receivers can be written zeros instead of the data, with no error and no hang. Software should split such a broadcast into rectangles that leave the sender out. Broadcasts made by Tensix and Ethernet tiles are not affected.

## Virtual channels

When a packet traverses between two routers (or between a router and an NIU), it is assigned a four-bit number called the virtual channel number. Once a packet has fully traversed the link in question, the virtual channel number is released and becomes available for a different packet to use (†). The four-bit number consists of one dateline bit, two class bits, and one buddy bit. A packet will traverse multiple hops as it gradually transits from the initiating NIU to the receiving NIU, and the virtual channel number can be different on each hop: the dateline bit always flips at certain statically predetermined points along the packet's route, the class bits always remain the same, and the buddy bit can change at each hop in response to network congestion (though for request packets, software can instead choose to have the buddy bit remain static, which gives stronger ordering guarantees at the cost of possibly increased latency). The two class bits have a statically determined purpose which is enforced by hardware:
* `0b00`: Unicast request packets (can use either class)
* `0b01`: Unicast request packets (can use either class)
* `0b10`: Broadcast request packets
* `0b11`: Response packets (always unicast, even when responding to a broadcast)

(†) Transactions containing more than one request packet are slightly special in this regard: the various request packets will each be assigned the same virtual channel number (per hop), and until all request packets have traversed the link in question, the virtual channel number (at that hop) remains reserved for exclusive use by subsequent request packets of the same transaction.

## Ordering

NoC transactions are fairly weakly ordered by default, but can be made stronger - see [NoC Ordering](Ordering.md) for details. If a NoC transaction is initiated by a baby RISCV core (using the MMIO interface: [Wormhole](MemoryMap.md), [Blackhole](../../BlackholeA0/NoC/MemoryMap.md)), then the transaction proceeds asynchronously to RISCV execution; RISCV code can inspect [counters](Counters.md) to determine when the transaction has completed, or on Blackhole use [interrupts](../../BlackholeA0/NoC/Interrupts.md) to be informed of completion.

## Performance

|Hop type|Throughput (per NoC)|Latency|
|---|---|--:|
|NIU to directly connected router|One flit (256 bits, or 512 on Blackhole) per cycle|~5 cycles|
|Router to neighbouring router|One flit (256 bits, or 512 on Blackhole) per cycle per axis|9 cycles|
|Router to directly connected NIU|One flit (256 bits, or 512 on Blackhole) per cycle|~5 cycles|

[Congestion](RoutingPaths.md#congestion) can negatively impact latency. If software uses the [`NOC_CMD_VC_LINKED` and/or `NOC_CMD_VC_STATIC`](MemoryMap.md#noc_ctrl) flags to enforce particular ordering, then throughput and latency can be negatively impacted: bandwidth might be available, but go unused, because the ordering flags are forcing packets to wait. If software uses the `NOC_CMD_PATH_RESERVE` flag on broadcasts, then the latency of broadcasts is increased, as all routers in the broadcast tree must inform the initiating tile that they're ready to receive the broadcast before any data can leave the initiating tile (if this reservation process fails, then the initiating tile will automatically try again, using randomized exponential backoff).

The amount of _useful_ throughput depends on the ratio of header flits to data flits; very short packets can use just a single header flit to transport 4 bytes of data, whereas very long packets use one header flit and 256 data flits to transport 8192 bytes of data (16384 on Blackhole).
