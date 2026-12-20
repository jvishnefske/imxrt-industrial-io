#!/usr/bin/env python3
"""Per-channel protection and signal-path geometry of kicad/imx8nano.kicad_pcb.

tools/place_metric.py prices the whole placement (HPWL, congestion, escape); this tool asks the
question that decides whether the protection actually protects: does every channel run

    connector contact -> protection / series element -> receiver pin

as one monotonic path, with the TVS/clamp ON the path at the connector end rather than a stub
halfway to the processor? A PSM712 that stands 20 mm inboard of its port clamps a surge only after
the surge has already crossed 20 mm of track past everything else on the board.

Channels are derived structurally from the board's own pads and nets (never from refdes lists that
could go stale): a DI channel is the J7 contact on DI<i>_FLD, the series R that also touches
DI<i>, the clamp diode on DI<i>, and the 74HC14 pin that reads it. For every channel:

  prot    mm from the connector contact to the protection part's pad on the protected net
          (for a two-line array: the mean of its two line pads). The headline number.
  series  mm from the contact to the first series/shunt element on the path.
  detour  path length / straight line: the polyline contact -> every stage element (ordered by
          projection onto the contact->sink axis) -> sink pin, divided by the straight contact->
          sink distance. 1.0 is a perfectly monotonic path; a stage behind the connector or off
          to the side pays for the doubling back here.

J7's contacts sit 7..14 mm INSIDE its own courtyard (the tails of a 32.5 mm-deep block), so a
part placed hard against the courtyard still measures that much: the floors in tests/test_pcb.py
are set per group from that geometry, not from zero.

usage: path_metric.py [--json] [--all] [BOARD ...]      # two boards print side by side
"""

import argparse
import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from gen import board, sexp  # noqa: E402


def read_board(pcb):
    """{ref: {net: [(x, y)]}} pad positions in board mm, pads rotated into board orientation."""
    tree = sexp.parse(Path(pcb).read_text())
    ox, oy = board.ORIGIN
    out = {}
    for f in sexp.find(tree, "footprint"):
        ref = next(p[2] for p in sexp.find(f, "property") if p[1] == "Reference")
        at = sexp.find1(f, "at")
        fx, fy = float(at[1]) - ox, float(at[2]) - oy
        ang = float(at[3]) if len(at) > 3 else 0.0
        nets = {}
        for pad in sexp.find(f, "pad"):
            n = sexp.find1(pad, "net")
            if n is None:
                continue
            pat = sexp.find1(pad, "at")
            dx, dy = board.rotate_pt(float(pat[1]), float(pat[2]), ang)
            nets.setdefault(n[2], []).append((fx + dx, fy + dy))
        out[ref] = nets
    return out


def pt(fps, ref, *nets):
    """Centroid of `ref`'s pads on the named nets (board mm)."""
    pts = [p for n in nets for p in fps[ref].get(n, ())]
    assert pts, (ref, nets)
    return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))


def refs_on(fps, net, prefix):
    return sorted(r for r, nets in fps.items() if net in nets and r.startswith(prefix))


def one(refs, what):
    assert len(refs) == 1, (what, refs)
    return refs[0]


def detour(conn, sink, interior):
    """Polyline conn -> interior (ordered by projection on the conn->sink axis) -> sink, as
    (ratio to the straight line, path mm, straight mm)."""
    line = math.dist(conn, sink)
    ax, ay = sink[0] - conn[0], sink[1] - conn[1]
    pts = sorted(interior, key=lambda p: (p[0] - conn[0]) * ax + (p[1] - conn[1]) * ay)
    path, cur = 0.0, conn
    for p in list(pts) + [sink]:
        path += math.dist(cur, p)
        cur = p
    return path / max(line, 1e-9), path, line


def _mk(group, name, conn, sink, prot_pts, series_pts, interior):
    r, path, line = detour(conn, sink, interior)
    return dict(
        group=group,
        name=name,
        prot=round(max(math.dist(conn, p) for p in prot_pts), 2),
        series=round(min(math.dist(conn, p) for p in series_pts), 2) if series_pts else None,
        detour=round(r, 2),
        path=round(path, 1),
        line=round(line, 1),
    )


def channels(fps):
    """Every protected channel on the board, derived from pad connectivity."""
    out = []
    nets_of = {r: set(ns) for r, ns in fps.items()}
    j7 = nets_of.get("J7", set())

    # DI<i>: J7 on DI<i>_FLD -> 4k7 -> node DI<i> (2x1k5, 100n, 1N5819WS clamp) -> 74HC14 pin
    for n in sorted(j7):
        m = re.fullmatch(r"DI(\d+)_FLD", n)
        if not m:
            continue
        node = f"DI{m.group(1)}"
        conn = pt(fps, "J7", n)
        rtop = one(refs_on(fps, n, "R"), ("DI top", n))
        clamp = one(refs_on(fps, node, "D"), ("DI clamp", node))
        sink = pt(fps, one(refs_on(fps, node, "U"), ("DI sink", node)), node)
        rbot = refs_on(fps, node, "R")
        caps = refs_on(fps, node, "C")
        interior = (
            [pt(fps, rtop, n), pt(fps, rtop, node), pt(fps, clamp, node)]
            + [pt(fps, r, node) for r in rbot if r != rtop]
            + [pt(fps, c, node) for c in caps]
        )
        out.append(_mk("DI", node, conn, sink, [pt(fps, clamp, node)], [pt(fps, rtop, n)], interior))

    # AI<i>: J7 on AI<i> -> 120R shunt + 120R series -> node AI<i>_S (4u7, 2 clamps) -> U1 ball
    for n in sorted(j7):
        m = re.fullmatch(r"AI(\d+)", n)
        if not m:
            continue
        node = f"{n}_S"
        conn = pt(fps, "J7", n)
        rs = refs_on(fps, n, "R")
        rser = one([r for r in rs if node in nets_of[r]], ("AI series", n))
        shunts = [r for r in rs if "GND" in nets_of[r]]
        clamps = refs_on(fps, node, "D")
        assert len(clamps) == 2, (n, clamps)
        sink = pt(fps, "U1", node)
        interior = (
            [pt(fps, r, n) for r in rs]
            + [pt(fps, rser, node)]
            + [pt(fps, d, node) for d in clamps]
            + [pt(fps, c, node) for c in refs_on(fps, node, "C")]
        )
        out.append(
            _mk(
                "AI",
                n,
                conn,
                sink,
                [pt(fps, d, node) for d in clamps],
                [pt(fps, r, n) for r in shunts + [rser]],
                interior,
            )
        )

    # DO<i>: U1 ball on DO<i>_G -> 120R -> DO<i>_GR -> FET -> contact DO<i> + flyback diode
    for n in sorted(j7):
        m = re.fullmatch(r"DO(\d+)", n)
        if not m:
            continue
        conn = pt(fps, "J7", n)
        fly = one(refs_on(fps, n, "D"), ("DO flyback", n))
        fet = one(refs_on(fps, n, "Q"), ("DO fet", n))
        gr = next(x for x in nets_of[fet] if x.endswith("_GR"))
        rgate = one(
            [r for r in refs_on(fps, gr, "R") if f"DO{m.group(1)}_G" in nets_of[r]], ("DO gate R", gr)
        )
        sink = pt(fps, "U1", f"DO{m.group(1)}_G")
        interior = [
            pt(fps, fly, n),
            pt(fps, fet, n),
            pt(fps, fet, gr),
            pt(fps, rgate, gr),
            pt(fps, rgate, f"DO{m.group(1)}_G"),
        ]
        out.append(_mk("DO", n, conn, sink, [pt(fps, fly, n)], [pt(fps, fet, n)], interior))

    # differential pairs on J7: PSM712 array + termination ahead of the transceiver
    for a, b, grp in (
        ("TXA_P", "TXA_N", "422"),
        ("TXB_P", "TXB_N", "422"),
        ("RXA_P", "RXA_N", "422"),
        ("RXB_P", "RXB_N", "422"),
        ("CAN1_H", "CAN1_L", "CAN"),
        ("CAN2_H", "CAN2_L", "CAN"),
    ):
        if a not in j7:
            continue
        conn = tuple((x + y) / 2 for x, y in zip(pt(fps, "J7", a), pt(fps, "J7", b)))
        tvs = one([d for d in refs_on(fps, a, "D") if b in nets_of[d]], ("pair tvs", a))
        trx = one([u for u in refs_on(fps, a, "U") if b in nets_of[u]], ("pair trx", a))
        sink = pt(fps, trx, a, b)
        # the pair termination, not the fail-safe bias: a resistor from a line to a rail is not
        # an element of the signal path (the RS-422 receive pairs carry 4 x 1k5 of those)
        terms = [r for r in refs_on(fps, a, "R") if not {"VDD_3V3", "GND"} & nets_of[r]]
        interior = [pt(fps, tvs, a, b)] + [pt(fps, r, a) for r in terms]
        out.append(
            _mk(
                grp,
                a[:-2],
                conn,
                sink,
                [pt(fps, tvs, a, b)],
                [pt(fps, r, a) for r in terms] or None,
                interior,
            )
        )

    # USB: J2 -> SRV05-4 (U5) -> U1, one net per data line. The array is a shunt part with two
    # pads on each line (design/rt1062_core.py), so the line passes over it rather than through
    # it: its pads' centroid is the protection point and the only interior stage.
    if "USB_DP_SOC" in nets_of.get("J2", set()):
        conn = pt(fps, "J2", "USB_DP_SOC", "USB_DN_SOC")
        esd = one([u for u in refs_on(fps, "USB_DP_SOC", "U") if u != "U1"], "USB esd")
        sink = pt(fps, "U1", "USB_DP_SOC", "USB_DN_SOC")
        a = pt(fps, esd, "USB_DP_SOC", "USB_DN_SOC")
        out.append(_mk("USB", "USB_D", conn, sink, [a], [a], [a]))

    # 24 V entry: J6 on BP_24V -> series Schottky -> P24V node (SMBJ33CA TVS) -> buck VIN
    j6 = nets_of.get("J6", set())
    if "BP_24V" in j6:
        schky = one([d for d in refs_on(fps, "BP_24V", "D") if "P24V" in nets_of[d]], "entry diode")
        tvs = one([d for d in refs_on(fps, "P24V", "D") if "GND" in nets_of[d]], "entry TVS")
        buck = one([u for u in refs_on(fps, "P24V", "U")], "buck")
        conn = min(fps["J6"]["BP_24V"], key=lambda p: math.dist(p, pt(fps, schky, "BP_24V")))
        sink = pt(fps, buck, "P24V")
        interior = [pt(fps, schky, "BP_24V"), pt(fps, schky, "P24V"), pt(fps, tvs, "P24V")]
        out.append(
            _mk(
                "24V",
                "BP_24V",
                conn,
                sink,
                [pt(fps, schky, "BP_24V"), pt(fps, tvs, "P24V")],
                [pt(fps, schky, "BP_24V")],
                interior,
            )
        )
    return out


def measure(pcb):
    chans = channels(read_board(pcb))
    groups = {}
    for c in chans:
        groups.setdefault(c["group"], []).append(c)
    summary = {}
    for g, cs in sorted(groups.items()):
        summary[g] = dict(
            n=len(cs),
            prot_max=max(c["prot"] for c in cs),
            prot_mean=round(sum(c["prot"] for c in cs) / len(cs), 2),
            series_max=max(c["series"] for c in cs if c["series"] is not None),
            detour_max=max(c["detour"] for c in cs),
            worst=max(cs, key=lambda c: c["prot"])["name"],
        )
    return dict(board=str(pcb), channels=chans, summary=summary)


def text(ms, show_all=False):
    out = []
    cols = [Path(m["board"]).stem for m in ms]
    w = 14

    def row(label, vals):
        out.append(f"{label:<26}" + "".join(f"{v:>{w}}" for v in vals))

    row("", cols)
    for g in sorted({g for m in ms for g in m["summary"]}):
        for k in ("prot_max", "prot_mean", "series_max", "detour_max"):
            row(f"{g} {k}", [m["summary"].get(g, {}).get(k, "-") for m in ms])
        row(f"{g} worst", [m["summary"].get(g, {}).get("worst", "-") for m in ms])
    if show_all:
        for m in ms:
            out.append("")
            out.append(f"{Path(m['board']).stem}: per channel (prot / series / detour)")
            for c in m["channels"]:
                out.append(
                    f"    {c['group']:<4} {c['name']:<10} {c['prot']:6.2f} "
                    f"{c['series'] if c['series'] is not None else float('nan'):6.2f} "
                    f"{c['detour']:6.2f}  ({c['path']:.1f}/{c['line']:.1f} mm)"
                )
    return "\n".join(out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("pcb", nargs="*", default=[str(ROOT / "kicad/imx8nano.kicad_pcb")])
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--all", action="store_true", help="per-channel table")
    a = ap.parse_args()
    ms = [measure(p) for p in (a.pcb or [str(ROOT / "kicad/imx8nano.kicad_pcb")])]
    print(json.dumps(ms if len(ms) > 1 else ms[0], indent=2) if a.json else text(ms, a.all))
