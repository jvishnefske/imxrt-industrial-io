"""Remove duplicate vias (same net, centres within 5 um) and any via still inside an SMD pad.  Idempotent.
   tools/kpy_geo.sh tools/economy/dedupe.py [BOARD]"""
import collections
import json
import sys

import pcbnew

from common import board_path
from geom import vias_in_pads
from restack import Prune


def main():
    path = board_path(next((a for a in sys.argv[1:] if a.endswith('.kicad_pcb')), None))
    b = pcbnew.LoadBoard(path)
    seen, dup = {}, 0
    for t in list(b.GetTracks()):
        if t.Type() != pcbnew.PCB_VIA_T:
            continue
        p = t.GetPosition()
        k = (t.GetNetname(), round(p.x / 5000), round(p.y / 5000))
        if k in seen:
            b.RemoveNative(t)
            dup += 1
        else:
            seen[k] = t
    vip = vias_in_pads(b)
    for v, ref, pad in vip:
        b.RemoveNative(v)
    pr = Prune(b).run()
    pcbnew.SaveBoard(path, b, True)
    print(json.dumps(dict(duplicates_removed=dup, via_in_pad_removed=[f'{r}.{p.GetNumber()}' for _, r, p in vip], pruned=dict(pr))))


if __name__ == '__main__':
    main()
