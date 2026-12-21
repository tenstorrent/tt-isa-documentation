# SPDX-FileCopyrightText: © 2025 Tenstorrent AI ULC
#
# SPDX-License-Identifier: Apache-2.0

import itertools
from collections.abc import Sequence

from drawing import *

MONO = '<tspan font-family="monospace">%s</tspan>'


def v_chain(out: Svg, boxes: Sequence[Box]) -> None:
    for a, b in itertools.pairwise(boxes):
        x = (max(a.x, b.x) + min(a.right, b.right)) * 0.5
        multi_line(out, [x, a.bottom + 1, "v", b.y - 2])


def v_chain3(out: Svg, boxes: Sequence[Box]) -> None:
    for a, b in itertools.pairwise(boxes):
        x = (max(a.x, b.x) + min(a.right, b.right)) * 0.5
        for dx in (-1, 0, 1):
            multi_line(out, [x + dx * 15, a.bottom + 1, "v", b.y - 2])


def unpacker_pipeline() -> str:
    out = Svg()
    w = 836
    svg_start(out, w, 715)

    y_spacing = 20
    xu_h = 42
    iag = [
        rect_text(out, dict(x=5.5, w=320, y=5.5, h=xu_h, color=XU_COLOR), ["Input Address Generator and Datum Count"])
    ]
    iag.append(
        rect_text(
            out,
            dict(right=w - 5.5, w=iag[0].w, y=iag[0].y, h=iag[0].h, color=XU_COLOR),
            ["Input Address Generator and Datum Count"],
        )
    )
    rsi = rect_text(
        out,
        dict(x=iag[0].right + y_spacing, right=iag[1].x - y_spacing, y=iag[0].y, h=iag[0].h, color=DATA_COLOR),
        ["RSI Cache", "(for decompression)"],
    )
    multi_line(out, [rsi.x - 1, rsi.y_middle, "<", iag[0].right + 2])
    multi_line(out, [rsi.right + 1, rsi.y_middle, ">", iag[1].x - 2])
    l1 = rect_text(
        out,
        dict(x=iag[0].x, right=iag[1].right, h=50, y=iag[0].bottom + y_spacing, color=DATA_COLOR),
        ["Input from L1"],
    )
    multi_line(out, [rsi.x_middle, l1.y - 1, "^", rsi.bottom + 2])

    l1_streams: list[Box] = []
    labels = ["RLE Stream", "Exponent Stream", "Datum Stream", "Datum Stream", "Exponent Stream", "RLE Stream"]
    for i, label in enumerate(labels, 1):
        x = l1.x if i == 1 else l1_streams[-1].right + 10
        if i == 4:
            x = x + 7
        stream = rect_text(out, dict(x=x, w=128, h=32, y=l1.bottom + y_spacing * 2 + 10, color=DATA_COLOR), [label])
        l1_streams.append(stream)
        if i < 3 or i > 4:
            v_chain(out, [l1, stream])
        gen = iag[0 if i <= 3 else 1]
        x = (max(gen.x, stream.x) + min(gen.right, stream.right)) * 0.5
        multi_line(out, [x, gen.bottom + 1, "v", l1.y - 2])
        if i == 3 or i == 4:
            multi_line(out, [x, l1.bottom + 1, "v", stream.y - 2])
    data_mux = mux(
        out, dict(x=l1_streams[2].x_middle, right=l1_streams[3].x_middle, y=l1.bottom + y_spacing, h=10), "^"
    )
    v_chain3(out, [l1, data_mux, l1_streams[2]])
    v_chain3(out, [data_mux, l1_streams[3]])

    fc = []
    for i in (1, 2):
        j = i * 2 - 1
        fc.append(
            rect_text(
                out,
                dict(
                    x=l1_streams[j].x,
                    right=l1_streams[j + 1].right,
                    y=l1_streams[j].bottom + y_spacing,
                    h=xu_h,
                    h_text=xu_h + 2,
                    color=XU_COLOR,
                ),
                ["Format Conversion"],
            )
        )
        v_chain(out, [l1_streams[j], fc[-1]])
        v_chain(out, [l1_streams[j + 1], fc[-1]])

    decomp = []
    for i in (1, 2):
        j = i * 4 - 4
        dw = l1_streams[j + 1].right - l1_streams[j].x
        x = l1_streams[j].x + (1.5 - i) * l1_streams[0].w * 0.5
        decomp.append(
            rect_text(
                out,
                dict(x=x, w=dw, y=fc[i - 1].bottom + y_spacing, h=xu_h, h_text=xu_h + 2, color=XU_COLOR),
                ["Decompress (Optional)"],
            )
        )
    v_chain(out, [l1_streams[0], decomp[0]])
    v_chain(out, [l1_streams[-1], decomp[1]])

    upsample = []
    for i in range(2):
        upsample.append(
            rect_text(
                out,
                dict(
                    x_middle=decomp[i].x_middle,
                    w=(decomp[i].w + l1_streams[0].w) * 0.5,
                    y=decomp[i].bottom + y_spacing,
                    h=xu_h,
                    h_text=xu_h + 2,
                    color=XU_COLOR,
                ),
                ["Upsample (Optional)"],
            )
        )

    wait = []
    for i, src in enumerate(["SrcA", "SrcB"]):
        j = i * 3 + 1
        wait.append(
            rect_text(
                out,
                dict(
                    x_middle=upsample[i].x_middle,
                    w=l1_streams[j].w,
                    y=upsample[i].bottom + y_spacing,
                    h=50,
                    color=XU_COLOR,
                ),
                ["Wait for", MONO % src],
            )
        )
        v_chain(out, [fc[i], decomp[i], upsample[i], wait[i]])

    dst_mux = mux(out, dict(x=l1_streams[0].x, right=l1_streams[2].x_middle, y=wait[0].bottom + y_spacing, h=10), "^")
    transpose = rect_text(
        out,
        dict(x=dst_mux.x_middle + 5, right=dst_mux.right, y=dst_mux.bottom + y_spacing, h=xu_h, color=XU_COLOR),
        ["Transpose", "(Optional)"],
    )
    out_dst = rect_text(
        out,
        dict(x=dst_mux.x, w=transpose.w, y=transpose.bottom + y_spacing, h=l1.h, color=DATA_COLOR),
        ["Output to", MONO % "Dst"],
    )
    out_srca = rect_text(
        out,
        dict(right=dst_mux.right, w=transpose.w, y=transpose.bottom + y_spacing, h=l1.h, color=DATA_COLOR),
        ["Output to", MONO % "SrcA"],
    )
    out_srcb = rect_text(
        out,
        dict(x_middle=wait[1].x_middle, w=transpose.w, y=transpose.bottom + y_spacing, h=l1.h, color=DATA_COLOR),
        ["Output to", MONO % "SrcB"],
    )
    v_chain(out, [wait[0], dst_mux, out_dst])
    v_chain(out, [dst_mux, transpose, out_srca])
    v_chain(out, [wait[1], out_srcb])

    oag_mux = mux(out, dict(x=dst_mux.x, w=dst_mux.w, y=out_dst.bottom + y_spacing, h=10), "v")
    for box in (out_dst, out_srca):
        multi_line(out, [box.x_middle, oag_mux.y - 1, "^", box.bottom + 2])
    for i in range(2):
        oag = rect_text(
            out,
            dict(x_middle=wait[i].x_middle, w=decomp[i].w, y=oag_mux.bottom + y_spacing, h=xu_h, color=XU_COLOR),
            ["Output Address Generator"],
        )
        multi_line(out, [oag.x_middle, oag.y - 1, "^", (oag_mux if i == 0 else out_srcb).bottom + 2])

    rect_text(
        out,
        dict(x_middle=(dst_mux.right + out_srcb.x) * 0.5, w=105, y=dst_mux.y, h=46, color=XU_COLOR),
        ["Register", "Write"],
    )

    out.put("</svg>\n")
    return str(out)


def diagrams() -> dict[str, str]:
    return {"UnpackerPipeline.svg": unpacker_pipeline()}
