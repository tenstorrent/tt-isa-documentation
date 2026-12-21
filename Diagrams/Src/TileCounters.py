# SPDX-FileCopyrightText: © 2025 Tenstorrent AI ULC
#
# SPDX-License-Identifier: Apache-2.0

"""Quasar's tile counters between a producer and a consumer of tiles in L1: the queued updates each side makes, and
what each side's wait compares."""

from drawing import *

MONO = '<tspan font-family="monospace">%s</tspan>'


def label(out: Svg, x: float, y: float, text: str, baseline: str = "auto", anchor: str = "middle") -> None:
    out.putf('<text x="%d" y="%d" text-anchor="%s" dominant-baseline="%s">%s</text>', x, y, anchor, baseline, text)


def side(out: Svg, x: float, thread: list[str], insn: str, unit: str) -> tuple[Box, Box]:
    """A producer or consumer column: the thread above the queue its instruction enters."""
    t = rect_text(out, dict(x=x, y=20.5, w=220, h=70, color=XU_COLOR), thread)
    q = rect_text(
        out,
        dict(x=x, y=190.5, w=220, h=100, color=FE_COLOR),
        [MONO % insn + " queue", "2 entries, all threads;", "an entry leaves once", "its %s are done" % unit],
    )
    thick_arrow(out, t.x_middle, t.bottom + 1, "->", q.x_middle, q.y - 1, "black", 1.5)
    label(out, t.x_middle + 10, (t.bottom + q.y) * 0.5, MONO % insn, "middle", "start")
    return t, q


def producer_consumer() -> str:
    out = Svg()
    svg_start(out, 1001, 311)
    pt, pq = side(out, 5.5, ["Producer thread", "e.g. packs tiles to L1"], "PUSH_TILES", "packers' writes")
    ct, cq = side(out, 775.5, ["Consumer thread", "e.g. unpacks tiles from L1"], "POP_TILES", "unpackers' reads")
    c = rect_text(
        out,
        dict(x=390.5, y=pt.y, w=220, h=pq.bottom - pt.y, color=DATA_COLOR),
        ["Tile counter", MONO % "Posted", MONO % "Acked", MONO % "Capacity"],
    )
    # Queued updates into the counter
    y = cq.y_middle
    thick_arrow(out, pq.right + 1, y, "->", c.x - 1, y, "black", 1.5)
    label(out, (pq.right + c.x) * 0.5, y + 8, MONO % "Posted += NumTiles", "hanging")
    thick_arrow(out, cq.x - 1, y, "->", c.right + 1, y, "black", 1.5)
    label(out, (cq.x + c.right) * 0.5, y + 8, MONO % "Acked += NumTiles", "hanging")
    # Waits on the counter
    y = pt.y_middle
    thick_arrow(out, c.x - 1, y, "->", pt.right + 1, y, "black", 1.5)
    label(out, (pt.right + c.x) * 0.5, y - 8, MONO % "WAIT_FREE")
    label(out, (pt.right + c.x) * 0.5, y + 8, MONO % "SpaceAvailable", "hanging")
    thick_arrow(out, c.right + 1, y, "->", ct.x - 1, y, "black", 1.5)
    label(out, (ct.x + c.right) * 0.5, y - 8, MONO % "WAIT_TILES")
    label(out, (ct.x + c.right) * 0.5, y + 8, MONO % "TilesAvailable", "hanging")
    out.put("</svg>\n")
    return str(out)


def diagrams() -> dict[str, str]:
    return {"TileCounters.svg": producer_consumer()}
