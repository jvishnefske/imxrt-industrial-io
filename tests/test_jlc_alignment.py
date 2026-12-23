"""CPL origin/rotation alignment against JLC's EasyEDA footprints (tools/jlc_measure.py)."""
import math
import re

import pytest

import fab
import jlc_measure as jm

TOLERANCE = 1e-6


def _pos(ref, package, x, y, rot, side):
    return {"Ref": ref, "Val": "v", "Package": package,
            "PosX": f"{x:.6f}", "PosY": f"{y:.6f}", "Rot": f"{rot:.6f}", "Side": side}


def _cpl(rule, rot, side, x=100.0, y=-50.0):
    rows, _ = fab.jlc_cpl([_pos("X1", "PKG", x, y, rot, side)], [rule], {"X1"})
    return float(rows[0]["Mid X"]), float(rows[0]["Mid Y"]), float(rows[0]["Rotation"])


def _rule(off, dx, dy):
    return fab.Rule(re.compile("^PKG$"), off, "t", dx, dy)


# ---------------------------------------------------------------- origin_shift / CPL math
@pytest.mark.parametrize("rot,expect", [
    (0, (1.0, -2.0)),       # board y is down, the CPL y is up: dy=+2 moves the CPL y DOWN by 2
    (90, (2.0, 1.0)),       # KiCad 90 = counter-clockwise on screen
    (180, (-1.0, 2.0)),
    (270, (-2.0, -1.0)),
])
def test_origin_shift_top_rotates_counter_clockwise_with_the_part(rot, expect):
    sx, sy = fab.origin_shift(rot, 1.0, 2.0, bottom=False)
    assert (sx, sy) == pytest.approx(expect, abs=TOLERANCE)


def test_origin_shift_bottom_mirrors_dy():
    top = fab.origin_shift(30, 1.0, 2.0, bottom=False)
    bot = fab.origin_shift(30, 1.0, -2.0, bottom=True)
    assert bot == pytest.approx(top, abs=TOLERANCE)


def test_zero_offset_is_a_no_op_top_and_bottom():
    assert fab.origin_shift(37, 0, 0, False) == (0.0, 0.0)
    assert _cpl(_rule(0, 0, 0), 37, "bottom")[:2] == (100.0, -50.0)


def test_cpl_applies_translation_rotated_by_the_part_rotation_top():
    x, y, r = _cpl(_rule(270, 0.0, -1.5), 270, "top")
    # R(270)(0,-1.5) = (1.5, 0) in board space; CPL y is the negated board y
    assert (x, y) == pytest.approx((101.5, -50.0), abs=TOLERANCE)
    assert r == 180                                   # (270 + 270) % 360


def test_cpl_applies_translation_bottom_with_mirror_and_inverted_rotation():
    x, y, r = _cpl(_rule(90, 1.0, 2.0), 0, "bottom")
    # bottom: R(0)(1, -2) = (1, -2) board -> CPL y shift = +2
    assert (x, y) == pytest.approx((101.0, -48.0), abs=TOLERANCE)
    assert r == 270                                   # (180 - 0 + 90) % 360


def _rot(p, deg):
    a = math.radians(deg)
    return (p[0] * math.cos(a) + p[1] * math.sin(a), -p[0] * math.sin(a) + p[1] * math.cos(a))


@pytest.mark.parametrize("side", ["top", "bottom"])
@pytest.mark.parametrize("rot", [0, 30, 90, 180, 270, 333])
@pytest.mark.parametrize("off,dx,dy", [(0, 0.0, 0.0), (270, 0.0, -1.5), (180, 1.2, 0.7), (90, -2.0, 3.0)])
def test_cpl_places_jlc_footprint_pads_exactly_on_our_pads(side, rot, off, dx, dy):
    """End to end: our pads (KiCad world position) vs JLC's pads rendered from the CPL row.

    Ours:  world = P + R(rot) (x, y)  top, (x, -y) bottom (KiCad stores a bottom footprint
           mirrored in y). JLC: pad j at the CPL position with rotation rho; a bottom footprint is
           mirrored in x and turned the other way (bottom rotation is "as seen from above").
    Our pad l and JLC's pad j satisfy l = R(off) j + (dx, dy) by construction of jlc_measure.
    """
    px, py_board = 80.0, 45.0                         # footprint origin, board frame (y down)
    bottom = side == "bottom"
    jlc_pads = [(1.0, 0.5), (-1.0, 0.5), (0.0, -2.0)]
    ours = [_rot_inv_off(j, off, dx, dy) for j in jlc_pads]
    x, y, rho = _cpl(_rule(off, dx, dy), rot, side, px, -py_board)
    for pad, j in zip(ours, jlc_pads):
        lx, ly = (pad[0], -pad[1]) if bottom else pad
        wx, wy = _rot((lx, ly), rot)
        want = (px + wx, py_board + wy)
        jx, jy = (-j[0], j[1]) if bottom else j       # JLC mirrors a bottom part in x
        gx, gy = _rot((jx, jy), -rho if bottom else rho)
        got = (x + gx, -y + gy)                       # CPL y is up
        assert got == pytest.approx(want, abs=2e-4)               # the CPL is written to 4 decimals


def _rot_inv_off(j, off, dx, dy):
    r = _rot(j, off)
    return (r[0] + dx, r[1] + dy)


def test_unmatched_package_has_no_shift_and_is_reported():
    rows, unmatched = fab.jlc_cpl([_pos("X1", "NOPE", 1, 2, 90, "top")], [], {"X1"})
    assert unmatched == ["NOPE"] and rows[0]["Mid X"] == "1.0000" and rows[0]["Mid Y"] == "2.0000"


# ---------------------------------------------------------------- CSV loader
def test_loader_reads_offsets_and_defaults_old_three_column_files(tmp_path):
    old = tmp_path / "old.csv"
    old.write_text("pattern,offset_deg,source\n# comment\n^A$,90,legacy\n")
    new = tmp_path / "new.csv"
    new.write_text("pattern,offset_deg,dx_mm,dy_mm,source\n^A$,90,0.5,-1.25,measured\n^B$,0,,,blank\n")
    (a,) = fab.load_rotations(old)
    assert (a.offset, a.dx, a.dy, a.source) == (90.0, 0.0, 0.0, "legacy")
    a, b = fab.load_rotations(new)
    assert (a.offset, a.dx, a.dy) == (90.0, 0.5, -1.25)
    assert (b.dx, b.dy) == (0.0, 0.0)
    assert fab.rotation_offset("A", [a]) == (90.0, True)
    assert fab.package_rule("zzz", [a]) is None


def test_committed_rotation_table_every_row_has_a_source_and_a_unique_pattern():
    rules = fab.load_rotations()
    assert len({r.rx.pattern for r in rules}) == len(rules)
    for r in rules:
        assert r.source.strip(), r.rx.pattern
        assert r.offset in (0, 90, 180, 270), r.rx.pattern


# ---------------------------------------------------------------- BOM coverage + stored measurements
def _measurements():
    return jm.read_measurements()


def _bom_footprints():
    return {fp for (fp, _l) in jm.bom_pairs()}


MANUAL_ONLY = {"RJ45_Glgnet_45048-99M111_2x6_Shielded_THT"}   # J7: hand-assembled, numbering differs


def test_every_bom_footprint_has_a_measured_rule_and_the_rule_agrees_with_the_measurement():
    rules = fab.load_rotations()
    rows = _measurements()
    by_fp = {}
    for r in rows:
        by_fp.setdefault(r["footprint"], []).append(r)
    for fp in sorted(_bom_footprints() - MANUAL_ONLY):
        rule = fab.package_rule(fp, rules)
        assert rule is not None, f"no rotation rule for {fp}"
        assert rule.source.startswith("measured"), f"{fp}: rule is not measured: {rule.source}"
        for m in by_fp[fp]:
            assert m["status"] == "ok", (fp, m["lcsc"], m["note"])
            assert rule.offset == float(m["rot_deg"]), (fp, m["lcsc"])
            for stored, meas in ((rule.dx, m["dx_mm"]), (rule.dy, m["dy_mm"])):
                meas = float(meas)
                want = meas if abs(meas) >= jm.OFFSET_MIN else 0.0
                assert stored == pytest.approx(want, abs=0.02), (fp, m["lcsc"], stored, meas)


def test_stored_residuals_are_below_the_threshold_and_mirror_is_not_better():
    for m in _measurements():
        if m["status"] == "unfitted":
            assert m["footprint"] in jm.UNFITTED
            continue
        assert float(m["rms_mm"]) <= jm.RMS_LIMIT, (m["footprint"], m["lcsc"])
        assert float(m["mirror_rms_mm"]) >= float(m["rms_mm"]) - jm.MIRROR_MARGIN, (m["footprint"], m["lcsc"])
        assert m["status"] == "ok"


def test_measurement_table_covers_every_bom_pair_exactly_once():
    have = [(m["footprint"], m["lcsc"]) for m in _measurements()]
    assert sorted(have) == sorted(jm.bom_pairs())
    assert len(have) == len(set(have))


def test_remeasuring_the_vendored_snapshot_reproduces_the_stored_table():
    """The committed data/easyeda snapshot + our generated board give the committed numbers."""
    assert jm.drift(_measurements(), jm.measure_all()) == []


def test_every_footprint_with_several_lcsc_numbers_agrees_on_rotation():
    seen = {}
    for m in _measurements():
        if m["rot_deg"] != "":
            seen.setdefault(m["footprint"], set()).add(m["rot_deg"])
    assert {fp: r for fp, r in seen.items() if len(r) > 1} == {}


# ---------------------------------------------------------------- jlc_measure geometry
def test_rot_is_kicad_counter_clockwise_in_a_y_down_frame():
    assert jm.rot((1, 0), 90) == pytest.approx((0, -1), abs=1e-9)
    assert jm.rot((1, 2), 360) == pytest.approx((1, 2), abs=1e-9)


L_SHAPE = [(0.0, 0.0), (4.0, 0.0), (4.0, 1.0)]


@pytest.mark.parametrize("off", [0, 90, 180, 270])
def test_best_fit_recovers_rotation_and_translation(off):
    ours = [(x + 1.5, y - 0.25) for x, y in (jm.rot(p, off) for p in L_SHAPE)]
    fit = jm.best_fit(list(zip(ours, L_SHAPE)))
    assert fit["rot"] == off
    assert fit["d"] == pytest.approx((1.5, -0.25), abs=1e-9)
    assert fit["rms"] == pytest.approx(0, abs=1e-9)


def test_best_fit_flags_a_mirrored_footprint():
    mirrored = [(-x, y) for x, y in L_SHAPE]
    fit = jm.best_fit(list(zip(mirrored, L_SHAPE)))
    assert fit["mirror_rms"] < 1e-9 and fit["rms"] > 0.5


def test_best_fit_symmetric_tie_resolves_to_zero_rotation():
    sq = [(-1.0, -1.0), (1.0, -1.0), (1.0, 1.0), (-1.0, 1.0)]
    assert jm.best_fit(list(zip(sq, sq)))["rot"] == 0


def test_match_pairs_reports_unmatched_pads_and_merges_duplicate_names():
    ours = [("1", 0, 0), ("SH", 1, 0), ("SH", 3, 0), ("9", 5, 5)]
    theirs = [("1", 0, 0), ("SH", 2, 0), ("2", 7, 7)]
    pairs, only_o, only_t = jm.match_pairs(ours, theirs)
    assert pairs == [((0.0, 0.0), (0.0, 0.0)), ((2.0, 0.0), (2.0, 0.0))]
    assert only_o == ["9"] and only_t == ["2"]


def test_match_roles_pairs_cathode_with_cathode_not_pad_number():
    ours = [("1", -1, 0), ("2", 1, 0)]                  # pad 1 = K
    theirs = [("1", 1, 0), ("2", -1, 0)]                # pad 1 = A: swapped numbering
    pairs = jm.match_roles(ours, theirs, {"1": "K", "2": "A"}, {"1": "A", "2": "K"})
    fit = jm.best_fit(pairs)
    assert fit["rot"] == 0 and fit["rms"] == pytest.approx(0, abs=1e-9)


def test_nonpolar_two_pad_swap_prefers_zero_rotation(tmp_path):
    ours = [("1", -1.0, 0), ("2", 1.0, 0)]
    pairs = [(ours[0][1:], (1.0, 0)), (ours[1][1:], (-1.0, 0))]    # numbered the other way round
    assert jm.best_fit(pairs)["rot"] == 180
    assert jm.best_fit(jm.swap_pairs(pairs))["rot"] == 0


def test_indexed_keeps_duplicate_pad_names_apart():
    assert jm.indexed([("SH", 1, 1), ("A", 2, 2), ("SH", 3, 3)]) == {
        "SH#1": (1, 1), "A": (2, 2), "SH#2": (3, 3)}


def test_drift_reports_rotation_offset_and_new_pairs():
    base = [{"footprint": "F", "lcsc": "C1", "rot_deg": "0", "status": "ok",
             "dx_mm": "0.000", "dy_mm": "0.000", "rms_mm": "0.050"}]
    same = [dict(base[0])]
    moved = [dict(base[0], rot_deg="90", dy_mm="0.500")]
    assert jm.drift(base, same) == []
    out = jm.drift(base, moved + [dict(base[0], lcsc="C2")])
    assert any("rot_deg" in d for d in out) and any("dy_mm" in d for d in out)
    assert any("new pair" in d for d in out)
    assert any("pair gone" in d for d in jm.drift(base, []))


def test_measure_pair_reports_missing_footprint_honestly(tmp_path):
    row = jm.measure_pair("X", "C0", [("1", 0, 0), ("2", 1, 0)], tmp_path)
    assert row["status"] == "missing" and "no EasyEDA footprint" in row["note"]


def test_measure_pair_flags_a_part_that_does_not_fit(tmp_path):
    d = tmp_path / "C9" / "C9.pretty"
    d.mkdir(parents=True)
    (d / "x.kicad_mod").write_text(
        '(footprint "x" (pad "1" smd rect (at -6 0) (size 1 1)) (pad "2" smd rect (at 6 0) (size 1 1)))')
    row = jm.measure_pair("PKG", "C9", [("1", -1.0, 0), ("2", 1.0, 0)], tmp_path)
    assert row["status"] == "defect" and "disagree" in row["note"]


def test_verify_in_preview_lists_unruled_and_flagged_packages():
    rules = [fab.Rule(re.compile("^A$"), 0, "measured; verify in 3D preview"),
             fab.Rule(re.compile("^B$"), 0, "measured")]
    assert fab.verify_in_preview(rules, ["A", "B", "C", "A"]) == ["A", "C"]


def test_manifest_marks_a_preview_package_as_unorderable():
    txt = fab.manifest_text(board="b", commit="c", dirty=False, stamp="t", files=[], bom_lines=1,
                            parts=1, manual=[], cpl_rows=1, pth=0, npth=0, gerbers=0, errors=0,
                            warnings=0, unconnected=5, unmatched=[], preview=True, verify=["USB"])
    assert "PREVIEW ONLY" in txt and "NOT for ordering" in txt and "USB" in txt
