"""Clear the DDR3 dog-bone pockets of U1/U2: re-place the approved top-side parts, rip their old stubs and the
stray / F.Cu +1V1_VDDSOC_CAP copper in the escape area (card t_33f0ecc0, owner decision 2027-01-01).

usage: kpy_geo.sh tools/place_ddr_escape.py rex.kicad_pcb [--out OUT] [--report JSON] [--dry-run]

The design placement of this board is the board file plus the scripts that edit it (tools/periph/decap.py ...);
this is the step for the DRAM escape area, deterministic and idempotent: run it again on its own output and
nothing moves.

Why: U1/U2 are on B.Cu and every dog-bone via goes through the board, so a top-side pad, track or via over a
DRAM ball's pocket (the 4 diagonal spots at +-0.4 mm) takes that ball's via spot. spikes/ddr-placement showed
27 DRAM balls without a usable pocket and a U1 escape max-flow of <= 66/72 with these blockers in place.

What it does
  1. Pocket keep-out (F.Cu and every through via): a disk of POCKET_R (via radius 0.20 + 0.10 clearance) around
     each pocket of every U1/U2/U3 DRAM ball.
  2. PARTS (the owner-approved list) are lifted with their copper: F.Cu tracks reachable from their pads up to the
     first via / foreign pad, and vias left with no track, no pad and inside the keep-out.
  3. Each part gets the legal F.Cu spot nearest to its host balls (decap: the host's balls of its rail; R3: U2's
     CLK balls; R7: U2's RESET ball): courtyard clear of every other top courtyard, pads clear of the keep-out and
     of foreign copper, every via hole VIP_GAP outside the pads (0 via-in-pad), and each pad connected by a 0.20 mm F.Cu stub (straight or
     one knee) to a via / pad of its own net
     within STUB_MAX (no stub through the keep-out), or by a new through via beside the pad that hits its own
     net's plane (GND: In1/In4; a rail: its In3.Cu area) outside the keep-out and outside the escape band.
     The nearest legal spot wins; it may be at most SLACK_MM farther from the balls than the part was (or than
     NEAR_MM for the ones that were closer). The nearest small cap of each LDO rail is placed first, so the
     test_power 2-6.3 owner distance holds (HDG: short path to the power balls). DRAM-net legs (R3, R7) are left
     to the DRAM router.
  4. F.Cu tracks of +1V1_VDDSOC_CAP / +1V2_VDD_ARM_CAP and every track / via of STRAY_NETS inside the escape
     area are removed (the balls reach their rail through the ball vias and the In3 areas; the stray nets are
     re-routed by kopt after the DRAM nets, see docs/ddr3-routing.md).
"""
from __future__ import annotations

import argparse
import json
import math
import sys

import numpy as np

import pcbnew

# ----------------------------------------------------------------------------------------------- the decision
# owner decision 2027-01-01 (card t_33f0ecc0 run 3): these and only these parts move
U1_PARTS = ('C98', 'C102', 'C104', 'C113', 'C115', 'C116', 'C159', 'C170')
U2_PARTS = ('C19', 'C24', 'C25', 'C29', 'R3', 'R7')
PARTS = U1_PARTS + U2_PARTS
# placement order: the caps that sit on their balls first (+1V5_DDR NVCC_DRAM row), then the nearest cap of each
# LDO rail (test_power 2-6.3 owner rule keeps the nearest small cap), then U2's parts
ORDER = ('C170', 'C159', 'C115', 'C98', 'C102', 'C104', 'C113', 'C116', 'R3', 'C25', 'C29', 'C19', 'C24', 'R7')
# ENET_REF_CLK is on the owner's list but stays: its balls (R2, V22) and R255 sit on both sides of the DRAM corner
# and the only route around the escape area kopt found is 157 mm, against the 25 mm GPIO_16 -> ENET_REF_CLK loop
# limit (test_enet_9_2_onchip_125m_ref); its pockets are covered by test_every_dram_ball_has_a_pocket
# approved, but not placed by this tool: with 0 via-in-pad, VIP_GAP and the hole clearance there is no top-side spot
# within SLACK_MM of the VDD_ARM_CAP balls whose pads can reach +1V2_VDD_ARM_CAP copper (8 ball vias, In3 areas)
# without a via in a pad (measured: 61 courtyard-legal spots, none connectable within STUB_MAX). This tool leaves
# them where they are. `kopt place --decap` (kopt.toml [decap], loop limit max_loop) then placed C98 and C102, each
# with its own via or stub into the rail; C104 has no legal spot within max_loop and stays. tools/kopt/decap.edits.json
# is that edit and tests/test_ddr_escape.py holds the result.
KEEP = ('C98', 'C102', 'C104')
STRAY_NETS = ('UART4_TXD', 'UART4_RXD', 'EN_3V3', 'I2C1_SCL', 'WD_OUT_R', 'RS485_DE')
FCU_RAIL_NETS = ('+1V1_VDDSOC_CAP', '+1V2_VDD_ARM_CAP')
DRAM_HOSTS = ('U1', 'U2', 'U3')

PITCH = 0.8                 # U1 / U2 / U3 ball pitch
POCKET = PITCH / 2          # dog-bone via offset (both axes)
VIA_R = 0.20                # BGA dog-bone via radius (0.40 / 0.30, kopt.toml bga-fanout)
CLR = 0.10                  # copper clearance used for the keep-out and placement (JLC 0.09 min)
HOLE_CLR = 0.20             # board setup min_hole_clearance: copper to a drilled hole's edge
VIP_GAP = 0.10              # an own-net via's hole stays this far outside an SMD pad (its ring may touch the pad:
                            # same net; the tented hole is outside the pad's mask opening, so it is not via-in-pad)
POCKET_R = VIA_R + CLR
STUB_W = 0.20
STUB_MAX = 3.5
NEW_VIA = (0.45, 0.30)      # diameter, drill of a new pad via (JLC 0.30 hole, tented)
NEW_VIA_REACH = (0.55, 1.5)  # new via centre distance from the pad centre, min / max
GRID = 0.05
NEAR_MM = 1.5               # a part already this close to its balls may move up to this distance away
SLACK_MM = 3.0              # ... plus this much when no closer legal spot is left (the nearest legal spot wins)
SEARCH = 12.0               # search window half size around the host balls' centroid, mm


def short(net):
    return net.split('/')[-1]


def is_dram(net):
    n = short(net)
    return n.startswith('DRAM') and 'VREF' not in n and 'ZQ' not in n


def pocket_points(balls):
    """the 4 dog-bone spots of each ball (x, y) -> [(x, y)]"""
    return [(x + dx, y + dy) for x, y in balls for dx in (-POCKET, POCKET) for dy in (-POCKET, POCKET)]


# ----------------------------------------------------------------------------------------------- raster
class Raster:
    """boolean masks on a GRID raster over a window; summed-area tables for O(1) box queries"""

    def __init__(self, x0, y0, x1, y1, g=GRID):
        self.x0, self.y0, self.g = x0, y0, g
        self.nx, self.ny = int(math.ceil((x1 - x0) / g)), int(math.ceil((y1 - y0) / g))
        xs = x0 + (np.arange(self.nx) + 0.5) * g
        ys = y0 + (np.arange(self.ny) + 0.5) * g
        self.GX, self.GY = np.meshgrid(xs, ys)

    def empty(self):
        return np.zeros((self.ny, self.nx), bool)

    def _win(self, x0, y0, x1, y1):
        j0, j1 = max(0, int((x0 - self.x0) / self.g) - 1), min(self.nx, int((x1 - self.x0) / self.g) + 2)
        i0, i1 = max(0, int((y0 - self.y0) / self.g) - 1), min(self.ny, int((y1 - self.y0) / self.g) + 2)
        return i0, i1, j0, j1

    def box(self, m, x0, y0, x1, y1, grow=0.0):
        i0, i1, j0, j1 = self._win(x0 - grow, y0 - grow, x1 + grow, y1 + grow)
        if i0 >= i1 or j0 >= j1:
            return
        gx, gy = self.GX[i0:i1, j0:j1], self.GY[i0:i1, j0:j1]
        dx = np.maximum(np.maximum(x0 - gx, 0), gx - x1)
        dy = np.maximum(np.maximum(y0 - gy, 0), gy - y1)
        m[i0:i1, j0:j1] |= dx * dx + dy * dy <= grow * grow + 1e-12

    def disk(self, m, x, y, r):
        i0, i1, j0, j1 = self._win(x - r, y - r, x + r, y + r)
        if i0 >= i1 or j0 >= j1:
            return
        gx, gy = self.GX[i0:i1, j0:j1], self.GY[i0:i1, j0:j1]
        m[i0:i1, j0:j1] |= (gx - x) ** 2 + (gy - y) ** 2 <= r * r

    def seg(self, m, x1, y1, x2, y2, hw):
        i0, i1, j0, j1 = self._win(min(x1, x2) - hw, min(y1, y2) - hw, max(x1, x2) + hw, max(y1, y2) + hw)
        if i0 >= i1 or j0 >= j1:
            return
        gx, gy = self.GX[i0:i1, j0:j1], self.GY[i0:i1, j0:j1]
        vx, vy = x2 - x1, y2 - y1
        L2 = vx * vx + vy * vy or 1e-12
        t = np.clip(((gx - x1) * vx + (gy - y1) * vy) / L2, 0, 1)
        m[i0:i1, j0:j1] |= (gx - x1 - t * vx) ** 2 + (gy - y1 - t * vy) ** 2 <= hw * hw

    def hit_seg(self, m, x1, y1, x2, y2, hw):
        i0, i1, j0, j1 = self._win(min(x1, x2) - hw, min(y1, y2) - hw, max(x1, x2) + hw, max(y1, y2) + hw)
        if i0 >= i1 or j0 >= j1:
            return True
        gx, gy = self.GX[i0:i1, j0:j1], self.GY[i0:i1, j0:j1]
        vx, vy = x2 - x1, y2 - y1
        L2 = vx * vx + vy * vy or 1e-12
        t = np.clip(((gx - x1) * vx + (gy - y1) * vy) / L2, 0, 1)
        return bool((m[i0:i1, j0:j1] & ((gx - x1 - t * vx) ** 2 + (gy - y1 - t * vy) ** 2 <= hw * hw)).any())

    def hit_disk(self, m, x, y, r):
        i0, i1, j0, j1 = self._win(x - r, y - r, x + r, y + r)
        if i0 >= i1 or j0 >= j1:
            return True
        gx, gy = self.GX[i0:i1, j0:j1], self.GY[i0:i1, j0:j1]
        return bool((m[i0:i1, j0:j1] & ((gx - x) ** 2 + (gy - y) ** 2 <= r * r)).any())

    def hit_box(self, m, x0, y0, x1, y1):
        """any set cell whose centre lies in the box (outside the raster counts as a hit)"""
        if x0 < self.x0 or y0 < self.y0 or x1 > self.x0 + self.nx * self.g or y1 > self.y0 + self.ny * self.g:
            return True
        j0, j1 = int(math.floor((x0 - self.x0) / self.g)), int(math.ceil((x1 - self.x0) / self.g))
        i0, i1 = int(math.floor((y0 - self.y0) / self.g)), int(math.ceil((y1 - self.y0) / self.g))
        return bool(m[i0:i1, j0:j1].any())


def keepout_mask(r, balls):
    m = r.empty()
    for x, y in pocket_points(balls):
        r.disk(m, x, y, POCKET_R)
    return m


# ----------------------------------------------------------------------------------------------- board model
def mm(v):
    return pcbnew.ToMM(v)


def pad_rect(p):
    bb = p.GetBoundingBox()
    return mm(bb.GetLeft()), mm(bb.GetTop()), mm(bb.GetRight()), mm(bb.GetBottom())


def fp_host_balls(board, ref, pred):
    f = board.FindFootprintByReference(ref)
    return [(mm(p.GetX()), mm(p.GetY())) for p in f.Pads() if pred(p.GetNetname())] if f else []


def dram_balls(board):
    out = []
    for h in DRAM_HOSTS:
        out += fp_host_balls(board, h, is_dram)
    return out


def part_target(board, ref):
    """(host ref, net of the pad that must be near the host, host balls of that net)"""
    f = board.FindFootprintByReference(ref)
    host = 'U1' if ref in U1_PARTS else 'U2'
    nets = [p.GetNetname() for p in f.Pads()]
    rail = next((n for n in nets if n != 'GND' and not is_dram(n)), None)
    if rail is None:        # R3 (CLK1_P/N termination) / R7 (RESET_B pull-down): the DRAM net's ball
        rail = next(n for n in nets if is_dram(n))
    balls = fp_host_balls(board, host, lambda n: n in nets and n != 'GND')
    return host, rail, balls


def rail_distance(board, ref):
    """distance of the part's pads to its host balls on the same nets (min over its non-GND pads)"""
    f = board.FindFootprintByReference(ref)
    host, _, _ = part_target(board, ref)
    u = board.FindFootprintByReference(host)
    best = math.inf
    for p in f.Pads():
        if p.GetNetname() == 'GND':
            continue
        for q in u.Pads():
            if q.GetNetname() == p.GetNetname():
                best = min(best, math.hypot(mm(p.GetX() - q.GetX()), mm(p.GetY() - q.GetY())))
    return best


def escape_area(board):
    """boxes (x0, y0, x1, y1) where stray copper is ripped and no new via goes: the U1 DRAM corner from the
    first DRAM ball row to 1.5 mm past the courtyard, and the U2 / U3 courtyards"""
    out = []
    u1 = board.FindFootprintByReference('U1')
    b1 = fp_host_balls(board, 'U1', is_dram)
    cb = u1.GetCourtyard(pcbnew.B_CrtYd).BBox()
    xs, ys = [x for x, _ in b1], [y for _, y in b1]
    out.append((min(xs) - 1.0, min(ys) - 0.6, max(xs) + 1.0, mm(cb.GetBottom()) + 1.5))
    for h in ('U2', 'U3'):
        f = board.FindFootprintByReference(h)
        if f:
            c = f.GetCourtyard(pcbnew.B_CrtYd).BBox()
            out.append((mm(c.GetX()), mm(c.GetY()), mm(c.GetRight()), mm(c.GetBottom())))
    return out


def in_boxes(x, y, boxes, grow=0.0):
    return any(x0 - grow <= x <= x1 + grow and y0 - grow <= y <= y1 + grow for x0, y0, x1, y1 in boxes)


def seg_in_boxes(x1, y1, x2, y2, boxes):
    n = max(2, int(math.hypot(x2 - x1, y2 - y1) / 0.1) + 1)
    return any(in_boxes(x1 + (x2 - x1) * k / (n - 1), y1 + (y2 - y1) * k / (n - 1), boxes) for k in range(n))


# ----------------------------------------------------------------------------------------------- rip
def _touches_pad(t, pad):
    return any(pad.HitTest(pt) for pt in (t.GetStart(), t.GetEnd()))


def rip_part_copper(board, f, touched):
    """F.Cu tracks reachable from the footprint's pads (stop at vias / other pads); returns removed count. The
    vias those tracks ended on go into `touched` (orphan candidates)."""
    tracks = [t for t in board.GetTracks() if t.Type() != pcbnew.PCB_VIA_T and t.GetLayer() == pcbnew.F_Cu]
    vias = [t for t in board.GetTracks() if t.Type() == pcbnew.PCB_VIA_T]
    own = list(f.Pads())
    others = [p for g in board.GetFootprints() if g.GetReference() != f.GetReference() for p in g.Pads()
              if p.IsOnLayer(pcbnew.F_Cu)]
    todo = [t for t in tracks if any(_touches_pad(t, p) and t.GetNetCode() == p.GetNetCode() for p in own)]
    seen = set()
    while todo:
        t = todo.pop()
        if t.m_Uuid.AsString() in seen:
            continue
        seen.add(t.m_Uuid.AsString())
        for pt in (t.GetStart(), t.GetEnd()):
            if any(v.GetNetCode() == t.GetNetCode() and v.HitTest(pt) for v in vias):
                continue
            if any(p.GetNetCode() == t.GetNetCode() and p.HitTest(pt) for p in others):
                continue
            for u in tracks:
                if u.m_Uuid.AsString() not in seen and u.GetNetCode() == t.GetNetCode() and \
                        (u.GetStart() == pt or u.GetEnd() == pt):
                    todo.append(u)
    n = 0
    for t in tracks:
        if t.m_Uuid.AsString() in seen:
            touched.update(via_ids_at(vias, t))
            board.RemoveNative(t)
            n += 1
    return n


def via_ids_at(vias, t):
    return {v.m_Uuid.AsString() for v in vias if v.GetNetCode() == t.GetNetCode() and
            (v.HitTest(t.GetStart()) or v.HitTest(t.GetEnd()))}


def orphan_vias(board, keep_m, r, touched):
    """vias in `touched` (a ripped track ended on them) left with no track end and no pad, inside the pocket
    keep-out -> removed count. Other track-less vias are plane / zone stitching and stay."""
    tracks = [t for t in board.GetTracks() if t.Type() != pcbnew.PCB_VIA_T]
    pads = [p for g in board.GetFootprints() for p in g.Pads()]
    n = 0
    for v in [t for t in board.GetTracks() if t.Type() == pcbnew.PCB_VIA_T]:
        if v.m_Uuid.AsString() not in touched:
            continue
        x, y = mm(v.GetX()), mm(v.GetY())
        if not r.hit_disk(keep_m, x, y, mm(v.GetWidth(pcbnew.F_Cu)) / 2):
            continue
        if any(t.GetNetCode() == v.GetNetCode() and (v.HitTest(t.GetStart()) or v.HitTest(t.GetEnd())) for t in tracks):
            continue
        if any(p.GetNetCode() == v.GetNetCode() and p.HitTest(v.GetPosition()) for p in pads):
            continue
        board.RemoveNative(v)
        n += 1
    return n


def rip_escape_copper(board, boxes, keep_m, r, touched):
    """stray nets (all layers) and F.Cu rail tracks in the escape area -> {net: n}"""
    rep = {}
    vias = [t for t in board.GetTracks() if t.Type() == pcbnew.PCB_VIA_T]
    kept = [p for ref in KEEP if board.FindFootprintByReference(ref) for p in board.FindFootprintByReference(ref).Pads()]
    for t in list(board.GetTracks()):
        n = short(t.GetNetname())
        via = t.Type() == pcbnew.PCB_VIA_T
        if n in STRAY_NETS:
            pass
        elif n in FCU_RAIL_NETS and not via and t.GetLayer() == pcbnew.F_Cu:
            if any(p.GetNetCode() == t.GetNetCode() and (p.HitTest(t.GetStart()) or p.HitTest(t.GetEnd())) for p in kept):
                continue    # the stub of a kept part
        else:
            continue
        if via:
            hit = in_boxes(mm(t.GetX()), mm(t.GetY()), boxes)
        else:
            hit = seg_in_boxes(mm(t.GetStart().x), mm(t.GetStart().y), mm(t.GetEnd().x), mm(t.GetEnd().y), boxes)
        if hit:
            if not via:
                touched.update(via_ids_at(vias, t))
            board.RemoveNative(t)
            rep[n] = rep.get(n, 0) + 1
    rep['orphan_vias'] = orphan_vias(board, keep_m, r, touched)
    return rep


# ----------------------------------------------------------------------------------------------- placement
class Obstacles:
    """F.Cu courtyards, per-net F.Cu copper and all-layer copper (for new vias) on the raster"""

    def __init__(self, board, r, moving):
        self.r, self.board = r, board
        self.crt = r.empty()
        self.fcu = {}       # net -> mask of F.Cu copper grown by CLR
        self.anycu = {}     # net -> mask of F/In2/B copper grown by CLR (via check)
        self.vias = r.empty()   # every via's hole + VIP_GAP (no via in an SMD pad, test_economy: 0 VIP)
        for f in board.GetFootprints():
            if f.GetReference() in moving:
                continue
            if not f.IsFlipped():
                self.add_courtyard(f)
            for p in f.Pads():
                self.add_pad(p)
        for t in board.GetTracks():
            self.add_track(t)

    def _m(self, d, net):
        if net not in d:
            d[net] = self.r.empty()
        return d[net]

    def add_courtyard(self, f):
        bb = f.GetCourtyard(pcbnew.F_CrtYd).BBox()
        if bb.GetWidth() > 0:
            self.r.box(self.crt, mm(bb.GetX()), mm(bb.GetY()), mm(bb.GetRight()), mm(bb.GetBottom()))

    def add_pad(self, p):
        x0, y0, x1, y1 = pad_rect(p)
        through = p.GetDrillSize().x > 0
        if through or p.IsOnLayer(pcbnew.F_Cu):
            self.r.box(self._m(self.fcu, p.GetNetname()), x0, y0, x1, y1, CLR)
        if through or p.IsOnLayer(pcbnew.F_Cu) or p.IsOnLayer(pcbnew.B_Cu) or p.IsOnLayer(pcbnew.In2_Cu):
            self.r.box(self._m(self.anycu, p.GetNetname()), x0, y0, x1, y1, CLR)

    def add_track(self, t):
        n = t.GetNetname()
        if t.Type() == pcbnew.PCB_VIA_T:
            x, y = mm(t.GetX()), mm(t.GetY())
            rad = max(mm(t.GetWidth(pcbnew.F_Cu)) / 2 + CLR, mm(t.GetDrillValue()) / 2 + HOLE_CLR)
            self.r.disk(self._m(self.fcu, n), x, y, rad)
            self.r.disk(self._m(self.anycu, n), x, y, rad)
            self.r.disk(self.vias, x, y, mm(t.GetDrillValue()) / 2 + VIP_GAP)
            return
        lay = t.GetLayer()
        if lay not in (pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.B_Cu):
            return
        a = (mm(t.GetStart().x), mm(t.GetStart().y), mm(t.GetEnd().x), mm(t.GetEnd().y), mm(t.GetWidth()) / 2 + CLR)
        if lay == pcbnew.F_Cu:
            self.r.seg(self._m(self.fcu, n), *a)
        self.r.seg(self._m(self.anycu, n), *a)

    def foreign(self, d, net):
        m = self.r.empty()
        for k, v in d.items():
            if k != net:
                m |= v
        return m


def net_plane_hit(board, net, x, y):
    """does a through via at (x, y) on `net` hit a zone of its own net on an inner plane layer?"""
    pt = pcbnew.VECTOR2I(pcbnew.FromMM(float(x)), pcbnew.FromMM(float(y)))
    for z in board.Zones():
        if z.GetNetname() != net or z.GetIsRuleArea():
            continue
        for lay in (pcbnew.In1_Cu, pcbnew.In3_Cu, pcbnew.In4_Cu):
            if z.IsOnLayer(lay) and z.Outline().Contains(pt):
                return True
    return False


class Placer:
    def __init__(self, board, r, keep_m, boxes):
        self.board, self.r, self.keep, self.boxes = board, r, keep_m, boxes
        self.obs = Obstacles(board, r, set(PARTS) - set(KEEP))
        self.targets = {}   # net -> [(x, y)] own-net via / F.Cu pad centres (stub targets)
        for t in board.GetTracks():
            if t.Type() == pcbnew.PCB_VIA_T:
                self.targets.setdefault(t.GetNetname(), []).append((mm(t.GetX()), mm(t.GetY()), 'via'))
        for f in board.GetFootprints():
            if f.GetReference() in PARTS and f.GetReference() not in KEEP:
                continue
            for p in f.Pads():
                if p.IsOnLayer(pcbnew.F_Cu) and p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD:
                    self.targets.setdefault(p.GetNetname(), []).append((mm(p.GetX()), mm(p.GetY()), 'pad'))
        self._fmask, self._amask = {}, {}

    def fmask(self, net):
        if net not in self._fmask:
            self._fmask[net] = self.obs.foreign(self.obs.fcu, net) | self.keep
        return self._fmask[net]

    def amask(self, net):
        if net not in self._amask:
            self._amask[net] = self.obs.foreign(self.obs.anycu, net) | self.keep
        return self._amask[net]

    def invalidate(self):
        self._fmask.clear()
        self._amask.clear()

    def connect(self, net, px, py, prect, sibling):
        """cheapest connection of a pad: ('stub', x, y, len) to an own-net via / pad, or ('via', x, y, len)"""
        if is_dram(net):    # R3 / R7 legs: the DRAM router connects them with the net
            return ('route', px, py, 0.0, None)
        r = self.r
        fm = self.fmask(net)
        best = None
        hw = STUB_W / 2 + GRID      # + one raster cell: the raster is conservative
        for tx, ty, _kind in self.targets.get(net, ()):
            d = math.hypot(tx - px, ty - py)
            if d > STUB_MAX or (best and d >= best[3]):
                continue
            # straight, else one knee (90 or 45 degree), the first leg leaving the pad
            dx, dy = tx - px, ty - py
            m = min(abs(dx), abs(dy))
            knees = [None, (tx, py), (px, ty), (px + math.copysign(m, dx), py + math.copysign(m, dy)),
                     (tx - math.copysign(m, dx), ty - math.copysign(m, dy))]
            for k in knees:
                legs = [(px, py, tx, ty)] if k is None else [(px, py, *k), (*k, tx, ty)]
                ln = sum(math.hypot(c - a, e - b_) for a, b_, c, e in legs)
                if ln > STUB_MAX or (best and ln >= best[3]):
                    continue
                if any(seg_hits_box(*lg, STUB_W / 2 + CLR, sibling) for lg in legs):
                    continue
                # the stub leaves the pad: test the part outside the pad only
                if r.hit_seg(fm, *clip_out(*legs[0], prect), hw) or any(r.hit_seg(fm, *lg, hw) for lg in legs[1:]):
                    continue
                best = ('stub', tx, ty, ln, k)
                break
        if best:
            return best
        am = self.amask(net)
        for d in np.arange(NEW_VIA_REACH[0], NEW_VIA_REACH[1] + 1e-9, 0.05):
            for k in range(16):
                a = k * math.pi / 8
                vx, vy = px + d * math.cos(a), py + d * math.sin(a)
                if in_boxes(vx, vy, self.boxes, NEW_VIA[0] / 2):
                    continue
                rv = max(NEW_VIA[0] / 2, NEW_VIA[1] / 2 + HOLE_CLR - CLR) + GRID   # masks are grown by CLR already
                if r.hit_disk(am, vx, vy, rv) or seg_hits_box(vx, vy, vx, vy, rv + CLR, sibling):
                    continue
                if r.hit_seg(fm, *clip_out(px, py, vx, vy, prect), STUB_W / 2 + GRID):   # + one raster cell: the raster is conservative
                    continue
                if not net_plane_hit(self.board, net, vx, vy):
                    continue
                return ('via', vx, vy, d + 0.5, None)
        return None

    def place(self, ref):
        f = self.board.FindFootprintByReference(ref)
        host, rail, balls = part_target(self.board, ref)
        before = rail_distance(self.board, ref)
        limit = max(before, NEAR_MM) + SLACK_MM
        ox, oy, oang = mm(f.GetX()), mm(f.GetY()), f.GetOrientationDegrees()
        # pad geometry relative to the footprint origin at angle 0
        f.SetOrientationDegrees(0)
        geo = []
        for p in f.Pads():
            x0, y0, x1, y1 = pad_rect(p)
            geo.append((p.GetNetname(), (x0 + x1) / 2 - mm(f.GetX()), (y0 + y1) / 2 - mm(f.GetY()), x1 - x0, y1 - y0))
        cb = f.GetCourtyard(pcbnew.F_CrtYd).BBox()
        crt = (mm(cb.GetX()) - mm(f.GetX()), mm(cb.GetY()) - mm(f.GetY()), mm(cb.GetRight()) - mm(f.GetX()),
               mm(cb.GetBottom()) - mm(f.GetY()))
        f.SetOrientationDegrees(oang)
        bx = sum(x for x, _ in balls) / len(balls)
        by = sum(y for _, y in balls) / len(balls)
        cands = []
        gx = np.round(np.arange(round(bx - SEARCH, 1), bx + SEARCH, GRID * 2), 3)
        gy = np.round(np.arange(round(by - SEARCH, 1), by + SEARCH, GRID * 2), 3)
        X, Y = np.meshgrid(gx, gy)
        Q = np.array(balls)
        for ang in (0, 90, 180, 270):
            pads = [(n, *rot(dx, dy, ang), *((w, h) if ang in (0, 180) else (h, w))) for n, dx, dy, w, h in geo]
            D = np.full(X.shape, np.inf)
            for n, dx, dy, _, _ in pads:
                if n == 'GND':
                    continue
                d2 = ((X[..., None] + dx - Q[:, 0]) ** 2 + (Y[..., None] + dy - Q[:, 1]) ** 2).min(-1)
                D = np.minimum(D, np.sqrt(d2))
            for i, j in zip(*np.nonzero(D <= limit + 1e-6)):
                cands.append((float(D[i, j]), float(X[i, j]), float(Y[i, j]), ang, pads))
        cands.sort(key=lambda c: (c[0], abs(c[1] - ox) + abs(c[2] - oy), c[3]))
        r = self.r
        why = {'courtyard': 0, 'pad': 0, 'connect': 0}
        for d, x, y, ang, pads in cands:
            c = rot_box(crt, ang)
            if r.hit_box(self.obs.crt, x + c[0], y + c[1], x + c[2], y + c[3]):
                why['courtyard'] += 1
                continue
            rects = [(n, (x + dx - w / 2, y + dy - h / 2, x + dx + w / 2, y + dy + h / 2)) for n, dx, dy, w, h in pads]
            if any(r.hit_box(self.fmask(n), *rc) or r.hit_box(self.obs.vias, *rc) for n, rc in rects):
                why['pad'] += 1
                continue
            conns = []
            for i, (n, rc) in enumerate(rects):
                sib = rects[1 - i][1]
                cn = self.connect(n, (rc[0] + rc[2]) / 2, (rc[1] + rc[3]) / 2, rc, sib)
                if cn is None:
                    break
                conns.append((n, rc, cn))
            if len(conns) != len(rects):
                why['connect'] += 1
                continue
            self.commit(f, x, y, ang, conns)
            print(f'{ref}: {before:.2f} -> {d:.2f} mm at ({x:.2f}, {y:.2f}) {ang} deg', file=sys.stderr)
            return dict(ref=ref, host=host, rail=short(rail), before_mm=round(before, 3), after_mm=round(d, 3),
                        x=x, y=y, angle=ang, was=(round(ox, 3), round(oy, 3), oang),
                        conn=[(short(n), cn[0], round(cn[3], 2)) for n, _, cn in conns])
        raise SystemExit(f'{ref}: no legal spot within {SEARCH} mm that is not farther than {limit:.2f} mm '
                         f'(candidates rejected by {why})')

    def commit(self, f, x, y, ang, conns):
        b = self.board
        x, y = float(x), float(y)
        f.SetOrientationDegrees(ang)
        f.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))
        for n, rc, cn in conns:
            net = b.FindNet(n)
            px, py = (rc[0] + rc[2]) / 2, (rc[1] + rc[3]) / 2
            kind, tx, ty, _, knee = cn
            if kind == 'route':
                continue
            tx, ty, px, py = float(tx), float(ty), float(px), float(py)
            if kind == 'via':
                v = pcbnew.PCB_VIA(b)
                v.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(tx), pcbnew.FromMM(ty)))
                v.SetWidth(pcbnew.FromMM(NEW_VIA[0]))
                v.SetDrill(pcbnew.FromMM(NEW_VIA[1]))
                v.SetNet(net)
                v.SetFrontTentingMode(pcbnew.TENTING_MODE_TENTED)   # economy rule: every via tented both sides
                v.SetBackTentingMode(pcbnew.TENTING_MODE_TENTED)
                b.Add(v)
                self.obs.add_track(v)
                self.targets.setdefault(n, []).append((tx, ty, 'via'))
            pts = [(px, py)] + ([tuple(map(float, knee))] if knee else []) + [(tx, ty)]
            for (ax, ay), (ex, ey) in zip(pts, pts[1:]):
                t = pcbnew.PCB_TRACK(b)
                t.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(ax), pcbnew.FromMM(ay)))
                t.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(ex), pcbnew.FromMM(ey)))
                t.SetWidth(pcbnew.FromMM(STUB_W))
                t.SetLayer(pcbnew.F_Cu)
                t.SetNet(net)
                b.Add(t)
                self.obs.add_track(t)
        self.obs.add_courtyard(f)
        for p in f.Pads():
            self.obs.add_pad(p)
            if p.IsOnLayer(pcbnew.F_Cu):
                self.targets.setdefault(p.GetNetname(), []).append((mm(p.GetX()), mm(p.GetY()), 'pad'))
        self.invalidate()


def rot(dx, dy, ang):
    """KiCad footprint rotation (y down, positive angle counter-clockwise on screen)"""
    a = math.radians(ang)
    return dx * math.cos(a) + dy * math.sin(a), -dx * math.sin(a) + dy * math.cos(a)


def rot_box(b, ang):
    pts = [rot(x, y, ang) for x in (b[0], b[2]) for y in (b[1], b[3])]
    return min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)


def clip_out(px, py, tx, ty, rect):
    """the stub from the pad centre to (tx, ty), starting where it leaves the pad rectangle"""
    x0, y0, x1, y1 = rect
    n = 40
    for k in range(n + 1):
        sx, sy = px + (tx - px) * k / n, py + (ty - py) * k / n
        if not (x0 <= sx <= x1 and y0 <= sy <= y1):
            return sx, sy, tx, ty
    return tx, ty, tx, ty


def seg_hits_box(x1, y1, x2, y2, hw, b):
    n = max(2, int(math.hypot(x2 - x1, y2 - y1) / 0.05) + 1)
    for k in range(n):
        x, y = x1 + (x2 - x1) * k / (n - 1), y1 + (y2 - y1) * k / (n - 1)
        if b[0] - hw <= x <= b[2] + hw and b[1] - hw <= y <= b[3] + hw:
            return True
    return False


# ----------------------------------------------------------------------------------------------- main
def run(board, report):
    balls = dram_balls(board)
    xs = [x for x, _ in balls]
    ys = [y for _, y in balls]
    r = Raster(min(xs) - 14, min(ys) - 14, max(xs) + 14, max(ys) + 14)
    keep = keepout_mask(r, balls)
    boxes = escape_area(board)
    report['escape_area'] = [[round(v, 2) for v in b] for b in boxes]
    todo = []
    for ref in [x for x in ORDER if x not in KEEP]:
        f = board.FindFootprintByReference(ref)
        rects = [pad_rect(p) for p in f.Pads()]
        if any(r.hit_box(keep, *rc) for rc in rects) or rail_distance(board, ref) is math.inf:
            todo.append(ref)
    touched = set()
    report['ripped_part_tracks'] = {ref: rip_part_copper(board, board.FindFootprintByReference(ref), touched)
                                    for ref in todo}
    report['ripped_escape'] = rip_escape_copper(board, boxes, keep, r, touched)
    placer = Placer(board, r, keep, boxes)
    report['placed'] = [placer.place(ref) for ref in ORDER if ref in todo]
    report['already_clear'] = [ref for ref in ORDER if ref not in todo and ref not in KEEP]
    report['kept'] = list(KEEP)
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('board')
    ap.add_argument('--out', help='write here (default: in place)')
    ap.add_argument('--report', help='JSON report path')
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args(argv)
    board = pcbnew.LoadBoard(a.board)
    rep = run(board, {})
    if a.report:
        with open(a.report, 'w') as fh:
            json.dump(rep, fh, indent=1)
    print(json.dumps(rep, indent=1))
    if not a.dry_run:
        save_board_only(board, a.out or a.board)
    return 0


def save_board_only(board, path):
    """pcbnew.SaveBoard also rewrites the .kicad_pro next to the board (its own netclass serialisation): keep the
    project file as it was"""
    import os
    pro = os.path.splitext(path)[0] + '.kicad_pro'
    old = open(pro, 'rb').read() if os.path.exists(pro) else None
    pcbnew.SaveBoard(path, board)
    if old is not None:
        with open(pro, 'wb') as fh:
            fh.write(old)
    elif os.path.exists(pro):
        os.remove(pro)


if __name__ == '__main__':
    sys.exit(main())
