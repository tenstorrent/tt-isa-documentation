# Debug module

This document describes Quasar.

The tile's eight [data-movement cores](README.md) share one RISC-V debug module, of the RISC-V debug specification's version 0.13. A debugger reaches it through its debug module interface (DMI) registers, which every requester that reaches the overlay's registers (the data-movement cores, the RISCV T cores and the NoC) reaches at `0x0300_A000 + 4 * i` for DMI register `i`, from `0x0300_A000` to `0x0300_A103`. Halting, resuming and resetting cores, the abstract commands and the program buffer, and system bus accesses are not described here: this page describes what the registers hold.

## Activation

The module has an outer part, which is always active, and an inner part, which is active only while `DMCONTROL.dmactive` is set and the overlay has acknowledged it. The [cluster controller](ClusterController.md) carries the acknowledgement: its `debug_dmactive` (`0x0300_01C0`) reads `DMCONTROL.dmactive`, and software acknowledges it by setting `debug_dmactiveAck` (`0x0300_01C4`). Hence a debugger activates the module by storing 1 to `DMCONTROL`, setting `debug_dmactiveAck`, and then reading `DMCONTROL` until `dmactive` reads 1.

The outer part's registers are `DMCONTROL`, `HARTINFO`, `HAWINDOWSEL` and `HAWINDOW`. While the inner part is not active, a load of any other register returns zero and a store to it changes nothing, and `DMCONTROL.dmactive` reads 0, even after a store of 1 to it, until the acknowledgement.

A store that clears `dmactive` returns every register below to its reset value, including `DMCONTROL`'s other fields, `HAWINDOW` and the halt groups.

## Registers

|Address|DMI register|Register|Bits|Reset|
|---|---|---|---|---|
|`0x0300_A010` + 4 * `k`, `k` from 0 to 3|`0x04` + `k`|`DATA<k>`|31:0|0|
|`0x0300_A040`|`0x10`|`DMCONTROL`|`haltreq` (31), `resumereq` (30), `ackhavereset` (28), `hasel` (26), `hartsello` (18:16), `setresethaltreq` (3), `clrresethaltreq` (2), `ndmreset` (1), `dmactive` (0)|0|
|`0x0300_A044`|`0x11`|`DMSTATUS`|31:0|-|
|`0x0300_A048`|`0x12`|`HARTINFO`|None: reads 0|0|
|`0x0300_A04C`|`0x13`|`HALTSUM1`|31:0|-|
|`0x0300_A050`|`0x14`|`HAWINDOWSEL`|None: reads 0|0|
|`0x0300_A054`|`0x15`|`HAWINDOW`|7:0|0|
|`0x0300_A058`|`0x16`|`ABSTRACTCS`|`progbufsize` (28:24), `busy` (12), `cmderr` (10:8), `datacount` (3:0)|`0x1000_0004`|
|`0x0300_A05C`|`0x17`|`COMMAND`|`cmdtype` (31:24), `control` (23:0)|0|
|`0x0300_A060`|`0x18`|`ABSTRACTAUTO`|`autoexecprogbuf` (31:16), `autoexecdata` (3:0)|0|
|`0x0300_A080` + 4 * `k`, `k` from 0 to 15|`0x20` + `k`|`PROGBUF<k>`|31:0|0|
|`0x0300_A0C8`|`0x32`|`DMCS2`|`haltgroup` (2)|0|
|`0x0300_A0E0`|`0x38`|`SBCS`|`sbversion` (31:29), `sbbusyerror` (22), `sbbusy` (21), `sbreadonaddr` (20), `sbaccess` (19:17), `sbautoincrement` (16), `sbreadondata` (15), `sberror` (14:12), `sbasize` (11:5), `sbaccess128` to `sbaccess8` (4:0)|`0x2004_068F`|
|`0x0300_A0E4`|`0x39`|`SBADDRESS0`|31:0|0|
|`0x0300_A0E8`|`0x3A`|`SBADDRESS1`|31:0|0|
|`0x0300_A0F0`|`0x3C`|`SBDATA0`|31:0|0|
|`0x0300_A0F4`|`0x3D`|`SBDATA1`|31:0|0|
|`0x0300_A100`|`0x40`|`HALTSUM0`|31:0|-|

A word of the window that the table does not list reads as zero, and a store to it changes nothing.

Each register is a 32-bit word. A load or store at an address that is not a multiple of 4 is `UndefinedBehavior`. A store narrower than 32 bits to `DATA<k>` or `PROGBUF<k>` writes only the bytes it covers; to any other register, its effect is not described here.

* `DMCONTROL`: while `dmactive` is clear, a store changes `dmactive` alone. While it is set, a store also writes `hasel` and `hartsello`, which select one of the eight cores (`hartsello`) and, with `hasel` set, also the cores whose bits are set in `HAWINDOW`. A load returns `hasel`, `hartsello` and `dmactive` (as above); the other fields read 0. A store of 1 to `haltreq` (halt the selected cores), `resumereq` (resume them), `ndmreset` (reset the cores and the logic around them, but not the debug module), `setresethaltreq` or `clrresethaltreq` (set or clear their requests to halt out of reset) is not described further here. A store of 1 to `ackhavereset` clears the selected cores' `havereset`, which only `DMSTATUS` shows.
* `DMSTATUS`, `HALTSUM0` and `HALTSUM1` show the cores' halted, running and reset state, which is not described here.
* `HAWINDOW` holds one bit per core, bits 7 to 0, written only while `dmactive` is set.
* `ABSTRACTCS` reads `datacount` 4, `progbufsize` 16 and `cmderr`; storing 1s to bits 10 to 8 clears those bits of `cmderr`.
* `COMMAND` reads the value last stored. A store with `cmdtype` 0 (access register) while `cmderr` is 0 starts that command on the selected core, which is not described here. A store with any other `cmdtype` sets `cmderr` to 2 (not supported) and starts nothing, and with `cmderr` non-zero an access-register command starts nothing.
* `ABSTRACTAUTO`: a load of `DATA<k>` with bit `k` of `autoexecdata` set, a load of `PROGBUF<k>` with bit `k` of `autoexecprogbuf` set, or a store to either that writes its byte 0, does what a store of `COMMAND`'s current value does, except that with `cmderr` non-zero an access-register command the module can't run (`transfer` set, and `aarsize` neither 2 nor 3 or `regno` outside `0x1000` to `0x101F`) also sets `cmderr` to 2.
* `DMCS2`: there are two halt groups, 0 and 1. A store with `hgwrite` (bit 1) set, `hgselect` (bit 0) clear and `haltgroup` (bits 6 to 2) below 2 puts the selected cores in halt group `haltgroup`. A load returns, in bit 2, the halt group of the core that `hartsello` selects; its other bits read 0. What halt groups do is not described here.
* `SBCS` reads `sbversion` 1, `sbasize` 52, and `sbaccess8` to `sbaccess64` set. `sbaccess`, `sbreadonaddr`, `sbautoincrement` and `sbreadondata` hold what is stored, and storing 1s to `sberror` or `sbbusyerror` clears those bits. `SBADDRESS0`, `SBADDRESS1` and `SBDATA1` hold what is stored. A store to `SBDATA0`, a load of `SBDATA0` with `sbreadondata` set, or a store to `SBADDRESS0` with `sbreadonaddr` set starts a system bus access, which is not described here.

## The cores' side

A core in debug mode runs from the module's own window at `0x0401_1000` to `0x0401_1FFF` in the [memory map](README.md#memory-map), which is not described here. A load or store to that window by a core that is not in debug mode is refused with an access fault.
