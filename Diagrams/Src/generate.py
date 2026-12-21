# SPDX-FileCopyrightText: © 2025 Tenstorrent AI ULC
#
# SPDX-License-Identifier: Apache-2.0

"""Writes the SVG diagrams.

    python3 Diagrams/Src/generate.py Diagrams/Out [NAME...]          write every diagram, or those named
    python3 Diagrams/Src/generate.py --check Diagrams/Out [NAME...]  compare with what is there; exit 1 on a difference

NAME is a source module (Bits32, TensixBackend, ...) or an output file name without .svg. Pure standard library,
no other files read, so it also runs under CPython on WASI given just the output directory."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # The diagram modules beside this script
sys.dont_write_bytecode = True  # Leave no __pycache__ in the source tree

import BabyRISCV
import Bits32
import BufferDescriptors
import CrossLane
import Dst
import EdgeTile
import L1
import MOPExpander
import NoC
import OverlayStream
import PackerPipeline
import SrcS
import TensixBackend
import TensixBackendMisc
import TensixFrontend
import TensixTile
import TileCounters
import UnpackerPipeline

MODULES = [
    BabyRISCV,
    Bits32,
    BufferDescriptors,
    CrossLane,
    Dst,
    EdgeTile,
    L1,
    MOPExpander,
    NoC,
    OverlayStream,
    PackerPipeline,
    SrcS,
    TensixBackend,
    TensixBackendMisc,
    TensixFrontend,
    TensixTile,
    TileCounters,
    UnpackerPipeline,
]


def main(argv: list[str]) -> None:
    check = argv[:1] == ["--check"]
    if check:
        argv = argv[1:]
    if not argv:
        sys.exit(__doc__)
    out_dir, names = argv[0], set(argv[1:])
    if not os.path.isdir(out_dir):
        sys.exit("No such directory: " + out_dir)
    differ = 0
    written = 0
    for module in MODULES:
        for file_name, svg in sorted(module.diagrams().items()):
            if names and module.__name__ not in names and file_name[:-4] not in names:
                continue
            path = os.path.join(out_dir, file_name)
            if check:
                with open(path, encoding="utf-8", newline="") as f:
                    if f.read() != svg:
                        print("DIFFERS " + file_name)
                        differ += 1
            else:
                with open(path, "w", encoding="utf-8", newline="") as f:
                    f.write(svg)
            written += 1
    print("%d diagrams %s%s" % (written, "checked" if check else "written", ", %d differ" % differ if check else ""))
    sys.exit(1 if differ else 0)


if __name__ == "__main__":
    main(sys.argv[1:])
