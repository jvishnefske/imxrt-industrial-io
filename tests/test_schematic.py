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


def test_structural_invariants():
    """No duplicate refdes, no two-terminal part shorted across one net, no single-pin net.

    The design mixes explicit refdes ("D6", "Q1", "U7") with the auto-numbered cap()/res() helpers, so a
    collision is easy to introduce and silently merges two parts in the netlist. A single-pin net means a
    signal was named on one end only -- the generator connects by label, so a typo splits a net silently.
    """
    import collections
    m = _load()
    dup = {r: n for r, n in collections.Counter(p.ref for p in m.parts).items() if n > 1}
    assert not dup, dup
    shorted = [(p.ref, p.value) for p in m.parts
               if len(p.nets) == 2 and len(set(p.nets.values())) == 1]
    assert not shorted, shorted
    fan = collections.Counter()
    for p in m.parts:
        for net in p.nets.values():
            if net not in ("NC", None):
                fan[net] += 1
    assert not [n for n, c in fan.items() if c < 2], sorted(n for n, c in fan.items() if c < 2)


def test_every_part_has_a_footprint_and_an_lcsc():
    m = _load()
    for p in m.parts:
        if not p.in_bom:
            continue
        assert p.footprint, p.ref
        assert p.lcsc, p.ref
