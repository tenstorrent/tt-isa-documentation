# Tile counter remapper

This document describes Quasar.

Each of a Quasar tile's four Tensix coprocessors has 32 [tile counters](TensixCoprocessor/SyncUnit.md#tile-counters), and the tile's overlay holds a copy of counters 0 to 15 of each coprocessor, which the tile's data-movement cores use. The tile counter remapper sits between the two sides: every update of a tile counter, on either side, also goes to the remapper, which decides where it lands on the other side. By default an update lands on the same counter of the other side's copy, so the two copies of a counter agree; software can program pairs that send a counter's updates elsewhere instead.

## Clients

The remapper has eight clients, each one side of the crossing:

|Client `s`|What it is|Its counters `n`|
|---|---|---|
|0 to 3|The overlay's copy of Tensix coprocessor `s`'s counters|0 to 15|
|4 to 7|Tensix coprocessor `s - 4`'s own counters|0 to 31|

An update is a client `s`, a counter `n`, and `Update` and `Data` as for [`UpdateTileCounter`](TensixCoprocessor/SyncUnit.md#tile-counters) (1 resets the counter, 2 posts `Data` tiles, 3 acknowledges `Data` tiles, 4 sets the capacity to `Data`; 0, 5, 6 and 7 change nothing). Every update a coprocessor makes to its own counters goes to the remapper as client 4 + the coprocessor's number: a RISCV T core's store to its tile counter window, and the head of a `PUSH_TILES` or `POP_TILES` queue leaving it. So does every update the overlay makes to its copies, as client 0 to 3. An update the remapper delivers to a client is applied there as `UpdateTileCounter` is, and is not sent to the remapper again. An overlay copy takes the counter number of an update delivered to it modulo 16: an update of a coprocessor's counter 16 + i that crosses by default lands on the overlay copy's counter i.

The remapper turns one update into at most one delivery per client, `RemapDelivered[s]` below.

## Pairs

The remapper has 64 pairs, each with a left end (ClientL) and up to four right ends (ClientR 0 to 3), each end a client and a counter. Only an armed pair does anything; while it is armed, it claims the counters its ends name:
* Pairs 0 to 15 are one-to-four: a producer (ClientL) and one, two or four consumers (ClientR 0, ClientR 0 and 1, or ClientR 0 to 3). The producer's resets, posts and capacity land on every consumer. In group mode, the consumers' acknowledgements are held until every consumer has acknowledged, and then the least of them reaches the producer as one acknowledgement (see [Releases](#releases)); outside group mode they land nowhere.
* Pairs 16 to 63 are one-to-one: each end's updates land on the other end, whatever they are. With both ends on one client, ClientR 0's updates land on ClientL, and ClientL's updates land nowhere: neither do they cross to the other side. This keeps a coprocessor's counter 16 to 31 off the overlay copy's counter 0 to 15 that it would otherwise reach.

An update of a counter that no armed pair claims crosses by default, unless an armed pair claims the counter's copy on the other side: then it lands nowhere. A pair that claims one copy of a counter cuts the other copy off the crossing in both directions. The claims are tested on the counter number before the overlay copy takes it modulo 16, so an update of a coprocessor's counter 16 + i that no armed pair claims still lands on the overlay copy's counter i, even while an armed pair claims that counter i.

This page describes only pairs of these forms. It does not describe a one-to-four pair with other consumers, with ClientR as the producer (`clientl_is_producer` 0), sharing the tiles out (`distribute` 1), or with two ends on one client; a pair with an end on an overlay copy's counter 16 to 31; a one-to-one pair whose two ends are one counter; or two armed pairs naming one counter.

## Registers

The remapper's registers are among the tile's global registers, at the same addresses for the RISCV T cores and the data-movement cores. Word `a` (byte offset `a` from `0x0184_2000`) is:

|Byte offset `a`|Register|
|---|---|
|`8 * p`, `p` from 0 to 63|Pair `p`'s ClientR word|
|`8 * p + 4`, `p` from 0 to 63|Pair `p`'s ClientL word|
|`0x200`|`TC_REMAP_CONTROL_STATUS`|

|Word|Bits|Contents|
|---|---|---|
|ClientR|`8 * j + 2` to `8 * j`|ClientR `j`'s client, for `j` from 0 to 3|
|ClientR|`8 * j + 7` to `8 * j + 3`|ClientR `j`'s counter|
|ClientL|2 to 0|ClientL's client|
|ClientL|7 to 3|ClientL's counter|
|ClientL|8 + `j`|ClientR `j` is valid, for `j` from 0 to 3 (bit 8 arms the pair; bits 9 to 11 exist on pairs 0 to 15 only)|
|ClientL|12|`clientl_is_producer`|
|ClientL|13|Group mode|
|ClientL|14|`distribute`|
|ClientL|31 to 15|Read as zero, writes ignored|
|`TC_REMAP_CONTROL_STATUS`|0|The remapper is on|

Every word resets to zero: the remapper is off and no pair is armed. While the remapper is off, every update crosses by default. A load of a pair's word returns it as stored. The following are not described here: a load of `TC_REMAP_CONTROL_STATUS` (its bits 16 to 18 are error flags), an access to any other word, turning the remapper on or off while a pair is armed, a store that changes an armed pair (other than disarming it), a store to an armed pair's ClientR word, a store that disarms a pair and changes its other fields, setting bits 9 to 11 of a disarmed one-to-four pair's ClientL word without bit 8, and arming a pair while the remapper is off.

Software arms a pair (a store setting ClientL bit 8) once the remapper is on, while the pair's counters are idle, and disarms it (a store clearing bits 8 to 11 and keeping the rest) once they are idle again.

## Functional model

```c
bool RemapEnable;   // TC_REMAP_CONTROL_STATUS bit 0
struct RemapPair {
  uint32_t ClientR;
  uint15_t ClientL;
  bool Restarting;  // armed or reset by its producer, and not yet restarted (see Restarts)
};
RemapPair RemapPairs[64];
uint8_t RemapHeld[64];  // pair p's consumer j holds RemapHeld[4 * p + j] acknowledged tiles (pairs 0 to 15)
struct RemapDelivery {
  bool Valid;
  uint5_t Counter;
  uint3_t Op;  // the update, as UpdateTileCounter's
  uint16_t Data;
};
RemapDelivery RemapDelivered[8];  // what one update delivers to each client
```

The ends of a pair, and which armed pair claims a counter:

```c
bool RemapArmed(uint6_t p) {
  return RemapPairs[p].ClientL.Bit[8];
}

bool RemapRValid(uint6_t p, uint2_t j) {
  return RemapArmed(p) && (j == 0 || (p < 16 && RemapPairs[p].ClientL.Bit[8 + j]));
}

uint3_t RemapLClient(uint6_t p) {
  return RemapPairs[p].ClientL.Bits[2:0];
}

uint5_t RemapLCounter(uint6_t p) {
  return RemapPairs[p].ClientL.Bits[7:3];
}

uint3_t RemapRClient(uint6_t p, uint2_t j) {
  return RemapPairs[p].ClientR.Bits(8 * j, 3);
}

uint5_t RemapRCounter(uint6_t p, uint2_t j) {
  return RemapPairs[p].ClientR.Bits(8 * j + 3, 5);
}

bool RemapGroup(uint6_t p) {
  return RemapPairs[p].ClientL.Bit[13];
}

bool RemapNames(uint6_t p, uint3_t s, uint5_t n) {
  bool r = RemapArmed(p) && RemapLClient(p) == s && RemapLCounter(p) == n;
  for (unsigned j = 0; j < 4; ++j) {
    if (RemapRValid(p, j) && RemapRClient(p, j) == s && RemapRCounter(p, j) == n) {
      r = true;
    }
  }
  return r;
}

int8_t RemapClaim(uint3_t s, uint5_t n) {
  int8_t c = -1;
  for (unsigned p = 0; p < 64; ++p) {
    if (RemapNames(p, s, n)) {
      c = p;
    }
  }
  return c;
}

int8_t RemapConsumer(uint6_t p, uint3_t s, uint5_t n) {
  int8_t c = -1;
  for (unsigned j = 0; j < 4; ++j) {
    if (RemapRValid(p, j) && s == RemapRClient(p, j) && n == RemapRCounter(p, j)) {
      c = j;
    }
  }
  return c;
}
```

One update of client `s`'s counter `n` reaching the remapper:

```c
void RemapSend(uint3_t s, uint5_t n, uint3_t r, uint16_t data) {
  // An overlay copy (s < 4) sends counters 0 to 15 only
  uint3_t other = s ^ 4;
  int8_t c = RemapEnable ? RemapClaim(s, n) : -1;
  if (c >= 0) {
    RemapSendPair(c, s, n, r, data);
  } else {
    for (unsigned k = 0; k < 8; ++k) {
      RemapDelivered[k] = {.Valid = false, .Counter = 0, .Op = 0, .Data = 0};
    }
    if (!RemapEnable || RemapClaim(other, n) < 0) {
      RemapDelivered[other] = {.Valid = true, .Counter = n, .Op = r, .Data = data};
    }
  }
}

void RemapSendPair(uint6_t p, uint3_t s, uint5_t n, uint3_t r, uint16_t data) {
  for (unsigned k = 0; k < 8; ++k) {
    RemapDelivered[k] = {.Valid = false, .Counter = 0, .Op = 0, .Data = 0};
  }
  // See "Hardware bug: an update while a pair restarts" below
  if (RemapPairs[p].Restarting) {
    UndefinedBehavior(); // An update of a tile-counter remapper pair's counter while the pair restarts
  }
  if (p >= 16) {
    uint3_t a = RemapLClient(p);
    uint3_t b = RemapRClient(p, 0);
    if (s == b && n == RemapRCounter(p, 0)) {
      RemapDelivered[a] = {.Valid = true, .Counter = RemapLCounter(p), .Op = r, .Data = data};
    } else if (a != b) {
      RemapDelivered[b] = {.Valid = true, .Counter = RemapRCounter(p, 0), .Op = r, .Data = data};
    }
  } else if (s == RemapLClient(p) && n == RemapLCounter(p)) {
    // Current hardware never takes such an update: it and every later update from client s wait until the
    // pair is disarmed
    if (!(r in {1, 2, 4})) {
      UndefinedBehavior(); // A tile-counter remapper one-to-four producer's update other than a reset, post or capacity
    }
    // A release under way may reach the producer after the reset
    if (r == 1 && RemapReleasable(p) != 0) {
      UndefinedBehavior(); // A one-to-four producer's reset while its consumers hold a release
    }
    for (unsigned j = 0; j < 4; ++j) {
      if (RemapRValid(p, j)) {
        RemapDelivered[RemapRClient(p, j)] = {.Valid = true, .Counter = RemapRCounter(p, j), .Op = r, .Data = data};
      }
    }
    if (r == 1) {
      RemapClearHeld(p);
      RemapPairs[p].Restarting = true;
    }
  } else {
    int8_t j = RemapConsumer(p, s, n);
    if (j >= 0) {
      if (RemapGroup(p) && r == 3) {
        // Each consumer holds at most 255 tiles; whether it holds that much depends on when releases happen
        uint8_t h = RemapHeld[4 * p + j];
        if (data + h > 255) {
          UndefinedBehavior(); // A group consumer's acknowledgement takes what it holds past 255
        }
        RemapHeld[4 * p + j] = h + data.Bits[7:0];
      } else if (RemapGroup(p) && r in {1, 4}) {
        // Current hardware can drop other consumers' acknowledgements taken in the same cycle
        UndefinedBehavior(); // A group consumer's reset or capacity
      } else {
        NonContractualBehavior(); // A one-to-four consumer's update the pair does not pass on
      }
    }
  }
}
```

### Register stores and loads

```c
void RemapCsrWrite(uint10_t a, uint32_t data) {
  if (a == 512) {
    RemapCsrWriteControl(data);
  } else if (!a.Bit[2]) {
    RemapCsrWriteClientR(a.Bits[8:3], data);
  } else {
    RemapCsrWriteClientL(a.Bits[8:3], data.Bits[14:0]);
  }
}

void RemapCsrWriteControl(uint32_t data) {
  RemapEnable = data.Bit[0];
}

void RemapCsrWriteClientR(uint6_t p, uint32_t data) {
  RemapPairs[p].ClientR = data;
}

void RemapCsrWriteClientL(uint6_t p, uint15_t v) {
  if (RemapArmed(p)) {
    if (!v.Bit[8]) {
      // A release under way when the pair is disarmed may not reach the producer, or may reach it as 255
      if (RemapReleasable(p) != 0) {
        UndefinedBehavior(); // Disarming a tile-counter remapper group while its consumers hold a release
      }
      RemapPairs[p].ClientL = v;
      RemapClearHeld(p);
      RemapPairs[p].Restarting = false;
    }
  } else {
    RemapPairs[p].ClientL = v;
    if (v.Bit[8]) {
      RemapClearHeld(p);
      RemapPairs[p].Restarting = true;
    }
  }
}

uint32_t RemapCsrRead(uint10_t a) {
  uint6_t p = a.Bits[8:3];
  return !a.Bit[2] ? RemapPairs[p].ClientR : RemapPairs[p].ClientL;
}
```

### Releases

A group's consumers hold what they have acknowledged until every valid consumer holds something; then the least of what they hold reaches the producer as one acknowledgement, and each consumer holds that much less. When a release happens is timing: one may happen at any time `RemapReleasable(p)` is not zero, and its delivery to ClientL's client is `RemapRelease(p)`.

```c
uint8_t RemapGroupMin(uint4_t p) {
  uint8_t m = 0xff;
  for (unsigned j = 0; j < 4; ++j) {
    if (RemapRValid(p, j) && RemapHeld[4 * p + j] < m) {
      m = RemapHeld[4 * p + j];
    }
  }
  return m;
}

uint8_t RemapReleasable(uint6_t p) {
  return p < 16 ? (RemapArmed(p) && RemapGroup(p) ? RemapGroupMin(p) : 0) : 0;
}

void RemapClearHeld(uint6_t p) {
  if (p < 16) {
    for (unsigned j = 0; j < 4; ++j) {
      RemapHeld[4 * p + j] = 0;
    }
  }
}

RemapDelivery RemapRelease(uint4_t p) {
  uint8_t m = RemapReleasable(p);
  // Called only when m != 0
  for (unsigned j = 0; j < 4; ++j) {
    if (RemapRValid(p, j)) {
      RemapHeld[4 * p + j] -= m;
    }
  }
  return {.Valid = true, .Counter = RemapLCounter(p), .Op = 3, .Data = m};
}

void RemapRestart(uint6_t p) {
  RemapPairs[p].Restarting = false;
}
```

### Restarts

Arming a pair, and a reset of its producer's counter, restart the pair. `RemapRestart(p)` happens a few cycles after the arming store, or after the reset reaches the remapper; nothing shows software when. An update of one of the pair's counters that reaches the remapper while the pair restarts is `UndefinedBehavior` (see below).

## Hardware bug: an update while a pair restarts

When a one-to-four producer resets its counter (update 1), the pair restarts, and an update of the pair that reaches the remapper in the cycles just after the reset can be lost: it is delivered to no consumer, or it leaves the pair so that the producer's next update is delivered to no consumer. The window is a few cycles after the reset reaches the remapper, but the reset can wait at the remapper's input while the consumers' counters are busy, so no fixed delay after the reset store is enough. In particular, a producer that resets its counter and then sets its capacity at once can lose the capacity or the post after it.

The rule a program must keep, so that its updates stay out of the window: between a producer's reset of its counter and the producer's next update of that counter, the producer loads one of that counter's registers, and the data of that next update depends on the value loaded. For example, on a RISCV T core, with `a0` holding the address of counter `i`'s register 0:

```
sw   zero, 4(a0)    # reset (register 1)
lw   t0, 16(a0)     # load the capacity (register 4)
andi t0, t0, 0
add  t1, t1, t0     # the new capacity, now dependent on the load
sw   t1, 16(a0)     # set the capacity (register 4)
```

A data-movement core does the same with the overlay copy's registers. Arming is not known to be affected: software arms a pair while its counters are idle, before their first update.
