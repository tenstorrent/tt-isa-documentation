# SPDX-FileCopyrightText: © 2025 Tenstorrent AI ULC
#
# SPDX-License-Identifier: Apache-2.0

import itertools
from collections.abc import Sequence

from drawing import *


def overlay_stream() -> str:
    out = Svg()
    w = 930
    svg_start(out, w, 735)

    def v_chain(components: Sequence[Box], direction: str = "v") -> float | None:
        x = None
        for frm, to in itertools.pairwise(components):
            x = (max(frm.x, to.x) + min(frm.right, to.right)) * 0.5
            if direction == "v":
                multi_line(out, [x, frm.bottom + 1, "v", to.y - 2])
            else:
                multi_line(out, [x, to.y - 1, "^", frm.bottom + 2])
        return x

    def h_chain(components: Sequence[Box], direction: str = ">") -> None:
        for frm, to in itertools.pairwise(components):
            y = (max(frm.y, to.y) + min(frm.bottom, to.bottom)) * 0.5
            if to.rhombus:
                y = to.y_middle
            if frm.rhombus:
                y = frm.y_middle
            if direction == ">":
                multi_line(out, [frm.right + 1, y, ">", to.x - 2])
            else:
                multi_line(out, [to.x - 1, y, "<", frm.right + 2])

    def data_chain(components: Sequence[Box]) -> None:
        for frm, to in itertools.pairwise(components):
            y = (max(frm.y, to.y) + min(frm.bottom, to.bottom)) * 0.5
            if to.mux:
                thick_arrow(out, frm.right + 0.5, y, "--", to.x - 0.5, y, INSN_COLOR, 1)
            else:
                thick_arrow(out, frm.right + 0.5, y, "->", to.x - 1, y, INSN_COLOR, 1)

    def text(x: float, y: float, anchor: str, baseline: str, s: str) -> None:
        out.putf('<text x="%d" y="%d" text-anchor="%s" dominant-baseline="%s">%s</text>', x, y, anchor, baseline, s)

    y_spacing = 20
    x_spacing = 20
    xu_h = 46
    idle = rect_text(out, dict(x=114.5, y=5.5, w=180, h=xu_h, h_text=xu_h + 2, color=XU_COLOR), "Stream idle")
    rv_cfg = rect_text(
        out,
        dict(x=idle.x, y=idle.bottom + y_spacing, w=idle.w, h=xu_h, h_text=xu_h + 2, color=XU_COLOR),
        ["Software sets", "configuration"],
    )
    rv_start = rect_text(
        out,
        dict(x=rv_cfg.x, y=rv_cfg.bottom + y_spacing, w=rv_cfg.w, h=xu_h, h_text=xu_h + 2, color=XU_COLOR),
        ["Software starts", "the phase"],
    )
    flush = rect_text(
        out,
        dict(x=rv_start.x, y=rv_start.bottom + y_spacing, w=rv_start.w, h=xu_h, h_text=xu_h + 2, color=XU_COLOR),
        ["Wait for previous phase", "L1 reads to complete"],
    )
    any_msgs = rect_text(
        out,
        dict(x_middle=flush.x_middle, w=180, y=flush.bottom + y_spacing, h=130, rhombus=True, color=FE_COLOR),
        ["Expecting to", "handle any messages", "this phase?"],
    )
    pre_recv = rect_text(
        out,
        dict(x=flush.x, y=any_msgs.bottom + y_spacing, w=flush.w, h=xu_h, h_text=xu_h + 2, color=XU_COLOR),
        ["Handshake with", "configured source"],
    )
    header_array = rect_text(
        out,
        dict(
            x=pre_recv.right + x_spacing,
            y=pre_recv.bottom + y_spacing,
            w=120,
            h=xu_h,
            h_text=xu_h + 2,
            color=DATA_COLOR,
        ),
        ["Message header", "array (in L1)"],
    )
    meta_fifo = rect_text(
        out,
        dict(x=header_array.right + x_spacing, y=header_array.y, w=130, h=xu_h, h_text=xu_h + 2, color=DATA_COLOR),
        ["Message metadata", "FIFO (in stream)"],
    )
    recv_buf = rect_text(
        out,
        dict(
            x=header_array.x,
            y=header_array.bottom + y_spacing,
            right=meta_fifo.right,
            h=xu_h,
            h_text=xu_h + 2,
            color=DATA_COLOR,
        ),
        ["Receive buffer", "FIFO (in L1)"],
    )
    recv_one = rect_text(
        out,
        dict(
            x=pre_recv.x,
            y_middle=(header_array.y_middle + recv_buf.y_middle) * 0.5,
            w=pre_recv.w,
            h=xu_h * 1.75,
            h_text=xu_h * 1.75 + 2,
            color=XU_COLOR,
        ),
        ["Receive configured", "number of messages", "from configured source"],
    )
    tx_one = rect_text(
        out,
        dict(
            x=recv_buf.right + x_spacing,
            y=recv_one.y,
            w=recv_one.w,
            h=recv_one.h,
            h_text=recv_one.h_text,
            color=XU_COLOR,
        ),
        ["Transmit configured", "number of messages to", "configured destination"],
    )
    pre_tx = rect_text(
        out,
        dict(x=tx_one.x, y=pre_recv.y, w=tx_one.w, h=pre_recv.h, h_text=pre_recv.h_text, color=XU_COLOR),
        ["Handshake with", "configured destination"],
    )
    l1_fifo = rect_text(
        out,
        dict(
            x_middle=(recv_buf.right + tx_one.x) * 0.5,
            y=recv_buf.bottom + y_spacing,
            w=meta_fifo.w,
            h=meta_fifo.h,
            h_text=meta_fifo.h_text,
            color=DATA_COLOR,
        ),
        ["L1 read complete", "FIFO (in stream)"],
    )
    partial_flush = rect_text(
        out,
        dict(x=tx_one.x, y=l1_fifo.bottom + y_spacing, w=flush.w, h=flush.h, h_text=flush.h_text, color=XU_COLOR),
        ["Wait for destination", "mostly (or entirely) done"],
    )
    text(any_msgs.right + 5, any_msgs.y_middle - 4, "start", "auto", "No")

    y_pad_mux = 15
    y_space_mux = 24
    mux_labels = ["Software", "NoC", "Ethernet", "Gather in"]
    mux_y1 = recv_one.y_middle - (len(mux_labels) - 1) * y_space_mux * 0.5
    mux_yn = mux_y1 + (len(mux_labels) - 1) * y_space_mux
    recv_mux = mux(out, dict(right=recv_one.x - x_spacing, y=mux_y1 - y_pad_mux, bottom=mux_yn + y_pad_mux, w=10), ">")
    for i, label in enumerate(mux_labels):
        x = recv_mux.x - 10
        y = mux_y1 + i * y_space_mux
        text(x - 1, y + 2, "end", "middle", label)
        data_chain([Box(y=y, bottom=y, right=x), recv_mux])
    mux_labels[-1] = "Gather out"
    tx_mux = mux(out, dict(x=tx_one.right + x_spacing, y=mux_y1 - y_pad_mux, bottom=mux_yn + y_pad_mux, w=10), "<")
    for i, label in enumerate(mux_labels):
        x = tx_mux.right + 15
        y = mux_y1 + i * y_space_mux
        text(x + 1, y + 2, "start", "middle", label)
        data_chain([tx_mux, Box(y=y, bottom=y, x=x)])
    multi_line(out, [recv_one.x_middle, recv_one.bottom + 1, "v", partial_flush.y_middle, ">", partial_flush.x - 2])

    hs_width = 35
    y0 = pre_recv.y + pre_recv.h / 4
    y1 = pre_recv.bottom - pre_recv.h / 4
    thick_arrow(out, pre_recv.x - hs_width, y0, "<-", pre_recv.x - 0.5, y0, INSN_COLOR, 1)
    thick_arrow(out, pre_recv.x - hs_width, y1, "->", pre_recv.x - 1, y1, INSN_COLOR, 1)
    thick_arrow(out, pre_tx.right + 1, y0, "<-", pre_tx.right + hs_width, y0, INSN_COLOR, 1)
    thick_arrow(out, pre_tx.right + 0.5, y1, "->", pre_tx.right + hs_width, y1, INSN_COLOR, 1)
    hs_cache = rect_text(
        out,
        dict(
            x_middle=pre_tx.right,
            bottom=pre_tx.y - y_spacing,
            w=meta_fifo.w,
            h=meta_fifo.h,
            h_text=meta_fifo.h_text,
            color=DATA_COLOR,
        ),
        ["Handshake cache", "(in overlay)"],
    )
    x0 = (hs_cache.x + pre_tx.right) * 0.5
    x1 = pre_tx.right + 20
    thick_arrow(out, x0, hs_cache.bottom + 0.5, "->", x0, pre_tx.y - 1, INSN_COLOR, 1)
    thick_arrow(out, x1, hs_cache.bottom + 1, "<-", x1, y0, INSN_COLOR, 1)

    v_chain([idle, rv_cfg, rv_start, flush, any_msgs, pre_recv, recv_one])
    multi_line(out, [any_msgs.x_middle, any_msgs.bottom + 5, ">", pre_tx.x_middle, "v", pre_tx.y - 2])
    text(any_msgs.x_middle - 4, any_msgs.bottom + 7, "end", "middle", "Yes")
    v_chain([pre_tx, tx_one, l1_fifo])
    v_chain([tx_one, Box(x=tx_one.x, right=tx_one.right, y=partial_flush.y)])
    v_chain([recv_buf, l1_fifo], "^")
    data_chain([recv_mux, recv_one, recv_buf, tx_one, tx_mux])
    data_chain([recv_one, header_array, meta_fifo, tx_one])
    thick_arrow(
        out, l1_fifo.x - 0.5 - x_spacing, l1_fifo.y_middle, "<-", l1_fifo.x - 0.5, l1_fifo.y_middle, INSN_COLOR, 1
    )
    text(l1_fifo.x - 1.5 - x_spacing - 1, l1_fifo.y_middle + 1, "end", "middle", "Flow control to source")

    fc_x = tx_mux.x - 80
    text(fc_x, l1_fifo.y_middle + 1, "start", "middle", "Flow control from destination")
    fc_x1 = fc_x - 10
    thick_arrow(out, fc_x1, l1_fifo.y_middle - 1, "--", fc_x - 2, l1_fifo.y_middle - 1, INSN_COLOR, 1)
    thick_arrow(out, fc_x1, tx_one.bottom + 2, "<>", fc_x1, partial_flush.y - 2, INSN_COLOR, 1)

    auto_start = rect_text(
        out,
        dict(
            x=rv_start.right + x_spacing,
            y_middle=rv_start.y_middle,
            w=any_msgs.w,
            h=any_msgs.h,
            rhombus=True,
            color=FE_COLOR,
        ),
        ["Configured to", "automatically", "start phase?"],
    )
    l1_cfg = rect_text(
        out,
        dict(
            x=auto_start.right + x_spacing,
            y_middle=auto_start.y_middle,
            w=rv_cfg.w,
            h=rv_cfg.h,
            h_text=rv_cfg.h_text,
            color=XU_COLOR,
        ),
        ["Load configuration", "for phase from L1"],
    )
    auto_cfg = rect_text(
        out,
        dict(
            x=l1_cfg.right + x_spacing,
            y_middle=l1_cfg.y_middle,
            w=any_msgs.w,
            h=any_msgs.h,
            rhombus=True,
            color=FE_COLOR,
        ),
        ["Has pointer", "to configuration for", "next phase?"],
    )
    for box, label in ((auto_start, "No"), (auto_cfg, "Yes")):
        text(box.x + 8, box.y_middle - 10, "end", "auto", label)
    text(auto_cfg.x_middle + 4, auto_cfg.y - 5, "start", "auto", "No")
    text(auto_start.x_middle + 4, auto_start.bottom + 5, "start", "hanging", "Yes")
    h_chain([rv_start, auto_start, l1_cfg, auto_cfg], "<")
    multi_line(
        out,
        [
            partial_flush.right + 1,
            partial_flush.y_middle,
            ">",
            w - 5.5,
            "^",
            auto_cfg.y_middle,
            "<",
            auto_cfg.right + 2,
        ],
    )
    multi_line(out, [any_msgs.right + 1, any_msgs.y_middle, ">", auto_cfg.x_middle, "^", auto_cfg.bottom + 2])
    multi_line(out, [auto_cfg.x_middle, auto_cfg.y - 1, "^", idle.y_middle, "<", idle.right + 2])
    multi_line(out, [auto_start.x_middle, auto_start.bottom + 1, "v", flush.bottom - flush.h / 4, "<", flush.right + 2])
    multi_line(out, [rv_cfg.right + 1, rv_cfg.y + rv_cfg.h / 4, ">", l1_cfg.x_middle, "v", l1_cfg.y - 2])
    text(rv_cfg.right + 5, rv_cfg.y + rv_cfg.h / 4 - 6, "start", "auto", "Optional")

    out.put("</svg>\n")
    return str(out)


def diagrams() -> dict[str, str]:
    return {"OverlayStream.svg": overlay_stream()}
