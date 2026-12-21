# SPDX-FileCopyrightText: © 2025 Tenstorrent AI ULC
#
# SPDX-License-Identifier: Apache-2.0

from drawing import *


def horiz_conn(
    out: Svg, left: Box, head: str, right: Box, label: str | None = None, label_x: str | None = None
) -> float:
    y: float = (max(left.y, right.y) + min(left.bottom, right.bottom)) * 0.5
    thick_arrow(out, left.right, y, head, right.x, y, "black", 1.5)
    if label:
        x = (left.right + right.x) * 0.5
        anchor = "middle"
        if label_x == "right":
            x = right.x - 12
            anchor = "end"
        elif label_x == "left":
            x = left.right + 12
            anchor = "start"
        out.putf('<text x="%d" y="%d" text-anchor="%s" dominant-baseline="auto">%s</text>', x, y - 7, anchor, label)
    return y


def vert_conn(out: Svg, top: Box, head: str, bottom: Box, label: str | None = None) -> None:
    x = (max(top.x, bottom.x) + min(top.right, bottom.right)) * 0.5
    thick_arrow(out, x, top.bottom, head, x, bottom.y, "black", 1.5)
    if label:
        y = (top.bottom + bottom.y) * 0.5
        out.putf(
            '<text x="%d" y="%d" text-anchor="%s" dominant-baseline="middle">%s</text>', x - 7, y + 1, "end", label
        )


def tensix_backend() -> str:
    out = Svg()
    nul = Svg()
    svg_start(out, 945, 516)

    x_spacing = 28
    y_spacing = 5
    fpu = rect_text(out, dict(x=5.5, y=5.5, w=90, h=350, color=XU_COLOR), ["Matrix Unit", "(FPU)"])
    sfpu = rect_text(
        out, dict(x=fpu.x, y=fpu.bottom + y_spacing, w=fpu.w, h=150, color=XU_COLOR), ["Vector Unit", "(SFPU)"]
    )
    srcb = rect_text(
        out, dict(x=fpu.right + x_spacing, y=fpu.y, w=120, h=70, color=DATA_COLOR), ["SrcB", "2x 64x 16x 19b"]
    )
    srca = rect_text(
        out, dict(x=srcb.x, y=srcb.bottom + y_spacing, w=srcb.w, h=srcb.h, color=DATA_COLOR), ["SrcA", "2x 64x 16x 19b"]
    )
    lreg = rect_text(
        out,
        dict(x=sfpu.right + x_spacing, bottom=sfpu.bottom, w=srcb.w, h=70, color=DATA_COLOR),
        ["LReg", "9x 32x 32b", "and 4x 8x 32b"],
    )
    dst = rect_text(
        out,
        dict(x=srca.x, y=srca.bottom + y_spacing, w=srca.w, bottom=lreg.y - y_spacing, color=DATA_COLOR),
        ["Dst", "1024x 16x 16b", "or 512x 16x 32b"],
    )
    horiz_conn(out, fpu, "<>", srcb)
    horiz_conn(out, fpu, "<>", srca)
    horiz_conn(out, fpu, "<>", dst)
    horiz_conn(out, sfpu, "<>", dst)
    horiz_conn(out, sfpu, "<>", lreg)

    unp0_mux = mux(out, dict(x=srca.right + x_spacing, y_middle=(srca.bottom + dst.y) * 0.5, w=10, h=70), ">")
    horiz_conn(out, srca, "<-", unp0_mux)
    horiz_conn(out, dst, "<-", unp0_mux)

    unp0 = rect_text(
        nul, dict(x=unp0_mux.right + x_spacing, y_middle=unp0_mux.y_middle, w=90, h=70, color=XU_COLOR), ["Unpacker 0"]
    )
    unp_extra_y = 18
    rect_text(
        out, dict(x=unp0.x, bottom=unp0.bottom - 1, w=unp0.w, h=unp0.h + unp_extra_y, color=XU_COLOR), ["Unpacker 0"]
    )
    horiz_conn(out, unp0_mux, "--", unp0)

    unp1 = rect_text(nul, dict(x=unp0.x, y_middle=srcb.y_middle, w=unp0.w, h=unp0.h, color=XU_COLOR), ["Unpacker 1"])
    rect_text(out, dict(x=unp1.x, y=unp1.y, w=unp1.w, h=unp1.h + unp_extra_y, color=XU_COLOR), ["Unpacker 1"])
    horiz_conn(out, srcb, "<-", unp1)

    unp_mux = mux(out, dict(x=unp0.right + x_spacing, y=unp1.bottom - 20, bottom=unp0.y + 20, w=10), ">")
    horiz_conn(out, unp1, "<-", unp_mux)
    horiz_conn(out, unp0, "<-", unp_mux)

    l1 = rect_text(
        out,
        dict(x=unp_mux.right + x_spacing * 2, y=fpu.y, bottom=sfpu.bottom, w=90, color=DATA_COLOR),
        ["L1", "1464 KiB"],
    )
    horiz_conn(out, unp1, "<-", l1, "128b", "right")
    horiz_conn(out, unp_mux, "--", l1, "384b", "right")
    horiz_conn(out, unp0, "<-", l1, "128b", "right")

    pack0_mux = mux(out, dict(x=dst.right + x_spacing, y_middle=(dst.bottom + lreg.y) * 0.5, w=10, h=70), ">")
    pack0_mux_y0 = horiz_conn(out, dst, "--", pack0_mux)

    pack0 = rect_text(
        out,
        dict(x=pack0_mux.right + x_spacing, y_middle=pack0_mux.y_middle, w=unp0.w, h=60, color=XU_COLOR),
        ["Packer 0"],
    )
    horiz_conn(out, pack0_mux, "->", pack0)
    horiz_conn(out, pack0, "<>", l1, "128b", "right")

    pack0_mux_y1 = pack0.y_middle + pack0.h + y_spacing
    multi_line(
        out,
        [
            pack0_mux.x,
            pack0_mux.bottom - (pack0_mux_y0 - pack0_mux.y),
            "<",
            (pack0_mux.x + lreg.right) * 0.5,
            "v",
            pack0_mux_y1,
            ">",
            l1.x,
        ],
        head=False,
        stroke_width=6,
    )
    out.putf(
        '<text x="%d" y="%d" text-anchor="%s" dominant-baseline="auto">%s</text>',
        l1.x - 12,
        pack0_mux_y1 - 7,
        "end",
        "128b",
    )

    packers = [pack0]
    for i in range(1, 4):
        packers.append(
            rect_text(
                out,
                dict(x=pack0.x, bottom=packers[i - 1].y - y_spacing, w=pack0.w, h=pack0.h, color=XU_COLOR),
                ["Packer %d" % i],
            )
        )
        horiz_conn(out, dst, "->", packers[i])
        horiz_conn(out, packers[i], "<>", l1, "128b", "right")

    mover = rect_text(out, dict(x=l1.right + x_spacing * 2, bottom=l1.bottom, w=100, h=70, color=XU_COLOR), ["Mover"])
    noc0 = rect_text(out, dict(x=mover.x, y=l1.y, w=mover.w, h=mover.h, color="white"), ["NoC 0", "Data"])
    noc1 = rect_text(
        out, dict(x=mover.x, y=noc0.bottom + y_spacing, w=mover.w, h=mover.h, color="white"), ["NoC 1", "Data"]
    )
    for box in (mover, noc0, noc1):
        width = "128b" if box is mover else "256b"
        horiz_conn(out, l1, "->", Box(x=box.x, y=box.y, bottom=box.y_middle), width, "left")
        horiz_conn(out, l1, "<-", Box(x=box.x, y=box.y_middle, bottom=box.bottom), width, "left")

    thcon = rect_text(
        out,
        dict(x=mover.x, bottom=mover.y - y_spacing, w=mover.w, h=mover.h, color=XU_COLOR),
        ["Scalar Unit", "(ThCon)"],
    )
    horiz_conn(out, l1, "<>", thcon, "128b", "left")

    y_spacing_gprs = 45
    gprs = rect_text(
        out, dict(x=thcon.x, bottom=thcon.y - y_spacing_gprs, w=thcon.w, h=50, color=DATA_COLOR), ["GPRs", "3x 64x 32b"]
    )
    vert_conn(out, gprs, "<>", thcon, "128b")

    gprs_rv_x = gprs.right + 36
    multi_line(out, [gprs.right - 10, gprs.y_middle, ">", gprs_rv_x], head="both")
    for k, text in enumerate(["RISCV B / T0 / T1 / T2", '<tspan font-family="monospace">REGFILE_BASE</tspan>'], 1):
        out.putf(
            '<text x="%d" y="%d" text-anchor="start" dominant-baseline="middle">%s</text>',
            gprs_rv_x + 6,
            gprs.y_middle + (k - 1.5) * 20 + 2,
            text,
        )

    cfgu = rect_text(
        out,
        dict(x=thcon.x, bottom=gprs.y - y_spacing_gprs, w=thcon.w, h=thcon.h, color=XU_COLOR),
        ["Configuration", "Unit"],
    )
    vert_conn(out, cfgu, "<>", gprs, "128b")

    out.put("</svg>\n")
    return str(out)


def tensix_backend_quasar() -> str:
    out = Svg()
    svg_start(out, 900, 591)

    x_spacing = 28
    y_spacing = 5
    fpu = rect_text(out, dict(x=5.5, y=5.5, w=90, h=275, color=XU_COLOR), ["Matrix Unit", "(FPU)"])
    sfpu = rect_text(
        out, dict(x=fpu.x, y=fpu.bottom + y_spacing, w=fpu.w, h=300, color=XU_COLOR), ["Vector Unit", "(SFPU)"]
    )
    srcb = rect_text(
        out, dict(x=fpu.right + x_spacing, y=fpu.y, w=120, h=70, color=DATA_COLOR), ["SrcB", "2x 64x 16x 20b"]
    )
    srca = rect_text(
        out, dict(x=srcb.x, y=srcb.bottom + y_spacing, w=srcb.w, h=srcb.h, color=DATA_COLOR), ["SrcA", "2x 64x 16x 20b"]
    )
    dst = rect_text(
        out,
        dict(x=srca.x, y=srca.bottom + y_spacing, w=srca.w, h=200, color=DATA_COLOR),
        ["Dst", "1024x 16x 16b", "or 512x 16x 32b"],
    )
    srcs = rect_text(
        out, dict(x=dst.x, y=dst.bottom + y_spacing, w=dst.w, h=150, color=DATA_COLOR), ["SrcS", "2x 24x 16x 16b"]
    )
    lreg = rect_text(
        out, dict(x=srcs.x, y=srcs.bottom + y_spacing, w=srcs.w, bottom=sfpu.bottom, color=DATA_COLOR), ["LReg"]
    )
    horiz_conn(out, fpu, "<>", srcb)
    horiz_conn(out, fpu, "<>", srca)
    horiz_conn(out, fpu, "<>", dst)
    horiz_conn(out, sfpu, "<>", dst)
    horiz_conn(out, sfpu, "<>", srcs)
    horiz_conn(out, sfpu, "<>", lreg)

    unp0_mux = mux(out, dict(x=srca.right + x_spacing, y_middle=(srca.bottom + dst.y) * 0.5, w=10, h=70), ">")
    horiz_conn(out, srca, "<-", unp0_mux)
    horiz_conn(out, dst, "<-", unp0_mux)
    unp0 = rect_text(
        out, dict(x=unp0_mux.right + x_spacing, y_middle=unp0_mux.y_middle, w=90, h=70, color=XU_COLOR), ["Unpacker 0"]
    )
    horiz_conn(out, unp0_mux, "--", unp0)
    unp1 = rect_text(out, dict(x=unp0.x, y_middle=srcb.y_middle, w=unp0.w, h=unp0.h, color=XU_COLOR), ["Unpacker 1"])
    horiz_conn(out, srcb, "<-", unp1)
    pack0 = rect_text(out, dict(x=unp0.x, y_middle=dst.bottom - 45, w=unp0.w, h=60, color=XU_COLOR), ["Packer 0"])
    horiz_conn(out, dst, "->", pack0)
    unp2 = rect_text(
        out, dict(x=unp0.x, y_middle=srcs.y + srcs.h * 0.25, w=unp0.w, h=60, color=XU_COLOR), ["Unpacker 2"]
    )
    horiz_conn(out, srcs, "<-", unp2)
    pack1 = rect_text(
        out, dict(x=unp0.x, y_middle=srcs.y + srcs.h * 0.75, w=unp0.w, h=60, color=XU_COLOR), ["Packer 1"]
    )
    horiz_conn(out, srcs, "->", pack1)

    l1 = rect_text(out, dict(x=unp0.right + x_spacing * 2, y=fpu.y, bottom=sfpu.bottom, w=90, color=DATA_COLOR), ["L1"])
    for unp in (unp0, unp1, unp2):
        horiz_conn(out, unp, "<-", l1)
    for pack in (pack0, pack1):
        horiz_conn(out, pack, "<>", l1)

    cfgu = rect_text(
        out, dict(x=l1.right + x_spacing * 2, y=l1.y, w=100, h=70, color=XU_COLOR), ["Configuration", "Unit"]
    )
    y_spacing_gprs = 45
    gprs = rect_text(
        out, dict(x=cfgu.x, y=cfgu.bottom + y_spacing_gprs, w=cfgu.w, h=50, color=DATA_COLOR), ["GPRs", "4x 64x 32b"]
    )
    thcon = rect_text(
        out,
        dict(x=cfgu.x, y=gprs.bottom + y_spacing_gprs, w=cfgu.w, h=cfgu.h, color=XU_COLOR),
        ["Scalar Unit", "(ThCon)"],
    )
    vert_conn(out, cfgu, "<>", gprs)
    vert_conn(out, gprs, "<>", thcon)
    horiz_conn(out, l1, "<>", thcon)

    gprs_rv_x = gprs.right + 36
    multi_line(out, [gprs.right - 10, gprs.y_middle, ">", gprs_rv_x], head="both")
    for k, text in enumerate(["RISCV T0 / T1 / T2 / T3", '<tspan font-family="monospace">0x0080D000</tspan>'], 1):
        out.putf(
            '<text x="%d" y="%d" text-anchor="start" dominant-baseline="middle">%s</text>',
            gprs_rv_x + 6,
            gprs.y_middle + (k - 1.5) * 20 + 2,
            text,
        )

    out.put("</svg>\n")
    return str(out)


def diagrams() -> dict[str, str]:
    return {"TensixBackend.svg": tensix_backend(), "TensixBackend_Quasar.svg": tensix_backend_quasar()}
