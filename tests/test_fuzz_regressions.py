"""Regression tests for inputs found by the fuzz targets in fuzz/."""

import pytest

from gen import balls as B, pinparse, sexp
from gen.board import dump


def test_sexp_leading_close_paren_is_valueerror_not_indexerror():
    with pytest.raises(ValueError, match="unbalanced"):
        sexp.parse(")")
    with pytest.raises(ValueError, match="unbalanced"):
        sexp.parse("(a))")


def test_dump_keeps_atoms_that_follow_a_list_in_place():
    """dump() used to hoist every atom in front of the sub-lists, so a KiCad 7
    `(fp_text ... (at 0 0) hide (effects ...))` came back reordered."""
    tree = sexp.parse(
        '(fp_text reference "REF**" (at 0 0) (layer "F.SilkS") hide (effects (font (size 1 1))))'
    )
    assert sexp.parse(dump(tree)) == tree
    assert dump(tree).index("hide") > dump(tree).index("(layer")


@pytest.mark.parametrize("ball", ["A01", "P014", "A١", "H７"])
def test_split_ball_rejects_aliases_of_real_balls(ball):
    """A leading zero or a non-ASCII digit named the same cell as e.g. 'A1'."""
    with pytest.raises(ValueError):
        B.split_ball(ball)


def test_pinparse_bare_row_keeps_ball_and_name_apart():
    """The no-function-row branch passed (name, ball) as (ball, name)."""
    text = "6.1.2\nXTALI   P11   — Analog\n6.2 "
    assert [(r["ball"], r["name"]) for r in pinparse.build(text)] == [("P11", "XTALI")]


def test_pinparse_rejects_balls_off_the_grid():
    text = "6.1.2\nVSS   I5, A1   Ground\n6.2 "
    with pytest.raises(ValueError, match="bad ball id"):
        pinparse.build(text)
