"""Parse NXP IMX8MNCEC datasheet text (pdftotext -layout) into the ball CSV.

Source: i.MX 8M Nano Datasheet for Consumer Products, Rev. 5, 09/2022,
Table 75 (supply balls, 14x14) and Table 76 (functional balls, 14x14).
Usage: python -m gen.pinparse IMX8MNCEC.txt data/imx8mn_balls.csv
"""
import csv
import re
import sys
from pathlib import Path

BALL = r"[A-Z]{1,2}\d{1,2}"
ROW = re.compile(rf"^\s+(\S+)\s+({BALL})\s+(\S+(?: - \S+ V)?)\s+(\S+)\s+(\S+)\s+(\S+)\s*(.*)$")
COLS = ["ball", "name", "power_group", "ball_type", "default_mode",
        "default_function", "reset_state", "kicad_type", "group", "source"]
SOURCE = ("NXP IMX8MNCEC Rev5 Tables 75/76 (datasheet); signal balls cross-checked vs "
          "NXP BSDL IMX8MN 14X14 v1.0 (swolix/ebyst copy)")
NC_CSV = Path(__file__).resolve().parents[2] / "data" / "imx8mn_balls_nc_unverified.csv"


def _slice(text, start_pat, end_pat):
    lines = text.splitlines()
    s = next(i for i, l in enumerate(lines) if re.search(start_pat, l) and "Table" in l)
    e = next(i for i, l in enumerate(lines) if i > s and re.search(end_pat, l))
    return lines[s:e]


def parse_supplies(text):
    """Return {rail: [balls]} from Table 75 (14x14); handles wrapped ball lists."""
    lines = _slice(text, r"Table 75\. .*14 x 14 mm supplies", r"Table 76 shows")
    rails, cur = {}, None
    for l in lines:
        if not l.strip() or "Table 75" in l or "Supply Rail" in l or "Datasheet for" in l \
                or "NXP Semiconductors" in l or l.startswith("Package info"):
            continue
        if not l.startswith(" "):
            cur, rest = l.split(None, 1)
            rails.setdefault(cur, [])
        else:
            rest = l
        rails[cur].extend(re.findall(rf"\b{BALL}\b", rest))
    return rails


def group_of(name, ptype):
    n = name.upper()
    if ptype == "power":
        return "GND" if n == "VSS" else "POWER"
    for pre, g in [("DRAM_", "DDR"), ("ENET", "ENET"), ("SAI", "AUDIO"), ("SPDIF", "AUDIO"),
                   ("MIC", "AUDIO"), ("USB", "USB"), ("MIPI_DSI", "MIPI_DSI"),
                   ("MIPI_CSI", "MIPI_CSI"), ("SD1", "SD"), ("SD2", "SD"), ("SD3", "SD"),
                   ("NAND", "NAND"), ("ECSPI", "SPI"), ("I2C", "I2C"), ("UART", "UART"),
                   ("JTAG", "JTAG"), ("BOOT_MODE", "BOOT"), ("GPIO", "GPIO"),
                   ("PMIC", "SYSTEM"), ("POR", "SYSTEM"), ("ONOFF", "SYSTEM"),
                   ("RTC", "SYSTEM"), ("CLK", "CLOCK"), ("24M", "CLOCK"), ("TSENSOR", "ANALOG"),
                   ("TEST", "SYSTEM"), ("SNVS", "SYSTEM"), ("CCM", "CLOCK")]:
        if n.startswith(pre):
            return g
    return "MISC"


def parse_functional(text):
    lines = _slice(text, r"Table 76\. .*14 x 14 mm functional", r"5\.1\.3\s+i\.MX 8M Nano 14")
    rows = []
    for i, l in enumerate(lines):
        m = ROW.match(l)
        if not m:
            continue
        name, ball, pg, bt, dm, df, rs = m.groups()
        nxt = lines[i + 1] if i + 1 < len(lines) else ""
        if re.match(r"^\s{4,20}[A-Z0-9_]+\s*$", nxt):  # wrapped ball-name tail
            name += nxt.strip()
        rows.append(dict(ball=ball, name=name, power_group=pg, ball_type=bt,
                         default_mode=dm, default_function=df.strip(), reset_state=rs.strip()))
    return rows


def build(text):
    out = []
    for r in parse_functional(text):
        if r["name"] == "JTAG_TMS2":  # footnote 2 glued on by pdftotext
            r["name"] = "JTAG_TMS"
        r["kicad_type"] = "bidirectional" if r["ball_type"] in ("GPIO", "DDR") else "passive"
        r["group"] = group_of(r["name"], "sig")
        r["source"] = SOURCE
        out.append(r)
    for rail, balls in parse_supplies(text).items():
        for b in balls:
            out.append(dict(ball=b, name=rail, power_group="" if rail != "VSS" else "",
                            ball_type="POWER", default_mode="", default_function="",
                            reset_state="", kicad_type="power_in", group=group_of(rail, "power"),
                            source=SOURCE))
    out.sort(key=lambda r: (len(re.match(r"[A-Z]+", r["ball"]).group()), r["ball"][:0], 
                            re.match(r"[A-Z]+", r["ball"]).group(), int(re.search(r"\d+", r["ball"]).group())))
    if NC_CSV.exists():  # 66 NC balls not in datasheet tables (UNVERIFIED, see docs/pin-data.md)
        out.extend(csv.DictReader(open(NC_CSV, newline="")))
    return out


def main(argv):
    text = open(argv[1], encoding="utf-8").read()
    rows = build(text)
    with open(argv[2], "w", newline="") as f:
        w = csv.DictWriter(f, COLS)
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} balls written, {len({r['ball'] for r in rows})} unique")


if __name__ == "__main__":
    main(sys.argv)
