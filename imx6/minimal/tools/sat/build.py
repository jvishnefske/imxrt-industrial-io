"""pcbnew: add selected option geometry + gap doglegs to the board.
usage: kpy.sh build.py in.kicad_pcb sol.json opts.json gap.json out.kicad_pcb"""
import sys
from board_build import Build
b = Build(sys.argv)
b.options(own_width=False)
b.gap_legs()
b.save()
