# SPDX-FileCopyrightText: © 2025 Tenstorrent AI ULC
#
# SPDX-License-Identifier: Apache-2.0

"""Quasar's SrcS bank hand-off: which client waits for which bank flag, and what each hand-off sets."""

from collections.abc import Sequence

from drawing import *

MONO = '<tspan font-family="monospace">%s</tspan>'


def hand_off(out: Svg, left: Box, right: Box, forward: Sequence[str], backward: Sequence[str]) -> None:
    """A pair of arrows between two clients: left to right with the forward labels above it, right to left with the
    backward labels below it."""
    y1 = left.y + 25
    y2 = left.y + 55
    thick_arrow(out, left.right + 1, y1, "->", right.x - 1, y1, "black", 1.5)
    thick_arrow(out, left.right + 1, y2, "<-", right.x - 1, y2, "black", 1.5)
    x = (left.right + right.x) * 0.5
    for k, label in enumerate(reversed(forward)):
        out.putf(
            '<text x="%d" y="%d" text-anchor="middle" dominant-baseline="auto">%s</text>',
            x,
            y1 - 7 - k * 20,
            MONO % label,
        )
    for k, label in enumerate(backward):
        out.putf(
            '<text x="%d" y="%d" text-anchor="middle" dominant-baseline="hanging">%s</text>',
            x,
            y2 + 7 + k * 20,
            MONO % label,
        )


def srcs_hand_off() -> str:
    out = Svg()
    svg_start(out, 981, 235)

    gap = 250
    unp2 = rect_text(
        out, dict(x=5.5, y=30.5, w=150, h=80, color=XU_COLOR), ["Unpacker 2", "writes once", MONO % "!DataValid"]
    )
    vu_r = rect_text(
        out,
        dict(x=unp2.right + gap, y=unp2.y, w=170, h=80, color=XU_COLOR),
        ["Vector Unit", "reads once", MONO % "DataValid"],
    )
    vu_w = rect_text(
        out,
        dict(x=vu_r.x, y=vu_r.bottom + 20, w=vu_r.w, h=vu_r.h, color=XU_COLOR),
        ["Vector Unit", "writes once", MONO % "VectorWriteReady"],
    )
    pack1 = rect_text(
        out,
        dict(x=vu_w.right + gap, y=vu_w.y, w=unp2.w, h=unp2.h, color=XU_COLOR),
        ["Packer 1", "reads once", MONO % "PackReady"],
    )
    hand_off(out, unp2, vu_r, ["DataValid = true"], ["DataValid = false"])
    hand_off(
        out,
        vu_w,
        pack1,
        ["VectorWriteReady = false", "PackReady = true"],
        ["PackReady = false", "VectorWriteReady = true"],
    )

    out.put("</svg>\n")
    return str(out)


def diagrams() -> dict[str, str]:
    return {"SrcS_HandOff.svg": srcs_hand_off()}
