# SPDX-FileCopyrightText: © 2025 Tenstorrent AI ULC
#
# SPDX-License-Identifier: Apache-2.0

"""Cross-lane data movement patterns: grids of lanes before and after, each datum labelled by its source row and
column. A lane_transform(row, col) gives the source (row, col) of a cell, a string to print instead, or None."""

import math
from collections.abc import Callable
from typing import Any

from drawing import *

CHARS = "ABCDEFGHIJKLMNOP"

# A cell's source (row, column), a string to print in it, or None for an empty cell.
Source = tuple[int, int] | str | None


def ident(r: int, c: int) -> Source:
    return r, c


def dst_even(r: int, c: int) -> Source:
    if c % 2 == 0:
        return r, c // 2
    return None


def dst_odd(r: int, c: int) -> Source:
    if c % 2 == 1:
        return r, (c - 1) // 2
    return None


def hsl(h: float, s: float, l: float) -> str:
    a = s * min(l, 1 - l)
    t = []
    for n in (0, 8, 4):
        k = (n + h * 12) % 12
        rgb = l - a * max(-1, min(k - 3, 9 - k, 1))
        t.append("%02x" % int(rgb * 255))
    return "#" + "".join(t)


class Ctx:
    def __init__(self) -> None:
        self.out = Svg()
        self.h = 5.5
        self.w = 75.5 + 16 * 30
        self.margin = 75.5
        self.w_scale = 1
        self.def_id = 0
        self.chars = CHARS

    def grid(
        self,
        cols: int,
        label: str | list[str],
        rows: int = 4,
        ctx_rows: int = 0,
        lane_transform: Callable[[int, int], Source] = ident,
        row_bias: int = 0,
        s_scale: float = 1,
        transp: bool = False,
        skip_row_label: bool = False,
    ) -> None:
        out = self.out
        x = self.margin
        cw = math.floor((self.w - x) / 16) * (16 / cols)
        ch = 26
        grid_mask = ""
        if ctx_rows > 0:
            self.def_id += 1
            def_id = self.def_id
            out.putf('<defs><linearGradient id="lg%u" x1="0%%" y1="0%%" x2="0%%" y2="100%%">\n', def_id)
            out.putf('<stop offset="0%%" stop-color="black"/>\n')
            out.putf('<stop offset="%u%%" stop-color="white"/>\n', math.floor(100 * ctx_rows / (rows + ctx_rows * 2)))
            out.putf(
                '<stop offset="%u%%" stop-color="white"/>\n', math.ceil(100 * (rows + ctx_rows) / (rows + ctx_rows * 2))
            )
            out.putf('<stop offset="100%%" stop-color="black"/>\n')
            out.putf(
                '</linearGradient><mask id="m%u" maskUnits="userSpaceOnUse" x="%g" y="%g" width="%g" height="%g">\n',
                def_id,
                0,
                0,
                x + cw * cols + 2,
                self.h + ch * (rows + ctx_rows * 2),
            )
            out.putf(
                '<rect x="%g" y="%g" width="%g" height="%g" stroke="transparent" fill="url(\'#lg%u\')"/></mask></defs>\n',
                x - 1,
                self.h,
                cw * cols + 2,
                ch * (rows + ctx_rows * 2),
                def_id,
            )
            grid_mask = " mask=\"url('#m%u')\"" % def_id
        self.h = self.h + ch * ctx_rows
        y = self.h
        for row in range(-ctx_rows, rows + ctx_rows):
            for col in range(cols):
                label_text = ""
                if 0 <= row < rows:
                    src = lane_transform(row, col)
                    if isinstance(src, str):
                        label_text = src
                    elif src is not None:
                        lr, lc = src
                        lr = lr + row_bias
                        if transp:
                            color = hsl(lr * 0.5 * 0.101125, 1 - lc * s_scale * 2 * 0.101125, 0.92)
                        else:
                            color = hsl(lc * 0.101125, 1 - lr * s_scale * 2 * 0.101125, 0.92)
                        out.putf(
                            '<rect x="%g" y="%g" width="%g" height="%g" stroke="transparent" fill="%s"/>\n',
                            x + col * cw,
                            y + row * ch,
                            cw,
                            ch,
                            color,
                        )
                        label_text = ("" if skip_row_label else self.chars[lr : lr + 1]) + self.chars[lc : lc + 1]
                if label_text != "":
                    out.putf(
                        '<text x="%d" y="%d" text-anchor="middle" dominant-baseline="middle" font-family="monospace">%s</text>\n',
                        x + (col + 0.5) * cw,
                        y + (row + 0.5) * ch,
                        label_text,
                    )
        for row in range(-ctx_rows, rows + ctx_rows + 1):
            out.putf(
                '<path d="M %g %g L %g %g" stroke="black" fill="transparent" stroke-width="1"%s/>\n',
                x,
                y + row * ch,
                x + cw * cols,
                y + row * ch,
                grid_mask,
            )
        for col in range(cols + 1):
            out.putf(
                '<path d="M %g %g L %g %g" stroke="black" fill="transparent" stroke-width="1"%s/>\n',
                x + col * cw,
                y - ctx_rows * ch,
                x + col * cw,
                y + (rows + ctx_rows) * ch,
                grid_mask,
            )
        labels = label if isinstance(label, list) else [label]
        line_spacing = ch
        y = self.h + ch * rows * 0.5 - line_spacing * 0.5 * (len(labels) - 1)
        for line in labels:
            out.putf(
                '<text x="%d" y="%d" text-anchor="end" dominant-baseline="middle" font-family="monospace">%s</text>\n',
                self.margin - 5,
                y,
                line,
            )
            y = y + line_spacing
        self.h = self.h + ch * (rows + ctx_rows)

    def lreg(self, label: str, **args: Any) -> None:
        self.grid(8, label, **args)

    def _middle(self) -> float:
        return self.margin + math.floor((self.w - self.margin) / 16) * 8

    def to(self) -> None:
        ypad = 10
        height = 40
        x = self._middle()
        thick_arrow(self.out, x, self.h + ypad, "->", x, self.h + ypad + height, "black", 3)
        self.h = self.h + ypad + height + ypad

    def to_from(self) -> None:
        xpad = 40
        ypad = 10
        height = 40
        x = self._middle()
        thick_arrow(self.out, x - xpad, self.h + ypad, "->", x - xpad, self.h + ypad + height, "black", 3)
        thick_arrow(self.out, x + xpad, self.h + ypad, "<-", x + xpad, self.h + ypad + height, "black", 3)
        self.out.putf(
            '<text x="%d" y="%d" text-anchor="middle" dominant-baseline="middle" font-size="125%%">or</text>\n',
            x,
            self.h + ypad + height * 0.5,
        )
        self.h = self.h + ypad + height + ypad

    def dst(self, label: str = "Dst", **args: Any) -> None:
        self.grid(16, label, ctx_rows=1, **args)

    def src_row(self, label: str, **args: Any) -> None:
        self.grid(16, label, rows=1, ctx_rows=1, **args)

    def src_16_rows(self, label: Callable[[int], str], **args: Any) -> None:
        self.grid(16, [label(i) for i in range(16)], rows=16, ctx_rows=1, s_scale=0.25, **args)

    def or_(self) -> None:
        h = 40
        self.out.putf(
            '<text x="%d" y="%d" text-anchor="middle" dominant-baseline="middle" font-size="125%%">or</text>\n',
            self._middle(),
            self.h + h * 0.5,
        )
        self.h = self.h + h

    def spacer(self) -> None:
        self.h = self.h + 10


def rotate_right(r: int, c: int) -> Source:
    return r, (c - 1) % 8


def sfpload(ctx: Ctx) -> None:
    ctx.dst(lane_transform=dst_even)
    ctx.or_()
    ctx.dst(lane_transform=dst_odd)
    ctx.to()
    ctx.lreg("LReg[VD]")


def sfpstore(ctx: Ctx) -> None:
    ctx.lreg("LReg[VD]")
    ctx.to()
    ctx.dst(lane_transform=dst_even)
    ctx.or_()
    ctx.dst(lane_transform=dst_odd)


def shflror1(ctx: Ctx) -> None:
    ctx.lreg("LReg[VC]")
    ctx.to()
    ctx.lreg("LReg[VD]", lane_transform=rotate_right)


def shflshr1(ctx: Ctx, lane0: Source) -> None:
    ctx.lreg("LReg[VC]", lane_transform=lambda r, c: (r, c) if c != 7 else None)
    ctx.to()
    ctx.lreg("LReg[VD]", lane_transform=lambda r, c: lane0 if c == 0 else (r, (c - 1) % 8))


def copy4(ctx: Ctx) -> None:
    s = 0.5
    ctx.lreg("LReg[0]", transp=True, s_scale=s, lane_transform=lambda r, c: "")
    for i in range(1, 4):
        ctx.spacer()
        ctx.lreg("LReg[%d]" % i, transp=True, s_scale=s, row_bias=(i - 1) * 4)
    ctx.to()
    for i in range(3):
        ctx.lreg("LReg[%d]" % i, transp=True, s_scale=s, row_bias=i * 4)
        ctx.spacer()
    ctx.lreg("LReg[3]", transp=True, s_scale=s, lane_transform=lambda r, c: "0")


def chained_copy4(ctx: Ctx) -> None:
    s = 0.5
    ctx.lreg("LReg[0]", transp=True, s_scale=s, lane_transform=lambda r, c: (r, c) if r > 0 else None)
    for i in range(1, 4):
        ctx.spacer()
        ctx.lreg("LReg[%d]" % i, transp=True, s_scale=s, row_bias=i * 4)
    ctx.to()
    for i in range(3):
        ctx.lreg("LReg[%d]" % i, transp=True, s_scale=s, row_bias=(i + 1) * 4)
        ctx.spacer()
    ctx.lreg("LReg[3]", transp=True, s_scale=s, lane_transform=lambda r, c: (r + 1, c) if r < 3 else "0")


def shflror1_and_copy4(ctx: Ctx) -> None:
    s = 0.5
    ctx.lreg("LReg[VC]", s_scale=s, transp=True)
    ctx.spacer()
    ctx.lreg("LReg[0]", s_scale=s, transp=True, lane_transform=lambda r, c: "")
    for i in range(1, 4):
        ctx.spacer()
        ctx.lreg("LReg[%d]" % i, s_scale=s, transp=True, row_bias=i * 4)
    ctx.to()
    for i in range(3):
        ctx.lreg("LReg[%d]" % i, s_scale=s, transp=True, row_bias=(i + 1) * 4)
        ctx.spacer()
    ctx.lreg("LReg[3]", s_scale=s, transp=True, lane_transform=rotate_right)


def sfptransp(ctx: Ctx) -> None:
    s = 0.5
    for g in (0, 4):
        if g != 0:
            ctx.h = 5.5
            ctx.out.putf('<g transform="translate(%g 0)">\n', ctx.w + 5.5)
            ctx.chars = CHARS.lower()
        for i in range(4):
            if i != 0:
                ctx.spacer()
            ctx.lreg("LReg[%u]" % (g + i), s_scale=s, transp=True, row_bias=i * 4)
        ctx.to_from()
        for i in range(4):
            if i != 0:
                ctx.spacer()
            ctx.lreg("LReg[%u]" % (g + i), s_scale=s, transp=True, lane_transform=lambda r, c, i=i: (r * 4 + i, c))
        if g != 0:
            ctx.out.put("</g>\n")
            ctx.w_scale = 2
            ctx.chars = CHARS


def sfpconfig(ctx: Ctx) -> None:
    ctx.lreg("LReg[0]", skip_row_label=True, lane_transform=lambda r, c: (r, c) if r == 0 else None)
    ctx.to()
    ctx.lreg("LReg[VD]", skip_row_label=True, lane_transform=lambda r, c: (0, c))


def shiftxb0(ctx: Ctx) -> None:
    ctx.src_row("SrcB[i]", skip_row_label=True)
    ctx.to()
    ctx.src_row("SrcB[i]", skip_row_label=True, lane_transform=lambda r, c: (r, (c + 1) % 16))


def shiftxb1(ctx: Ctx) -> None:
    ctx.src_row("SrcB[i]", skip_row_label=True, lane_transform=lambda r, c: (r, c) if c != 0 else None)
    ctx.to()
    ctx.src_row("SrcB[i]", skip_row_label=True, lane_transform=lambda r, c: "0" if c == 15 else (r, c + 1))


def shiftxa2(ctx: Ctx) -> None:
    ctx.src_16_rows(lambda r: "SrcA[?]", lane_transform=lambda r, c: (r, c) if c != 15 else None)
    ctx.to()
    ctx.src_16_rows(lambda r: "SrcA[%2d]" % r, lane_transform=lambda r, c: "0" if c == 0 else (r, c - 1))


def shiftxa3(ctx: Ctx) -> None:
    ctx.src_16_rows(lambda r: "SrcA[?]", lane_transform=lambda r, c: (r, c) if c != 0 else None)
    ctx.to()
    ctx.src_16_rows(lambda r: "SrcA[%2d]" % r, lane_transform=lambda r, c: "0" if c == 15 else (r, c + 1))


def trnspsrcb(ctx: Ctx) -> None:
    ctx.src_16_rows(lambda r: "SrcB[%2d]" % (16 + r))
    ctx.to_from()
    ctx.src_16_rows(lambda r: "SrcB[%2d]" % (16 + r), lane_transform=lambda r, c: (c, r))


def mvmul(ctx: Ctx) -> None:
    ctx.src_row("SrcB[i]", skip_row_label=True)
    ctx.to()
    ctx.grid(16, "7x16", rows=7, skip_row_label=True, lane_transform=lambda r, c: (0, c) if r % 2 == 0 else "0")


DIAGRAMS = {
    "SFPLOAD": sfpload,
    "SFPSTORE": sfpstore,
    "SHFLROR1": shflror1,
    "SHFLSHR1": lambda ctx: shflshr1(ctx, "Bug"),
    "SHFLSHR1_BH": lambda ctx: shflshr1(ctx, "0"),
    "COPY4": copy4,
    "CHAINED_COPY4": chained_copy4,
    "SHFLROR1_AND_COPY4": shflror1_and_copy4,
    "SFPTRANSP": sfptransp,
    "SFPCONFIG": sfpconfig,
    "SHIFTXB0": shiftxb0,
    "SHIFTXB1": shiftxb1,
    "SHIFTXA2": shiftxa2,
    "SHIFTXA3": shiftxa3,
    "TRNSPSRCB": trnspsrcb,
    "MVMUL": mvmul,
}


def cross_lane(fn: Callable[[Ctx], None]) -> str:
    ctx = Ctx()
    fn(ctx)
    ctx.h = ctx.h + 5.5
    ctx.w = (ctx.w + 5.5) * ctx.w_scale
    out = Svg()
    svg_start(out, ctx.w, ctx.h, rx=5)
    out.put(str(ctx.out))
    out.put("</svg>")
    return str(out)


def diagrams() -> dict[str, str]:
    return {"CrossLane_%s.svg" % name: cross_lane(fn) for name, fn in DIAGRAMS.items()}
