"""Add tented 0.30/0.45 mm GND stitching vias between L2 (In1) and L5 (In4) along the board perimeter
and around the BGA footprints (U1, U2, U3).  Idempotent; DRC-in-the-loop.
  tools/kpy_geo.sh tools/economy/stitch.py [BOARD]

Never places a via in the reserved south-edge strip (y > 128, x 60..126; common.SOUTH_STRIP).
"""
import json
import math
import os
import shutil
import sys

import pcbnew
from shapely.geometry import Point

from common import BOTTOM_ALLOWED, SOUTH_STRIP, VIA_DIA, VIA_DRILL, board_path
from drc import run as drc_run
from geom import smd_pads
from viajobs import CHECK

MM = pcbnew.FromMM
mm = pcbnew.ToMM


def in_south_strip(x, y):
    x0, x1, y0 = SOUTH_STRIP
    return x0 <= x <= x1 and y > y0


def candidates(b):
    bb = b.GetBoardEdgesBoundingBox()
    x0, y0 = mm(bb.GetX()) + 1.5, mm(bb.GetY()) + 1.5
    x1, y1 = mm(bb.GetRight()) - 1.5, mm(bb.GetBottom()) - 1.5
    pts = []
    step = 8.0
    # four edges
    nx = max(2, int((x1 - x0) / step))
    ny = max(2, int((y1 - y0) / step))
    for i in range(nx + 1):
        x = x0 + (x1 - x0) * i / nx
        pts.append(('edge', x, y0, 4.0))
        pts.append(('edge', x, y1, 4.0))
    for j in range(1, ny):
        y = y0 + (y1 - y0) * j / ny
        pts.append(('edge', x0, y, 4.0))
        pts.append(('edge', x1, y, 4.0))
    # perimeter rings just outside each BGA courtyard (U1, U2, U3)
    for ref in BOTTOM_ALLOWED:
        fp = b.FindFootprintByReference(ref)
        if fp is None:
            continue
        cbb = fp.GetCourtyard(pcbnew.B_Cu).BBox()
        bx0, by0 = mm(cbb.GetX()) - 0.8, mm(cbb.GetY()) - 0.8
        bx1, by1 = mm(cbb.GetRight()) + 0.8, mm(cbb.GetBottom()) + 0.8
        bstep = 3.5
        bnx = max(2, int((bx1 - bx0) / bstep))
        bny = max(2, int((by1 - by0) / bstep))
        for i in range(bnx + 1):
            x = bx0 + (bx1 - bx0) * i / bnx
            pts.append((f'bga-{ref}', x, by0, 2.2))
            pts.append((f'bga-{ref}', x, by1, 2.2))
        for j in range(1, bny):
            y = by0 + (by1 - by0) * j / bny
            pts.append((f'bga-{ref}', bx0, y, 2.2))
            pts.append((f'bga-{ref}', bx1, y, 2.2))
    return pts


def main():
    path = board_path(sys.argv[1] if len(sys.argv) > 1 else None)
    b = pcbnew.LoadBoard(path)
    gnd = b.FindNet('GND')
    existing = [(mm(t.GetPosition().x), mm(t.GetPosition().y))
                for t in b.GetTracks()
                if t.Type() == pcbnew.PCB_VIA_T and t.GetNetname() == 'GND']
    pads = [poly for _, _, _, poly in smd_pads(b)]

    added = []
    for tag, x, y, min_sep in candidates(b):
        if in_south_strip(x, y):
            continue
        if any(math.hypot(x - ex, y - ey) < min_sep for ex, ey in existing):
            continue
        pt = Point(x, y)
        if any(poly.distance(pt) < VIA_DIA / 2 + 0.15 for poly in pads):
            continue
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
        v.SetNet(gnd)
        v.SetViaType(pcbnew.VIATYPE_THROUGH)
        v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
        v.SetDrill(MM(VIA_DRILL))
        v.SetWidth(MM(VIA_DIA))
        v.SetFrontTentingMode(pcbnew.TENTING_MODE_TENTED)
        v.SetBackTentingMode(pcbnew.TENTING_MODE_TENTED)
        b.Add(v)
        added.append((tag, v))
        existing.append((x, y))

    # single DRC pass to reject any candidate that touches pads, copper, holes or board edge
    tmpd = '/tmp/w/stitch'
    os.makedirs(tmpd, exist_ok=True)
    src = os.path.dirname(path)
    for ext in ('kicad_pro', 'kicad_dru'):
        shutil.copy(os.path.join(src, 'rex.' + ext), os.path.join(tmpd, 'rex.' + ext))
    tmp = os.path.join(tmpd, 'rex.kicad_pcb')
    pcbnew.SaveBoard(tmp, b, True)
    rep = drc_run(tmp, refill=True)
    bad = set()
    for viol in rep['violations']:
        if viol['type'] in CHECK:
            for it in viol['items']:
                bad.add(it['uuid'])

    kept = {}
    rejected = 0
    for tag, v in added:
        if v.m_Uuid.AsString() in bad:
            b.RemoveNative(v)
            rejected += 1
        else:
            kept[tag] = kept.get(tag, 0) + 1

    pcbnew.SaveBoard(path, b, True)
    print(json.dumps(dict(tried=len(added), kept=sum(kept.values()), rejected=rejected, by_group=kept)))


if __name__ == '__main__':
    main()
