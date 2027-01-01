"""Board design settings and per-class via sizes of rex.kicad_pro for the JLC economy rules. Idempotent.
   python3 tools/economy/settings.py [rex.kicad_pro]"""
import json
import os
import sys

from common import ROOT, MIN_DRILL, VIA_DRILL, VIA_DIA, VIA_DIA_BGA, POWER_VIA_DIA, MIN_TRACK_BGA, MASK_BRIDGE, checked_path

p = checked_path(sys.argv[1]) if len(sys.argv) > 1 else os.path.join(ROOT, 'rex.kicad_pro')
d = json.load(open(p))
ds = d['board']['design_settings']
r = ds['rules']
r.update(min_through_hole_diameter=MIN_DRILL,           # the owner's smallest hole
         min_via_diameter=VIA_DIA_BGA,                  # BGA dog-bones 0.40 (hole + 0.10)
         min_via_annular_width=0.05,                    # 0.40 pad - 0.30 hole = 0.05 mm ring each side; JLC's rule is 'hole + 0.1'
         min_track_width=MIN_TRACK_BGA,                 # 3 mil: JLC accepts it in BGA fan-outs; the 0.09 mm rule elsewhere is in the .kicad_dru
         min_hole_to_hole=0.2,                          # JLC via hole to via hole 0.2 mm
         min_hole_clearance=0.2,                        # JLC via hole to track 0.2 mm
         solder_mask_min_width=MASK_BRIDGE)             # JLC mask web 0.10 mm
ds['via_dimensions'] = [{'diameter': VIA_DIA, 'drill': VIA_DRILL}, {'diameter': VIA_DIA_BGA, 'drill': VIA_DRILL},
                        {'diameter': POWER_VIA_DIA, 'drill': VIA_DRILL}]
for c in d['net_settings']['classes']:
    n = c['name']
    if n == 'Power':
        c.update(via_diameter=POWER_VIA_DIA, via_drill=VIA_DRILL)
    elif n.startswith('DRAM'):
        c.update(via_diameter=VIA_DIA_BGA, via_drill=VIA_DRILL)
    elif n.startswith('MOTOR'):
        c.update(via_diameter=0.8, via_drill=0.4)
    else:
        c.update(via_diameter=VIA_DIA, via_drill=VIA_DRILL)
json.dump(d, open(p, 'w'), indent=2)
open(p, 'a').write('\n')
print('ok')
