"""Invariants on kicad/imx8nano.routed.kicad_pcb, the committed routed board.

The routed board is a derived artefact: `tools/route.sh` makes it from the generated board with a
fixed sequence of kopt commands (docs/stackup.md "Routing"). It is committed so that a reviewer can
open it without a two-hour run, which means it also has to be *checked* like any other committed
file -- a routed board that quietly grew a track across the 3V3 plane, moved a part it may not
move, or put a part on the bottom would otherwise sit in the tree looking fine.

Every test here is skipped when the file is absent, so the tree is still green before the first
route. What is not here, because it needs KiCad rather than a parse: DRC and the unrouted count.
`kopt check kicad/imx8nano.routed.kicad_pcb sides vias reload unrouted drc length power --base
kicad/imx8nano.kicad_pcb` is what runs those, and tools/route.sh ends with exactly that.
"""

import pytest
from pathlib import Path
from gen import sexp, board

ROOT = Path(__file__).resolve().parents[1]
PCB = ROOT / "kicad/imx8nano.kicad_pcb"
ROUTED = ROOT / "kicad/imx8nano.routed.kicad_pcb"

pytestmark = pytest.mark.skipif(
    not ROUTED.exists(), reason="kicad/imx8nano.routed.kicad_pcb not committed yet"
)


@pytest.fixture(scope="module")
def routed():
    return sexp.parse(ROUTED.read_text())


@pytest.fixture(scope="module")
def generated():
    return sexp.parse(PCB.read_text())


def _footprints(tree):
    out = {}
    for f in sexp.find(tree, "footprint"):
        ref = next((p[2] for p in sexp.find(f, "property") if p[1] == "Reference"), None)
        at = sexp.find1(f, "at")
        # rotation modulo 360: KiCad writes J2's 270 back as -90, which is the same part in the
        # same orientation, and a test that calls that a move is a test nobody will believe.
        out[ref] = (
            sexp.find1(f, "layer")[1],
            float(at[1]),
            float(at[2]),
            (float(at[3]) if len(at) > 3 else 0.0) % 360,
        )
    return out


def test_no_tracks_on_the_plane_layers(routed):
    """In1/In4 are GND and In3 is the +3V3 plane with the VDD_SOC island; a track on any of them
    cuts the plane it crosses. kopt has no layer allow/deny for routing (docs/stackup.md "Plane
    roles and zones"), so this is the only thing that stops it -- and the reason it exists for the
    generated board too (tests/test_pcb.py has the same test, as a guard before the fact)."""
    for tag in ("segment", "arc"):
        for t in sexp.find(routed, tag):
            assert sexp.find1(t, "layer")[1] not in board.PLANE_NET, (tag, sexp.find1(t, "layer")[1])


def _kopt_cfg():
    import tomllib

    return tomllib.loads((ROOT / "kicad/kopt.toml").read_text())


def test_the_router_moves_only_what_it_may(routed, generated):
    """The real rule for a hand-off, which kopt's placement passes (`kopt place`, `route --place`,
    `--rubber-band-parts`) are allowed to exercise:
      * the same footprints, none changed side (everything stays on F.Cu);
      * only refs matching kicad/kopt.toml `[place] movable` moved, by at most `[gate] max_move`;
      * the frozen refs (`[place] freeze`: U1 with its fan-out, the card-edge and USB connectors,
        the mounting holes) did not move at all;
      * no footprint left the outline (the courtyard check is tests/test_pcb.py's, on the
        generated board; here every origin must be inside the board)."""
    import re

    cfg = _kopt_cfg()
    movable = re.compile(cfg["place"]["movable"])
    frozen = re.compile(cfg["place"]["freeze"])
    max_move = cfg["gate"]["max_move"]
    a, b = _footprints(generated), _footprints(routed)
    assert set(a) == set(b), set(a) ^ set(b)
    ox, oy = board.ORIGIN
    for ref in sorted(a, key=str):
        assert b[ref][0] == "F.Cu", (ref, "side")
        moved = ((a[ref][1] - b[ref][1]) ** 2 + (a[ref][2] - b[ref][2]) ** 2) ** 0.5
        if frozen.fullmatch(ref):
            assert moved < 1e-6 and a[ref][3] == pytest.approx(b[ref][3]), (ref, "frozen", moved)
        elif moved > 1e-6:
            assert movable.fullmatch(ref), (ref, "not movable", round(moved, 3))
            assert moved <= max_move + 1e-6, (ref, round(moved, 3), max_move)
        assert ox < b[ref][1] < ox + board.BOARD_X and oy < b[ref][2] < oy + board.BOARD_Y, ref


def test_nothing_is_on_the_bottom(routed):
    """Single-sided load, re-checked on the hand-off: no footprint on B.Cu."""
    bottom = sorted(r for r, (layer, *_xyr) in _footprints(routed).items() if layer.startswith("B."))
    assert bottom == []


def test_every_via_obeys_the_jlc_standard_via_policy():
    """Through vias only, none under 0.40 / 0.20, none in a pad (tools/via_policy.py)."""
    import via_policy

    assert via_policy.check(ROUTED) == []


def test_the_copper_stays_inside_the_board(routed):
    """Tracks and vias inside Edge.Cuts by the fab's copper-to-edge clearance. The one footprint
    allowed to overhang is J6's housing (gen.board.EDGE_OVERHANG), which is not copper."""
    ox, oy = board.ORIGIN
    clr = board.RULES["min_copper_edge_clearance"]
    lo_x, hi_x = ox + clr, ox + board.BOARD_X - clr
    lo_y, hi_y = oy + clr, oy + board.BOARD_Y - clr
    for tag in ("segment", "arc"):
        for t in sexp.find(routed, tag):
            w = float(sexp.find1(t, "width")[1]) / 2
            for k in ("start", "end", "mid"):
                p = sexp.find1(t, k)
                if p is None:
                    continue
                x, y = float(p[1]), float(p[2])
                assert lo_x - 1e-6 <= x - w and x + w <= hi_x + 1e-6, (tag, x, y)
                assert lo_y - 1e-6 <= y - w and y + w <= hi_y + 1e-6, (tag, x, y)
    for v in sexp.find(routed, "via"):
        at = sexp.find1(v, "at")
        r = float(sexp.find1(v, "size")[1]) / 2
        x, y = float(at[1]), float(at[2])
        assert lo_x - 1e-6 <= x - r and x + r <= hi_x + 1e-6, ("via", x, y)
        assert lo_y - 1e-6 <= y - r and y + r <= hi_y + 1e-6, ("via", x, y)


def test_the_routed_board_is_actually_routed(routed, generated):
    """A sanity floor, so an empty or truncated hand-off cannot pass the rest of this file by having
    no copper to object to. The committed board has thousands of segments on the three routing
    layers and none on the planes."""
    segs = sexp.find(routed, "segment")
    assert len(segs) > 3000, len(segs)
    # the generated board's only copper is U1's dog-bone fan-out: stubs on F.Cu
    assert {sexp.find1(s, "layer")[1] for s in sexp.find(generated, "segment")} <= {"F.Cu"}
    layers = {sexp.find1(s, "layer")[1] for s in segs}
    assert layers <= {"F.Cu", "In2.Cu", "B.Cu"}, layers


def test_every_net_the_copper_names_is_a_net_of_the_generated_board(routed, generated):
    """No copper on a net the schematic does not have. KiCad 10 saves a board with no net table at
    all -- a pad or a track names its net directly -- so this compares the names the routed copper
    uses against the generated board's net list rather than comparing net codes, which no longer
    exist in the written file."""
    want = {n[2] for n in sexp.find(generated, "net")}
    assert len(want) > 300, len(want)  # the generated board does still have a table
    got = set()
    for tag in ("segment", "arc", "via"):
        for t in sexp.find(routed, tag):
            n = sexp.find1(t, "net")
            if n is not None:
                got.add(n[1] if len(n) == 2 else n[2])
    assert got, "no copper carries a net name"
    assert got <= want, sorted(got - want)
