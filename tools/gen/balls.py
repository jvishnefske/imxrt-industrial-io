"""Ball-map CSV loading and BGA grid helpers for the MIMXRT1062CVL5B MAPBGA-196.

NXP 10 x 10 mm MAPBGA, 0.65 mm pitch, 14 x 14 full grid (196 balls). Row letters skip I and O.
The grid constants are module level because the footprint, the symbol and the tests all have to
agree on them; `data/rt1062_balls.csv` is the single source of ball names (docs/pin-data.md).
"""

import csv
import re
from pathlib import Path

ROW_LETTERS = "A B C D E F G H J K L M N P".split()  # 14 rows, I and O skipped
NCOLS = 14
PITCH = 0.65
BODY = 10.0

DEFAULT_CSV = Path(__file__).resolve().parents[2] / "data" / "rt1062_balls.csv"


def load_balls(path=DEFAULT_CSV):
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    seen = set()
    for r in rows:
        if r["ball"] in seen:
            raise ValueError(f"duplicate ball {r['ball']}")
        seen.add(r["ball"])
        split_ball(r["ball"])  # validates
    return rows


def split_ball(ball):
    # ASCII digits without a leading zero: "A01" or "A\u0661" (an Arabic-Indic one) would
    # otherwise name the same grid position as "A1" and slip past duplicate checks.
    m = re.fullmatch(r"([A-Z]{1,2})([1-9][0-9]?)", ball)
    if not m or m.group(1) not in ROW_LETTERS or not 1 <= int(m.group(2)) <= NCOLS:
        raise ValueError(f"bad ball id {ball!r}")
    return ROW_LETTERS.index(m.group(1)), int(m.group(2)) - 1


def ball_xy(ball, pitch=PITCH):
    """(x, y) in mm, centred on the package, +y down (KiCad footprint frame, top view, A1 top-left)."""
    r, c = split_ball(ball)
    return (c - (NCOLS - 1) / 2) * pitch, (r - (len(ROW_LETTERS) - 1) / 2) * pitch


def full_grid():
    return {f"{r}{c}" for r in ROW_LETTERS for c in range(1, NCOLS + 1)}


# Symbol unit order: the I/O pad banks first (that is what the pin map is written against),
# then the supplies, clocks, system and analog pins.
GROUP_ORDER = [
    "EMC",
    "AD_B0",
    "AD_B1",
    "B0",
    "B1",
    "SD_B0",
    "SD_B1",
    "USB",
    "CLOCK",
    "SYSTEM",
    "POWER",
    "GND",
    "MISC",
]
