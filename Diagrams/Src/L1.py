# SPDX-FileCopyrightText: © 2025 Tenstorrent AI ULC
#
# SPDX-License-Identifier: Apache-2.0

import math
from collections.abc import Sequence

from drawing import *

# A client's name, or a mux's inputs.
Clients = str | Sequence["Clients"]

ETH_CLIENT_ID = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 15]
ETH_CLIENTS = [
    "NoC 1 (write or atomic)",
    "NoC 1 (write or atomic)",
    "NoC 1 (read)",
    "NoC 1 (read)",
    "NoC 0 (write or atomic)",
    "NoC 0 (write or atomic)",
    "NoC 0 (read)",
    "NoC 0 (read)",
    "ECC Scrubber (atomic)",
    "RISCV E (read or write)",
    "Ethernet TX (read)",
    "Ethernet TX (read)",
    "Ethernet RX (write)",
    "Ethernet RX (write)",
    "Debug Daisychain (read or write)",
]

# A list is a mux of its entries.
TENSIX_CLIENT_ID = [1, 0, 9, 10, 11, 2, 8, 3, 4, 5, 6, 7, 12, 13, 14, 15]
TENSIX_CLIENTS = [
    [
        "ECC Scrubber (atomic)",
        "Packer 1 (write or accumulate)",
        "Unpacker 1 (read)",
    ],
    "Unpacker 0 (read)",
    [
        "Unpacker 0 (read)",
        "Unpacker 1 (read)",
    ],
    [
        "Unpacker 0 (read)",
        "Unpacker 1 (read)",
    ],
    [
        "Unpacker 0 (read)",
        "Unpacker 1 (read)",
    ],
    [
        [
            [
                "Unpacker 0 (read, for BFP exponents)",
                "Unpacker 1 (read, for BFP exponents)",
            ],
            "Packer 0 (read, for L1-to-L1 pack operations)",
            "Packer 2 (write or accumulate)",
            "ThCon (read or write or atomic)",
            "Mover (read)",
        ],
        "RISCV B (read or write)",
        "RISCV NC (read or write)",
        "RISCV T0 (read or write)",
    ],
    "Packer 0 (write or accumulate)",
    [
        "RISCV T1 (read or write)",
        "RISCV T2 (read or write)",
        [
            "Mover (write)",
            "TDMA-RISC (write)",
            "Packer 3 (write or accumulate)",
        ],
    ],
    "NoC 0 (write or atomic)",
    "NoC 0 (write or atomic)",
    "NoC 0 (read)",
    "NoC 0 (read)",
    "NoC 1 (write or atomic)",
    "NoC 1 (write or atomic)",
    "NoC 1 (read)",
    [
        "NoC 1 (read)",
        "Debug Timestamper (write)",
        "Debug Daisychain (read or write)",
    ],
]


def wire_text_right(out: Svg, x: float, y: float, text: str) -> None:
    multi_line(out, [x, y, ">", x + 24], head=False)
    out.putf('<text x="%d" y="%d" text-anchor="start" dominant-baseline="middle">%s</text>', x + 28, y + 1, text)


def l1(eth: bool) -> str:
    out = Svg()
    svg_start(out, 655, 600 if eth else 960)

    y_pad_mux = 15
    client_id = ETH_CLIENT_ID if eth else TENSIX_CLIENT_ID
    client_list = ETH_CLIENTS if eth else TENSIX_CLIENTS

    def render_clients(x: float, y: float, clients: Clients) -> tuple[float, float]:
        """Returns the next free y and the y of the wire leaving this client or mux."""
        if isinstance(clients, str):
            wire_text_right(out, x, y, clients)
            return y + 24, y
        x0 = x
        x1 = x0 + 10
        x = x1 + 10
        ymin: float = 10000
        ymax: float = 0
        for client in clients:
            y, cwire = render_clients(x, y, client)
            ymin = min(ymin, cwire)
            ymax = max(ymax, cwire)
        m = mux(out, dict(x=x1, right=x, y=ymin - y_pad_mux, bottom=ymax + y_pad_mux), "<")
        line_text_above(out, (x0, m.y_middle), (m.x, m.y_middle))
        return max(y, m.bottom + 12), m.y_middle

    ports = []
    y = 15.5 + 3
    client_x = 350 if eth else 290
    for i, client in enumerate(client_list, 1):
        if eth:
            y = y + 15
        elif 10 <= i <= 15:
            y = y + 11
        elif i == 4 or i == 5:
            y = y + 8
        y, wire = render_clients(client_x, y, client)
        ports.append(
            rect_text(
                out, dict(right=client_x, y_middle=wire, w=80, h=30, color=XU_COLOR), "Port #%d" % client_id[i - 1]
            )
        )

    banks = []
    y = ports[0].y
    bank_y_spacing = 6
    bank_h_ideal = (ports[-1].bottom - y - bank_y_spacing * 15) / 16
    bank_h = math.floor(bank_h_ideal)
    error_term = 0
    for i in range(16):
        this_h = bank_h
        error_term = error_term + (bank_h_ideal - this_h)
        if error_term > 0.5:
            this_h = this_h + 1
            error_term = error_term - 1
        label = ["Bank #%d; 16 KiB" % i] if eth else ["Bank #%d" % i, "91½ KiB"]
        banks.append(rect_text(out, dict(x=3.5, y=y, w=140 if eth else 80, h=this_h, color=DATA_COLOR), label))
        y = banks[-1].bottom + bank_y_spacing

    port_mux = mux(
        out,
        dict(right=ports[0].x - 50, w=10, y=ports[0].y_middle - y_pad_mux, bottom=ports[-1].y_middle + y_pad_mux),
        "<",
    )
    bank_mux = mux(out, dict(right=port_mux.x - 5, w=10, y=port_mux.y, h=port_mux.h), ">")
    for port in ports:
        line_text_above(out, (port_mux.right, port.y_middle), (port.x, port.y_middle), "128b")
    for bank in banks:
        line_text_above(out, (bank.right, bank.y_middle), (bank_mux.x, bank.y_middle), "128b")
        line_text_above(out, (bank_mux.right, bank.y_middle), (port_mux.x, bank.y_middle))

    out.put("</svg>\n")
    return str(out)


def diagrams() -> dict[str, str]:
    return {"L1.svg": l1(False), "L1_Eth.svg": l1(True)}
