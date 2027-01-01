"""Create/refresh the Power netclass in rex.kicad_pro and assign every power net to it. Idempotent.

  python3 tools/economy/netclasses.py [rex.kicad_pro] [--nets NETLIST.json]

Nets come from the board (`kpy.sh netclasses.py ... --board`) or, by default, from the schematic netlist kicad-cli
exports; the explicit-name patterns are generated from tools/economy/power_table.py so the class can never drift
from the table.  Wildcard patterns ('+*', '*/+*') are added too, so a rail added later is caught at once.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

from common import ROOT, checked_path
from power_table import MIN_WIDTH, POWER_CLEARANCE, VIA_DIA, VIA_DRILL, is_power

CLASS = 'Power'
GND_CLASS = 'GND'      # the return net: planes L2/L5; its tracks are pad stubs, so it does not get the 0.2 mm Power clearance
WILD = ['+*', '*/+*']
EXTRA_GLOBS = ['*PHASE*', '*/SW_3V0_SNVS', '*/BUCK5_SW', '*/USB_HOST_VBUS', '*/SWR_LX']


def net_names_from_schematic(kicad_cli):
    with tempfile.TemporaryDirectory() as t:
        out = os.path.join(t, 'n.xml')
        subprocess.run([kicad_cli, 'sch', 'export', 'netlist', '--format', 'kicadxml', '-o', out,
                        os.path.join(ROOT, 'rex.kicad_sch')], check=True, capture_output=True)
        return sorted({n.get('name') for n in ET.parse(out).getroot().find('nets')})


def apply(pro_path, nets):
    p = json.load(open(pro_path))
    ns = p['net_settings']
    classes = ns['classes']
    base = next(c for c in classes if c['name'] == 'Default')
    cls = next((c for c in classes if c['name'] == CLASS), None)
    if cls is None:
        cls = dict(base)
        classes.append(cls)
    cls.update(name=CLASS, track_width=MIN_WIDTH, clearance=POWER_CLEARANCE, via_diameter=VIA_DIA, via_drill=VIA_DRILL,
               priority=43)
    power = sorted(n for n in nets if is_power(n) and n != 'GND')
    gnd = next((c for c in classes if c['name'] == GND_CLASS), None)
    if gnd is None:
        gnd = dict(base)
        classes.append(gnd)
    gnd.update(name=GND_CLASS, track_width=0.2, clearance=0.09, via_diameter=VIA_DIA, via_drill=VIA_DRILL, priority=44)
    pats = [x for x in ns['netclass_patterns'] if x['netclass'] not in (CLASS, GND_CLASS)]
    # a power net must not also sit in a signal class (it was: +1V1_VDDSOC_CAP in HDMI, +DDR_VREF in DDR_VREF)
    pats = [x for x in pats if x['pattern'] not in set(power)]
    ns['netclass_patterns'] = pats + [{'netclass': CLASS, 'pattern': n} for n in WILD + EXTRA_GLOBS + power] + [{'netclass': GND_CLASS, 'pattern': 'GND'}]
    # the DDR_VREF class existed only for the one net now in Power
    if not any(x['netclass'] == 'DDR_VREF' for x in ns['netclass_patterns']):
        ns['classes'] = [c for c in ns['classes'] if c['name'] != 'DDR_VREF']
    json.dump(p, open(pro_path, 'w'), indent=2)
    open(pro_path, 'a').write('\n')
    return power


if __name__ == '__main__':
    import glob
    cli = os.environ.get('KICAD_CLI') or sorted(glob.glob('/nix/store/*-kicad-small-10.*/bin/kicad-cli'))[-1]
    pro = next((a for a in sys.argv[1:] if a.endswith('.kicad_pro')), os.path.join(ROOT, 'rex.kicad_pro'))
    power = apply(checked_path(pro), net_names_from_schematic(cli))
    print(len(power), 'power nets ->', CLASS)
