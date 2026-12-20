"""The single-sided BGA fan-out (gen.fanout) and the JLCPCB standard-via policy (tools/via_policy.py)."""

from pathlib import Path

import pytest

import via_policy
from gen import balls as B, board, fanout, footprint, sexp

ROOT = Path(__file__).resolve().parents[1]
PCB = ROOT / "kicad/imx8nano.kicad_pcb"


@pytest.fixture(scope="module")
def tree():
    return sexp.parse(PCB.read_text())


def _u1_balls(tree):
    for f in sexp.find(tree, "footprint"):
        if next(p[2] for p in sexp.find(f, "property") if p[1] == "Reference") == "U1":
            return {p[1]: (sexp.find1(p, "net") or [0, 0, ""])[2] for p in sexp.find(f, "pad")}, f
    raise AssertionError("no U1")


# ---------------------------------------------------------------- geometry
def test_the_site_geometry_meets_the_jlc_numbers():
    """0.40 / 0.20 via on a site between four 0.31 lands at 0.65 pitch (docs/stackup.md "Vias")."""
    g = fanout.geometry_margins()
    assert fanout.LAND == footprint.PAD_DIA
    assert (fanout.VIA_DIA, fanout.VIA_DRILL) == (board.VIA_DIA, board.VIA_DRILL) == (0.4, 0.2)
    assert g["site_to_ball"] == pytest.approx(0.4596, abs=1e-4)
    assert g["via_to_land"] >= board.BGA_FIELD_CLEARANCE  # 0.1046 >= 0.10 (JLC BGA row)
    assert g["hole_to_land"] >= fanout.HOLE_TO_COPPER  # 0.2046 >= 0.20 (JLC hole-to-track)
    assert g["ring"] == pytest.approx(0.10)
    assert footprint.PAD_DIA == 0.31
    # the land is the LARGEST on a 0.01 mm step that keeps 0.10: 0.32 would leave 0.0996
    assert g["site_to_ball"] - fanout.VIA_DIA / 2 - (footprint.PAD_DIA + 0.01) / 2 < board.BGA_FIELD_CLEARANCE
    assert g["via_to_via_orth"] < fanout.TRACK + 2 * fanout.CLEARANCE  # no track between those
    assert g["via_to_via_diag"] >= fanout.TRACK + 2 * fanout.CLEARANCE  # one track between those


def test_the_board_rules_are_the_no_surcharge_via():
    pj = board.project_json()
    rules = pj["board"]["design_settings"]["rules"]
    assert rules["min_via_diameter"] == 0.4 and rules["min_through_hole_diameter"] == 0.2
    assert rules["min_via_annular_width"] == pytest.approx(0.10)
    for c in pj["net_settings"]["classes"]:
        assert c["via_diameter"] >= 0.4 and c["via_drill"] >= 0.2, c["name"]
        assert c["via_diameter"] - c["via_drill"] >= 2 * 0.10 - 1e-9, c["name"]
    # the Power class keeps the larger via (24 V rails, current), the others use the standard one
    vias = {c["name"]: (c["via_diameter"], c["via_drill"]) for c in pj["net_settings"]["classes"]}
    assert vias["Power"] == (0.6, 0.3)
    assert vias["Default"] == vias["Eth"] == vias["USB"] == (0.4, 0.2)


# ---------------------------------------------------------------- the escape model
def _plan(nets):
    """A plan over the full 14 x 14 grid; balls not in `nets` are unconnected."""
    return fanout.Plan({b: nets.get(b, "") for b in B.full_grid()})


def test_an_outer_ring_ball_escapes_on_f_cu():
    p = _plan({"A5": "SIG"})
    p.kind = {b: "nc" for b in p.net}
    p.kind["A5"] = "top"
    e = p.escape()
    assert e == {"demand": 1, "escaped": 1, "per_layer": {"F.Cu": 1, "In2.Cu": 0, "B.Cu": 0}, "stuck": []}


def test_a_via_walled_in_by_orthogonal_neighbours_is_stuck():
    """Eight foreign vias round a signal via's site: orthogonal neighbours 0.65 apart leave 0.20 mm,
    no track, on every layer -- the model must say stuck, not escaped."""
    p = _plan({"G7": "SIG"})
    p.kind = {b: "nc" for b in p.net}
    p.kind["G7"], p.via_of["G7"] = "via", (6, 6)
    p.site_net[(6, 6)] = "SIG"
    for di in (-1, 0, 1):
        for dj in (-1, 0, 1):
            if di or dj:
                p.site_net[(6 + di, 6 + dj)] = "GND"
    assert p.escape()["stuck"] == ["G7"]
    # open the north neighbour: the escape runs between (5,5) and (5,7), two sites apart, whose gap
    # (2 x 0.65 - 0.40 - 0.10) takes tracks
    del p.site_net[(5, 6)]
    assert p.escape()["escaped"] == 1


def test_site_rules_keep_3v3_out_of_the_soc_island():
    inside = (fanout.SOC_ROWS[0], fanout.SOC_COLS[0] + 5)
    assert not fanout.site_allowed(inside, "VDD_3V3")
    assert fanout.site_allowed(inside, "VDD_SOC")
    assert not fanout.site_allowed((0, 0), "VDD_SOC")  # SOC vias stay on the island
    assert not fanout.site_allowed((fanout.SOC_SPINE, 0), "FLASH_D0")  # the spine is SOC only
    assert fanout.site_allowed((fanout.SOC_ROWS[0], 0), "FLASH_D0")


# ---------------------------------------------------------------- the cached plan and the board
def test_the_cached_plan_matches_the_board_and_escapes_every_signal_ball(tree):
    """data/u1_fanout.csv is for these nets (load raises otherwise) and every one of the 196 balls
    has a fan-out: all signal balls escape on F.Cu / In2 / B.Cu, every plane ball has a via."""
    balls, _f = _u1_balls(tree)
    assert len(balls) == 196
    plan = fanout.load(balls)
    e = plan.escape()
    assert e["escaped"] == e["demand"] == 134, e
    assert e["stuck"] == []
    for b, net in balls.items():
        cls = fanout.classify(net)
        if cls == "plane":
            assert plan.kind[b] == "plane" and b in plan.via_of, b
        elif cls == "signal":
            assert plan.kind[b] in ("top", "via"), b
        else:
            assert plan.kind[b] == "nc", b
    for s, net in plan.site_net.items():
        assert fanout.site_allowed(s, net), (s, net)
    users = {}
    for b, s in plan.via_of.items():
        users.setdefault(fanout.via_site(b, s), set()).add(plan.net[b])
    assert all(len(n) == 1 for n in users.values()), "two nets on one site"


def test_outer_two_rings_signal_balls_escape_on_f_cu_without_vias(tree):
    """Rings 1-2 (0-based 0 and 1) signal balls escape on F.Cu with no interior via in the ball
    field; `options` enforces the rule so local search cannot move them onto a via."""
    balls, _f = _u1_balls(tree)
    plan = fanout.load(balls)
    outer_sigs = [
        b
        for b, net in balls.items()
        if fanout.classify(net) == "signal" and fanout.ball_ring(*B.split_ball(b)) < fanout.TOP_RINGS
    ]
    assert len(outer_sigs) == 69
    for b in outer_sigs:
        assert plan.kind[b] == "top", (b, plan.kind[b])
        assert b not in plan.via_of, (b, plan.via_of.get(b))
        assert fanout.options(plan, b) == [("top",)], (b, fanout.options(plan, b))


def test_ring_one_plane_balls_use_outside_vias_without_blocking_lanes(tree):
    """Ring-1 (0-based ring 0) plane balls escape via short F.Cu stubs to sites just outside the
    ball field, keeping the outer ring's interior sites free for F.Cu escape lanes."""
    import math

    balls, _f = _u1_balls(tree)
    plan = fanout.load(balls)
    ring0_planes = [
        b
        for b, net in balls.items()
        if fanout.classify(net) == "plane" and fanout.ball_ring(*B.split_ball(b)) == 0
    ]
    assert len(ring0_planes) == 8
    for b in ring0_planes:
        v = plan.via_of[b]
        assert v[0] == "out", (b, v)
        s = fanout.via_site(b, v)
        assert not (0 <= s[0] < fanout.N - 1 and 0 <= s[1] < fanout.N - 1), (b, s)
        assert fanout.site_allowed(s, balls[b]), (b, s)
        vx, vy = fanout.site_xy(*s)
        assert max(abs(vx), abs(vy)) <= 5.5 - fanout.VIA_DIA / 2, (b, (vx, vy))
        min_d = min(math.dist((vx, vy), B.ball_xy(ob, fanout.PITCH)) for ob in balls)
        assert min_d - fanout.VIA_DIA / 2 - fanout.LAND / 2 >= board.BGA_FIELD_CLEARANCE, (b, min_d)
    assert fanout.planes_connected(plan)


def test_planes_connected_detects_walled_in_3v3_via():
    """A VDD_3V3 via directly below the VDD_SOC island walled in by foreign vias is rejected."""
    p = _plan({})
    p.site_net[(8, 3)] = "VDD_3V3"
    assert fanout.planes_connected(p)
    for s in ((8, 2), (9, 2), (9, 3), (9, 4), (8, 4)):
        p.site_net[s] = "SIG"
    assert not fanout.planes_connected(p)


def test_the_board_carries_exactly_the_planned_fanout(tree):
    """Inside U1's courtyard the board's vias and stubs are exactly the plan's, on the right nets
    (the plane-pad vias of the other parts are all outside it)."""
    balls, f = _u1_balls(tree)
    plan = fanout.load(balls)
    at = sexp.find1(f, "at")
    X, Y = float(at[1]), float(at[2])
    half = 5.5
    names = {n[1]: n[2] for n in sexp.find(tree, "net")}

    def local(node, key="at"):
        p = sexp.find1(node, key)
        return float(p[1]) - X, float(p[2]) - Y

    vias = sorted(
        (names[sexp.find1(v, "net")[1]], round(local(v)[0], 4), round(local(v)[1], 4))
        for v in sexp.find(tree, "via")
        if max(abs(c) for c in local(v)) <= half
    )
    want = sorted((n, round(x, 4), round(y, 4)) for k, n, (x, y) in plan.copper() if k == "via")
    assert vias == want
    segs = [
        sg
        for sg in sexp.find(tree, "segment")
        if max(abs(c) for c in local(sg, "start") + local(sg, "end")) <= half
    ]
    assert len(segs) == sum(1 for k, *_ in plan.copper() if k == "stub")
    for sg in segs:
        assert sexp.find1(sg, "layer")[1] == "F.Cu"
        assert float(sexp.find1(sg, "width")[1]) == pytest.approx(fanout.STUB_W)


# The one plane pad the generator cannot give a via of its own: the KSZ8081's exposed pad (GND),
# fenced in by its 32 pins at 0.5 mm pitch (0.25 mm gaps take no 0.1 mm track at 0.1 clearance).
# It is left to the router, and tools/via_out_of_pad.py keeps any via it gets out of the pad.
PLANE_PAD_EXCEPTIONS = {("U2", "33")}


def test_every_plane_pad_has_its_own_via_beside_it(tree):
    """gen.board.plane_pad_vias: every SMD pad on GND / VDD_3V3 / VDD_SOC (U1's balls excepted,
    and pads whose footprint joins that net through a plated hole of its own) has an F.Cu stub from
    its centre to a through via of its net, outside every pad (the via policy holds that part)."""
    import math
    from gen import padvia

    bd = padvia.Board(tree)
    vias = {}
    for it in bd.items:
        if it.kind == "via":
            vias.setdefault(it.net, []).append(it.shape.a)
    stubs = {}
    for it in bd.items:
        if it.kind == "track" and "F.Cu" in it.layers:
            stubs.setdefault(it.net, []).append((it.shape.a, it.shape.b))
    by_ref = {}
    for pd in bd.pads:
        by_ref.setdefault(pd.ref, []).append(pd)
    checked, missing = 0, []
    for ref, pads in by_ref.items():
        if ref == "U1":
            continue
        tht = {p.net for p in pads if p.hole is not None}
        for pd in pads:
            if pd.net not in board.PLANE_PAD_NETS or pd.hole is not None or pd.net in tht:
                continue
            c = padvia.pad_center(pd)
            ok = any(
                math.dist(a, c) < 1e-3 and any(math.dist(b, v) < 1e-3 for v in vias.get(pd.net, ()))
                for a, b in stubs.get(pd.net, ())
            )
            checked += 1
            if not ok and (ref, pd.pad) not in PLANE_PAD_EXCEPTIONS:
                missing.append((ref, pd.pad, pd.net))
    assert checked > 300, checked
    assert missing == []


def test_inner_balls_go_down_to_their_planes_by_via(tree):
    """Every GND / VDD_3V3 / VDD_SOC ball has a via of its own net next to it."""
    balls, _f = _u1_balls(tree)
    plan = fanout.load(balls)
    for b, net in balls.items():
        if fanout.classify(net) != "plane":
            continue
        s = plan.via_of[b]
        if s[0] != "out":
            r, c = B.split_ball(b)
            assert s in plan._adjacent_sites(r, c), (b, s)
            assert plan.site_net[s] == net


# ---------------------------------------------------------------- via policy
def test_the_generated_board_obeys_the_via_policy():
    """No blind/buried/micro via, none under 0.40 / 0.20, none in a pad."""
    assert via_policy.check(PCB) == []


def test_the_via_policy_catches_each_violation(tmp_path):
    """The checker itself: one board per rule, each must be flagged."""
    base = PCB.read_text()
    tree = sexp.parse(base)
    (u1,) = [
        f
        for f in sexp.find(tree, "footprint")
        if next(p[2] for p in sexp.find(f, "property") if p[1] == "Reference") == "U1"
    ]
    at = sexp.find1(u1, "at")
    a1 = (float(at[1]) - 4.225, float(at[2]) - 4.225)  # land A1, board coordinates
    cases = {
        "in pad": f'(via (at {a1[0]} {a1[1]}) (size 0.4) (drill 0.2) (layers "F.Cu" "B.Cu") (net 0))',
        "small": '(via (at 70 50) (size 0.38) (drill 0.2) (layers "F.Cu" "B.Cu") (net 0))',
        "ring": '(via (at 70 50) (size 0.45) (drill 0.3) (layers "F.Cu" "B.Cu") (net 0))',
        "drill": '(via (at 70 50) (size 0.4) (drill 0.15) (layers "F.Cu" "B.Cu") (net 0))',
        "blind": '(via blind (at 70 50) (size 0.4) (drill 0.2) (layers "F.Cu" "In2.Cu") (net 0))',
        # the keyword alone must be enough, even with outer-pair layers
        "blind kw": '(via blind (at 70 50) (size 0.4) (drill 0.2) (layers "F.Cu" "B.Cu") (net 0))',
        "micro": '(via micro (at 70 50) (size 0.4) (drill 0.2) (layers "F.Cu" "In1.Cu") (net 0))',
    }
    for name, via in cases.items():
        p = tmp_path / f"{name.replace(' ', '_')}.kicad_pcb"
        p.write_text(base.rstrip().rstrip(")") + "\t" + via + "\n)\n")
        assert via_policy.check(p), name


def test_the_via_policy_reads_rotated_pads_in_their_own_frame(tmp_path):
    """A 2.0 x 0.4 rect pad on a footprint rotated 90: KiCad writes the pad's absolute angle (90),
    so the pad is long in board y. A via 0.8 mm off-centre in y is in the pad; the same offset in x
    is not. And a pad with no angle written is at 0, whatever the footprint's rotation."""

    def board_with(pad_at, via):
        return (
            '(kicad_pcb (version 20241229) (net 0 "")'
            ' (footprint "X" (layer "F.Cu") (at 50 50 90)'
            ' (property "Reference" "X1" (at 0 0 0) (layer "F.SilkS"))'
            f' (pad "1" smd rect (at {pad_at}) (size 2.0 0.4) (layers "F.Cu" "F.Mask")))'
            f" {via})"
        )

    def via(x, y):
        return f'(via (at {x} {y}) (size 0.4) (drill 0.2) (layers "F.Cu" "B.Cu") (net 0))'

    cases = {
        ("0 0 90", 50, 50.8): True,
        ("0 0 90", 50.8, 50): False,
        ("0 0", 50.8, 50): True,
        ("0 0", 50, 50.8): False,
    }
    for (pad_at, x, y), inside in cases.items():
        p = tmp_path / "r.kicad_pcb"
        p.write_text(board_with(pad_at, via(x, y)))
        assert bool(via_policy.check(p)) == inside, (pad_at, x, y)


# ---------------------------------------------------------------- the post-route legaliser
def _mini(extra):
    return sexp.parse(
        '(kicad_pcb (version 20241229) (net 0 "") (net 1 "GND") (net 2 "SIG")'
        ' (gr_rect (start 40 40) (end 60 60) (layer "Edge.Cuts"))'
        ' (footprint "C" (layer "F.Cu") (at 50 50)'
        '  (property "Reference" "C1" (at 0 0 0) (layer "F.SilkS"))'
        '  (pad "1" smd roundrect (at -0.48 0) (size 0.56 0.62) (layers "F.Cu" "F.Mask") (net 2 "SIG"))'
        '  (pad "2" smd roundrect (at 0.48 0) (size 0.56 0.62) (layers "F.Cu" "F.Mask") (net 1 "GND")))'
        ' (via (at 50.48 50) (size 0.4) (drill 0.2) (layers "F.Cu" "B.Cu") (net 1))'
        f" {extra})"
    )


def test_the_legaliser_moves_a_via_out_of_its_pad_with_a_stub(tmp_path):
    from gen import padvia

    t = _mini("")
    rep = padvia.legalise(t)
    assert (rep["in_pad"], rep["moved"], rep["removed"]) == (1, 1, [])
    (v,) = sexp.find(t, "via")
    p = (float(sexp.find1(v, "at")[1]), float(sexp.find1(v, "at")[2]))
    assert not padvia.Board(t).pads_at(p)
    seg = sexp.find(t, "segment")[-1]
    assert (float(sexp.find1(seg, "start")[1]), float(sexp.find1(seg, "start")[2])) == pytest.approx(
        (50.48, 50)
    )
    assert (float(sexp.find1(seg, "end")[1]), float(sexp.find1(seg, "end")[2])) == pytest.approx(p)
    out = tmp_path / "m.kicad_pcb"
    out.write_text(board.dump(t) + "\n")
    assert via_policy.check(out) == []  # and the policy has nothing left to say


def test_the_legaliser_removes_a_via_it_cannot_seat_and_says_so():
    """A via whose every seat within MAX_STUB is blocked is removed (an unrouted pad), never kept
    in the pad: here a ring of SIG copper on B.Cu fences the whole search area."""
    from gen import padvia

    ring = " ".join(
        f"(segment (start {50.48 + 3 * dx} {50 + 3 * dy}) (end {50.48 + 3 * ex} {50 + 3 * ey})"
        f' (width 6) (layer "B.Cu") (net 2))'
        for (dx, dy), (ex, ey) in [
            ((-1, -1), (1, -1)),
            ((1, -1), (1, 1)),
            ((1, 1), (-1, 1)),
            ((-1, 1), (-1, -1)),
        ]
    )
    fill = '(segment (start 49 50) (end 52 50) (width 2.4) (layer "B.Cu") (net 2))'
    t = _mini(ring + " " + fill)
    rep = padvia.legalise(t)
    assert rep["in_pad"] == 1 and rep["moved"] == 0 and len(rep["removed"]) == 1
    assert sexp.find(t, "via") == []
