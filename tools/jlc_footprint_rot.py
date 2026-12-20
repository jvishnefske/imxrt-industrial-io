#!/usr/bin/env python3
"""Footprint-vs-JLC rotation offset of a part: our pads against JLC's own EasyEDA footprint.

    python3 tools/jlc_footprint_rot.py C168076 C160404 ...   # live (LCSC + EasyEDA image CDN)
    python3 tools/jlc_footprint_rot.py --all                 # every assembled part of the board

JLC places a part by the rotation in the CPL applied to ITS footprint, which is not always ours
rotated the same way. The offset that tools/jlc_rotations.csv ADDS to the KiCad rotation is the
rotation that brings our pads onto JLC's pads, negated. This measures it the way tools/fab.py's
CSV header describes ("pads matched by number, best of 0/90/180/270"): the LCSC product page
(wmsc.lcsc.com/ftps/wm/product/detail) links the part's rendered footprint SVG
(`edaSvgInfo.pcbSvg`, image.easyeda.com), whose pad groups carry the pad number and centre; ours
come from the generated board. Pad centroids are aligned first, so footprint origins don't matter.

A result is only as good as the numbers: pad 1 alone cannot tell a symmetric part's 0 from 180
(`ambiguous` is then reported), and the measured offset fixes the footprint's pads, not JLC's 3D
body -- the pre-order 3D preview is still the arbiter (docs/cpl-rotation.md).
"""

import json
import math
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

PRODUCT = "https://wmsc.lcsc.com/ftps/wm/product/detail?productCode="
UNIT_MM = 0.254  # EasyEDA SVG unit = 10 mil (checked on a 1.9 mm SOT-23 pitch = 7.48)


def _get(url, tries=3):
    last = None
    for _ in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode()
        except OSError as e:  # includes HTTPError / timeouts
            last = e
    raise last


def fetch_svg(lcsc, getter=_get):
    meta = json.loads(getter(PRODUCT + lcsc))["result"]
    return meta["productModel"], getter("https:" + meta["edaSvgInfo"]["pcbSvg"])


def jlc_pads(svg):
    """{pad number: (x_mm, y_mm)} from the SVG's pad groups; y grows downward as in KiCad."""
    pads = {}
    for m in re.finditer(
        r'<g c_partid="part_pad"[^>]*?c_origin="([-\d.]+),([-\d.]+)"[^>]*?'
        r'number="([^"]*)"',
        svg,
    ):
        x, y, num = float(m.group(1)), float(m.group(2)), m.group(3)
        if num:
            pads.setdefault(num, []).append((x * UNIT_MM, y * UNIT_MM))
    return {n: (sum(p[0] for p in ps) / len(ps), sum(p[1] for p in ps) / len(ps)) for n, ps in pads.items()}


def kicad_pads(pcb_text, footprint):
    """{pad number: (x, y)} of the first footprint named `footprint` ('lib:name' or 'name')."""
    short = footprint.split(":", 1)[-1]
    m = re.search(r'\(footprint "(?:[^"]*:)?' + re.escape(short) + r'"', pcb_text)
    if not m:
        raise KeyError(footprint)
    end = pcb_text.find('\n\t(footprint "', m.end())
    block = pcb_text[m.start() : end if end > 0 else len(pcb_text)]
    pads = {}
    for p in re.finditer(
        r'\(pad "([^"]*)" (?:smd|thru_hole|np_thru_hole)[^\n]*\n\s*\(at ([-\d.]+) '
        r"([-\d.]+)",
        block,
    ):
        if p.group(1):
            pads.setdefault(p.group(1), []).append((float(p.group(2)), float(p.group(3))))
    return {n: (sum(q[0] for q in ps) / len(ps), sum(q[1] for q in ps) / len(ps)) for n, ps in pads.items()}


def _rot(p, deg):
    """Rotate a y-down point CCW as drawn on screen (KiCad's positive angle)."""
    a = math.radians(deg)
    return (p[0] * math.cos(a) + p[1] * math.sin(a), -p[0] * math.sin(a) + p[1] * math.cos(a))


def measure(ours, theirs):
    """Offset (deg, to ADD to the KiCad rotation) that brings our pads onto JLC's, by pad number.

    Returns dict(offset, residual_mm, ambiguous, common, tied): `tied` lists every offset that fits
    as well (within 0.05 mm) -- more than one means the pads are symmetric and only the 3D body or
    the pin-1 mark can decide."""
    common = sorted(set(ours) & set(theirs))
    if len(common) < 2:
        raise ValueError(f"only {len(common)} pad number(s) in common")
    cx = lambda d, k: sum(d[n][k] for n in common) / len(common)  # noqa: E731
    o = {n: (ours[n][0] - cx(ours, 0), ours[n][1] - cx(ours, 1)) for n in common}
    t = {n: (theirs[n][0] - cx(theirs, 0), theirs[n][1] - cx(theirs, 1)) for n in common}
    res = {}
    for th in (0, 90, 180, 270):
        res[(-th) % 360] = max(math.dist(_rot(o[n], th), t[n]) for n in common)
    best = min(res.values())
    tied = sorted(k for k, v in res.items() if v <= best + 0.05)
    rest = [v for k, v in res.items() if k not in tied]
    return dict(
        offset=min(tied),
        residual_mm=best,
        ambiguous=len(tied) > 1,
        tied=tied,
        runner_up_mm=min(rest) if rest else None,
        common=len(common),
        ours_only=sorted(set(ours) - set(theirs)),
        theirs_only=sorted(set(theirs) - set(ours)),
    )


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    import fab
    from gen import bom

    pcb = (ROOT / "kicad/imx8nano.kicad_pcb").read_text()
    lines = list(bom.schematic_lines(str(ROOT / "kicad/imx8nano.kicad_sch")))
    _rows, _man, refs, _ = fab.jlc_bom(lines)
    fp_of = {}
    for _v, fp, lcsc, ref in lines:
        if ref in refs:
            fp_of.setdefault(lcsc, fp)
    todo = sorted(fp_of) if "--all" in argv else [a for a in argv if a.startswith("C")]
    for lcsc in todo:
        try:
            model, svg = fetch_svg(lcsc)
            r = measure(kicad_pads(pcb, fp_of[lcsc]), jlc_pads(svg))
        except (OSError, KeyError, ValueError, json.JSONDecodeError) as e:
            print(f"{lcsc:10} {fp_of.get(lcsc, '?'):45} ERROR {e}")
            continue
        flag = "  AMBIGUOUS " + str(r["tied"]) if r["ambiguous"] else ""
        print(
            f"{lcsc:10} {fp_of[lcsc].split(':')[-1]:45} offset {r['offset']:>3} "
            f"resid {r['residual_mm']:.2f} mm (next {r['runner_up_mm'] if r['runner_up_mm'] is None else round(r['runner_up_mm'], 2)}) pads {r['common']}{flag}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
