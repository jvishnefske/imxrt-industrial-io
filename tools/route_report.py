#!/usr/bin/env python3
"""What a routed board actually contains: copper per layer, vias, widths, and DRC against the base.

This is what produces the tables in docs/stackup.md "Routing", so the published figures are a
measurement of the committed file rather than a transcription of a router's log line.

    route_report.py                                  the committed routed board vs the generated one
    route_report.py ROUTED [BASE]                    any pair
    route_report.py ROUTED --drc r.json --base-drc b.json    add the DRC comparison by type
    route_report.py ... --json

With `--drc` the report compares violation counts by (severity, type) and lists what is new, which
is the gate the hand-off has to pass: **zero new ERRORS** against the unrouted board. New *warnings*
are expected and are not a defect -- most of the ~400 are `silk_over_copper` / `silk_overlap`, and
routing a board necessarily puts new copper under silkscreen that previously overlapped only pads,
so the same silk item pairs with a different copper item and counts as a new signature. Produce the
inputs with

    kicad-cli pcb drc --severity-all --refill-zones --format json -o r.json ROUTED
"""

import argparse
import collections
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from gen import sexp  # noqa: E402
from safe_paths import checked_path  # noqa: E402

PLANES = ("In1.Cu", "In3.Cu", "In4.Cu")


def copper(pcb):
    """Segments / arcs / vias of one board, grouped the way the docs table reports them."""
    t = sexp.parse(Path(pcb).read_text())
    segs = collections.Counter()
    width = collections.Counter()
    length = collections.Counter()
    for tag in ("segment", "arc"):
        for s in sexp.find(t, tag):
            layer = sexp.find1(s, "layer")[1]
            segs[layer] += 1
            width[round(float(sexp.find1(s, "width")[1]), 3)] += 1
            a, b = sexp.find1(s, "start"), sexp.find1(s, "end")
            if a and b:
                length[layer] += ((float(b[1]) - float(a[1])) ** 2 + (float(b[2]) - float(a[2])) ** 2) ** 0.5
    vias = collections.Counter()
    for v in sexp.find(t, "via"):
        vias[(round(float(sexp.find1(v, "size")[1]), 3), round(float(sexp.find1(v, "drill")[1]), 3))] += 1
    return dict(
        board=str(pcb),
        segments=dict(segs),
        total_segments=sum(segs.values()),
        widths={str(k): v for k, v in sorted(width.items())},
        length_mm={k: round(v, 1) for k, v in sorted(length.items())},
        total_length_mm=round(sum(length.values()), 1),
        vias={f"{d}/{k}": n for (d, k), n in sorted(vias.items())},
        total_vias=sum(vias.values()),
        on_plane_layers=sum(n for layer, n in segs.items() if layer in PLANES),
    )


def drc_types(path):
    d = json.load(open(path))
    c = collections.Counter((i["severity"], i["type"]) for i in d.get("violations") or [])
    return c, len(d.get("unconnected_items") or []), d


def signature(i):
    """A violation's identity for the new/gone comparison: its type plus the items it names, which
    is how `kopt check drc --base` decides whether a violation is new (position is not part of it --
    a silk warning that moved with its part is the same warning)."""
    return (i["type"], tuple(sorted(x.get("description", "") for x in i.get("items", []))))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("routed", nargs="?", default=str(ROOT / "kicad/imx8nano.routed.kicad_pcb"))
    ap.add_argument("base", nargs="?", default=str(ROOT / "kicad/imx8nano.kicad_pcb"))
    ap.add_argument("--drc", help="kicad-cli DRC json of the routed board")
    ap.add_argument("--base-drc", help="kicad-cli DRC json of the base board")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    out = {"routed": copper(checked_path(a.routed)), "base": copper(checked_path(a.base))}
    if a.drc:
        rc, run, rd = drc_types(checked_path(a.drc))
        out["drc_routed"] = {f"{s}/{t}": n for (s, t), n in sorted(rc.items())}
        out["unconnected_routed"] = run
        if a.base_drc:
            bc, bun, bd = drc_types(checked_path(a.base_drc))
            out["drc_base"] = {f"{s}/{t}": n for (s, t), n in sorted(bc.items())}
            out["unconnected_base"] = bun
            bs = {signature(i) for i in bd.get("violations") or []}
            new = [i for i in rd.get("violations") or [] if signature(i) not in bs]
            out["drc_new"] = {
                f"{s}/{t}": n
                for (s, t), n in sorted(collections.Counter((i["severity"], i["type"]) for i in new).items())
            }
            out["drc_new_errors"] = sum(1 for i in new if i["severity"] == "error")
    if a.json:
        print(json.dumps(out, indent=2))
        return 0
    r, b = out["routed"], out["base"]
    print(f"{'':<22}{'routed':>12}{'base':>12}")
    print(f"{'segments':<22}{r['total_segments']:>12}{b['total_segments']:>12}")
    for layer in ("F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "B.Cu"):
        print(f"{'  ' + layer:<22}{r['segments'].get(layer, 0):>12}{b['segments'].get(layer, 0):>12}")
    print(f"{'track length mm':<22}{r['total_length_mm']:>12}{b['total_length_mm']:>12}")
    print(f"{'vias':<22}{r['total_vias']:>12}{b['total_vias']:>12}")
    for k in sorted(set(r["vias"]) | set(b["vias"])):
        print(f"{'  ' + k:<22}{r['vias'].get(k, 0):>12}{b['vias'].get(k, 0):>12}")
    print(f"{'on plane layers':<22}{r['on_plane_layers']:>12}{b['on_plane_layers']:>12}")
    print(f"{'widths':<22}{str(r['widths']):>12}")
    if "drc_routed" in out:
        print("\nDRC by severity/type")
        keys = sorted(set(out["drc_routed"]) | set(out.get("drc_base", {})))
        print(f"{'':<34}{'routed':>8}{'base':>8}{'new':>8}")
        for k in keys:
            print(
                f"{'  ' + k:<34}{out['drc_routed'].get(k, 0):>8}"
                f"{out.get('drc_base', {}).get(k, 0):>8}{out.get('drc_new', {}).get(k, 0):>8}"
            )
        print(f"{'  unconnected_items':<34}{out['unconnected_routed']:>8}{out.get('unconnected_base', 0):>8}")
        if "drc_new_errors" in out:
            print(f"\nnew DRC errors vs the base: {out['drc_new_errors']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
