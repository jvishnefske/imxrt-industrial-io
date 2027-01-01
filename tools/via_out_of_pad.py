"""Move every via out of the pad it was dropped into (post-route legaliser).

    python3 tools/via_out_of_pad.py ROUTED.kicad_pcb OUT.kicad_pcb [--report report.json]

Why this exists: kopt's plane fan-out (`fanout-v3`, `pattern-fanout`) puts a via in a pad whenever
that is the cheapest join, and has no switch to stop it ("via in pad is allowed on any pad" is a
design decision of the router). This board orders JLCPCB's standard via -- no filled-and-capped
via-in-pad (docs/stackup.md "Vias") -- so a routed board may not carry one (tools/via_policy.py).

For each via whose centre lies in a pad, the nearest legal seat outside every pad is searched on
rings round the pad centre, and the via moves there:
  * on the pad's copper layer a stub joins the pad centre to the new via;
  * on every other layer where a track ended at the old via centre, the track is extended from
    the old centre to the new one;
  * the via keeps its size and net.
A seat is legal when the new via, the stub and the extensions clear every foreign item by the
clearance the netclasses (or, inside U1's courtyard, the BGA rule) ask, the via hole keeps
`min_hole_clearance` from foreign copper and `min_hole_to_hole` from every other hole, the via
copper stays VIA_PAD_GAP from every pad (a solder-mask web, so the via does not wick paste), and
everything stays `min_copper_edge_clearance` inside the outline. A via with no legal seat within
MAX_STUB is removed, and its pad becomes an unrouted connection, which the report counts -- a via
in a pad is never kept. The result has to be gated by KiCad (tools/route.sh does: refill + DRC).
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gen import board, sexp  # noqa: E402
from gen.padvia import legalise  # noqa: E402
from safe_paths import checked_path  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("board")
    ap.add_argument("out")
    ap.add_argument("--report")
    a = ap.parse_args(argv)
    tree = sexp.parse(Path(checked_path(a.board)).read_text())
    rep = legalise(tree)
    Path(checked_path(a.out)).write_text(board.dump(tree) + "\n")
    print(
        f"via-in-pad: {rep['in_pad']} found, {rep['moved']} moved out (longest stub "
        f"{rep['max_stub']:.2f} mm), {len(rep['removed'])} removed (now unrouted)"
    )
    for r in rep["removed"]:
        print(f"  removed {r['net']} via in {r['pad']} at ({r['at'][0]:.3f}, {r['at'][1]:.3f})")
    if a.report:
        Path(checked_path(a.report)).write_text(json.dumps(rep, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
