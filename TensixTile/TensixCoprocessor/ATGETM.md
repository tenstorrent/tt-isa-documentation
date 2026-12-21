# `ATGETM` (Acquire a Tensix mutex)

**Summary:** Atomically acquire a Tensix mutex for the current thread. The thread will be blocked from issuing subsequent Tensix instructions until the mutex has been acquired. Once the thread no longer needs the mutex, it should use [`ATRELM`](ATRELM.md) to release it, which will allow other threads to acquire it.

**Backend execution unit:** [Sync Unit](SyncUnit.md)

> [!TIP]
> Blackhole only has four mutexes per Tensix tile, whereas Wormhole has seven and Quasar six.

## Syntax

```c
TT_ATGETM(/* u16 */ Index)
```

## Encoding

![](../../Diagrams/Out/Bits32_ATGETM.svg)

On Quasar, setting any of bits 23 through 16 is `UnsupportedFunctionality`.

## Functional model

This instruction will, if necessary, spend time waiting at the Wait Gate for the mutex to become available:

```c
if (TTArchitecture == Quasar) {
  if (Index >= 6) {
    // No mutex has this index, so the instruction never leaves the Wait Gate and the thread hangs.
    UndefinedBehavior();
  }
  // Wait for the mutex to become available if it is held by some other thread.
  while (Mutex[Index].Held && Mutex[Index].HeldBy != CurrentThread) {
    wait;
  }
  if (Mutex[Index].Held && Mutex[Index].HeldBy == CurrentThread) {
    NonContractualBehavior();
    // Current silicon lets the thread through, still holding the mutex: one ATRELM still releases it
    // (not architecturally guaranteed)
  }
  // Then acquire it
  Mutex[Index].Held = true;
  Mutex[Index].HeldBy = CurrentThread;
  return;
}

if (Index == 1 || Index > (TTArchitecture == Blackhole ? 4 : 7)) {
  // No mutex has this index, so the instruction never leaves the Wait Gate and the thread hangs.
  UndefinedBehavior();
}

if (Mutex[Index].HeldBy == CurrentThread) {
  NonContractualBehavior();
  // Current silicon lets the thread through, still holding the mutex, after maybe
  // waiting for a cycle or two if other threads are also trying to either acquire
  // or release the mutex in question (not architecturally guaranteed)
  if (maybe) { wait; }
  if (maybe) { wait; }
} else {
  // Wait for mutex to become available if it is held
  // by some other thread, or for ATRELM to hand it to this thread.
  while (Mutex[Index].HeldBy != Nobody && Mutex[Index].HeldBy != CurrentThread) {
    wait;
  }
}
// Once the wait is complete, the current thread already holds the mutex, or is the only thread
// trying to acquire it, and proceeds to acquire it.
Mutex[Index].HeldBy = CurrentThread;
```

If multiple threads are trying to acquire a mutex not held by anyone, then one thread is chosen to acquire the mutex, and the other threads continue waiting. On Wormhole and Blackhole, once the acquirer subsequently uses [`ATRELM`](ATRELM.md) to release the mutex, `ATRELM` hands it to a waiting thread in round-robin order, which ensures fairness. On Quasar, `ATRELM` hands the mutex to no thread: it is released, and acquired as above.
