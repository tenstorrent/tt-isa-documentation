# Miscellaneous Unit

The Miscellaneous Unit can perform instructions to manipulate ADCs, along with a few other instructions that don't fit anywhere else. All Miscellaneous Unit instructions execute in a single cycle, and the Miscellaneous Unit can accept one instruction per thread per cycle.

The ADC manipulation instructions are:

|Dimension|Set Instructions|Increment Instruction|CR Increment Instruction|
|---:|---|---|---|
|**X**|[`SETADC`](../../../TensixTile/TensixCoprocessor/SETADC.md), [`SETADCXY`](../../../TensixTile/TensixCoprocessor/SETADCXY.md), [`SETADCXX`](../../../TensixTile/TensixCoprocessor/SETADCXX.md)|[`INCADCXY`](../../../TensixTile/TensixCoprocessor/INCADCXY.md)|[`ADDRCRXY`](../../../TensixTile/TensixCoprocessor/ADDRCRXY.md)|
|**Y**|[`SETADC`](../../../TensixTile/TensixCoprocessor/SETADC.md), [`SETADCXY`](../../../TensixTile/TensixCoprocessor/SETADCXY.md)|[`INCADCXY`](../../../TensixTile/TensixCoprocessor/INCADCXY.md)|[`ADDRCRXY`](../../../TensixTile/TensixCoprocessor/ADDRCRXY.md)|
|**Z**|[`SETADC`](../../../TensixTile/TensixCoprocessor/SETADC.md), [`SETADCZW`](../../../TensixTile/TensixCoprocessor/SETADCZW.md)|[`INCADCZW`](../../../TensixTile/TensixCoprocessor/INCADCZW.md)|[`ADDRCRZW`](../../../TensixTile/TensixCoprocessor/ADDRCRZW.md)|
|**W**|[`SETADC`](../../../TensixTile/TensixCoprocessor/SETADC.md), [`SETADCZW`](../../../TensixTile/TensixCoprocessor/SETADCZW.md)|[`INCADCZW`](../../../TensixTile/TensixCoprocessor/INCADCZW.md)|[`ADDRCRZW`](../../../TensixTile/TensixCoprocessor/ADDRCRZW.md)|

Note that the Scalar Unit (ThCon) instruction [`REG2FLOP`](../../../TensixTile/TensixCoprocessor/REG2FLOP_ADC.md) can move values from GPRs to ADCs.

The instructions which live in the Miscellaneous Unit because they don't fit anywhere else are:
* [`SETDVALID`](SETDVALID.md)
* [`NOP`](NOP.md)
