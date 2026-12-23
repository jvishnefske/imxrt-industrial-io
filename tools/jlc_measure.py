#!/usr/bin/env python3
"""Measure how our footprints sit against JLC's own EasyEDA footprints (`just fab` CPL data).

JLC places a part by ITS footprint origin and ITS zero rotation, so the CPL Mid X / Mid Y /
Rotation of a part is only right if our footprint is (rotation offset, translation) away from the
EasyEDA footprint and the CPL says so. This tool measures that, per unique (footprint, LCSC) pair
of the JLC BOM:

  1. fetch  `uvx easyeda2kicad --lcsc_id Cxxxx --footprint --symbol --output DIR/Cxxxx/Cxxxx`
            (footprint lands in DIR/Cxxxx/Cxxxx.pretty/, symbol in Cxxxx.kicad_sym);
  2. match  pads by number (polarised diodes/LEDs: by pin NAME, so K meets K; BGA: by the A1
            corner, because ball names are transposed between libraries);
  3. fit    p_ours = R(off) * p_jlc + d  for off in 0/90/180/270 (R is KiCad's rotation), least
            squares for d; a mirrored fit is also tried and only reported (a mirror cannot be
            fixed by rotating the part: it means the LCSC number and our footprint disagree).

d = (dx, dy) is JLC's footprint origin expressed in OUR footprint frame; fab.py moves the CPL
position by R(rot) * d. Output: tools/jlc_measurements.csv (committed, one row per pair).

  python3 tools/jlc_measure.py --check            offline: re-measure the committed snapshot
                                                  (data/easyeda) and fail if the table drifted
  python3 tools/jlc_measure.py --fetch --check    refetch every part from EasyEDA (network) into
                                                  build/jlc-easyeda: fails if JLC changed a footprint
  python3 tools/jlc_measure.py --fetch --write --vendor
                                                  accept the fresh data: rewrite
                                                  tools/jlc_measurements.csv and data/easyeda
"""
import argparse
import csv
import math
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from gen import bom, sexp  # noqa: E402

MEASUREMENTS_CSV = Path(__file__).resolve().parent / "jlc_measurements.csv"
FIELDS = ["footprint", "lcsc", "refs", "rot_deg", "dx_mm", "dy_mm", "rms_mm", "pads", "mirror_rms_mm",
          "status", "note"]
VENDORED = ROOT / "data/easyeda"          # committed snapshot of the EasyEDA footprints + symbols
FETCHED = ROOT / "build/jlc-easyeda"      # where --fetch puts a fresh download

# rms (mm) above which the LCSC part and our footprint are different parts, not a fit problem.
# Land patterns differ legitimately by a few 0.1 mm (JLC pads sit further out), so this is loose.
RMS_LIMIT = 0.5
# a mirrored fit this much better than the best rotation means the footprint is mirrored
MIRROR_MARGIN = 0.05
OFFSET_MIN = 0.1                # mm: smaller origin offsets are land-pattern differences (rules store 0)
TOL = 1e-3                      # mm: fits closer than this are ties, resolved towards rotation 0

# Polarity by pin NAME. Ours: KiCad's library convention (pad 1 = cathode, pad 2 = anode).
# D_SMB (bidirectional TVS) is nonpolar and deliberately absent.
OUR_ROLES = {
    "D_SOD-323": {"1": "K", "2": "A"},
    "D_SMA": {"1": "K", "2": "A"},
    "LED_0603_1608Metric": {"1": "K", "2": "A"},
    "LED_0805_2012Metric": {"1": "K", "2": "A"},
}
ROLE_ALIASES = {"K": "K", "C": "K", "CATHODE": "K", "-": "K", "A": "A", "ANODE": "A", "+": "A"}
# Packages where pad NUMBERS are not comparable between the two libraries; pairs are given as
# {our pad: their pad}. microSD: ours 1-8 are the card pads and 9/10 the card-detect switch;
# EasyEDA calls the switch 11/12 and numbers its shield tabs 9, 10, 13, 14 (ours are "SH").
PAD_MAP = {
    "microSD_HC_Molex_104031-0811":
        [(str(i), str(i)) for i in range(1, 9)] + [("9", "11"), ("10", "12")],
    # HRO TYPE-C-31-M-12: EasyEDA merges the A/B twins into one pad (A1B12 ...) and numbers the
    # four shell tabs 1-4; ours are SH, in file order -x/-y, -x/+y, +x/-y, +x/+y (SH#1..#4).
    "USB_C_Receptacle_HRO_TYPE-C-31-M-12":
        [(n, n) for n in ("A5", "A6", "A7", "A8", "B5", "B6", "B7", "B8")] +
        [("A1", "A1B12"), ("B12", "A1B12"), ("A12", "B1A12"), ("B1", "B1A12"),
         ("A4", "A4B9"), ("B9", "A4B9"), ("A9", "B4A9"), ("B4", "B4A9"),
         ("SH#1", "4"), ("SH#2", "3"), ("SH#3", "1"), ("SH#4", "2")],
}
# Hand-assembled (not in the CPL) with different pad numbering and nothing to map it by: not fitted.
UNFITTED = {
    "RJ45_Glgnet_45048-99M111_2x6_Shielded_THT":
        "J7 is hand-assembled (MANUAL_REFS, not in the CPL); EasyEDA numbers its 124 pads "
        "sequentially (1-48 front rows) where ours are grouped per port, so numbers cannot pair them",
}
# Two-pad nonpolar parts: which pad is "1" is irrelevant, so the swapped pairing counts too and
# the smaller rotation wins (otherwise a 3215 crystal reads 180 and an 0402 resistor 0).
NONPOLAR_2PAD = re.compile(r"^(R|C|L)_|^Crystal_SMD_3215|^D_SMB$")


# ---------------------------------------------------------------------------- geometry
def rot(p, deg):
    """KiCad rotation (positive = counter-clockwise on screen, y down) of a 2-D point."""
    a = math.radians(deg)
    c, s = round(math.cos(a), 12), round(math.sin(a), 12)
    return (p[0] * c + p[1] * s, -p[0] * s + p[1] * c)


def _fit_one(pairs, off, mirror):
    """pairs = [(ours, theirs)] -> (rms, d) for p_ours = R(off) * M(p_theirs) + d."""
    q = [rot((-t[0], t[1]) if mirror else t, off) for _, t in pairs]
    n = len(pairs)
    d = (sum(o[0] - c[0] for (o, _), c in zip(pairs, q)) / n,
         sum(o[1] - c[1] for (o, _), c in zip(pairs, q)) / n)
    sq = sum((o[0] - c[0] - d[0]) ** 2 + (o[1] - c[1] - d[1]) ** 2 for (o, _), c in zip(pairs, q))
    return math.sqrt(sq / n), d


def best_fit(pairs):
    """Best of the four rotations, unmirrored and mirrored.

    Returns {"rot", "d", "rms", "mirror_rms"}. Ties (symmetric parts) resolve to the smallest
    rotation, then the smallest |d|.
    """
    def solve(mirror):
        cands = []
        for off in (0, 90, 180, 270):
            rms, d = _fit_one(pairs, off, mirror)
            cands.append((rms, off, d))
        lo = min(c[0] for c in cands)
        tied = [c for c in cands if c[0] <= lo + TOL]
        return min(tied, key=lambda c: (round(math.hypot(*c[2]), 3), c[1]))
    rms, off, d = solve(False)
    mrms, _, _ = solve(True)
    return {"rot": off, "d": d, "rms": rms, "mirror_rms": mrms}


def centroids(pads):
    """{name: (x, y)}: mean of all pads sharing a name (exposed-pad paste windows, shield tabs)."""
    acc = {}
    for name, x, y in pads:
        acc.setdefault(name, []).append((x, y))
    return {k: (sum(p[0] for p in v) / len(v), sum(p[1] for p in v) / len(v))
            for k, v in acc.items()}


def indexed(pads):
    """{name: (x, y)} keeping duplicates apart as NAME#1, NAME#2 ... (file order)."""
    count = {}
    for n, _, _ in pads:
        count[n] = count.get(n, 0) + 1
    seen, out = {}, {}
    for n, x, y in pads:
        seen[n] = seen.get(n, 0) + 1
        out[f"{n}#{seen[n]}" if count[n] > 1 else n] = (x, y)
    return out


def swap_pairs(pairs):
    """The same two pad pairs with the EasyEDA side swapped (nonpolar two-pad parts)."""
    return [(pairs[0][0], pairs[1][1]), (pairs[1][0], pairs[0][1])]


def match_pairs(ours, theirs):
    """Pad-number matching. Returns (pairs, only_ours, only_theirs)."""
    a, b = centroids(ours), centroids(theirs)
    common = sorted(set(a) & set(b))
    return [(a[k], b[k]) for k in common], sorted(set(a) - set(b)), sorted(set(b) - set(a))


def match_roles(ours, theirs, our_roles, their_roles):
    """Polarised parts: pair pads by role (K<->K, A<->A) instead of by number."""
    a, b = centroids(ours), centroids(theirs)
    pairs = []
    for role in sorted(set(our_roles.values()) & set(their_roles.values())):
        on = [n for n, r in our_roles.items() if r == role][0]
        tn = [n for n, r in their_roles.items() if r == role][0]
        pairs.append((a[on], b[tn]))
    return pairs


# ---------------------------------------------------------------------------- readers
def pads_of(fp_node, unflip=False):
    """[(name, x, y)] for the named pads of a footprint s-expression (mounting holes skipped).

    A footprint on B.Cu is stored mirrored in y (KiCad flips about the x axis); `unflip` undoes
    that so the pads are in the library (top-view) frame.
    """
    out = []
    for p in sexp.find(fp_node, "pad"):
        name = str(p[1])
        at = sexp.find1(p, "at")
        if not name or at is None:
            continue
        out.append((name.upper(), float(at[1]), -float(at[2]) if unflip else float(at[2])))
    return out


def symbol_pins(path):
    """{pad number: pin name} from an easyeda2kicad .kicad_sym."""
    pins = {}
    for node in sexp.walk(sexp.parse(Path(path).read_text()), "pin"):
        name, num = sexp.find1(node, "name"), sexp.find1(node, "number")
        if name and num:
            pins[str(num[1])] = str(name[1])
    return pins


def their_footprint(libdir, lcsc):
    mods = sorted((Path(libdir) / lcsc).glob("*.pretty/*.kicad_mod"))
    return sexp.parse(mods[0].read_text()) if mods else None


def vendor(libdir, dest=VENDORED):
    """Copy the .kicad_mod/.kicad_sym of a fetched cache into the committed snapshot."""
    import shutil
    for d in sorted(Path(libdir).iterdir()):
        for src in list(d.glob("*.pretty/*.kicad_mod")) + list(d.glob("*.kicad_sym")):
            rel = src.relative_to(libdir)
            (dest / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dest / rel)


def fetch(libdir, lcsc):
    """Fetch one part with easyeda2kicad (network). Returns True when a footprint landed."""
    d = Path(libdir) / lcsc
    d.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["PATH"] = "/run/current-system/sw/bin:" + str(Path.home() / ".nix-profile/bin") + ":" + \
        env.get("PATH", "")
    r = subprocess.run(["uvx", "easyeda2kicad", "--lcsc_id", lcsc, "--footprint", "--symbol",
                        "--output", str(d / lcsc)], capture_output=True, text=True, env=env)
    (d / "log.txt").write_text(r.stdout + r.stderr)
    return their_footprint(libdir, lcsc) is not None


# ---------------------------------------------------------------------------- measurement
def bom_pairs(sch=ROOT / "kicad/imx8nano.kicad_sch"):
    """{(footprint, lcsc): [refs]} for every BOM line, manual (J6/J7) ones included."""
    import fab
    rows, manual, _, _ = fab.jlc_bom(bom.schematic_lines(sch))
    out = {}
    for r in rows + manual:
        out.setdefault((r["Footprint"], r["LCSC Part #"]), []).extend(r["Designator"].split(","))
    return out


def our_footprints(pcb=ROOT / "kicad/imx8nano.kicad_pcb"):
    """{ref: (footprint name, pads in library frame)} from the generated board."""
    tree = sexp.parse(Path(pcb).read_text())
    out = {}
    for f in sexp.find(tree, "footprint"):
        ref = next(p[2] for p in sexp.find(f, "property") if p[1] == "Reference")
        bottom = sexp.find1(f, "layer")[1] == "B.Cu"
        out[ref] = (short(f[1]), pads_of(f, unflip=bottom))
    return out


def short(name):
    return name.split(":", 1)[1] if ":" in name else name


def measure_pair(fpname, lcsc, ours_pads, libdir):
    """One measurement row (dict keyed by FIELDS minus refs) or a status='missing' row."""
    row = {"footprint": fpname, "lcsc": lcsc, "rot_deg": "", "dx_mm": "", "dy_mm": "",
           "rms_mm": "", "pads": "", "mirror_rms_mm": "", "status": "missing", "note": ""}
    theirs_fp = their_footprint(libdir, lcsc)
    if theirs_fp is None:
        row["note"] = "no EasyEDA footprint for this LCSC number"
        return row
    theirs = pads_of(theirs_fp)
    pins = {}
    sym = next(iter(sorted((Path(libdir) / lcsc).glob("*.kicad_sym"))), None)
    if sym:
        pins = symbol_pins(sym)
    notes = []
    if fpname in UNFITTED:
        row.update(status="unfitted", note=UNFITTED[fpname])
        return row
    if fpname in PAD_MAP:
        a, b = indexed(ours_pads), indexed(theirs)
        pairs = [(a[o], b[t]) for o, t in PAD_MAP[fpname] if o in a and t in b]
        notes.append("pads paired by PAD_MAP (numbering differs)")
    elif fpname in OUR_ROLES:
        their_roles = {n: ROLE_ALIASES.get(pins.get(n, "").upper(), "") for n in
                       {p[0] for p in theirs}}
        their_roles = {n: r for n, r in their_roles.items() if r}
        pairs = match_roles(ours_pads, theirs, OUR_ROLES[fpname], their_roles)
        notes.append("polarity by pin name: EasyEDA " +
                     ", ".join(f"{n}={pins.get(n, '?')}" for n in sorted(their_roles)) +
                     " vs ours " + ", ".join(f"{n}={r}" for n, r in sorted(OUR_ROLES[fpname].items())))
    else:
        pairs, only_o, only_t = match_pairs(ours_pads, theirs)
        if only_o or only_t:
            notes.append(f"unmatched pads: ours-only {only_o}, EasyEDA-only {only_t}")
    if len(pairs) < 2:
        row["note"] = "; ".join(notes + ["fewer than 2 matching pads"])
        return row
    fit = best_fit(pairs)
    if len(pairs) == 2 and NONPOLAR_2PAD.search(fpname):
        alt = best_fit(swap_pairs(pairs))
        if (round(alt["rms"], 3), alt["rot"]) < (round(fit["rms"], 3), fit["rot"]):
            fit = alt
    row.update(rot_deg=f"{fit['rot']}", dx_mm=f"{fit['d'][0]:.3f}", dy_mm=f"{fit['d'][1]:.3f}",
               rms_mm=f"{fit['rms']:.3f}", pads=str(len(pairs)),
               mirror_rms_mm=f"{fit['mirror_rms']:.3f}")
    status = "ok"
    if fit["rms"] > RMS_LIMIT:
        status = "defect"
        notes.append(f"rms {fit['rms']:.3f} mm > {RMS_LIMIT}: LCSC part and footprint disagree")
    elif fit["mirror_rms"] < fit["rms"] - MIRROR_MARGIN:
        status = "defect"
        notes.append("fits MIRRORED better than rotated")
    row["status"] = status
    row["note"] = "; ".join(notes)
    return row


def measure_all(libdir=VENDORED, sch=ROOT / "kicad/imx8nano.kicad_sch",
                pcb=ROOT / "kicad/imx8nano.kicad_pcb", refetch=False):
    pairs = bom_pairs(sch)
    ours = our_footprints(pcb)
    rows = []
    for (fpname, lcsc), refs in sorted(pairs.items()):
        if refetch:
            fetch(libdir, lcsc)
        ref = sorted(refs)[0]
        row = measure_pair(fpname, lcsc, ours[ref][1], libdir)
        rs = sorted(refs, key=_natkey)
        row["refs"] = " ".join(rs) if len(rs) <= 4 else " ".join(rs[:3]) + f" ... ({len(rs)})"
        rows.append(row)
    return rows


def _natkey(ref):
    m = re.match(r"([A-Za-z]+)(\d+)$", ref)
    return (m.group(1), int(m.group(2))) if m else (ref, 0)


def read_measurements(path=MEASUREMENTS_CSV):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def write_measurements(rows, path=MEASUREMENTS_CSV):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in FIELDS})


def drift(stored, fresh, tol=0.01):
    """Human-readable differences between two measurement tables ([] = identical)."""
    key = lambda r: (r["footprint"], r["lcsc"])  # noqa: E731
    a, b = {key(r): r for r in stored}, {key(r): r for r in fresh}
    out = [f"new pair {k}" for k in sorted(set(b) - set(a))]
    out += [f"pair gone {k}" for k in sorted(set(a) - set(b))]
    for k in sorted(set(a) & set(b)):
        for col in ("rot_deg", "status"):
            if a[k][col] != b[k][col]:
                out.append(f"{k}: {col} {a[k][col]!r} -> {b[k][col]!r}")
        for col in ("dx_mm", "dy_mm", "rms_mm"):
            x, y = a[k][col], b[k][col]
            if (x == "") != (y == "") or (x != "" and abs(float(x) - float(y)) > tol):
                out.append(f"{k}: {col} {x!r} -> {y!r}")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--lib", help="EasyEDA cache (default data/easyeda, or build/jlc-easyeda with --fetch)")
    ap.add_argument("--fetch", action="store_true", help="refetch every part from EasyEDA first")
    ap.add_argument("--check", action="store_true", help="fail when the stored table drifts")
    ap.add_argument("--write", action="store_true", help="rewrite tools/jlc_measurements.csv")
    ap.add_argument("--vendor", action="store_true", help="copy the cache into data/easyeda")
    a = ap.parse_args(argv)
    lib = Path(a.lib) if a.lib else (FETCHED if a.fetch else VENDORED)
    rows = measure_all(lib, refetch=a.fetch)
    for r in rows:
        print(f"{r['footprint']:<48} {r['lcsc']:<9} rot={r['rot_deg']:>3} dx={r['dx_mm']:>7} "
              f"dy={r['dy_mm']:>7} rms={r['rms_mm']:>6} {r['status']}")
    if a.write:
        write_measurements(rows)
        print(f"wrote {MEASUREMENTS_CSV}")
    if a.vendor:
        vendor(lib)
        print(f"vendored {lib} -> {VENDORED}")
    if a.check:
        diffs = drift(read_measurements(), rows)
        if diffs:
            print("DRIFT vs tools/jlc_measurements.csv:\n  " + "\n  ".join(diffs), file=sys.stderr)
            return 1
        print(f"no drift: {len(rows)} pairs match tools/jlc_measurements.csv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
