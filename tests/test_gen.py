import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from gen import balls as B, symbol, footprint, sexp, bom, kicli
from gen.schematic import Design, Part, emit_schematic

IGN = {"pin_not_connected", "power_pin_not_driven", "lib_symbol_issues", "footprint_link_issues",
       "ground_pin_not_ground"}
ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def rows():
    return B.load_balls()


def test_ball_data(rows):
    names = {r["ball"]: r["name"] for r in rows}
    assert len(rows) == 420  # per datasheet Tables 75/76; see docs/pin-data.md for the 486 discrepancy
    assert names["A1"] == "VSS" and names["A2"] == "DRAM_DQS0_P"
    assert names["C27"] == "BOOT_MODE2" and names["F27"] == "JTAG_TMS" and names["B5"] == "DRAM_DQ01"
    assert sum(1 for r in rows if r["name"] == "VSS") == 103
    assert {r["ball"] for r in rows if r["name"] == "VDD_ARM"} >= {"R13", "W16"}


def test_ball_xy():
    assert B.ball_xy("A1") == (-6.5, -6.5)
    assert B.ball_xy("AG27") == (6.5, 6.5)
    with pytest.raises(ValueError):
        B.split_ball("S5")


def test_symbol_multiunit(rows):
    text = symbol.emit_symbol_lib(rows)
    tree = sexp.parse(text)
    sym = sexp.find(tree, "symbol")[0]
    units = [s for s in sexp.find(sym, "symbol")]
    assert len(units) > 10
    pins = list(sexp.walk(sym, "pin"))
    assert len(pins) == len(rows)
    nums = [sexp.find1(p, "number")[1] for p in pins]
    assert len(set(nums)) == 420
    types = {p[1] for p in pins}
    assert {"power_in", "bidirectional"} <= types


def test_symbol_pins_on_grid(rows):
    s = symbol.build_symbol(rows)
    for u in s.units.values():
        for p in u.pins:
            assert abs(p.y / 1.27 - round(p.y / 1.27)) < 1e-6


def test_footprint(rows):
    names = [r["ball"] for r in rows]
    tree = sexp.parse(footprint.emit_bga(names))
    pads = sexp.find(tree, "pad")
    assert len(pads) == 420
    a1 = next(p for p in pads if p[1] == "A1")
    at = sexp.find1(a1, "at")
    assert (float(at[1]), float(at[2])) == (-6.5, -6.5)
    size = sexp.find1(a1, "size")
    assert float(size[1]) == pytest.approx(0.30)  # 0.25 opening + SMD copper
    assert float(sexp.find1(a1, "solder_mask_margin")[1]) == pytest.approx(-0.025)


def test_footprint_plain_pad():
    tree = sexp.parse(footprint.emit_bga(["A1"], solder_mask_defined=False))
    pad = sexp.find(tree, "pad")[0]
    assert float(sexp.find1(pad, "size")[1]) == 0.25


def _design(tmp_path, rows):
    sym = symbol.build_symbol(rows)
    soc = Part("U1", sym.name, nets={"A1": "GND", "B27": "XTALI"},
               unit_pos={i + 1: (60 + 70 * (i % 4), 80 + 150 * (i // 4)) for i in range(len(sym.units))})
    parts = [soc,
             Part("R1", "R", "10k", "R_0402", "C25744", nets={"1": "XTALI", "2": "GND"}),
             Part("R2", "R", "10k", "R_0402", "C25744", nets={"1": "XTALI", "2": "GND"}, pos=(70, 50)),
             Part("C1", "C", "100nF", "C_0402", "C1525", nets={"1": "GND", "2": "GND"}, pos=(90, 50))]
    p = tmp_path / "t.kicad_sch"
    p.write_text(emit_schematic(Design("t", parts, {sym.name: sym})))
    return p


def test_schematic_and_bom(tmp_path, rows):
    p = _design(tmp_path, rows)
    tree = sexp.parse(p.read_text())
    assert tree[0] == "kicad_sch"
    assert len(sexp.find(tree, "label")) >= 4
    lines = list(bom.schematic_lines(p))
    assert len(lines) == 4  # multi-unit U1 counted once
    counts = bom.unique_counts(lines)
    assert len(counts) == 3
    assert counts[("10k", "R_0402", "C25744")] == 2


def test_bom_budget_cli(tmp_path, rows):
    p = _design(tmp_path, rows)
    script = ROOT / "tools" / "bom_unique.py"
    ok = tmp_path / "ok.txt"; ok.write_text("# c\n3\n")
    bad = tmp_path / "bad.txt"; bad.write_text("2\n")
    run = lambda b: subprocess.run([sys.executable, str(script), "--budget", str(b), str(p)],
                                   capture_output=True, text=True)
    assert run(ok).returncode == 0
    assert run(bad).returncode == 1


def test_budget_file_valid():
    assert bom.read_budget(ROOT / "bom" / "budget.txt") > 0


def test_pinparse_roundtrip_if_available(tmp_path):
    # Regenerating from the datasheet text is optional (PDF is not stored in the repo).
    txt = ROOT / "data" / "IMX8MNCEC.txt"
    if not txt.exists():
        pytest.skip("datasheet text not present")
    from gen import pinparse
    assert len(pinparse.build(txt.read_text())) == 420


@pytest.mark.skipif(not kicli.have_kicad_cli(), reason="kicad-cli not available")
def test_erc_clean_on_generated(tmp_path, rows):
    p = _design(tmp_path, rows)
    n, rep = kicli.run_erc(p, tmp_path / "erc.json",
                         ignore=IGN)
    assert n == 0, [(v['type'], v['description']) for s in rep['sheets'] for v in s['violations'] if v['type'] not in IGN][:5]
    out = kicli.export_bom(p, tmp_path / "bom.csv")
    assert "C25744" in out.read_text()
