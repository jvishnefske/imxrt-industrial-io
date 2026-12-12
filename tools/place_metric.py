#!/usr/bin/env python3
"""Score a placement of kicad/imx8nano.kicad_pcb before anything is routed.

A kopt trial route is the real answer but costs ten to thirty minutes; this costs a second, so it
is what the placement candidates in docs/stackup.md "Placement candidates" were ranked with and
what every future change to gen.board.place_all should be checked against.

Three numbers, in the order they matter:

  HPWL      half-perimeter wire length: for every net, the half-perimeter of the bounding box of
            its pads. The standard lower-bound proxy for how much copper a net will cost. Reported
            per netclass (the patterns in gen.board.project_json, so Power / Eth / USB / Default
            are the same sets the router sees) and with the plane nets split out: GND, VDD_3V3 and
            VDD_SOC are served by zones (docs/stackup.md "Plane roles and zones"), so their
            bounding boxes are not wire length and must not be mixed into the total.

  peak      routing congestion. Each net spreads its HPWL evenly over its own bounding box on a
            CELL mm grid, which is the textbook probabilistic-demand estimate; `peak` is the
            busiest cell in mm of demand per mm^2, `p99` the 99th percentile. Two placements with
            the same HPWL route very differently if one of them piles its demand into one corner.

  escape    the processor's escape problem. U1 is a 196-ball 0.65 mm BGA on F.Cu with a ring
            around it that only its two-terminal decoupling may enter (gen.board.DECAP_RING).
            Every one of its
            signal nets has to leave through one of the four sides of that ring, and a side can
            only carry so many tracks. For each U1 net the side is the one its other pads lie
            toward; `escape_worst` is the most demanded side as a fraction of that side's
            track capacity at the Default netclass pitch, so 1.0 means the ring side is full.

usage: place_metric.py [--json] [--nets N] [BOARD ...]
       place_metric.py a.kicad_pcb b.kicad_pcb      # two candidates, side by side
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from gen import board, sexp  # noqa: E402

CELL = 2.0          # congestion grid, mm
# Width of the band around U1 over which `ring` averages the congestion demand. It was
# gen.board.BGA_CHANNEL when U1 was on B.Cu and a 2 mm channel was kept clear round its F.Cu
# shadow; the number is kept, so the figure stays comparable across that change.
ESCAPE_RING = 2.0
# The nets a zone serves, not a track: gen.board.ZONE_NETS is PLANE_NET plus the ISLANDS rails, so
# the F.Cu P24V_FIELD pour is in here too. Their pad bounding boxes are not wire length. P24V_FIELD
# alone spans 76 x 32 mm by design (docs/stackup.md), which would be 143 mm of phantom HPWL.
PLANE_NETS = tuple(sorted(board.ZONE_NETS))
# Track pitch used to turn an escape-side demand into a fraction of capacity: Default netclass
# track 0.1 + clearance 0.1 from gen.board.RULES/project_json. One track per 0.2 mm of ring side.
TRACK_PITCH = 0.2


def netclasses():
    """{netclass: [compiled anchored pattern]} from the generated project file."""
    pro = board.project_json()
    out = {}
    for a in pro["net_settings"]["netclass_patterns"]:
        out.setdefault(a["netclass"], []).append(re.compile(f"^(?:{a['pattern'].replace('*', '.*')})$"))
    return out


def classify(net, pats):
    for cls, ps in pats.items():
        if any(p.match(net) for p in ps):
            return cls
    return "Default"


def read_pads(pcb):
    """{net: [(x, y)]}, plus {ref: (layer, x0, y0, x1, y1)} courtyard boxes in board mm."""
    tree = sexp.parse(Path(pcb).read_text())
    ox, oy = board.ORIGIN
    nets, boxes, u1_pads = {}, {}, {}
    for f in sexp.find(tree, "footprint"):
        ref = next((p[2] for p in sexp.find(f, "property") if p[1] == "Reference"), None)
        at = sexp.find1(f, "at")
        fx, fy = float(at[1]) - ox, float(at[2]) - oy
        ang = float(at[3]) if len(at) > 3 else 0.0
        b = board.rot_bbox(board.bbox(f), ang)
        boxes[ref] = (sexp.find1(f, "layer")[1], fx + b[0], fy + b[1], fx + b[2], fy + b[3])
        for pad in sexp.find(f, "pad"):
            n = sexp.find1(pad, "net")
            if n is None:
                continue
            pat = sexp.find1(pad, "at")
            dx, dy = board.rotate_pt(float(pat[1]), float(pat[2]), ang)
            nets.setdefault(n[2], []).append((fx + dx, fy + dy))
            if ref == "U1":
                u1_pads.setdefault(n[2], []).append((fx + dx, fy + dy))
    return nets, boxes, u1_pads


def hpwl(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return (max(xs) - min(xs)) + (max(ys) - min(ys))


def congestion(nets):
    """Peak / p99 demand on the CELL grid, and the grid itself (mm of track per mm^2)."""
    nx = ny = int(board.BOARD_X / CELL) + 1
    grid = [[0.0] * ny for _ in range(nx)]
    for net, pts in nets.items():
        if net in PLANE_NETS or len(pts) < 2:
            continue
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        x0, x1 = max(0.0, min(xs)), min(board.BOARD_X, max(xs))
        y0, y1 = max(0.0, min(ys)), min(board.BOARD_Y, max(ys))
        i0, i1 = int(x0 / CELL), int(x1 / CELL)
        j0, j1 = int(y0 / CELL), int(y1 / CELL)
        ncell = (i1 - i0 + 1) * (j1 - j0 + 1)
        d = hpwl(pts) / ncell / (CELL * CELL)
        for i in range(i0, i1 + 1):
            for j in range(j0, j1 + 1):
                grid[i][j] += d
    flat = sorted(v for col in grid for v in col)
    return grid, flat[-1], flat[int(len(flat) * 0.99)]


def escape(u1_pads, nets, box):
    """Per-side escape demand of U1's ring, as tracks and as a fraction of the side's capacity.

    A net's side is the one the rest of the net lies toward: the dominant component of the vector
    from the net's U1 pad centroid to the centroid of its pads elsewhere. A net wholly inside U1
    (a plane net, or NC) has no escape demand."""
    _layer, x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    cap = {"left": h, "right": h, "top": w, "bottom": w}
    dem = {k: 0 for k in cap}
    for net, pads in u1_pads.items():
        if net in PLANE_NETS or net == "NC":
            continue
        out = [p for p in nets.get(net, []) if p not in pads]
        if not out:
            continue
        cx = sum(p[0] for p in pads) / len(pads)
        cy = sum(p[1] for p in pads) / len(pads)
        ox = sum(p[0] for p in out) / len(out)
        oy = sum(p[1] for p in out) / len(out)
        dx, dy = ox - cx, oy - cy
        side = ("right" if dx > 0 else "left") if abs(dx) >= abs(dy) else ("bottom" if dy > 0 else "top")
        dem[side] += 1
    frac = {k: dem[k] * TRACK_PITCH / cap[k] for k in cap}
    return dem, frac


def measure(pcb, worst=0):
    nets, boxes, u1_pads = read_pads(pcb)
    pats = netclasses()
    by_cls, plane = {}, {}
    per_net = {}
    for net, pts in nets.items():
        if len(pts) < 2:
            continue
        L = hpwl(pts)
        per_net[net] = L
        if net in PLANE_NETS:
            plane[net] = L
        else:
            by_cls[classify(net, pats)] = by_cls.get(classify(net, pats), 0.0) + L
    grid, peak, p99 = congestion(nets)
    dem, frac = escape(u1_pads, nets, boxes["U1"])
    # mean demand over the cells the U1 escape ring covers (ESCAPE_RING around its courtyard)
    _l, x0, y0, x1, y1 = boxes["U1"]
    c = ESCAPE_RING
    ring = [grid[i][j]
            for i in range(max(0, int((x0 - c) / CELL)), min(len(grid), int((x1 + c) / CELL) + 1))
            for j in range(max(0, int((y0 - c) / CELL)), min(len(grid[0]), int((y1 + c) / CELL) + 1))]
    m = dict(board=str(pcb), nets=len(per_net),
             hpwl=round(sum(by_cls.values()), 1),
             hpwl_by_class={k: round(v, 1) for k, v in sorted(by_cls.items())},
             hpwl_plane={k: round(v, 1) for k, v in sorted(plane.items())},
             peak=round(peak, 3), p99=round(p99, 3),
             ring_mean=round(sum(ring) / len(ring), 3),
             escape=dem, escape_frac={k: round(v, 3) for k, v in sorted(frac.items())},
             escape_worst=round(max(frac.values()), 3))
    if worst:
        m["worst_nets"] = [[n, round(L, 1)] for n, L in
                           sorted(per_net.items(), key=lambda kv: -kv[1])
                           if n not in PLANE_NETS][:worst]
    return m


def text(ms):
    out = []
    cols = [Path(m["board"]).stem for m in ms]
    def row(label, vals):
        out.append(f"{label:<22}" + "".join(f"{v:>14}" for v in vals))
    row("", cols)
    row("nets", [m["nets"] for m in ms])
    row("HPWL mm", [f'{m["hpwl"]:,.0f}'.replace(",", " ") for m in ms])
    for cls in sorted({c for m in ms for c in m["hpwl_by_class"]}):
        row(f"  {cls}", [f'{m["hpwl_by_class"].get(cls, 0):,.0f}'.replace(",", " ") for m in ms])
    for n in sorted({c for m in ms for c in m["hpwl_plane"]}):
        row(f"  [plane] {n}", [f'{m["hpwl_plane"].get(n, 0):,.0f}'.replace(",", " ") for m in ms])
    row("congestion peak", [m["peak"] for m in ms])
    row("congestion p99", [m["p99"] for m in ms])
    row("U1 ring mean", [m["ring_mean"] for m in ms])
    for s in ("left", "right", "top", "bottom"):
        row(f"escape {s}", [f'{m["escape"][s]} ({m["escape_frac"][s]:.2f})' for m in ms])
    row("escape worst", [m["escape_worst"] for m in ms])
    if ms[0].get("worst_nets"):
        out.append("")
        for m in ms:
            out.append(f'{Path(m["board"]).stem}: longest nets')
            for n, L in m["worst_nets"]:
                out.append(f"    {n:<18} {L:8.1f} mm")
    return "\n".join(out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("pcb", nargs="*", default=[str(ROOT / "kicad/imx8nano.kicad_pcb")])
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--nets", type=int, default=0, help="also list the N longest nets")
    a = ap.parse_args()
    ms = [measure(p, a.nets) for p in (a.pcb or [str(ROOT / "kicad/imx8nano.kicad_pcb")])]
    print(json.dumps(ms if len(ms) > 1 else ms[0], indent=2) if a.json else text(ms))
