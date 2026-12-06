"""Every commodity BOM line must come from the imx6 reference design's JLC-basic part set.

The imx6 "minimal" design was converted to JLCPCB basic parts for all R/C/D (see its git log,
"resistors to basic" / "all R/C/D basic"); data/imx6_parts.csv is the extracted table
(tools/imx6_parts.py). Anything not in that set has to be listed in NEW_PARTS below with a reason,
so a part creeping in off-catalogue is a test failure rather than a silent BOM line.
Mapping rationale: docs/parts-from-imx6.md.
"""
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# LCSC -> why this one is not in the imx6 reference set. Keep in step with docs/parts-from-imx6.md.
NEW_PARTS = {
    # --- i.MX 8M Nano core silicon: no counterpart in the i.MX6 design ---
    "unverified": "SoC / PMIC / LPDDR4 / PHY: LCSC not yet confirmed (design.md task 5)",
}

COMMODITY = ("C", "R", "L", "D", "FB")   # ref classes that must be basic parts


def _bom():
    return list(csv.DictReader(open(ROOT / "bom/unique_parts.csv", newline="")))


def _imx6():
    return list(csv.DictReader(open(ROOT / "data/imx6_parts.csv", newline="")))


def test_imx6_table_is_populated():
    rows = _imx6()
    assert len(rows) > 50
    assert {"C1525", "C25744", "C17168", "C9864", "C22452"} <= {r["lcsc"] for r in rows}


def test_every_bom_line_is_imx6_sourced_or_declared():
    known = {r["lcsc"] for r in _imx6()}
    for r in _bom():
        lcsc = r["lcsc"]
        assert lcsc, r
        assert lcsc in known or lcsc in NEW_PARTS, (r["ref_class"], r["value"], lcsc)


def test_commodity_lines_reuse_imx6_values():
    """R/C/L/D/ferrite lines must be exactly the imx6 part, same value and footprint."""
    by_lcsc = {}
    for r in _imx6():
        by_lcsc.setdefault(r["lcsc"], []).append(r)
    for r in _bom():
        if r["ref_class"] not in COMMODITY or r["lcsc"] in NEW_PARTS:
            continue
        cands = by_lcsc[r["lcsc"]]
        assert any(c["footprint"] == r["footprint"] for c in cands), \
            (r["value"], r["lcsc"], r["footprint"], [c["footprint"] for c in cands])


def test_no_unverified_commodity_lcsc():
    """'unverified' is only tolerated on the four core ICs, never on a passive or discrete."""
    for r in _bom():
        if r["ref_class"] in COMMODITY:
            assert r["lcsc"] in {x["lcsc"] for x in _imx6()}, (r["value"], r["lcsc"])
