"""Schematic generator invariants: BOM-only parts, LCSC on every refdes, lines within budget."""
import csv
import importlib.util
from pathlib import Path
from gen import bom

ROOT = Path(__file__).resolve().parents[1]


def _load():
    spec = importlib.util.spec_from_file_location("imx8nano_design", ROOT / "design/imx8nano.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_bom_closed_and_lcsc(tmp_path):
    m = _load()
    sch = m.write(tmp_path)
    allowed = {(r["value"], r["footprint"], r["lcsc"]) for r in csv.DictReader(open(ROOT / "bom/unique_parts.csv"))}
    lines = list(bom.schematic_lines(sch))
    assert lines
    for v, fp, l, ref in lines:
        assert l, ref
        assert (v, fp, l) in allowed, (ref, v, fp, l)
    assert len(bom.unique_counts(lines)) <= bom.read_budget(ROOT / "bom" / "budget.txt")
