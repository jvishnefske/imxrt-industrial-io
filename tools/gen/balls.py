"""Ball-map CSV loading and BGA grid helpers."""
import csv
import re
from pathlib import Path

# NXP 14x14 FCBGA row letters: I, O, Q, S, X, Z are skipped (27 rows).
ROW_LETTERS = "A B C D E F G H J K L M N P R T U V W Y AA AB AC AD AE AF AG".split()
NCOLS = 27

DEFAULT_CSV = Path(__file__).resolve().parents[2] / "data" / "imx8mn_balls.csv"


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
    m = re.fullmatch(r"([A-Z]{1,2})(\d{1,2})", ball)
    if not m or m.group(1) not in ROW_LETTERS or not 1 <= int(m.group(2)) <= NCOLS:
        raise ValueError(f"bad ball id {ball!r}")
    return ROW_LETTERS.index(m.group(1)), int(m.group(2)) - 1


def ball_xy(ball, pitch=0.5):
    """(x, y) in mm, centred on the package, +y down (KiCad footprint frame, top view, A1 top-left)."""
    r, c = split_ball(ball)
    return (c - (NCOLS - 1) / 2) * pitch, (r - (len(ROW_LETTERS) - 1) / 2) * pitch


GROUP_ORDER = ["DDR", "POWER", "GND", "USB", "ENET", "AUDIO", "SD", "NAND", "SPI", "I2C", "UART",
               "MIPI_DSI", "MIPI_CSI", "CLOCK", "JTAG", "BOOT", "SYSTEM", "GPIO", "ANALOG", "MISC"]
