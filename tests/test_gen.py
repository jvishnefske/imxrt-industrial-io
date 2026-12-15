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
    assert float(size[1]) == pytest.approx(0.31)   # NSMD by default: copper == pad (largest land a 0.40 via allows)
    assert float(sexp.find1(a1, "solder_mask_margin")[1]) == pytest.approx(0.0)
    # every pad is on a 0.65 mm grid inside the 10 mm body
    for p in pads:
        x, y = (float(v) for v in sexp.find1(p, "at")[1:3])
        assert abs(x) <= B.BODY / 2 and abs(y) <= B.BODY / 2
        assert abs(x / B.PITCH * 2 - round(x / B.PITCH * 2)) < 1e-9


def test_footprint_mask_defined_pad():
    tree = sexp.parse(footprint.emit_bga(["A1"], solder_mask_defined=True))
    pad = sexp.find(tree, "pad")[0]
    assert float(sexp.find1(pad, "size")[1]) == pytest.approx(footprint.PAD_DIA + 0.05)   # land + 0.05 under the mask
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


# ---------------------------------------------------------------- 12-port field jack footprint
# Every number here is read off Glgnet drawing GLG-WL-209 for 45048-99M111 (LCSC C2942265). No stock
# KiCad footprint exists, so these assertions are the only thing standing between the design and a
# transcription error in tools/gen/footprint.py.
def test_rj45_2x6_body_and_pitch_match_the_drawing():
    S = footprint.RJ45_2X6
    assert (S["body_w"], S["body_d"], S["body_h"]) == (87.18, 32.5, 25.30)
    assert S["shield_w"] == 86.98 and S["shield_w"] < S["body_w"]
    assert S["port_pitch"] == 13.98
    assert S["contact_pitch"] == 1.27 and S["row_step"] == 2.54
    assert (S["dia_signal"], S["dia_led"], S["dia_tab"], S["dia_peg"]) == (1.02, 1.10, 1.70, 3.25)
    assert S["peg_span"] == 81.30 and S["tab_span"] == 86.86
    assert S["face_to_peg"] == 10.8
    # every hole row sits inside the 32.5 mm body: front face at -10.8, back face at +21.7
    for d in (S["d_upper"], S["d_lower"], S["d_led"], S["tab_depth_front"],
              S["tab_depth_left"], S["tab_depth_right"]):
        assert -S["face_to_peg"] < d < S["body_d"] - S["face_to_peg"], d


def test_rj45_2x6_pad_grid():
    S = footprint.RJ45_2X6
    pads = footprint.rj45_2x6_pads()
    kinds = {}
    for n, x, y, drill, dia, kind in pads:
        kinds.setdefault(kind, []).append((n, x, y, drill, dia))
    assert len(kinds["signal"]) == 96 and len(kinds["led"]) == 24
    assert len(kinds["tab"]) == 4 and len(kinds["peg"]) == 2
    assert sorted(n for n, *_ in kinds["signal"]) == list(range(1, 97))
    assert sorted(n for n, *_ in kinds["led"]) == list(range(97, 121))
    assert sorted(n for n, *_ in kinds["tab"]) == [121, 122, 123, 124]
    byn = {n: (x, y) for n, x, y, _, _, _ in pads if n}
    # 12 ports of 8 contacts, 1.27 mm apart, mirrored between the upper and the lower jack of a column
    for p in range(1, 13):
        xs = [byn[(p - 1) * 8 + n][0] for n in range(1, 9)]
        step = -1.27 if p <= 6 else 1.27          # upper ports count down in x, lower ports up
        assert [round(b - a, 6) for a, b in zip(xs, xs[1:])] == [step] * 7, p
        assert round(max(xs) - min(xs), 4) == 8.89
    # column pitch, taken between the port centres of the upper row
    centres = [sum(byn[(p - 1) * 8 + n][0] for n in range(1, 9)) / 8 for p in range(1, 7)]
    assert [round(b - a, 4) for a, b in zip(centres, centres[1:])] == [13.98] * 5
    # the lower jack of a column sits at exactly the same x as the upper one
    for p in range(1, 7):
        lower = sum(byn[(p + 5) * 8 + n][0] for n in range(1, 9)) / 8
        assert round(lower - centres[p - 1], 6) == 0.0, p
    # depths: the staggered half-rows of one jack are 2.54 mm apart
    assert {round(-byn[n][1], 4) for n in range(1, 9, 2)} == {round(S["d_upper"], 4)}
    assert {round(-byn[n][1], 4) for n in range(2, 9, 2)} == {round(S["d_upper"] - S["row_step"], 4)}
    assert {round(-byn[48 + n][1], 4) for n in range(1, 9, 2)} == {round(S["d_lower"] - S["row_step"], 4)}
    assert {round(-byn[48 + n][1], 4) for n in range(2, 9, 2)} == {round(S["d_lower"], 4)}
    # LED pins 13..16 of a port: 2.54 inside each pair, 12.19 across, centred on the port
    for p in range(1, 7):
        lx = [byn[96 + (p - 1) * 4 + k][0] for k in range(1, 5)]
        assert round(lx[3] - lx[0], 4) == S["led_span"]
        assert round(lx[1] - lx[0], 4) == round(lx[3] - lx[2], 4) == S["led_pair"]
        assert round((lx[0] + lx[3]) / 2 - centres[p - 1], 6) == 0.0
    # the four shield tabs are at +/- 86.86/2 and deliberately asymmetric in depth (the block is keyed)
    tabs = sorted((x, -y) for _, x, y, _, _ in kinds["tab"])
    assert [round(t[0], 4) for t in tabs] == [-43.43, -43.43, 43.43, 43.43]
    assert sorted(round(t[1], 4) for t in tabs) == [3.05, 3.05, 11.38, 15.47]


def test_rj45_2x6_holes_and_pads_clear_jlc_minima():
    pads = footprint.rj45_2x6_pads()
    import itertools
    import math
    for a, b in itertools.combinations(pads, 2):
        d = math.hypot(a[1] - b[1], a[2] - b[2])
        assert d - a[3] / 2 - b[3] / 2 >= 0.25, (a[0], b[0], "hole-to-hole")
        assert d - a[4] / 2 - b[4] / 2 >= 0.10, (a[0], b[0], "pad-to-pad")


def test_rj45_2x6_kicad_mod_is_well_formed():
    from gen import board
    tree = sexp.parse(footprint.emit_rj45_2x6())
    pads = sexp.find(tree, "pad")
    assert len(pads) == 126
    assert sum(1 for p in pads if p[2] == "np_thru_hole") == 2, "the two plastic pegs are NPTH"
    assert all(sexp.find1(p, "drill") for p in pads), "every hole is drilled"
    assert {p[1] for p in pads if p[2] == "thru_hole"} == {str(i) for i in range(1, 125)}
    crt = [g for g in sexp.find(tree, "fp_rect") if sexp.find1(g, "layer")[1] == "F.CrtYd"]
    assert len(crt) == 1
    x0, y0 = float(sexp.find1(crt[0], "start")[1]), float(sexp.find1(crt[0], "start")[2])
    x1, y1 = float(sexp.find1(crt[0], "end")[1]), float(sexp.find1(crt[0], "end")[2])
    # the courtyard reaches the mating face -- 6.1 mm off the board on the placed card -- so the
    # placer reserves the overhanging housing, exactly as the DIN header's courtyard carries its
    # overhanging shroud
    assert y1 == pytest.approx(footprint.RJ45_2X6["face_to_peg"])
    # ... and wide enough for the shield-tab pads, which overhang the body
    assert x1 - x0 == pytest.approx(89.66, abs=0.01)
    assert y1 - y0 == pytest.approx(32.75, abs=0.01)
    b = board.bbox(tree)
    assert (b[0], b[1], b[2], b[3]) == pytest.approx((x0, y0, x1, y1), abs=0.001)


def test_rj45_2x6_draws_nothing_in_front_of_the_board_edge():
    """The mating face hangs RJ45_2X6['overhang'] off the board (board.EDGE_OVERHANG), so nothing
    printed may come near the laminate edge, let alone the face: DRC reports 'silkscreen clipped by
    board edge' and the fab routs through the line.

    The body outline on F.Fab and the courtyard are allowed to reach the face exactly -- that is
    what they are for (the placer reserves the overhanging housing off the courtyard, and the
    board tests measure the face off F.Fab), and neither is a printed feature. Silkscreen and the
    text fields must stay strictly behind the board edge, same clip as the DIN header's."""
    tree = sexp.parse(footprint.emit_rj45_2x6())
    face = footprint.RJ45_2X6["face_to_peg"]
    edge = face - footprint.RJ45_2X6["overhang"]
    for key in ("fp_line", "fp_rect", "fp_poly", "fp_circle", "fp_arc", "fp_text"):
        for g in sexp.find(tree, key):
            layer = sexp.find1(g, "layer")[1]
            ys = [float(c[2]) for k in ("start", "end", "center", "mid", "at") for c in sexp.find(g, k)]
            ys += [float(xy[2]) for xy in sexp.walk(g, "xy")]
            limit = face if layer in ("F.CrtYd", "F.Fab") else edge - 0.01
            assert max(ys) <= limit, (key, layer, max(ys), limit)
    silk = [g for k in ("fp_line", "fp_rect", "fp_circle") for g in sexp.find(tree, k)
            if sexp.find1(g, "layer")[1] == "F.SilkS"]
    assert silk, "there is silkscreen to be wrong about"
    for prop in sexp.find(tree, "property"):
        assert float(sexp.find1(prop, "at")[2]) <= edge - 0.01, prop[1]


# ---------------------------------------------------------------- DIN 41612 backplane header
# The footprint reproduces the part's own EDA model: DigiKey https://www.digikey.com/en/models/1525750,
# Ultra Librarian CONN_86094327313755ELF_AMP, vendored verbatim in data/. The generator normalises
# it into this board's frame -- rotated 180 deg so a1 sits at the origin with the mating face at -y,
# pads renamed A1 -> a1 for the generated symbol, the flange holes unnamed NPTH, the silk clipped at
# the laminate -- and these tests prove that is ALL it does.

def _din_pads(tree, flip):
    """{name: sorted [(x, y, drill, dia)]} with the 180-degree transform optionally applied."""
    out = {}
    for p in sexp.find(tree, "pad"):
        x, y = (float(v) for v in sexp.find1(p, "at")[1:3])
        if flip:
            x, y = -x, -y
        name = p[1].lower() if p[2] == "thru_hole" else "npth"
        out.setdefault(name, []).append(
            (round(x, 4), round(y, 4),
             float(sexp.find1(p, "drill")[1]), float(sexp.find1(p, "size")[1])))
    return {k: sorted(v) for k, v in out.items()}


def _rect(tree, layer, kinds=("fp_rect",)):
    pts = []
    for k in kinds + ("fp_line",):
        for g in sexp.find(tree, k):
            if sexp.find1(g, "layer")[1] == layer:
                pts += [(float(c[1]), float(c[2])) for key in ("start", "end")
                        for c in sexp.find(g, key)]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def test_din41612_reproduces_the_digikey_model():
    """Pad for pad against the vendored download, under the one documented transform.

    Every pad of the generated footprint must be the DigiKey model's pad at (-x, -y) with the
    same drill and the same diameter, lowercased; the two NPTH flange holes likewise, names
    dropped. Nothing may be added and nothing left out, so the generator cannot quietly 'improve'
    the vendor geometry -- any deliberate deviation has to be made here, in the open."""
    vend = sexp.parse((ROOT / "data/CONN_86094327313755ELF_AMP.kicad_mod").read_text())
    gen = sexp.parse(footprint.emit_din41612_c2())
    g, v = _din_pads(gen, flip=False), _din_pads(vend, flip=True)
    assert set(g) == set(v), set(g) ^ set(v)
    for name in v:
        assert g[name] == v[name], (name, g[name], v[name])
    assert len(g["npth"]) == 2 and sum(len(p) for p in g.values()) == 50

    # the body on F.Fab and the courtyard are the model's own rectangles, transformed
    for layer in ("F.Fab", "F.CrtYd"):
        vx0, vy0, vx1, vy1 = _rect(vend, layer)
        assert _rect(gen, layer) == pytest.approx((-vx1, -vy1, -vx0, -vy0)), layer


def test_din41612_kicad_mod_is_well_formed():
    from gen import board
    S = footprint.DIN41612_C2_8609
    tree = sexp.parse(footprint.emit_din41612_c2())
    pads = sexp.find(tree, "pad")
    assert len(pads) == 50
    assert sum(1 for p in pads if p[2] == "np_thru_hole") == 2, "the two flange holes are NPTH"
    assert all(sexp.find1(p, "drill") for p in pads), "every hole is drilled"
    assert {p[1] for p in pads if p[2] == "thru_hole"} \
        == {f"{r}{i}" for r in S["drilled_rows"] for i in range(1, S["positions"] + 1)}
    b = board.bbox(tree)
    x0, y0, x1, y1 = S["dk_graphics"]["courtyard"]
    assert (b[0], b[1], b[2], b[3]) == pytest.approx((x0, y0, x1, y1), abs=0.001), \
        "the courtyard is the footprint's extent, as the placer assumes"


def test_din41612_silk_stops_at_the_laminate():
    """The housing overhangs the card edge by 7.44 mm; silk cannot print past the edge.

    The DigiKey model draws its silk box out to the mating face. The generated footprint clips it:
    at rotation 0 on the rear edge the laminate starts at local y = -edge_to_row_a, and every silk
    point must stay 0.15 mm behind that (the same margin the 12-port jack keeps at the front
    edge). F.Fab and the courtyard still reach the face -- they are not printed features, and the
    overhang tests in test_pcb.py measure the face off F.Fab."""
    S = footprint.DIN41612_C2_8609
    tree = sexp.parse(footprint.emit_din41612_c2())
    edge = -S["edge_to_row_a"]
    seen = 0
    for key in ("fp_line", "fp_rect", "fp_circle"):
        for g in sexp.find(tree, key):
            if sexp.find1(g, "layer")[1] not in ("F.SilkS", "B.SilkS"):
                continue
            seen += 1
            ys = [float(c[2]) for k in ("start", "end", "center") for c in sexp.find(g, k)]
            assert min(ys) >= edge + 0.15 - 1e-9, (key, min(ys))
    assert seen, "there is silkscreen to be wrong about"
    fab = _rect(tree, "F.Fab")
    assert fab[1] == pytest.approx(-S["face_to_row_a"], abs=0.05), "F.Fab still reaches the face"


# ---------------------------------------------------------------- Tag-Connect TC2050-IDC-NL
def test_tc2050_footprint_matches_the_tag_connect_drawing():
    """Every number is Tag-Connect's own (TC2050-IDC-NL_Datasheet_8.pdf, sheet 1) and the stock KiCad
    Connector footprint's: 0.031 in pads, 1.27 mm pitch, rows +/-0.635, three 0.039 in alignment
    holes, the plug head 0.49 x 0.265 in as the courtyard."""
    tree = sexp.parse(footprint.emit_tc2050_nl())
    pads = {p[1]: p for p in sexp.find(tree, "pad") if p[2] == "smd"}
    assert sorted(pads, key=int) == [str(i) for i in range(1, 11)], "ten contacts (pad 7 is the cable's key position, still copper)"
    xy = {n: (float(sexp.find1(p, "at")[1]), float(sexp.find1(p, "at")[2])) for n, p in pads.items()}
    # the U numbering: 1..5 along the +y row left to right, 10..6 along the -y row left to right
    for i in range(5):
        assert xy[str(i + 1)] == pytest.approx(((i - 2) * 1.27, 0.635))
        assert xy[str(10 - i)] == pytest.approx(((i - 2) * 1.27, -0.635))
    for p in pads.values():
        assert float(sexp.find1(p, "size")[1]) == pytest.approx(0.787, abs=0.001)    # 0.031 in
        assert [l for l in sexp.find1(p, "layers")[1:]] == ["F.Cu", "F.Mask"], "no paste, nothing on B.Cu"
    holes = [p for p in sexp.find(tree, "pad") if p[2] == "np_thru_hole"]
    assert sorted((float(sexp.find1(h, "at")[1]), float(sexp.find1(h, "at")[2])) for h in holes) == \
        pytest.approx(sorted([(-3.81, 0.0), (3.81, -1.016), (3.81, 1.016)]))
    assert all(float(sexp.find1(h, "drill")[1]) == pytest.approx(0.991, abs=0.001) for h in holes)   # 0.039 in
    attr = sexp.find1(tree, "attr")
    assert "exclude_from_bom" in attr[1:] and "exclude_from_pos_files" in attr[1:], "a footprint, not a part"
    from gen import board
    b = board.bbox(tree)
    assert (b[2] - b[0], b[3] - b[1]) == pytest.approx((12.446, 6.731), abs=0.001), "the plug head"
    # nothing on a bottom layer: the card is a single-sided load
    for node in sexp.walk(tree, "layer"):
        assert not node[1].startswith("B."), node
    # the same footprint every Tag-Connect user has: compare with KiCad's stock one when it is there
    stock = next(iter(Path("/nix/store").glob(
        "*kicad-footprints*/share/kicad/footprints/Connector.pretty/"
        "Tag-Connect_TC2050-IDC-NL_2x05_P1.27mm_Vertical.kicad_mod")), None)
    if stock is not None:
        st = {p[1]: (float(sexp.find1(p, "at")[1]), float(sexp.find1(p, "at")[2]))
              for p in sexp.find(sexp.parse(stock.read_text()), "pad") if p[1]}
        assert st == pytest.approx(xy)
