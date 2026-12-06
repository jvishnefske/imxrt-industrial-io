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
    """Spot checks against NXP IMXRT1060CEC Rev.1 Tables 82/83 (docs/pin-data.md)."""
    names = {r["ball"]: r["name"] for r in rows}
    assert len(rows) == 196
    assert set(names) == B.full_grid(), "the 10 x 10 mm MAPBGA is a full 14 x 14 grid"
    assert names["A1"] == "VSS" and names["P14"] == "VSS"
    assert names["K14"] == "GPIO_AD_B0_12" and names["L14"] == "GPIO_AD_B0_13"   # LPUART1 console
    assert names["F11"] == "GPIO_AD_B0_04" and names["G14"] == "GPIO_AD_B0_05"   # BOOT_MODE[1:0]
    assert names["P11"] == "XTALI" and names["N11"] == "XTALO"
    assert sum(1 for r in rows if r["name"] == "VSS") == 19
    assert {r["ball"] for r in rows if r["name"] == "VDD_SOC_IN"} == \
        {"F6", "F7", "F8", "F9", "G6", "G9", "H6", "H9", "J9"}
    assert {r["ball"] for r in rows if r["name"] == "DCDC_IN"} == {"L1", "L2"}


def test_ball_xy():
    assert B.ball_xy("A1") == pytest.approx((-4.225, -4.225))
    assert B.ball_xy("P14") == pytest.approx((4.225, 4.225))
    for bad in ("I5", "O1", "A15", "Q1"):   # I and O are skipped, the grid stops at column 14
        with pytest.raises(ValueError):
            B.split_ball(bad)


def test_symbol_multiunit(rows):
    text = symbol.emit_symbol_lib(rows)
    tree = sexp.parse(text)
    sym = sexp.find(tree, "symbol")[0]
    units = [s for s in sexp.find(sym, "symbol")]
    assert len(units) > 10
    pins = list(sexp.walk(sym, "pin"))
    assert len(pins) == len(rows)
    nums = [sexp.find1(p, "number")[1] for p in pins]
    assert len(set(nums)) == 196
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
    assert len(pads) == 196
    a1 = next(p for p in pads if p[1] == "A1")
    at = sexp.find1(a1, "at")
    assert (float(at[1]), float(at[2])) == (-4.225, -4.225)
    size = sexp.find1(a1, "size")
    assert float(size[1]) == pytest.approx(0.30)   # NSMD by default: copper == pad
    assert float(sexp.find1(a1, "solder_mask_margin")[1]) == pytest.approx(0.0)
    # every pad is on a 0.65 mm grid inside the 10 mm body
    for p in pads:
        x, y = (float(v) for v in sexp.find1(p, "at")[1:3])
        assert abs(x) <= B.BODY / 2 and abs(y) <= B.BODY / 2
        assert abs(x / B.PITCH * 2 - round(x / B.PITCH * 2)) < 1e-9


def test_footprint_mask_defined_pad():
    tree = sexp.parse(footprint.emit_bga(["A1"], solder_mask_defined=True))
    pad = sexp.find(tree, "pad")[0]
    assert float(sexp.find1(pad, "size")[1]) == pytest.approx(0.35)
    assert float(sexp.find1(pad, "solder_mask_margin")[1]) == pytest.approx(-0.025)


def _design(tmp_path, rows):
    sym = symbol.build_symbol(rows)
    # K14 is GPIO_AD_B0_12, a bidirectional pad: an input-only pad (XTALI) would make ERC
    # complain that the two pull-down resistors do not drive it.
    soc = Part("U1", sym.name, nets={"A1": "GND", "K14": "XTALI"},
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
    txt = ROOT / "data" / "IMXRT1060CEC.txt"
    if not txt.exists():
        pytest.skip("datasheet text not present")
    from gen import pinparse
    assert len(pinparse.build(txt.read_text())) == 196


@pytest.mark.skipif(not kicli.have_kicad_cli(), reason="kicad-cli not available")
def test_erc_clean_on_generated(tmp_path, rows):
    p = _design(tmp_path, rows)
    n, rep = kicli.run_erc(p, tmp_path / "erc.json",
                         ignore=IGN)
    assert n == 0, [(v['type'], v['description']) for s in rep['sheets'] for v in s['violations'] if v['type'] not in IGN][:5]
    out = kicli.export_bom(p, tmp_path / "bom.csv")
    assert "C25744" in out.read_text()
