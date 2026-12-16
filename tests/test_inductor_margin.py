"""tools/inductor_margin.py: the C168076 margin numbers of docs/inductor-margin.md, pinned."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "design"))
import buck_comp as bc  # noqa: E402
import inductor_margin as im  # noqa: E402


def test_full_load_exceeds_isat_and_irms():
    r = im.row(3.0, "worst")
    assert r["peak"] == pytest.approx(3.57, abs=0.01)
    assert r["rms"] == pytest.approx(3.01, abs=0.02)
    assert r["isat_margin"] < 1.0 < bc.SAT_MARGIN       # saturates, and far from the 20 % rule
    assert r["irms_margin"] < 1.0                       # 2.45 A rating against 3.0 A
    assert not im.ok(r)
    assert im.row(3.0, "nominal")["peak"] == pytest.approx(3.356, abs=0.005)   # 24 V, 10 uH, 500 kHz


def test_firmware_limit_holds_the_rules():
    r = im.row(bc.I_LOAD_LIMIT, "worst")
    assert r["peak"] == pytest.approx(2.57, abs=0.01)
    assert r["isat_margin"] >= bc.SAT_MARGIN and r["irms_margin"] >= 1.0 and im.ok(r)
    # the limit is the largest round figure below i_load_limit(), not a loose one
    assert bc.I_LOAD_LIMIT <= bc.i_load_limit() < bc.I_LOAD_LIMIT + 0.1
    assert im.row(bc.I_LOAD_LIMIT + 0.1, "worst")["isat_margin"] < bc.SAT_MARGIN


def test_card_worst_case_has_twofold_margin():
    t = im.table()
    r = t[("card worst case", "worst")]
    assert r["peak"] == pytest.approx(1.50, abs=0.01)
    assert r["isat_margin"] > 2.0 and r["irms_margin"] > 2.0
    assert r["p_cu"] < 0.07
    assert all(im.ok(t[(n, c)]) for n in ("firmware limit", "card worst case") for c in im.CORNERS)


def test_no_inductance_rescues_a_3p2_amp_part():
    assert im.inductance_for_full_load(3.2, margin=bc.SAT_MARGIN) == float("inf")
    # even with zero margin it needs 28.5 uH, nearly 3x the 10 uH the on-chip DCDC and loop use
    assert im.inductance_for_full_load(3.2, margin=1.0) * 1e6 == pytest.approx(28.5, abs=0.2)


def test_replacement_ratings_carry_full_load():
    assert not im.clears_full_load(3.2, 2.45)
    assert im.clears_full_load(4.5, 4.5)                # PNLS6045-100M as JLC lists it
    assert not im.clears_full_load(4.5, 2.7)            # Isat alone is not enough: Irms 3.01 A


def test_amps_parses_jlc_units():
    assert im.amps("3.5A") == 3.5
    assert im.amps("780mA") == pytest.approx(0.78)
    assert im.amps("780.0") == pytest.approx(0.78)      # bare number above 50: milliamps
    assert im.amps("4.5") == 4.5
    assert im.amps("-") is None and im.amps(None) is None


def _hit(code, mpn, lib, pref, isat, irms, price, size="SMD,6x6mm", ind="10uH", kind="Power Inductors"):
    return dict(componentCode=code, componentModelEn=mpn, componentLibraryType=lib,
                preferredComponentFlag=pref, stockCount=100, componentTypeEn=kind,
                componentSpecificationEn=size, componentPrices=[dict(productPrice=price)],
                attributes=[
                    dict(attribute_name_en="Inductance", attribute_value_name=ind),
                    dict(attribute_name_en="Current - Saturation(Isat)", attribute_value_name=isat),
                    dict(attribute_name_en="Current Rating", attribute_value_name=irms)])


CANNED = [
    _hit("C1", "cur", "expand", False, "3.5A", "2.7A", 0.0745),
    _hit("C2", "big-ext", "expand", False, "4.5A", "4.5A", 0.0678),
    _hit("C3", "pref", "expand", True, "4.6A", "3.2A", 0.2),
    _hit("C4", "basic", "base", False, "5A", "4A", 0.5),
    _hit("C5", "wrong-L", "expand", False, "9A", "9A", 0.1, ind="4.7uH"),
    _hit("C6", "cap", "base", False, "9A", "9A", 0.1, kind="Capacitors"),
    _hit("C7", "huge", "expand", False, "9A", "9A", 0.1, size="SMD,12x12mm"),
    _hit("C8", "weak-irms", "expand", False, "4.5A", "2.0A", 0.01),
]


def test_sweep_and_candidate_ranking_on_canned_replies():
    pages = {("10uH", 1): CANNED, ("10uH", 2): []}
    parts = im.sweep(lambda kw, p: pages.get((kw, p), []), keywords=("10uH",), pages=3)
    assert {x["lcsc"] for x in parts} == {"C1", "C2", "C3", "C4", "C7", "C8"}
    # basic/preferred before extended, then price; C8 fails Irms, C7 is too big, C1 is below Isat
    assert [x["lcsc"] for x in im.candidates(parts, max_mm=7.0)] == ["C3", "C4", "C2"]
    assert [x["lcsc"] for x in im.candidates(parts)] == ["C3", "C4", "C2", "C7"]
    assert [x["lcsc"] for x in im.candidates(parts, irms_min=4.2, max_mm=7.0)] == ["C2"]


def test_doc_carries_the_generated_table():
    doc = (ROOT / "docs/inductor-margin.md").read_text()
    assert im.table_md() in doc, "docs/inductor-margin.md is stale: rerun tools/inductor_margin.py"
