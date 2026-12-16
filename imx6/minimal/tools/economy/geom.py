"""pcbnew -> shapely helpers (mm)."""
import math

import pcbnew
import shapely
from shapely.geometry import Point, Polygon

MM = pcbnew.FromMM
mm = pcbnew.ToMM


def pad_poly(p, layer):
    """the pad's copper outline on `layer` as a shapely polygon (mm); falls back to the bounding box"""
    try:
        ps = p.GetEffectivePolygon(layer)
        o = ps.Outline(0)
        pts = [(mm(o.CPoint(i).x), mm(o.CPoint(i).y)) for i in range(o.PointCount())]
        if len(pts) >= 3:
            return Polygon(pts).buffer(0)
    except Exception:
        pass
    bb = p.GetBoundingBox()
    return shapely.box(mm(bb.GetX()), mm(bb.GetY()), mm(bb.GetRight()), mm(bb.GetBottom()))


def via_pt(v):
    return Point(mm(v.GetPosition().x), mm(v.GetPosition().y))


def smd_pads(b):
    """[(footprint ref, pad, layer, polygon)] of every SMD pad (copper on F.Cu or B.Cu only)"""
    out = []
    for f in b.GetFootprints():
        for p in f.Pads():
            if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD:
                lay = pcbnew.F_Cu if p.IsOnLayer(pcbnew.F_Cu) else pcbnew.B_Cu
                out.append((f.GetReference(), p, lay, pad_poly(p, lay)))
    return out


def vias_in_pads(b):
    """[(via, ref, pad)] for every via whose centre is inside an SMD pad"""
    pads = smd_pads(b)
    tree = shapely.STRtree([x[3] for x in pads])
    out = []
    for t in b.GetTracks():
        if t.Type() != pcbnew.PCB_VIA_T:
            continue
        pt = via_pt(t)
        for i in tree.query(pt):
            ref, p, lay, poly = pads[i]
            if poly.contains(pt):
                out.append((t, ref, p))
                break
    return out
