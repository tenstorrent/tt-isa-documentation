# SPDX-FileCopyrightText: © 2025 Tenstorrent AI ULC
#
# SPDX-License-Identifier: Apache-2.0

"""What a MOP emits for one small configuration of each template, a row of instructions per iteration."""

from collections.abc import Sequence

from drawing import *


def mop_rows(
    rows: Sequence[tuple[str, Sequence[tuple[str, str]]]], label_w: float, header: tuple[int, int, str] | None = None
) -> str:
    """rows are (label, [(instruction, color), ...]), emitted left to right, then top to bottom. header is
    (first box, last box, text) for a bracket over those boxes of the first row (counted from 1)."""
    out = Svg()
    box_w, box_h, x_spacing, y_spacing = 96, 36, 6, 8
    top = 35.5 if header else 5.5
    max_boxes = max(len(row) for _, row in rows)
    svg_start(
        out, label_w + 10 + max_boxes * (box_w + x_spacing), top + len(rows) * (box_h + y_spacing) - y_spacing + 5.5
    )

    y = top
    for label, row in rows:
        out.putf(
            '<text x="%d" y="%d" text-anchor="end" dominant-baseline="middle">%s</text>',
            label_w,
            y + box_h * 0.5,
            label,
        )
        x = label_w + 10.5
        for name, color in row:
            rect_text(
                out, dict(x=x, y=y, w=box_w, h=box_h, color=color), ['<tspan font-family="monospace">%s</tspan>' % name]
            )
            x = x + box_w + x_spacing
        y = y + box_h + y_spacing

    if header:
        first, last, text = header
        x0 = label_w + 10.5 + (first - 1) * (box_w + x_spacing)
        x1 = label_w + 10.5 + last * (box_w + x_spacing) - x_spacing
        hy = top - 10
        line_text_above(out, (x0, hy), (x1, hy), text)
        line_text_above(out, (x0, hy), (x0, top - 3))
        line_text_above(out, (x1, hy), (x1, top - 3))

    out.put("</svg>\n")
    return str(out)


def template0() -> str:
    """Count1 3, HasB and HasA123 set, mask bit 2 set."""
    full = [
        ("InsnA0", INSN_COLOR),
        ("InsnA1", INSN_COLOR),
        ("InsnA2", INSN_COLOR),
        ("InsnA3", INSN_COLOR),
        ("InsnB", FE_COLOR),
    ]
    skip = [("SkipA0", DATA_COLOR), ("SkipB", DATA_COLOR)]
    rows = [
        ("Iteration %d, mask bit %s" % (i, "set" if i == 2 else "clear"), skip if i == 2 else full) for i in range(4)
    ]
    return mop_rows(rows, 220)


def template1() -> str:
    """OuterCount 2, InnerCount 3, LoopOp1 a NOP."""
    rows = [
        (
            "Outer iteration %d" % j,
            [
                ("StartOp", FE_COLOR),
                ("LoopOp", INSN_COLOR),
                ("LoopOp", INSN_COLOR),
                ("Loop1Last" if j == 0 else "Loop0Last", DATA_COLOR),
                ("EndOp0", FE_COLOR),
                ("EndOp1", FE_COLOR),
            ],
        )
        for j in range(2)
    ]
    return mop_rows(rows, 150, (2, 4, "Inner loop, 3 iterations"))


def diagrams() -> dict[str, str]:
    return {"MOP_Template0.svg": template0(), "MOP_Template1.svg": template1()}
