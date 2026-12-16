"""One via policy for the whole board, applied in place. Idempotent.   tools/kpy.sh tools/economy/vias.py [BOARD]

  every via   drill 0.30 mm, plain through via, tented front AND back (explicit per-via mode, not the board default)
  BGA fields  (U1/U2/U3 bounding box + 1 mm)           pad 0.40 mm   (hole + 0.10: JLC's minimum; 0.19 mm clear of a 0.35 ball)
  Power class (outside the BGA fields)                 pad 0.60 mm   ('power via')
  everything else                                      pad 0.45 mm   (hole + 0.15: JLC's preferred ring, no surcharge)
  PTH pads with a drill below 0.30 mm are drilled 0.30 mm (their copper grows to hole + 0.2 mm when it was smaller)

JLC source: jlcpcb.com/capabilities/pcb-capabilities 2026-12-16: "Via diameter should be 0.1mm(0.15mm preferred) larger
than Via hole size"; surcharge only for "0.1mm or 0.15mm hole size ... and 0.2mm or 0.25mm hole size with via diameter
less than 0.45mm".
"""
import collections
import json
import sys

import pcbnew

from common import VIA_DRILL, VIA_DIA, VIA_DIA_BGA, POWER_VIA_DIA, MIN_DRILL, board_path
from power_table import is_power

MM = pcbnew.FromMM


def bga_boxes(b, margin=1.0):
    out = []
    for f in b.GetFootprints():
        if f.GetReference() in ('U1', 'U2', 'U3'):
            bb = f.GetBoundingBox(False)
            bb.Inflate(MM(margin))
            out.append(bb)
    return out


def main():
    path = board_path(sys.argv[1] if len(sys.argv) > 1 else None)
    b = pcbnew.LoadBoard(path)
    boxes = bga_boxes(b)
    n = collections.Counter()
    for t in b.GetTracks():
        if t.Type() != pcbnew.PCB_VIA_T:
            continue
        pos = t.GetPosition()
        if any(bb.Contains(pos) for bb in boxes):
            d, kind = VIA_DIA_BGA, 'bga'
        elif is_power(t.GetNetname()) and t.GetNetname() != 'GND':
            d, kind = POWER_VIA_DIA, 'power'
        else:
            d, kind = VIA_DIA, 'std'
        t.SetDrill(MM(VIA_DRILL))
        t.SetWidth(MM(d))
        t.SetFrontTentingMode(pcbnew.TENTING_MODE_TENTED)
        t.SetBackTentingMode(pcbnew.TENTING_MODE_TENTED)
        n[kind] += 1
    pads = 0
    for f in b.GetFootprints():
        for p in f.Pads():
            dr = p.GetDrillSize()
            if 0 < min(dr.x, dr.y) < MM(MIN_DRILL) and p.GetAttribute() != pcbnew.PAD_ATTRIB_NPTH:
                p.SetDrillSize(pcbnew.VECTOR2I(max(dr.x, MM(MIN_DRILL)), max(dr.y, MM(MIN_DRILL))))
                sz = p.GetSize(pcbnew.F_Cu)
                p.SetSize(pcbnew.F_Cu, pcbnew.VECTOR2I(max(sz.x, MM(MIN_DRILL + 0.2)), max(sz.y, MM(MIN_DRILL + 0.2))))
                pads += 1
    pcbnew.SaveBoard(path, b, True)
    print(json.dumps(dict(vias=dict(n), pad_drills_raised=pads)))


if __name__ == '__main__':
    main()
