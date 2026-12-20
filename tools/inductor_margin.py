#!/usr/bin/env python3
"""Inductor margin of the one switching inductor (C168076) and the live JLC alternatives.

    python3 tools/inductor_margin.py            # the margin table (docs/inductor-margin.md)
    python3 tools/inductor_margin.py --jlc      # ... plus a live sweep of JLC's 10 uH inductors

The arithmetic is design/buck_comp.py (SLVS632 eq. 4-6); this module only chooses the operating
points and the corners, and turns them into margins against the guaranteed Isat / Irms. The --jlc
sweep needs the network (same endpoint as tools/jlc_class.py), so it is a tool, not part of
`just check`; tests/test_inductor_margin.py runs the sweep logic on canned replies.
"""

import json
import math
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "design"))
import buck_comp as bc  # noqa: E402
import jlc_class  # noqa: E402

V_OUT = 3.3
CARD_WORST_A = 0.93  # 0.7 A design point + 0.226 A Qwiic cable (docs/backplane.md)
CORNERS = {  # name -> (Vin, L, f_sw)
    "nominal": (24.0, bc.L_OUT, 500e3),
    "worst": (28.8, bc.L_OUT * (1 - bc.L_TOL), 400e3),  # 24 V +20 %, L -20 %, oscillator min
}
LOADS = {"TPS5430 rating": bc.I_OUT_MAX, "firmware limit": bc.I_LOAD_LIMIT, "card worst case": CARD_WORST_A}


def row(load, corner, isat=bc.L_ISAT, irms=bc.L_IRMS, dcr=bc.L_DCR_MAX):
    """One (load, corner) point: peak, RMS, margins against the given ratings, copper loss."""
    vin, ind, fsw = CORNERS[corner]
    pk = bc.i_peak(vin, V_OUT, i_out=load, l_out=ind, f_sw=fsw)
    # i_rms() bakes the datasheet's 0.8 derating into the ripple; at the worst corner L is already
    # the -20 % value, so use the nominal-L call there to avoid derating twice.
    rms = bc.i_rms(vin, V_OUT, i_out=load, l_out=bc.L_OUT if corner == "worst" else ind, f_sw=fsw)
    return dict(
        load=load,
        corner=corner,
        peak=pk,
        rms=rms,
        isat_margin=isat / pk,
        irms_margin=irms / rms,
        p_cu=rms**2 * dcr,
    )


def table(isat=bc.L_ISAT, irms=bc.L_IRMS, dcr=bc.L_DCR_MAX):
    return {(n, c): row(i, c, isat, irms, dcr) for n, i in LOADS.items() for c in CORNERS}


def ok(r):
    """The card's own rule: 20 % between peak and Isat, and Irms inside the rating."""
    return r["isat_margin"] >= bc.SAT_MARGIN and r["irms_margin"] >= 1.0


def clears_full_load(isat, irms):
    """Would a part with these ratings carry the regulator's full 3 A at the worst corner?"""
    return ok(row(bc.I_OUT_MAX, "worst", isat, irms))


def inductance_for_full_load(isat=bc.L_ISAT, margin=1.0):
    """Smallest nominal L (taken at -20 %) whose worst-corner 3 A peak is Isat / margin, or inf
    when Isat / margin is already below 3 A. With the card's 1.2 margin a 3.2 A part can never
    carry 3 A (2.67 A < 3 A: no inductance fixes it); with no margin it needs 28.5 uH."""
    vin, _l, fsw = CORNERS["worst"]
    budget = isat / margin - bc.I_OUT_MAX
    if budget <= 0:
        return math.inf
    return V_OUT * (vin - V_OUT) / (1.6 * vin * fsw * budget) / (1 - bc.L_TOL)


# ---- live JLC sweep ---------------------------------------------------------------------------


def amps(s):
    """'3.5A' -> 3.5, '780mA' -> 0.78, '4.5' -> 4.5 (JLC mixes units), '-' / None -> None."""
    m = re.match(r"\s*([\d.]+)\s*(m?)", s or "")
    if not m or not m.group(1).replace(".", "", 1).isdigit():
        return None
    v = float(m.group(1))
    if m.group(2) == "m" or v >= 50:  # a bare 780.0 is mA
        v /= 1000.0
    return v


def parse(hit):
    at = {a["attribute_name_en"]: a["attribute_value_name"] for a in hit.get("attributes") or []}
    return dict(
        lcsc=hit["componentCode"],
        mpn=hit["componentModelEn"],
        cls=jlc_class.classify(hit),
        size=hit.get("componentSpecificationEn", ""),
        stock=hit["stockCount"],
        price=hit["componentPrices"][0]["productPrice"] if hit.get("componentPrices") else None,
        l=at.get("Inductance"),
        isat=amps(at.get("Current - Saturation(Isat)")),
        irms=amps(at.get("Current Rating")),
        dcr=at.get("DC Resistance(DCR)"),
    )


def search(keyword, page, opener=urllib.request.urlopen):
    body = json.dumps({"keyword": keyword, "currentPage": page, "pageSize": 100}).encode()
    req = urllib.request.Request(
        jlc_class.URL, data=body, headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"}
    )
    with opener(req, timeout=40) as r:
        return json.load(r)["data"]["componentPageInfo"]["list"] or []


def sweep(
    searcher=search,
    keywords=(
        "10uH",
        "10uH power inductor",
        "10uH shielded inductor",
        "10uH 6045",
        "10uH 7x7",
        "10uH 8040",
        "10uH 1040",
    ),
    pages=5,
):
    """Every distinct JLC-listed 10 uH power inductor the keywords reach, parsed."""
    seen = {}
    for kw in keywords:
        for p in range(1, pages + 1):
            hits = searcher(kw, p)
            if not hits:
                break
            for h in hits:
                if h.get("componentTypeEn") == "Power Inductors":
                    seen[h["componentCode"]] = parse(h)
    return [x for x in seen.values() if x["l"] == "10uH"]


def candidates(parts, isat_min=4.5, irms_min=bc.L_IRMS, max_mm=None):
    """Free-loading (basic or preferred) parts first, then extended ones, cheapest first, that
    meet the Isat floor; max_mm filters on the leading 'AxB' of the size when given."""
    out = []
    for x in parts:
        if x["isat"] is None or x["isat"] < isat_min or (x["irms"] or 0) < irms_min:
            continue
        if max_mm is not None:
            m = re.search(r"([\d.]+)x([\d.]+)", x["size"])
            if not m or max(float(m.group(1)), float(m.group(2))) > max_mm:
                continue
        out.append(x)
    return sorted(out, key=lambda x: (x["cls"] == "extended", x["price"] or 9e9))


def table_md():
    """The margin table as markdown, exactly as docs/inductor-margin.md carries it."""
    out = [
        "| load | corner | A | peak A | Irms A | Isat margin | Irms margin | Cu loss W | rule |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for (name, corner), r in table().items():
        out.append(
            f"| {name} | {corner} | {r['load']:.2f} | {r['peak']:.2f} | {r['rms']:.2f} | "
            f"{r['isat_margin']:.2f}x | {r['irms_margin']:.2f}x | {r['p_cu']:.2f} | "
            f"{'ok' if ok(r) else 'FAIL'} |"
        )
    return "\n".join(out)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    print(table_md())
    print(f"i_load_limit() = {bc.i_load_limit():.3f} A (firmware constant {bc.I_LOAD_LIMIT} A)")
    print(
        f"L for 3 A at Isat 3.2 A: {inductance_for_full_load(margin=bc.SAT_MARGIN) * 1e6:.1f} uH with the 1.2 margin, "
        f"{inductance_for_full_load(margin=1.0) * 1e6:.1f} uH with none"
    )
    if "--jlc" in argv:
        parts = sweep()
        by = {c: sum(1 for x in parts if x["cls"] == c) for c in jlc_class.CLASSES}
        print(f"\nJLC 10 uH power inductors listed: {len(parts)}  {by}")
        cur = next((x for x in parts if x["lcsc"] == "C168076"), None)
        print("current:", cur)
        for title, irms_min in (
            ("Isat >= 4.5 A, Irms >= 2.45 A (the 2 A limit stays)", bc.L_IRMS),
            ("... and Irms >= 3.01 A (full 3 A)", 3.01),
        ):
            print("\n" + title)
            for x in candidates(parts, irms_min=irms_min, max_mm=7.0):
                print(
                    f"{x['lcsc']:10} {x['cls']:9} {x['mpn']:24} {x['size']:14} Isat {x['isat']:>5} A "
                    f"Irms {x['irms']:>5} A  {x['dcr']:>8}  ${x['price']}  stock {x['stock']}"
                )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
