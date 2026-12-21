# SPDX-FileCopyrightText: © 2025 Tenstorrent AI ULC
#
# SPDX-License-Identifier: Apache-2.0

"""Quasar's Tensix tile: four Tensix coprocessors with their RISCV cores, the shared L1, and the data-movement cores,
overlay and NoC interface."""

from drawing import *


def label(out: Svg, x: float, y: float, text: str, anchor: str = "middle") -> None:
    out.putf('<text x="%d" y="%d" text-anchor="%s" dominant-baseline="middle">%s</text>', x, y, anchor, text)


def tensix_tile_quasar() -> str:
    out = Svg()
    svg_start(out, 676, 661)

    bus_x = 20
    x_spacing = 56
    row_h = 165
    counters = []
    rows = []
    for i in range(4):
        y = 5.5 + i * row_h
        riscv = rect_text(out, dict(x=40.5, y=y, w=240, h=40, color=XU_COLOR), ["RISCV T0 / T1 / T2 / T3"])
        cop = rect_text(out, dict(x=riscv.x, y=riscv.bottom + 20, w=riscv.w, h=70, color=XU_COLOR), [])
        tc = rect_text(
            out, dict(x=cop.x + 8, y_middle=cop.y_middle, w=90, h=50, color=DATA_COLOR), ["Tile", "counters"]
        )
        text_x = (tc.right + cop.right) * 0.5
        label(out, text_x, cop.y_middle - 10, "Tensix")
        label(out, text_x, cop.y_middle + 10, "coprocessor")
        thick_arrow(out, text_x, riscv.bottom + 1, "->", text_x, cop.y - 1, INSN_COLOR, 1.5)
        counters.append(tc)
        rows.append((riscv, cop))

    l1 = rect_text(
        out,
        dict(x=rows[0][0].right + x_spacing, y=5.5, bottom=rows[-1][1].bottom, w=90, color=DATA_COLOR),
        ["L1", "4 MiB"],
    )
    for riscv, cop in rows:
        thick_arrow(out, riscv.right, riscv.y_middle, "<>", l1.x, riscv.y_middle, "black", 1.5)
        thick_arrow(out, cop.right, cop.y_middle, "<>", l1.x, cop.y_middle, "black", 1.5)

    col_x = l1.right + x_spacing
    noc = rect_text(out, dict(x=col_x, y=rows[0][1].y, w=150, h=70, color="white"), ["NoC", "interface"])
    dm = rect_text(
        out,
        dict(x=col_x, y_middle=(rows[1][1].y_middle + rows[2][0].y_middle) * 0.5, w=noc.w, h=70, color=XU_COLOR),
        ["Data-movement", "cores"],
    )
    overlay = rect_text(out, dict(x=col_x, bottom=rows[-1][1].bottom, w=noc.w, h=70, color="white"), ["Overlay"])
    for box in (noc, dm):
        thick_arrow(out, l1.right, box.y_middle, "<>", box.x, box.y_middle, "black", 1.5)
    thick_arrow(out, noc.x_middle, noc.y, "<>", noc.x_middle, 5.5, "black", 1.5)
    label(out, noc.x_middle + 12, (noc.y + 5.5) * 0.5, "Other tiles", "start")
    multi_line(out, [dm.x_middle, dm.bottom, "v", overlay.y], head="both")
    side_x = overlay.right + 25
    multi_line(out, [overlay.right, overlay.y_middle, ">", side_x, "^", noc.y_middle, "<", noc.right], head="both")

    bus_y = rows[-1][1].bottom + 20
    for tc in counters:
        multi_line(out, [bus_x, bus_y, "^", tc.y_middle, ">", tc.x])
    multi_line(out, [bus_x, bus_y, ">", overlay.x_middle, "^", overlay.bottom])

    out.put("</svg>\n")
    return str(out)


def diagrams() -> dict[str, str]:
    return {"TensixTile_Quasar.svg": tensix_tile_quasar()}
