"""L4 (In3) power areas.  Idempotent.   tools/kpy_geo.sh tools/economy/power_zones.py [BOARD]

Keeps the large hand-drawn zones (+3V3 whole-board base at priority 0, +1V5_DDR, +1V375, +2V5, +VIN, +5V, ...), deletes
the sliver zones (< 3 mm across, left from the old signal-carrying L4), and adds the core-rail islands that the old
board drew as tracks 0.075-0.1 mm wide:

   +1V2_VDD_ARM_CAP (ARM core, 2.5 A)   +1V1_VDDSOC_CAP (SoC core, 2 A)
   +VDDPU (GPU/VPU, 1 A)                +1V375_VDDSOC_IN (VDDSOC input, 2.5 A)

The four islands tile the core region of U1 as a Voronoi partition of their own pads (U1 balls + decoupling caps), so
each pad's plane via lands in its own rail; each island is clipped to 1.8 mm round its pads.  Priority 200+ (above the
other L4 zones, which they carve), solid pad/via connection, 0.25 mm minimum width.
"""
import json
import sys

import pcbnew
import shapely
from shapely.geometry import MultiPoint, Point, Polygon
from shapely.ops import unary_union

from common import board_path
from geom import MM, mm

CORE = ['/CPU-POWER/+1V2_VDD_ARM_CAP', '+1V1_VDDSOC_CAP', '/CPU-POWER/+VDDPU', '/CPU-POWER/+1V375_VDDSOC_IN']
REACH = 1.8
MIN_AREA = 3.0


def zone_poly(z):
    o = z.Outline().Outline(0)
    return Polygon([(mm(o.CPoint(i).x), mm(o.CPoint(i).y)) for i in range(o.PointCount())])


def add_zone(b, net, poly, prio, name):
    z = pcbnew.ZONE(b)
    z.SetLayer(pcbnew.In3_Cu)
    z.SetNet(b.FindNet(net))
    z.SetZoneName(name)
    z.SetAssignedPriority(prio)
    z.SetMinThickness(MM(0.25))
    z.SetLocalClearance(MM(0.15))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    o = z.Outline()
    o.NewOutline()
    for x, y in list(poly.exterior.coords)[:-1]:
        o.Append(MM(x), MM(y))
    b.Add(z)


def main():
    path = board_path(next((a for a in sys.argv[1:] if a.endswith('.kicad_pcb')), None))
    b = pcbnew.LoadBoard(path)
    gone = kept = 0
    for z in list(b.Zones()):
        if z.GetIsRuleArea() or not z.IsOnLayer(pcbnew.In3_Cu):
            continue
        if z.GetZoneName().startswith('core-'):
            b.RemoveNative(z)
            continue
        bb = z.GetBoundingBox()
        if max(mm(bb.GetWidth()), mm(bb.GetHeight())) < 3.0:
            b.RemoveNative(z)
            gone += 1
        else:
            kept += 1
    pts = {n: [] for n in CORE}
    for f in b.GetFootprints():
        for p in f.Pads():
            if p.GetNetname() in pts:
                pts[p.GetNetname()].append((mm(p.GetX()), mm(p.GetY())))
    allpts = [(x, y, n) for n, v in pts.items() for x, y in v]
    mp = MultiPoint([(x, y) for x, y, _ in allpts])
    env = mp.convex_hull.buffer(REACH * 2)
    cells = shapely.voronoi_polygons(mp, extend_to=env)
    owner = {}
    for c in cells.geoms:
        for x, y, n in allpts:
            if c.contains(Point(x, y)):
                owner.setdefault(n, []).append(c)
                break
    out = {}
    for i, n in enumerate(CORE):
        dom = unary_union([Point(x, y).buffer(REACH) for x, y in pts[n]])
        reg = unary_union(owner.get(n, [])).intersection(dom).buffer(0.2).buffer(-0.2)
        geoms = list(reg.geoms) if reg.geom_type == 'MultiPolygon' else [reg]
        k = 0
        for g in geoms:
            if g.area >= MIN_AREA:
                add_zone(b, n, g.simplify(0.02), 200 + i, f'core-{n.split("/")[-1].lstrip("+")}-{k}')
                k += 1
        out[n] = dict(pads=len(pts[n]), zones=k, area=round(sum(g.area for g in geoms if g.area >= MIN_AREA), 1))
    pcbnew.SaveBoard(path, b, True)
    print(json.dumps(dict(slivers_removed=gone, large_zones_kept=kept, core=out)))


if __name__ == '__main__':
    main()
