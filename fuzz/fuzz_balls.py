"""Fuzz the BGA ball-id helpers (tools/gen/balls.py).

Oracles: split_ball raises only ValueError; an accepted id maps to a grid
cell, formats back to exactly the same id, and ball_xy lies on the package.
"""

import sys

import atheris

import _common

_common.setup_environment()

with atheris.instrument_imports(include=["gen"]):
    from gen import balls

_HALF = balls.BODY / 2


def TestOneInput(data: bytes) -> None:
    ball = data.decode("utf-8", "replace")
    try:
        row, col = balls.split_ball(ball)
    except ValueError:
        return
    if f"{balls.ROW_LETTERS[row]}{col + 1}" != ball:
        raise AssertionError(f"{ball!r} accepted but formats as another id")
    x, y = balls.ball_xy(ball)
    if not (-_HALF < x < _HALF and -_HALF < y < _HALF):
        raise AssertionError(f"{ball!r} at ({x}, {y}) is off the package")


def main() -> None:
    atheris.Setup(sys.argv, TestOneInput)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
