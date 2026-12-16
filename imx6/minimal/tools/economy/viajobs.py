"""DRC-in-the-loop placement of dog-bone vias (shared by vip.py, planevias.py, stitch.py).

A Job asks for a via of the pad's net beside a pad, joined to the pad by a short stub.  solve() places candidate k of
every pending job, runs DRC (zones not refilled), and moves the jobs whose new copper violates anything on to
candidate k+1.  Jobs with no legal candidate fail (the caller decides: restore, delete, or report).
"""
import json
import math
import os
import shutil
import sys

import pcbnew
from shapely.geometry import Point

from drc import run as drc_run
from geom import MM, mm, pad_poly

CHECK = {'solder_mask_bridge', 'clearance', 'hole_clearance', 'hole_to_hole', 'shorting_items', 'annular_width', 'copper_edge_clearance',
         'items_not_allowed', 'via_diameter', 'drill_out_of_range', 'tracks_crossing', 'track_width', 'courtyards_overlap_x'}


def candidates_for(b, fp, pad, dia):
    c = pad_poly(pad, pcbnew.F_Cu if pad.IsOnLayer(pcbnew.F_Cu) else pcbnew.B_Cu).centroid
    cx, cy = c.x, c.y
    rv = dia / 2
    fx, fy = mm(fp.GetX()), mm(fp.GetY())
    out = []
    if fp.GetReference() in ('U1', 'U2', 'U3'):
        pocket = [(sx * 0.4, sy * 0.4) for sx in (1, -1) for sy in (1, -1)]
        pocket.sort(key=lambda d: -((cx + d[0] - fx) * d[0] + (cy + d[1] - fy) * d[1]))   # outer pockets first
        return [(cx + dx, cy + dy) for dx, dy in pocket]
    poly = pad_poly(pad, pcbnew.F_Cu if pad.IsOnLayer(pcbnew.F_Cu) else pcbnew.B_Cu)
    base = math.atan2(cy - fy, cx - fx) if (abs(cx - fx) + abs(cy - fy)) > 1e-6 else 0.0
    # snap 'outward' to the pad's own axes (pads are axis aligned or 90 degrees)
    base = round(base / (math.pi / 2)) * (math.pi / 2)
    order = [0, 1, -1, 2, -2, 3, -3, 4]
    for extra in (0.12, 0.35, 0.7):                      # first hugging the pad, then a longer stub
        for k in order:
            a = base + k * math.pi / 4
            d = (math.cos(a), math.sin(a))
            r = 0.0
            while poly.contains(Point(cx + d[0] * r, cy + d[1] * r)) and r < 5:
                r += 0.02
            r += rv + extra
            out.append((cx + d[0] * r, cy + d[1] * r))
    return out




def padlayer(p):
    return pcbnew.F_Cu if p.IsOnLayer(pcbnew.F_Cu) else pcbnew.B_Cu


def make_job(b, fp, pad, net, w, dia, drill=0.30, att_old=None, old=None, share=None):
    """att_old/old: tracks that must follow the via when it moves (they end at `old`)"""
    j = dict(fp=fp, pad=pad, net=net, w=w, dia=dia, drill=drill, old=old, k=0, new=None, done=False, failed=False)
    j['cand'] = candidates_for(b, fp, pad, dia) if share is None else share
    j['share'] = share is not None
    j['ends'] = [(t, t.GetStart(), t.GetEnd()) for t in (att_old or [])]
    return j


def solve(b, jobs, path, rounds=8, ncls=None):
    tmpd = '/tmp/w/viajobs'
    os.makedirs(tmpd, exist_ok=True)
    src = os.path.dirname(path)
    for ext in ('kicad_pro', 'kicad_dru'):
        shutil.copy(os.path.join(src, 'rex.' + ext), os.path.join(tmpd, 'rex.' + ext))
    for rnd in range(rounds):
        pend = [j for j in jobs if not j['done'] and not j['failed']]
        if not pend:
            break
        for j in pend:
            if j['k'] >= len(j['cand']):
                j['failed'] = True
                continue
            x, y = j['cand'][j['k']]
            v = None
            if not j.get('share'):          # share: the candidates are existing same-net vias, only a stub is added
                v = pcbnew.PCB_VIA(b)
                v.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
                v.SetNet(j['pad'].GetNet())
                v.SetViaType(pcbnew.VIATYPE_THROUGH)
                v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
                v.SetDrill(MM(j['drill']))
                v.SetWidth(MM(j['dia']))
                v.SetFrontTentingMode(pcbnew.TENTING_MODE_TENTED)
                v.SetBackTentingMode(pcbnew.TENTING_MODE_TENTED)
                b.Add(v)
            t = pcbnew.PCB_TRACK(b)
            c = pad_poly(j['pad'], padlayer(j['pad'])).centroid
            t.SetStart(pcbnew.VECTOR2I(MM(c.x), MM(c.y)))
            t.SetEnd(pcbnew.VECTOR2I(MM(x), MM(y)))
            t.SetWidth(MM(j['w']))
            t.SetLayer(padlayer(j['pad']))
            t.SetNet(j['pad'].GetNet())
            b.Add(t)
            for tr, s0, e0 in j['ends']:
                if s0 == j['old']:
                    tr.SetStart(pcbnew.VECTOR2I(MM(x), MM(y)))
                if e0 == j['old']:
                    tr.SetEnd(pcbnew.VECTOR2I(MM(x), MM(y)))
            j['new'] = (v, t)
        tmp = os.path.join(tmpd, 'rex.kicad_pcb')
        pcbnew.SaveBoard(tmp, b, True)
        rep = drc_run(tmp, refill=True)
        bad = set()
        for v in rep['violations']:
            if v['type'] in CHECK:
                for it in v['items']:
                    bad.add(it['uuid'])
        for j in pend:
            if j['failed'] or j['new'] is None:
                continue
            nv, nt = j['new']
            ids = {nt.m_Uuid.AsString()} | {t.m_Uuid.AsString() for t, _, _ in j['ends']}
            if nv is not None:
                ids.add(nv.m_Uuid.AsString())
            if ids & bad:
                if nv is not None:
                    b.RemoveNative(nv)
                b.RemoveNative(nt)
                for tr, s0, e0 in j['ends']:
                    tr.SetStart(s0)
                    tr.SetEnd(e0)
                j['new'] = None
                j['k'] += 1
            else:
                j['done'] = True
        print('round', rnd, 'placed', sum(1 for j in jobs if j['done']), 'pending',
              sum(1 for j in jobs if not j['done'] and not j['failed']), file=sys.stderr, flush=True)
    return [j for j in jobs if not j['done']]
