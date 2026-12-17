# `STOREIND`

This instruction has three distinct modes:
* [`STOREIND` (L1 write from GPR)](STOREIND_L1.md)
* [`STOREIND` (MMIO register write from GPR)](STOREIND_MMIO.md)
* [`STOREIND` (SrcA/SrcB write 4xBF16 from 2xGPR)](STOREIND_Src.md)

Quasar has only the first two; its second mode writes the local registers.
