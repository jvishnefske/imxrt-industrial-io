"""Dog-bone fan-out of the RT1062 MAPBGA-196 with plain through vias, and its escape check.

The processor sits on F.Cu (single-sided load, docs/stackup.md "Single-sided load"), so every one
of its 196 balls has to leave the package from the top: on F.Cu itself, or down a through via to
In2 / B.Cu, or down a through via into its plane. This module decides which, emits the dog-bones
(a short pad -> via stub plus the via), and proves the plan can actually escape.

Geometry (all mm; docs/stackup.md "Vias" has the JLCPCB source of every number):

  pitch 0.65, NSMD land 0.31, via 0.40 pad / 0.20 drill (ring 0.10), track 0.10, clearance 0.10.

  A dog-bone via sits on a SITE: the centre of four balls, 0.65 / sqrt(2) = 0.4596 from each.
    via copper to the four lands     0.4596 - 0.200 - 0.155 = 0.1046   >= 0.10
    via hole to the four lands       0.4596 - 0.100 - 0.155 = 0.2046   >= 0.20 (JLC hole-to-track)
  There are 13 x 13 = 169 sites. Two vias on orthogonally adjacent sites leave 0.65 - 0.40 = 0.25
  of copper gap, which takes no track (0.10 + 2 x 0.10 = 0.30); two vias on diagonal sites leave
  0.919 - 0.40 = 0.519, which takes one.

Escape model. Each signal layer (F.Cu, In2.Cu, B.Cu) is a lattice at PITCH / 3 (see "the escape
lattice" below for the blocking radii); a track runs node to node orthogonally and a node carries one
track, so the model never puts two tracks closer than 0.20 mm centre to centre. Escape is then a
max-flow problem (every track goes to the same sink, the outside of the ball field), solved for all
three layers at once so that a via can use whichever of In2 / B.Cu has room. The lattice only
under-counts real copper, so a plan that escapes here has margin.

The site assignment is a seeded local search (`optimise`, about 30 s), so the plan is cached in
data/u1_fanout.csv (`python -m gen fanout`, `just fanout`) and `gen.board` reads it; `load` refuses
a cache whose nets no longer match the schematic, and tests/test_fanout.py re-runs the escape check
on the cached plan and on the generated board.
"""

import csv
from pathlib import Path

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import maximum_flow

from . import balls as B

PITCH = B.PITCH
N = B.NCOLS  # 14 x 14 balls
LAND = 0.31  # NSMD land; footprint.PAD_DIA
# 0.40 pad / 0.20 drill, ring 0.10: the owner's choice (2026-12-13). JLC's capability page puts a
# 0.20 mm hole with a pad under 0.45 mm in the "will cost more" small-via option; the surcharge is
# accepted knowingly and recorded in docs/stackup.md "Vias" and docs/economy-bom.md.
VIA_DIA, VIA_DRILL = 0.40, 0.20
TRACK, CLEARANCE = 0.10, 0.10
STUB_W = 0.10  # dog-bone stub width (the 0.10 BGA clearance leaves no wider neck)
HOLE_TO_COPPER = 0.20  # JLC "via hole to track"

CACHE = Path(__file__).resolve().parents[2] / "data" / "u1_fanout.csv"
TOP_RINGS = 2  # rings 0..TOP_RINGS-1 (outer two rows) signal balls escape on F.Cu
PLANE_NETS = ("GND", "VDD_3V3", "VDD_SOC")  # go down to In1/In4, In3 and the In3 island
SIGNAL_LAYERS = ("F.Cu", "In2.Cu", "B.Cu")

# The VDD_SOC island on In3 (gen.board.soc_island_rects). VDD_SOC is the RT1062's 1.1 V core rail,
# ten balls in a ring round the centre (F6-F9, G6, G9, H6, H9, J5, J9), and In3 is otherwise the
# 3V3 plane, so the island has to reach from those balls out of the field without enclosing a
# single 3V3 via (a 3V3 via inside the island has no 3V3 copper to land on). It is the band of sites
# rows SOC_ROWS from the left edge of the field to column SOC_COLS[1]; every SOC ball has an
# adjacent site in it, no 3V3 via may use one, and the middle row SOC_SPINE is kept for VDD_SOC
# alone from the field edge to SOC_SPINE_COLS[1], so the island stays one piece under the via
# knock-outs: foreign vias on the rows either side leave 2 x 0.65 - 2 x (0.20 + 0.10) = 0.70 mm
# of fill (BGA-field plane clearance 0.10), above the 0.25 mm minimum width.
SOC_NET = "VDD_SOC"
SOC_ROWS, SOC_COLS = (5, 7), (0, 7)
SOC_SPINE, SOC_SPINE_COLS = 6, (0, 4)


def site_allowed(s, net):
    """May a via of `net` stand on site s = (row, col)?"""
    in_island = SOC_ROWS[0] <= s[0] <= SOC_ROWS[1] and SOC_COLS[0] <= s[1] <= SOC_COLS[1]
    if in_island and net == "VDD_3V3":
        return False
    if net == SOC_NET and not in_island:
        return False
    if s[0] == SOC_SPINE and SOC_SPINE_COLS[0] <= s[1] <= SOC_SPINE_COLS[1] and net != SOC_NET:
        return False
    return True


INNER = ("In2.Cu", "B.Cu")


def site_xy(i, j):
    """Package-frame (x, y) of site (i, j): the centre of balls (i, j), (i, j+1), (i+1, j), (i+1, j+1)
    with i the row and j the column (0-based, as balls.split_ball returns them)."""
    return (j + 0.5 - (N - 1) / 2) * PITCH, (i + 0.5 - (N - 1) / 2) * PITCH


def ball_ring(r, c):
    return min(r, c, N - 1 - r, N - 1 - c)


def via_site(ball, via):
    """Map any via_of entry -- interior (i, j) or outside ("out", dx, dy) -- to its unique site
    coordinate (i, j) in [-1..N-1] x [-1..N-1], where site_xy(i, j) is the exact via centre."""
    if via[0] == "out":
        r, c = B.split_ball(ball)
        return (r - 1 if via[2] < 0 else r, c - 1 if via[1] < 0 else c)
    return via


def outside_vias(r, c):
    """All ("out", dx, dy) adjacent to a ring-0 ball (r, c) whose site lies outside the ball field."""
    out = []
    for dy, i in ((-1, r - 1), (1, r)):
        for dx, j in ((-1, c - 1), (1, c)):
            if not (0 <= i < N - 1 and 0 <= j < N - 1):
                out.append((("out", dx, dy), (i, j)))
    return out


def geometry_margins():
    """The clearances the site geometry gives, for the docs and the tests."""
    d = PITCH / 2**0.5
    return {
        "site_to_ball": d,
        "via_to_land": d - VIA_DIA / 2 - LAND / 2,
        "hole_to_land": d - VIA_DRILL / 2 - LAND / 2,
        "via_to_via_orth": PITCH - VIA_DIA,
        "via_to_via_diag": 2**0.5 * PITCH - VIA_DIA,
        "ring": (VIA_DIA - VIA_DRILL) / 2,
        "land_gap": PITCH - LAND,
    }


def classify(net):
    if not net or net.startswith("unconnected") or net == "NC":
        return "nc"
    return "plane" if net in PLANE_NETS else "signal"


class Plan:
    """balls: {ball: net}. After `solve`: kind[ball] in {"top", "via", "plane", "nc"},
    via_of[ball] = site (i, j) or ("out", dx, dy) for a corner via outside the field,
    site_net[site] = net."""

    def __init__(self, balls):
        self.net = dict(balls)
        self.kind, self.via_of, self.site_net = {}, {}, {}

    # ---------------------------------------------------------------- via assignment
    def _adjacent_sites(self, r, c):
        out = []
        for i in (r - 1, r):
            for j in (c - 1, c):
                if 0 <= i < N - 1 and 0 <= j < N - 1:
                    out.append((i, j))
        return out

    def solve(self, top_rings=TOP_RINGS):
        """Rings 0 .. top_rings-1 signal balls escape on F.Cu (no interior via in the ball field);
        deeper signal balls take a via. Ring-0 plane balls use a short F.Cu stub to a via just
        outside the ball field so they do not block outer escape lanes; deeper plane balls take an
        interior via (shared with a same-net neighbour where one already stands). Sites are chosen
        outermost-first for signals -- the via then has the shortest way out -- and innermost-first
        for planes, so the plane vias stay out of the signal channels."""
        cells = {}
        by_rc = {}
        for b, n in self.net.items():
            r, c = B.split_ball(b)
            cells[b] = (r, c, ball_ring(r, c), classify(n))
            by_rc[(r, c)] = cells[b][3]
        for b, (r, c, k, cls) in cells.items():
            if cls == "nc":
                self.kind[b] = "nc"
            elif cls == "signal" and k < top_rings:
                self.kind[b] = "top"
        mid = (N - 2) / 2

        def outwardness(s):
            return max(abs(s[0] - mid), abs(s[1] - mid))

        def site_signal_neighbours(s):
            return sum(1 for dr in (0, 1) for dc in (0, 1) if by_rc.get((s[0] + dr, s[1] + dc)) == "signal")

        # Plane balls first, innermost rings first: they share vias and sit deep, where no
        # signal channel is needed any more. Ring-0 plane balls go just outside the ball field so
        # their dog-bones never block an outer-ring F.Cu lane (corners take their outer diagonal;
        # edge balls pick the outside site bordering the fewest signal balls).
        out_net = {}
        planes = sorted(
            (b for b, v in cells.items() if v[3] == "plane"), key=lambda b: (-cells[b][2], B.split_ball(b))
        )
        for b in planes:
            r, c, k, _ = cells[b]
            if k == 0:
                if (r, c) in ((0, 0), (0, N - 1), (N - 1, 0), (N - 1, N - 1)):
                    v = ("out", -1 if c == 0 else 1, -1 if r == 0 else 1)
                    s = via_site(b, v)
                    self.kind[b], self.via_of[b], out_net[s] = "plane", v, self.net[b]
                    continue
                o_cands = [
                    (v, s)
                    for v, s in outside_vias(r, c)
                    if site_allowed(s, self.net[b]) and out_net.get(s) in (None, self.net[b])
                ]
                if o_cands:
                    v, s = min(o_cands, key=lambda vs: (site_signal_neighbours(vs[1]), vs[1]))
                    self.kind[b], self.via_of[b], out_net[s] = "plane", v, self.net[b]
                    continue
            adj = self._adjacent_sites(r, c)
            share = [s for s in adj if self.site_net.get(s) == self.net[b]]
            free = [s for s in adj if s not in self.site_net and site_allowed(s, self.net[b])]
            if share:
                s = share[0]
            elif free:
                s = min(free, key=lambda s: (outwardness(s), s))
            else:
                raise RuntimeError(f"no site for plane ball {b}")
            self.kind[b], self.via_of[b], self.site_net[s] = "plane", s, self.net[b]
        sigs = sorted(
            (b for b, v in cells.items() if v[3] == "signal" and b not in self.kind),
            key=lambda b: (cells[b][2], B.split_ball(b)),
        )
        for b in sigs:
            r, c, k, _ = cells[b]
            free = [
                s
                for s in self._adjacent_sites(r, c)
                if s not in self.site_net and site_allowed(s, self.net[b])
            ]
            if not free:
                self.kind[b] = "top"  # no site left: try F.Cu; `optimise` moves it if stuck
                continue
            s = max(free, key=lambda s: (outwardness(s), s))
            self.kind[b], self.via_of[b], self.site_net[s] = "via", s, self.net[b]
        return self

    # ---------------------------------------------------------------- escape check
    def escape(self):
        """Max-flow escape over the three signal layers (see the module docstring). Returns
        {"demand": n, "escaped": m, "per_layer": {layer: tracks}, "stuck": [balls]}."""
        return escape(self)

    # ---------------------------------------------------------------- copper
    def copper(self):
        """[(kind, net, data)] in package frame: ("via", net, (x, y)) and
        ("stub", net, ((x0, y0), (x1, y1)))."""
        out, done = [], set()
        for b, kd in sorted(self.kind.items()):
            if kd not in ("via", "plane"):
                continue
            bx, by = B.ball_xy(b, PITCH)
            s = self.via_of[b]
            if s[0] == "out":
                vx, vy = bx + s[1] * PITCH / 2, by + s[2] * PITCH / 2
                key = (round(vx, 4), round(vy, 4))
            else:
                vx, vy = site_xy(*s)
                key = s
            if key not in done:
                done.add(key)
                out.append(("via", self.net[b], (vx, vy)))
            out.append(("stub", self.net[b], ((bx, by), (vx, vy))))
        return out


def options(plan, b, top_rings=TOP_RINGS):
    """Every legal fan-out of ball `b` given the other balls' current sites: ("top",) for a
    signal ball, ("site", s) for a free adjacent site or a plane site of the same net, and
    ("out", dx, dy) for a ring-0 plane ball's outside site. Signal balls in rings 0..top_rings-1
    escape on F.Cu only (no via in the ball field)."""
    r, c = B.split_ball(b)
    cls = classify(plan.net[b])
    if cls == "signal" and ball_ring(r, c) < top_rings:
        return [("top",)]
    out = [("top",)] if cls == "signal" else []
    mine = plan.via_of.get(b)
    if cls == "plane" and ball_ring(r, c) == 0:
        out_holders = {
            via_site(ob, ov): plan.net[ob] for ob, ov in plan.via_of.items() if ob != b and ov[0] == "out"
        }
        for v, s in outside_vias(r, c):
            if site_allowed(s, plan.net[b]) and out_holders.get(s) in (None, plan.net[b]):
                out.append(v)
    for s in plan._adjacent_sites(r, c):
        holder = plan.site_net.get(s)
        if not site_allowed(s, plan.net[b]):
            continue
        if s == mine or holder is None or (cls == "plane" and holder == plan.net[b]):
            out.append(("site", s))
    return out


def _set(plan, b, opt):
    """Move ball `b` to option `opt`, keeping site_net consistent (a shared plane site is
    released only when its last ball leaves)."""
    old = plan.via_of.pop(b, None)
    if old is not None and len(old) == 2:
        if not any(plan.via_of.get(o) == old for o in plan.via_of):
            plan.site_net.pop(old, None)
    if opt[0] == "top":
        plan.kind[b] = "top"
    elif opt[0] == "out":
        plan.kind[b] = "plane"
        plan.via_of[b] = opt
    else:
        plan.kind[b] = "plane" if classify(plan.net[b]) == "plane" else "via"
        plan.via_of[b] = opt[1]
        plan.site_net[opt[1]] = plan.net[b]


def planes_connected(plan):
    """True if every interior plane via (GND, VDD_3V3, VDD_SOC) reaches the outside of the ball
    field on its plane through 8-connected non-foreign sites (two diagonal foreign vias leave
    0.919 - 0.40 - 2*0.10 = 0.319 mm > 0.25 mm min zone width, while a 4-connected ring of foreign
    vias walls a plane via off onto an isolated copper scrap)."""

    def in_soc(i, j):
        return SOC_ROWS[0] <= i <= SOC_ROWS[1] and SOC_COLS[0] <= j <= SOC_COLS[1]

    for net in PLANE_NETS:
        vias = [s for s, n in plan.site_net.items() if n == net]
        if not vias:
            continue

        def passable(i, j):
            if net == SOC_NET and not in_soc(i, j):
                return False
            if net == "VDD_3V3" and in_soc(i, j):
                return False
            holder = plan.site_net.get((i, j))
            return holder is None or holder == net

        # Seed from every passable boundary site (outside edge of the field; for VDD_SOC, left edge).
        seen = set()
        stack = []
        for i in range(N - 1):
            for j in range(N - 1):
                on_edge = (j == 0) if net == SOC_NET else (i in (0, N - 2) or j in (0, N - 2))
                if on_edge and passable(i, j):
                    seen.add((i, j))
                    stack.append((i, j))
        while stack:
            ci, cj = stack.pop()
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    if di == 0 and dj == 0:
                        continue
                    ni, nj = ci + di, cj + dj
                    if 0 <= ni < N - 1 and 0 <= nj < N - 1 and (ni, nj) not in seen and passable(ni, nj):
                        seen.add((ni, nj))
                        stack.append((ni, nj))
        if any(s not in seen for s in vias):
            return False
    return True


def optimise(plan, passes=40, seed=1, log=None):
    """Local search over the fan-out: for each ball in turn try every legal option; keep a move
    that escapes more balls, and take a sideways move (same count) with probability 1/2 so the
    search can walk across plateaus. The best plan seen is restored at the end. Deterministic for
    a given seed. Ring-0 plane balls with an outside via and ring 0..TOP_RINGS-1 signal balls are
    left alone unless they have another legal option."""
    import random

    rnd = random.Random(seed)

    def snap():
        return dict(plan.kind), dict(plan.via_of), dict(plan.site_net)

    def score():
        e = plan.escape()["escaped"]
        return (e, 1 if planes_connected(plan) else 0)

    e0 = plan.escape()
    demand = e0["demand"]
    cur_s = (e0["escaped"], 1 if planes_connected(plan) else 0)
    best_s, best_state = cur_s, snap()
    target_s = (demand, 1)
    movable = sorted(
        b
        for b, k in plan.kind.items()
        if k != "nc"
        and not (k == "plane" and plan.via_of[b][0] == "out")
        and not (k == "top" and ball_ring(*B.split_ball(b)) < TOP_RINGS)
    )
    for p in range(passes):
        order = movable[:]
        rnd.shuffle(order)
        for b in order:
            v = plan.via_of.get(b)
            cur = ("top",) if plan.kind[b] == "top" else (v if v[0] == "out" else ("site", v))
            opts = [o for o in options(plan, b) if o != cur]
            rnd.shuffle(opts)
            for opt in opts:
                _set(plan, b, opt)
                sc = score()
                if sc > cur_s or (sc == cur_s and rnd.random() < 0.5):
                    cur_s, cur = sc, opt
                    if sc > best_s:
                        best_s, best_state = sc, snap()
                    break
                _set(plan, b, cur)
            if best_s == target_s:
                break
        if log:
            log(f"pass {p}: escaped {cur_s[0]} planes_ok={cur_s[1]} (best {best_s})")
        if best_s == target_s:
            break
    plan.kind, plan.via_of, plan.site_net = best_state
    return best_s[0]


# ---------------------------------------------------------------- the escape lattice
# Spacing PITCH / 3 = 0.2167 mm, which is >= the 0.20 mm track pitch (0.10 + 0.10), so one track per
# lattice node never violates clearance between two parallel tracks. Sites sit on lattice points
# (3j, 3i); ball centres fall between points, at (3c - 1.5, 3r - 1.5). Blocking radii:
#   via   0.20 + 0.10 + 0.05 = 0.350 mm -> the 3 x 3 points around the site (0.306 at the corner;
#                                          the next ring, 0.433, is free)
#   land  0.155 + 0.10 + 0.05 = 0.305 mm -> the 2 x 2 points around the ball (0.153; the next,
#                                          0.342, is free), F.Cu only
# With these, two vias one site apart (0.65) leave no column free and two vias two sites apart
# leave three, which is exactly the copper arithmetic of the module docstring; the lattice only
# under-counts (tracks move orthogonally, so the one track a diagonal via pair admits is not used).
STEP = PITCH / 3
LO, HI = -4, 3 * (N - 2) + 4  # one site of room outside the field on every side
G = HI - LO + 1


def _grid(x, y):
    return (x - LO) * G + (y - LO)


def escape(plan):
    """Max-flow escape of `plan` (see Plan.escape)."""
    nl = len(SIGNAL_LAYERS)
    owner = np.full((nl, G, G), -1, dtype=np.int64)  # -1 free, >= 0 one owner, -2 two or more
    keys = {}

    def own(layer_idx, x, y, key):
        k = keys.setdefault(key, len(keys))
        xi, yi = x - LO, y - LO
        cur = owner[layer_idx, xi, yi]
        if cur == -1:
            owner[layer_idx, xi, yi] = k
        elif cur != k:
            owner[layer_idx, xi, yi] = -2

    for s in plan.site_net:
        if len(s) != 2:
            continue
        sx, sy = 3 * s[1], 3 * s[0]
        for layer_idx in range(nl):
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    own(layer_idx, sx + dx, sy + dy, ("via", s))
    for b in plan.net:
        r, c = B.split_ball(b)
        for x in (3 * c - 2, 3 * c - 1):
            for y in (3 * r - 2, 3 * r - 1):
                own(0, x, y, ("land", b))
    # A ring-0 plane ball's via sits outside the field on the adjacent site, 0.325 mm beyond the
    # land in x and y: lattice point (3c - 1.5 +/- 1.5, 3r - 1.5 +/- 1.5). It blocks its 3 x 3
    # points on every layer like any other via (some of them are boundary exits).
    for b, v in plan.via_of.items():
        if v[0] == "out":
            r, c = B.split_ball(b)
            vx, vy = int(3 * c - 1.5 + 1.5 * v[1]), int(3 * r - 1.5 + 1.5 * v[2])
            for layer_idx in range(nl):
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        own(layer_idx, vx + dx, vy + dy, ("via", ("out", vx, vy)))

    npl = G * G
    S = 2 * nl * npl
    T = S + 1
    srcs = sorted(b for b, k in plan.kind.items() if k in ("top", "via"))
    src_id = {b: T + 1 + i for i, b in enumerate(srcs)}
    n = T + 1 + len(srcs)
    rows, cols = [], []
    flat = owner.reshape(nl, npl)
    xs, ys = np.meshgrid(np.arange(G), np.arange(G), indexing="ij")
    xs, ys = xs.ravel(), ys.ravel()
    edge = (xs == 0) | (xs == G - 1) | (ys == 0) | (ys == G - 1)
    for layer_idx in range(nl):
        o = flat[layer_idx]
        base = layer_idx * npl
        idx = np.nonzero(o != -2)[0]
        rows.append(2 * (base + idx))
        cols.append(2 * (base + idx) + 1)  # in -> out
        idx = np.nonzero((o == -1) & edge)[0]
        rows.append(2 * (base + idx) + 1)
        cols.append(np.full(len(idx), T))  # out -> sink
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            ok = (xs + dx >= 0) & (xs + dx < G) & (ys + dy >= 0) & (ys + dy < G)
            a = np.nonzero(ok)[0]
            bb = a + dx * G + dy
            oa, ob = o[a], o[bb]
            # free -> free, private -> free, private -> the same private region
            m = (oa != -2) & ((ob == -1) | ((ob >= 0) & (ob == oa)))
            rows.append(2 * (base + a[m]) + 1)
            cols.append(2 * (base + bb[m]))
    er, ec = [], []
    for b in srcs:
        er.append(S)
        ec.append(src_id[b])
        if plan.kind[b] == "top":
            key, layers = ("land", b), (0,)
            r, c = B.split_ball(b)
            pts = [(x, y) for x in (3 * c - 2, 3 * c - 1) for y in (3 * r - 2, 3 * r - 1)]
        else:
            s = plan.via_of[b]
            key, layers = ("via", s), tuple(SIGNAL_LAYERS.index(L) for L in INNER)
            pts = [(3 * s[1] + dx, 3 * s[0] + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)]
        k = keys[key]
        for layer_idx in layers:
            for x, y in pts:
                i = _grid(x, y)
                if flat[layer_idx, i] == k:
                    er.append(src_id[b])
                    ec.append(2 * (layer_idx * npl + i))
    r = np.concatenate(rows + [np.array(er, dtype=np.int64)]).astype(np.int32)
    c = np.concatenate(cols + [np.array(ec, dtype=np.int64)]).astype(np.int32)
    m = csr_matrix((np.ones(len(r), dtype=np.int32), (r, c)), shape=(n, n))
    m.sum_duplicates()
    m.data[:] = 1  # every arc is one track; a duplicate is the same arc twice
    res = maximum_flow(m, S, T)
    f = res.flow.tocsr()
    per_layer = {L: 0 for L in SIGNAL_LAYERS}
    col = f[:, T].tocoo()
    for node, v in zip(col.row, col.data):
        if v > 0 and node < S:
            per_layer[SIGNAL_LAYERS[node // (2 * npl)]] += int(v)
    srow = f[S].toarray().ravel()
    stuck = sorted(b for b in srcs if srow[src_id[b]] <= 0)
    return {"demand": len(srcs), "escaped": int(res.flow_value), "per_layer": per_layer, "stuck": stuck}


# ---------------------------------------------------------------- cache
def save(plan, path=CACHE):
    with open(path, "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["ball", "net", "kind", "via"])
        for b in sorted(plan.net, key=B.split_ball):
            v = plan.via_of.get(b)
            via = "" if v is None else (f"out{v[1]:+d}{v[2]:+d}" if v[0] == "out" else f"{v[0]}.{v[1]}")
            w.writerow([b, plan.net[b], plan.kind[b], via])


def load(balls, path=CACHE):
    """The cached plan for `balls` ({ball: net}). Raises if the cache is missing, or if any ball's
    net differs from the cache (the schematic changed: rerun `python -m gen fanout`)."""
    if not Path(path).exists():
        raise RuntimeError(f"{path} missing: run `python -m gen fanout`")
    plan = Plan(balls)
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            b = row["ball"]
            if balls.get(b, "") != row["net"]:
                raise RuntimeError(
                    f"{path}: ball {b} is {balls.get(b)!r} in the netlist, "
                    f"{row['net']!r} in the cache -- rerun `python -m gen fanout`"
                )
            plan.kind[b] = row["kind"]
            v = row["via"]
            if v.startswith("out"):
                plan.via_of[b] = ("out", int(v[3:5]), int(v[5:7]))
            elif v:
                i, j = (int(x) for x in v.split("."))
                plan.via_of[b] = (i, j)
                plan.site_net[(i, j)] = row["net"]
    if set(plan.kind) != set(balls):
        raise RuntimeError(f"{path} does not cover every ball -- rerun `python -m gen fanout`")
    return plan


def build(balls, seed=1, tries=8, log=None):
    """Solve and optimise a plan from scratch, trying seeds seed .. seed+tries-1 until every
    signal ball escapes and every plane via reaches its plane; raises if none does.
    Returns (plan, seed used)."""
    best = None
    for sd in range(seed, seed + tries):
        plan = Plan(balls).solve(top_rings=TOP_RINGS)
        optimise(plan, passes=60, seed=sd)
        e = plan.escape()
        ok = planes_connected(plan)
        if log:
            log(f"seed {sd}: {e['escaped']} of {e['demand']} escape, planes_connected={ok}")
        if e["escaped"] == e["demand"] and ok:
            return plan, sd
        if best is None or e["escaped"] > best[0]:
            best = (e["escaped"], e)
    raise RuntimeError(
        f"fan-out: best {best[0]} of {best[1]['demand']} balls escape; stuck {best[1]['stuck']}"
    )
