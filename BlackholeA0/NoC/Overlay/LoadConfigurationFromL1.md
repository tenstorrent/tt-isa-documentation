# Loading stream configuration from L1

This document is shared with the Wormhole tree; see [`LoadConfigurationFromL1.md` in the Wormhole tree](../../../WormholeB0/NoC/Overlay/LoadConfigurationFromL1.md). The functionality is similar, but not identical, between Wormhole and Blackhole.

## Hardware bug

:warning: Due to a hardware bug in Blackhole (BH-38), a stream that loads its next phase's configuration from L1 can hang if the receiving stream's handshake response (see [transferring between tiles](../../../WormholeB0/NoC/Overlay/TransferBetweenTiles.md)) already carries the new phase number before the stream has fetched the configuration blob for that phase: the stream then sees a phase number mismatch and never proceeds. Software can avoid this by having the first configuration blob write the phase number to `STREAM_CURR_PHASE_REG_INDEX`.
