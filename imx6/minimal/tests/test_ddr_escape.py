"""DDR3 dog-bone pockets of U1/U2 stay free (card t_33f0ecc0, owner decision 2027-01-01).

U1/U2/U3 sit on B.Cu and their dog-bone vias go through the board, so a top-side part, track or via over a DRAM
ball's pocket (the four diagonal spots at +-0.4 mm) takes that ball's via spot. tools/place_ddr_escape.py moved the
owner-approved parts off the pockets; these tests hold the result on the committed board:

  * every approved part is on the top side, clear of every pocket of every DRAM ball, and no farther from its balls
    than the tool allows (the decaps keep a short path to their power balls, IMX6DQ6SDLHDG Table 2-6 / 2-6.3),
  * C98 / C102, which the tool cannot place, sit where `kopt place --decap` put them (kopt.toml [decap],
    tools/kopt/decap.edits.json): same checks, with the [decap] max_loop as their distance limit; C104 has no
    legal spot within that limit and is unmoved,
  * every non-DRAM pad of them is connected by copper of its own net,
  * every DRAM ball of U1/U2/U3 has a usable pocket (free, or holding a via of its own net),
  * the tool is idempotent on the committed board (running it again changes nothing),
plus unit tests of the tool's geometry helpers.
"""
import json
import math
import sys
import tomllib
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'tools'))
pcbnew = pytest.importorskip('pcbnew')
import place_ddr_escape as pde  # noqa: E402

BOARD = HERE.parent / 'rex.kicad_pcb'
DECAP_CFG = tomllib.loads((HERE.parent / 'kopt.toml').read_text())['decap']
DECAP_EDITS = json.loads((HERE.parent / 'tools' / 'kopt' / 'decap.edits.json').read_text())

# distance (mm) of each part's non-GND pad to its host balls of the same net, measured on the board before the move
# (imx6-route 4c26853, tools/place_ddr_escape.py rail_distance)
BEFORE_MM = {'C98': 5.43, 'C102': 4.55, 'C104': 5.91, 'C113': 7.25, 'C115': 5.85, 'C116': 6.79, 'C159': 0.35,
             'C170': 0.10, 'C19': 0.02, 'C24': 0.90, 'C25': 0.18, 'C29': 0.12, 'R3': 0.32, 'R7': 0.06}


@pytest.fixture(scope='module')
def board():
    return pcbnew.LoadBoard(str(BOARD))


def _pad_point_dist(p, x, y):
    x0, y0, x1, y1 = pde.pad_rect(p)
    dx = max(x0 - x, 0, x - x1)
    dy = max(y0 - y, 0, y - y1)
    return math.hypot(dx, dy)


def test_no_via_in_moved_pads(board):
    """0 via-in-pad on the moved parts: every via hole stays VIP_GAP outside their pads"""
    vias = [t for t in board.GetTracks() if t.Type() == pcbnew.PCB_VIA_T]
    bad = []
    for ref in PLACED:
        for p in board.FindFootprintByReference(ref).Pads():
            for v in vias:
                d = _pad_point_dist(p, pde.mm(v.GetX()), pde.mm(v.GetY()))
                if d < pde.mm(v.GetDrillValue()) / 2 + pde.VIP_GAP - 0.02:
                    bad.append(f'{ref}.{p.GetNumber()} via {pde.short(v.GetNetname())} {d:.2f} mm')
    assert not bad, bad


def test_parts_are_the_owner_list():
    assert sorted(pde.PARTS) == sorted(BEFORE_MM)
    assert sorted(pde.ORDER) == sorted(pde.PARTS)


MOVED = [r for r in pde.PARTS if r not in pde.KEEP]


KOPT_MOVED = sorted(m['ref'] for m in DECAP_EDITS['moves'])     # the [decap] parts kopt found a legal spot for
UNPLACED = {'C104': (102.5, 107.5)}                             # ... and the one it did not: it stays where it was
PLACED = MOVED + KOPT_MOVED


def test_kopt_decap_config_names_the_kept_parts():
    """the parts the tool cannot place (pde.KEEP) are approved ones, and exactly the [decap] parts of kopt.toml;
    kopt moved all of them but C104 (no legal spot within max_loop: docs/ddr3-routing.md)"""
    assert set(pde.KEEP) <= set(pde.PARTS)
    assert sorted(DECAP_CFG['parts'].split('|')) == sorted(pde.KEEP)
    assert DECAP_CFG['ic'] == 'U1'
    assert sorted(KOPT_MOVED + list(UNPLACED)) == sorted(pde.KEEP)


@pytest.mark.parametrize('ref', KOPT_MOVED)
def test_kopt_decap_is_where_kopt_put_it(board, ref):
    """the committed board carries the recorded `kopt place --decap` edit: position, and no side change"""
    m = next(m for m in DECAP_EDITS['moves'] if m['ref'] == ref)
    f = board.FindFootprintByReference(ref)
    assert m['side'] == 'F'
    assert (round(pde.mm(f.GetX()), 3), round(pde.mm(f.GetY()), 3)) == (m['x'], m['y']), ref


@pytest.mark.parametrize('ref', sorted(UNPLACED))
def test_unplaced_decap_is_unmoved(board, ref):
    f = board.FindFootprintByReference(ref)
    assert (round(pde.mm(f.GetX()), 2), round(pde.mm(f.GetY()), 2)) == UNPLACED[ref], ref


@pytest.mark.parametrize('ref', KOPT_MOVED)
def test_kopt_decap_within_the_loop_limit(board, ref):
    """rail pad to the nearest VDD_ARM_CAP ball stays within kopt.toml [decap] max_loop"""
    d = pde.rail_distance(board, ref)
    assert d <= DECAP_CFG['max_loop'] + 1e-6, f'{ref}: {d:.2f} mm from its balls, limit {DECAP_CFG["max_loop"]} mm'


def test_kopt_decap_new_vias_are_through_and_tented(board):
    """every via of the recorded edit is on the board as a tented through via of the economy geometry"""
    want = [(n, v) for n, r in DECAP_EDITS['routes'].items() for v in r['vias']]
    assert want
    vias = [t for t in board.GetTracks() if t.Type() == pcbnew.PCB_VIA_T]
    for net, w in want:
        hit = [v for v in vias if v.GetNetname() == net
               and math.hypot(pde.mm(v.GetX()) - w['xy'][0], pde.mm(v.GetY()) - w['xy'][1]) < 1e-3]
        assert len(hit) == 1, f'{net} via at {w["xy"]}: {len(hit)} on the board'
        v = hit[0]
        assert v.GetViaType() == pcbnew.VIATYPE_THROUGH
        assert pde.mm(v.GetDrillValue()) >= 0.30 - 1e-6 and pde.mm(v.GetWidth(pcbnew.F_Cu)) >= 0.40 - 1e-6
        assert v.GetFrontTentingMode() == pcbnew.TENTING_MODE_TENTED
        assert v.GetBackTentingMode() == pcbnew.TENTING_MODE_TENTED


@pytest.mark.parametrize('ref', pde.PARTS)
def test_part_on_top(board, ref):
    f = board.FindFootprintByReference(ref)
    assert f is not None, ref
    assert not f.IsFlipped(), f'{ref} is on B.Cu: only U1/U2/U3 are hand-fitted on the bottom'


@pytest.mark.parametrize('ref', PLACED)
def test_part_clear_of_pockets(board, ref):
    f = board.FindFootprintByReference(ref)
    pockets = pde.pocket_points(pde.dram_balls(board))
    bad = []
    for p in f.Pads():
        for x, y in pockets:
            d = _pad_point_dist(p, x, y)
            if d < pde.POCKET_R - 1e-6:
                bad.append(f'{ref}.{p.GetNumber()} {d:.3f} mm from pocket ({x:.2f}, {y:.2f})')
    assert not bad, f'pads over DRAM dog-bone pockets (need >= {pde.POCKET_R} mm): {bad[:6]}'


@pytest.mark.parametrize('ref', MOVED)
def test_part_near_its_balls(board, ref):
    d = pde.rail_distance(board, ref)
    lim = max(BEFORE_MM[ref], pde.NEAR_MM) + pde.SLACK_MM
    assert d <= lim + 1e-6, f'{ref}: {d:.2f} mm from its balls, limit {lim:.2f} mm (was {BEFORE_MM[ref]} mm)'


@pytest.mark.parametrize('ref', PLACED)
def test_part_pads_connected(board, ref):
    """every non-DRAM pad of a moved part has a track end or via of its own net on it (DRAM legs: the DDR router's
    job). This includes C98 / C102, which were partly unconnected before kopt placed them; C104 stays as it was."""
    f = board.FindFootprintByReference(ref)
    tracks = list(board.GetTracks())
    open_ = []
    for p in f.Pads():
        if pde.is_dram(p.GetNetname()):
            continue
        hit = any(t.GetNetCode() == p.GetNetCode() and (
            (t.Type() == pcbnew.PCB_VIA_T and p.HitTest(t.GetPosition())) or
            (t.Type() != pcbnew.PCB_VIA_T and t.GetLayer() == pcbnew.F_Cu and (p.HitTest(t.GetStart()) or p.HitTest(t.GetEnd()))))
            for t in tracks)
        if not hit:
            open_.append(f'{ref}.{p.GetNumber()} {pde.short(p.GetNetname())}')
    assert not open_, f'pads with no copper of their net: {open_}'


def test_every_dram_ball_has_a_pocket(board):
    """a DRAM ball can fan out: one of its 4 pockets is free of non-DRAM copper (pads, vias on any layer, F.Cu
    tracks) or already holds a via of its own net. Which DRAM net takes which pocket is the DDR router's choice,
    so other DRAM nets' copper does not count."""
    vias = [t for t in board.GetTracks() if t.Type() == pcbnew.PCB_VIA_T and not pde.is_dram(t.GetNetname())]
    own_vias = [t for t in board.GetTracks() if t.Type() == pcbnew.PCB_VIA_T and pde.is_dram(t.GetNetname())]
    ftracks = [t for t in board.GetTracks() if t.Type() != pcbnew.PCB_VIA_T and t.GetLayer() == pcbnew.F_Cu
               and not pde.is_dram(t.GetNetname())]
    fpads = [p for f in board.GetFootprints() if not f.IsFlipped() for p in f.Pads()]
    bpads = [p for h in pde.DRAM_HOSTS if board.FindFootprintByReference(h) for p in board.FindFootprintByReference(h).Pads()]
    r_need = pde.VIA_R + 0.09          # a 0.40 via with JLC's 0.09 mm to foreign copper

    def seg_d(t, x, y):
        ax, ay, bx, by = (pde.mm(t.GetStart().x), pde.mm(t.GetStart().y), pde.mm(t.GetEnd().x), pde.mm(t.GetEnd().y))
        vx, vy = bx - ax, by - ay
        L2 = vx * vx + vy * vy or 1e-12
        u = max(0.0, min(1.0, ((x - ax) * vx + (y - ay) * vy) / L2))
        return math.hypot(x - ax - u * vx, y - ay - u * vy) - pde.mm(t.GetWidth()) / 2

    bad = []
    for h in pde.DRAM_HOSTS:
        u = board.FindFootprintByReference(h)
        for ball in u.Pads():
            net = ball.GetNetname()
            if not pde.is_dram(net):
                continue
            bx, by = pde.mm(ball.GetX()), pde.mm(ball.GetY())
            ok = False
            for x, y in pde.pocket_points([(bx, by)]):
                own = [v for v in own_vias if v.GetNetname() == net and math.hypot(pde.mm(v.GetX()) - x, pde.mm(v.GetY()) - y) < 0.05]
                if own:
                    ok = True
                    break
                if any(v.GetNetname() != net and math.hypot(pde.mm(v.GetX()) - x, pde.mm(v.GetY()) - y)
                       < r_need + pde.mm(v.GetWidth(pcbnew.F_Cu)) / 2 for v in vias):
                    continue
                if any(t.GetNetname() != net and seg_d(t, x, y) < r_need for t in ftracks):
                    continue
                if any(not pde.is_dram(p.GetNetname()) and _pad_point_dist(p, x, y) < r_need for p in fpads + bpads):
                    continue
                ok = True
                break
            if not ok:
                bad.append(f'{h}.{ball.GetNumber()} {pde.short(net)}')
    assert not bad, f'{len(bad)} DRAM balls without a usable dog-bone pocket: {bad[:12]}'


def test_tool_is_idempotent():
    """on the committed board the placement step moves nothing (the stray nets were re-routed by kopt after the
    DRAM nets and may cross the escape area between the DRAM tracks; their pocket use is held by
    test_every_dram_ball_has_a_pocket)"""
    b = pcbnew.LoadBoard(str(BOARD))
    rep = pde.run(b, {})
    assert rep['placed'] == [], f'the tool would move parts again: {[p["ref"] for p in rep["placed"]]}'
    assert not any(rep['ripped_part_tracks'].values()), rep['ripped_part_tracks']


# ----------------------------------------------------------------------------------------------- unit tests
def test_pocket_points():
    pts = pde.pocket_points([(1.0, 2.0)])
    assert sorted(pts) == sorted([(0.6, 1.6), (0.6, 2.4), (1.4, 1.6), (1.4, 2.4)])


def test_raster_queries():
    r = pde.Raster(0, 0, 10, 10)
    m = r.empty()
    r.disk(m, 5, 5, 1.0)
    assert r.hit_disk(m, 6.4, 5, 0.5)
    assert not r.hit_disk(m, 7.0, 5, 0.5)
    assert r.hit_box(m, 4.9, 4.9, 5.1, 5.1)
    assert not r.hit_box(m, 8, 8, 9, 9)
    assert r.hit_box(m, -1, 0, 1, 1), 'outside the raster counts as a hit'
    assert r.hit_seg(m, 0, 5, 10, 5, 0.1)
    assert not r.hit_seg(m, 0, 8, 10, 8, 0.1)
    k = pde.keepout_mask(r, [(5.0, 5.0)])
    assert r.hit_disk(k, 5.4, 5.4, 0.05) and not r.hit_disk(k, 5.0, 5.0, 0.05)


def test_rotation_helpers():
    assert all(abs(a - b) < 1e-9 for a, b in zip(pde.rot(1, 0, 90), (0, -1)))
    assert all(abs(a - b) < 1e-9 for a, b in zip(pde.rot_box((-1, -0.5, 1, 0.5), 90), (-0.5, -1, 0.5, 1)))


def test_stub_geometry():
    sx, sy, tx, ty = pde.clip_out(0, 0, 2, 0, (-0.3, -0.3, 0.3, 0.3))
    assert 0.3 < sx <= 0.36 and sy == 0 and (tx, ty) == (2, 0)
    assert pde.seg_hits_box(0, 0, 2, 0, 0.1, (0.9, 0.05, 1.1, 0.2))
    assert not pde.seg_hits_box(0, 0, 2, 0, 0.1, (0.9, 0.2, 1.1, 0.4))
    assert pde.in_boxes(1, 1, [(0, 0, 2, 2)]) and not pde.in_boxes(3, 1, [(0, 0, 2, 2)])
    assert pde.seg_in_boxes(-1, 1, 3, 1, [(0, 0, 2, 2)]) and not pde.seg_in_boxes(-1, 3, 3, 3, [(0, 0, 2, 2)])


def test_is_dram():
    assert pde.is_dram('/CPU-DDR3, DDR3 MEM/DRAM_A4')
    assert not pde.is_dram('/CPU-DDR3, DDR3 MEM/DRAM0_ZQ')
    assert not pde.is_dram('+DDR_VREF')
    assert not pde.is_dram('GND')
