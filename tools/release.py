#!/usr/bin/env python3
"""Release package for the GitHub Actions release workflow (`just release`).

Builds everything a release carries into one directory, browser-viewable formats first:

  dist/assets/NN-<name>   the files to attach; NN is the priority and sorts the same everywhere
  dist/release-title.txt  one line: the fab-gate verdict, legible at a glance
  dist/release-notes.md   the release body (counts, what is attached and why, what is withheld)
  dist/verdict.json       machine-readable verdict for the workflow (fab_included, counts, ...)

Priority order (a browser opens 1-7 straight from a raw link; 8-9 are text; 10+ need a tool):
  01-03 3D renders (PNG)      04-05 PCB SVG (top / bottom)   06 schematic (PDF)
  07 pin map (Markdown)       08-10 BOM / CPL / hand-assembly BOM (CSV text)
  11 DRC report (JSON)        12 MANIFEST (text)             13 JLCPCB gerbers (zip)

The JLCPCB package is gated by tools/fab.py's own gate, unchanged: `--strict true` fails on any
DRC error AND on any unconnected (unrouted) item. Only when that run exits 0 are the gerbers zip
and its MANIFEST attached. When it does not, the release is still produced -- a review release of a
work-in-progress board is legitimate -- but says so in its title and body; BOM/CPL then come from a
second, non-strict run (they need only DRC errors == 0: the BOM is the schematic and the CPL is the
placement, neither depends on routing) and the gerbers zip of that unrouted board is NOT attached:
it is uploadable to JLCPCB, which is exactly what the gate exists to prevent.

Asset generation failures (a render, an export, a file that is empty or not the format it claims)
are fatal: a release is never published with silently missing pieces.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import fab
from safe_paths import checked_path

ROOT = Path(__file__).resolve().parents[1]

NAME = fab.NAME
ROUTED_BOARD = "kicad/imx8nano.routed.kicad_pcb"
GENERATED_BOARD = "kicad/imx8nano.kicad_pcb"
SCHEMATIC = "kicad/imx8nano.kicad_sch"
PINMAP = "docs/rt1062-pinmap.md"

# Layer sets for the layer SVGs: copper + solder mask + silkscreen + outline, one side each. All
# 13 fab layers in one SVG is unreadable; the inner copper layers are in the gerbers.
SVG_TOP = "F.Cu,F.Mask,F.Silkscreen,Edge.Cuts"
SVG_BOTTOM = "B.Cu,B.Mask,B.Silkscreen,Edge.Cuts"

# (priority, filename, format check, what it is). The order IS the release's order.
ASSETS = [
    (1, "render-iso.png", "png", "3D render, perspective view from the front-left"),
    (2, "render-top.png", "png", "3D render, top side"),
    (3, "render-bottom.png", "png", "3D render, bottom side"),
    (4, "pcb-top.svg", "svg", "top copper + solder mask + silkscreen + outline, vector"),
    (
        5,
        "pcb-bottom.svg",
        "svg",
        ("bottom copper + solder mask + silkscreen + outline, vector, mirrored as seen from below"),
    ),
    (6, "schematic.pdf", "pdf", "the full schematic, one A0 sheet"),
    (7, "rt1062-pinmap.md", "text", "i.MX RT1062 ball / pad / net map, Markdown"),
    (8, f"{NAME}-bom.csv", "text", "JLCPCB BOM, assembled parts"),
    (9, f"{NAME}-cpl.csv", "text", "JLCPCB component placement (centroid) file"),
    (
        10,
        f"{NAME}-bom-manual.csv",
        "text",
        ("parts that overhang the board edge: J6, J7, hand-assembled, not in the BOM/CPL above"),
    ),
    (11, f"{NAME}.drc.json", "text", "raw kicad-cli DRC report (--severity-all, zones refilled)"),
    (12, "MANIFEST.txt", "text", "fab package manifest: sha256s, drill counts, JLC order settings"),
    (
        13,
        f"{NAME}-gerbers.zip",
        "zip",
        ("JLCPCB gerber + drill package (6 layers, ENIG, JLC06161H-3313): upload this to jlcpcb.com"),
    ),
]
BY_NAME = {n: (p, f, d) for p, n, f, d in ASSETS}


def asset_name(name):
    """`render-iso.png` -> `01-render-iso.png`: the priority prefix makes every listing, however
    it sorts, show the viewable formats first."""
    return f"{BY_NAME[name][0]:02d}-{name}"


@dataclass(frozen=True)
class Verdict:
    errors: int
    warnings: int
    unconnected: int
    fab_included: bool

    @property
    def state(self):
        if self.errors:
            return "failed"
        return "included" if self.fab_included else "review"

    @property
    def headline(self):
        if self.state == "included":
            return f"✅ fab package included — {self.errors} errors, {self.unconnected} unconnected"
        if self.state == "failed":
            return f"❌ DRC failed — {self.errors} errors, fab package and BOM/CPL withheld"
        return f"⚠️ review only — {self.unconnected} unconnected (unrouted) items, fab package withheld"

    def withheld_reason(self):
        if self.state == "included":
            return None
        if self.state == "failed":
            return f"fab package withheld: board has {self.errors} DRC error(s)."
        return f"fab package withheld: board is not fully routed ({self.unconnected} unconnected items)."


def pick_board(root=ROOT):
    """(path, is_routed). The routed board when one is committed or generated (`just kopt`),
    else the generated starting placement, which is unrouted by construction."""
    routed = Path(root) / ROUTED_BOARD
    if routed.exists():
        return routed, True
    return Path(root) / GENERATED_BOARD, False


def release_notes(*, tag, commit, board, routed, verdict, attached, stamp, run_url=None):
    """Markdown release body. `attached` is the ordered list of asset names (unprefixed)."""
    v = verdict
    L = [f"# {NAME} {tag}", "", f"**{v.headline}**", ""]
    L += [
        "| DRC errors | DRC warnings | unconnected items |",
        "|---:|---:|---:|",
        f"| {v.errors} | {v.warnings} | {v.unconnected} |",
        "",
    ]
    L += [
        f"- commit `{commit}`",
        f"- board `{board}` — "
        + (
            "routed"
            if routed
            else "**not routed**: the generated starting placement. "
            "`just kopt` writes `kicad/imx8nano.routed.kicad_pcb`, "
            "which a release uses as soon as it exists"
        ),
        f"- built {stamp}" + (f" by [workflow run]({run_url})" if run_url else ""),
        "",
    ]
    reason = v.withheld_reason()
    if reason:
        L += [
            f"> **{reason[0].upper() + reason[1:]}** The gate is `tools/fab.py --strict true`: "
            "any DRC error, or any unconnected item, withholds it. "
            + (
                "BOM and CPL are likewise withheld."
                if v.state == "failed"
                else "The BOM and CPL below are for review of the placement and the part choices; "
                "the CPL is from an unrouted board, which does not change where parts sit."
            ),
            "",
        ]
    else:
        L += [
            "> The board passed the full gate (`tools/fab.py --strict true`): 0 DRC errors and "
            "every net routed. `" + asset_name(f"{NAME}-gerbers.zip") + "` is the JLCPCB "
            "upload.",
            "",
        ]
    L += [
        "## Attached, in order",
        "",
        ("Formats a browser opens directly from the link come first; the rest need a viewer or a tool."),
        "",
    ]
    L += ["| # | file | what |", "|--:|---|---|"]
    for n in attached:
        p, _, d = BY_NAME[n]
        L.append(f"| {p} | `{asset_name(n)}` | {d} |")
    missing = [n for _, n, _, _ in ASSETS if n not in attached]
    if missing:
        L += ["", "Not attached: " + ", ".join(f"`{n}`" for n in missing) + "."]
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------- asset validation


def check_asset(path, kind):
    """None if `path` really is the format it claims, else why not."""
    p = Path(path)
    if not p.is_file():
        return "missing"
    head = p.read_bytes()[:512]
    if not head:
        return "empty"
    if kind == "png" and not head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "not a PNG"
    if kind == "pdf" and not head.startswith(b"%PDF-"):
        return "not a PDF"
    if kind == "svg" and b"<svg" not in p.read_bytes()[:4096]:
        return "not an SVG"
    if kind == "zip":
        import zipfile

        if not zipfile.is_zipfile(p):
            return "not a zip"
    if kind == "text":
        try:
            head.decode("utf-8")
        except UnicodeDecodeError as e:
            if e.start < len(head) - 4:  # a multi-byte char cut by the 512-byte slice is fine
                return "not text"
    return None


# ---------------------------------------------------------------- orchestration


def _headless_env():
    """kicad-cli's 3D render needs no display; stripping DISPLAY makes a desktop run behave like
    the headless CI runner instead of depending on the developer's X server."""
    env = dict(os.environ)
    env.pop("DISPLAY", None)
    env.pop("WAYLAND_DISPLAY", None)
    return env


def default_run(cmd, **kw):
    # Callers inspect returncode themselves; a caller may still ask for check=True.
    check = kw.pop("check", False)
    return subprocess.run(
        [str(c) for c in cmd], check=check, capture_output=True, text=True, env=_headless_env(), **kw
    )


def _must(run, cmd):
    r = run(cmd)
    if r.returncode != 0:
        raise RuntimeError(f"{' '.join(map(str, cmd))} failed ({r.returncode})\n{r.stdout}{r.stderr}")
    return r


def render_cmds(board, out):
    """kicad-cli 3D renders: opaque background (a transparent PNG is unreadable on a dark-mode
    page), high quality, sizes matched to the owner's ad-hoc renders."""
    common = ["--quality", "high", "--background", "opaque"]
    return [
        [
            "kicad-cli",
            "pcb",
            "render",
            "--perspective",
            "--rotate",
            "-45,0,45",
            "--floor",
            *common,
            "-w",
            "2000",
            "-h",
            "1400",
            "-o",
            out / "render-iso.png",
            board,
        ],
        [
            "kicad-cli",
            "pcb",
            "render",
            "--side",
            "top",
            *common,
            "-w",
            "2000",
            "-h",
            "1600",
            "-o",
            out / "render-top.png",
            board,
        ],
        [
            "kicad-cli",
            "pcb",
            "render",
            "--side",
            "bottom",
            *common,
            "-w",
            "2000",
            "-h",
            "1600",
            "-o",
            out / "render-bottom.png",
            board,
        ],
    ]


def svg_cmds(board, out):
    common = [
        "--mode-single",
        "--page-size-mode",
        "2",
        "--exclude-drawing-sheet",
        "--subtract-soldermask",
        "--check-zones",
    ]
    return [
        ["kicad-cli", "pcb", "export", "svg", *common, "--layers", SVG_TOP, "-o", out / "pcb-top.svg", board],
        [
            "kicad-cli",
            "pcb",
            "export",
            "svg",
            *common,
            "--mirror",
            "--layers",
            SVG_BOTTOM,
            "-o",
            out / "pcb-bottom.svg",
            board,
        ],
    ]


def fab_cmd(board, out, strict):
    return [
        sys.executable,
        ROOT / "tools/fab.py",
        "--board",
        board,
        "--out",
        out,
        "--strict",
        "true" if strict else "false",
    ]


def git_head(root=ROOT):
    r = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True, check=False
    )
    return r.stdout.strip() or "(no git)"


def package(
    board,
    routed,
    out,
    work,
    tag,
    *,
    run=default_run,
    commit=None,
    run_url=None,
    stamp=None,
    sch=ROOT / SCHEMATIC,
    pinmap_src=ROOT / PINMAP,
):
    """Build `out`/assets, release-title.txt, release-notes.md, verdict.json. Returns the Verdict.

    Fatal (raises): a render/export failing, or an asset that is empty or the wrong format.
    Not fatal: the fab gate -- its verdict is the point of the release notes.
    """
    out, work = Path(out), Path(work)
    for d in (out, work):
        if d.exists():
            shutil.rmtree(d)
    assets = out / "assets"
    gen = work / "gen"
    assets.mkdir(parents=True)
    gen.mkdir(parents=True)

    # 1. the JLCPCB gate, exactly `just fab ... true`
    strict_dir = work / "fab-strict"
    strict = run(fab_cmd(board, strict_dir, True))
    strict_ok = strict.returncode == 0
    sys.stdout.write(strict.stdout + strict.stderr)
    src, last = strict_dir, strict
    if not strict_ok:
        # 2. review run: BOM/CPL need only DRC errors == 0 (fab.py's non-strict gate)
        src = work / "fab-review"
        last = run(fab_cmd(board, src, False))
        sys.stdout.write(last.stdout + last.stderr)
    drc_json = src / f"{NAME}.drc.json"
    if not drc_json.exists():
        raise RuntimeError(f"tools/fab.py produced no DRC report in {src}:\n{last.stdout}{last.stderr}")
    errors, warnings, unconnected = fab.drc_counts(json.loads(drc_json.read_text()))
    verdict = Verdict(errors, warnings, unconnected, fab_included=strict_ok)
    # fab.py exiting non-zero for a reason other than its DRC gate (a part with no LCSC number,
    # kicad-cli crashing) is a build failure, not a verdict: don't dress it up as "review only".
    # strict must agree with fab.gate on the counts; the review run may fail only on errors.
    if strict_ok != (fab.gate(errors, unconnected, True) is None) or (last.returncode != 0 and errors == 0):
        raise RuntimeError(f"tools/fab.py failed outside its DRC gate:\n{last.stdout}{last.stderr}")

    # 3. viewable assets
    for cmd in render_cmds(board, gen) + svg_cmds(board, gen):
        _must(run, cmd)
    _must(run, ["kicad-cli", "sch", "export", "pdf", "-o", gen / "schematic.pdf", sch])
    _must(run, [sys.executable, ROOT / "tools/pinmap_doc.py"])
    shutil.copy(pinmap_src, gen / "rt1062-pinmap.md")

    # 4. collect in priority order
    sources = {
        n: gen / n
        for n in (
            "render-iso.png",
            "render-top.png",
            "render-bottom.png",
            "pcb-top.svg",
            "pcb-bottom.svg",
            "schematic.pdf",
            "rt1062-pinmap.md",
        )
    }
    if errors == 0:  # BOM/CPL exist iff fab.py got past its DRC gate
        for n in (f"{NAME}-bom.csv", f"{NAME}-cpl.csv", f"{NAME}-bom-manual.csv"):
            sources[n] = src / n
    sources[f"{NAME}.drc.json"] = drc_json
    if strict_ok:
        sources["MANIFEST.txt"] = src / "MANIFEST.txt"
        sources[f"{NAME}-gerbers.zip"] = src / f"{NAME}-gerbers.zip"

    attached = []
    for _, name, kind, _ in ASSETS:
        if name not in sources:
            continue
        why = check_asset(sources[name], kind)
        if why:
            raise RuntimeError(f"asset {name}: {why} ({sources[name]})")
        shutil.copy(sources[name], assets / asset_name(name))
        attached.append(name)

    # 5. title, notes, verdict
    stamp = stamp or datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    commit = commit or git_head()
    rel = os.path.relpath(board, ROOT) if str(board).startswith(str(ROOT)) else str(board)
    (out / "release-title.txt").write_text(f"{tag} — {verdict.headline}\n")
    (out / "release-notes.md").write_text(
        release_notes(
            tag=tag,
            commit=commit,
            board=rel,
            routed=routed,
            verdict=verdict,
            attached=attached,
            stamp=stamp,
            run_url=run_url,
        )
    )
    (out / "verdict.json").write_text(
        json.dumps(
            {
                "state": verdict.state,
                "fab_included": verdict.fab_included,
                "errors": errors,
                "warnings": warnings,
                "unconnected": unconnected,
                "board": rel,
                "routed_board": routed,
                "commit": commit,
                "assets": [asset_name(n) for n in attached],
            },
            indent=2,
        )
        + "\n"
    )
    return verdict


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--board", help="default: the routed board if present, else the generated one")
    ap.add_argument("--out", default=str(ROOT / "dist"))
    ap.add_argument("--work", default=str(ROOT / "build/release-work"))
    ap.add_argument("--tag", default="dev")
    ap.add_argument("--run-url", default=None)
    a = ap.parse_args(argv)
    if a.board:
        board = Path(checked_path(a.board))
        routed = board.name.endswith(".routed.kicad_pcb")
    else:
        board, routed = pick_board()
    out, work = checked_path(a.out), checked_path(a.work)
    v = package(board, routed, out, work, a.tag, run_url=a.run_url)
    print(f"\n{v.headline}\nassets in {out}/assets:")
    for f in sorted((Path(out) / "assets").iterdir()):
        print(f"  {f.stat().st_size:>9}  {f.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
