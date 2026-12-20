"""bom_unique honours exclude_from_bom / in_bom no."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import bom_unique
from gen import bom

SYM = (
    '(symbol (lib_id "x:A") {flags} (property "Reference" "{ref}") (property "Value" "{val}") '
    '(property "Footprint" "fp") (property "LCSC" "C1"))'
)


def _sch(tmp_path, *items):
    p = tmp_path / "t.kicad_sch"
    p.write_text("(kicad_sch " + " ".join(SYM.format(**i) for i in items) + ")")
    return p


def test_excluded_not_counted(tmp_path):
    p = _sch(
        tmp_path,
        dict(flags="(in_bom yes)", ref="R1", val="10k"),
        dict(flags="(in_bom no)", ref="H1", val="MH"),
        dict(flags="(exclude_from_bom yes)", ref="H2", val="MH2"),
        dict(flags="(exclude_from_bom no)", ref="R2", val="1k"),
    )
    refs = [r for *_, r in bom.schematic_lines(p)]
    assert refs == ["R1", "R2"]
    budget = tmp_path / "b.txt"
    budget.write_text("2\n")
    assert bom_unique.main([str(p), "--budget", str(budget)]) == 0
    budget.write_text("1\n")
    assert bom_unique.main([str(p), "--budget", str(budget)]) == 1
