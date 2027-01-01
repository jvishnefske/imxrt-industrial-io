"""Shared constants of the rex economy tooling (see ../../docs/economy.md for the sources)."""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))          # imx6/minimal
sys.path.insert(0, HERE)
sys.path.append(os.path.join(ROOT, '..', '..', 'tools'))          # safe_paths

from safe_paths import checked_path  # noqa: E402

# ---- JLCPCB multilayer capability (https://jlcpcb.com/capabilities/pcb-capabilities, read 2026-12-16)
MIN_DRILL = 0.30            # owner's requirement: smallest hole on the board (JLC offers 0.15; 0.2/0.25 with pad < 0.45 cost more)
VIA_DRILL = 0.30
VIA_DIA = 0.45              # general vias: 'Via diameter should be 0.1 mm (0.15 mm preferred) larger than the hole'
VIA_DIA_BGA = 0.40          # BGA dog-bones: hole + 0.10 (the minimum), so the pad keeps >= 0.1 mm from the ball pad
POWER_VIA_DIA = 0.60        # 'power via' 0.30 / 0.60
MIN_TRACK = 0.09            # 1 oz multilayer; '3 mil is acceptable in BGA fan-outs'
MIN_TRACK_BGA = 0.075
MASK_BRIDGE = 0.10          # min solder-mask web
BGA_PAD_TO_TRACK = 0.09     # multilayer minimum (0.1 mm recommended)

# ---- the stackup this board is built on (rex.kicad_pcb `stackup`, JLC06161H-3313)
LAYERS = {   # KiCad name -> (board layer name, role)
    'F.Cu': ('L1_TOP_SIG', 'signal'),
    'In1.Cu': ('L2_GND', 'GND plane'),
    'In2.Cu': ('L3_SIG', 'signal'),
    'In3.Cu': ('L4_PWR', 'power areas'),
    'In4.Cu': ('L5_GND', 'GND plane'),
    'B.Cu': ('L6_BOT_SIG', 'signal'),
}
BOTTOM_ALLOWED = ('U1', 'U2', 'U3')          # hand-soldered BGAs; nothing else may be on B.Cu
SOUTH_STRIP = (60.0, 126.0, 128.0)            # x0, x1, y0: keep-clear strip for the later 8-port RJ45 job


def board_path(arg=None):
    return checked_path(arg) if arg else os.path.join(ROOT, 'rex.kicad_pcb')
