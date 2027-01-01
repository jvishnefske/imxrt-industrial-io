"""v5/v6 board build: as build.py, with every option segment at its own track width.
usage: kpy.sh build5.py in.kicad_pcb sol.json opts.json gap.json out.kicad_pcb"""
import sys
from board_build import Build
b = Build(sys.argv)
b.options(own_width=True)
b.gap_legs()
b.save()
