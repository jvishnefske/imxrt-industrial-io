"""Spike (upper bound): delete top-side parts and foreign F.Cu/In2 tracks/vias that block DRAM ball pockets.

  kpy.sh clear_fields.py IN OUT [--parts C102,C104,...] [--strays]
Regions: U1 DRAM corner (x 96..111, y 104..111.6) and the U2/U3 courtyards.
--strays: remove non-power foreign tracks/vias (F.Cu, In2, B.Cu) inside the regions.
--vddsoc: also remove +1V1_VDDSOC_CAP / +1V2_VDD_ARM_CAP F.Cu tracks in the U1 corner.
"""
import argparse
import json

import pcbnew
from shapely.geometry import LineString, Point, box

ap = argparse.ArgumentParser()
ap.add_argument('src')
ap.add_argument('dst')
ap.add_argument('--parts', default='')
ap.add_argument('--strays', action='store_true')
ap.add_argument('--vddsoc', action='store_true')
ap.add_argument('--bigbox', action='store_true')
a = ap.parse_args()
b = pcbnew.LoadBoard(a.src)


def cbox(ref):
    f = b.FindFootprintByReference(ref)
    bb = f.GetCourtyard(pcbnew.B_CrtYd).BBox()
    return box(bb.GetX() / 1e6, bb.GetY() / 1e6, bb.GetRight() / 1e6, bb.GetBottom() / 1e6)


regions = [box(96, 104, 111, 111.6), cbox('U2'), cbox('U3')]
if a.bigbox:
    regions = [box(96, 104, 111, 111.6), box(85, 111.6, 137, 136), cbox('U2'), cbox('U3')]
rep = {'parts': [], 'tracks': 0, 'nets': set()}
for r in [x for x in a.parts.split(',') if x]:
    f = b.FindFootprintByReference(r)
    if f:
        b.RemoveNative(f)
        rep['parts'].append(r)
POWER = ('GND', '+1V5_DDR', '+DDR_VREF')
for t in list(b.GetTracks()):
    n = t.GetNetname()
    if 'DRAM_' in n:
        continue
    if t.Type() == pcbnew.PCB_VIA_T:
        g = Point(t.GetX() / 1e6, t.GetY() / 1e6)
        lay = None
    else:
        g = LineString([(t.GetStart().x / 1e6, t.GetStart().y / 1e6), (t.GetEnd().x / 1e6, t.GetEnd().y / 1e6)])
        lay = t.GetLayer()
    if not any(rg.intersects(g) for rg in regions):
        continue
    kill = False
    if a.strays and n not in POWER and not n.startswith('+'):
        kill = True
    if a.vddsoc and n in ('+1V1_VDDSOC_CAP', '+1V2_VDD_ARM_CAP') and lay == pcbnew.F_Cu and regions[0].intersects(g):
        kill = True
    if kill:
        rep['tracks'] += 1
        rep['nets'].add(n.split('/')[-1])
        b.RemoveNative(t)
rep['nets'] = sorted(rep['nets'])
pcbnew.SaveBoard(a.dst, b)
print(json.dumps(rep))
