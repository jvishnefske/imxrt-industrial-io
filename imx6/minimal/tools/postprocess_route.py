"""Post-processing pass for autorouted imx6/minimal boards (t_a801aa0b).

Usage:
    minimal/tools/kpy_geo.sh minimal/tools/postprocess_route.py minimal/rex.kicad_pcb [--out OUT] [--check] [--prune]

Enforces the JLCPCB economy & stackup invariants that generic autorouters violate:
  1. Strip tracks on unbroken GND planes (In1.Cu, In4.Cu) and non-Power tracks on L4 power (In3.Cu).
  2. Enforce plain through vias >= 0.30 mm drill / >= 0.40 mm pad (pad - drill >= 0.10 mm),
     explicitly tented front and back.
  3. Relocate (via dogbone) or delete any via-in-pad (VIP) sites.
  4. Detect / strip undersized outer-layer power-rail tracks outside footprint courtyards
     (against tools/economy/power_table.py IPC-2221 per-rail widths).
  5. Optionally prune dangling track stubs and dead-end vias (Prune from tools/economy/restack.py).
"""
from __future__ import annotations

import argparse
import collections
import json
import sys
from pathlib import Path

import pcbnew
from shapely.geometry import LineString, box

ECON_DIR = Path(__file__).resolve().parent / "economy"
if str(ECON_DIR) not in sys.path:
    sys.path.insert(0, str(ECON_DIR))

import common  # noqa: E402
import geom  # noqa: E402
import power_table  # noqa: E402
import restack  # noqa: E402
import viajobs  # noqa: E402

MM = pcbnew.FromMM
mm = pcbnew.ToMM

OUTER_LAYERS = (pcbnew.F_Cu, pcbnew.B_Cu)
GND_PLANE_LAYERS = (pcbnew.In1_Cu, pcbnew.In4_Cu)


def required_power_width_mm(netname: str) -> float | None:
    """Return outer-layer IPC-2221 rule width (mm) for a Power rail, or None for non-power / GND."""
    rname = power_table.rail_of(netname)
    if not rname or rname == "GND":
        return None
    for row in power_table.table():
        if row["name"] == rname:
            return float(row["w_outer"])
    return None


def _footprint_courtyards(board: pcbnew.BOARD) -> dict[int, list]:
    """Return {layer_id: [shapely box, ...]} for all footprint courtyards on F.Cu and B.Cu."""
    crts: dict[int, list] = {pcbnew.F_Cu: [], pcbnew.B_Cu: []}
    for fp in board.GetFootprints():
        lay = pcbnew.B_Cu if fp.IsFlipped() else pcbnew.F_Cu
        bb = fp.GetCourtyard(lay).BBox()
        if bb.GetWidth() > 0 and bb.GetHeight() > 0:
            crts[lay].append(box(mm(bb.GetX()), mm(bb.GetY()), mm(bb.GetRight()), mm(bb.GetBottom())))
    return crts


def find_undersized_power_tracks(board: pcbnew.BOARD) -> list[tuple[pcbnew.PCB_TRACK, float, float]]:
    """Find outer-layer power tracks outside all footprint courtyards narrower than their IPC-2221 rule width."""
    crts = _footprint_courtyards(board)
    bad = []
    for t in board.GetTracks():
        if t.Type() == pcbnew.PCB_VIA_T:
            continue
        lay = t.GetLayer()
        if lay not in OUTER_LAYERS:
            continue
        req = required_power_width_mm(t.GetNetname())
        if req is None:
            continue
        w = mm(t.GetWidth())
        if w >= req - 1e-4:
            continue
        ls = LineString([(mm(t.GetStart().x), mm(t.GetStart().y)), (mm(t.GetEnd().x), mm(t.GetEnd().y))])
        # Courtyard neck exemption (matches rex.kicad_dru `!A.intersectsCourtyard('*')`)
        if any(c.intersects(ls) for c in crts[lay]):
            continue
        bad.append((t, w, req))
    return bad


def fix_via_properties(board: pcbnew.BOARD) -> dict[str, int]:
    """Enforce through-hole type, >=0.30 mm drill, >=0.40 mm dia, pad-drill>=0.10 mm, explicit tenting."""
    counts = collections.Counter()
    for t in board.GetTracks():
        if t.Type() != pcbnew.PCB_VIA_T:
            continue
        if t.GetViaType() != pcbnew.VIATYPE_THROUGH:
            t.SetViaType(pcbnew.VIATYPE_THROUGH)
            t.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
            counts["fixed_via_type"] += 1
        drill = t.GetDrill()
        if drill < MM(common.MIN_DRILL) - 10:
            t.SetDrill(MM(common.MIN_DRILL))
            drill = MM(common.MIN_DRILL)
            counts["fixed_drill"] += 1
        dia = t.GetWidth(pcbnew.F_Cu)
        min_dia = max(MM(common.VIA_DIA_BGA), drill + MM(0.10))
        if dia < min_dia - 10:
            t.SetWidth(min_dia)
            counts["fixed_dia"] += 1
        if (
            t.GetFrontTentingMode() != pcbnew.TENTING_MODE_TENTED
            or t.GetBackTentingMode() != pcbnew.TENTING_MODE_TENTED
        ):
            t.SetFrontTentingMode(pcbnew.TENTING_MODE_TENTED)
            t.SetBackTentingMode(pcbnew.TENTING_MODE_TENTED)
            counts["fixed_tenting"] += 1
    return dict(counts)


def strip_illegal_layer_tracks(board: pcbnew.BOARD) -> dict[str, int]:
    """Delete tracks on In1/In4 GND planes and non-Power tracks on In3 power plane."""
    counts = collections.Counter()
    for t in list(board.GetTracks()):
        if t.Type() == pcbnew.PCB_VIA_T:
            continue
        lay = t.GetLayer()
        if lay in GND_PLANE_LAYERS:
            counts[board.GetLayerName(lay)] += 1
            board.RemoveNative(t)
        elif lay == pcbnew.In3_Cu:
            nn = t.GetNetname()
            if not (power_table.is_power(nn) and nn != "GND"):
                counts["In3_non_power"] += 1
                board.RemoveNative(t)
    return dict(counts)


def fix_vias_in_pads(board: pcbnew.BOARD, board_path: str, relocate: bool = True) -> dict[str, int]:
    """Relocate (via DRC-in-the-loop dogbone) or delete vias landing in SMD pads."""
    vips = geom.vias_in_pads(board)
    if not vips:
        return {"found": 0, "moved": 0, "deleted": 0}
    if not relocate:
        seen = set()
        for v, _ref, _pad in vips:
            uid = v.m_Uuid.AsString()
            if uid not in seen:
                seen.add(uid)
                board.RemoveNative(v)
        return {"found": len(seen), "moved": 0, "deleted": len(seen)}

    jobs, olds, seen = [], [], set()
    for v, ref, pad in vips:
        uid = v.m_Uuid.AsString()
        if uid in seen:
            continue
        seen.add(uid)
        net = v.GetNetname()
        wide = net == "GND" or power_table.is_power(net)
        old = v.GetPosition()
        att = [
            t for t in board.GetTracks()
            if t.Type() == pcbnew.PCB_TRACE_T
            and t.GetNetname() == net
            and t.GetLayer() != viajobs.padlayer(pad)
            and (t.GetStart() == old or t.GetEnd() == old)
        ]
        j = viajobs.make_job(
            board, pad.GetParentFootprint(), pad, net,
            0.2 if wide else 0.1, mm(v.GetWidth(pcbnew.F_Cu)),
            att_old=att, old=old,
        )
        j["ref"] = ref
        jobs.append(j)
        olds.append(v)
    for v in olds:
        board.RemoveNative(v)
    failed = viajobs.solve(board, jobs, board_path)
    return {"found": len(jobs), "moved": len(jobs) - len(failed), "deleted": len(failed)}


def audit_board(board: pcbnew.BOARD) -> dict:
    """Read-only check of all router post-processing invariants."""
    gnd_tracks = sum(
        1 for t in board.GetTracks()
        if t.Type() != pcbnew.PCB_VIA_T and t.GetLayer() in GND_PLANE_LAYERS
    )
    in3_sig = sum(
        1 for t in board.GetTracks()
        if t.Type() != pcbnew.PCB_VIA_T
        and t.GetLayer() == pcbnew.In3_Cu
        and not (power_table.is_power(t.GetNetname()) and t.GetNetname() != "GND")
    )
    untented = sum(
        1 for t in board.GetTracks()
        if t.Type() == pcbnew.PCB_VIA_T
        and (
            t.GetFrontTentingMode() != pcbnew.TENTING_MODE_TENTED
            or t.GetBackTentingMode() != pcbnew.TENTING_MODE_TENTED
        )
    )
    small_vias = sum(
        1 for t in board.GetTracks()
        if t.Type() == pcbnew.PCB_VIA_T
        and (
            t.GetDrill() < MM(common.MIN_DRILL) - 10
            or t.GetWidth(pcbnew.F_Cu) < MM(common.VIA_DIA_BGA) - 10
            or t.GetWidth(pcbnew.F_Cu) - t.GetDrill() < MM(0.10) - 10
        )
    )
    vips = len(geom.vias_in_pads(board))
    undersized_pwr = find_undersized_power_tracks(board)
    return {
        "gnd_plane_tracks": gnd_tracks,
        "in3_signal_tracks": in3_sig,
        "untented_vias": untented,
        "undersized_vias": small_vias,
        "vias_in_pads": vips,
        "undersized_power_tracks": len(undersized_pwr),
        "undersized_power_nets": sorted({t.GetNetname() for t, _, _ in undersized_pwr}),
    }


def postprocess(
    board_path: str,
    out_path: str | None = None,
    relocate_vip: bool = True,
    strip_undersized_power: bool = True,
    prune_dangling: bool = True,
) -> dict:
    board = pcbnew.LoadBoard(board_path)
    before = audit_board(board)
    stripped_layers = strip_illegal_layer_tracks(board)
    via_fixes = fix_via_properties(board)
    vip_fixes = fix_vias_in_pads(board, board_path, relocate=relocate_vip)

    removed_pwr = 0
    if strip_undersized_power:
        for trk, _w, _req in find_undersized_power_tracks(board):
            board.RemoveNative(trk)
            removed_pwr += 1

    pruned = dict(restack.Prune(board).run()) if prune_dangling else {}
    after = audit_board(board)

    if out_path:
        pcbnew.SaveBoard(out_path, board, True)

    return {
        "before": before,
        "stripped_layers": stripped_layers,
        "via_fixes": via_fixes,
        "vip_fixes": vip_fixes,
        "removed_undersized_power_tracks": removed_pwr,
        "pruned": pruned,
        "after": after,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Post-process autorouted imx6/minimal PCB")
    ap.add_argument("board", help="Path to rex.kicad_pcb")
    ap.add_argument("--out", help="Output PCB path (default: overwrite input unless --check)")
    ap.add_argument("--check", action="store_true", help="Audit only; exit non-zero on any violation")
    ap.add_argument("--no-relocate-vip", action="store_true", help="Delete VIPs without dogbone relocation search")
    ap.add_argument("--keep-undersized-power", action="store_true", help="Do not delete undersized outer power tracks")
    ap.add_argument("--no-prune", action="store_true", help="Skip dangling track/via pruning")
    args = ap.parse_args()

    if args.check:
        b = pcbnew.LoadBoard(args.board)
        res = audit_board(b)
        print(json.dumps(res, indent=2))
        bad = sum(v for k, v in res.items() if isinstance(v, int))
        return 0 if bad == 0 else 1

    res = postprocess(
        args.board,
        out_path=args.out or args.board,
        relocate_vip=not args.no_relocate_vip,
        strip_undersized_power=not args.keep_undersized_power,
        prune_dangling=not args.no_prune,
    )
    print(json.dumps(res, indent=2))
    bad = sum(v for k, v in res["after"].items() if isinstance(v, int))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
