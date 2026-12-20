"""Wrappers around kicad-cli (ERC, BOM, netlist)."""

import json
import shutil
import subprocess
from pathlib import Path


def have_kicad_cli():
    return shutil.which("kicad-cli") is not None


def _run(args):
    return subprocess.run(["kicad-cli", *args], capture_output=True, text=True)


def run_erc(sch, out_json, severity_all=True, ignore=()):
    """Run ERC. Returns (violation_count, report_dict); `ignore` = violation types not counted."""
    args = ["sch", "erc", "--format", "json", "--output", str(out_json)]
    if severity_all:
        args.append("--severity-all")
    r = _run(args + [str(sch)])
    if not Path(out_json).exists():
        raise RuntimeError(f"kicad-cli erc failed: {r.stderr or r.stdout}")
    rep = json.loads(Path(out_json).read_text())
    n = sum(1 for s in rep.get("sheets", []) for v in s.get("violations", []) if v.get("type") not in ignore)
    return n, rep


def export_bom(
    sch, out_csv, fields="Reference,Value,Footprint,LCSC,${QUANTITY}", group_by="Value,Footprint,LCSC"
):
    r = _run(
        [
            "sch",
            "export",
            "bom",
            "--output",
            str(out_csv),
            "--fields",
            fields,
            "--labels",
            "Refs,Value,Footprint,LCSC,Qty",
            "--group-by",
            group_by,
            "--ref-range-delimiter",
            "",
            str(sch),
        ]
    )
    if not Path(out_csv).exists():
        raise RuntimeError(f"kicad-cli bom failed: {r.stderr or r.stdout}")
    return Path(out_csv)


def export_netlist(sch, out_net, fmt="kicadsexpr"):
    r = _run(["sch", "export", "netlist", "--format", fmt, "--output", str(out_net), str(sch)])
    if not Path(out_net).exists():
        raise RuntimeError(f"kicad-cli netlist failed: {r.stderr or r.stdout}")
    return Path(out_net)
