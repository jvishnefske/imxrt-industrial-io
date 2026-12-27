"""Delete the tracks/vias that break a rule, then prune what that leaves dangling.  Iterates until DRC has none of the
fixable violations left (or MAXIT passes).   tools/kpy.sh tools/economy/cleanup.py [BOARD] [--types clearance,track_width,...]

A violation is fixed by deleting ONE of its two items, never a pad: the track or via whose net is not GND/power
(so plane connections survive), else the narrower track, else the via.  The nets that lose copper become unrouted
again (that is the price of tightening a rule on a layout drawn to the old one); nothing is moved or resized here.
Prints the per-pass counts as JSON; drc.py (a separate process) provides the violation list.
"""
import collections
import json
import os
import re
import subprocess
import sys
import tempfile

import pcbnew

from common import board_path, HERE
from restack import Prune
from power_table import is_power

FIX = {'solder_mask_bridge', 'clearance', 'track_width', 'items_not_allowed', 'drill_out_of_range', 'via_diameter', 'annular_width',
       'hole_clearance', 'hole_to_hole', 'copper_edge_clearance', 'shorting_items'}


def drc_json(board):
    # drc.py writes the report to a path we name; a private directory keeps that name from being taken first.
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, 'drc.json')
        subprocess.run([sys.executable if False else 'python3', os.path.join(HERE, 'drc.py'), board, '--json', out],
                       check=True, capture_output=True)
        with open(out) as f:
            return json.load(f)


def pick(b, items, by_uuid):
    objs = [by_uuid[it['uuid']] for it in items if it['uuid'] in by_uuid]
    if not objs:
        return None

    def key(o):                      # lower = delete first
        n = o.GetNetname()
        keep = (n == 'GND') or is_power(n)
        w = o.GetWidth() if o.Type() != pcbnew.PCB_VIA_T else 10 ** 9
        return (keep, o.Type() == pcbnew.PCB_VIA_T, w)
    return min(objs, key=key)


def main():
    path = board_path(next((a for a in sys.argv[1:] if a.endswith('.kicad_pcb')), None))
    types = set(FIX)
    if '--types' in sys.argv:
        types = set(sys.argv[sys.argv.index('--types') + 1].split(','))
    hist = []
    for it in range(12):
        rep = drc_json(path)
        bad = [v for v in rep['violations'] if v['type'] in types]
        if not bad:
            break
        b = pcbnew.LoadBoard(path)
        by_uuid = {t.m_Uuid.AsString(): t for t in b.GetTracks()}
        kill = {}
        for v in bad:
            o = pick(b, v['items'], by_uuid)
            if o is not None:
                kill[o.m_Uuid.AsString()] = o
        # a violation whose two items are both already marked needs only one deletion: keep the first pick per pair
        for v in bad:
            ids = [i['uuid'] for i in v['items'] if i['uuid'] in kill]
            if len(ids) == 2 and ids[0] != ids[1]:
                kill.pop(ids[1], None)
        n = collections.Counter(v['type'] for v in bad)
        for o in kill.values():
            b.RemoveNative(o)
        pr = Prune(b).run()
        pcbnew.SaveBoard(path, b, True)
        hist.append(dict(pass_=it + 1, violations=dict(n), deleted=len(kill), pruned=dict(pr)))
    print(json.dumps(hist, indent=1))


if __name__ == '__main__':
    main()
