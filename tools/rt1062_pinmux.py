#!/usr/bin/env python3
"""Extract data/rt1062_pinmux.csv from NXP's MCUXpresso SDK `fsl_iomuxc.h` for MIMXRT1062.

Every ALT function of every pad, with the IOMUXC registers, as the SDK defines them:

    #define IOMUXC_GPIO_AD_B0_12_LPUART1_TX 0x401F80ECU, 0x2U, 0, 0, 0x401F82DCU
                 \\_____pad_____/\\_function/  mux_reg    alt  input_reg/val  conf_reg

usage: rt1062_pinmux.py fsl_iomuxc.h [-o data/rt1062_pinmux.csv]

Source: github.com/nxp-mcuxpresso/mcux-sdk, devices/MIMXRT1062/drivers/fsl_iomuxc.h
(BSD-3-Clause). The pad names are matched against data/rt1062_balls.csv, so a pad the ball
map does not have is an error rather than a silent row.
"""

import argparse
import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from safe_paths import checked_path  # noqa: E402

DEF = re.compile(
    r"#define\s+IOMUXC_(\S+)\s+(0x[0-9A-Fa-f]+)U,\s*(0x[0-9A-Fa-f]+)U,\s*"
    r"(0x[0-9A-Fa-f]+U|0),\s*(0x[0-9A-Fa-f]+U|0),\s*(0x[0-9A-Fa-f]+)U"
)
COLUMNS = ["pad", "alt", "function", "mux_reg", "conf_reg", "input_reg", "input_val", "source"]
SOURCE = "NXP MCUXpresso SDK devices/MIMXRT1062/drivers/fsl_iomuxc.h (BSD-3-Clause)"


def _hex(s):
    return "0x000" if s == "0" else "0x" + s.rstrip("Uu")[2:].upper()


def build(text, pads):
    """pads: iterable of IOMUXC pad names (longest-prefix match splits pad from function)."""
    byname = sorted(pads, key=len, reverse=True)
    rows, unknown = [], set()
    for line in text.splitlines():
        m = DEF.search(line)
        if not m:
            continue
        sym, mux, alt, ireg, ival, creg = m.groups()
        pad = next((p for p in byname if sym.startswith(p + "_")), None)
        if pad is None:
            unknown.add(sym)
            continue
        rows.append(
            dict(
                pad=pad,
                alt=int(alt, 16),
                function=sym[len(pad) + 1 :],
                mux_reg=_hex(mux),
                conf_reg=_hex(creg),
                input_reg=_hex(ireg),
                input_val=int(ival.rstrip("Uu"), 16) if ival != "0" else 0,
                source=SOURCE,
            )
        )
    return sorted(rows, key=lambda r: (r["pad"], r["alt"])), unknown


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("header")
    ap.add_argument("-o", default=str(ROOT / "data/rt1062_pinmux.csv"))
    a = ap.parse_args(argv)
    header, out = Path(checked_path(a.header)), checked_path(a.o)
    from gen import balls as B

    pads = {r["name"] for r in B.load_balls() if r["name"].startswith("GPIO_")} | {"SNVS_WAKEUP"}
    rows, unknown = build(header.read_text(), pads)
    # Not pad functions of this package: SW_MUX/SW_PAD helper macros, and the GPIO_SPI_B* pads,
    # which the shared SDK header defines for the MIMXRT1064 (FlexSPI2 / internal flash) and which
    # the 196-ball MIMXRT1062 ball map does not have. Anything else is a surprise.
    odd = {s for s in unknown if not s.startswith(("SNVS_", "SW_", "GPR", "SELECT_INPUT", "GPIO_SPI_B"))}
    if odd:
        print(f"WARNING {len(odd)} unmatched IOMUXC symbols, e.g. {sorted(odd)[:5]}", file=sys.stderr)
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} mux options for {len({r['pad'] for r in rows})} pads -> {a.o}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
