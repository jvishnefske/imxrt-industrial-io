"""tools/fab.py, the JLCPCB package generator: BOM grouping/exclusions, the CPL transform and
rotation overrides, the drill-hit counter, the DRC gate and the manifest -- all pure logic here.
The one test that runs kicad-cli for real on the committed routed board is at the bottom and
skips itself (with the reason) when kicad-cli or the routed board is absent.
"""
import json
import shutil
import zipfile
from pathlib import Path

import pytest

import fab

ROOT = Path(__file__).resolve().parents[1]
ROUTED = ROOT / "kicad/imx8nano.routed.kicad_pcb"


# ---------------------------------------------------------------- BOM

def test_bom_groups_by_value_footprint_lcsc_and_sorts_refs_naturally():
    lines = [("10k", "Resistor_SMD:R_0402_1005Metric", "C25744", "R10"),
             ("10k", "Resistor_SMD:R_0402_1005Metric", "C25744", "R2"),
             ("100n", "Capacitor_SMD:C_0402_1005Metric", "C1525", "C1")]
    rows, manual, refs, _ = fab.jlc_bom(lines, manual_refs=frozenset())
    assert [r["Comment"] for r in rows] == ["100n", "10k"]
    assert rows[1]["Designator"] == "R2,R10"          # natural, not lexicographic
    assert rows[1]["Footprint"] == "R_0402_1005Metric"  # library prefix stripped
    assert rows[1]["LCSC Part #"] == "C25744"
    assert list(rows[0]) == fab.BOM_HEADER
    assert manual == [] and refs == {"R2", "R10", "C1"}


def test_bom_manual_refs_split_out_and_kept_off_the_cpl_set():
    lines = [("RJ45 2x6", "imx8nano:RJ45", "C2942265", "J7"),
             ("10k", "r:R_0402", "C25744", "R1")]
    rows, manual, refs, manual_seen = fab.jlc_bom(lines, manual_refs=frozenset({"J6", "J7"}))
    assert [r["Designator"] for r in rows] == ["R1"]
    assert [r["Designator"] for r in manual] == ["J7"]
    assert refs == {"R1"} and manual_seen == {"J7"}


def test_bom_missing_lcsc_is_a_hard_error_naming_the_refs():
    lines = [("10k", "r:R_0402", "", "R3"), ("10k", "r:R_0402", "", "R1"),
             ("1k", "r:R_0402", "C1", "R2")]
    with pytest.raises(ValueError, match=r"no LCSC number.*\['R1', 'R3'\]"):
        fab.jlc_bom(lines, manual_refs=frozenset())


def test_bom_manual_part_without_lcsc_is_allowed():
    lines = [("DIN41612", "x:DIN", "", "J6")]
    rows, manual, *_ = fab.jlc_bom(lines, manual_refs=frozenset({"J6"}))
    assert rows == [] and manual[0]["LCSC Part #"] == ""


# ---------------------------------------------------------------- CPL

def _pos(ref, package, x, y, rot, side):
    return {"Ref": ref, "Val": "v", "Package": package,
            "PosX": f"{x:.6f}", "PosY": f"{y:.6f}", "Rot": f"{rot:.6f}", "Side": side}


def test_cpl_header_and_top_side_passthrough():
    rows, unmatched = fab.jlc_cpl([_pos("R1", "R_0402_1005Metric", 112.0, -82.25, 90, "top")],
                                  fab.load_rotations(), {"R1"})
    assert list(rows[0]) == ["Designator", "Mid X", "Mid Y", "Layer", "Rotation"]
    assert rows[0] == {"Designator": "R1", "Mid X": "112.0000", "Mid Y": "-82.2500",
                       "Layer": "Top", "Rotation": "90"}
    assert unmatched == []


def test_cpl_refuses_a_part_that_is_not_on_the_top_side():
    """Single-sided load (Economic PCBA places one side): a bottom-side part is a placement error
    the fab script must stop on, not a row it converts."""
    with pytest.raises(ValueError, match="single-sided"):
        fab.jlc_cpl([_pos("U1", "BGA-196_10x10mm_P0.65mm", 112.0, -82.0, 30, "bottom")],
                    [], {"U1"})
    # ... unless the part is not JLC-assembled at all (filtered out before the side matters)
    rows, _ = fab.jlc_cpl([_pos("J6", "DIN41612", 0, 0, 0, "bottom")], [], {"R1"})
    assert rows == []


def test_cpl_rotation_offset_applied_and_wraps():
    import re
    rules = [(re.compile("^SOIC-"), 270.0, "FT")]
    top, _ = fab.jlc_cpl([_pos("U2", "SOIC-8", 1, 1, 180, "top")], rules, {"U2"})
    assert top[0]["Rotation"] == "90"              # (180 + 270) % 360


def test_cpl_filters_to_the_assembled_set_and_reports_unmatched_packages():
    rows, unmatched = fab.jlc_cpl([_pos("J6", "DIN41612", 0, 0, 0, "top"),
                                   _pos("D1", "Crystal_SMD_3225-4Pin_3.2x2.5mm", 0, 0, 0, "top")],
                                  fab.load_rotations(), {"D1"})
    assert [r["Designator"] for r in rows] == ["D1"]
    assert unmatched == ["Crystal_SMD_3225-4Pin_3.2x2.5mm"]  # no rule: eyeball in the preview


def test_cpl_rows_sorted_naturally():
    rows, _ = fab.jlc_cpl([_pos("C10", "x", 0, 0, 0, "top"), _pos("C2", "x", 0, 0, 0, "top")],
                          [], {"C10", "C2"})
    assert [r["Designator"] for r in rows] == ["C2", "C10"]


def test_rotation_table_loads_and_every_entry_names_a_source():
    rules = fab.load_rotations()
    assert rules, "tools/jlc_rotations.csv is empty"
    for rx, off, src in rules:
        assert src.strip(), f"no source recorded for {rx.pattern}"
    off, matched = fab.rotation_offset("SOT-23", rules)
    assert matched and off == 180                  # FT value; CONFLICT noted in the csv
    off, matched = fab.rotation_offset("C_0402_1005Metric", rules)
    assert matched and off == 0                    # symmetric chip: declared, not corrected
    _, matched = fab.rotation_offset("C_Elec_6.3x5.8", rules)
    assert matched                                 # polarised cap must hit ^C_Elec_, not ^C_0402


# ---------------------------------------------------------------- gates, drills, manifest

def test_drc_gate():
    assert fab.gate(0, 0, strict=False) is None
    assert fab.gate(0, 75, strict=False) is None               # warn, do not fail
    assert "75" in fab.gate(0, 75, strict=True)                # strict fails on unrouted
    assert "3 DRC errors" in fab.gate(3, 0, strict=False)      # errors always fail
    assert "DRC errors" in fab.gate(3, 75, strict=True)


def test_drc_counts():
    rep = {"violations": [{"severity": "error"}, {"severity": "warning"},
                          {"severity": "warning"}],
           "unconnected_items": [1, 2]}
    assert fab.drc_counts(rep) == (1, 2, 2)
    assert fab.drc_counts({}) == (0, 0, 0)


def test_count_drill_hits_counts_coordinates_not_headers():
    text = "M48\nFMAT,2\nMETRIC\nT1C0.300\n%\nG90\nT1\nX112.0Y-82.0\nX1.5Y2.5\n" \
           "X10.0Y-3.0G85X12.0Y-3.0\nT0\nM30\n"
    assert fab.count_drill_hits(text) == 3         # a G85 slot counts once


def test_manifest_records_the_unrouted_state_and_the_order_settings():
    txt = fab.manifest_text(
        board="b.kicad_pcb", commit="abc", dirty=True, stamp="2026-12-09T00:00:00Z",
        files=[("z.zip", 10, "f" * 64)], bom_lines=47, parts=431,
        manual=[{"Designator": "J6", "Comment": "DIN41612", "Footprint": "", "LCSC Part #": ""}],
        cpl_rows=431, pth=1665, npth=6, gerbers=16, errors=0, warnings=400, unconnected=75,
        unmatched=["BGA-196_10x10mm_P0.65mm"])
    assert "bottom" not in txt.lower() and "double" not in txt.lower()
    for needle in ("DIRTY TREE", "NOT FULLY ROUTED", "unconnected items: 75",
                   "JLC06161H-3313", "100 x 100 mm", "single-sided", "Economic PCBA",
                   "0.45 mm dia / 0.20 mm drill", "no via-in-pad", "1665 PTH, 6 NPTH",
                   "J6 DIN41612", "BGA-196_10x10mm_P0.65mm", "ENIG"):
        assert needle in txt, needle
    assert "DOUBLE-SIDED" not in txt and "BOTTOM" not in txt


def test_manifest_shouts_if_the_board_has_bottom_side_parts():
    """The single-sided claim is read off the CPL, not assumed: package a board with a part on
    the bottom (every board up to f956d88 had U1 there) and the manifest must say so."""
    kw = dict(board="b.kicad_pcb", commit="abc", dirty=False, stamp="s", files=[], bom_lines=1,
              parts=1, manual=[], cpl_rows=1, pth=0, npth=0, gerbers=1, errors=0, warnings=0,
              unconnected=0, unmatched=[])
    txt = fab.manifest_text(**kw, bottom=["U1"])
    assert "DOUBLE-SIDED: U1 on the BOTTOM side" in txt and "SINGLE-SIDED" not in txt
    assert fab.assembly_note([])[0].startswith("assembly: SINGLE-SIDED, top")


# ---------------------------------------------------------------- the real board

needs_kicad = pytest.mark.skipif(
    shutil.which("kicad-cli") is None or not ROUTED.exists(),
    reason="needs kicad-cli (run inside `nix develop`) and the committed routed board")


@needs_kicad
def test_fab_package_on_the_committed_routed_board(tmp_path):
    """One real run: DRC gate (0 errors, ~75 unconnected -> warn not fail), gerbers for all 13
    layers zipped, drill hit counts matching the board's own hole counts, BOM/CPL/manifest."""
    assert fab.main(["--board", str(ROUTED), "--out", str(tmp_path)]) == 0

    with zipfile.ZipFile(tmp_path / "imx8nano-gerbers.zip") as z:
        names = z.namelist()
        exts = {n.rsplit(".", 1)[1] for n in names}
        # six copper layers under Protel extensions, outline, drills
        assert {"gtl", "gbl", "g1", "g2", "g3", "g4", "gm1", "drl"} <= exts, sorted(names)
        assert sum(1 for n in names if n.endswith(".drl")) == 2          # PTH + NPTH split
        assert len([n for n in names if not n.endswith((".drl", ".gbrjob"))]) == 13
        top = z.read(next(n for n in names if n.endswith(".gtl"))).decode()
        assert "%TF.FileFunction,Copper,L1,Top*%" in top                 # X2 kept on
        pth = z.read(next(n for n in names if n.endswith("-PTH.drl"))).decode()
        npth = z.read(next(n for n in names if n.endswith("-NPTH.drl"))).decode()

    # drill hits == the board's plated pads + vias / its NPTH pads, counted off the s-expr
    from gen import sexp
    tree = sexp.parse(ROUTED.read_text())
    pads = [p for f in sexp.find(tree, "footprint") for p in sexp.find(f, "pad")]
    want_pth = sum(1 for p in pads if p[2] == "thru_hole") + len(sexp.find(tree, "via"))
    want_npth = sum(1 for p in pads if p[2] == "np_thru_hole")
    assert fab.count_drill_hits(pth) == want_pth
    assert fab.count_drill_hits(npth) == want_npth

    bom_lines = (tmp_path / "imx8nano-bom.csv").read_text().splitlines()
    assert bom_lines[0] == "Comment,Designator,Footprint,LCSC Part #"
    manual = (tmp_path / "imx8nano-bom-manual.csv").read_text()
    assert "J6" in manual and "J7" in manual

    cpl_lines = (tmp_path / "imx8nano-cpl.csv").read_text().splitlines()
    assert cpl_lines[0] == "Designator,Mid X,Mid Y,Layer,Rotation"
    assert not [ln for ln in cpl_lines if ",Bottom," in ln]              # single-sided
    assert any(ln.startswith("U1,") and ",Top," in ln for ln in cpl_lines)  # the BGA, on top
    assert not any(ln.startswith(("J6,", "J7,", "TP", "H")) for ln in cpl_lines[1:])
    # every JLC-assembled BOM designator appears in the CPL exactly once, and nothing else does
    import csv
    with open(tmp_path / "imx8nano-bom.csv", newline="") as f:
        bom_refs = {r for row in csv.DictReader(f) for r in row["Designator"].split(",")}
    with open(tmp_path / "imx8nano-cpl.csv", newline="") as f:
        cpl_refs = [row["Designator"] for row in csv.DictReader(f)]
    assert sorted(cpl_refs) == sorted(bom_refs)
    assert len(cpl_refs) == len(set(cpl_refs))

    man = (tmp_path / "MANIFEST.txt").read_text()
    assert "errors: 0" in man and "NOT FULLY ROUTED" in man
    drc = json.loads((tmp_path / "imx8nano.drc.json").read_text())
    assert fab.drc_counts(drc)[0] == 0


@needs_kicad
def test_fab_strict_fails_on_the_unrouted_connections(tmp_path):
    """`just fab strict=true` on the committed board (75 open connections) must fail, and fail
    before any gerber is produced."""
    with pytest.raises(SystemExit) as e:
        fab.main(["--board", str(ROUTED), "--out", str(tmp_path), "--strict", "true"])
    assert "strict" in str(e.value)
    assert not (tmp_path / "imx8nano-gerbers.zip").exists()


def test_measured_rules_cover_every_package_but_the_mismatched_crystal():
    rules = fab.load_rotations()
    names = ["D_SOD-323", "D_SMA", "D_SMB", "LED_0603_1608Metric", "LED_0805_2012Metric",
             "L_Sunlord_SWPA6045S", "Crystal_SMD_3215-2Pin_3.2x1.5mm",
             "BGA-196_10x10mm_P0.65mm", "microSD_HC_Molex_104031-0811"]
    rows, unmatched = fab.jlc_cpl([_pos(f"X{i}", n, 0, 0, 0, "top") for i, n in enumerate(names)],
                                  rules, {f"X{i}" for i in range(len(names))})
    assert unmatched == []
    assert {r["Designator"]: r["Rotation"] for r in rows}["X8"] == "180"   # microSD
