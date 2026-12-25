# `SFPNOP` (Occupy Vector Unit for one cycle)

**Summary:** Does nothing other than occupying a Vector Unit (SFPU) sub-unit for one cycle.

**Backend execution unit:** [Vector Unit (SFPU)](VectorUnit.md), load sub-unit (or, if scheduled via `SFPLOADMACRO`, simple sub-unit or MAD sub-unit or round sub-unit)

On Quasar, `SFPNOP` can also hand on a `Dst` bank (see [`Dst`](Dst.md)) and [`SrcS`](SrcS.md) banks.

## Syntax

```c
TTI_SFPNOP
```

On Quasar, the syntax is instead:

```c
TT_SFPNOP(/* bool */ SrcSWriteDone, /* bool */ SrcSReadDone, /* bool */ DestDone)
```

## Encoding

![](../../Diagrams/Out/Bits32_SFPNOP.svg)

On Quasar, `DestDone` is bit 0, `SrcSReadDone` bit 1 and `SrcSWriteDone` bit 2.

## Functional model

```c
if (TTArchitecture == Quasar) {
  if (Insn.Bits[23:3] != 0) {
    UnsupportedFunctionality();
  }
  // Quasar has a single configuration state.
  auto& ConfigState = Config[0];
  // The Vector Unit's SrcS hand-offs (SrcS.md), without waiting for their banks.
  if (SrcSReadDone) {
    SrcSVectorReadDone();
  }
  if (SrcSWriteDone) {
    SrcSVectorWriteDone();
  }

  // A "last" of the Vector Unit's Dst client on the bank its pointer names, without waiting for that bank.
  if (DestDone) {
    DstLast(2, DstClients[2].Bank, ConfigState.SFPU_DEST_DVALID_CTRL_toggle_mask,
            ConfigState.SFPU_DEST_DVALID_CTRL_disable_auto_bank_id_toggle);
  }
}
// Otherwise causes no effects
```
