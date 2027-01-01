#!/usr/bin/env python3
"""Extract the (value, footprint, LCSC) parts table of the imx6 reference design into data/imx6_parts.csv.

The imx6 "minimal" design (OpenRex-derived i.MX6Q industrial SBC) was converted to JLCPCB *basic*
parts for every R/C/D; this repo re-sources its commodity lines from that same set so both boards
share stock. The reference tree lives outside this repo, so the extracted table is checked in and
tests/test_parts_from_imx6.py gates against it; re-run this only when the reference design changes.

usage: python3 tools/imx6_parts.py /path/to/imx6-industrial-sbc/minimal [-o data/imx6_parts.csv]
"""

import argparse
import csv
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gen import sexp  # noqa: E402
from safe_paths import checked_path  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def scan(src):
    rows = Counter()
    for f in sorted(Path(src).glob("*.kicad_sch")):
        tree = sexp.parse(f.read_text(encoding="utf8", errors="replace"))
        for s in sexp.find(tree, "symbol"):  # top-level instances only
            p = {x[1]: x[2] for x in sexp.find(s, "property")}
            ref, lcsc = p.get("Reference", ""), p.get("LCSC", "")
            if lcsc and ref and not ref.startswith("#"):
                rows[
                    (
                        "".join(c for c in ref if not c.isdigit()),
                        p.get("Value", ""),
                        p.get("Footprint", ""),
                        lcsc,
                    )
                ] += 1
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("src", help="imx6 minimal design directory (holds *.kicad_sch)")
    ap.add_argument("-o", default=str(ROOT / "data/imx6_parts.csv"))
    a = ap.parse_args(argv)
    a.src, a.o = checked_path(a.src), checked_path(a.o)
    rows = scan(a.src)
    if not rows:
        raise SystemExit(f"no LCSC-bearing symbols found under {a.src}")
    with open(a.o, "w", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["ref_class", "value", "footprint", "lcsc", "qty"])
        for (rc, v, fp, lcsc), n in sorted(rows.items()):
            w.writerow([rc, v, fp, lcsc, n])
    print(f"{a.o}: {len(rows)} lines, {sum(rows.values())} placements")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
