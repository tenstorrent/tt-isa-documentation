# SPDX-FileCopyrightText: © 2025 Tenstorrent AI ULC
#
# SPDX-License-Identifier: Apache-2.0

"""Data paths within the edge tiles (PCI Express, ARC, GDDR, L2CPU), from their NIUs inwards."""

import math
from typing import Any

from drawing import *

TILE_COLORS = {
    "P": "#ffd3e2",
    "A": "#f2fad3",
    "C": "#d2fad2",
    "D": "#d6fff8",
}
CDC_COLOR0 = "#A0A0A0"
CDC_COLOR = CDC_COLOR0 + '" stroke-dasharray="4 2'
REQ_COLOR = "#6889E9"
NOC_COLORS = ["#5c009e", "#06829e"]


def hop_color(noc_color: str, active: bool) -> str:
    """A NoC's color for a hop, faded when the hop is not the one in use."""
    return noc_color if active else noc_color + '" fill-opacity="40%'


def nius(
    out: Svg,
    x: float | None = None,
    y: float | None = None,
    num: int = 2,
    niu_rtr_arrow_dir: str | None = None,
    tile_label: str = "",
) -> tuple[list[Box], list[Box], float]:
    """num NIUs in pairs (NoC 0 then NoC 1) with their routers, each pair in a tile box, and the clock domain
    boundary around them. Returns the NIU boxes, the tile boxes and the boundary's x."""
    niu_layer = Svg()
    x = 600 if x is None else x
    y = 120 if y is None else y
    niu_y_spacing = 210
    niu_w = 100
    niu_h = 40
    router_spacing = 30
    hop_length = 17
    result = []
    tiles = []
    n1_dx = niu_h - 26
    n1_dy = niu_h + 34
    cdc_path: list[Any] = [x + n1_dx + niu_w - 20, 0]
    for i in range(num):
        nx, ny = x, y
        if i % 2 == 1:
            nx = nx + n1_dx
            ny = ny + n1_dy
            cdc_path += [">", cdc_path[0]]
        else:
            cdc_path += ["v", ny - router_spacing - niu_h * 0.5 - hop_length - 7]
            cdc_path += ["<", nx - router_spacing - niu_h * 0.5 - hop_length - 7]
            if tile_label == "A":
                cdc_path += ["v", ny - router_spacing + 18]
                cdc_path += [">", nx - router_spacing - niu_h * 0.5 + 4]
            cdc_path += ["v", ny - router_spacing + niu_h * 0.5 + hop_length + 7]
            x0 = nx - 10
            y0 = ny - 10
            x1 = nx + n1_dx + niu_w + 10
            y1 = ny + n1_dy + niu_h + 10
            out.putf(
                '<rect x="%g" y="%g" width="%g" height="%g" stroke="black" fill="%s" stroke-width="1" rx="5" ry="5"/>',
                x0,
                y0,
                x1 - x0,
                y1 - y0,
                TILE_COLORS[tile_label[:1]],
            )
            tiles.append(Box(y=y0, bottom=y1))
        noc_color = NOC_COLORS[i % 2]
        niu_layer.putf(
            '<rect x="%g" y="%g" width="%g" height="%g" stroke="transparent" fill="%s" rx="5" ry="5"/>',
            nx,
            ny,
            niu_w,
            niu_h,
            noc_color,
        )
        niu_layer.putf(
            '<text x="%d" y="%d" text-anchor="middle" dominant-baseline="middle" fill="white">NoC #%u NIU</text>',
            nx + niu_w * 0.5 + 1,
            ny + niu_h * 0.5 + 2,
            i % 2,
        )
        r1 = niu_h * 0.5 + 3
        r2 = r1 / math.sqrt(2)
        niu_hop_pad = 6.5
        if i % 2 == 0:
            router_x = nx - router_spacing
            router_y = ny - router_spacing
            for j in (-0.5, 0.5):
                hop_dir = "->" if j > 0 else "<-"
                thick_arrow(
                    out,
                    nx + j * niu_hop_pad,
                    ny - j * niu_hop_pad,
                    hop_dir,
                    router_x + r2 + j * niu_hop_pad,
                    router_y + r2 - j * niu_hop_pad,
                    hop_color(noc_color, hop_dir == niu_rtr_arrow_dir),
                    1,
                )
            hop_dir = "->"
        else:
            router_x = nx + niu_w + router_spacing
            router_y = ny + niu_h + router_spacing
            for j in (-0.5, 0.5):
                hop_dir = "->" if j > 0 else "<-"
                thick_arrow(
                    out,
                    nx + niu_w + j * niu_hop_pad,
                    ny + niu_h - j * niu_hop_pad,
                    hop_dir,
                    router_x - r2 + j * niu_hop_pad,
                    router_y - r2 - j * niu_hop_pad,
                    hop_color(noc_color, hop_dir == niu_rtr_arrow_dir),
                    1,
                )
            hop_dir = "<-"
        out.putf(
            '<circle cx="%g" cy="%g" r="%u" stroke="transparent" fill="%s"/>',
            router_x,
            router_y,
            niu_h * 0.5,
            noc_color,
        )
        out.putf(
            '<text x="%d" y="%d" text-anchor="middle" dominant-baseline="middle" fill="white">R</text>',
            router_x,
            router_y + 1,
        )
        thick_arrow(
            out,
            router_x - r1 - hop_length,
            router_y,
            hop_dir,
            router_x - r1,
            router_y,
            hop_color(noc_color, hop_dir != niu_rtr_arrow_dir),
            1,
        )
        thick_arrow(
            out,
            router_x + r1,
            router_y,
            hop_dir,
            router_x + r1 + hop_length,
            router_y,
            hop_color(noc_color, hop_dir == niu_rtr_arrow_dir),
            1,
        )
        thick_arrow(
            out,
            router_x,
            router_y - r1 - hop_length,
            hop_dir,
            router_x,
            router_y - r1,
            hop_color(noc_color, hop_dir != niu_rtr_arrow_dir),
            1,
        )
        thick_arrow(
            out,
            router_x,
            router_y + r1,
            hop_dir,
            router_x,
            router_y + r1 + hop_length,
            hop_color(noc_color, hop_dir == niu_rtr_arrow_dir),
            1,
        )
        result.append(
            Box(x=nx, y=ny, x_middle=nx + niu_h * 0.5, y_middle=ny + niu_h * 0.5, bottom=ny + niu_h, right=nx + niu_w)
        )
        if i % 2 == 1:
            y = y + niu_y_spacing
    cdc_path += ["v", 800]
    multi_line(out, cdc_path, color=CDC_COLOR, stroke_width=3, head=False)
    out.put(str(niu_layer))
    return result, tiles, cdc_path[0]


def cdc(out: Svg, left: str | None, x: float, y: float, right: str | None) -> None:
    """Labels for the clock domains either side of a boundary."""
    if left:
        out.putf(
            '<text x="%d" y="%d" text-anchor="end" dominant-baseline="middle" fill="%s">%s</text>',
            x - 8,
            y,
            CDC_COLOR0,
            left,
        )
    if right:
        out.putf(
            '<text x="%d" y="%d" text-anchor="start" dominant-baseline="middle" fill="%s">%s</text>',
            x + 8,
            y,
            CDC_COLOR0,
            right,
        )


def text(out: Svg, x: float, y: float, anchor: str, baseline: str, s: str) -> None:
    out.putf('<text x="%d" y="%d" text-anchor="%s" dominant-baseline="%s">%s</text>', x, y, anchor, baseline, s)


def niu_fan(out: Svg, mux3: Box, mux_pad: float, lines: list[list[Any]], count: int) -> None:
    """Wires from a mux up to each NIU, spread across the mux's width."""
    for i, data in enumerate(lines, 1):
        data[0] = math.floor(mux3.right - mux_pad - (mux3.w - mux_pad * 2) * ((i - 1) / count) + 0.5)
        multi_line_with_gaps(out, data)


def pcie(direction: str, arch: str) -> str:
    out = Svg()
    nul = Svg()
    svg_start(out, 790, 535)

    niu, _tiles, cdc_x = nius(out, None, 85, 2, "->" if direction == "H2D" else "<-", "P")
    mux_pad = 15
    m = mux(
        nul if (arch == "BH" and direction == "H2D") else out,
        dict(right=niu[0].x - 100, w=10, y=niu[0].y_middle - mux_pad, bottom=niu[-1].y_middle + mux_pad),
        "<",
    )
    for n in niu:
        if direction == "H2D":
            thick_arrow(out, m.right + 0.5, n.y_middle, "->", n.x - 1, n.y_middle, "black", 1)
        else:
            thick_arrow(out, m.right + 1, n.y_middle, "<-", n.x - 0.5, n.y_middle, "black", 1)

    # H2D only (laid out in both directions)
    h2d = out if direction == "H2D" else nul
    mux3 = mux(h2d, dict(x=niu[1].x, w=mux_pad * 3, y=niu[-1].bottom + 30, h=10), "v")
    y = mux3.y - 1
    niu_fan(
        h2d,
        mux3,
        mux_pad,
        [
            [None, y, "^", niu[1].bottom + 2],
            [None, y, "^", niu[1].bottom + 5, " ^", niu[1].y - 5, "^", niu[0].bottom + 2],
        ],
        1,
    )
    tlbs = rect_text(
        h2d,
        dict(right=m.x - 20, y_middle=m.y_middle, w=100, h=55, color=XU_COLOR),
        ["Configurable", "TLBs" + (", H→N" if arch == "BH" else "")],
    )
    thick_arrow(h2d, tlbs.right + 0.5, tlbs.y_middle, "->", m.x - 1, tlbs.y_middle, "black", 1)
    apb0 = rect_text(h2d, dict(x=tlbs.x, y=tlbs.bottom + 20, w=55, h=55, color=XU_COLOR), ["AXI /", "/ APB"])
    apb1 = rect_text(h2d, dict(x=tlbs.x, y=apb0.bottom + 20, w=55, h=55, color=XU_COLOR), ["AXI /", "/ APB"])
    multi_line(h2d, [apb0.right + 1, apb0.y_middle, ">", (apb0.right + tlbs.right) * 0.5, "^", tlbs.bottom + 2])
    multi_line(h2d, [apb1.right + 1, apb1.y_middle, ">", mux3.x_middle, "^", mux3.bottom + 2])
    to_arc_y0 = apb1.bottom + 20 + tlbs.h * 0.5
    to_arc_y1 = 510
    to_arc_x = 400
    mux2 = mux(h2d, dict(right=tlbs.x - 20, w=10, y=tlbs.y_middle - mux_pad, bottom=to_arc_y0 + mux_pad), "<")
    for box in (tlbs, apb0, apb1):
        thick_arrow(h2d, mux2.right + 0.5, box.y_middle, "->", box.x - 1, box.y_middle, "black", 1)
    multi_line(h2d, [mux2.right + 0.5, to_arc_y0, ">", to_arc_x, "v", to_arc_y1], thick=1)

    above_cdc = Svg()
    pcie_ctrl = rect_text(
        above_cdc,
        dict(right=mux2.x - 20, y=tlbs.y, w=180, h=350, h_text=320, color=XU_COLOR),
        ["PCI Express", "Controller", "and", "PHY"],
    )
    multi_line(
        out,
        [0, pcie_ctrl.y - 50, ">", pcie_ctrl.x_middle, "v", pcie_ctrl.bottom + 50, "<", 0],
        color=CDC_COLOR,
        stroke_width=3,
        head=False,
    )
    if arch == "BH" and direction == "H2D":
        cdc(out, "AXI Clock", pcie_ctrl.x_middle, pcie_ctrl.y - 70, None)
        cdc(out, "PCI Express Clock", pcie_ctrl.x_middle, pcie_ctrl.y - 25, None)
    else:
        cdc(out, "PCI Express Clock", pcie_ctrl.x_middle, pcie_ctrl.y - 25, "AXI Clock")
    if direction == "H2D":
        cdc(out, "PCI Express Clock", pcie_ctrl.x_middle, pcie_ctrl.bottom + 25, "AXI Clock")
    cdc(out, "AXI Clock", cdc_x, 350, "AI Clock")
    out.put(str(above_cdc))
    grey = 'black" fill-opacity="25%'
    iatu = rect_text(
        out, dict(x=pcie_ctrl.x + 20, y_middle=(tlbs.bottom + apb0.y) * 0.5, w=110, h=40, color=grey), ["Inbound iATU"]
    )
    oatu = rect_text(
        out,
        dict(right=pcie_ctrl.right - 20, bottom=pcie_ctrl.bottom - 20, w=iatu.w, h=iatu.h, color=grey),
        ["Outbound iATU"],
    )
    dma = rect_text(
        out, dict(x=pcie_ctrl.x + 20, bottom=oatu.y - 20, w=pcie_ctrl.w - 40, h=40, color=grey), ["DMA Engines"]
    )
    resp_color = REQ_COLOR + '" fill-opacity="40%'
    if direction == "H2D":
        thick_arrow(out, pcie_ctrl.x - 12, iatu.y_middle, "->", iatu.x - 1, iatu.y_middle, REQ_COLOR, 1)
        text(out, pcie_ctrl.x - 17, iatu.y_middle + 2, "end", "middle", "From Host MMU")
        x = pcie_ctrl.x - 32
        thick_arrow(out, x, oatu.y_middle, "<-", pcie_ctrl.x - 0.5, oatu.y_middle, resp_color, 1)
        text(out, x - 5, oatu.y_middle + 2, "end", "middle", "To Host")
        thick_arrow(out, iatu.right + 0.5, iatu.y_middle, "->", mux2.x - 1, iatu.y_middle, "black", 1)
        x = math.floor((dma.right + iatu.right) * 0.5 + 0.5)
        thick_arrow(out, x, dma.y - 0.5, "--", x, iatu.y_middle, "black", 1)
        if arch == "BH":
            msi = rect_text(
                out,
                dict(right=tlbs.right, x=pcie_ctrl.right - 70, bottom=tlbs.y - 20, h=40, color=XU_COLOR),
                ["Interrupt Receiver (RP only)"],
            )
            multi_line(out, [(msi.x + pcie_ctrl.right) * 0.5, pcie_ctrl.y - 1, "^", msi.bottom + 2])
            thick_arrow(out, msi.right + 0.5, msi.y_middle, "->", m.x - 1, msi.y_middle, "black", 1)
            mux(out, dict(x=m.x, w=m.w, y=msi.y_middle - mux_pad - m.w * 0.5, bottom=m.bottom), "<")
    else:
        x = pcie_ctrl.x - 32
        thick_arrow(out, x, iatu.y_middle, "->", pcie_ctrl.x - 1, iatu.y_middle, resp_color, 1)
        text(out, x - 5, iatu.y_middle + 2, "end", "middle", "From Host")
        thick_arrow(out, pcie_ctrl.x - 12, oatu.y_middle, "<-", oatu.x - 0.5, oatu.y_middle, REQ_COLOR, 1)
        text(out, pcie_ctrl.x - 17, oatu.y_middle + 2, "end", "middle", "To Host IOMMU")
        x = math.floor((dma.x + oatu.x) * 0.5 + 0.5)
        thick_arrow(out, x, dma.bottom + 0.5, "--", x, oatu.y_middle, REQ_COLOR, 1)

        apb0 = rect_text(
            out, dict(x=pcie_ctrl.right + 20, y_middle=dma.y_middle, w=55, h=55, color=XU_COLOR), ["APB /", "/ AXI"]
        )
        multi_line(out, [apb0.x - 1, apb0.y_middle, "<", pcie_ctrl.right + 2])
        mux2 = mux(out, dict(x=apb0.right + 20, w=10, y=m.y_middle - mux_pad, bottom=oatu.y_middle + mux_pad + 5), "<")
        if arch != "BH":
            thick_arrow(out, mux2.right + 1, m.y_middle, "<-", m.x - 0.5, m.y_middle, "black", 1)
        thick_arrow(out, apb0.right + 1, apb0.y_middle, "<-", mux2.x - 0.5, apb0.y_middle, "black", 1)
        thick_arrow(out, oatu.right + 1, oatu.y_middle, "<-", mux2.x - 0.5, oatu.y_middle, "black", 1)
        to_arc_x = 280
        if arch == "BH":
            arc_tlbs = rect_text(
                out,
                dict(x=mux2.right + 20, bottom=mux2.bottom, w=100, h=55, color=XU_COLOR),
                ["Configurable", "TLBs, H←A"],
            )
            noc_tlbs = rect_text(
                out,
                dict(x=mux2.right + 20, bottom=arc_tlbs.y - 20, w=100, h=55, color=XU_COLOR),
                ["Configurable", "TLBs, H←N"],
            )
            for tlb in (arc_tlbs, noc_tlbs):
                thick_arrow(out, mux2.right + 1, tlb.y_middle, "<-", tlb.x - 0.5, tlb.y_middle, "black", 1)
            apb1 = rect_text(
                out,
                dict(x=pcie_ctrl.right + 20, y=mux2.y + mux2.w * 0.5, w=55, h=55, color=XU_COLOR),
                ["APB /", "/ AXI"],
            )
            thick_arrow(out, apb1.right + 1, apb1.y_middle, "<-", mux2.x - 0.5, apb1.y_middle, "black", 1)
            to_serdes_y = 30
            multi_line(out, [apb1.x_middle, apb1.y - 1, "^", to_serdes_y])
            text(out, apb1.x_middle, to_serdes_y - 7, "middle", "auto", "To Serdes Configuration")
            multi_line_with_gaps(
                out,
                [
                    apb0.x_middle,
                    apb0.bottom + 1,
                    "v",
                    oatu.y_middle - 5,
                    " v",
                    oatu.y_middle + 5,
                    "v",
                    pcie_ctrl.bottom - 5,
                    ">",
                    arc_tlbs.x_middle,
                    "^",
                    arc_tlbs.bottom + 2,
                ],
            )
            multi_line(
                out,
                [
                    to_arc_x,
                    to_arc_y1,
                    "^",
                    pcie_ctrl.bottom + 20,
                    ">",
                    arc_tlbs.right + 20,
                    "^",
                    arc_tlbs.y_middle,
                    "<",
                    arc_tlbs.right + 1,
                ],
                thick=1,
            )
            multi_line_with_gaps(
                out,
                [
                    apb0.x_middle,
                    apb0.y - 1,
                    "^",
                    noc_tlbs.y - ((pcie_ctrl.bottom - 5) - arc_tlbs.bottom),
                    ">",
                    mux2.x - 4,
                    " >",
                    mux2.right + 4,
                    ">",
                    noc_tlbs.x_middle,
                    "v",
                    noc_tlbs.y - 2,
                ],
            )
            multi_line(
                out,
                [
                    m.x,
                    m.y_middle,
                    "<",
                    m.x - 20,
                    "v",
                    (m.bottom + noc_tlbs.y) * 0.5,
                    ">",
                    noc_tlbs.right + 20,
                    "v",
                    noc_tlbs.y_middle,
                    "<",
                    noc_tlbs.right + 1,
                ],
                thick=1,
            )
        else:
            multi_line(
                out,
                [
                    to_arc_x,
                    to_arc_y1,
                    "^",
                    pcie_ctrl.bottom + 20,
                    ">",
                    mux2.right + 20,
                    "^",
                    mux2.bottom - mux_pad * 3,
                    "<",
                    mux2.right + 1,
                ],
                thick=1,
            )
    if arch == "BH":
        to_arc_x = to_arc_x + 35 + (10 if direction == "D2H" else 0)
    out.putf(
        '<text x="%d" y="%d" text-anchor="middle" dominant-baseline="hanging">%s ARC%s</text>',
        to_arc_x,
        to_arc_y1 + 5,
        "To" if direction == "H2D" else "From",
        " (PCIe 1 only)" if arch == "BH" else "",
    )
    out.put("</svg>\n")
    return str(out)


def arc(direction: str) -> str:
    out = Svg()
    nul = Svg()
    above_cdc = Svg()
    svg_start(out, 790, 450)

    niu, _tiles, cdc_x = nius(out, None, None, 2, "->" if direction == "H2D" else "<-", "A")
    mux_pad = 15
    h2d = out if direction == "H2D" else nul
    noc_tlbs: list[Box] = []
    for n in niu:
        tlb = rect_text(
            h2d, dict(right=niu[0].x - 50, y_middle=n.y_middle, w=100, h=55, color=XU_COLOR), ["Configurable", "TLBs"]
        )
        thick_arrow(h2d, tlb.right + 0.5, tlb.y_middle, "->", n.x - 1, tlb.y_middle, "black", 1)
        noc_tlbs.append(tlb)
    m = mux(
        h2d,
        dict(right=noc_tlbs[0].x - 20, w=10, y=noc_tlbs[0].y_middle - mux_pad, bottom=noc_tlbs[1].y_middle + mux_pad),
        "<",
    )
    noc_cfg_mux = mux(
        h2d, dict(x=noc_tlbs[0].right - mux_pad * 3, right=niu[1].x + mux_pad * 3, y=niu[-1].bottom + 30, h=10), "v"
    )
    xbar = rect_text(out, dict(right=m.x - 20, w=120, h=55 * 2 + 20, y=niu[0].y, color=XU_COLOR), ["ARC", "XBAR"])
    if direction == "D2H":
        m = mux(
            out,
            dict(right=niu[0].x - 100, w=10, y=niu[0].y_middle - mux_pad * 3, bottom=niu[-1].y_middle + mux_pad),
            "<",
        )
        noc_cfg_mux = mux(out, dict(x=niu[1].x, w=mux_pad * 3, y=niu[-1].bottom + 30, h=10), "v")
        noc_tlbs = []
    for n in noc_tlbs or niu:
        if direction == "H2D":
            thick_arrow(out, m.right + 0.5, n.y_middle, "->", n.x - 1, n.y_middle, "black", 1)
        else:
            thick_arrow(out, m.right + 1, n.y_middle, "<-", n.x - 0.5, n.y_middle, "black", 1)

    y = noc_cfg_mux.y - 1
    for i, data in enumerate(
        [
            [None, y, "^", niu[1].bottom + 2],
            [None, y, "^", niu[1].bottom + 5, " ^", niu[1].y - 5, "^", niu[0].bottom + 2],
        ],
        1,
    ):
        data[0] = math.floor(noc_cfg_mux.right - mux_pad * i)
        multi_line_with_gaps(out, data)
    if noc_tlbs:
        for i, data in enumerate(
            [
                [None, y, "^", noc_tlbs[1].bottom + 5, " ^", noc_tlbs[1].y - 5, "^", noc_tlbs[0].bottom + 2],
                [None, y, "^", noc_tlbs[1].bottom + 2],
            ],
            1,
        ):
            data[0] = math.floor(noc_cfg_mux.x + mux_pad * i)
            multi_line_with_gaps(out, data)

    niu_y = (niu[0].y_middle + niu[1].y_middle) * 0.5
    if direction == "H2D":
        thick_arrow(above_cdc, xbar.right + 0.5, niu_y, "->", m.x - 1, niu_y, "black", 1)
        gtlb = rect_text(
            out,
            dict(right=xbar.x_middle - 10, bottom=xbar.y - 20, w=100, h=55, color=XU_COLOR),
            ["Configurable", "TLBs"],
        )
        ftlb = rect_text(
            out, dict(x=xbar.x_middle + 10, bottom=xbar.y - 20, w=100, h=55, color=XU_COLOR), ["Fixed", "TLBs"]
        )
        pcie_y = gtlb.y - 20
        thick_arrow(above_cdc, gtlb.x_middle, gtlb.y - 0.5, "->", gtlb.x_middle, pcie_y, "black", 1)
        pcie_x = (ftlb.x + xbar.right) * 0.5
        thick_arrow(above_cdc, ftlb.x_middle, ftlb.y - 1, "<-", ftlb.x_middle, pcie_y, "black", 1)
        thick_arrow(out, pcie_x, xbar.y - 1, "<-", pcie_x, ftlb.bottom + 0.5, "black", 1)
        pcie_y = pcie_y - 5
        text(out, gtlb.right, pcie_y, "end", "auto", "To PCI Express")
        text(out, ftlb.x, pcie_y, "start", "auto", "From PCI Express")
    else:
        thick_arrow(above_cdc, xbar.right + 1, niu_y, "<-", m.x - 0.5, niu_y, "black", 1)
        gtlb = rect_text(
            out, dict(x_middle=xbar.x_middle, bottom=xbar.y - 20, w=100, h=55, color=XU_COLOR), ["Configurable", "TLBs"]
        )
        transfer_x = m.right + 17
        multi_line(
            above_cdc, [gtlb.right + 0.5, gtlb.y_middle, ">", transfer_x, "v", m.y + mux_pad, "<", m.right + 1], thick=1
        )
        to_dram_y = m.bottom + 80
        multi_line(
            out,
            [m.x - 0.5, m.bottom - mux_pad * 2, "<", m.x - 17, "v", m.bottom + 17, ">", transfer_x, "v", to_dram_y],
            thick=1,
        )
        text(out, transfer_x, to_dram_y + 5, "middle", "hanging", "To DRAM D0 tiles")
    gtlb_x = (max(gtlb.x, xbar.x) + min(gtlb.right, xbar.right)) * 0.5
    thick_arrow(out, gtlb_x, xbar.y + 0.5, "->", gtlb_x, gtlb.bottom + 1, "black", 1)

    apb = rect_text(out, dict(right=xbar.right, y=xbar.bottom + 20, w=55, h=55, color=XU_COLOR), ["AXI /", "/ APB"])
    thick_arrow(out, apb.x_middle, xbar.bottom + 0.5, "->", apb.x_middle, apb.y - 1, "black", 1)
    apb_mux = mux(out, dict(x=apb.x - 10, y=apb.bottom + 20, right=apb.right + 10, h=10), "^")
    reset_unit = rect_text(out, dict(right=apb.x - 20, w=100, h=apb.h, y=apb.y, color=XU_COLOR), ["Reset", "Unit"])
    multi_line(out, [apb.x_middle, apb.bottom + 1, "v", apb_mux.y - 2])
    multi_line(
        above_cdc,
        [
            apb_mux.right - mux_pad,
            apb_mux.bottom + 1,
            "v",
            apb_mux.bottom + 10,
            ">",
            noc_cfg_mux.x_middle,
            "^",
            noc_cfg_mux.bottom + 2,
        ],
    )
    multi_line(
        out,
        [
            apb_mux.x + mux_pad,
            apb_mux.bottom + 1,
            "v",
            apb_mux.bottom + 10,
            "<",
            reset_unit.right - reset_unit.w / 4,
            "^",
            reset_unit.bottom + 2,
        ],
    )
    apb_misc_y = apb_mux.bottom + 30
    multi_line(out, [apb_mux.x_middle, apb_mux.bottom + 1, "v", apb_misc_y])
    text(out, apb_mux.x_middle, apb_misc_y + 5, "middle", "hanging", "SPI, I2C, eFuses, ...")
    reset_scratch = rect_text(
        out, dict(right=xbar.x - 20, w=60, h=55, y=reset_unit.bottom + 20, color=DATA_COLOR), ["Scratch", "8x 32b"]
    )
    multi_line(out, [(reset_unit.x + reset_scratch.right) * 0.5, reset_unit.bottom + 1, "v", reset_scratch.y - 2])
    csm = rect_text(
        out, dict(right=xbar.x - 20, w=100, h=(xbar.h - 20) * 0.5, y=xbar.y, color=DATA_COLOR), ["ARC CSM", "512 KiB"]
    )
    thick_arrow(out, csm.right + 1, csm.y_middle, "<-", xbar.x - 0.5, csm.y_middle, "black", 1)
    arc_cpu = rect_text(
        out,
        dict(right=xbar.x - 20, w=100, h=(xbar.h - 20) * 0.5, bottom=xbar.bottom, color=XU_COLOR),
        ["ARC CPU", "(4 cores)"],
    )
    thick_arrow(out, arc_cpu.right + 0.5, arc_cpu.y_middle, "->", xbar.x - 1, arc_cpu.y_middle, "black", 1)
    thick_arrow(out, arc_cpu.x_middle, arc_cpu.y - 0.5, "->", arc_cpu.x_middle, csm.bottom + 1, REQ_COLOR, 1)
    multi_line(out, [(reset_unit.x + arc_cpu.right) * 0.5, reset_unit.y - 1, "^", arc_cpu.bottom + 2])
    multi_line(
        out,
        [reset_unit.x - 1, reset_unit.y + reset_unit.h / 3, "<", arc_cpu.x - 10, "^", gtlb.y_middle, ">", gtlb.x - 2],
    )
    ref_cnt = rect_text(
        out, dict(right=arc_cpu.x - 35, w=80, h=apb.h, y=reset_unit.y, color=XU_COLOR), ["Cycle", "Counter"]
    )
    multi_line(above_cdc, [reset_unit.x - 1, reset_unit.y + reset_unit.h * 2 / 3, "<", ref_cnt.right + 2])
    cdc_x0 = 457
    cdc_y0 = 34
    cdc_y1 = apb_mux.bottom + 80
    multi_line(
        out,
        [
            cdc_x0,
            cdc_y0,
            "v",
            xbar.y - 13,
            "<",
            xbar.right + 10,
            "v",
            apb.bottom + 10,
            ">",
            cdc_x0 - 5,
            "v",
            cdc_y1,
            "<",
            5.5,
            "^",
            cdc_y0,
            ">",
            cdc_x0,
        ],
        color=CDC_COLOR,
        stroke_width=3,
        head=False,
    )
    multi_line(out, [140, cdc_y0, "v", cdc_y1], color=CDC_COLOR, stroke_width=3, head=False)
    cdc(out, "REF Clock", 140, cdc_y1 - 10, "ARC Clock")
    cdc(out, "ARC Clock", cdc_x0 - 5, cdc_y1 - 10, "AXI Clock")
    cdc(out, "AXI Clock", cdc_x, cdc_y1 - 10, "AI Clock")
    cdc(out, "AXI Clock", cdc_x, 37, "AI Clock")
    out.put(str(above_cdc))
    out.put("</svg>\n")
    return str(out)


def gddr() -> str:
    out = Svg()
    svg_start(out, 790, 730)

    niu, tiles, cdc_x = nius(out, None, None, 6, "<-", "D")
    mux_pad = 15
    m = mux(
        out, dict(right=niu[0].x - 100, w=10, y=niu[0].y_middle - mux_pad * 3, bottom=niu[-1].y_middle + mux_pad), "<"
    )
    for n in niu:
        thick_arrow(out, m.right + 1, n.y_middle, "<-", n.x - 2, n.y_middle, "black", 1)
    transfer_x = m.right + 17
    multi_line(out, [transfer_x, 25, "v", m.y + mux_pad, "<", m.right + 1], thick=1)
    text(out, transfer_x + 40, 20, "middle", "auto", "From ARC (D0 tiles only)")

    above_cdc = Svg()

    def channel(idx: int, y: float) -> tuple[Box, Box]:
        ctrl = rect_text(
            above_cdc,
            dict(right=m.x - 20, w=150, h=215, y=y, color=XU_COLOR),
            ["GDDR6", "Channel %d" % idx, "", "Controller", "and", "PHY"],
        )
        mem = rect_text(
            out, dict(right=ctrl.x - 40, w=ctrl.h, h=ctrl.h, y=ctrl.y, color=DATA_COLOR), ["GDDR6", "1 GiB"]
        )
        thick_arrow(out, mem.right + 1, mem.y_middle, "<>", ctrl.x - 1, mem.y_middle, REQ_COLOR, 1)
        return ctrl, mem

    c0, _m0 = channel(0, m.y + 15)
    c1, m1 = channel(1, c0.bottom + 20)
    for c in (c0, c1):
        thick_arrow(out, c.right + 1, c.y_middle, "<-", m.x - 0.5, c.y_middle, "black", 1)
    cdc_x0 = c0.x + 25
    cdc_y0 = c0.y - 50
    multi_line(
        out,
        [cdc_x0, cdc_y0, "v", c1.bottom + 50, "<", m1.x - 50, "^", cdc_y0, ">", cdc_x0],
        color=CDC_COLOR,
        stroke_width=3,
        head=False,
    )
    cdc(out, "GDDR Clock", cdc_x0, c0.y - 25, "AXI Clock")
    cdc(out, "AXI Clock", cdc_x, 37, "AI Clock")
    out.put(str(above_cdc))
    apb = rect_text(
        out, dict(right=m.x - 20, bottom=m.bottom - (c0.y - m.y), w=55, h=55, color=XU_COLOR), ["APB /", "/ AXI"]
    )
    thick_arrow(out, apb.right + 1, apb.y_middle, "<-", m.x - 0.5, apb.y_middle, "black", 1)
    mux2 = mux(out, dict(right=apb.x - 20, w=10, y=apb.y - 10, bottom=apb.bottom + 10), ">")
    multi_line(out, [apb.x - 1, apb.y_middle, "<", mux2.right + 2])
    multi_line(out, [mux2.x - 1, mux2.y + mux_pad, "<", mux2.x - 8, "^", c1.bottom + 2])
    multi_line_with_gaps(
        out, [mux2.x - 1, mux2.y_middle, "<", mux2.x - 8 - 15, "^", c1.bottom + 4, " ^", c1.y - 4, "^", c0.bottom + 2]
    )
    mux3 = mux(out, dict(x=niu[1].x, right=niu[0].right, y=niu[-1].bottom + 30, h=10), "v")
    multi_line(
        out,
        [
            mux2.x - 1,
            mux2.bottom - mux_pad,
            "<",
            mux2.x - 8,
            "v",
            mux3.bottom + 15,
            ">",
            mux3.x_middle,
            "^",
            mux3.bottom + 2,
        ],
    )
    y = mux3.y - 1
    niu_fan(
        out,
        mux3,
        mux_pad,
        [
            [None, y, "^", niu[5].bottom + 2],
            [None, y, "^", niu[5].bottom + 5, " ^", niu[5].y - 5, "^", niu[4].bottom + 2],
            [None, y, "^", tiles[2].bottom + 5, " ^", tiles[1].bottom + 11, "^", niu[3].bottom + 2],
            [
                None,
                y,
                "^",
                tiles[2].bottom + 5,
                " ^",
                tiles[1].bottom + 11,
                "^",
                niu[3].bottom + 5,
                " ^",
                niu[3].y - 5,
                "^",
                niu[2].bottom + 2,
            ],
            [None, y, "^", tiles[2].bottom + 5, " ^", tiles[0].bottom + 11, "^", niu[1].bottom + 2],
            [
                None,
                y,
                "^",
                tiles[2].bottom + 5,
                " ^",
                tiles[0].bottom + 11,
                "^",
                niu[1].bottom + 5,
                " ^",
                niu[1].y - 5,
                "^",
                niu[0].bottom + 2,
            ],
        ],
        5,
    )
    out.put("</svg>\n")
    return str(out)


def l2cpu(direction: str) -> str:
    out = Svg()
    nul = Svg()
    svg_start(out, 790, 715)
    tl_color = REQ_COLOR

    def hart(hart_i: int) -> Box:
        y0 = 40 + 160 * hart_i
        x280 = rect_text(out, dict(x=5.5, y=y0, w=60, h=140, color=XU_COLOR), ["x280", "Hart %d" % hart_i])
        l1d = rect_text(out, dict(x=x280.right + 20, y=x280.y, w=62, h=50, color=DATA_COLOR), ["L1 D$", "32 KiB"])
        l1i = rect_text(out, dict(x=l1d.x, y=l1d.bottom + 10, w=l1d.w, h=l1d.h, color=DATA_COLOR), ["L1 I$", "32 KiB"])
        mmu = rect_text(out, dict(x=l1d.right + 20, y=x280.y, w=58, h=x280.h, color=XU_COLOR), ["MMU", "and", "BEU"])
        l2 = rect_text(
            out,
            dict(x=mmu.right + 20, y_middle=(l1d.y_middle + l1i.y_middle) * 0.5, w=70, h=70, color=DATA_COLOR),
            ["L2 $", "128 KiB"],
        )
        for l1 in (l1d, l1i):
            thick_arrow(out, x280.right + 0.5, l1.y_middle, "--", l1.x - 0.5, l1.y_middle, tl_color, 1)
            thick_arrow(out, l1.right + 0.5, l1.y_middle, "--", mmu.x - 0.5, l1.y_middle, tl_color, 1)
        return Box(x280=x280, mmu=mmu, l2=l2)

    niu, _tiles, cdc_x = nius(out, None, 85, 2, "->" if direction == "H2D" else "<-", "C")
    mux_pad = 15
    niu_mux = mux(
        out, dict(right=niu[0].x - 40, w=10, y=niu[0].y_middle - mux_pad, bottom=niu[-1].y_middle + mux_pad), "<"
    )
    for n in niu:
        if direction == "H2D":
            thick_arrow(out, niu_mux.right + 0.5, n.y_middle, "->", n.x - 1, n.y_middle, "black", 1)
        else:
            thick_arrow(out, niu_mux.right + 1, n.y_middle, "<-", n.x - 0.5, n.y_middle, "black", 1)
    mux3 = mux(out, dict(x=niu[1].x, w=mux_pad * 3, y=niu[-1].bottom + 30, h=10), "v")
    y = mux3.y - 1
    niu_fan(
        out,
        mux3,
        mux_pad,
        [
            [None, y, "^", niu[1].bottom + 2],
            [None, y, "^", niu[1].bottom + 3, " ^", niu[1].y - 3, "^", niu[0].bottom + 2],
        ],
        1,
    )
    harts = [hart(i) for i in range(4)]
    main_mux = mux(out, dict(x=harts[1].l2.right + 20, w=10, y=36, bottom=harts[3].x280.bottom), ">")
    for h in harts:
        x280, mmu, l2 = h.x280, h.mmu, h.l2
        thick_arrow(out, mmu.right + 0.5, l2.y_middle, "--", l2.x - 0.5, l2.y_middle, tl_color, 1)
        thick_arrow(out, l2.right + 0.5, l2.y_middle, "->", main_mux.x - 1, l2.y_middle, tl_color, 1)
        uc_y = mmu.bottom - 10
        thick_arrow(out, x280.right + 0.5, uc_y, "--", mmu.x - 0.5, uc_y, tl_color, 1)
        thick_arrow(out, mmu.right + 0.5, uc_y, "->", main_mux.x - 1, uc_y, tl_color, 1)
        y = l2.y_middle + 16
        spacing = 10
        multi_line_with_gaps(
            out,
            [
                main_mux.right,
                y,
                ">",
                main_mux.right + 10,
                "v",
                y + spacing,
                "<",
                main_mux.right + 3,
                " <",
                main_mux.x - 3,
                "<",
                l2.right + 2,
            ],
            color=tl_color,
        )
        y = y + spacing * 2
        multi_line_with_gaps(
            out,
            [
                main_mux.right,
                y,
                ">",
                main_mux.right + 10,
                "v",
                y + spacing,
                "<",
                main_mux.right + 3,
                " <",
                main_mux.x - 3,
                "<",
                mmu.right + 2,
            ],
            color=tl_color,
        )
        y = y + spacing * 2
        multi_line_with_gaps(
            out,
            [
                main_mux.right,
                y,
                ">",
                main_mux.right + 10,
                "v",
                y + spacing,
                "<",
                main_mux.right + 3,
                " <",
                main_mux.x - 3,
                "<",
                mmu.right + 3,
                " <",
                mmu.x - 3,
                "<",
                x280.right + 2,
            ],
            color=tl_color,
        )
    l3 = rect_text(out, dict(x=main_mux.right + 20, y=100, w=60, h=380, color=DATA_COLOR), ["L3 $", "2 MiB"])
    dma = rect_text(out, dict(x=l3.x, bottom=l3.y - 20, w=l3.w, h=60, color=XU_COLOR), ["DMA", "Engine"])
    post_l3_mux = mux(
        nul if direction == "D2H" else out,
        dict(x=l3.right + 20, w=10, y=dma.y_middle - mux_pad, bottom=l3.bottom + 50),
        ">",
    )
    l3_y = (harts[1].mmu.bottom + harts[2].mmu.y) * 0.5
    thick_arrow(out, main_mux.right + 0.5, l3_y, "->", l3.x - 1, l3_y, tl_color, 1)
    multi_line(out, [main_mux.right, dma.bottom - 8, ">", dma.x - 2])
    if direction == "H2D":
        thick_arrow(out, dma.right + 0.5, dma.y_middle, "->", post_l3_mux.x - 1, dma.y_middle, "black", 1)
        multi_line(out, [dma.x, dma.y + 8, "<", main_mux.x - 20, "v", harts[0].l2.y - 10, ">", main_mux.x - 1], thick=1)
        thick_arrow(out, l3.right + 0.5, l3.y_middle, "->", post_l3_mux.x - 1, l3.y_middle, "black", 1)
        uc_y = post_l3_mux.bottom - mux_pad - 2
        thick_arrow(out, main_mux.right + 0.5, uc_y, "->", post_l3_mux.x - 1, uc_y, "black", 1)
    multi_line(
        out, [main_mux.right, post_l3_mux.bottom - mux_pad - 16, ">", l3.x_middle, "^", l3.bottom + 2], color=tl_color
    )
    tlbs = rect_text(
        out,
        dict(x=post_l3_mux.right + 20, right=niu_mux.x - 20, y_middle=niu_mux.y_middle, h=36, color=XU_COLOR),
        "TLBs",
    )
    if direction == "H2D":
        thick_arrow(out, post_l3_mux.right + 0.5, tlbs.y_middle, "->", tlbs.x - 1, tlbs.y_middle, "black", 1)
        thick_arrow(out, tlbs.right + 0.5, tlbs.y_middle, "->", niu_mux.x - 1, tlbs.y_middle, "black", 1)
    peripherals = rect_text(
        out, dict(x=l3.x, y=post_l3_mux.bottom + 10, w=240, h=36, color=XU_COLOR), ["External Peripherals"]
    )
    msi_catcher = rect_text(
        out, dict(right=peripherals.right, y=peripherals.bottom + 20, w=80, h=52, color=XU_COLOR), ["MSI", "Catcher"]
    )
    scratch = rect_text(
        out,
        dict(right=msi_catcher.x - 20, y=peripherals.bottom + 20, w=80, h=msi_catcher.h, color=DATA_COLOR),
        ["Scratch", "64 Bytes"],
    )
    for box in (msi_catcher, scratch):
        multi_line(out, [box.x_middle, peripherals.bottom, "v", box.y - 2])
    thick_arrow(
        out, main_mux.right + 0.5, peripherals.y_middle, "->", peripherals.x - 1, peripherals.y_middle, "black", 1
    )
    multi_line(out, [tlbs.x_middle, peripherals.y, "^", tlbs.bottom + 2])
    multi_line(out, [peripherals.right, peripherals.y_middle, ">", mux3.x_middle, "^", mux3.bottom + 2])
    for i in range(4):
        segments = [
            peripherals.x + 10 + i * 12,
            peripherals.bottom,
            "v",
            main_mux.bottom + 15 + 10 * i,
            "<",
            harts[1].x280.right - 10 - 14 * i,
        ]
        for j in range(4):
            x280 = harts[3 - j].x280
            if i == j:
                segments += ["^", x280.bottom + 2]
                break
            segments += ["^", x280.bottom + 3, " ^", x280.y - 3]
        multi_line_with_gaps(out, segments)
    if direction == "D2H":
        multi_line(
            out,
            [
                niu_mux.x,
                niu[0].y_middle + 8,
                "<",
                niu_mux.x - 34,
                "^",
                5.5,
                "<",
                main_mux.x - 40,
                "v",
                harts[0].l2.y - 10,
                ">",
                main_mux.x - 1,
            ],
            thick=1,
        )
        multi_line(out, [niu_mux.x, niu[1].y_middle - 8, "<", niu_mux.x - 34, "v", peripherals.y - 1], thick=1)
    else:
        y0 = post_l3_mux.bottom - (tlbs.y_middle - post_l3_mux.y)
        dx = peripherals.right + 60
        dy = msi_catcher.bottom + 25
        out.putf(
            '<rect x="%g" y="%g" width="%g" height="%g" stroke="transparent" fill="white"/>',
            tlbs.x_middle - 3,
            y0 - 5,
            mux3.x_middle - tlbs.x_middle + 6,
            10,
        )
        multi_line(out, [post_l3_mux.right, y0, ">", dx, "v", dy], thick=1)
        text(out, dx + 18, dy + 7, "end", "hanging", "To DRAM tile")
    cdc(out, "L2SYS", cdc_x, 350, None)
    cdc(out, "Clock", cdc_x, 370, "AI Clock")
    out.put("</svg>\n")
    return str(out)


def diagrams() -> dict[str, str]:
    return {
        "EdgeTile_ARC_H2D.svg": arc("H2D"),
        "EdgeTile_ARC_D2H.svg": arc("D2H"),
        "EdgeTile_GDDR.svg": gddr(),
        "EdgeTile_PCIe_H2D.svg": pcie("H2D", "WH"),
        "EdgeTile_PCIe_D2H.svg": pcie("D2H", "WH"),
        "EdgeTile_BH_PCIe_H2D.svg": pcie("H2D", "BH"),
        "EdgeTile_BH_PCIe_D2H.svg": pcie("D2H", "BH"),
        "EdgeTile_BH_L2CPU_H2D.svg": l2cpu("H2D"),
        "EdgeTile_BH_L2CPU_D2H.svg": l2cpu("D2H"),
    }
