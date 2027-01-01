#!/usr/bin/env python3
"""Measure the F.Cu area budget of kicad/imx8nano.kicad_pcb (and prove B.Cu carries no part).

docs/field-io.md "What fits in 100 x 100" publishes this table, and
tests/test_pcb.py::test_the_published_area_budget_is_the_measured_one checks the two agree, so the
port allocation is argued from a measurement rather than from an estimate.

Every figure is a courtyard bbox inflated by the placer's own margin (gen.board.Grid.MARGIN), which
is the area a part really costs the placer -- not its body size.

usage: area_budget.py [--json] [kicad/imx8nano.kicad_pcb]
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from gen import board, sexp  # noqa: E402
from safe_paths import checked_path  # noqa: E402

# refdes -> the row it is reported on. Everything unlisted is "everything else".
# No Ethernet magjack row: J1 is gone and its MDI pairs end on DNP pads, which are 1.5 mm of copper
# each and belong in "everything else" like any other small part. J5 (debug) and J4 (console) went
# the same way, so the remaining-connectors row is the microSD and USB-C.
CONNECTORS = {
    "J7": "the 12-port field block",
    "J6": "DIN 41612 backplane header",
    "J3": "microSD",
    "J2": "USB-C",
}
GROUPS = [
    ("the 12-port field block", ("J7",)),
    ("DIN 41612 backplane header", ("J6",)),
    ("microSD + USB-C", ("J3", "J2")),
]


def measure(pcb=ROOT / "kicad/imx8nano.kicad_pcb"):
    tree = sexp.parse(Path(pcb).read_text())
    margin = board.Grid.MARGIN
    per_ref, sides = {}, {}
    for f in sexp.find(tree, "footprint"):
        ref = next((p[2] for p in sexp.find(f, "property") if p[1] == "Reference"), None)
        if ref is None:
            continue
        layer = sexp.find1(f, "layer")[1]
        rot = float((sexp.find1(f, "at") + [0, 0, 0])[3]) if len(sexp.find1(f, "at")) > 3 else 0.0
        x0, y0, x1, y1 = board.rot_bbox(board.bbox(f), rot)
        per_ref[ref] = (x1 - x0 + 2 * margin) * (y1 - y0 + 2 * margin)
        sides[ref] = "B.Cu" if layer.startswith("B") else "F.Cu"
    hole_keepout = (2 * board.Grid.HOLE_KEEPOUT) ** 2
    front = {r: a for r, a in per_ref.items() if sides[r] == "F.Cu" and not r.startswith("H")}
    rows, claimed = [], set()
    for name, refs in GROUPS:
        here = [r for r in refs if r in front]
        rows.append((name, len(here), sum(front[r] for r in here)))
        claimed.update(here)
    nholes = sum(1 for r in per_ref if r.startswith("H"))
    rows.append(
        (
            f"{nholes} x M3 keep-out ({2 * board.Grid.HOLE_KEEPOUT:.0f} mm square)",
            nholes,
            nholes * hole_keepout,
        )
    )
    conn = sum(a for _n, _c, a in rows)
    rest = {r: a for r, a in front.items() if r not in claimed}
    outline = board.BOARD_X * board.BOARD_Y
    return dict(
        outline=outline,
        margin=margin,
        rows=rows,
        connectors=conn,
        rest_parts=len(rest),
        rest_area=sum(rest.values()),
        total=conn + sum(rest.values()),
        n_front=len(front) + nholes,
        n_back=sum(1 for r in per_ref if sides[r] == "B.Cu"),
        back_area=sum(a for r, a in per_ref.items() if sides[r] == "B.Cu"),
        footprints=len(per_ref),
    )


def table(m):
    o = m["outline"]
    out = ["| item | parts | mm2 | % of board |", "|---|---|---|---|"]
    for name, n, a in m["rows"]:
        out.append(f"| {name} | {n} | {a:,.0f} | {a / o * 100:.1f} |")
    out.append(
        f"| **connectors and mounting** | | **{m['connectors']:,.0f}** | "
        f"**{m['connectors'] / o * 100:.1f}** |"
    )
    out.append(
        f"| everything else | {m['rest_parts']} | {m['rest_area']:,.0f} | {m['rest_area'] / o * 100:.1f} |"
    )
    out.append(f"| **total** | {m['n_front']} | **{m['total']:,.0f}** | **{m['total'] / o * 100:.1f}** |")
    return "\n".join(out).replace(",", " ")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("pcb", nargs="?", default=str(ROOT / "kicad/imx8nano.kicad_pcb"))
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    m = measure(checked_path(a.pcb))
    print(json.dumps({k: v for k, v in m.items() if k != "rows"}, indent=2) if a.json else table(m))
    if not a.json:
        print(
            f"\nF.Cu {m['n_front']} parts, B.Cu {m['n_back']} parts "
            f"({m['back_area'] / m['outline'] * 100:.1f} % of the outline), "
            f"{m['footprints']} footprints total"
        )
