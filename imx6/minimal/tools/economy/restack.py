"""Re-role the six copper layers (JLC06161H-3313) and strip what no longer belongs on them. Idempotent.

  tools/kpy.sh tools/economy/restack.py [BOARD.kicad_pcb]       (edits in place)

  L1 F.Cu    signal            L4 In3 L4_PWR   power areas (zones only; power-net tracks allowed, no signal)
  L2 In1 L2_GND  GND plane     L5 In4 L5_GND   GND plane
  L3 In2 L3_SIG  signal        L6 B.Cu         signal

Before: In1 and In4 were signal layers with a GND fill, In2 the GND plane.  Now In1/In4 are unbroken GND planes, so
every track on them is deleted (that is what 'two ground layers' costs: the nets lose those copper runs and become
unrouted again), In2's GND zone is deleted (the layer is signal), In3 loses its signal tracks.  Copper that is left
dangling by that (dead-end stubs, vias that only linked deleted copper) is pruned the same way KiCad's dangling check
would flag it.  Prints a JSON summary.
"""
import collections
import json
import math
import re
import sys

import pcbnew

from common import LAYERS, board_path
from power_table import is_power

MM = pcbnew.FromMM
NAMES = {pcbnew.F_Cu: 'F.Cu', pcbnew.In1_Cu: 'In1.Cu', pcbnew.In2_Cu: 'In2.Cu', pcbnew.In3_Cu: 'In3.Cu',
         pcbnew.In4_Cu: 'In4.Cu', pcbnew.B_Cu: 'B.Cu'}
IDS = {v: k for k, v in NAMES.items()}


def relabel(b):
    for k, (name, role) in LAYERS.items():
        lid = IDS[k]
        b.SetLayerName(lid, name)
        if k in ('In1.Cu', 'In3.Cu', 'In4.Cu'):
            b.SetLayerType(lid, pcbnew.LT_POWER)
        elif k != 'F.Cu' and k != 'B.Cu':
            b.SetLayerType(lid, pcbnew.LT_SIGNAL)


def strip(b):
    n = collections.Counter()
    for t in list(b.GetTracks()):
        if t.Type() == pcbnew.PCB_VIA_T:
            continue
        L = t.GetLayer()
        kill = L in (pcbnew.In1_Cu, pcbnew.In4_Cu) or (L == pcbnew.In3_Cu and not (is_power(t.GetNetname()) and t.GetNetname() != 'GND'))
        if kill:
            n[NAMES[L]] += 1
            b.RemoveNative(t)
    for z in list(b.Zones()):
        if z.GetLayer() == pcbnew.In2_Cu and not z.GetIsRuleArea():
            n['zone In2 ' + z.GetNetname()] += 1
            b.RemoveNative(z)
    return n


class Prune:
    """iteratively delete dead-end track runs and vias connected on fewer than two layers (pure-python geometry on
    data pulled out of pcbnew once per pass; pad/zone containment is cached per point)"""
    def __init__(self, b):
        self.b = b
        self.pads = collections.defaultdict(list)
        for f in b.GetFootprints():
            for p in f.Pads():
                self.pads[p.GetNetname()].append(p)
        self.zones = collections.defaultdict(list)
        for z in b.Zones():
            if not z.GetIsRuleArea() and z.GetNetname():
                self.zones[z.GetNetname()].append(z)
        self.cache = {}

    def on_pad_or_zone(self, net, L, pt):
        k = (net, L, pt.x, pt.y)
        r = self.cache.get(k)
        if r is None:
            r = any(p.IsOnLayer(L) and p.HitTest(pt) for p in self.pads[net]) or \
                any(z.IsOnLayer(L) and z.Outline().Contains(pt) for z in self.zones[net])
            self.cache[k] = r
        return r

    @staticmethod
    def seg_dist(px, py, x0, y0, x1, y1):
        dx, dy = x1 - x0, y1 - y0
        L2 = dx * dx + dy * dy
        t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((px - x0) * dx + (py - y0) * dy) / L2))
        return math.hypot(px - (x0 + t * dx), py - (y0 + t * dy))

    def run(self):
        b = self.b
        removed = collections.Counter()
        while True:
            segs = collections.defaultdict(list)       # (net, layer) -> [(x0,y0,x1,y1,obj)]
            ends = collections.Counter()                # (net, layer, x, y) -> number of track ends there
            vias = []
            for t in b.GetTracks():
                if t.Type() == pcbnew.PCB_VIA_T:
                    vias.append(t)
                    continue
                s, e = t.GetStart(), t.GetEnd()
                segs[(t.GetNetname(), t.GetLayer())].append((s.x, s.y, e.x, e.y, t))
                ends[(t.GetNetname(), t.GetLayer(), s.x, s.y)] += 1
                ends[(t.GetNetname(), t.GetLayer(), e.x, e.y)] += 1
            vkeys = collections.defaultdict(list)
            for v in vias:
                p = v.GetPosition()
                vkeys[(v.GetNetname(), p.x, p.y)].append(v)

            def end_ok(t, pt):
                net, L = t.GetNetname(), t.GetLayer()
                if ends[(net, L, pt.x, pt.y)] > 1:
                    return True
                if (net, pt.x, pt.y) in vkeys:
                    return True
                for x0, y0, x1, y1, o in segs[(net, L)]:
                    if o is not t and self.seg_dist(pt.x, pt.y, x0, y0, x1, y1) <= 2:
                        return True
                return self.on_pad_or_zone(net, L, pt)

            dead = []
            for lst in segs.values():
                for *_, t in lst:
                    if not (end_ok(t, t.GetStart()) and end_ok(t, t.GetEnd())):
                        dead.append(('track', t))
            for v in vias:
                net, p = v.GetNetname(), v.GetPosition()
                layers = set()
                for L in IDS.values():
                    if ends.get((net, L, p.x, p.y)) or any(self.seg_dist(p.x, p.y, x0, y0, x1, y1) <= 2
                                                          for x0, y0, x1, y1, _ in segs.get((net, L), ())):
                        layers.add(L)
                    elif self.on_pad_or_zone(net, L, p):
                        layers.add(L)
                if len(layers) < 2:
                    dead.append(('via', v))
            if not dead:
                return removed
            for k, it in dead:
                removed[k] += 1
                b.RemoveNative(it)


def main():
    path = board_path(sys.argv[1] if len(sys.argv) > 1 else None)
    b = pcbnew.LoadBoard(path)
    before = collections.Counter(NAMES[t.GetLayer()] for t in b.GetTracks() if t.Type() != pcbnew.PCB_VIA_T)
    nvias = sum(1 for t in b.GetTracks() if t.Type() == pcbnew.PCB_VIA_T)
    relabel(b)
    stripped = strip(b)
    pruned = Prune(b).run()
    after = collections.Counter(NAMES[t.GetLayer()] for t in b.GetTracks() if t.Type() != pcbnew.PCB_VIA_T)
    pcbnew.SaveBoard(path, b, True)
    print(json.dumps(dict(tracks_before=before, tracks_after=after, vias_before=nvias,
                          vias_after=sum(1 for t in b.GetTracks() if t.Type() == pcbnew.PCB_VIA_T),
                          stripped=stripped, pruned=pruned), indent=1))


if __name__ == '__main__':
    main()
