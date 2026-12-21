# SPDX-FileCopyrightText: © 2025 Tenstorrent AI ULC
#
# SPDX-License-Identifier: Apache-2.0

from drawing import *


def horiz_conn(out: Svg, left: Box, head: str, right: Box, y: float | None = None) -> None:
    if y is None:
        y = (max(left.y, right.y) + min(left.bottom, right.bottom)) * 0.5
    if head == "<-":
        multi_line(out, [right.x - 2, y, "<", left.right + 2])
    else:
        multi_line(out, [left.right + 2, y, ">", right.x - 2], head="both" if head == "<>" else None)


def vert_conn(out: Svg, top: Box, head: str, bottom: Box) -> None:
    x = (max(top.x, bottom.x) + min(top.right, bottom.right)) * 0.5
    if head == "<-":
        multi_line(out, [x, bottom.y - 2, "^", top.bottom + 2])
    else:
        multi_line(out, [x, top.bottom + 2, "v", bottom.y - 2], head="both" if head == "<>" else None)


def wire_text_right(out: Svg, x: float, y: float, text: str) -> None:
    x2 = x + 20
    x3 = x2 + 4
    multi_line(out, [x, y, ">", x2])
    out.putf('<text x="%d" y="%d" text-anchor="start" dominant-baseline="middle">%s</text>', x3, y + 1, text)


def tensix_backend_misc() -> str:
    out = Svg()
    svg_start(out, 1045, 511)

    x_spacing = 28
    y_spacing = 28
    rwc_f = rect_text(out, dict(x=5.5, y=5.5, w=170, h=50, color=DATA_COLOR), ["Fidelity Phase RWCs", "3x 2b"])
    fpu = rect_text(
        out,
        dict(x=rwc_f.x, y=rwc_f.bottom + y_spacing, w=rwc_f.w, h=rwc_f.h * 2 + y_spacing, color=XU_COLOR),
        ["Matrix Unit", "(FPU)"],
    )
    rwc = rect_text(
        out,
        dict(x=fpu.x, y=fpu.bottom + y_spacing, w=fpu.w, h=rwc_f.h, color=DATA_COLOR),
        ["Dst, SrcA, SrcB RWCs", "3x 2x (10b + 6b + 6b)"],
    )
    sfpu = rect_text(
        out,
        dict(x=rwc.x, y=rwc.bottom + y_spacing, w=rwc.w, h=rwc_f.h * 2 + 10, color=XU_COLOR),
        ["Vector Unit", "(SFPU)"],
    )
    cc = rect_text(
        out,
        dict(x=sfpu.x, y=sfpu.bottom + y_spacing, w=sfpu.w, h=rwc.h, color=DATA_COLOR),
        ["Lane Predication Masks", "32x 9x (1b + 1b)"],
    )

    vert_conn(out, rwc_f, "<>", fpu)
    vert_conn(out, fpu, "<>", rwc)
    vert_conn(out, rwc, "<>", sfpu)
    vert_conn(out, sfpu, "<>", cc)

    acl = rect_text(
        out,
        dict(x=fpu.right + x_spacing, y=fpu.y, w=160, h=rwc_f.h, color=DATA_COLOR),
        ["SrcA, SrcB Access", "Control; 2x 4b"],
    )
    adc = rect_text(
        out,
        dict(x=acl.right + x_spacing, y=acl.bottom + y_spacing, w=130, h=acl.h, color=DATA_COLOR),
        ["Unpacker ADCs", "3x 2x 2x 2x 47b"],
    )
    adc1 = rect_text(
        out, dict(x=adc.x, y=adc.bottom + 10, w=adc.w, h=adc.h, color=DATA_COLOR), ["Packer ADCs", "3x 1x 2x 2x 47b"]
    )
    misc = rect_text(
        out, dict(x=acl.x, y=adc.y, w=acl.w, bottom=adc1.bottom, color=XU_COLOR), ["Miscellaneous", "Unit"]
    )

    scalar = rect_text(
        out, dict(x=adc.right + x_spacing, y=adc.y, w=128, h=misc.h, color=XU_COLOR), ["Scalar Unit", "(ThCon)"]
    )
    unpackers = rect_text(out, dict(x=adc.x, y=acl.y, right=scalar.right, h=acl.h, color=XU_COLOR), ["Unpackers"])
    packers = rect_text(
        out, dict(x=adc1.x, y=adc1.bottom + y_spacing, right=scalar.right, h=unpackers.h, color=XU_COLOR), ["Packers"]
    )
    meta_fifos = rect_text(
        out,
        dict(right=packers.right, y=packers.bottom + y_spacing, w=scalar.w, h=packers.h, color=DATA_COLOR),
        ["Metadata FIFOs", "4x 4x (16b + 32b)"],
    )
    unpack_row = rect_text(
        out,
        dict(x=unpackers.x, y=rwc_f.y, w=(unpackers.w - 10) * 0.5, h=rwc_f.h, color=DATA_COLOR),
        ["SrcA, SrcB Row", "Offset; 2x 3x 2b"],
    )
    unpack_ctx = rect_text(
        out,
        dict(right=unpackers.right, y=rwc_f.y, w=(unpackers.w - 10) * 0.5, h=rwc_f.h, color=DATA_COLOR),
        ["Context Counters", "2x 3x 3b"],
    )

    vert_conn(out, unpack_row, "<>", unpackers)
    vert_conn(out, unpack_ctx, "<>", unpackers)
    horiz_conn(out, fpu, "<>", acl)
    horiz_conn(out, acl, "<>", unpackers)
    vert_conn(out, acl, "<-", misc)
    horiz_conn(out, misc, "->", adc)
    horiz_conn(out, misc, "->", adc1)
    vert_conn(out, unpackers, "<>", adc)
    vert_conn(out, adc1, "<>", packers)
    horiz_conn(out, adc, "<-", scalar)
    horiz_conn(out, adc1, "<-", scalar)
    vert_conn(out, scalar, "<-", packers)
    vert_conn(out, packers, "->", meta_fifos)
    meta_fifos_out_y = meta_fifos.bottom + y_spacing
    multi_line(out, [meta_fifos.x_middle, meta_fifos.bottom + 2, "v", meta_fifos_out_y - 2])
    out.putf(
        '<text x="%d" y="%d" text-anchor="middle" dominant-baseline="hanging">To TDMA-RISC</text>',
        meta_fifos.x_middle,
        meta_fifos_out_y + 2,
    )

    sfpu_cfg0 = rect_text(
        out,
        dict(x=sfpu.right + x_spacing, y=sfpu.y, w=acl.w, h=rwc_f.h, color=DATA_COLOR),
        ["Lane Configuration", "8x 18b"],
    )
    sfpu_cfg1 = rect_text(
        out,
        dict(x=sfpu.right + x_spacing, bottom=sfpu.bottom, w=acl.w, h=rwc_f.h, color=DATA_COLOR),
        ['<tspan font-family="monospace">SFPLOADMACRO</tspan>', "Configuration; 8x 268b"],
    )
    horiz_conn(out, sfpu, "<>", sfpu_cfg0)
    horiz_conn(out, sfpu, "<>", sfpu_cfg1)

    mux_y_pad = 15
    mux_in = mux(
        out,
        dict(x=scalar.right + x_spacing, y=unpackers.y_middle - mux_y_pad, w=10, bottom=packers.y_middle + mux_y_pad),
        ">",
    )
    horiz_conn(out, unpackers, "->", mux_in, unpackers.y_middle)
    horiz_conn(out, scalar, "<>", mux_in)
    horiz_conn(out, packers, "->", mux_in, packers.y_middle)

    thcon_mux = mux(out, dict(x=mux_in.right + x_spacing, y_middle=mux_in.y_middle, w=10, h=5 * 24 + 2 * 15), "<")
    line_text_above(out, (mux_in.right, mux_in.y_middle), (thcon_mux.x, mux_in.y_middle))

    y = thcon_mux.y + 15
    for target in [
        "NoC 0 Configuration / Command",
        "NoC 1 Configuration / Command",
        "NoC Overlay Configuration / Command",
        "TDMA-RISC Configuration / Command",
        "PIC Configuration / Status",
        "Tile Control / Debug / Status",
    ]:
        wire_text_right(out, thcon_mux.right, y, target)
        y = y + 24

    out.put("</svg>\n")
    return str(out)


def diagrams() -> dict[str, str]:
    return {"TensixBackendMisc.svg": tensix_backend_misc()}
