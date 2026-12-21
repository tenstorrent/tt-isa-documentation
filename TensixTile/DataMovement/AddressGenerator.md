# Address generator

This document describes Quasar.

Each of a Quasar tile's eight [data-movement cores](README.md) has two address generators in its RoCC unit: a read address generator, which works with the core's read command buffer, and a write address generator, which works with its write command buffer. An address generator has a source side and a destination side, which step independently. A side's address is its command buffer's `SRC_BASE` (the source side) or `DEST_BASE` (the destination side), plus offsets from three nested loops and a pending face increment. The core's RoCC instructions below step a side, read its address, or copy it into the command buffer's `SRC_ADDR` or `DEST_ADDR`.

## Registers

Each address generator has 25 registers of 64 bits. Register `r` of core `c`'s read address generator is at `0x0300_4400 + 0xC00 * c + 8 * r`, and of its write address generator at `0x0300_4600 + 0xC00 * c + 8 * r`, for `c` from 0 to 7: its low 32 bits at that address and its high 32 bits at the next word. Any data-movement core reaches them with 32-bit loads and stores, and a core also reaches its own generators' registers with the [register access instruction](#instructions).

|`r`|Register|Bits|
|---|---|---|
|0|`SRC_BANK_CURRENT`|7:0|
|1|`SRC_BANK_BASE`|7:0|
|2|`SRC_BANK_SIZE`|7:0|
|3|`SRC_BANK_SKIP`|7:0|
|4|`SRC_INNER_STRIDE`|63:0|
|5|`SRC_INNER_END`|63:0|
|6|`SRC_INNER_ADDRESS`|63:0|
|7|`SRC_OUTER_STRIDE`|63:0|
|8|`SRC_OUTER_END`|63:0|
|9|`SRC_OUTER_ADDRESS`|63:0|
|10|`SRC_FACE_SIZE`|63:0|
|11 to 21|`DEST_BANK_CURRENT` to `DEST_FACE_SIZE`, as 0 to 10 for the destination side|as 0 to 10|
|22|`SRC_GEN_ADDRESS` (read only)|63:0|
|23|`DEST_GEN_ADDRESS` (read only)|63:0|
|24|`MISC`: `bank_offset` (bits 5:0), `src_pending_base_inc` (6), `dest_pending_base_inc` (7), `src_bank_order` (9:8), `dst_bank_order` (11:10)|11:0|

Every register resets to zero. A store writes the register's bits; its other bits read as zero. A load of `SRC_GEN_ADDRESS` or `DEST_GEN_ADDRESS` returns the source or destination side's address, `AddrGenAddress` below. A store of zero to either changes nothing; a store of any other value to its low word is not described here, and a store to its high word changes nothing. A load of a word past `MISC` (byte offsets `0xC8` to `0x1FF`) is `UndefinedBehavior`.

## Instructions

A data-movement core drives its own address generators with RoCC instructions: custom-1 (opcode `0x2B`) with `funct7` from 0 to 31 for the read address generator and from 32 to 63 for the write address generator, `funct7 % 32` selecting the operation below. As for every [RoCC instruction](RoCC.md#instructions), `funct3` bit 2 says whether the instruction writes `rd`, bit 1 whether it reads `rs1`, and bit 0 whether it reads `rs2` (`.insn r 0x2B, funct3, funct7, rd, rs1, rs2`). Steps and copies use the generator's command buffer: the read command buffer for the read address generator, the write command buffer for the write address generator.

|`funct7 % 32`|Operation|
|---|---|
|0 to 24|Register access: with `rs1`, writes `rs1` to register `funct7 % 32`; with `rd`, returns that register's value from before the write.|
|25|`ADDR_GEN_BOTH`, with `rs1` and `rs2`: steps the source side `rs1` times and the destination side `rs2` times. With `rd`, returns the low 32 bits of the destination side's address before the steps in bits 63 to 32, and of the source side's in bits 31 to 0.|
|26|`ADDR_RESET`: with `rs1` (whatever its value), sets both sides' `BANK_CURRENT`, `INNER_ADDRESS`, `OUTER_ADDRESS` and pending face increments to zero and keeps the other registers; without `rs1`, sets every register to zero. Neither changes the command buffer's `SRC_BASE` or `DEST_BASE`.|
|27|`ADDR_PUSH_DEST`: writes the destination side's address to the command buffer's `DEST_ADDR`, then steps the destination side once, and with `rs1` another `rs1` times.|
|28|`ADDR_PUSH_SRC`: the same for the source side and `SRC_ADDR`.|
|29|`ADDR_PUSH_BOTH`, with `rs1` and `rs2`: `ADDR_PUSH_SRC` with `rs1` and `ADDR_PUSH_DEST` with `rs2`.|
|30|`ADDR_GEN_DEST`: with `rs1`, steps the destination side `rs1` times. With `rd`, returns the side's address before the steps; with `rd` and no `rs1`, it returns the address and steps nothing.|
|31|`ADDR_GEN_SRC`: the same for the source side.|

Other forms (other `funct3` values for an operation) are not described here.

## Functional model

A side of an address generator is these registers, side `d` being 0 for the source side and 1 for the destination side:

```c
struct AddrGenSide {
  uint8_t BANK_CURRENT;
  uint8_t BANK_BASE;
  uint8_t BANK_SIZE;
  uint8_t BANK_SKIP;
  uint64_t INNER_STRIDE;
  uint64_t INNER_END;
  uint64_t INNER_ADDRESS;
  uint64_t OUTER_STRIDE;
  uint64_t OUTER_END;
  uint64_t OUTER_ADDRESS;
  uint64_t FACE_SIZE;
  bool PendingBaseInc;   // MISC bit 6 (source side) or 7 (destination side)
  uint2_t BankOrder;     // MISC bits 9:8 (source side) or 11:10 (destination side)
  uint6_t BankOffset;    // MISC bits 5:0, shared by the two sides
};
```

`BANK_CURRENT` to `FACE_SIZE` are registers `11 * d` to `11 * d + 10`; the side's base is the command buffer's `SRC_BASE` (`d` = 0) or `DEST_BASE` (`d` = 1), of the read command buffer for the read address generator and of the write command buffer for the write address generator.

The side's address:

```c
uint64_t AddrGenAddress(AddrGenSide g, uint64_t base) {
  uint64_t face = g.PendingBaseInc ? g.FACE_SIZE : 0;
  uint64_t bank = g.BANK_BASE + g.BANK_CURRENT;
  return base + face + (bank << g.BankOffset) + (g.INNER_ADDRESS + g.OUTER_ADDRESS);
}
```

A step advances three nested loops, innermost first in the order `BankOrder` selects: the inner loop (`INNER_ADDRESS` by `INNER_STRIDE` up to `INNER_END`), the outer loop (`OUTER_ADDRESS` by `OUTER_STRIDE` up to `OUTER_END`) and the bank loop (`BANK_CURRENT` by `BANK_SKIP`, over `BANK_SIZE` banks). A loop with a stride (or `BANK_SKIP`) of zero is off and passes every step on to the next loop; an `END` of zero never wraps. When the outermost loop wraps too, a nonzero `FACE_SIZE` sets `PendingBaseInc`, and the next step adds `FACE_SIZE` to the base:

```c
bool AddrGenLoopWraps(uint64_t v, uint64_t stride, uint64_t limit) {
  return stride == 0 || (limit != 0 && v + stride >= limit);
}

uint64_t AddrGenLoopNext(uint64_t v, uint64_t stride, uint64_t limit) {
  return stride == 0 ? v : limit != 0 && v + stride >= limit ? 0 : v + stride;
}

bool AddrGenBankWraps(AddrGenSide g) {
  uint8_t c = g.BANK_CURRENT + g.BANK_SKIP;
  return g.BANK_SKIP == 0 || c >= g.BANK_SIZE;
}

uint8_t AddrGenBankNext(AddrGenSide g) {
  uint8_t c = g.BANK_CURRENT + g.BANK_SKIP;
  uint8_t wrapped = !g.BANK_SKIP.Bit[7] ? c - g.BANK_SIZE : c + g.BANK_SIZE;
  return g.BANK_SKIP == 0 ? g.BANK_CURRENT : c < g.BANK_SIZE ? c : wrapped;
}

uint64_t AddrGenStepBase(AddrGenSide g, uint64_t base) {
  return g.PendingBaseInc ? base + g.FACE_SIZE : base;
}

AddrGenSide AddrGenStep(AddrGenSide g) {
  AddrGenSide h = g;
  bool carry = true;
  bool wi = AddrGenLoopWraps(g.INNER_ADDRESS, g.INNER_STRIDE, g.INNER_END);
  bool wo = AddrGenLoopWraps(g.OUTER_ADDRESS, g.OUTER_STRIDE, g.OUTER_END);
  bool wb = AddrGenBankWraps(g);
  if (g.BankOrder == 2) {
    h.INNER_ADDRESS = AddrGenLoopNext(g.INNER_ADDRESS, g.INNER_STRIDE, g.INNER_END);
    if (wi) {
      h.OUTER_ADDRESS = AddrGenLoopNext(g.OUTER_ADDRESS, g.OUTER_STRIDE, g.OUTER_END);
    }
    if (wi && wo) {
      h.BANK_CURRENT = AddrGenBankNext(g);
    }
    carry = wi && wo && wb;
  } else if (g.BankOrder == 1) {
    h.INNER_ADDRESS = AddrGenLoopNext(g.INNER_ADDRESS, g.INNER_STRIDE, g.INNER_END);
    if (wi) {
      h.BANK_CURRENT = AddrGenBankNext(g);
    }
    if (wi && wb) {
      h.OUTER_ADDRESS = AddrGenLoopNext(g.OUTER_ADDRESS, g.OUTER_STRIDE, g.OUTER_END);
    }
    carry = wi && wb && wo;
  } else {
    h.BANK_CURRENT = AddrGenBankNext(g);
    if (wb) {
      h.INNER_ADDRESS = AddrGenLoopNext(g.INNER_ADDRESS, g.INNER_STRIDE, g.INNER_END);
    }
    if (wb && wi) {
      h.OUTER_ADDRESS = AddrGenLoopNext(g.OUTER_ADDRESS, g.OUTER_STRIDE, g.OUTER_END);
    }
    carry = wb && wi && wo;
  }
  h.PendingBaseInc = carry && g.FACE_SIZE != 0;
  return h;
}
```

One step of a side sets its base to `AddrGenStepBase(g, base)`, and its `BANK_CURRENT`, `INNER_ADDRESS`, `OUTER_ADDRESS` and pending bit in `MISC` to those of `AddrGenStep(g)`, `g` being the side before the step. An instruction with a step count of 1 takes one step; one with a larger count takes as many, with the [hardware bug](#hardware-bug-steps-in-consecutive-cycles) below.

## Hardware bug: steps in consecutive cycles

A step that takes a side's face increment (a step taken with `PendingBaseInc` set) clears `PendingBaseInc` at once, but its new base, `AddrGenStepBase(g, base)`, reaches the command buffer only two cycles later. Until then, the side's address is computed from the old base without the face increment.

An instruction that steps a side two or more times takes its steps in consecutive cycles, so a step right after one that took the face increment adds `FACE_SIZE` to the old base again. The side's `BANK_CURRENT`, `INNER_ADDRESS`, `OUTER_ADDRESS` and pending bit end as that many single steps leave them, but its base ends as `AddrGenBurstBase` gives, `count` being the instruction's number of steps of that side (for `ADDR_PUSH_SRC` with `rs1`, 1 + `rs1`):

```c
uint64_t AddrGenBurstBase(AddrGenSide side, uint64_t b, uint64_t count) {
  AddrGenSide g = side;
  uint64_t base = b;
  bool landing = false;
  uint64_t landed = 0;
  for (unsigned t = 0; t < count; ++t) {
    bool next = g.PendingBaseInc;
    uint64_t next_base = AddrGenStepBase(g, base);
    g = AddrGenStep(g);
    if (landing) {
      base = landed;
    }
    landing = next;
    landed = next_base;
  }
  if (landing) {
    base = landed;
  }
  return base;
}
```

So with every step a face crossing (all three loops off and `FACE_SIZE` nonzero), `count` steps in one instruction from base `B` leave the base at `B + FACE_SIZE * (count / 2)` and the side's address at `B + FACE_SIZE * (count / 2 + 1)`, where `count` instructions of one step each, each followed by a `fence`, leave them at `B + FACE_SIZE * (count - 1)` and `B + FACE_SIZE * count`.

Between instructions it is a matter of timing: an instruction that steps a side, or returns or pushes its address, or a load of its `SRC_GEN_ADDRESS` or `DEST_GEN_ADDRESS`, soon after an instruction whose last step took that side's face increment can use the old base. The address it returns, pushes or loads is then `UnpredictableValue`, and if it steps the side, so are the side's base and address afterwards. A `fence` waits for the core's earlier address generator instructions to finish, their base writes included.

To avoid both, software that sets a nonzero `FACE_SIZE` gives each instruction at most one step of a side, and puts a `fence` after each instruction that steps a side, before the next instruction or load that steps that side or reads its address.
