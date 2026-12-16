# `RV_WRCFG` (Write thread-agnostic backend configuration from GPRs)

**Summary:** On Quasar, writes up to 32 bits of thread-agnostic backend configuration, or up to 64 bits to two adjacent configuration words, taking the configuration index and the data from GPRs of the TRISC that pushes it, under a byte mask. Quasar has a single configuration state, so `RV_WRCFG` always writes `Config[0]`.

Wormhole and Blackhole do not have this instruction.

**Backend execution unit:** [Configuration Unit](ConfigurationUnit.md)

## Syntax

```c
TT_RV_WRCFG(/* u8 */ ByteMask, /* bool */ Write64b, /* u5 */ RegIdx2, /* u5 */ RegIdx1, /* u5 */ RegIdx0)
```

The macro's names for the three register fields, `index_of_reg_containing_cfg_index` (`RegIdx2`), `index_of_reg_containing_wrdata_msbs` (`RegIdx1`) and `index_of_reg_containing_wrdata_lsbs` (`RegIdx0`), do not match what the hardware does with them: the configuration index comes from the GPR `RegIdx0` names, and the low data word from the GPR `RegIdx2` names.

## Encoding

![](../../Diagrams/Out/Bits32_RV_WRCFG.svg)

`RegIdx0`, `RegIdx1` and `RegIdx2` name GPRs of the TRISC that pushes the instruction, and the instruction carries their values, as they were when it was pushed, to the Configuration Unit. Only an instruction pushed in the first word of a TRISC store with the custom encoding carries them: one pushed any other way, or emitted by the MOP Expander or the Replay Expander, has no operands of its own, and is `UndefinedBehavior`. The model below takes the instruction from these three:

```c
uint32_t Operand0; // GPR RegIdx0: the configuration index, in bits 10 through 0
uint32_t Operand1; // GPR RegIdx1: the data for the second word, with Write64b
uint32_t Operand2; // GPR RegIdx2: the data for the first word
```

## Functional model

```c
uint11_t Index = Operand0 & 0x7ff; // Higher bits are ignored
if (Write64b) {
  Index &= ~1;
  if (Index + 1 >= CFG_STATE_SIZE * 4) {
    UnsupportedFunctionality();
  }
  RvWriteConfigWord(Index, Operand2, ByteMask & 0xf);
  RvWriteConfigWord(Index + 1, Operand1, ByteMask >> 4);
} else {
  if (Index >= CFG_STATE_SIZE * 4) {
    UnsupportedFunctionality();
  }
  RvWriteConfigWord(Index, Operand2, ByteMask & 0xf); // ByteMask bits 7 through 4 are ignored
}
```

Supporting definitions:

```c
void RvWriteConfigWord(uint11_t Index, uint32_t Value, uint4_t Bytes) {
  // Byte i of the word takes byte i of Value for each set bit i of Bytes.
  uint32_t Mask = 0;
  for (unsigned i = 0; i < 4; ++i) {
    if ((Bytes >> i) & 1) {
      Mask |= 0xffu << (i * 8);
    }
  }
  Config[0][Index] = (Config[0][Index] & ~Mask) | (Value & Mask);
}
```

Note that `Index` values line up exactly with the `Name_ADDR32` constants in `cfg_defines.h`.
