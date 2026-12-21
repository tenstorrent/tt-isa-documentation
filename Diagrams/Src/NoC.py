# SPDX-FileCopyrightText: © 2025 Tenstorrent AI ULC
#
# SPDX-License-Identifier: Apache-2.0

import re

from drawing import *


def tile_label_wh(x: int, y: int) -> str:
    if x == 0:
        return ["D0", "D0", "", "PCIe", "", "D1", "D1", "D1", "", "", "ARC", "D0"][y]
    elif x == 5:
        return ["D2", "D2", "D3", "D4", "D4", "D5", "D5", "D5", "D4", "D3", "D3", "D2"][y]
    elif y == 0 or y == 6:
        eth = {1: 1, 2: 3, 3: 5, 4: 7, 6: 6, 7: 4, 8: 2, 9: 0}
        return "E" + num(eth[x] + (y / 6 * 8))
    else:
        i = (y - (2 if y >= 7 else 1)) * 8 + (x - (2 if x >= 6 else 1))
        return "T%d" % i


def tile_label_bh(x: int, y: int) -> str:
    if x == 0 or x == 9:
        return "D" + num([0, 0, 1, 1, 2, 3, 3, 3, 2, 2, 1, 0][y] + (x / 9 * 4))
    elif x == 8:
        return ["ARC", "", "SEC", "CPU 0-3", "", "CPU 8-11", "", "CPU 12-15", "", "CPU 4-7", "", ""][y]
    elif y == 1:
        return ["E0", "E2", "E4", "E6", "E8", "E10", "E12", "", "", "E13", "E11", "E9", "E7", "E5", "E3", "E1"][x - 1]
    elif y == 0:
        return {2: "PCIe 0", 11: "PCIe 1"}.get(x, "")
    else:
        i = (y - 2) * 14 + (x - (3 if x >= 10 else 1))
        return "T%d" % i


TILE_LABEL = {"wh": tile_label_wh, "bh": tile_label_bh}
NOC_SIZE = {"wh": (10, 12), "bh": (17, 12)}
TILE_COLORS = {
    "P": "#ffd3e2",
    "E": "#dae4ff",
    "A": "#f2fad3",
    "C": "#d2fad2",
    "S": "#ffd4f9",
    "D": "#d6fff8",
    "T": "#ffebd3",
    "X": "white",
    "": "white",
}
NOC_COLORS = ["#5c009e", "#06829e"]


def noc(noc_id: int, arch: str = "wh", plot_unicast: bool = False, plot_broadcast: int | None = None) -> str:
    """The routers, tiles and NIUs of one NoC, with the hops of a few example unicast or broadcast paths lit."""
    noc_color = NOC_COLORS[noc_id]
    out = Svg()
    cell_w, cell_h = 75, 75
    tile_label = TILE_LABEL[arch]
    noc_w, noc_h = NOC_SIZE[arch]
    svg_start(out, cell_w * noc_w + 15, cell_h * noc_h + 15)

    active_hops = set()
    step = 1 - noc_id * 2

    def key(x: int, y: int, port: str, direction: str) -> str:
        return "%u_%u_%s_%s" % (x % noc_w, y % noc_h, port, direction)

    def plot_unicast_path(from_x: int, from_y: int, to_x: int, to_y: int, flip: bool = False) -> None:
        if flip:
            from_x, to_x = to_x, from_x
            from_y, to_y = to_y, from_y
        x, y = from_x, from_y
        active_hops.add(key(x, y, "niu", "in"))
        while x != to_x or y != to_y:
            nx, ny = x, y
            if noc_id == 0:
                if x != to_x:
                    nx = (nx + 1) % noc_w
                else:
                    ny = (ny + 1) % noc_h
            else:
                if y != to_y:
                    ny = (ny - 1) % noc_h
                else:
                    nx = (nx - 1) % noc_w
            axis = "x" if nx != x else "y"
            active_hops.add(key(x, y, axis, "out"))
            x, y = nx, ny
            active_hops.add(key(x, y, axis, "in"))
        active_hops.add(key(x, y, "niu", "out"))

    def wanted(start: int, end: int, size: int) -> set[int]:
        want = set()
        v = start
        while True:
            want.add(v)
            if v == end:
                return want
            v = (v + step) % size

    def plot_broadcast_path(
        from_x: int, from_y: int, bxy: int, start_x: int, start_y: int, end_x: int, end_y: int
    ) -> None:
        if noc_id == 1:
            start_x, end_x = end_x, start_x
            start_y, end_y = end_y, start_y
        want = {"x": wanted(start_x, end_x, noc_w), "y": wanted(start_y, end_y, noc_h)}
        size = {"x": noc_w, "y": noc_h}
        pos = {"x": from_x, "y": from_y}
        start = {"x": start_x, "y": start_y}
        active_hops.add(key(pos["x"], pos["y"], "niu", "in"))
        major, minor = ("x", "y") if bxy == 0 else ("y", "x")

        def hop(p: dict[str, int], axis: str) -> None:
            active_hops.add(key(p["x"], p["y"], axis, "out"))
            p[axis] = (p[axis] + step) % size[axis]
            active_hops.add(key(p["x"], p["y"], axis, "in"))

        # Stage 1: get to the start along the major axis
        if pos[major] not in want[major]:
            while pos[major] != start[major]:
                hop(pos, major)
        # Stage 2: cover the minor axis, and at each wanted position, stage 3: cover the major axis
        minor_count = len(want[minor])
        while True:
            if pos[minor] in want[minor]:
                p = dict(pos)
                major_count = len(want[major])
                while True:
                    if p[major] in want[major]:
                        if tile_label(p["x"], p["y"])[:1] == "T":
                            active_hops.add(key(p["x"], p["y"], "niu", "out"))
                        major_count -= 1
                        if major_count == 0:
                            break
                    hop(p, major)
                minor_count -= 1
                if minor_count == 0:
                    break
            hop(pos, minor)

    if plot_unicast:
        plot_unicast_path(2, 3, 7, 10)
        if noc_id == 1:
            plot_unicast_path(7, 8, 4, 2)
        else:
            plot_unicast_path(8 + (2 if arch == "bh" else 0), 10, 1, 2)
        plot_unicast_path(1, 5, 1, 7, noc_id == 1)
        plot_unicast_path(3, 9, 5, 9, noc_id == 1)
    if plot_broadcast is not None:
        plot_broadcast_path(2, 2, plot_broadcast, 3, 5, 7 + (3 if arch == "bh" else 0), 9)

    active_color = noc_color
    inactive_color = noc_color + '" fill-opacity="20%' if active_hops else noc_color

    def color(*keys: str) -> str:
        return active_color if any(k in active_hops for k in keys) else inactive_color

    if noc_id == 0:
        out.putf('<g transform="translate(%g %g)">\n', 20 + 0.5, 20 + 0.5)
    else:
        out.putf('<g transform="translate(%g %g)">\n', cell_w - 7 + 0.5, cell_h - 7 + 0.5)
    for y in range(noc_id - 1, noc_id + noc_h):
        for x in range(noc_id - 1, noc_id + noc_w):
            valid_xy = x >= 0 and y >= 0 and x < noc_w and y < noc_h
            cx = x * cell_w
            cy = y * cell_h
            r = 9
            rpad = 13
            if valid_xy:
                # Router
                router_color = color(
                    key(x, y, "x", "in"), key(x, y, "x", "out"), key(x, y, "y", "in"), key(x, y, "y", "out")
                )
                out.putf('<circle cx="%g" cy="%g" r="%u" stroke="transparent" fill="%s"/>', cx, cy, r, router_color)
                out.putf(
                    '<text x="%d" y="%d" text-anchor="middle" dominant-baseline="middle" fill="white" font-size="80%%">R</text>',
                    cx,
                    cy + 1,
                )
                # Tile
                w: float = cell_w - rpad * 2
                h: float = cell_h - rpad * 2
                x0: float = cx + rpad
                y0: float = cy + rpad
                if noc_id == 1:
                    x0 = cx - rpad - w
                    y0 = cy - rpad - h
                label = tile_label(x, y)
                out.putf(
                    '<rect x="%g" y="%g" width="%g" height="%g" stroke="black" fill="%s" stroke-width="1" rx="5" ry="5"/>',
                    x0,
                    y0,
                    w,
                    h,
                    TILE_COLORS[label[:1]],
                )
                if label != "":
                    label = re.sub(" .*", "", label)
                    out.putf(
                        '<text x="%d" y="%d" text-anchor="middle" dominant-baseline="middle">%s</text>',
                        x0 + w * 0.5,
                        y0 + h * (0.78 if noc_id == 0 else 0.25),
                        label,
                    )
                # NIU
                niu_pad = 19
                x0 = cx + niu_pad
                y0 = cy + niu_pad
                w = r * 3 * 1.1
                h = r * 2 * 1.1
                if noc_id == 1:
                    x0 = cx - niu_pad - w
                    y0 = cy - niu_pad - h
                out.putf(
                    '<rect x="%g" y="%g" width="%g" height="%g" stroke="transparent" fill="%s" rx="5" ry="5"/>',
                    x0,
                    y0,
                    w,
                    h,
                    color(key(x, y, "niu", "in"), key(x, y, "niu", "out")),
                )
                out.putf(
                    '<text x="%d" y="%d" text-anchor="middle" dominant-baseline="middle" fill="white" font-size="80%%">NIU</text>',
                    x0 + w * 0.5 + 1,
                    y0 + h * 0.5 + 2,
                )
            # Hops
            l0 = 5
            l1 = 8
            if noc_id == 0:
                # To other routers:
                thick_arrow(out, cx + rpad, cy, "->", cx + cell_w - rpad + 2, cy, color(key(x, y, "x", "out")), 1)
                thick_arrow(out, cx, cy + rpad, "->", cx, cy + cell_h - rpad + 2, color(key(x, y, "y", "out")), 1)
                # To/from NIU:
                for i in (-0.5, 0.5):
                    x0 = cx + rpad - i * 6.5
                    y0 = cy + rpad + i * 6.5
                    thick_arrow(
                        out,
                        x0 - l0,
                        y0 - l0,
                        "->" if i > 0 else "<-",
                        x0 + l1,
                        y0 + l1,
                        color(key(x, y, "niu", "out" if i > 0 else "in")),
                        1,
                    )
            else:
                # To other routers:
                thick_arrow(out, cx - cell_w + rpad - 2, cy, "<-", cx - rpad, cy, color(key(x, y, "x", "out")), 1)
                thick_arrow(out, cx, cy - cell_h + rpad - 2, "<-", cx, cy - rpad, color(key(x, y, "y", "out")), 1)
                # To/from NIU:
                for i in (-0.5, 0.5):
                    x0 = cx - rpad + i * 6.5
                    y0 = cy - rpad - i * 6.5
                    thick_arrow(
                        out,
                        x0 - l1,
                        y0 - l1,
                        "->" if i > 0 else "<-",
                        x0 + l0,
                        y0 + l0,
                        color(key(x, y, "niu", "out" if i < 0 else "in")),
                        1,
                    )
    out.put("</g>\n")
    out.put("</svg>\n")
    return str(out)


HIDE = object()  # A coordinate not labelled


def noc_coords(noc_id: int = 0, style: str | None = None, arch: str = "wh") -> str:
    """The tile grid with each tile's coordinates along the edges, as one NoC numbers them (style)."""
    noc_w, noc_h = NOC_SIZE[arch]
    top = left = right = bottom = 0
    tile_label = TILE_LABEL[arch]
    if style:
        top, left, bottom, right = 25, 52, 5, 5
        if noc_id != 0:
            left, right = right, left
            top, bottom = bottom, top

    harv_x: set[int] = set()
    harv_y: set[int] = set()
    harv_label: set[str] = set()
    untrans_x: dict[int, object] = {}
    untrans_y: dict[int, object] = {}
    if style == "translation":
        harv_y = {7, 10}
        i = 16
        for x in [0, 5] + list(range(noc_w)):
            if x not in untrans_x:
                untrans_x[x] = i
                i = i + 1
        i = 16
        for y in [0, 6] + [y for y in range(noc_h) if y not in harv_y] + list(range(noc_h)):
            if y not in untrans_y:
                untrans_y[y] = i
                i = i + 1
    elif style == "bh_y01":
        untrans_y = {y: (y if y < 2 else HIDE) for y in range(12)}
    elif style == "bh_y211":
        untrans_x = {0: 0, 8: 8, 9: 9}
        untrans_y = {y: (HIDE if y < 2 else y) for y in range(12)}
        harv_x = {5, 11}
        i = 1
        for x in range(1, 17):
            if x not in untrans_x and x not in harv_x:
                untrans_x[x] = i
                i = i + 1
                if i == 8:
                    i = 10
        for x in range(1, 17):
            if x not in untrans_x:
                untrans_x[x] = i
                i = i + 1
    elif style == "bh_y1223":
        untrans_x = {x: HIDE for x in range(1, 17)}
        untrans_x[0] = 18
        untrans_x[9] = 17
        harv_label = {"D2"}
        untrans_y = dict(enumerate([12, 13, 15, 17, 22, 18, 20, 19, 23, 21, 16, 14]))
    elif style == "bh_y24":
        untrans_x = {x: HIDE for x in range(17)}
        untrans_y = {y: HIDE for y in range(12)}
        untrans_x[2] = 19
        untrans_y[0] = 24
        harv_label = {"PCIe 1"}
    elif style == "bh_y25":
        untrans_y = {y: HIDE for y in range(12)}
        untrans_y[1] = 25
        untrans_x = dict(enumerate([HIDE, 20, 22, 24, 25, HIDE, 28, 30, HIDE, HIDE, 31, 29, 27, 26, HIDE, 23, 21]))
        harv_label = {"E8", "E5"}
    elif style == "bh_x8":
        untrans_x = {x: HIDE for x in range(17)}
        untrans_x[8] = 8
        untrans_y = dict(enumerate([0, HIDE, 30, 26, HIDE, 28, HIDE, 29, HIDE, 27, HIDE, HIDE]))

    out = Svg()
    cell_w, cell_h = 60, 60
    svg_start(out, cell_w * noc_w + 1 + left + right, cell_h * noc_h + 1 + top + bottom)
    out.putf('<g transform="translate(%g %g)">\n', left + 0.5, top + 0.5)
    tpad = 5
    for y in range(noc_h):
        for x in range(noc_w):
            w = cell_w - tpad * 2
            h = cell_h - tpad * 2
            x0: float = x * cell_w + tpad
            y0: float = y * cell_h + tpad
            label = tile_label(x, y)
            if ((x in harv_x or y in harv_y) and label[:1] == "T") or label in harv_label:
                label = "X"
            out.putf(
                '<rect x="%g" y="%g" width="%g" height="%g" stroke="black" fill="%s" stroke-width="1" rx="5" ry="5"/>',
                x0,
                y0,
                w,
                h,
                TILE_COLORS[label[:1]],
            )
            x0 = x0 + w * 0.5
            y0 = y0 + h * 0.5
            if label == "X":
                sl = w / 4
                sw = w / 6
                out.putf(
                    '<path d="M %g %g L %g %g" stroke="red" fill="transparent" stroke-width="%g"/>',
                    x0 - sl,
                    y0 - sl,
                    x0 + sl,
                    y0 + sl,
                    sw,
                )
                out.putf(
                    '<path d="M %g %g L %g %g" stroke="red" fill="transparent" stroke-width="%g"/>',
                    x0 - sl,
                    y0 + sl,
                    x0 + sl,
                    y0 - sl,
                    sw,
                )
            elif label != "":
                opacity = ""
                if untrans_x.get(x) is HIDE or untrans_y.get(y) is HIDE:
                    opacity = ' fill-opacity="20%"'
                if " " in label:
                    label, line2 = label.split(" ", 1)
                    dy = h * 0.2
                    out.putf(
                        '<text x="%d" y="%d" text-anchor="middle" dominant-baseline="middle"%s>%s</text>',
                        x0,
                        y0 - dy,
                        opacity,
                        label,
                    )
                    out.putf(
                        '<text x="%d" y="%d" text-anchor="middle" dominant-baseline="middle"%s>%s</text>',
                        x0,
                        y0 + dy,
                        opacity,
                        line2,
                    )
                else:
                    out.putf(
                        '<text x="%d" y="%d" text-anchor="middle" dominant-baseline="middle"%s>%s</text>',
                        x0,
                        y0,
                        opacity,
                        label,
                    )
    if style:
        noc_color = NOC_COLORS[noc_id]
        if noc_id == 0:
            thick_arrow(out, tpad, -1, "->", 4 + cell_w * noc_w, -1, noc_color, 1)
            thick_arrow(out, -1, tpad, "->", -1, 4 + cell_h * noc_h, noc_color, 1)
            for x in range(noc_w):
                tx = untrans_x.get(x, x)
                if tx is not HIDE:
                    out.putf(
                        '<text x="%d" y="%d" text-anchor="middle" dominant-baseline="auto" fill="%s">x = %u</text>',
                        (x + 0.5) * cell_w,
                        -8,
                        noc_color,
                        tx,
                    )
            for y in range(noc_h):
                ty = untrans_y.get(y, y)
                if ty is not HIDE:
                    out.putf(
                        '<text x="%d" y="%d" text-anchor="end" dominant-baseline="middle" fill="%s">y = %u</text>',
                        -8,
                        (y + 0.5) * cell_h,
                        noc_color,
                        ty,
                    )
        else:
            thick_arrow(out, -1, cell_h * noc_h + 4, "<-", cell_w * noc_w - tpad, cell_h * noc_h + 4, noc_color, 1)
            thick_arrow(out, cell_w * noc_w + 4, -1, "<-", cell_w * noc_w + 4, cell_h * noc_h - tpad, noc_color, 1)
            for x in range(noc_w):
                tx = untrans_x.get(x, noc_w - 1 - x)
                if tx is not HIDE:
                    out.putf(
                        '<text x="%d" y="%d" text-anchor="middle" dominant-baseline="hanging" fill="%s">x = %u</text>',
                        (x + 0.5) * cell_w,
                        cell_h * noc_h + 8,
                        noc_color,
                        tx,
                    )
            for y in range(noc_h):
                ty = untrans_y.get(y, noc_h - 1 - y)
                if ty is not HIDE:
                    out.putf(
                        '<text x="%d" y="%d" text-anchor="start" dominant-baseline="middle" fill="%s">y = %u</text>',
                        cell_w * noc_w + 8,
                        (y + 0.5) * cell_h,
                        noc_color,
                        ty,
                    )
    out.put("</g>\n")
    out.put("</svg>\n")
    return str(out)


def diagrams() -> dict[str, str]:
    d = {}
    for arch, prefix in (("wh", "NoC_"), ("bh", "NoC_BH_")):
        d[prefix + "Layout.svg"] = noc_coords(arch=arch)
        for noc_id in (0, 1):
            p = "%s%d" % (prefix, noc_id)
            d[p + ".svg"] = noc(noc_id, arch)
            d[p + "_Unicast.svg"] = noc(noc_id, arch, plot_unicast=True)
            for b in (0, 1):
                d[p + "_Broadcast%d.svg" % b] = noc(noc_id, arch, plot_broadcast=b)
            d[p + "_Coords.svg"] = noc_coords(noc_id, "noc", arch)
            if arch == "wh":
                d[p + "_TranslationCoords.svg"] = noc_coords(noc_id, "translation", arch)
            else:
                for name, style in (
                    ("Y01", "bh_y01"),
                    ("Y211", "bh_y211"),
                    ("Y1223", "bh_y1223"),
                    ("Y24", "bh_y24"),
                    ("Y25", "bh_y25"),
                    ("X8", "bh_x8"),
                ):
                    d[p + "_%sCoords.svg" % name] = noc_coords(noc_id, style, arch)
    return d
