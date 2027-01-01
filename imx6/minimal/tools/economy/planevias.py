"""Give every plane-connected SMD pad a via to its plane.  Idempotent.   tools/kpy_geo.sh tools/economy/planevias.py [BOARD]

A pad is plane-connected when its net is GND (planes L2/L5 everywhere) or has an L4 (In3) zone that contains the pad.
It is served when a via of its net lies within 1.5 mm; otherwise a dog-bone via (0.30 drill; 0.40 pad in the BGA
fields, 0.60 'power via' on Power-class nets elsewhere, 0.45 otherwise) is placed beside it by the DRC-in-the-loop
search of viajobs.py.  Pads that find no legal spot are listed (their net shows up unrouted).
"""
import collections
import json
import sys

import pcbnew
import shapely
from shapely.geometry import Point

from common import board_path, checked_path
from geom import mm, pad_poly
from power_table import is_power
from vias import bga_boxes
from viajobs import make_job, solve, padlayer
from power_zones import zone_poly


def main():
    path = board_path(next((a for a in sys.argv[1:] if a.endswith('.kicad_pcb')), None))
    logp = checked_path(sys.argv[sys.argv.index('--log') + 1]) if '--log' in sys.argv else None
    b = pcbnew.LoadBoard(path)
    zn = collections.defaultdict(list)
    for z in b.Zones():
        if z.IsOnLayer(pcbnew.In3_Cu) and not z.GetIsRuleArea():
            zn[z.GetNetname()].append(zone_poly(z))
    vias = collections.defaultdict(list)
    for t in b.GetTracks():
        if t.Type() == pcbnew.PCB_VIA_T:
            vias[t.GetNetname()].append((mm(t.GetPosition().x), mm(t.GetPosition().y)))
    boxes = bga_boxes(b)
    jobs = []
    for f in b.GetFootprints():
        for p in f.Pads():
            if p.GetAttribute() != pcbnew.PAD_ATTRIB_SMD:
                continue
            n = p.GetNetname()
            c = pad_poly(p, padlayer(p)).centroid
            if not (n == 'GND' or any(poly.contains(c) for poly in zn.get(n, ()))):
                continue
            if any((vx - c.x) ** 2 + (vy - c.y) ** 2 <= 1.5 ** 2 for vx, vy in vias[n]):
                continue
            in_bga = any(bb.Contains(pcbnew.VECTOR2I(p.GetX(), p.GetY())) for bb in boxes)
            pwr = is_power(n) and n != 'GND'
            dia = 0.40 if in_bga else 0.45        # a via's current is set by its drill+plating, not its pad: pad-plane vias stay 0.45 even on power
            w = 0.2 if in_bga else (0.25 if pwr else 0.20)
            j = make_job(b, f, p, n, w, dia)
            j['ref'] = f.GetReference()
            jobs.append(j)
    failed = solve(b, jobs, path)
    # BGA balls whose four pockets are taken: tie them to a same-net via in a neighbouring pocket (stub only, no new via)
    shared = 0
    sj = []
    vl = collections.defaultdict(list)
    for t in b.GetTracks():
        if t.Type() == pcbnew.PCB_VIA_T:
            vl[t.GetNetname()].append((mm(t.GetPosition().x), mm(t.GetPosition().y)))
    for j in failed:
        if j['ref'] in ('U1', 'U2', 'U3'):
            c = pad_poly(j['pad'], padlayer(j['pad'])).centroid
            near = sorted((((vx - c.x) ** 2 + (vy - c.y) ** 2) ** 0.5, vx, vy) for vx, vy in vl[j['net']])
            near = [(x, y) for d, x, y in near if d <= 0.9]
            if near:
                sj.append(make_job(b, j['fp'], j['pad'], j['net'], j['w'], j['dia'], share=near))
                sj[-1]['ref'] = j['ref']
    failed_share = solve(b, sj, path) if sj else []
    shared = len(sj) - len(failed_share)
    failed = [j for j in failed if j not in [x for x in sj]] + failed_share if False else \
        [j for j in failed if not any(s['pad'] is j['pad'] and s['done'] for s in sj)]
    pcbnew.SaveBoard(path, b, True)
    s = dict(pads_needing_via=len(jobs), placed=len(jobs) - len(failed), of_which_shared_with_neighbour_via=shared, failed=len(failed),
             failed_pads=sorted(f"{j['ref']}.{j['pad'].GetNumber()}:{j['net']}" for j in failed))
    print(json.dumps(s))
    if logp:
        json.dump(s, open(logp, 'w'), indent=1)


if __name__ == '__main__':
    main()
