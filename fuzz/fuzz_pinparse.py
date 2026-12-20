"""Fuzz the datasheet contact-table parser (tools/gen/pinparse.py build).

Input is pdftotext-style text. Oracles: build() raises only ValueError (a
duplicate or off-grid ball); every row's ball is a real grid position and
appears once; rows come back sorted by name with every CSV column present.
"""

import sys

import atheris

import _common

_common.setup_environment()

with atheris.instrument_imports(include=["gen"]):
    from gen import balls, pinparse


def TestOneInput(data: bytes) -> None:
    text = data.decode("utf-8", "replace")
    try:
        rows = pinparse.build(text)
    except ValueError:
        return
    seen = set()
    for row in rows:
        balls.split_ball(row["ball"])
        if row["ball"] in seen:
            raise AssertionError(f"ball {row['ball']} emitted twice")
        seen.add(row["ball"])
        if set(row) != set(pinparse.COLUMNS):
            raise AssertionError(f"row columns {sorted(row)}")
    names = [r["name"] for r in rows]
    if names != sorted(names):
        raise AssertionError("rows not sorted by name")


def main() -> None:
    atheris.Setup(sys.argv, TestOneInput)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
