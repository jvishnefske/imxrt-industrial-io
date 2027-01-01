"""Spike: rigidly move a bottom DRAM BGA (U2/U3) with its top-side shadow passives, fan-out vias/stubs and
In3 zone to a new position/rotation, then clear foreign copper that collides at the destination.

  kpy.sh move_cluster.py IN.kicad_pcb OUT.kicad_pcb REF X Y ROT [REF X Y ROT ...]

Prints a JSON report: moved items, ripped foreign nets/items, top-side courtyard collisions.
"""
import json
import math
import sys

import pcbnew
import shapely
from shapely.affinity import rotate as srot, translate as stra
from shapely.geometry import LineString, Point, box

MM = pcbnew.FromMM


def mm(v):
    return v / 1e6


def crt(fp):
    lay = pcbnew.B_CrtYd if fp.IsFlipped() else pcbnew.F_CrtYd
    c = fp.GetCourtyard(lay)
    if c.OutlineCount() == 0:
        bb = fp.GetBoundingBox(False)
    else:
        bb = c.BBox()
    return box(mm(bb.GetX()), mm(bb.GetY()), mm(bb.GetRight()), mm(bb.GetBottom()))


def main():
    src, dst = sys.argv[1], sys.argv[2]
    moves = sys.argv[3:]
    b = pcbnew.LoadBoard(src)
    report = {'moves': [], 'ripped_nets': set(), 'ripped_items': 0, 'top_collisions': [], 'zones_moved': []}
    moved_uuid = set()
    dest_regions = []
    for k in range(0, len(moves), 4):
        ref, nx, ny, nrot = moves[k], float(moves[k + 1]), float(moves[k + 2]), float(moves[k + 3])
        fp = b.FindFootprintByReference(ref)
        ox, oy = mm(fp.GetPosition().x), mm(fp.GetPosition().y)
        orot = fp.GetOrientationDegrees()
        d = (nrot - orot) % 360.0
        shadow = crt(fp)
        nets = {p.GetNetname() for p in fp.Pads() if p.GetNetname()}
        # passives: top-side footprints whose courtyard lies inside the shadow
        def okn(n):
            return (not n) or n in ('GND', '+1V5_DDR', '+DDR_VREF') or 'DRAM' in n or n.startswith('Net-(R29') \
                or n.startswith('Net-(R4-') or n.startswith('Net-(R286')
        pas = [f for f in b.GetFootprints() if not f.IsFlipped() and shadow.buffer(0.05).contains(crt(f))
               and all(okn(p.GetNetname()) for p in f.Pads())]
        for f in pas:
            nets |= {p.GetNetname() for p in f.Pads() if p.GetNetname()}
        dram = {n for n in nets if 'DRAM_' in n and 'ZQ' not in n}
        cl_nets = nets - dram
        # KiCad rotation is CCW in y-up; board y is down -> visual rotation of (x,y) about (ox,oy) by -d deg in y-down
        th = math.radians(d)

        def tf(x, y):
            dx, dy = x - ox, y - oy
            # KiCad: positive orientation rotates counter-clockwise on screen (y down) => x' = dx cos + dy sin
            rx = dx * math.cos(th) + dy * math.sin(th)
            ry = -dx * math.sin(th) + dy * math.cos(th)
            return nx + rx, ny + ry

        def tvec(v):
            x, y = tf(mm(v.x), mm(v.y))
            return pcbnew.VECTOR2I(MM(x), MM(y))

        items = []
        for t in b.GetTracks():
            if t.GetNetname() not in cl_nets:
                continue
            if t.Type() == pcbnew.PCB_VIA_T:
                g = Point(mm(t.GetPosition().x), mm(t.GetPosition().y))
            else:
                g = LineString([(mm(t.GetStart().x), mm(t.GetStart().y)), (mm(t.GetEnd().x), mm(t.GetEnd().y))])
            if shadow.buffer(0.3).contains(g):
                items.append(t)
        for t in items:
            if t.Type() == pcbnew.PCB_VIA_T:
                t.SetPosition(tvec(t.GetPosition()))
            else:
                s, e = tvec(t.GetStart()), tvec(t.GetEnd())
                t.SetStart(s)
                t.SetEnd(e)
            moved_uuid.add(t.m_Uuid.AsString())
        for f in [fp] + pas:
            f.SetPosition(tvec(f.GetPosition()))
            f.SetOrientationDegrees((f.GetOrientationDegrees() + d) % 360.0)
        zmoved = []
        for z in b.Zones():
            if z.GetIsRuleArea() or z.GetNetname() != '+1V5_DDR':
                continue
            bb = z.GetBoundingBox()
            zb = box(mm(bb.GetX()), mm(bb.GetY()), mm(bb.GetRight()), mm(bb.GetBottom()))
            if shadow.buffer(1.0).contains(zb):
                o = z.Outline()
                for i in range(o.TotalVertices()):
                    v = o.CVertex(i)
                    o.SetVertex(i, tvec(v))
                zmoved.append(z.GetZoneName())
        newshadow = crt(fp)
        dest_regions.append((ref, newshadow, set(cl_nets), [f.GetReference() for f in pas]))
        report['moves'].append(dict(ref=ref, frm=[ox, oy, orot], to=[nx, ny, nrot], passives=len(pas),
                                    fanout_items=len(items), zones=zmoved))

    # clear foreign copper colliding with moved clusters
    moved_refs = set()
    for ref, sh, cl_nets, pas in dest_regions:
        moved_refs |= {ref, *pas}
    for ref, sh, cl_nets, pas in dest_regions:
        area = sh.buffer(0.25)
        moved_vias = [t for t in b.GetTracks() if t.m_Uuid.AsString() in moved_uuid and t.Type() == pcbnew.PCB_VIA_T]
        vpts = shapely.MultiPoint([(mm(v.GetPosition().x), mm(v.GetPosition().y)) for v in moved_vias]) if moved_vias else None
        for t in list(b.GetTracks()):
            if t.m_Uuid.AsString() in moved_uuid:
                continue
            n = t.GetNetname()
            if 'DRAM_' in n:
                continue
            if t.Type() == pcbnew.PCB_VIA_T:
                g = Point(mm(t.GetPosition().x), mm(t.GetPosition().y))
                hit = area.intersects(g)
            else:
                g = LineString([(mm(t.GetStart().x), mm(t.GetStart().y)), (mm(t.GetEnd().x), mm(t.GetEnd().y))])
                lay = t.GetLayer()
                hit = (lay == pcbnew.B_Cu and area.intersects(g)) or \
                      (vpts is not None and g.distance(vpts) < 0.45 and area.intersects(g))
            if hit:
                report['ripped_nets'].add(n)
                report['ripped_items'] += 1
                b.RemoveNative(t)
    # top-side courtyard collisions of moved passives with other top parts
    tops = [(f.GetReference(), crt(f)) for f in b.GetFootprints() if not f.IsFlipped()]
    for ref, sh, cl_nets, pas in dest_regions:
        for r in pas:
            c = dict(tops)[r]
            for r2, c2 in tops:
                if r2 in moved_refs:
                    continue
                if c.intersection(c2).area > 0.01:
                    report['top_collisions'].append(f'{r}~{r2}')
    # bottom collisions between DRAM/U1 and other bottom items, and board outline
    bots = {f.GetReference(): crt(f) for f in b.GetFootprints() if f.IsFlipped()}
    edge = b.GetBoardEdgesBoundingBox()
    ob = box(mm(edge.GetX()), mm(edge.GetY()), mm(edge.GetRight()), mm(edge.GetBottom()))
    report['bga_gaps'] = {f'{a}-{c}': round(bots[a].distance(bots[c]), 2) for a in bots for c in bots if a < c}
    report['inside_outline'] = all(ob.contains(v) for v in bots.values())
    report['south_strip_hit'] = [r for r, v in bots.items() if r == 'U3' and v.intersects(box(60, 128, 126, 200))]
    report['ripped_nets'] = sorted(report['ripped_nets'])
    pcbnew.SaveBoard(dst, b)
    print(json.dumps(report, indent=1))


if __name__ == '__main__':
    main()
