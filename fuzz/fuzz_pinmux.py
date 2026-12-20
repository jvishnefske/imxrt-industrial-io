"""Fuzz the fsl_iomuxc.h extractor (tools/rt1062_pinmux.py build) with the
real pad list from data/rt1062_balls.csv.

Oracles: build() never raises; each row's pad + "_" + function rebuilds a
symbol that matched, pads are known, register columns are 0x-hex, and rows
are sorted by (pad, alt).
"""

import re
import sys

import atheris

import _common

_common.setup_environment()

with atheris.instrument_imports(include=["gen", "rt1062_pinmux"]):
    import rt1062_pinmux
    from gen import balls

PADS = {r["name"] for r in balls.load_balls() if r["name"].startswith("GPIO_")} | {"SNVS_WAKEUP"}
_HEX = re.compile(r"0x[0-9A-F]+")


def TestOneInput(data: bytes) -> None:
    text = data.decode("utf-8", "replace")
    rows, unknown = rt1062_pinmux.build(text, PADS)
    for row in rows:
        if row["pad"] not in PADS:
            raise AssertionError(f"unknown pad {row['pad']!r}")
        if f"IOMUXC_{row['pad']}_{row['function']}" not in text:
            raise AssertionError(f"row does not come from the input: {row}")
        for col in ("mux_reg", "conf_reg", "input_reg"):
            if not _HEX.fullmatch(row[col]):
                raise AssertionError(f"{col}={row[col]!r}")
        if row["alt"] < 0 or row["input_val"] < 0:
            raise AssertionError(f"negative field in {row}")
    keys = [(r["pad"], r["alt"]) for r in rows]
    if keys != sorted(keys):
        raise AssertionError("rows not sorted")
    if any(any(sym.startswith(p + "_") for p in PADS) for sym in unknown):
        raise AssertionError("a matching symbol was reported unknown")


def main() -> None:
    atheris.Setup(sys.argv, TestOneInput)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
