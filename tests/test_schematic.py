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
    allowed = {
        (r["value"], r["footprint"], r["lcsc"]) for r in csv.DictReader(open(ROOT / "bom/unique_parts.csv"))
    }
    lines = list(bom.schematic_lines(sch))
    assert lines
    for v, fp, lcsc, ref in lines:
        assert lcsc, ref
        assert (v, fp, lcsc) in allowed, (ref, v, fp, lcsc)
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
    shorted = [(p.ref, p.value) for p in m.parts if len(p.nets) == 2 and len(set(p.nets.values())) == 1]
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


def test_no_two_parts_share_a_position():
    """Two parts at the same coordinate put two different nets' labels on the same point, and KiCad
    merges those nets. It is not cosmetic: the first time the field channel counts outgrew the
    hand-placed section origins it silently shorted GND to a 4-20 mA shunt tap, and the only
    symptom was a net missing from the exported netlist."""
    import collections

    at = collections.defaultdict(list)
    for p in _load().parts:
        at[tuple(p.pos)].append(p.ref)
    dup = {k: v for k, v in at.items() if len(v) > 1}
    assert not dup, dup


def test_no_two_labels_land_on_the_same_point(tmp_path):
    """The real invariant behind test_no_two_parts_share_a_position, checked on the emitted
    schematic: one net per label point. A big multi-unit symbol can reach across a whole band, so
    distinct part positions are necessary but not sufficient."""
    import collections
    from gen import sexp

    tree = sexp.parse(_load().write(tmp_path).read_text())
    by = collections.defaultdict(set)
    for lbl in sexp.find(tree, "label"):
        a = sexp.find1(lbl, "at")
        by[(round(float(a[1]), 3), round(float(a[2]), 3))].add(lbl[1])
    clash = {k: sorted(v) for k, v in by.items() if len(v) > 1}
    assert not clash, clash
