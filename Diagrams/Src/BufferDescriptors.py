# SPDX-FileCopyrightText: © 2025 Tenstorrent AI ULC
#
# SPDX-License-Identifier: Apache-2.0

"""Quasar's buffer layout in L1: tiles one after another from L1Base, an MX tile's scale section before its datums,
and a FIFO buffer's words past L1Limit reaching back to L1Base."""

from drawing import *

MONO = '<tspan font-family="monospace">%s</tspan>'


def label(out: Svg, x: float, y: float, text: str, baseline: str = "auto", anchor: str = "middle") -> None:
    out.putf('<text x="%d" y="%d" text-anchor="%s" dominant-baseline="%s">%s</text>', x, y, anchor, baseline, text)


def buffer_layout() -> str:
    out = Svg()
    svg_start(out, 1001, 231)
    y, h = 70.5, 70
    x = 90.5
    scale_w, datum_w = 70, 180

    def tile(x: float, name: str) -> float:
        s = rect_text(out, dict(x=x, y=y, w=scale_w, h=h, color=MUX_COLOR), ["Scales", "32 bytes"])
        d = rect_text(out, dict(x=s.right, y=y, w=datum_w, h=h, color=DATA_COLOR), ["1024 datums", "1024 bytes"])
        out.putf(
            '<path d="M %g %g v -8 H %g v 8" stroke="black" fill="none" stroke-width="1"/>', s.x + 2, y - 6, d.right - 2
        )
        label(out, (s.x + d.right) * 0.5, y - 20, name)
        right: float = d.right
        return right

    start = x
    x = tile(x, "Tile 0")
    x = tile(x, "Tile 1")
    label(out, x + 35, y + h * 0.5, "...", "middle")
    x = tile(x + 70, "Tile " + MONO % "n" + " - 1")
    end = x
    label(out, start, y + h + 10, MONO % "16 * L1Base", "hanging", "start")
    label(out, end, y + h + 10, MONO % "16 * (L1Limit + 1)", "hanging", "end")
    label(
        out, 500, 22, "A FIFO buffer in L1 of " + MONO % "n" + " tiles, each 16x16x4 datums of " + MONO % "MXFP8_E4M3"
    )
    # A FIFO's wrap
    multi_line(out, [end - 20, y + h + 35, "v", y + h + 60, "<", start + 20, "^", y + h + 35])
    label(
        out,
        500,
        y + h + 68,
        "The 16-byte word after word " + MONO % "L1Limit" + " is word " + MONO % "L1Base",
        "hanging",
    )
    out.put("</svg>\n")
    return str(out)


def diagrams() -> dict[str, str]:
    return {"BufferDescriptors_Layout.svg": buffer_layout()}
