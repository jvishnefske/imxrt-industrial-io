"""Unique-BOM-line counting from a .kicad_sch (or kicad-cli BOM CSV)."""
import csv
from collections import Counter
from pathlib import Path
from . import sexp


def schematic_lines(path):
    """Yield (value, footprint, lcsc, ref) for each BOM-relevant symbol instance (units de-duplicated)."""
    tree = sexp.parse(Path(path).read_text())
    seen = set()
    for sym in sexp.find(tree, "symbol"):
        if sexp.find1(sym, "lib_id") is None:
            continue
        props = {p[1]: p[2] for p in sexp.find(sym, "property")}
        inbom = sexp.find1(sym, "in_bom")
        exbom = sexp.find1(sym, "exclude_from_bom")   # newer/alternative spelling of in_bom
        if (inbom and inbom[1] == "no") or (exbom and exbom[1] == "yes"):
            continue
        ref = props.get("Reference", "")
        if ref.startswith("#") or ref in seen:
            continue
        seen.add(ref)
        yield props.get("Value", ""), props.get("Footprint", ""), props.get("LCSC", ""), ref


def csv_lines(path):
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            yield r.get("Value", ""), r.get("Footprint", ""), r.get("LCSC", ""), r.get("Refs", r.get("Reference", ""))


def unique_counts(lines):
    return Counter((v, f, l) for v, f, l, _ in lines)


def read_budget(path):
    for line in Path(path).read_text().splitlines():
        line = line.split("#")[0].strip()
        if line:
            return int(line)
    raise ValueError(f"no budget in {path}")
