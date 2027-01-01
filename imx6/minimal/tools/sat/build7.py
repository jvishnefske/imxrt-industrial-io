"""v7 board build: option geometry + gap legs (layer per segment) + swap vias.
usage: kpy.sh build7.py in.kicad_pcb sol.json opts.json gap.json out.kicad_pcb"""
import sys
from board_build import Build
b = Build(sys.argv)
b.options(own_width=True)
for net in b.nets:
    for seg in b.gap['gap'][net]: b.track(net, *seg)
for x, y, net in b.gap.get('swapvias', []):
    if net in b.nets: b.via(net, x, y)
b.save()
