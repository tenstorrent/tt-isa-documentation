# SPDX-FileCopyrightText: © 2025 Tenstorrent AI ULC
#
# SPDX-License-Identifier: Apache-2.0

from drawing import *

MONO = '<tspan font-family="monospace">%s</tspan>'


def text(out: Svg, x: float, y: float, anchor: str, baseline: str, s: str) -> None:
    out.putf('<text x="%d" y="%d" text-anchor="%s" dominant-baseline="%s">%s</text>', x, y, anchor, baseline, s)


def packer_pipeline() -> str:
    out = Svg()
    svg_start(out, 836, 1069)

    y_spacing = 20
    xu_h = 42
    iag = rect_text(
        out, dict(x=180.5, y=5.5, w=170 * 3 + 20, h=xu_h, color=XU_COLOR), "Input Address Generator and Datum Count"
    )
    dst = rect_text(
        out,
        dict(x=iag.x, y=iag.bottom + y_spacing, w=(iag.w - 20) / 3, h=50, color=DATA_COLOR),
        ["Datums from", MONO % "Dst"],
    )
    l1_src = rect_text(
        out, dict(right=iag.right, w=dst.w, y=dst.y, h=dst.h, color=DATA_COLOR), ["Datums from L1", "(Packer 0 only)"]
    )
    zero_src = rect_text(
        out,
        dict(x=dst.right + 10, right=l1_src.x - 10, y=dst.y, h=dst.h, color=DATA_COLOR),
        ["Datums from", MONO % "/dev/null"],
    )
    for box in (dst, l1_src, zero_src):
        multi_line(out, [box.x_middle, iag.bottom + 1, "v", box.y - 2])

    fc1 = rect_text(
        out,
        dict(x=dst.x, w=dst.w, y=dst.bottom + y_spacing, h=xu_h, h_text=xu_h + 2, color=XU_COLOR),
        ["Early Format", "Conversion"],
    )
    em = rect_text(
        out,
        dict(x=fc1.x, w=fc1.w, y=fc1.bottom + y_spacing, h=fc1.h, h_text=fc1.h_text, color=XU_COLOR),
        ["Edge Masking", "to zero or minus infinity"],
    )
    relu = rect_text(
        out,
        dict(x=em.x, w=em.w, y=em.bottom + y_spacing, h=em.h, h_text=em.h_text, color=XU_COLOR),
        ["ReLU", "(Optional)"],
    )
    ethr = rect_text(
        out,
        dict(x=relu.x, w=relu.w, y=relu.bottom + y_spacing, h=relu.h, h_text=relu.h_text, color=XU_COLOR),
        ["Exponent", "Thresholding"],
    )
    multi_line(out, [dst.x_middle, dst.bottom + 1, "v", fc1.y - 2])
    multi_line(out, [fc1.x_middle, fc1.bottom + 1, "v", em.y - 2])
    multi_line(out, [em.x_middle, em.bottom + 1, "v", relu.y - 2])
    multi_line(out, [relu.x_middle, relu.bottom + 1, "v", ethr.y - 2])

    mux_pad = 15
    src_mux = mux(
        out, dict(x=ethr.x_middle - mux_pad, y=ethr.bottom + y_spacing, right=l1_src.x_middle + mux_pad, h=10), "v"
    )
    for datums in (ethr, zero_src, l1_src):
        multi_line(out, [datums.x_middle, datums.bottom + 1, "v", src_mux.y - 2])

    ds = rect_text(
        out,
        dict(
            x_middle=src_mux.x_middle,
            w=210,
            y=src_mux.bottom + y_spacing,
            h=70,
            h_text=70 + 6,
            rhombus=True,
            color=FE_COLOR,
        ),
        ["Downsample", "Pattern?"],
    )
    multi_line(out, [ds.x_middle, src_mux.bottom + 1, "v", ds.y - 2])
    ds_discard = rect_text(
        out,
        dict(x=ds.right + 70, y_middle=ds.y_middle, w=zero_src.w, h=zero_src.h, color=DATA_COLOR),
        ["Output to", MONO % "/dev/null"],
    )
    multi_line(out, [ds.right + 2, ds.y_middle, ">", ds_discard.x - 2])
    text(out, ds.right + 5, ds.y_middle - 4, "start", "auto", "Discard")

    comp = rect_text(
        out,
        dict(x_middle=ds.x_middle, w=ds.w, y=ds.bottom + y_spacing, h=70, h_text=70, rhombus=True, color=FE_COLOR),
        ["Performing", "Compression?"],
    )
    multi_line(out, [ds.x_middle, ds.bottom + 1, "v", comp.y - 2])
    text(out, ds.x_middle + 6, (ds.bottom + comp.y) * 0.5 + 1, "start", "middle", "Keep")
    text(out, comp.x - 5, comp.y_middle - 4, "end", "auto", "Yes")

    bfp_choice = rect_text(
        out,
        dict(x=comp.x_middle + 70, w=comp.w, y=comp.bottom, h=70, h_text=70, rhombus=True, color=FE_COLOR),
        ["Output is", "BFP format?"],
    )
    bfp_buf = rect_text(
        out,
        dict(x_middle=bfp_choice.x_middle, w=170, h=32, y=bfp_choice.bottom + y_spacing, color=DATA_COLOR),
        ["Buffer (16 datums)"],
    )
    fc2 = rect_text(
        out,
        dict(x=bfp_buf.x, w=bfp_buf.w, y=bfp_buf.bottom + y_spacing, h=xu_h, h_text=xu_h + 4, color=XU_COLOR),
        ["Late Format", "Conversion"],
    )
    max_exp = rect_text(
        out,
        dict(right=fc2.x - y_spacing, w=fc2.w, y=fc2.y, h=fc2.h, h_text=fc2.h_text, color=XU_COLOR),
        ["Find Maximum", "of 16 Exponents"],
    )
    dbuf = rect_text(
        out,
        dict(x_middle=fc2.x_middle, w=bfp_buf.w, h=bfp_buf.h, y=fc2.bottom + y_spacing, color=DATA_COLOR),
        ["Data Buffer (128b)"],
    )
    ebuf = rect_text(
        out,
        dict(x=max_exp.x, w=max_exp.w, h=bfp_buf.h, y=max_exp.bottom + y_spacing, color=DATA_COLOR),
        ["Exponent Buffer (128b)"],
    )
    multi_line(out, [comp.right + 2, comp.y_middle, ">", bfp_choice.x_middle, "v", bfp_choice.y - 2])
    multi_line(out, [bfp_choice.x_middle, bfp_choice.bottom + 1, "v", bfp_buf.y - 2])
    multi_line(out, [bfp_buf.x_middle, bfp_buf.bottom + 1, "v", fc2.y - 2])
    multi_line(
        out,
        [
            bfp_choice.right + 2,
            bfp_choice.y_middle,
            ">",
            bfp_choice.right + y_spacing,
            "v",
            fc2.y_middle,
            "<",
            fc2.right + 2,
        ],
    )
    multi_line(out, [bfp_buf.x - 1, bfp_buf.y_middle, "<", max_exp.x_middle, "v", max_exp.y - 2])
    multi_line(out, [max_exp.right + 1, max_exp.y_middle, ">", fc2.x - 2])
    multi_line(out, [max_exp.x_middle, max_exp.bottom + 1, "v", ebuf.y - 2])
    multi_line(out, [fc2.x_middle, fc2.bottom + 1, "v", dbuf.y - 2])
    text(out, bfp_choice.x_middle + 6, (bfp_choice.bottom + bfp_buf.y) * 0.5 + 1, "start", "middle", "Yes")

    zero_choice = rect_text(
        out,
        dict(
            right=comp.x_middle - (bfp_choice.x - comp.x_middle),
            w=bfp_choice.w,
            y=bfp_choice.y,
            h=bfp_choice.h,
            h_text=ds.h_text,
            rhombus=True,
            color=FE_COLOR,
        ),
        ["Datum is", "Zero?"],
    )
    multi_line(out, [comp.x - 2, comp.y_middle, "<", zero_choice.x_middle, "v", zero_choice.y - 2])
    multi_line(out, [zero_choice.right + 2, zero_choice.y_middle, ">", bfp_choice.x - 2])
    for box in (comp, zero_choice, bfp_choice):
        text(out, box.right + 5, box.y_middle - 4, "start", "auto", "No")
    text(out, zero_choice.x_middle + 6, zero_choice.bottom + 11, "start", "middle", "Regardless")

    cbuf = rect_text(
        out, dict(right=ebuf.x - y_spacing, w=ebuf.w - 20, h=ebuf.h, y=ebuf.y, color=DATA_COLOR), ["RLE Buffer (128b)"]
    )
    rbuf = rect_text(
        out, dict(right=cbuf.x - y_spacing, w=cbuf.w, h=cbuf.h, y=cbuf.y, color=DATA_COLOR), ["RSI Buffer (128b)"]
    )
    metadata = rect_text(
        out,
        dict(x=rbuf.x, right=cbuf.right, bottom=cbuf.y - y_spacing, h=xu_h, h_text=xu_h + 4, color=XU_COLOR),
        ["Compression Metadata Generator:", "Row Flags, Row Start Indices, RLE of Zeroes"],
    )
    thdr = rect_text(
        out, dict(x=rbuf.x, w=rbuf.w, h=rbuf.h, bottom=metadata.y - y_spacing, color=DATA_COLOR), ["Row Flags (32b)"]
    )
    multi_line(out, [zero_choice.x_middle, zero_choice.bottom + 1, "v", metadata.y - 2])
    for box in (cbuf, rbuf):
        multi_line(out, [box.x_middle, metadata.bottom + 1, "v", box.y - 2])
    multi_line(out, [thdr.x_middle, metadata.y - 1, "^", thdr.bottom + 2])

    exp_stats = rect_text(
        out,
        dict(x=thdr.x, w=thdr.w, h=dst.h, y_middle=(relu.bottom + ethr.y) * 0.5, color=DATA_COLOR),
        ["Exponent", "Histogram"],
    )
    multi_line(out, [relu.x_middle, exp_stats.y_middle, "<", exp_stats.right + 2])

    acc = rect_text(
        out,
        dict(
            x_middle=dbuf.x_middle, w=comp.w, y=dbuf.bottom + y_spacing, h=70, h_text=70, rhombus=True, color=FE_COLOR
        ),
        ["Performing", "Accumulation?"],
    )
    adder = rect_text(out, dict(x=acc.right + 35, w=70, y_middle=acc.y_middle, h=fc2.h, color=XU_COLOR), ["Adder"])
    rect_text(
        out,
        dict(x=dbuf.right + y_spacing, right=adder.right, y=dbuf.y, bottom=adder.y - y_spacing, color=XU_COLOR),
        ["Register", "Write"],
    )
    multi_line(out, [dbuf.x_middle, dbuf.bottom + 1, "v", acc.y - 2])
    multi_line(out, [acc.right + 2, acc.y_middle, ">", adder.x - 2])
    text(out, acc.right + 5, acc.y_middle - 4, "start", "auto", "Yes")

    l1 = rect_text(
        out, dict(x=rbuf.x, right=adder.right, h=dst.h, y=acc.bottom + y_spacing, color=DATA_COLOR), ["Output to L1"]
    )
    for box in (rbuf, cbuf, ebuf, acc):
        multi_line(out, [box.x_middle, box.bottom + 1, "v", l1.y - 2])
    multi_line(out, [adder.x_middle, adder.bottom + 2, "v", l1.y - 2], head="both")
    text(out, acc.x_middle + 6, (acc.bottom + l1.y) * 0.5 + 1, "start", "middle", "No")

    daddr_mux = mux(
        out, dict(x=acc.x_middle - mux_pad, right=adder.x_middle + mux_pad, y=l1.bottom + y_spacing, h=10), "v"
    )
    oag = rect_text(
        out,
        dict(x=l1.x, y=daddr_mux.bottom + y_spacing, w=l1.w, h=xu_h, color=XU_COLOR),
        "Output Address Generator (x4)",
    )
    for i, box in enumerate((rbuf, cbuf, ebuf, acc, adder), 1):
        multi_line(out, [box.x_middle, (daddr_mux if i >= 4 else oag).y - 1, "^", l1.bottom + 2])
    multi_line(out, [daddr_mux.x_middle, oag.y - 1, "^", daddr_mux.bottom + 2])

    out.put("</svg>\n")
    return str(out)


def diagrams() -> dict[str, str]:
    return {"PackerPipeline.svg": packer_pipeline()}
