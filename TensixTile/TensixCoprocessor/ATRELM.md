# `ATRELM` (Release a Tensix mutex)

**Summary:** Atomically release a Tensix mutex held by the current thread. The thread should have previously used [`ATGETM`](ATGETM.md) to acquire the mutex.

**Backend execution unit:** [Sync Unit](SyncUnit.md)

> [!TIP]
> Blackhole only has four mutexes per Tensix tile, whereas Wormhole has seven and Quasar six.

## Syntax

```c
TT_ATRELM(/* u16 */ Index)
```

## Encoding

![](../../Diagrams/Out/Bits32_ATRELM.svg)

On Quasar, setting any of bits 23 through 16 is `UnsupportedFunctionality`.

## Functional model

This instruction will, if necessary, spend time waiting at the Wait Gate for a chance to release the mutex:

```c
if (TTArchitecture == Quasar) {
  if (Index >= 6) {
    // No mutex has this index, so the instruction never leaves the Wait Gate and the thread hangs.
    UndefinedBehavior();
  }
  // Releases the mutex if the current thread holds it
  if (Mutex[Index].Held && Mutex[Index].HeldBy == CurrentThread) {
    Mutex[Index].Held = false;
  } else {
    NonContractualBehavior();
    // Current silicon completes the instruction and changes no state (not architecturally guaranteed)
  }
  return;
}

if (Index == 1 || Index > (TTArchitecture == Blackhole ? 4 : 7)) {
  // No mutex has this index, so the instruction never leaves the Wait Gate and the thread hangs.
  UndefinedBehavior();
}

// Maybe wait for a cycle or two. These waits can happen if other threads
// are also trying to either acquire or release the mutex in question.
if (maybe) { wait; }
if (maybe) { wait; }

// Once the wait is complete, if the current thread holds the mutex, it releases it.
if (Mutex[Index].HeldBy == CurrentThread) {
  // Hand the mutex straight to a thread whose ATGETM is waiting for it,
  // trying the other threads in round-robin order.
  uint32_t Next = (CurrentThread + 1) % 3;
  uint32_t Last = (CurrentThread + 2) % 3;
  if (WaitingToAcquire(Next, Index)) {
    Mutex[Index].HeldBy = Next;
  } else if (WaitingToAcquire(Last, Index)) {
    Mutex[Index].HeldBy = Last;
  } else {
    Mutex[Index].HeldBy = Nobody;
  }
} else {
  NonContractualBehavior();
  // Current silicon completes the instruction and changes no state (not architecturally guaranteed)
}
```

`WaitingToAcquire(Thread, Index)` is true when an [`ATGETM`](ATGETM.md) of mutex `Index` is waiting at the Wait Gate of Tensix thread `Thread`. So a waiting thread gets the mutex ahead of the releasing thread's own next `ATGETM` of it, and when both other threads are waiting, thread `(CurrentThread + 1) % 3` gets it. This ensures round-robin fairness when all threads are trying to acquire the same mutex.
