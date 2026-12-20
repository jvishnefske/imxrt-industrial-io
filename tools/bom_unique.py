#!/usr/bin/env python3
"""Fail if unique (value, footprint, LCSC) BOM lines exceed bom/budget.txt.

usage: bom_unique.py [--budget bom/budget.txt] FILE.kicad_sch|FILE.csv [...]
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gen import bom  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--budget", default=str(Path(__file__).resolve().parents[1] / "bom/budget.txt"))
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args(argv)
    lines = []
    for f in a.files:
        lines += list(bom.schematic_lines(f) if f.endswith(".kicad_sch") else bom.csv_lines(f))
    counts = bom.unique_counts(lines)
    budget = bom.read_budget(a.budget)
    if a.verbose:
        for (v, fp, lcsc), n in sorted(counts.items()):
            print(f"{n:4d}  {v} | {fp} | {lcsc}")
    print(f"unique BOM lines: {len(counts)} (budget {budget})")
    if len(counts) > budget:
        print("FAIL: over budget", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
