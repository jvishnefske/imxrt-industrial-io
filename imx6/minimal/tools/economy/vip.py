"""Move every via that sits inside an SMD pad (via-in-pad) to a dog-bone beside the pad.   Idempotent.
   tools/kpy_geo.sh tools/economy/vip.py [BOARD] [--log OUT.json]
BGA balls (0.8 mm pitch): the four diagonal pockets, 0.566 mm from the ball.  Other pads: 8 directions x 3 reaches,
'outward' first.  A via with no legal candidate is deleted (its net is left unrouted) and listed in the log."""
import collections
import json
import sys

import pcbnew

from common import board_path, checked_path
from geom import vias_in_pads
from power_table import is_power
from restack import Prune
from viajobs import make_job, solve, padlayer


def main():
    path = board_path(next((a for a in sys.argv[1:] if a.endswith('.kicad_pcb')), None))
    logp = checked_path(sys.argv[sys.argv.index('--log') + 1]) if '--log' in sys.argv else None
    b = pcbnew.LoadBoard(path)
    jobs, olds = [], []
    for v, ref, pad in vias_in_pads(b):
        net = v.GetNetname()
        wide = net == 'GND' or is_power(net)
        old = v.GetPosition()
        att = [t for t in b.GetTracks() if t.Type() == pcbnew.PCB_TRACE_T and t.GetNetname() == net
               and t.GetLayer() != padlayer(pad) and (t.GetStart() == old or t.GetEnd() == old)]
        j = make_job(b, pad.GetParentFootprint(), pad, net, 0.2 if wide else 0.1, v.GetWidth(pcbnew.F_Cu) / 1e6,
                     att_old=att, old=old)
        j['ref'] = ref
        jobs.append(j)
        olds.append(v)
    for v in olds:
        b.RemoveNative(v)
    failed = solve(b, jobs, path)
    pr = Prune(b).run()
    pcbnew.SaveBoard(path, b, True)
    summary = dict(vias_in_pads=len(jobs), moved=len(jobs) - len(failed), deleted=len(failed),
                   moved_by_candidate=dict(collections.Counter(j['k'] for j in jobs if j['done'])),
                   deleted_refs=sorted(f"{j['ref']}.{j['pad'].GetNumber()}" for j in failed), pruned=dict(pr))
    print(json.dumps(summary))
    if logp:
        json.dump(summary, open(logp, 'w'), indent=1)


if __name__ == '__main__':
    main()
