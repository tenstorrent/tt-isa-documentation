# SPDX-FileCopyrightText: © 2025 Tenstorrent AI ULC
#
# SPDX-License-Identifier: Apache-2.0

from drawing import *

MONO = '<tspan font-family="monospace">%s</tspan>'


def wire_text_right(out: Svg, x: float, y: float, text: str, w: float | None = None) -> None:
    x2 = x + 24
    x3 = (w - 5 if w else 660) - 1.5
    multi_line(out, [x, y, ">", x3])
    out.putf(
        '<text x="%d" y="%d" text-anchor="start" dominant-baseline="middle" stroke="white" fill="white" stroke-width="10" stroke-linecap="round" stroke-linejoin="round">%s</text>',
        x2,
        y + 1,
        text,
    )
    out.putf('<text x="%d" y="%d" text-anchor="start" dominant-baseline="middle">%s</text>', x2, y + 1, text)


def text(out: Svg, x: float, y: float, anchor: str, baseline: str, s: str) -> None:
    out.putf('<text x="%d" y="%d" text-anchor="%s" dominant-baseline="%s">%s</text>', x, y, anchor, baseline, s)


def pc_gdb_bp(out: Svg, frontend: Box) -> Box:
    pc = rect_text(
        out,
        dict(right=frontend.x - 10, w=35, bottom=frontend.bottom, h=(frontend.h - 10) * 0.5, color=DATA_COLOR),
        [MONO % "pc", "32b"],
    )
    gdb = rect_text(
        out, dict(x=5.5, right=pc.x - 10, y=pc.y, bottom=pc.bottom, color=XU_COLOR), ["GDB/Debug", "Interface"]
    )
    bp = rect_text(
        out, dict(x=5.5, right=pc.right, y=frontend.y, bottom=pc.y - 10, color=XU_COLOR), ["Branch", "Predictor"]
    )
    multi_line(out, [pc.right, pc.y_middle, ">", frontend.x], head=False)
    multi_line(out, [pc.x_middle, pc.y, "^", bp.bottom], head=False)
    multi_line(out, [bp.right, bp.y_middle, ">", frontend.x], head=False)
    multi_line(out, [gdb.right, gdb.y_middle, ">", pc.x], head=False)
    return gdb


def baby_riscv(eth: bool = False) -> str:
    out = Svg()
    nul = Svg()
    svg_start(out, 665, 431 if eth else 583)

    y_spacing_xu = 60
    y_pad_mux = 15
    y_spacing_mem = 5
    iram = rect_text(
        out,
        dict(x=330.5, y=5.5, w=200, h=50, color=DATA_COLOR),
        ["Instruction RAM", "16 KiB" + ("" if eth else " (NC only)")],
    )
    ic = rect_text(
        out,
        dict(x=iram.x, y=iram.bottom + y_spacing_mem, w=iram.w, h_text=iram.h, h=iram.h + 30, color=DATA_COLOR),
        ["Instruction Cache", "½ KiB" if eth else "½ KiB or 2 KiB"],
    )
    pf_pad_x = 15
    rect_text(
        out,
        dict(x=ic.x + pf_pad_x, right=ic.right - pf_pad_x, h=27, bottom=ic.bottom - y_spacing_mem, color=XU_COLOR),
        "Prefetcher",
    )
    iram_ic_mux = mux(
        out, dict(right=iram.x - 20, y=iram.y_middle - y_pad_mux, w=10, bottom=ic.y_middle + y_pad_mux), "<"
    )
    for mem in (iram, ic):
        multi_line(out, [iram_ic_mux.right, mem.y_middle, ">", mem.x], head=False)
    frontend = rect_text(
        out,
        dict(right=iram_ic_mux.x - 40, y=iram_ic_mux.y, w=115, h=iram_ic_mux.h, color=XU_COLOR),
        ["Frontend", "(two stages)"],
    )
    line_text_above(out, (frontend.right, frontend.y_middle), (iram_ic_mux.x, frontend.y_middle), "32b")
    gdb = pc_gdb_bp(out, frontend)

    ls_l1_y = ic.bottom + y_spacing_mem
    ic_l1_y = ic.y_middle
    l1_mux = mux(out, dict(x=ic.right + 40, y=ic_l1_y - y_pad_mux, w=iram_ic_mux.w, bottom=ls_l1_y + y_pad_mux), ">")
    line_text_above(out, (ic.right, ic_l1_y), (l1_mux.x, ic_l1_y), "128b")
    wire_text_right(out, l1_mux.right, l1_mux.y_middle, "L1")
    line_text_above(out, (iram_ic_mux.right, ls_l1_y), (l1_mux.x, ls_l1_y))
    lram = rect_text(
        out,
        dict(x=iram.x, y=ls_l1_y + 1 + y_spacing_mem, w=iram.w, h=iram.h, color=DATA_COLOR),
        ["Local Data RAM", "4 KiB" if eth else "2 KiB or 4 KiB"],
    )
    mop_cfg = rect_text(
        nul if eth else out,
        dict(x=lram.x, y=lram.bottom + y_spacing_mem, w=lram.w, h=lram.h, color=DATA_COLOR),
        ["MOP Expander Configuration", "9x 32b (T only)"],
    )
    for mem in [lram] if eth else [lram, mop_cfg]:
        line_text_above(out, (iram_ic_mux.right, mem.y_middle), (mem.x, mem.y_middle))

    if eth:
        ls_mux_y = lram.bottom + y_spacing_mem + 12
        targets = [
            "Ethernet TX configuration and command",
            "Ethernet RX configuration",
            "Ethernet MAC configuration",
            "Ethernet PCS configuration",
            "NoC 0 configuration and command",
            "NoC 1 configuration and command",
            "NoC overlay configuration and command",
            "PIC configuration and status",
            "Tile control / debug / status",
        ]
    else:
        mop = rect_text(
            out,
            dict(x=mop_cfg.right + 20, y=mop_cfg.y, w=108, h=mop_cfg.h, color=XU_COLOR),
            ["MOP Expander", "(T only)"],
        )
        line_text_above(out, (mop_cfg.right, mop.y_middle), (mop.x, mop.y_middle))
        ls_mux_y = mop_cfg.bottom + y_spacing_mem + 12
        multi_line(out, [mop.right - 20, mop.bottom + 2, "v", ls_mux_y - 2])
        multi_line(out, [mop.right - 40, ls_mux_y - 2, "^", mop.bottom + 2])
        targets = [
            "Push Tensix instruction (not NC)",
            "Tensix backend configuration (not NC)",
            "Tensix GPRs (not NC)",
            "Tensix semaphores (T only)",
            "TTSync (T only)",
            "PCBufs (not NC)",
            "Mailboxes (not NC)",
            "NoC 0 configuration and command",
            "NoC 1 configuration and command",
            "NoC overlay configuration and command",
            "TDMA-RISC configuration and command",
            "PIC configuration and status",
            "Tile control / debug / status",
        ]
    for target in targets:
        wire_text_right(out, iram_ic_mux.right, ls_mux_y, target)
        ls_mux_bottom = ls_mux_y + y_pad_mux
        ls_mux_y = ls_mux_y + 24

    ls_mux = mux(out, dict(x=iram_ic_mux.x, y=ls_l1_y - y_pad_mux, w=iram_ic_mux.w, bottom=ls_mux_bottom), "<")
    int_xu = rect_text(
        out, dict(x=frontend.x, y=frontend.bottom + y_spacing_xu, w=frontend.w, h=40, color=XU_COLOR), "Integer Unit"
    )
    gpr_mux = mux(out, dict(right=int_xu.x - 15, w=l1_mux.w, y=frontend.bottom + 20, h=60), ">")
    gpr_mux_io_spacing = (gpr_mux.h - y_pad_mux * 2) / 3
    for i in range(2):
        multi_line(
            out,
            [
                gpr_mux.right,
                int_xu.y - 10 - gpr_mux_io_spacing * i,
                ">",
                int_xu.x + 25 + gpr_mux_io_spacing * i,
                "v",
                int_xu.y - 1,
            ],
        )
    out.putf(
        '<text x="%d" y="%d" text-anchor="start">2x 32b</text>',
        gpr_mux.right + 7,
        int_xu.y - 10 - gpr_mux_io_spacing - 4,
    )
    gprs = rect_text(out, dict(x=gdb.x, y=gpr_mux.y, w=gdb.w, h=gdb.h, color=DATA_COLOR), ["GPRs", "32x 32b"])
    multi_line(out, [gdb.x_middle, gdb.bottom, "v", gprs.y], head=False)
    for i in range(2):
        multi_line(out, [gprs.right, gpr_mux.y + y_pad_mux + gpr_mux_io_spacing * i, ">", gpr_mux.x - 1])
    retire_xu = rect_text(
        out, dict(x=int_xu.x, bottom=ls_mux.bottom, w=int_xu.w, h=int_xu.h, color=XU_COLOR), "Retire Unit"
    )
    multi_line(out, [retire_xu.x - 3, retire_xu.y_middle, "<", gprs.x_middle, "^", gprs.bottom + 1])
    out.putf('<text x="%d" y="%d" text-anchor="middle">32b</text>', retire_xu.x - 35, retire_xu.y_middle - 4)
    ls_xu = rect_text(
        out,
        dict(x=int_xu.x, y=int_xu.bottom + y_spacing_xu, w=int_xu.w, bottom=retire_xu.y - y_spacing_xu, color=XU_COLOR),
        "Load/Store Unit",
    )
    line_text_above(out, (ls_xu.right, ls_xu.y_middle), (ls_mux.x, ls_xu.y_middle), "32b")
    pipeline = [frontend, int_xu, ls_xu, retire_xu]
    for i in range(2, len(pipeline) + 1):
        frm, to = pipeline[i - 2], pipeline[i - 1]
        thick_arrow(out, frm.x_middle, frm.bottom + 1, ">>", to.x_middle, to.y - 1, INSN_COLOR, 1.5)
        text(out, frm.x_middle + 5, (frm.bottom + to.y) * 0.5, "start", "middle", "1 Instruction")
        if i >= 3:
            y = frm.bottom + (to.y - frm.bottom) * (2 / 3)
            x0 = gpr_mux.x - 10
            multi_line(
                out,
                [
                    frm.x_middle - 5,
                    y,
                    "<",
                    x0 - (x0 - gprs.right) * ((i - 3) / 2),
                    "^",
                    gpr_mux.y + y_pad_mux + (gpr_mux.h - y_pad_mux * 2) * ((6 - i) / 3),
                    ">",
                    gpr_mux.x - 1,
                ],
            )
            out.putf('<text x="%d" y="%d" text-anchor="middle">32b</text>', frm.x_middle - 35, y - 4)

    out.put("</svg>\n")
    return str(out)


def baby_riscv_bh(eth: bool = False, vec: bool = False, is_t: bool = False) -> str:
    out = Svg()
    nul = Svg()
    w = 725
    h = 431 if eth else 583
    svg_start(out, w, h)

    y_spacing_xu = 60
    y_pad_mux = 15
    y_spacing_mem = 5
    t_only = "" if is_t else " (T only)"
    not_nc = "" if is_t else " (not NC)"
    ic = rect_text(
        out,
        dict(x=355.5, y=5.5, w=210, h_text=50, h=112, color=DATA_COLOR),
        ["L0 Instruction Cache", "8 KiB" if eth else "4 KiB"],
    )
    dc = rect_text(
        out, dict(x=ic.x, y=ic.bottom + y_spacing_mem, w=ic.w, h=50, color=DATA_COLOR), ["L0 Data Cache", "4x 128b"]
    )
    lram = rect_text(
        out,
        dict(x=ic.x, y=dc.bottom + y_spacing_mem, w=ic.w, h=dc.h, color=DATA_COLOR),
        ["Local Data RAM", "8 KiB" if eth else "4 KiB" if is_t else "4 KiB or 8 KiB"],
    )
    if not eth:
        multi_line(out, [lram.right + 20, lram.y_middle, "<", lram.right + 2])
        out.putf(
            '<text x="%d" y="%d" text-anchor="start" dominant-baseline="middle">Separate slow path</text>',
            lram.right + 23,
            lram.y_middle + 1,
        )
    mop_cfg = rect_text(
        nul if eth else out,
        dict(x=ic.x, y=lram.bottom + y_spacing_mem, w=ic.w, h=lram.h, color=DATA_COLOR),
        ["MOP Expander Configuration", "9x 32b" + t_only],
    )
    l1_mux = mux(out, dict(x=ic.right + 20, y=ic.y_middle - y_pad_mux, w=10, bottom=dc.y_middle + y_pad_mux), ">")
    for c in (ic, dc):
        line_text_above(out, (c.right, c.y_middle), (l1_mux.x, c.y_middle))
    wire_text_right(out, l1_mux.right, l1_mux.y_middle, "L1", w)
    pf_pad_x = 15
    prefetcher = rect_text(
        out,
        dict(x=ic.x + pf_pad_x, right=ic.right - pf_pad_x, h=27, bottom=ic.bottom - y_spacing_mem, color=XU_COLOR),
        "Prefetcher",
    )
    rect_text(
        out,
        dict(
            x=prefetcher.x, right=prefetcher.right, h=prefetcher.h, bottom=prefetcher.y - y_spacing_mem, color=XU_COLOR
        ),
        ".ttinsn Fusion" + t_only,
    )
    frontend = rect_text(
        out, dict(right=ic.x - 80, y_middle=ic.y_middle, w=115, h=ic.h, color=XU_COLOR), ["Frontend", "(four stages)"]
    )
    line_text_above(out, (frontend.right, frontend.y_middle), (ic.x, frontend.y_middle), "128b")
    gdb = pc_gdb_bp(out, frontend)

    xu1 = rect_text(
        out, dict(x=frontend.x, y=frontend.bottom + y_spacing_xu * 1.5, w=frontend.w, h=40, color=XU_COLOR), "EX1"
    )
    x = frontend.x_middle + 10
    thick_arrow(out, x, frontend.bottom + 1, ">>", x, xu1.y - 1, INSN_COLOR, 1.5)
    text(out, x + 5, (frontend.bottom + xu1.y) * 0.5, "start", "middle", "1 Instruction")
    retire_xu = rect_text(out, dict(x=gdb.x, bottom=h - 5.5, right=xu1.right, h=xu1.h, color=XU_COLOR), "Retire Unit")
    ls_xu = rect_text(
        out,
        dict(right=xu1.right, y=xu1.bottom + y_spacing_xu, w=60, bottom=retire_xu.y - y_spacing_xu, color=XU_COLOR),
        ["Load", "Store", "Unit"],
    )
    xu2 = rect_text(
        out, dict(right=ls_xu.x - 20, y_middle=ls_xu.y_middle, w=xu1.w - 40, h=xu1.h, color=XU_COLOR), "EX2"
    )
    xu3 = (
        rect_text(out, dict(right=xu2.right - 20, bottom=ls_xu.bottom, w=xu2.w, h=xu2.h, color=XU_COLOR), "EX3")
        if vec
        else None
    )
    for xu in (xu2, retire_xu, ls_xu):
        x = ls_xu.x - 10 if xu is retire_xu else (max(xu1.x, xu.x) + min(xu1.right, xu.right)) * 0.5
        thick_arrow(out, x, xu1.bottom + 1, ">>", x, xu.y - 1, INSN_COLOR, 1.5)
    for xu in [ls_xu, xu2] + ([xu3] if xu3 else []):
        x = xu.right - 10 if xu is xu2 and vec else xu.x_middle
        thick_arrow(out, x, xu.bottom + 1, ">>", x, retire_xu.y - 1, INSN_COLOR, 1.5)
    if xu3:
        x = (max(xu2.x, xu3.x) + min(xu2.right, xu3.right)) * 0.5
        thick_arrow(out, x, xu2.bottom + 1, ">>", x, xu3.y - 1, INSN_COLOR, 1.5)

    mop = rect_text(
        out,
        dict(x=mop_cfg.right + 20, y=mop_cfg.y, right=w - 18, h=mop_cfg.h, color=XU_COLOR),
        ["MOP Expander"] + ([] if is_t else ["(T only)"]),
    )
    line_text_above(out, (mop_cfg.right, mop.y_middle), (mop.x, mop.y_middle))
    ls_mux_right = dc.x - 20
    ls_mux_y = mop_cfg.bottom + y_spacing_mem + 12
    multi_line(out, [mop.right - 20, mop.bottom + 2, "v", ls_mux_y - 2])
    multi_line(out, [mop.right - 40, ls_mux_y - 2, "^", mop.bottom + 2])
    mmio_y = []
    for target in [
        "Push Tensix instruction" + not_nc,
        "Tensix backend configuration" + not_nc,
        "Tensix GPRs" + not_nc,
        "TDMA-RISC" + not_nc,
        "Tensix Dst" + t_only,
        "Tensix semaphores" + t_only,
        "Manual TTSync" + t_only,
        "Mailboxes and PCBufs" + not_nc,
        "NoC 0 / 1 configuration and command",
        "NoC overlay configuration and command",
        "PIC configuration and status",
        "Tile control / debug / status",
    ]:
        mmio_y.append(ls_mux_y)
        wire_text_right(out, ls_mux_right, ls_mux_y, target, w)
        ls_mux_bottom = ls_mux_y + y_pad_mux
        ls_mux_y = ls_mux_y + 24
    auto_tt = rect_text(
        out,
        dict(right=w - 18, y=mmio_y[1] - 10, w=76, bottom=mmio_y[3] + 10, color=XU_COLOR),
        ["Auto", "TTSync"] + ([] if is_t else ["(T only)"]),
    )
    multi_line(out, [mop.right - 40, mmio_y[0] + 2, "v", auto_tt.y - 2])
    ls_mux = mux(out, dict(right=ls_mux_right, y=dc.y_middle - y_pad_mux, w=10, bottom=ls_mux_bottom), "<")
    line_text_above(out, (ls_xu.right, ls_xu.y_middle), (ls_mux.x, ls_xu.y_middle), "128b")
    for box in (dc, lram, mop_cfg):
        line_text_above(out, (ls_mux.right, box.y_middle), (box.x, box.y_middle))

    regs = ["GPRs", "32x 32b", "", "FPRs", "32x 32b"] + (["", "Vectors", "32x 128b"] if vec else [])
    gprs = rect_text(out, dict(x=gdb.x, y=gdb.bottom + 20, w=gdb.w, h=110 + (60 if vec else 0), color=DATA_COLOR), regs)
    multi_line(out, [gdb.x_middle, gdb.bottom, "v", gprs.y], head=False)
    multi_line(out, [retire_xu.x + 10, retire_xu.y - 2, "^", gprs.bottom + 2])
    out.putf(
        '<text x="%d" y="%d" text-anchor="start">%db</text>', retire_xu.x + 13, retire_xu.y - 25, 128 if vec else 32
    )
    op_mux = mux(out, dict(x_middle=(xu1.x + xu2.x) * 0.5, w=10, y=frontend.bottom + 20, bottom=xu2.y - 10), ">")
    op_ports = 4 if vec else 3
    for i in range(3):
        multi_line(
            out,
            [
                retire_xu.x + 50 + i * 10,
                retire_xu.y - 2,
                "^",
                op_mux.bottom - y_pad_mux - (2 - i) * 10,
                ">",
                op_mux.x - 2,
            ],
        )
    out.putf('<text x="%d" y="%d" text-anchor="start">3x 32b</text>', retire_xu.x + 73, retire_xu.y - 25)
    for i in range(op_ports):
        multi_line(out, [gprs.right + 2, op_mux.y + y_pad_mux + i * 10, ">", op_mux.x - 2])
    for i in range(op_ports):
        multi_line(out, [op_mux.right + 2, xu1.y - (i + 1) * 10, ">", xu1.x + (i + 1) * 10, "v", xu1.y - 2])
    out.putf(
        '<text x="%d" y="%d" text-anchor="start">%s</text>',
        op_mux.right + 5,
        xu1.y - op_ports * 10 - 5,
        "%dx %s" % (op_ports, "128b" if vec else "32b"),
    )

    out.put("</svg>\n")
    return str(out)


def diagrams() -> dict[str, str]:
    return {
        "BabyRISCV.svg": baby_riscv(),
        "BabyRISCV_Eth.svg": baby_riscv(eth=True),
        "BabyRISCV_BH.svg": baby_riscv_bh(),
        "BabyRISCV_BH_T2.svg": baby_riscv_bh(vec=True, is_t=True),
    }
