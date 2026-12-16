"""Write the JLC06161H-3313 stackup values into rex.kicad_pcb's `(stackup ...)` block. Idempotent text patch of the
four inner copper thicknesses (0.0175 -> 0.0152 mm, JLC's finished inner copper, https://jlcpcb.com/impedance); the
layer roles live in the layer names (restack.py).   python3 tools/economy/stackup.py [rex.kicad_pcb]
"""
import re
import sys

from common import board_path

p = board_path(sys.argv[1] if len(sys.argv) > 1 else None)
s = open(p).read()
n = 0
for k in ('In1.Cu', 'In2.Cu', 'In3.Cu', 'In4.Cu'):
    s, c = re.subn(r'(\(layer "%s"\n\t\t\t\t\(type "copper"\)\n\t\t\t\t\(thickness )[0-9.]+(\))' % re.escape(k), r'\g<1>0.0152\2', s, count=1)
    n += c
open(p, 'w').write(s)
print('patched', n, 'inner copper thicknesses')
