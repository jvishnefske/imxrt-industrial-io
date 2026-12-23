#!/usr/bin/env python3
"""JLCPCB fabrication + assembly package (`just fab`): gerbers, BOM, CPL, manifest into fab/.

The board input is the ROUTED board by default (kicad/imx8nano.routed.kicad_pcb); the BOM comes
from the schematic, whose exclusion flags (in_bom/exclude_from_bom/dnp) gen.bom.schematic_lines
already honours -- test pads and mounting holes never reach JLC's uploader from here.

JLCPCB references (fetched 2026-12-09; no kicad-10 article exists yet, the kicad-9 one is
verified on 9.0.4 and the BOM/CPL one on KiCad 10.0.3):
  [1] https://jlcpcb.com/help/article/how-to-generate-gerber-and-drill-files-in-kicad-9
      (also .../how-to-generate-gerber-and-drill-files-in-kicad-8): layer set; subtract
      soldermask from silkscreen ON; check zone fills ON; Protel filename extensions ON;
      X2 format + netlist attributes ON ("Tick for DFM improvements" -- the old advice to
      disable X2 is no longer JLC's position); Excellon drills with PTH/NPTH SEPARATE,
      absolute origin ("to match the Gerber coordinate system"), mm, decimal zeros; the map
      file is "for human reading" and skipped here.
  [2] https://jlcpcb.com/help/article/how-to-generate-the-bom-and-centroid-file-from-kicad
      BOM columns Comment/Designator/Footprint/LCSC Part #; CPL columns Designator/Mid X/
      Mid Y/Layer/Rotation, millimetres; recommends the Fabrication Toolkit plugin.
  [3] same article + bennymeg/Fabrication-Toolkit plugins/process.py for the bottom-side
      convention JLC never wrote down (coordinates un-mirrored, rotation 180 - theta).
  [4] https://jlcpcb.com/capabilities/pcb-capabilities and https://jlcpcb.com/impedance
      (6-layer limits, JLC06161H-3313) -- quoted in the manifest.
  [5] tools/jlc_rotations.csv: per-footprint rotation offset AND origin offset (dx_mm, dy_mm),
      measured against JLC's own EasyEDA footprints by tools/jlc_measure.py
      (docs/jlc-easyeda-alignment.md); JLC places a part by ITS footprint origin, so the CPL
      position is shifted by that offset.

Gates: kicad-cli DRC runs first. Severity-error violations fail the build; unconnected items
print a loud warning and are recorded in the manifest (--strict true turns them into a failure).
"""
import argparse
import csv
import hashlib
import json
import math
import re
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from gen import bom  # noqa: E402

NAME = "imx8nano"

# J6 (DIN 41612 backplane header, 7.44 mm housing overhang off the rear edge) and J7 (the 12-port
# RJ45 field block, 6.1 mm off the front edge) are large THT connectors that overhang the board
# outline -- outside JLC's assembly envelope, and nothing in the schematic marks an assembly
# service, so the split is made here, explicitly. They go to fab/<name>-bom-manual.csv and are
# left out of the CPL; the manifest says so.
MANUAL_REFS = {"J6", "J7"}

# Copper, paste, silkscreen, mask and outline: the 13 layers JLC asks for on a 6-layer board [1].
# Courtyard/fab layers are deliberately not plotted.
GERBER_LAYERS = ("F.Cu,In1.Cu,In2.Cu,In3.Cu,In4.Cu,B.Cu,"
                 "F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts")

ROTATIONS_CSV = Path(__file__).resolve().parent / "jlc_rotations.csv"

BOM_HEADER = ["Comment", "Designator", "Footprint", "LCSC Part #"]   # [2]
CPL_HEADER = ["Designator", "Mid X", "Mid Y", "Layer", "Rotation"]   # [3]


def _natkey(ref):
    m = re.match(r"([A-Za-z]+)(\d+)$", ref)
    return (m.group(1), int(m.group(2))) if m else (ref, 0)


def short_footprint(fp):
    """JLC's Footprint column wants the footprint name, not the KiCad library prefix."""
    return fp.split(":", 1)[1] if ":" in fp else fp


def jlc_bom(lines, manual_refs=frozenset(MANUAL_REFS)):
    """Group (value, footprint, lcsc, ref) lines into JLC BOM rows.

    Returns (rows, manual_rows, refs, manual_refs_seen): rows are dicts keyed by BOM_HEADER,
    grouped by (value, footprint, LCSC), designators in natural order. A non-manual part without
    an LCSC number is a hard error: it would upload as an unsourceable line.
    """
    groups, manual, refs, manual_seen = {}, {}, set(), set()
    missing = []
    for value, fp, lcsc, ref in lines:
        if ref in manual_refs:
            manual.setdefault((value, fp, lcsc), []).append(ref)
            manual_seen.add(ref)
            continue
        if not lcsc:
            missing.append(ref)
            continue
        groups.setdefault((value, fp, lcsc), []).append(ref)
        refs.add(ref)
    if missing:
        raise ValueError(f"assembled parts with no LCSC number: {sorted(missing, key=_natkey)}")

    def rows_of(d):
        return [{"Comment": v, "Designator": ",".join(sorted(rs, key=_natkey)),
                 "Footprint": short_footprint(f), "LCSC Part #": lcsc}
                for (v, f, lcsc), rs in sorted(d.items())]
    return rows_of(groups), rows_of(manual), refs, manual_seen


class Rule(NamedTuple):
    rx: "re.Pattern"
    offset: float        # degrees, added to the (bottom-corrected) KiCad rotation
    source: str
    dx: float = 0.0      # JLC footprint origin in OUR footprint frame, mm (library frame, y down)
    dy: float = 0.0


def load_rotations(path=ROTATIONS_CSV):
    """tools/jlc_rotations.csv: footprint-name regex -> Rule(rx, offset deg, source, dx mm, dy mm).

    dx_mm/dy_mm are optional columns (a file with the old three columns loads with 0, 0).
    """
    rules = []
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            if not row["pattern"].strip() or row["pattern"].startswith("#"):
                continue
            rules.append(Rule(re.compile(row["pattern"]), float(row["offset_deg"]),
                              row.get("source") or "",
                              float(row.get("dx_mm") or 0), float(row.get("dy_mm") or 0)))
    return rules


def package_rule(package, rules):
    """First matching rule or None."""
    for rule in rules:
        if rule[0].search(package):
            return Rule(*rule)          # also accepts the old (rx, offset, source) tuples
    return None


def rotation_offset(package, rules):
    """First matching rule wins. Returns (offset, matched) so unmatched packages can be listed."""
    rule = package_rule(package, rules)
    return (rule.offset, True) if rule else (0.0, False)


def origin_shift(rot_deg, dx, dy, bottom):
    """CPL (x, y) shift for a part whose JLC footprint origin sits at (dx, dy) in our footprint frame.

    `rot_deg` is KiCad's own rotation of the footprint (the pos file's Rot). KiCad's rotation is
    counter-clockwise on screen with y down: R(a)(x, y) = (x cos a + y sin a, -x sin a + y cos a).
    A top footprint puts the point (dx, dy) at R(rot)(dx, dy) from its origin; a bottom footprint is
    stored mirrored in y, so the point lands at R(rot)(dx, -dy). The CPL is in the Gerber frame
    (y up), so the board-frame y shift is negated.
    """
    a = math.radians(rot_deg)
    c, s = math.cos(a), math.sin(a)
    if bottom:
        dy = -dy
    return dx * c + dy * s, -(-dx * s + dy * c)


def jlc_cpl(pos_rows, rules, refs):
    """kicad-cli `pcb export pos --format csv --units mm` rows -> JLC CPL rows.

    Only `refs` (the JLC-assembled set) are kept. kicad-cli already emits the position file in
    Gerber space (y-up, so PosY is the negated board y), which is the frame the Gerbers and
    drills are plotted in (all three default to the absolute page origin; no aux origin is set
    on this board). Mid X / Mid Y pass through unchanged for BOTH sides: JLC reads bottom
    coordinates as seen from the top, un-mirrored. Rotation: JLC wants bottom parts "as viewed
    from above the component", i.e. (180 - rot); the per-package offset from jlc_rotations.csv
    is added after that inversion. The position moves to JLC's footprint origin by the rule's
    (dx, dy) rotated with the part (origin_shift). Both conventions follow bennymeg/Fabrication-Toolkit
    plugins/process.py (the plugin JLC's article [3] recommends; JLC publishes no bottom-side
    math of its own). Returns (rows, unmatched_packages).
    """
    rows, unmatched = [], set()
    for r in pos_rows:
        if r["Ref"] not in refs:
            continue
        rule = package_rule(r["Package"], rules)
        if rule is None:
            unmatched.add(r["Package"])
            rule = Rule(None, 0.0, "")
        off = rule.offset
        kicad_rot = float(r["Rot"])
        bottom = r["Side"] != "top"
        rot = 180.0 - kicad_rot if bottom else kicad_rot
        sx, sy = origin_shift(kicad_rot, rule.dx, rule.dy, bottom)
        rows.append({"Designator": r["Ref"],
                     "Mid X": f"{float(r['PosX']) + sx:.4f}",
                     "Mid Y": f"{float(r['PosY']) + sy:.4f}",
                     "Layer": "Top" if r["Side"] == "top" else "Bottom",
                     "Rotation": f"{(rot + off) % 360:g}"})
    rows.sort(key=lambda r: _natkey(r["Designator"]))
    return rows, sorted(unmatched)


def verify_in_preview(rules, packages):
    """Packages (of the CPL) whose rule asks for a look in JLC's 3D preview, or that have no rule."""
    out = []
    for pkg in sorted(set(packages)):
        rule = package_rule(pkg, rules)
        if rule is None or "verify in 3d preview" in rule.source.lower():
            out.append(pkg)
    return out


def drc_counts(report):
    """(errors, warnings, unconnected) from a kicad-cli `pcb drc --format json` report."""
    sev = [v.get("severity") for v in report.get("violations", [])]
    return sev.count("error"), sev.count("warning"), len(report.get("unconnected_items", []))


def gate(errors, unconnected, strict):
    """None if packaging may proceed, else why not. DRC errors always fail; unconnected
    (unrouted) items fail only under --strict true -- the default is a loud warning, because
    the committed routed board still carries open connections and a review package of it is
    legitimate. An order is not."""
    if errors:
        return f"{errors} DRC errors -- not packaging a failing board"
    if strict and unconnected:
        return f"strict: {unconnected} unconnected (unrouted) items"
    return None


def count_drill_hits(text):
    """Drill hits in an Excellon file body: one per coordinate line (a G85 slot is one hole pair
    routed as a slot, counted once)."""
    return sum(1 for ln in text.splitlines() if re.match(r"^X-?[\d.]+Y-?[\d.]+", ln))


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _run(args, **kw):
    r = subprocess.run(args, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        raise RuntimeError(f"{' '.join(map(str, args))}\n{r.stdout}{r.stderr}")
    return r


def write_csv(path, header, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=header)
        w.writeheader()
        w.writerows(rows)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--board", default=str(ROOT / "kicad/imx8nano.routed.kicad_pcb"))
    ap.add_argument("--sch", default=str(ROOT / "kicad/imx8nano.kicad_sch"))
    ap.add_argument("--out", default=str(ROOT / "fab"))
    ap.add_argument("--preview", action="store_true",
                    help="PREVIEW-ONLY package of an unrouted board (JLC web placement / 3D preview); "
                         "the manifest says so and it must not be ordered")
    ap.add_argument("--strict", default="false", choices=["true", "false"],
                    help="true: fail when the board has unconnected (unrouted) items")
    a = ap.parse_args(argv)
    board, out = Path(a.board), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    gdir = out / "gerbers"
    gdir.mkdir(exist_ok=True)
    for old in gdir.iterdir():
        old.unlink()

    # -- gate: DRC first, nothing is packaged off a board that fails it
    drc_json = out / f"{NAME}.drc.json"
    _run(["kicad-cli", "pcb", "drc", "--severity-all", "--refill-zones", "--format", "json",
          "-o", str(drc_json), str(board)])
    report = json.loads(drc_json.read_text())
    errors, warnings, unconnected = drc_counts(report)
    print(f"DRC: {errors} errors, {warnings} warnings, {unconnected} unconnected items")
    if unconnected:
        print(f"\nWARNING: {unconnected} unconnected (unrouted) items on {board}.\n"
              f"This board is NOT fully routed; the package is for review, not for ordering.\n",
              file=sys.stderr)
    msg = gate(errors, unconnected, a.strict == "true")
    if msg:
        sys.exit(f"FAIL: {msg} ({board})")

    # -- gerbers + drills [1]
    _run(["kicad-cli", "pcb", "export", "gerbers", "-o", str(gdir),
          "--layers", GERBER_LAYERS, "--exclude-value", "--subtract-soldermask",
          "--check-zones", str(board)])
    _run(["kicad-cli", "pcb", "export", "drill", "-o", str(gdir) + "/",
          "--format", "excellon", "--drill-origin", "absolute",
          "--excellon-separate-th", "--excellon-units", "mm",
          "--excellon-zeros-format", "decimal", str(board)])
    gfiles = sorted(gdir.iterdir())
    zpath = out / f"{NAME}-gerbers.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for f in gfiles:
            z.write(f, f.name)
    pth = next(f for f in gfiles if f.name.endswith("-PTH.drl"))
    npth = next(f for f in gfiles if f.name.endswith("-NPTH.drl"))
    pth_hits = count_drill_hits(pth.read_text())
    npth_hits = count_drill_hits(npth.read_text())

    # -- BOM [2]
    rows, manual_rows, refs, _ = jlc_bom(bom.schematic_lines(a.sch))
    bom_csv = out / f"{NAME}-bom.csv"
    man_csv = out / f"{NAME}-bom-manual.csv"
    write_csv(bom_csv, BOM_HEADER, rows)
    write_csv(man_csv, BOM_HEADER, manual_rows)

    # -- CPL [3][4]
    pos_csv = out / f"{NAME}.pos.csv"
    _run(["kicad-cli", "pcb", "export", "pos", "--format", "csv", "--units", "mm",
          "--side", "both", "--exclude-dnp", "-o", str(pos_csv), str(board)])
    with open(pos_csv, newline="") as f:
        pos_rows = list(csv.DictReader(f))
    rules = load_rotations()
    cpl_rows, unmatched = jlc_cpl(pos_rows, rules, refs)
    cpl_csv = out / f"{NAME}-cpl.csv"
    write_csv(cpl_csv, CPL_HEADER, cpl_rows)
    if unmatched:
        print(f"CPL: no rotation rule for {len(unmatched)} package(s) -- "
              f"eyeball these in JLC's pre-order 3D preview:")
        for p in unmatched:
            print(f"  {p}")

    # -- manifest
    head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"],
                          capture_output=True, text=True).stdout.strip() or "(no git)"
    dirty = bool(subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain"],
                                capture_output=True, text=True).stdout.strip())
    stamp = _run(["date", "-u", "+%Y-%m-%dT%H:%M:%SZ"]).stdout.strip()
    deliver = [zpath, bom_csv, man_csv, cpl_csv]
    man = manifest_text(board=board, commit=head, dirty=dirty, stamp=stamp,
                        files=[(f.name, f.stat().st_size, sha256(f)) for f in deliver],
                        bom_lines=len(rows), parts=len(refs), manual=manual_rows,
                        cpl_rows=len(cpl_rows), pth=pth_hits, npth=npth_hits,
                        gerbers=len(gfiles), errors=errors, warnings=warnings,
                        unconnected=unconnected, unmatched=unmatched, preview=a.preview,
                        verify=verify_in_preview(rules, [r["Package"] for r in pos_rows
                                                         if r["Ref"] in refs]))
    (out / "MANIFEST.txt").write_text(man)
    print(f"\nwrote {zpath} ({len(gfiles)} files), {bom_csv.name} ({len(rows)} lines), "
          f"{man_csv.name} ({len(manual_rows)} lines), {cpl_csv.name} ({len(cpl_rows)} rows), "
          f"MANIFEST.txt")
    return 0


def manifest_text(*, board, commit, dirty, stamp, files, bom_lines, parts, manual, cpl_rows,
                  pth, npth, gerbers, errors, warnings, unconnected, unmatched, preview=False, verify=()):
    manual_names = ", ".join(r["Designator"] + " " + r["Comment"] for r in manual) or "none"
    lines = [
        f"# {NAME} JLCPCB fabrication package",
        *([ "*** PREVIEW ONLY -- UNROUTED BOARD. Fine for JLC's web placement / 3D preview",
            "*** (checking CPL position + rotation); NOT for ordering: no copper is routed. ***"]
          if preview else []),
        f"board:   {board}",
        f"commit:  {commit}{' (DIRTY TREE)' if dirty else ''}",
        f"date:    {stamp}",
        "",
        "## files (sha256)",
        *[f"{sha}  {name}  ({size} bytes)" for name, size, sha in files],
        "",
        "## counts",
        f"gerber+drill files in zip: {gerbers}",
        f"drill hits: {pth} PTH, {npth} NPTH",
        f"BOM: {bom_lines} lines, {parts} JLC-assembled parts",
        f"hand-assembly (NOT in the JLC BOM/CPL, see {NAME}-bom-manual.csv): {manual_names}",
        f"CPL rows: {cpl_rows}",
        "",
        "## DRC (kicad-cli pcb drc --severity-all --refill-zones)",
        f"errors: {errors}   warnings: {warnings}   unconnected items: {unconnected}",
        *([f"*** NOT FULLY ROUTED: {unconnected} unconnected items -- do not order this. ***"]
          if unconnected else []),
        "",
        "## JLC order settings (docs/stackup.md)",
        "layers: 6, size 100 x 100 mm, thickness 1.6 mm",
        "stackup: JLC06161H-3313 (impedance control: YES, select this stackup; re-check",
        "  against jlcpcb.com/impedance before ordering -- docs/stackup.md)",
        "copper: outer 1 oz, inner 0.5 oz; surface finish: ENIG",
        "vias: through only, 0.3 mm dia / 0.15 mm drill min (no blind/buried)",
        "min track/space used: 0.1/0.1 mm; copper-to-edge 0.2 mm; hole-to-hole 0.25 mm",
        "assembly: U1 (BGA-196) is alone on the BOTTOM side, everything else on top ->",
        "  order DOUBLE-SIDED assembly (both Economic and Standard PCBA take it now,",
        "  jlcpcb.com/capabilities/pcb-assembly-capabilities) and expect it to cost more than",
        "  single-sided; the alternative is single-side top SMT + hand/rework placement of U1",
        "  (docs/stackup.md 'Double-sided load').",
        f"hand-assembled after delivery: {manual_names}",
    ]
    if unmatched:
        lines += ["", "## CPL packages with no rotation rule (verify in JLC 3D preview)",
                  *unmatched]
    if verify:
        lines += ["", "## CPL packages to confirm in JLC's 3D preview (tools/jlc_rotations.csv,",
                  "## docs/jlc-easyeda-alignment.md)", *verify]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    raise SystemExit(main())
