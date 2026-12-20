"""Fuzz the KiCad s-expression reader (tools/gen/sexp.py).

Oracles: parse() raises only ValueError; writing the tree back with
gen.board.dump and parsing again yields the same tree, with quoted strings and
bare atoms (Sym) kept distinct.
"""

import sys

import atheris

import _common

_common.setup_environment()

with atheris.instrument_imports(include=["gen"]):
    from gen import sexp
    from gen.board import dump


def _shape(node):
    if isinstance(node, list):
        return [_shape(c) for c in node]
    return (type(node) is sexp.Sym, str(node))


def TestOneInput(data: bytes) -> None:
    text = data.decode("utf-8", "replace")
    try:
        tree = sexp.parse(text)
    except ValueError:
        return
    written = dump(tree)
    again = sexp.parse(written)
    if _shape(again) != _shape(tree):
        raise AssertionError(f"round trip changed the tree:\n{text!r}\n{written!r}")


def main() -> None:
    atheris.Setup(sys.argv, TestOneInput)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
