#!/usr/bin/env python3
"""Where could SWO / TDI and the PHY_INT_B / PHY_RST_B lines live on the RT1062?  (docs/swo-pins.md)

    python3 tools/debug_pins.py

Reads the design's pin map (design/rt1062_core.py), the ball map and the SDK IOMUXC table
(data/rt1062_pinmux.csv, from tools/rt1062_pinmux.py) and lists, for each debug function, every pad
that can carry it, what the board uses that pad for today, and which spare pads could take over a
displaced signal.
"""

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "design"))
import rt1062_core as core  # noqa: E402
from gen import balls as B  # noqa: E402

DEBUG_FUNCTIONS = ("JTAG_TDO", "JTAG_TDI", "ARM_TRACE_SWO")


def load():
    balls = {r["name"]: r for r in B.load_balls()}
    with open(ROOT / "data/rt1062_pinmux.csv", newline="") as f:
        mux = list(csv.DictReader(f))
    return balls, mux


def use(pad):
    """What the board does with a pad: the net, or BT_CFGn strap, reserved, or spare."""
    if pad in core.PINMAP:
        return core.PINMAP[pad][0]
    if pad in core.BT_CFG_PADS:
        return f"BT_CFG{core.BT_CFG_PADS.index(pad)} strap (10k to GND)"
    if pad in core.RESERVED:
        return "reserved: " + core.RESERVED[pad]
    return "spare"


def providers(function, balls=None, mux=None):
    """[(pad, ball, alt, board use)] for every pad with `function` as an ALT."""
    if balls is None:
        balls, mux = load()
    return [
        (r["pad"], balls[r["pad"]]["ball"], int(r["alt"]), use(r["pad"]))
        for r in mux
        if r["function"] == function
    ]


def spare_gpio(balls=None, mux=None):
    """Spare pads that can be a plain GPIO (ALT5): [(pad, ball, 'GPIOn_IOnn')]."""
    if balls is None:
        balls, mux = load()
    out = []
    for r in mux:
        if (
            r["alt"] == "5"
            and r["function"].startswith("GPIO")
            and r["pad"] in balls
            and use(r["pad"]) == "spare"
        ):
            out.append((r["pad"], balls[r["pad"]]["ball"], r["function"]))
    return sorted(out)


def main():
    balls, mux = load()
    print("| function | pad | ball | ALT | board use today |")
    print("|---|---|---|---|---|")
    for fn in DEBUG_FUNCTIONS:
        for pad, ball, alt, u in providers(fn, balls, mux):
            print(f"| {fn} | `{pad}` | {ball} | {alt} | {u} |")
    print("\nSpare pads that can be plain GPIO (candidates for PHY_INT_B / PHY_RST_B):")
    for pad, ball, fn in spare_gpio(balls, mux):
        print(f"  {pad:14} {ball:4} ALT5 {fn}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
