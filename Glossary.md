# Glossary of Behavioral and Pseudocode Terminology

This glossary defines normative behavioral terms used throughout this specification. Each term
defines a specific class of hardware behavior and may appear in English text (e.g. "results in
UndefinedBehavior") or in pseudocode form.

## NonContractualBehavior

Behavior that functions on current hardware but is **not part of the architectural contract**.
Hardware **must validate** its implementation against this specification, yet may alter it in a
future revision or tape-out with *no predefined architectural mechanism* for software to detect
such a change. Software must not rely on such behavior for correctness or compatibility.

Example:
```c
if (!IsValidRegisterOffset(Offset)) {
  NonContractualBehavior();
  return 0xFFFFFFFF; // value or behavior could change in future silicon
}
```

In pseudocode, `NonContractualBehavior();` marks the point at which execution leaves the contract.
Whatever the model does after it, on that path, is exactly what current hardware does but is
non-contractual.

**Architectural note:** NonContractualBehavior provides a contained and verifiable response to
otherwise invalid inputs and is the preferred mechanism for replacing UndefinedBehavior and
UnpredictableValue cases in future revisions.

## UndefinedBehavior

Behavior for which the specification provides no guarantees of any kind. Once triggered, the
system may produce arbitrary results, including incorrect operation, nonlocal data corruption,
loss of forward progress, indefinite hangs, or even physical damage to the device or surrounding
system. Implementations should attempt to prevent physical damage and minimize nonlocal effects,
but software must assume no protection or containment.

Example:
```c
if (voltage > MAX_VOLTAGE) {
  UndefinedBehavior(); // up to and including possible physical damage
}
```

**Architectural note:** Occurrences of UndefinedBehavior indicate a failure of architectural
definition or verification and should be eliminated or narrowed in future revisions wherever
possible.

**Note on redefinition:** Redefining a case from UndefinedBehavior to defined behavior — whether
to UnpredictableValue, NonContractualBehavior, or a fully defined value — is a one-way,
contract-binding change. It requires positive evidence: characterization of the input space,
an architectural rationale for the proposed new contract, and an explicit verification commitment.
The absence of observed failures in specific test workloads (e.g., "works on silicon under
the cases we have run") is not equivalent to defined behavior. Silicon executes some behavior
on every input, including UB inputs; that behavior may vary across format combinations, silicon
revisions, surrounding instruction sequences, customer workloads, and test environments not
covered by existing tests. Programs that exercise UB inputs are nonconforming with respect to
this specification, and the specification's silence on those inputs is intentional rather than
an oversight to be corrected.

## UnpredictableValue

A value whose bit pattern is architecturally unpredictable and may vary arbitrarily, including
randomly, between executions, cores, or revisions. Software must treat it as unconstrained data and
contain its effects to prevent propagation into architecturally visible state. This term concerns
value nondeterminism only and excludes hangs or physical damage.

Example:
```c
if (IsUnsupportedMode(Mode)) {
  return UnpredictableValue(); // software must never depend on the value returned
}
```

**Architectural note:** UnpredictableValue represents residual architectural uncertainty and
should be minimized in future revisions by converting such cases into defined, verifiable behavior.

## UnsupportedFunctionality

A feature, mode, or behavior that this specification does **not yet describe exactly**. Software
must not use it. Any description that accompanies it (a model after `UnsupportedFunctionality();`,
or prose) is the best current understanding of the hardware, and may be incomplete or wrong even for
current hardware: what the hardware does there **needs more research**.

`UnsupportedFunctionality` and `NonContractualBehavior` differ in what the specification knows. A
feature that is described exactly, but that software must not use, is `NonContractualBehavior`: its
model is what current hardware does, and is validated like any other definition. A feature marked
`UnsupportedFunctionality` has no exact description yet.

For software, both mean the same thing: do not use the feature. They differ in what is known about a
program that uses it anyway. Under `NonContractualBehavior`, it behaves on current hardware as
described, and may stop doing so in a future revision with no mechanism to detect the change. Under
`UnsupportedFunctionality`, it may not behave as described even on current hardware.

Example:
```c
if (IsIncompletelyValidated(Feature)) {
  UnsupportedFunctionality();
  // the best current description of the feature may optionally follow
}
```

**Architectural note:** UnsupportedFunctionality records open work in this specification, not a
property of the hardware. Each case is resolved by characterizing the hardware's behavior exactly,
after which it becomes defined behavior, NonContractualBehavior, UnpredictableValue or
UndefinedBehavior, whichever fits; the number of UnsupportedFunctionality cases should go to zero.
Promotion of a feature to supported status is a one-way, contract-binding change subject to the same
evidence requirements articulated for UndefinedBehavior above.

## Scheduling and hazard rules

The scheduling and hazard rules in this specification (the minimum instruction counts between
dependent instructions, the waits, and the explicit synchronization) are a sound, decidable
discipline. A program that obeys them is free of the hazards they describe. A program that breaks
one results in UndefinedBehavior, or in whatever other category the rule states, even if it would
happen to work on the hardware.

Rice's theorem says that every non-trivial semantic property of programs in a general model of
computation is undecidable. A particular chip has finitely many states, so whether a given program can go
wrong on it is decidable in principle, by exploring every state, but at a cost no checker could pay, and a
rule set exact enough to decide it would have to describe the whole design. These rules instead choose
soundness at a cost that is easy to check: they reject some programs that would never fail. Those false
positives are accepted by design, and the bounds are set so that obeying them costs real software little.

"I studied the hardware design and can prove my code never fails" is therefore not the bar, however
sound the proof. This specification intentionally does not encode every fact about the hardware, and
a checker should not have to reason about every such fact. The rules are an intentionally simplified
model with false positives.

Accordingly, the rules are stated in terms of instruction order and counts, waits, and explicit
synchronization, never timing or data values. What happens when a rule is broken is not specified
beyond its category.

## TTArchitecture

`TTArchitecture` is a pseudocode primitive that evaluates to a constant identifying the current
silicon architecture. Its values are enumerators, in this order:

```c
enum Architecture : uint2_t { Wormhole, Blackhole, Quasar };
Architecture TTArchitecture; // A constant: the architecture the model runs on
```

Pseudocode may compare `TTArchitecture` with `==` and `!=`, and also with `<`, `<=`, `>` and `>=`, which
compare architectures by that order. For example, `TTArchitecture >= Blackhole` holds on Blackhole and on
Quasar.

Declarations that differ between architectures say so in the declaration itself. A struct member that exists
on some architectures only is declared under an `if` at struct scope, whose condition is a constant expression
over `TTArchitecture`; pseudocode uses such a member only where a condition on `TTArchitecture` (an enclosing
`if`, or an earlier one that returns) guarantees that it exists. A width or an element count that differs is a
constant expression over `TTArchitecture`: `uint_t<N>` is an unsigned integer of `N` bits, as `uintN_t` is for
a fixed `N`. For example:

```c
struct {
  uint_t<TTArchitecture == Wormhole ? 12 : 10> Dst; // 12 bits on Wormhole, 10 bits elsewhere
  if (TTArchitecture == Wormhole) {
    uint1_t ExtraAddrModBit; // Exists on Wormhole only
  }
} RWCs[TTArchitecture == Quasar ? 4 : 3];
```

## Fifo

`Fifo<T>` is a pseudocode primitive for a hardware queue of values of type `T`, oldest first. How many values
it holds is given where each queue is declared.

```c
template <typename T> struct Fifo {
  uint32_t Size();
  uint32_t Capacity();
  bool IsEmpty(); // Size() == 0
  bool IsFull();  // Size() == Capacity()
  void Push(T x); // Appends x
  T Peek();       // The oldest value
  T Pop();        // Removes and returns the oldest value
};
```

## Bit selects

An integer `x` of a type with a stated width (`uintN_t`, `intN_t`, or a field declared with its width) has three
pseudocode forms that select its bits:
* `x.Bit[i]` is bit `i` of `x`, as a `bool` (1 or 0 in arithmetic).
* `x.Bits[hi:lo]` is bits `hi` down to `lo`, for constants `hi >= lo`, as a `uintN_t` with N = `hi - lo + 1`.
  `x.Bits[hi:lo] = v;` sets those bits of `x` and leaves the others; `v` must fit in N bits.
* `x.Bits(start, n)` is bits `start + n - 1` down to `start`, for a constant `n` and any `start`, as a `uintN_t` with
  N = `n`.

Every selected bit must be one of `x`'s; a `.Bit[i]` or `.Bits(start, n)` that reaches past the top of `x` is
UndefinedBehavior.

```c
uint16_t x = 0x3c05;
uint5_t e = x.Bits[14:10]; // 0xf
bool s = x.Bit[15];        // false
uint4_t m = x.Bits(8, 4);  // 0xc
x.Bits[3:0] = 0xa;         // x is now 0x3c0a
```

## Any, All and IterSetBits

`Any` and `All` test a condition over the items of a collection (an array, or a sequence such as
[`Between`](TensixTile/TensixCoprocessor/WaitGate.md#instruction-history)), written `x => Expr`, where `x` names each
item in turn:
* `Any(Items, x => Expr)` is `true` if `Expr` is `true` for some item, and `false` for an empty collection.
* `All(Items, x => Expr)` is `true` if `Expr` is `true` for every item, and `true` for an empty collection.

Both test the items in the collection's order and stop at the first item that decides the result. `x` is the item
itself, not a copy, so `&x == &Other` asks whether it is the same item as `Other`. `Expr` changes no state. There is
no `None`: `!Any(Items, x => Expr)` is `true` when no item meets `Expr`.

`IterSetBits(Mask)` is the indices of the bits set in the integer `Mask`, in increasing order, so
`for (uint32_t i : IterSetBits(Mask))` visits each set bit once, lowest first.

```c
template <typename C, typename F> bool Any(const C& Items, F Expr);
template <typename C, typename F> bool All(const C& Items, F Expr);
template <typename T> auto IterSetBits(T Mask); // The indices, lowest first

uint8_t Mask = 0x29;                             // Bits 0, 3 and 5
bool Some = Any(IterSetBits(Mask), i => i > 4);  // true
bool Every = All(IterSetBits(Mask), i => i < 4); // false
```
