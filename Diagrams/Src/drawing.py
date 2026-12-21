# SPDX-FileCopyrightText: © 2025 Tenstorrent AI ULC
#
# SPDX-License-Identifier: Apache-2.0

"""Shared drawing primitives for the SVG diagrams: boxes with text, muxes, arrows and wires."""

from collections.abc import Sequence
from typing import Any

__all__ = [
    "DATA_COLOR",
    "FE_COLOR",
    "INSN_COLOR",
    "MUX_COLOR",
    "XU_COLOR",
    "Box",
    "Path",
    "Svg",
    "fixup",
    "line_text_above",
    "multi_line",
    "multi_line_with_gaps",
    "mux",
    "num",
    "rect_text",
    "svg_start",
    "thick_arrow",
]

MUX_COLOR = "#e9ddaf"
DATA_COLOR = "#f4d7e3"
XU_COLOR = "#d4aa00"
FE_COLOR = "#87deaa"
INSN_COLOR = "#aaaaff"

# A wire for multi_line: x, y, then pairs of a direction (< > ^ v) and the new coordinate.
Path = Sequence[Any]


def num(x: float) -> str:
    """A number as text in a label: integral values without a fraction."""
    return "%.14g" % x


class Svg:
    """Accumulates SVG text. putf formats like C's printf: %d truncates, %g is shortest."""

    def __init__(self) -> None:
        self.parts: list[str] = []

    def put(self, text: str) -> "Svg":
        self.parts.append(text)
        return self

    def putf(self, fmt: str, *args: object) -> "Svg":
        self.parts.append(fmt % args)
        return self

    def __str__(self) -> str:
        return "".join(self.parts)


def svg_start(out: Svg, w: float, h: float, rx: float = 15) -> None:
    out.putf('<svg version="1.1" width="%u" height="%u" xmlns="http://www.w3.org/2000/svg">', w, h)
    out.putf('<rect width="%u" height="%u" rx="%d" stroke="transparent" fill="white"/>', w, h, rx)


class Box(dict[str, Any]):
    """Rectangle dimensions: give x (or right, or x_middle) with w, and y (or bottom, or y_middle) with h; the
    other edges and the middles are filled in. Fields read as attributes; an absent one reads as None."""

    def __getattr__(self, name: str) -> Any:
        return self.get(name)

    def __setattr__(self, name: str, value: Any) -> None:
        self[name] = value


def fixup(dims: dict[str, Any]) -> Box:
    d = dims if isinstance(dims, Box) else Box(dims)
    if d.x is None:
        if d.right is not None:
            d.x = d.right - d.w
        elif d.x_middle is not None:
            d.x = d.x_middle - d.w * 0.5
    if d.w is None and d.right is not None:
        d.w = d.right - d.x
    if d.y is None:
        if d.bottom is not None:
            d.y = d.bottom - d.h
        elif d.y_middle is not None:
            d.y = d.y_middle - d.h * 0.5
    if d.h is None and d.bottom is not None:
        d.h = d.bottom - d.y
    d.right = d.x + d.w
    d.bottom = d.y + d.h
    d.x_middle = d.x + d.w * 0.5
    d.y_middle = d.y + d.h * 0.5
    return d


def rect_text(out: Svg, dims: dict[str, Any], text: str | Sequence[str]) -> Box:
    d = fixup(dims)
    if d.rhombus:
        out.putf(
            '<path d="M %g %g L %g %g L %g %g L %g %g Z" stroke="black" fill="%s" stroke-width="1"/>',
            d.x,
            d.y_middle,
            d.x_middle,
            d.y,
            d.right,
            d.y_middle,
            d.x_middle,
            d.bottom,
            d.color or "white",
        )
    else:
        out.putf(
            '<rect x="%g" y="%g" width="%g" height="%g" stroke="black" fill="%s" stroke-width="1"/>',
            d.x,
            d.y,
            d.w,
            d.h,
            d.color or "white",
        )
    if isinstance(text, str):
        text = [text]
    line_spacing = 20
    y = d.y + (d.h_text if d.h_text is not None else d.h) * 0.5 - line_spacing * 0.5 * (len(text) - 1)
    for line in text:
        out.putf(
            '<text x="%d" y="%d" text-anchor="middle" dominant-baseline="middle">%s</text>', d.x + d.w * 0.5, y, line
        )
        y = y + line_spacing
    return d


def mux(out: Svg, dims: dict[str, Any], direction: str) -> Box:
    """A trapezium within the bounding box dims, its narrow side towards direction (one of < > ^ v)."""
    d = fixup(dims)
    # [0] - [1]
    #  |     |
    # [3] - [2]
    x = [d.x, d.x + d.w, d.x + d.w, d.x]
    y = [d.y, d.y, d.y + d.h, d.y + d.h]
    slope = 0.5
    if direction == "<":
        y[0] += d.w * slope
        y[3] -= d.w * slope
    elif direction == ">":
        y[1] += d.w * slope
        y[2] -= d.w * slope
    elif direction == "^":
        x[0] += d.h * slope
        x[1] -= d.h * slope
    elif direction == "v":
        x[3] += d.h * slope
        x[2] -= d.h * slope
    else:
        raise ValueError("Unknown direction " + direction)
    out.putf(
        '<path d="M %g %g L %g %g L %g %g L %g %g Z" stroke="black" fill="%s" stroke-width="1"/>',
        x[0],
        y[0],
        x[1],
        y[1],
        x[2],
        y[2],
        x[3],
        y[3],
        MUX_COLOR,
    )
    d.mux = True
    return d


def line_text_above(out: Svg, frm: Sequence[float], to: Sequence[float], text: str | None = None) -> None:
    out.putf(
        '<path d="M %g %g L %g %g" stroke="black" fill="transparent" stroke-width="1"/>', frm[0], frm[1], to[0], to[1]
    )
    if text is not None:
        out.putf(
            '<text x="%d" y="%d" text-anchor="middle">%s</text>',
            (frm[0] + to[0]) * 0.5,
            (frm[1] + to[1]) * 0.5 - 4,
            text,
        )


def thick_arrow(
    out: Svg, x1: float, y1: float, heads: str, x2: float, y2: float, color: str, size: float | None = None
) -> None:
    """A filled arrow from (x1, y1) to (x2, y2); heads is two characters, each < > or -, for the two ends."""
    size = size or 1
    dx = x2 - x1
    dy = y2 - y1
    scale = (dx * dx + dy * dy) ** -0.5
    dx = dx * scale
    dy = dy * scale
    nx, ny = dy, -dx  # Normal to (dx, dy)
    pts = []
    hw = 2 * size  # Half-width of the stem
    aw = 6 * size  # Half-width of the heads
    if heads[0] == "<":
        pts += [
            (x1 + dx * aw + nx * hw, y1 + dy * aw + ny * hw),
            (x1 + dx * aw + nx * aw, y1 + dy * aw + ny * aw),
            (x1, y1),
            (x1 + dx * aw - nx * aw, y1 + dy * aw - ny * aw),
            (x1 + dx * aw - nx * hw, y1 + dy * aw - ny * hw),
        ]
    elif heads[0] == ">":
        pts += [(x1 + nx * hw, y1 + ny * hw), (x1 + dx * hw * 0.5, y1 + dy * hw * 0.5), (x1 - nx * hw, y1 - ny * hw)]
    else:
        pts += [(x1 + nx * hw, y1 + ny * hw), (x1 - nx * hw, y1 - ny * hw)]
    if heads[1] == ">":
        pts += [
            (x2 - dx * aw - nx * hw, y2 - dy * aw - ny * hw),
            (x2 - dx * aw - nx * aw, y2 - dy * aw - ny * aw),
            (x2, y2),
            (x2 - dx * aw + nx * aw, y2 - dy * aw + ny * aw),
            (x2 - dx * aw + nx * hw, y2 - dy * aw + ny * hw),
        ]
    elif heads[1] == "<":
        pts += [(x2 - nx * hw, y2 - ny * hw), (x2 - dx * hw * 0.5, y2 - dy * hw * 0.5), (x2 + nx * hw, y2 + ny * hw)]
    else:
        pts += [(x2 - nx * hw, y2 - ny * hw), (x2 + nx * hw, y2 + ny * hw)]
    out.put('<path d="')
    cmd = "M"
    for px, py in pts:
        out.putf("%s %g %g", cmd, px, py)
        cmd = " L"
    out.putf(' Z" stroke="transparent" fill="%s" stroke-width="1"/>', color).put("\n")


def _toward(x: float, y: float, ox: float, oy: float) -> tuple[float, float]:
    """The point 3 units from (x, y) towards (ox, oy)."""
    dx = ox - x
    dy = oy - y
    scale = (dx * dx + dy * dy) ** -0.5 * 3
    return x + dx * scale, y + dy * scale


def multi_line(
    out: Svg,
    path: Path,
    head: bool | str | None = None,
    color: str | None = None,
    stroke_width: float | None = None,
    thick: float | None = None,
) -> None:
    """A wire with rounded corners: path is x, y, then pairs of a direction (< > to set x, ^ v to set y) and the new
    coordinate. head is False for no arrowhead, "both" for one at each end; thick draws a thick arrowhead."""
    if thick:
        stroke_width = thick * 4
    x, y = path[0], path[1]
    out.putf('<path d="M %g %g', x, y)
    xs = [x]
    ys = [y]
    for i in range(2, len(path), 2):
        cmd, val = path[i], path[i + 1]
        if cmd in (">", "<"):
            x = val
        elif cmd in ("^", "v"):
            y = val
        else:
            raise ValueError("Invalid command " + cmd)
        xs.append(x)
        ys.append(y)
    for i in range(1, len(xs) - 1):
        cx, cy = _toward(xs[i], ys[i], xs[i - 1], ys[i - 1])
        out.putf(" L %g %g", cx, cy)
        out.putf(" Q %g %g %g %g", xs[i], ys[i], *_toward(xs[i], ys[i], xs[i + 1], ys[i + 1]))
    x, y = xs[-1], ys[-1]
    x0, y0 = x, y
    if thick:
        dx, dy = _toward(0, 0, xs[-2] - x, ys[-2] - y)
        x0 = x + dx * (thick * 4) / 3
        y0 = y + dy * (thick * 4) / 3
    color = color or "black"
    out.putf(' L %g %g" stroke="%s" fill="transparent" stroke-width="%g"/>', x0, y0, color, stroke_width or 1)
    if thick:
        thick_arrow(out, x0, y0, "->", x, y, color, thick)
    elif head is not False:
        _wire_head(out, x, y, xs[-2], ys[-2], color)
    if head == "both":
        _wire_head(out, xs[0], ys[0], xs[1], ys[1], color)


def _wire_head(out: Svg, x: float, y: float, fx: float, fy: float, color: str) -> None:
    dx, dy = _toward(0, 0, fx - x, fy - y)
    nx, ny = dy, -dx
    out.putf(
        '<path d="M %g %g L %g %g L %g %g" stroke="%s" fill="transparent" stroke-width="1"/>',
        x + dx + nx,
        y + dy + ny,
        x,
        y,
        x + dx - nx,
        y + dy - ny,
        color,
    )


def multi_line_with_gaps(out: Svg, path: Path, color: str | None = None) -> None:
    """As multi_line without arrowheads, but a direction written with a leading space starts a new wire there."""
    x, y = path[0], path[1]
    sub = [x, y]
    for i in range(2, len(path), 2):
        cmd, val = path[i], path[i + 1]
        if cmd[0] == " ":
            multi_line(out, sub, head=False, color=color)
            sub = []
            cmd = cmd[1]
        if cmd in (">", "<"):
            x = val
        elif cmd in ("^", "v"):
            y = val
        else:
            raise ValueError("Invalid command " + cmd)
        if not sub:
            sub = [x, y]
        else:
            sub += [cmd, val]
    multi_line(out, sub, color=color)
