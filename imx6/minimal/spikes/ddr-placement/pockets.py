"""Spike: for every U1/U2/U3 DRAM ball without a router escape, list what blocks its 4 dog-bone pockets."""
import collections
import importlib.util
import sys

spec = importlib.util.spec_from_file_location('rs', '/home/j/.hermes/cache/scratch/imx6spike/route_spike.py')
rs = importlib.util.module_from_spec(spec)
sys.argv = ['x', sys.argv[1]]
spec.loader.exec_module(rs)
import pcbnew
from shapely.geometry import Point, LineString

r = rs.DdrRouter(sys.argv[1])
b = r.board
# blocking objects
objs = []
for fp in b.GetFootprints():
    for p in fp.Pads():
        if 'DRAM' in p.GetNetname() and 'ZQ' not in p.GetNetname() and fp.GetReference() in ('U1', 'U2', 'U3'):
            continue
        bb = p.GetBoundingBox()
        objs.append((f'pad {fp.GetReference()}.{p.GetNumber()} {p.GetNetname().split("/")[-1]} {"F" if p.IsOnLayer(pcbnew.F_Cu) else "B"}',
                     Point(p.GetX() / 1e6, p.GetY() / 1e6).buffer(max(bb.GetWidth(), bb.GetHeight()) / 2e6)))
for t in b.GetTracks():
    if t.GetNetname() in r.full_dram_set:
        continue
    if t.Type() == pcbnew.PCB_VIA_T:
        objs.append((f'via {t.GetNetname().split("/")[-1]}', Point(t.GetX() / 1e6, t.GetY() / 1e6).buffer(t.GetWidth(pcbnew.F_Cu) / 2e6)))
    else:
        objs.append((f'trk {b.GetLayerName(t.GetLayer())} {t.GetNetname().split("/")[-1]}',
                     LineString([(t.GetStart().x / 1e6, t.GetStart().y / 1e6), (t.GetEnd().x / 1e6, t.GetEnd().y / 1e6)]).buffer(t.GetWidth() / 2e6)))
why = collections.Counter()
missing = collections.Counter()
for short, plist in sorted(r.net_pads.items()):
    for ref, _pin, bx, by, _l in plist:
        if ref not in ('U1', 'U2', 'U3'):
            continue
        if ref == 'U1' and short in r.u1_bcu_escapes:
            continue
        if (short, ref) in r.dogbones:
            continue
        missing[ref] += 1
        reasons = []
        for dx, dy in ((-0.4, 0.4), (0.4, 0.4), (-0.4, -0.4), (0.4, -0.4)):
            pt = Point(bx + dx, by + dy)
            hits = sorted({n for n, g in objs if g.distance(pt) < 0.2 + 0.1})
            reasons.append(hits[:3] if hits else ['(free pocket, lost matching)'])
            for h in hits:
                why[h.split(' ')[0] + ' ' + ' '.join(h.split(' ')[2:3]) if h.startswith('pad') else ' '.join(h.split(' ')[:2] + h.split(' ')[2:3])] += 1
        print(ref, short, round(bx, 2), round(by, 2), reasons)
print('missing', dict(missing))
print(why.most_common(25))
