# `SrcS`

On Quasar, `SrcS` is a third source register file, which carries data from L1 through the Vector Unit (SFPU) and back: Unpacker 2 writes it, the Vector Unit reads and writes it, and Packer 1 reads it. It is not an operand of the Matrix Unit (FPU).

Wormhole and Blackhole do not have `SrcS`.

## State

```c
uint16_t SrcSBits[TTArchitecture == Quasar ? 2 : 0][24][16]; // [Bank][Row][Column]

struct {
  uint8_t FormatRecord = FP32;  // The register format of the unpack that last handed the bank over
  bool DataValid = false;       // Unpacker 2 has filled the bank; the Vector Unit may read it
  bool PackReady = false;       // The Vector Unit has finished writing the bank; Packer 1 may read it
  bool VectorWriteReady = true; // Packer 1 has finished reading the bank; the Vector Unit may write it
} SrcSBanks[TTArchitecture == Quasar ? 2 : 0];

struct {
  uint1_t Bank = 0;
} SrcSClients[TTArchitecture == Quasar ? 4 : 0]; // 0: Unpacker 2, 1: Vector Unit reads, 2: Vector Unit writes, 3: Packer 1
```

Each bank is 24 rows of 16 datums of 16 bits, in [`Dst`](Dst.md)'s 16-bit layouts. A bank can also be viewed as 12 rows of 32-bit datums, in `Dst`'s 32-bit layouts: the high 16 bits of 32-bit row `r` are 16-bit row `8 * (r / 4) + r % 4`, and its low 16 bits are the 16-bit row four rows on. `FormatRecord` is an 8-bit [format code](BufferDescriptors.md#format-codes): an unpack to `SrcS` with `SetDatValid` records its register format in the bank it hands over (an `UNPACR_NOP` or `SETDVALID` hand-over records none).

Each client accesses the bank its `Bank` names: Unpacker 2's writes, the Vector Unit's reads ([`SFPLOAD`](SFPLOAD.md) with bit 10 of `Imm11` set) and its writes ([`SFPSTORE`](SFPSTORE.md) likewise), and Packer 1's reads. An access of a 16-bit row 24 or above, or a 32-bit row 12 or above, is `UndefinedBehavior`.

## Hand-off

The banks go round from Unpacker 2 to the Vector Unit to Packer 1 and back. Each client waits for its bank to be ready, and then works on it until it hands the bank on. Each box below names the flag its client waits for, and each arrow is a hand-off with what it sets, after which the client moves on to its other bank:

![](../../Diagrams/Out/SrcS_HandOff.svg)

In the model:

```c
// Unpacker 2 has filled its bank: an unpack to SrcS with SetDatValid, or UNPACR_NOP or SETDVALID handing
// over Unpacker 2's bank.
void SrcSUnpackerDone() {
  SrcSBanks[SrcSClients[0].Bank].DataValid = true;
  SrcSClients[0].Bank ^= 1;
}

// The Vector Unit has finished reading its bank: an SFPLOAD from SrcS with its done bit, or SFPNOP's SrcSReadDone.
void SrcSVectorReadDone() {
  SrcSBanks[SrcSClients[1].Bank].DataValid = false;
  SrcSClients[1].Bank ^= 1;
}

// The Vector Unit has finished writing its bank: an SFPSTORE to SrcS with its done bit, or SFPNOP's SrcSWriteDone.
void SrcSVectorWriteDone() {
  SrcSBanks[SrcSClients[2].Bank].VectorWriteReady = false;
  SrcSBanks[SrcSClients[2].Bank].PackReady = true;
  SrcSClients[2].Bank ^= 1;
}

// Packer 1 has finished reading its bank: a pack by Packer 1 with ClrDatValid, or CLEARDVALID giving it back.
void SrcSPackerDone() {
  SrcSBanks[SrcSClients[3].Bank].PackReady = false;
  SrcSBanks[SrcSClients[3].Bank].VectorWriteReady = true;
  SrcSClients[3].Bank ^= 1;
}
```

The waits: an unpack by Unpacker 2 waits until its bank's `DataValid` is `false`, a Vector Unit read of `SrcS` until its bank's `DataValid` is `true`, a Vector Unit write of `SrcS` until its bank's `VectorWriteReady` is `true`, and a pack by Packer 1 until its bank's `PackReady` is `true`. A wait of Unpacker 2 or Packer 1 does not hold the issuing thread: the instruction waits in its unpacker or packer, which takes a few such instructions in order, and the thread goes on. [`SFPNOP`](SFPNOP.md)'s hand-offs never wait. The conditions C11, C12 and C15 of [`STALLWAIT`](STALLWAIT.md) wait for these banks. `SrcS` accesses take no part in `Dst`'s data-valid scheme. Turning these waits off (a chicken bit in the debug registers) is `UnsupportedFunctionality`.

Two instructions act on the scheme directly: [`CLEARDVALID`](CLEARDVALID.md) can drop the bank Unpacker 2 handed over last and give Packer 1's bank back to the Vector Unit, and [`SETDVALID`](SETDVALID.md) can hand over Unpacker 2's bank or give Packer 1 its bank. Either of them acting on `SrcS` while Unpacker 2 or Packer 1 holds instructions waiting for a bank is `UnsupportedFunctionality`.

## Ordering

The hand-off orders Unpacker 2 and Packer 1 only through the Vector Unit: Unpacker 2 can fill a bank again as soon as the Vector Unit has read it, while Packer 1 still has a pack of that bank to do. So when a pack and an unpack touch the same `SrcS` datums (which needs Packer 1 to read the rows Unpacker 2 writes), and nothing orders them, which datums the pack reads from before the unpack and which from after depends on timing; this is `UndefinedBehavior`, as is an unpack that writes datums a pack issued before it is still to read. A [`STALLWAIT`](STALLWAIT.md) on the earlier engine whose block mask holds the later instruction, in the thread of the later instruction (condition C3, which waits for Unpacker 2, with B2 or B0 in the block mask before the pack; condition C5, which waits for Packer 1, with B3 or B0 before the unpack), orders them, but only behind instructions that thread issued itself.

Each bank's 24 rows are three groups of eight, and each group has one write port, which Unpacker 2 and the Vector Unit share. When both write the same group of the same bank in the same cycle, the Vector Unit's write is lost. An unpack from an L1 format of 8 bits or fewer per datum also takes the port of the group holding the four rows after each row it writes. Nothing in the hand-off keeps them apart, since Unpacker 2 can refill a bank while the Vector Unit still writes it, so a Vector Unit write into a group Unpacker 2 has written since the Vector Unit last took the bank, or an unpack into a group the Vector Unit has written since it last handed the bank on, with nothing ordering the two, is `UndefinedBehavior`. A `STALLWAIT` on condition C3 with B8 in the block mask before the Vector Unit's writes, or on condition C18 with B3 or B0 before the unpack, avoids it for instructions of its own thread.
