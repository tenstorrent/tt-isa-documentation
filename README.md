[![Ask DeepWiki](https://deepwiki.com/badge.svg)](https://deepwiki.com/tenstorrent/tt-isa-documentation)

# Tenstorrent ISA Documentation

This repository contains low-level documentation about Tenstorrent AI architectures.

The typical software stack for these architectures, from highest level to lowest level, is:
1. [TT-Forge](https://github.com/tenstorrent/tt-forge/)
2. [TT-NN](https://github.com/tenstorrent/tt-metal/?tab=readme-ov-file#buy-hardware--install--discord--join-us)
3. [TT-Metalium](https://github.com/tenstorrent/tt-metal/?tab=readme-ov-file#user-content-programming-guide--api-reference)
4. [TT-LLK](https://github.com/tenstorrent/tt-metal/tree/main/tt_metal/tt-llk/README.md)

The material in this repository is intended for software developers writing code at, or below, the level of TT-LLK.

At the moment, three architectures are covered in this repository:
* [Wormhole B0](WormholeB0/README.md) - The version of Wormhole shipped to customers (n150s / n150d / n300s / n300d / Wormhole Galaxy).
* [Blackhole A0](BlackholeA0/README.md) - The version of Blackhole shipped to customers (p100 / p150).
* Quasar - In progress, described so far in the shared [Tensix tile pages](TensixTile/README.md).

Tensix tile pages that describe more than one architecture are shared, in [TensixTile](TensixTile/README.md); each architecture's pages link to them.

> [!NOTE]
> Wormhole B0 and Blackhole A0 share substantial implementation but are not identical. Behavioral assumptions from one architecture's documentation do not transfer automatically to the other.

See also [ttsim](https://github.com/tenstorrent/ttsim), the official simulator and golden reference implementation of the Tenstorrent ISA.

For what device code can reach on these architectures, and how to build secure systems around them, see [Security and Isolation at the System Level](SystemSecurity.md).

-----

> [!NOTE]
> Instructions and other hardware behavior are specified by functional models in C-like pseudocode, and the descriptions are written from and checked against each chip's hardware design. Cases software must not rely on are marked using the terms defined in the [Glossary](Glossary.md) (UndefinedBehavior, NonContractualBehavior, UnpredictableValue, UnsupportedFunctionality), and known hardware bugs are documented where they apply. The documentation is actively maintained and still being extended; if you find something wrong or missing, please open an issue in this repository.
