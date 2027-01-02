"""Guided power-rail & GND plane-via router for imx6/minimal/rex.kicad_pcb (t_33f0ecc0).

Usage:
    minimal/tools/kpy_geo.sh minimal/tools/route_power.py minimal/rex.kicad_pcb [--out OUT]

Strategy (per tools/economy/power_table.py, rex.kicad_dru, test_power_copper.py, test_economy.py):
  1. Add / reinforce copper pour bridges on F.Cu / B.Cu / In3.Cu for the high-current rails
     whose zones were separated during the economy restack (+VIN, +1V375, +1V375_VDDSOC_IN,
     +2V5, +1V5_DDR, PHASE1_3V3, +5V_USB_VBUS, USB_HOST_VBUS), never entering SOUTH_STRIP
     for new U3 zones and never routing tracks on In1.Cu/In4.Cu.
  2. Place DRC-in-the-loop stitching vias (0.30/0.60 mm power vias, 0.30/0.45 mm pad vias,
     0.30/0.40 mm BGA vias; all plain through, explicitly tented front+back, 0 VIP) in every
     multi-layer power zone overlap and at every plane-covered unconnected Power/GND SMD pad.
  3. Route remaining unconnected narrow Power rails (+3V0_ALWAYS, SW_3V0_SNVS, +2V5_ETH_IO,
     +DDR_VREF, IMX6_SUPPLY_GROUPS, etc.) at >= their IPC-2221 outer-layer rule width
     (with legal <= 1.0 mm courtyard necks inside footprint courtyards) using grid A* + DRC check.
"""
from __future__ import annotations

import argparse
import collections
import heapq
import json
import math
import os
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np
import pcbnew
from shapely.geometry import LineString, Point, Polygon, box

ECON_DIR = Path(__file__).resolve().parent / "economy"
if str(ECON_DIR) not in sys.path:
    sys.path.insert(0, str(ECON_DIR))

import common  # noqa: E402
import drc  # noqa: E402
import geom  # noqa: E402
import power_table  # noqa: E402
import viajobs  # noqa: E402

MM = pcbnew.FromMM
mm = pcbnew.ToMM

# Zone bridge definitions: (zone_name, net_name, layer_id, priority, x0, y0, x1, y1)
# All names start with "RPWR_" so the script is 100% idempotent (removes old RPWR_ zones before recreating).
POWER_BRIDGE_ZONES = [
    # PHASE1_3V3 (3 A): parallel B.Cu bridge matching B8B_SW_U11 under U11.8 / L1.2 / D6.1
    ("RPWR_PHASE1_3V3_B", "/PWR 3V3, 1V375/PHASE1_3V3", pcbnew.B_Cu, 95, 61.0, 117.6, 67.2, 126.2),
    # +1V5_DDR (3 A): parallel B.Cu bridge from L5.2 (133.5, 128.5) to B3D_DDR_B_S (117..125.6), clear of SOUTH_STRIP
    ("RPWR_1V5_DDR_L5_B", "+1V5_DDR", pcbnew.B_Cu, 105, 126.2, 124.5, 136.0, 131.5),
    ("RPWR_1V5_DDR_MID_B", "+1V5_DDR", pcbnew.B_Cu, 105, 117.0, 124.5, 127.0, 127.9),
    # +VIN (5 A): F.Cu bridge connecting U13.7 (130.57, 114.26) & C228.1 (127.77, 115.1) over B8B_VIN_U13
    ("RPWR_VIN_U13_F", "+VIN", pcbnew.F_Cu, 94, 126.2, 112.8, 131.5, 116.5),
    # +1V375_VDDSOC_IN (2.5 A): In3.Cu bridge joining core-1V375_VDDSOC_IN-1 (FB2.2) to core-1V375_VDDSOC_IN-0 (U1)
    ("RPWR_VDDSOC_BR_In3", "/CPU-POWER/+1V375_VDDSOC_IN", pcbnew.In3_Cu, 204, 87.2, 102.5, 98.4, 107.6),
    # +1V375 (3 A): In3.Cu bridge (prio 206) connecting PWR_1V375_In3 (L2.2) up to U1 VDDARM balls (x=99.2, y=96..101)
    # and F.Cu bridge over U1 decoupling caps C90..C111
    ("RPWR_1V375_U1_In3", "+1V375", pcbnew.In3_Cu, 206, 98.5, 95.5, 99.9, 106.5),
    ("RPWR_1V375_U1_F", "+1V375", pcbnew.F_Cu, 46, 95.5, 94.2, 107.4, 103.8),
    ("RPWR_1V375_L2_B", "+1V375", pcbnew.B_Cu, 46, 78.5, 115.0, 91.5, 122.0),
    # +2V5 (3 A): B.Cu bridge from 2V5_In3_link/B3C_2V5_7 west/south to Y4 (79.4, 109.2) & C153 (75.8, 105.4)
    ("RPWR_2V5_W_B", "+2V5", pcbnew.B_Cu, 45, 74.8, 86.5, 89.5, 111.5),
    # +5V_USB_VBUS (2 A): B.Cu trunk linking L6.2 (102.4, 62.75) -> B3D_USBV_B -> U17/U18 (66.5..103.5, 59.5..70.0)
    ("RPWR_5V_VBUS_B", "+5V_USB_VBUS", pcbnew.B_Cu, 115, 66.5, 59.5, 103.5, 70.0),
    # USB_HOST_VBUS (1 A): B.Cu pour covering U17.1, J5 (A4/A9/B4/B9), C261, C262
    ("RPWR_USB_HOST_B", "/IO/USB_HOST_VBUS", pcbnew.B_Cu, 125, 65.5, 56.8, 74.6, 65.6),
    # SW_3V0_SNVS (0.5 A): F.Cu/B.Cu short bridge U12.9 (64.0, 139.0) -> L3.1 (68.75, 142.7)
    ("RPWR_SW_3V0_B", "/PWR 3V3, 1V375/SW_3V0_SNVS", pcbnew.B_Cu, 95, 63.2, 138.2, 69.6, 143.6),
]

# Explicit stitching-via regions: (net_name, dia_mm, step_mm, x0, y0, x1, y1, max_vias)
STITCH_REGIONS = [
    # BUCK5_SW: link B3D_BUCK5_SW_F._0 <-> B3D_BUCK5_SW_B._0
    ("/IO/BUCK5_SW", 0.60, 1.0, 92.4, 61.8, 97.6, 65.8, 8),
    ("/IO/BUCK5_SW", 0.45, 0.8, 92.4, 61.8, 97.6, 65.8, 8),
    # PHASE1_3V3: link B8B_SW_U11 (F.Cu) <-> RPWR_PHASE1_3V3_B (B.Cu) near U11.8 & L1.2/D6.1
    ("/PWR 3V3, 1V375/PHASE1_3V3", 0.60, 1.0, 61.3, 118.0, 66.8, 125.8, 12),
    ("/PWR 3V3, 1V375/PHASE1_3V3", 0.45, 0.8, 61.3, 118.0, 66.8, 125.8, 12),
    # +1V5_DDR: heavy stitching around L5.2 (133.5, 128.5) and bridge into PWR_1V5_DDR_L4 & B3D_DDR_B_S
    ("+1V5_DDR", 0.60, 1.0, 126.5, 125.0, 135.5, 131.0, 12),
    ("+1V5_DDR", 0.60, 1.2, 117.5, 125.0, 126.5, 127.6, 8),
    # +VIN: stitch B3D_VIN_BR_In3 <-> B3D_VIN_V_B, B3D_VIN_SW_F <-> B3D_VIN_W_B, RPWR_VIN_U13_F <-> B8B_VIN_U13
    ("+VIN", 0.60, 1.5, 118.0, 134.8, 130.8, 140.2, 10),
    ("+VIN", 0.60, 1.5, 51.5, 103.5, 75.5, 113.8, 10),
    ("+VIN", 0.60, 1.0, 126.4, 113.0, 129.3, 116.2, 8),
    ("+VIN", 0.45, 0.8, 126.4, 113.0, 131.2, 116.2, 8),
    ("+VIN", 0.60, 1.2, 61.0, 135.0, 64.5, 140.5, 6),
    # +1V375: stitch L2.2/C216/C232 <-> PWR_1V375_In3 <-> RPWR_1V375_U1_In3 <-> RPWR_1V375_U1_F
    ("+1V375", 0.60, 1.2, 79.0, 115.5, 91.0, 121.5, 10),
    ("+1V375", 0.45, 0.9, 98.7, 95.8, 99.8, 106.0, 10),
    ("+1V375", 0.45, 1.2, 96.0, 94.5, 106.5, 103.5, 10),
    # +1V375_VDDSOC_IN: stitch B3D_VDDSOC_F <-> core-1V375_VDDSOC_IN-0 / RPWR_VDDSOC_BR_In3
    ("/CPU-POWER/+1V375_VDDSOC_IN", 0.60, 1.2, 88.0, 93.0, 97.2, 106.8, 12),
    ("/CPU-POWER/+1V375_VDDSOC_IN", 0.45, 1.0, 88.0, 93.0, 97.2, 106.8, 12),
    # +2V5: stitch B3C_2V5_* / PWR_2V5_In3_* / PWR_2V5_B_bridge / RPWR_2V5_W_B
    ("+2V5", 0.60, 1.4, 117.2, 112.5, 123.5, 122.8, 10),
    ("+2V5", 0.60, 1.4, 117.0, 99.5, 130.0, 114.5, 10),
    ("+2V5", 0.60, 1.4, 83.8, 100.8, 86.4, 104.0, 6),
    ("+2V5", 0.60, 1.4, 87.0, 81.8, 90.5, 88.8, 8),
    ("+2V5", 0.60, 1.4, 75.5, 87.0, 89.0, 110.5, 10),
    # +5V_USB_VBUS: stitch B3D_5V_USB_VBUS_F._0 / B3D_USBV_U17_F / RPWR_5V_VBUS_B
    ("+5V_USB_VBUS", 0.60, 1.2, 73.2, 60.0, 103.0, 69.5, 16),
    ("+5V_USB_VBUS", 0.45, 1.0, 66.8, 59.8, 79.0, 65.0, 10),
    # USB_HOST_VBUS: stitch U17.1, J5, C261, C262 to RPWR_USB_HOST_B
    ("/IO/USB_HOST_VBUS", 0.60, 1.0, 66.0, 57.2, 74.2, 65.2, 10),
    ("/IO/USB_HOST_VBUS", 0.45, 0.8, 66.0, 57.2, 74.2, 65.2, 10),
    # +1V1_ETH: stitch B8A_1V1_F <-> B8A_1V1_B
    ("+1V1_ETH", 0.45, 1.0, 142.5, 82.2, 146.0, 89.2, 10),
    ("+1V1_ETH", 0.45, 1.0, 128.8, 72.6, 143.5, 84.0, 12),
    # SW_3V0_SNVS: stitch U12.9 & L3.1 to RPWR_SW_3V0_B
    ("/PWR 3V3, 1V375/SW_3V0_SNVS", 0.45, 0.8, 63.5, 138.5, 69.2, 143.2, 8),
]


def _zone_poly(z: pcbnew.ZONE) -> Polygon:
    o = z.Outline().Outline(0)
    return Polygon([(mm(o.CPoint(i).x), mm(o.CPoint(i).y)) for i in range(o.PointCount())])


def add_rect_zone(
    board: pcbnew.BOARD, name: str, netname: str, layer: int, prio: int, x0: float, y0: float, x1: float, y1: float
) -> bool:
    net = board.FindNet(netname)
    if not net:
        return False
    z = pcbnew.ZONE(board)
    z.SetLayer(layer)
    z.SetNet(net)
    z.SetZoneName(name)
    z.SetAssignedPriority(prio)
    z.SetMinThickness(MM(0.25))
    z.SetLocalClearance(MM(0.20))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    o = z.Outline()
    o.NewOutline()
    for x, y in [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]:
        o.Append(MM(x), MM(y))
    board.Add(z)
    return True


def add_bridge_zones(board: pcbnew.BOARD) -> int:
    # Remove any previous RPWR_ zones for idempotency
    for z in list(board.Zones()):
        if not z.GetIsRuleArea() and z.GetZoneName().startswith("RPWR_"):
            board.RemoveNative(z)
    added = 0
    for name, netname, layer, prio, x0, y0, x1, y1 in POWER_BRIDGE_ZONES:
        if add_rect_zone(board, name, netname, layer, prio, x0, y0, x1, y1):
            added += 1
    return added


def place_stitch_vias(board: pcbnew.BOARD, board_path: str) -> dict[str, int]:
    """Place candidate stitching vias in STITCH_REGIONS and reject any that fail KiCad DRC."""
    pads = [poly for _, _, _, poly in geom.smd_pads(board)]
    existing_vias = [
        (mm(t.GetX()), mm(t.GetY()), t.GetNetname())
        for t in board.GetTracks()
        if t.Type() == pcbnew.PCB_VIA_T
    ]

    added: list[tuple[str, pcbnew.PCB_VIA]] = []
    for netname, dia, step, x0, y0, x1, y1, max_v in STITCH_REGIONS:
        net = board.FindNet(netname)
        if not net:
            continue
        placed_here = 0
        # Scan grid inside region
        xs = np.arange(x0, x1 + 1e-6, step)
        ys = np.arange(y0, y1 + 1e-6, step)
        for y in ys:
            for x in xs:
                if placed_here >= max_v:
                    break
                # Keep clear of existing vias (any net) and SMD pads (0 VIP!)
                if any(math.hypot(x - ex, y - ey) < (dia + 0.35) for ex, ey, _ in existing_vias):
                    continue
                pt = Point(x, y)
                if any(poly.distance(pt) < (dia / 2.0 + 0.22) for poly in pads):
                    continue
                v = pcbnew.PCB_VIA(board)
                v.SetPosition(pcbnew.VECTOR2I(MM(float(x)), MM(float(y))))
                v.SetNet(net)
                v.SetViaType(pcbnew.VIATYPE_THROUGH)
                v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
                v.SetDrill(MM(common.VIA_DRILL))
                v.SetWidth(MM(dia))
                v.SetFrontTentingMode(pcbnew.TENTING_MODE_TENTED)
                v.SetBackTentingMode(pcbnew.TENTING_MODE_TENTED)
                board.Add(v)
                added.append((netname, v))
                existing_vias.append((float(x), float(y), netname))
                placed_here += 1
            if placed_here >= max_v:
                break

    if not added:
        return {"candidates": 0, "kept": 0, "rejected": 0}

    # Single refilled DRC pass to reject any via causing clearance/hole/edge errors
    with tempfile.TemporaryDirectory() as tmpd:
        src = os.path.dirname(os.path.abspath(board_path))
        for ext in ("kicad_pro", "kicad_dru"):
            p = os.path.join(src, "rex." + ext)
            if os.path.exists(p):
                shutil.copy(p, os.path.join(tmpd, "rex." + ext))
        tmp_pcb = os.path.join(tmpd, "rex.kicad_pcb")
        pcbnew.SaveBoard(tmp_pcb, board, True)
        rep = drc.run(tmp_pcb, refill=True)

    bad_uuids = set()
    for viol in rep["violations"]:
        if viol["severity"] == "error" or viol["type"] in viajobs.CHECK:
            for it in viol["items"]:
                bad_uuids.add(it["uuid"])

    kept = rejected = 0
    for _netname, v in added:
        if v.m_Uuid.AsString() in bad_uuids:
            board.RemoveNative(v)
            rejected += 1
        else:
            kept += 1
    return {"candidates": len(added), "kept": kept, "rejected": rejected}


def connect_plane_covered_pads(board: pcbnew.BOARD, board_path: str) -> dict:
    """Give every unconnected SMD pad on GND or a Power net whose centroid lies inside a copper zone
    of its net on ANOTHER layer (In3, B.Cu, F.Cu) a DRC-clean dogbone via (using viajobs.solve)."""
    # Collect zone outlines per net (all layers)
    zones_by_net: dict[str, list[tuple[int, Polygon]]] = collections.defaultdict(list)
    for z in board.Zones():
        if z.GetIsRuleArea() or not z.GetNetname():
            continue
        poly = _zone_poly(z)
        for lid in z.GetLayerSet().CuStack():
            zones_by_net[z.GetNetname()].append((lid, poly))

    # Find currently unconnected pads via refilled DRC
    with tempfile.TemporaryDirectory() as tmpd:
        src = os.path.dirname(os.path.abspath(board_path))
        for ext in ("kicad_pro", "kicad_dru"):
            p = os.path.join(src, "rex." + ext)
            if os.path.exists(p):
                shutil.copy(p, os.path.join(tmpd, "rex." + ext))
        tmp_pcb = os.path.join(tmpd, "rex.kicad_pcb")
        pcbnew.SaveBoard(tmp_pcb, board, True)
        rep = drc.run(tmp_pcb, refill=True)

    # Extract unconnected pad positions (rounded to 0.05 mm) per net
    unconn_pts: dict[str, list[tuple[float, float]]] = collections.defaultdict(list)
    for u in rep.get("unconnected_items", []):
        for it in u.get("items", []):
            ds = it.get("description", "")
            if "[" in ds and "]" in ds:
                nn = ds.split("[")[-1].split("]")[0]
                pos = it.get("pos", {})
                if pos:
                    unconn_pts[nn].append((float(pos["x"]), float(pos["y"])))

    bga_boxes = []
    for ref in ("U1", "U2", "U3"):
        fp = board.FindFootprintByReference(ref)
        if fp:
            bga_boxes.append(fp.GetCourtyard(pcbnew.B_Cu).BBox())

    jobs = []
    seen_pads = set()
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        for p in fp.Pads():
            if p.GetAttribute() != pcbnew.PAD_ATTRIB_SMD:
                continue
            nn = p.GetNetname()
            if not (nn == "GND" or power_table.is_power(nn)):
                continue
            px, py = mm(p.GetX()), mm(p.GetY())
            # Only target pads that are currently unconnected!
            if not any(math.hypot(px - ux, py - uy) < 0.8 for ux, uy in unconn_pts.get(nn, ())):
                continue
            pkey = (ref, p.GetNumber())
            if pkey in seen_pads:
                continue
            pl = viajobs.padlayer(p)
            c = geom.pad_poly(p, pl).centroid
            # Must be covered by GND plane or a zone of its net on another layer
            covered = (nn == "GND") or any(
                lid != pl and poly.contains(c) for lid, poly in zones_by_net.get(nn, ())
            )
            if not covered:
                continue
            seen_pads.add(pkey)
            in_bga = any(bb.Contains(pcbnew.VECTOR2I(p.GetX(), p.GetY())) for bb in bga_boxes)
            dia = 0.40 if in_bga else 0.45
            w = 0.20 if in_bga else (0.25 if nn != "GND" else 0.20)
            j = viajobs.make_job(board, fp, p, nn, w, dia)
            j["ref"] = ref
            jobs.append(j)

    if not jobs:
        return {"jobs": 0, "placed": 0, "failed": 0}
    failed = viajobs.solve(board, jobs, board_path, rounds=10)
    return {
        "jobs": len(jobs),
        "placed": len(jobs) - len(failed),
        "failed": len(failed),
        "failed_sample": [f"{j['ref']}.{j['pad'].GetNumber()}:{j['net']}" for j in failed[:12]],
    }


def route_narrow_power_nets(board: pcbnew.BOARD, board_path: str) -> dict:
    """Route remaining unconnected narrow power nets (IPC-2221 outer width <= 0.40 mm:
    +3V0_ALWAYS, +2V5_ETH_IO, +DDR_VREF, IMX6_SUPPLY_GROUPS, SW_3V0_SNVS, etc.) on F.Cu/In2.Cu/In3.Cu/B.Cu
    at width = max(0.32 mm, rule_width) outside courtyards, with 0.20 mm clearance and DRC verification."""
    # Identify target narrow power nets
    rule_w = {}
    for row in power_table.table():
        if row["name"] == "GND":
            continue
        rule_w[row["name"]] = float(row["w_outer"])

    # Run refilled DRC to find exact remaining unconnected pad pairs on narrow power nets
    with tempfile.TemporaryDirectory() as tmpd:
        src = os.path.dirname(os.path.abspath(board_path))
        for ext in ("kicad_pro", "kicad_dru"):
            p = os.path.join(src, "rex." + ext)
            if os.path.exists(p):
                shutil.copy(p, os.path.join(tmpd, "rex." + ext))
        tmp_pcb = os.path.join(tmpd, "rex.kicad_pcb")
        pcbnew.SaveBoard(tmp_pcb, board, True)
        rep = drc.run(tmp_pcb, refill=True)

    pairs_by_net: dict[str, list[tuple[tuple[float, float], tuple[float, float]]]] = collections.defaultdict(list)
    for u in rep.get("unconnected_items", []):
        its = u.get("items", [])
        if len(its) < 2:
            continue
        ds0 = its[0].get("description", "")
        if "[" not in ds0 or "]" not in ds0:
            continue
        nn = ds0.split("[")[-1].split("]")[0]
        rname = power_table.rail_of(nn)
        if not rname or rname == "GND":
            continue
        rw = rule_w.get(rname, 0.30)
        if rw > 0.45:
            continue  # Wide rails handled by copper zones + stitching vias
        p0, p1 = its[0].get("pos", {}), its[1].get("pos", {})
        if p0 and p1:
            pairs_by_net[nn].append(((float(p0["x"]), float(p0["y"])), (float(p1["x"]), float(p1["y"]))))

    if not pairs_by_net:
        return {"narrow_nets": 0, "routed_legs": 0, "failed_legs": 0}

    # Build coarse 0.20 mm obstacle grid across the whole board [49, 151] x [49, 151]
    step = 0.20
    gx0, gy0 = 49.0, 49.0
    gnx, gny = 511, 511
    layers = [pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.In3_Cu, pcbnew.B_Cu]
    lmap = {lid: i for i, lid in enumerate(layers)}

    def stamp_seg(grid, x1, y1, x2, y2, r, val=1):
        ix0 = max(0, int(math.floor((min(x1, x2) - r - gx0) / step)))
        ix1 = min(gnx - 1, int(math.ceil((max(x1, x2) + r - gx0) / step)))
        iy0 = max(0, int(math.floor((min(y1, y2) - r - gy0) / step)))
        iy1 = min(gny - 1, int(math.ceil((max(y1, y2) + r - gy0) / step)))
        if ix0 > ix1 or iy0 > iy1:
            return
        xs = gx0 + np.arange(ix0, ix1 + 1) * step
        ys = gy0 + np.arange(iy0, iy1 + 1) * step
        vx, vy = x2 - x1, y2 - y1
        l2 = vx * vx + vy * vy
        px, py = xs[None, :] - x1, ys[:, None] - y1
        if l2 < 1e-12:
            d2 = px * px + py * py
        else:
            t = np.clip((px * vx + py * vy) / l2, 0.0, 1.0)
            d2 = (px - t * vx) ** 2 + (py - t * vy) ** 2
        m = d2 <= r * r
        if val >= 0:
            grid[iy0:iy1 + 1, ix0:ix1 + 1] += m.astype(grid.dtype) * val
        else:
            grid[iy0:iy1 + 1, ix0:ix1 + 1] = np.maximum(
                0, grid[iy0:iy1 + 1, ix0:ix1 + 1].astype(np.int32) + m.astype(np.int32) * val
            ).astype(grid.dtype)

    trk_obs = np.zeros((4, gny, gnx), dtype=np.uint16)
    via_obs = np.zeros((gny, gnx), dtype=np.uint16)

    # Track half-width 0.16 mm (w=0.32 mm) + Power clearance 0.22 mm = 0.38 mm
    hw_pwr = 0.16
    clr_pwr = 0.23
    via_r_pad = 0.225  # 0.45/0.30 via

    for fp in board.GetFootprints():
        for p in fp.Pads():
            px, py = mm(p.GetX()), mm(p.GetY())
            bb = p.GetBoundingBox()
            pr = max(mm(bb.GetWidth()), mm(bb.GetHeight())) / 2.0
            has_drill = min(p.GetDrillSize().x, p.GetDrillSize().y) > 0
            hits = [0, 1, 2, 3] if has_drill else [lmap[l] for l in layers if p.IsOnLayer(l)]
            for li in hits:
                stamp_seg(trk_obs[li], px, py, px, py, pr + hw_pwr + clr_pwr, 1)
            stamp_seg(via_obs, px, py, px, py, pr + via_r_pad + clr_pwr, 1)

    for t in board.GetTracks():
        if t.Type() == pcbnew.PCB_VIA_T:
            vx, vy = mm(t.GetX()), mm(t.GetY())
            vr = mm(t.GetWidth(pcbnew.F_Cu)) / 2.0
            for li in range(4):
                stamp_seg(trk_obs[li], vx, vy, vx, vy, vr + hw_pwr + clr_pwr, 1)
            stamp_seg(via_obs, vx, vy, vx, vy, vr + via_r_pad + clr_pwr, 1)
        else:
            lid = t.GetLayer()
            if lid not in lmap:
                continue
            li = lmap[lid]
            x1, y1, x2, y2 = mm(t.GetStart().x), mm(t.GetStart().y), mm(t.GetEnd().x), mm(t.GetEnd().y)
            tw = mm(t.GetWidth()) / 2.0
            stamp_seg(trk_obs[li], x1, y1, x2, y2, tw + hw_pwr + clr_pwr, 1)
            stamp_seg(via_obs, x1, y1, x2, y2, tw + via_r_pad + clr_pwr, 1)

    # Also treat different-net In3.Cu zones as obstacles on In3.Cu? No, KiCad zones auto-pour around tracks!
    # Keep routing to F.Cu, In2.Cu, B.Cu primarily so we don't slice In3 power planes unnecessarily!
    routed_legs = 0
    failed_legs = 0
    added_items: list[tuple[str, list]] = []

    dirs = [(1, 0, step), (-1, 0, step), (0, 1, step), (0, -1, step),
            (1, 1, step * 1.4142), (1, -1, step * 1.4142), (-1, 1, step * 1.4142), (-1, -1, step * 1.4142)]

    for nn, pair_list in sorted(pairs_by_net.items()):
        net = board.FindNet(nn)
        if not net:
            continue
        rname = power_table.rail_of(nn)
        w_trk = max(0.32, rule_w.get(rname, 0.30) + 0.02)
        for (ax, ay), (bx, by) in pair_list:
            sx, sy = int(round((ax - gx0) / step)), int(round((ay - gy0) / step))
            dx_g, dy_g = int(round((bx - gx0) / step)), int(round((by - gy0) / step))
            if not (2 <= sx < gnx - 2 and 2 <= sy < gny - 2 and 2 <= dx_g < gnx - 2 and 2 <= dy_g < gny - 2):
                failed_legs += 1
                continue
            # Determine start/end layer from nearby pads of this net
            sl, dl = 0, 0
            for fp in board.GetFootprints():
                for p in fp.Pads():
                    if p.GetNetname() == nn:
                        px, py = mm(p.GetX()), mm(p.GetY())
                        if math.hypot(px - ax, py - ay) < 0.3:
                            sl = 3 if fp.IsFlipped() else 0
                        if math.hypot(px - bx, py - by) < 0.3:
                            dl = 3 if fp.IsFlipped() else 0

            # Allow stepping out of own pad disk (radius 0.8 mm around start/end)
            g_best = {(sl, sx, sy): 0.0}
            parent = {(sl, sx, sy): None}
            heap = [(math.hypot(dx_g - sx, dy_g - sy) * step * 1.2, 0.0, sl, sx, sy)]
            found = None
            exp = 0
            while heap and exp < 45_000:
                _f, g, li, ix, iy = heapq.heappop(heap)
                if g > g_best.get((li, ix, iy), 1e18) + 1e-9:
                    continue
                if li == dl and abs(ix - dx_g) <= 1 and abs(iy - dy_g) <= 1:
                    found = (li, ix, iy)
                    break
                exp += 1
                near_end = ((ix - sx) ** 2 + (iy - sy) ** 2 <= 16) or ((ix - dx_g) ** 2 + (iy - dy_g) ** 2 <= 16)
                for ox, oy, dl_s in dirs:
                    nx, ny = ix + ox, iy + oy
                    if nx < 3 or nx >= gnx - 3 or ny < 3 or ny >= gny - 3:
                        continue
                    n_near = ((nx - sx) ** 2 + (ny - sy) ** 2 <= 16) or ((nx - dx_g) ** 2 + (ny - dy_g) ** 2 <= 16)
                    if not n_near and trk_obs[li, ny, nx]:
                        continue
                    # Prefer In2.Cu (1) and F.Cu (0) and B.Cu (3); avoid slicing In3 (2)
                    lb = 1.0 if li in (0, 1, 3) else 2.2
                    ng = g + dl_s * lb
                    st = (li, nx, ny)
                    if ng < g_best.get(st, 1e18):
                        g_best[st] = ng
                        parent[st] = (li, ix, iy)
                        h = math.hypot(dx_g - nx, dy_g - ny) * step * 1.2
                        heapq.heappush(heap, (ng + h, ng, li, nx, ny))
                if not near_end and not via_obs[iy, ix]:
                    for nli in (0, 1, 3):
                        if nli == li or trk_obs[nli, iy, ix]:
                            continue
                        ng = g + 1.5
                        st = (nli, ix, iy)
                        if ng < g_best.get(st, 1e18):
                            g_best[st] = ng
                            parent[st] = (li, ix, iy)
                            h = math.hypot(dx_g - ix, dy_g - iy) * step * 1.2
                            heapq.heappush(heap, (ng + h, ng, nli, ix, iy))

            if found is None:
                failed_legs += 1
                continue

            # Reconstruct and add tracks/vias
            path = []
            cur = found
            while cur is not None:
                path.append(cur)
                cur = parent[cur]
            path.reverse()
            # Simplify collinear segments & connect exact start/end coords
            objs = []
            i = 0
            while i < len(path) - 1:
                l0, x0, y0 = path[i]
                l1, x1, y1 = path[i + 1]
                if l0 != l1:
                    vx, vy = gx0 + x0 * step, gy0 + y0 * step
                    v = pcbnew.PCB_VIA(board)
                    v.SetPosition(pcbnew.VECTOR2I(MM(vx), MM(vy)))
                    v.SetNet(net)
                    v.SetViaType(pcbnew.VIATYPE_THROUGH)
                    v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
                    v.SetDrill(MM(common.VIA_DRILL))
                    v.SetWidth(MM(0.45))
                    v.SetFrontTentingMode(pcbnew.TENTING_MODE_TENTED)
                    v.SetBackTentingMode(pcbnew.TENTING_MODE_TENTED)
                    board.Add(v)
                    objs.append(v)
                    i += 1
                    continue
                ddx, ddy = x1 - x0, y1 - y0
                j = i + 1
                while j < len(path) - 1:
                    la, xa, ya = path[j]
                    lb, xb, yb = path[j + 1]
                    if la != l0 or lb != l0 or (xb - xa, yb - ya) != (ddx, ddy):
                        break
                    j += 1
                px1 = ax if i == 0 else gx0 + x0 * step
                py1 = ay if i == 0 else gy0 + y0 * step
                px2 = bx if j == len(path) - 1 else gx0 + path[j][1] * step
                py2 = by if j == len(path) - 1 else gy0 + path[j][2] * step
                tr = pcbnew.PCB_TRACK(board)
                tr.SetLayer(layers[l0])
                tr.SetStart(pcbnew.VECTOR2I(MM(px1), MM(py1)))
                tr.SetEnd(pcbnew.VECTOR2I(MM(px2), MM(py2)))
                tr.SetWidth(MM(w_trk))
                tr.SetNet(net)
                board.Add(tr)
                objs.append(tr)
                i = j
            added_items.append((nn, objs))
            routed_legs += 1

    # DRC-in-the-loop rollback of any single leg that introduced an error!
    rolled_back = 0
    if added_items:
        with tempfile.TemporaryDirectory() as tmpd:
            src = os.path.dirname(os.path.abspath(board_path))
            for ext in ("kicad_pro", "kicad_dru"):
                p = os.path.join(src, "rex." + ext)
                if os.path.exists(p):
                    shutil.copy(p, os.path.join(tmpd, "rex." + ext))
            tmp_pcb = os.path.join(tmpd, "rex.kicad_pcb")
            pcbnew.SaveBoard(tmp_pcb, board, True)
            rep2 = drc.run(tmp_pcb, refill=True)
        bad_uuids = set()
        for viol in rep2["violations"]:
            if viol["severity"] == "error":
                for it in viol["items"]:
                    bad_uuids.add(it["uuid"])
        for _nn, objs in added_items:
            if any(o.m_Uuid.AsString() in bad_uuids for o in objs):
                for o in objs:
                    board.RemoveNative(o)
                rolled_back += 1
                routed_legs -= 1

    return {
        "narrow_nets": len(pairs_by_net),
        "routed_legs": routed_legs,
        "rolled_back": rolled_back,
        "failed_legs": failed_legs,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Guided power-rail & GND router for imx6/minimal")
    ap.add_argument("board", help="Path to rex.kicad_pcb")
    ap.add_argument("--out", help="Output PCB path (default: overwrite input)")
    args = ap.parse_args()

    out_path = args.out or args.board
    board = pcbnew.LoadBoard(args.board)
    z_added = add_bridge_zones(board)
    stitch = place_stitch_vias(board, args.board)
    # Save intermediate so plane_covered_pads sees the new zones + stitch vias
    pcbnew.SaveBoard(out_path, board, True)
    board = pcbnew.LoadBoard(out_path)
    pv = connect_plane_covered_pads(board, out_path)
    pcbnew.SaveBoard(out_path, board, True)
    board = pcbnew.LoadBoard(out_path)
    nr = route_narrow_power_nets(board, out_path)
    pcbnew.SaveBoard(out_path, board, True)

    summary = {"bridge_zones_added": z_added, "stitch_vias": stitch, "plane_vias": pv, "narrow_routes": nr}
    print(json.dumps(summary, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
