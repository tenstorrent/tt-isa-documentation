# SPDX-FileCopyrightText: © 2025 Tenstorrent AI ULC
#
# SPDX-License-Identifier: Apache-2.0

"""Where the high and low halves of each Dst32b row sit among the 1024 rows of DstBits, on Wormhole and Blackhole
(Blackhole with DEST_ACCESS_CFG_remap_addrs and swizzle_32b clear) and on Quasar."""

from collections.abc import Sequence
from typing import Any

from drawing import *

MONO = '<tspan font-family="monospace">%s</tspan>'
HIGH_COLOR = DATA_COLOR
LOW_COLOR = MUX_COLOR


def column(
    out: Svg, x: float, y: float, w: float, title: str, blocks: Sequence[tuple[int | None, float, Any, str | None]]
) -> float:
    """One column of DstBits: blocks are (first 16-bit row or None, height, label, color); a block with no first row
    is a gap. Each block's first row number is written left of its top edge."""
    out.putf('<text x="%d" y="%d" text-anchor="middle" dominant-baseline="auto">%s</text>', x + w * 0.5, y - 12, title)
    for first, h, label, color in blocks:
        if first is None:
            out.putf(
                '<text x="%d" y="%d" text-anchor="middle" dominant-baseline="middle">...</text>',
                x + w * 0.5,
                y + h * 0.5,
            )
        else:
            rect_text(out, dict(x=x, y=y, w=w, h=h, color=color), label)
            out.putf('<text x="%d" y="%d" text-anchor="end" dominant-baseline="middle">%d</text>', x - 6, y, first)
        y += h
    return y


def halves(rows: str, half: str) -> str:
    return "%s rows %s, %s halves" % (MONO % "Dst32b", rows, half)


def dst_rows() -> str:
    out = Svg()
    svg_start(out, 801, 501)
    h = 52
    wh = [
        (0, h, halves("0-7", "high"), HIGH_COLOR),
        (8, h, halves("0-7", "low"), LOW_COLOR),
        (16, h, halves("8-15", "high"), HIGH_COLOR),
        (24, h, halves("8-15", "low"), LOW_COLOR),
        (32, h, halves("16-23", "high"), HIGH_COLOR),
        (None, 4 * h - 156, None, None),
        (1008, h, halves("504-511", "high"), HIGH_COLOR),
        (1016, h, halves("504-511", "low"), LOW_COLOR),
    ]
    qsr = [
        (0, 2 * h, halves("0-255", "high"), HIGH_COLOR),
        (256, 2 * h, halves("0-255", "low"), LOW_COLOR),
        (512, 2 * h, halves("256-511", "high"), HIGH_COLOR),
        (768, 2 * h, halves("256-511", "low"), LOW_COLOR),
    ]
    top = 60.5
    out.putf(
        '<text x="%d" y="%d" text-anchor="middle" dominant-baseline="auto">%s</text>',
        400,
        22,
        "Rows of " + MONO % "DstBits",
    )
    column(out, 60.5, top, 270, "Wormhole and Blackhole", wh)
    bottom = column(out, 440.5, top, 270, "Quasar", qsr)
    for k in range(2):
        y1 = top + 4 * h * k + 4
        y2 = top + 4 * h * (k + 1) - 4
        out.putf('<path d="M %g %g h 10 V %g h -10" stroke="black" fill="none" stroke-width="1"/>', 720.5, y1, y2)
        out.putf(
            '<text x="%d" y="%d" text-anchor="start" dominant-baseline="middle">Bank %d</text>', 738, (y1 + y2) * 0.5, k
        )
    assert bottom == top + 8 * h
    out.put("</svg>\n")
    return str(out)


def diagrams() -> dict[str, str]:
    return {"Dst_Rows.svg": dst_rows()}
