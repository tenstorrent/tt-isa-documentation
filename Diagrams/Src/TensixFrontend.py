# SPDX-FileCopyrightText: © 2025 Tenstorrent AI ULC
#
# SPDX-License-Identifier: Apache-2.0

import itertools
import math
from typing import Any

from drawing import *

MONO = '<tspan font-family="monospace">%s</tspan>'


def tensix_frontend(arch: str) -> str:
    out = Svg()
    if arch == "WH":
        svg_start(out, 1030, 910)
    else:
        svg_start(out, 1035, 996)

    def text(x: float, y: float, anchor: str, baseline: str, s: str) -> None:
        out.putf('<text x="%d" y="%d" text-anchor="%s" dominant-baseline="%s">%s</text>', x, y, anchor, baseline, s)

    x = 5.5 if arch == "WH" else 10.5
    fifo1_size = [32, 16, 16]
    x_spacing = 6
    y_spacing = 36
    line_spacing = 20
    wait_gates = []
    wait_cfgs = []
    for i in range(3):
        fifo1_y = 85
        auto_ttsync = None
        if arch != "WH":
            auto_ttsync = rect_text(out, dict(x=x, y=fifo1_y, w=155, h=50, color=XU_COLOR), ["T%d" % i, "Auto TTSync"])
            fifo1_y = auto_ttsync.bottom + y_spacing
        size = "%d" % fifo1_size[i] if arch == "WH" else "29-32"
        fifo1 = rect_text(out, dict(x=x, y=fifo1_y, w=155, h=30, color=DATA_COLOR), ["FIFO; %sx 32b" % size])

        mop_expander = rect_text(
            out,
            dict(x=fifo1.x, y=fifo1.bottom + y_spacing, right=fifo1.right, h=50, color=XU_COLOR),
            ["T%d" % i, "MOP Expander"],
        )
        mop_cfg = rect_text(
            out,
            dict(x=mop_expander.right + x_spacing, y=mop_expander.y, w=155, h=mop_expander.h, color=DATA_COLOR),
            ["Instructions and", "counts; 9x 32b"],
        )
        y = mop_expander.y + mop_expander.h * 0.3
        thick_arrow(out, mop_expander.right - 15, y, "<-", mop_cfg.x + 10, y, "black", 1.5)
        y = mop_expander.y + mop_expander.h * 0.7
        thick_arrow(out, mop_expander.right - 15, y, "<-", mop_cfg.x + 10, y, INSN_COLOR, 1.5)

        text_y = (auto_ttsync or fifo1).y - y_spacing
        for box in (auto_ttsync or fifo1, mop_cfg):
            base = "TENSIX_MOP_CFG_BASE" if box is mop_cfg else "INSTRN_BUF_BASE"
            for k, label in enumerate([MONO % base, "RISCV T%d" % i]):
                text(box.x_middle, text_y - 5 - k * line_spacing, "middle", "auto", label)
        multi_line(out, [mop_cfg.x_middle, text_y, "v", mop_cfg.y - 2])

        b_text_x = mop_cfg.x + 10
        dbg_text_x = b_text_x * 2 - mop_expander.x_middle

        b_mux = mux(
            out, dict(x=mop_expander.x_middle - 20, right=dbg_text_x + 20, y=mop_expander.bottom + 75, h=10), "v"
        )

        b_text_y = b_mux.y - y_spacing + 12
        for k, label in enumerate([MONO % ("INSTRN%s_BUF_BASE" % ("" if i == 0 else "%d" % i)), "RISCV B"]):
            text(b_text_x, b_text_y - 5 - k * line_spacing, "middle", "auto", label)
        for k, label in enumerate(["bus", "Debug"]):
            text(dbg_text_x, b_text_y - 5 - k * line_spacing, "middle", "auto", label)

        fifo2 = rect_text(
            out, dict(x=x, y=b_mux.bottom + y_spacing, w=fifo1.w, h=fifo1.h, color=DATA_COLOR), ["FIFO; 8x 32b"]
        )

        replay_expander = rect_text(
            out,
            dict(x=fifo2.x, y=fifo2.bottom + y_spacing, right=fifo2.right, h=50, color=XU_COLOR),
            ["T%d" % i, "Replay Expander"],
        )
        replay_cfg = rect_text(
            out,
            dict(
                x=replay_expander.right + x_spacing, y=replay_expander.y, w=155, h=replay_expander.h, color=DATA_COLOR
            ),
            ["Instruction buffer", "32x 32b"],
        )
        y = replay_expander.y + replay_expander.h * 0.3
        thick_arrow(out, replay_expander.right - 10, y, "->", replay_cfg.x + 15, y, INSN_COLOR, 1.5)
        y = replay_expander.y + replay_expander.h * 0.7
        thick_arrow(out, replay_expander.right - 15, y, "<-", replay_cfg.x + 10, y, INSN_COLOR, 1.5)

        fifo3 = rect_text(
            out, dict(x=x, y=replay_cfg.bottom + y_spacing, w=fifo1.w, h=fifo1.h, color=DATA_COLOR), ["FIFO; 2x 32b"]
        )

        wait_gate = rect_text(
            out,
            dict(x=fifo3.x, y=fifo3.bottom + y_spacing, right=fifo3.right, h=50, color=XU_COLOR),
            ["T%d" % i, "Wait Gate"],
        )
        wait_cfg = rect_text(
            out,
            dict(x=wait_gate.right + x_spacing, y=wait_gate.y, w=155, h=wait_gate.h, color=DATA_COLOR),
            ["Latched wait", "instruction; 32b"],
        )
        thick_arrow(
            out, wait_gate.right - 15, wait_gate.y_middle, "<-", wait_cfg.x + 10, wait_cfg.y_middle, "black", 1.5
        )
        wait_gates.append(wait_gate)
        wait_cfgs.append(wait_cfg)

        # Each pipeline: its wire's x, then the y it starts at, then the boxes it passes through.
        main_pipeline = [text_y, fifo1, mop_expander, b_mux, fifo2, replay_expander, fifo3, wait_gate]
        if auto_ttsync:
            main_pipeline.insert(1, auto_ttsync)
        for px, pipeline in (
            (fifo1.x_middle, main_pipeline),
            (b_text_x, [b_text_y, b_mux]),
            (dbg_text_x, [b_text_y, b_mux]),
        ):
            for frm, to in itertools.pairwise(pipeline):
                head = ">>"
                if to is b_mux:
                    head = ">-"
                elif frm is b_mux:
                    head = "->"
                label = (
                    "4 Instructions"
                    if auto_ttsync is not None and (to is auto_ttsync or frm is auto_ttsync)
                    else "1 Instruction"
                )
                if not isinstance(frm, (int, float)):
                    frm = frm.bottom + (1 if head[0] == ">" else 0.5)
                to = to.y - (1 if head[1] == ">" else 0.5)
                thick_arrow(out, px, frm, head, px, to, INSN_COLOR, 1.5)
                if head != ">-":
                    text(px + 5, (frm + to) * 0.5, "start", "middle", label)

        if auto_ttsync:
            multi_line(
                out,
                [
                    auto_ttsync.x + 8,
                    auto_ttsync.y_middle,
                    "<",
                    auto_ttsync.x - 5,
                    "v",
                    wait_gate.y_middle,
                    ">",
                    wait_gate.x + 8,
                ],
                head="both",
            )

        x = mop_cfg.right + x_spacing * 2

    x = wait_gates[0].x
    y = wait_gates[0].bottom + y_spacing * 2 + 10
    xu_labels: list[tuple[list[str], dict[str, Any]]] = [
        (["Sync Unit", ""], dict(uops=3, tall=True)),
        (["Unpackers", ""], dict(cfg="<-")),
        (["Matrix Unit", "(FPU)"], dict(cfg="<-")),
        (["Packers", ""], dict(cfg="<-")),
        (["Vector Unit", "(SFPU)"], dict()),
        (["Scalar Unit", "(ThCon)"], dict(cfg="->" if arch == "WH" else None)),
        (["Configuration", "Unit"], dict(cfg="<>", uops=3)),
        (["Mover", ""], dict(cfg="<>")),
        (["Miscellaneous", "Unit"], dict(uops=3, tall=True)),
    ]
    xus = []
    xu_w_ideal = (wait_cfgs[-1].right - x - (len(xu_labels) - 1) * x_spacing) / len(xu_labels)
    xu_w = math.floor(xu_w_ideal)
    error_term = 0
    for xu_label, opts in xu_labels:
        this_w = xu_w
        error_term = error_term + (xu_w_ideal - this_w)
        if error_term >= 0.5:
            this_w = this_w + 1
            error_term = error_term - 1
        xu = rect_text(
            out,
            dict(x=x, y=y, w=this_w, h=100 + (50 + x_spacing if opts.get("tall") else 0), h_text=70, color=XU_COLOR),
            xu_label,
        )
        xus.append(xu)
        x = xu.right + x_spacing

    xu_mux = mux(
        out, dict(x=xus[0].x_middle - 20, right=xus[-1].x_middle + 20, y=wait_gates[0].bottom + y_spacing, h=10), "^"
    )
    for xu, (_, opts) in zip(xus, xu_labels):
        thick_arrow(out, xu.x_middle, xu_mux.bottom + 0.5, "->", xu.x_middle, xu.y - 1, INSN_COLOR, 1.5)
        uops = opts.get("uops", 1)
        text(
            xu.x_middle + 5,
            (xu_mux.bottom + xu.y) * 0.5,
            "start",
            "middle",
            "%d Instruction%s" % (uops, "s" if uops > 1 else ""),
        )

    backend_cfg = rect_text(
        out,
        dict(x=xus[1].x, right=xus[7].right, y=xus[1].bottom + x_spacing, h=50, color=DATA_COLOR),
        ["Backend Configuration", "354x 32b" if arch == "WH" else "398x 32b"],
    )
    for xu, (_, opts) in zip(xus, xu_labels):
        cfg_head = opts.get("cfg")
        if cfg_head:
            y0 = xu.bottom - (10 if cfg_head[0] == "-" else 15)
            y1 = backend_cfg.y + (10 if cfg_head[1] == "-" else 15)
            thick_arrow(out, xu.x_middle, y0, cfg_head, xu.x_middle, y1, "black", 1.5)

    cfg_xu = xus[0]
    for i in range(1, 4):
        multi_line(
            out,
            [
                cfg_xu.x + 8 * i,
                cfg_xu.y,
                "^",
                xu_mux.y - 8 * (4 - i),
                ">",
                wait_cfgs[i - 1].x_middle,
                "^",
                wait_cfgs[i - 1].bottom + 2,
            ],
        )
    semaphores = rect_text(
        out,
        dict(x=cfg_xu.x + 3, right=cfg_xu.right - 3, bottom=cfg_xu.bottom - 3, h=42, color=DATA_COLOR),
        ["Semaphores", "8x 4b"],
    )
    rect_text(
        out,
        dict(x=semaphores.x, right=semaphores.right, bottom=semaphores.y - 3, h=42, color=DATA_COLOR),
        ["Mutexes", "7x 2b" if arch == "WH" else "4x 2b"],
    )

    for wg in wait_gates:
        thick_arrow(out, wg.x_middle, wg.bottom + 1, ">-", wg.x_middle, xu_mux.y - 0.5, INSN_COLOR, 1.5)

    bottom_text_y = backend_cfg.bottom + y_spacing
    for lx, ly, labels in (
        (xus[6].x_middle, backend_cfg.bottom - 10, ["RISCV B / T0 / T1 / T2", MONO % "TENSIX_CFG_BASE"]),
        (semaphores.right - 15, semaphores.bottom - 10, ["RISCV T0 / T1 / T2", MONO % "0xFFE80020"]),
    ):
        multi_line(out, [lx, bottom_text_y, "^", ly], head="both")
        for k, label in enumerate(labels):
            text(lx, bottom_text_y + 5 + k * line_spacing, "middle", "hanging", label)

    out.put("</svg>\n")
    return str(out)


def tensix_frontend_quasar() -> str:
    """Quasar: four threads, each pushed only by its own RISCV; no RISCV B path, Mover or Miscellaneous Unit."""
    body = Svg()

    def text(x: float, y: float, anchor: str, baseline: str, s: str) -> None:
        body.putf('<text x="%d" y="%d" text-anchor="%s" dominant-baseline="%s">%s</text>', x, y, anchor, baseline, s)

    x = 5.5
    x_spacing = 6
    y_spacing = 36
    line_spacing = 20
    wait_gates = []
    wait_cfgs = []
    for i in range(4):
        mop_buf = rect_text(body, dict(x=x, y=85, w=155, h=46, color=DATA_COLOR), ["MOP buffer", "32x 32b"])
        mop_expander = rect_text(
            body, dict(x=x, y=mop_buf.bottom + y_spacing, w=155, h=50, color=XU_COLOR), ["T%d" % i, "MOP Expander"]
        )
        mop_cfg = rect_text(
            body,
            dict(x=mop_expander.right + x_spacing, y=mop_expander.y, w=155, h=mop_expander.h, color=DATA_COLOR),
            ["Instructions and", "counts; 2x 9x 32b"],
        )
        y = mop_expander.y + mop_expander.h * 0.3
        thick_arrow(body, mop_expander.right - 15, y, "<-", mop_cfg.x + 10, y, "black", 1.5)
        y = mop_expander.y + mop_expander.h * 0.7
        thick_arrow(body, mop_expander.right - 15, y, "<-", mop_cfg.x + 10, y, INSN_COLOR, 1.5)
        text_y = mop_buf.y - y_spacing
        for box, base in ((mop_buf, "0x0080F000"), (mop_cfg, "0x0080E000")):
            for k, label in enumerate([MONO % base, "RISCV T%d" % i]):
                text(box.x_middle, text_y - 5 - k * line_spacing, "middle", "auto", label)
        multi_line(body, [mop_cfg.x_middle, text_y, "v", mop_cfg.y - 2])

        fifo = rect_text(
            body,
            dict(x=x, y=mop_expander.bottom + y_spacing, w=155, h=46, color=DATA_COLOR),
            ["Instruction FIFO", "8x 32b"],
        )
        replay_expander = rect_text(
            body, dict(x=x, y=fifo.bottom + y_spacing, w=155, h=50, color=XU_COLOR), ["T%d" % i, "Replay Expander"]
        )
        replay_cfg = rect_text(
            body,
            dict(
                x=replay_expander.right + x_spacing, y=replay_expander.y, w=155, h=replay_expander.h, color=DATA_COLOR
            ),
            ["Replay buffer"],
        )
        y = replay_expander.y + replay_expander.h * 0.3
        thick_arrow(body, replay_expander.right - 10, y, "->", replay_cfg.x + 15, y, INSN_COLOR, 1.5)
        y = replay_expander.y + replay_expander.h * 0.7
        thick_arrow(body, replay_expander.right - 15, y, "<-", replay_cfg.x + 10, y, INSN_COLOR, 1.5)
        ibuf = rect_text(
            body,
            dict(x=x, y=replay_expander.bottom + y_spacing, w=155, h=46, color=DATA_COLOR),
            ["Instruction buffer", "2x 32b"],
        )
        wait_gate = rect_text(
            body, dict(x=x, y=ibuf.bottom + y_spacing, w=155, h=50, color=XU_COLOR), ["T%d" % i, "Wait Gate"]
        )
        wait_cfg = rect_text(
            body,
            dict(x=wait_gate.right + x_spacing, y=wait_gate.y, w=155, h=wait_gate.h, color=DATA_COLOR),
            ["Latched wait", "instruction"],
        )
        thick_arrow(
            body, wait_gate.right - 15, wait_gate.y_middle, "<-", wait_cfg.x + 10, wait_cfg.y_middle, "black", 1.5
        )
        wait_gates.append(wait_gate)
        wait_cfgs.append(wait_cfg)

        px = mop_buf.x_middle
        pipeline = [text_y, mop_buf, mop_expander, fifo, replay_expander, ibuf, wait_gate]
        for frm, to in itertools.pairwise(pipeline):
            if not isinstance(frm, (int, float)):
                frm = frm.bottom + 1
            thick_arrow(body, px, frm, ">>", px, to.y - 1, INSN_COLOR, 1.5)

        x = mop_cfg.right + x_spacing * 2

    x = wait_gates[0].x
    y = wait_gates[0].bottom + y_spacing * 2 + 10
    xu_labels: list[tuple[list[str], dict[str, Any]]] = [
        (["Sync Unit", ""], dict(tall=True)),
        (["Unpackers", ""], dict(cfg="<-")),
        (["Matrix Unit", "(FPU)"], dict(cfg="<-")),
        (["Packers", ""], dict(cfg="<-")),
        (["Vector Unit", "(SFPU)"], dict()),
        (["Scalar Unit", "(ThCon)"], dict()),
        (["Configuration", "Unit"], dict(cfg="<>")),
    ]
    xus = []
    xu_w_ideal = (wait_cfgs[-1].right - x - (len(xu_labels) - 1) * x_spacing) / len(xu_labels)
    xu_w = math.floor(xu_w_ideal)
    error_term = 0
    for xu_label, opts in xu_labels:
        this_w = xu_w
        error_term = error_term + (xu_w_ideal - this_w)
        if error_term >= 0.5:
            this_w = this_w + 1
            error_term = error_term - 1
        xu = rect_text(
            body,
            dict(x=x, y=y, w=this_w, h=100 + (101 + x_spacing if opts.get("tall") else 0), h_text=70, color=XU_COLOR),
            xu_label,
        )
        xus.append(xu)
        x = xu.right + x_spacing

    xu_mux = mux(
        body, dict(x=xus[0].x_middle - 20, right=xus[-1].x_middle + 20, y=wait_gates[0].bottom + y_spacing, h=10), "^"
    )
    for xu in xus:
        thick_arrow(body, xu.x_middle, xu_mux.bottom + 0.5, "->", xu.x_middle, xu.y - 1, INSN_COLOR, 1.5)

    backend_cfg = rect_text(
        body,
        dict(x=xus[1].x, right=xus[6].right, y=xus[1].bottom + x_spacing, h=50, color=DATA_COLOR),
        ["Backend Configuration", "376x 32b"],
    )
    for xu, (_, opts) in zip(xus, xu_labels):
        cfg_head = opts.get("cfg")
        if cfg_head:
            y0 = xu.bottom - (10 if cfg_head[0] == "-" else 15)
            y1 = backend_cfg.y + (10 if cfg_head[1] == "-" else 15)
            thick_arrow(body, xu.x_middle, y0, cfg_head, xu.x_middle, y1, "black", 1.5)

    cfg_xu = xus[0]
    for i in range(1, 5):
        multi_line(
            body,
            [
                cfg_xu.x + 8 * i,
                cfg_xu.y,
                "^",
                xu_mux.y - 8 * (5 - i),
                ">",
                wait_cfgs[i - 1].x_middle,
                "^",
                wait_cfgs[i - 1].bottom + 2,
            ],
        )
    counters = rect_text(
        body,
        dict(x=cfg_xu.x + 3, right=cfg_xu.right - 3, bottom=cfg_xu.bottom - 3, h=42, color=DATA_COLOR),
        ["Tile counters", "32"],
    )
    semaphores = rect_text(
        body,
        dict(x=counters.x, right=counters.right, bottom=counters.y - 3, h=42, color=DATA_COLOR),
        ["Semaphores", "32x 4b"],
    )
    rect_text(
        body,
        dict(x=semaphores.x, right=semaphores.right, bottom=semaphores.y - 3, h=42, color=DATA_COLOR),
        ["Mutexes", "6"],
    )

    for wg in wait_gates:
        thick_arrow(body, wg.x_middle, wg.bottom + 1, ">-", wg.x_middle, xu_mux.y - 0.5, INSN_COLOR, 1.5)

    bottom_text_y = cfg_xu.bottom + y_spacing
    lx = semaphores.right - 15
    multi_line(body, [lx, bottom_text_y, "^", semaphores.y_middle + 11], head="both")
    for k, label in enumerate(["RISCV T0 / T1 / T2 / T3", MONO % "0x00810080"]):
        text(lx, bottom_text_y + 5 + k * line_spacing, "middle", "hanging", label)

    out = Svg()
    svg_start(out, wait_cfgs[-1].right + 5.5, bottom_text_y + 5 + line_spacing + 25)
    out.put(str(body))
    out.put("</svg>\n")
    return str(out)


def diagrams() -> dict[str, str]:
    return {
        "TensixFrontend.svg": tensix_frontend("WH"),
        "TensixFrontend_BH.svg": tensix_frontend("BH"),
        "TensixFrontend_Quasar.svg": tensix_frontend_quasar(),
    }
