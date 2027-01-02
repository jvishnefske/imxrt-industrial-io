"""Guided multi-layer DDR3 fly-by + length-matching router for imx6/minimal/rex.kicad_pcb.

Usage:
    minimal/tools/kpy_geo.sh minimal/tools/route_ddr3.py minimal/rex.kicad_pcb [--out out.kicad_pcb]

Topology (per DDR_ROUTING_GUIDE.md and IMX6DQ6SDLHDG Table 3-3):
  - Byte lanes 0, 1 (D0..15, DQM0..1, DQS0..1_P/N): point-to-point U1 <-> U2 on B.Cu / F.Cu.
  - Byte lanes 2, 3 (D16..31, DQM2..3, DQS2..3_P/N): point-to-point U1 <-> U3 on B.Cu / F.Cu.
  - Clock (CLK1_P/N): fly-by U1 -> U2 -> U3 (+ R3 termination stub at U2) on B.Cu / F.Cu only.
  - Addr/Cmd/Ctrl/Reset: fly-by U1 -> U2 -> U3 (+ R6/R7 stubs at U2) on B.Cu / F.Cu / In2.Cu.
  - Never routes on In1.Cu / In4.Cu (unbroken GND planes) or In3.Cu (power plane).
  - Plain through vias only (0.40/0.30 mm), explicitly tented front+back, zero via-in-pad.
  - Tracks: 0.076 mm strictly inside U1/U2/U3 courtyards, 0.10 mm outside.
  - Stage 1: Exact 2-track/channel B.Cu escapes for U1 outer rows (AC/AD/AE) + bipartite dogbone
    vias for inner U1 (W..AB), U2, and U3 balls.
  - Stage 2: PathFinder negotiated-congestion multi-layer A* routing until 0 overused cells.
  - Stage 3: Detour + trombone/meander length matching per Table 3-3 strict spread rules.
"""
from __future__ import annotations

import argparse
import collections
import heapq
import math
import random
import re
import sys
import time
from pathlib import Path

import numpy as np
import pcbnew
from shapely.geometry import LineString, Point, box

try:
    from numba import njit
    HAS_NUMBA = True
except ImportError:
    HAS_NUMBA = False
    def njit(*_args, **_kwargs):  # type: ignore[misc]
        def _dec(fn):
            return fn
        return _dec

# --------------------------------------------------------------------------- constants
MM_SCALE = 1_000_000
STEP = 0.10  # 0.10 mm grid (exact match to all 0.8 mm BGA balls & 0.4 mm pockets)
X0, X1 = 80.0, 136.0
Y0, Y1 = 85.0, 138.0
NX = int(round((X1 - X0) / STEP)) + 1
NY = int(round((Y1 - Y0) / STEP)) + 1

LAYERS = [pcbnew.B_Cu, pcbnew.F_Cu, pcbnew.In2_Cu]
LAYER_NAMES = {pcbnew.B_Cu: "B.Cu", pcbnew.F_Cu: "F.Cu", pcbnew.In2_Cu: "In2.Cu"}
L_B, L_F, L_I2 = 0, 1, 2

W_BGA = 0.076   # inside U1/U2/U3 courtyards (JLC 3-mil BGA fanout rule)
W_OUT = 0.100   # outside BGA courtyards (>= 0.09 mm JLC rule, matches DRAM_* netclass)
VIA_DIA = 0.40
VIA_DRILL = 0.30

MIL = 0.0254
CLK_MAX_MM = 56.5  # <= 57.15 mm (2.25 in)

LANE0 = [f"DRAM_D{i}" for i in range(8)] + ["DRAM_DQM0", "DRAM_DQS0_P", "DRAM_DQS0_N"]
LANE1 = [f"DRAM_D{i}" for i in range(8, 16)] + ["DRAM_DQM1", "DRAM_DQS1_P", "DRAM_DQS1_N"]
LANE2 = [f"DRAM_D{i}" for i in range(16, 24)] + ["DRAM_DQM2", "DRAM_DQS2_P", "DRAM_DQS2_N"]
LANE3 = [f"DRAM_D{i}" for i in range(24, 32)] + ["DRAM_DQM3", "DRAM_DQS3_P", "DRAM_DQS3_N"]
CLK_NETS = ["DRAM_CLK1_P", "DRAM_CLK1_N"]
ADDR_CMD = (
    [f"DRAM_A{i}" for i in range(16)]
    + ["DRAM_SDBA0", "DRAM_SDBA1", "DRAM_SDBA2", "DRAM_RAS_B", "DRAM_CAS_B", "DRAM_WE_B"]
)
CTRL_NETS = ["DRAM_CS0_B", "DRAM_SDCKE0", "DRAM_SDODT0"]
RESET_NETS = ["DRAM_RESET_B"]

ALL_SHORT_NETS = set(LANE0 + LANE1 + LANE2 + LANE3 + CLK_NETS + ADDR_CMD + CTRL_NETS + RESET_NETS)
FLYBY_NETS = set(CLK_NETS + ADDR_CMD + CTRL_NETS + RESET_NETS)
OUTER_ONLY_NETS = set(
    CLK_NETS
    + [
        "DRAM_DQS0_P", "DRAM_DQS0_N", "DRAM_DQS1_P", "DRAM_DQS1_N",
        "DRAM_DQS2_P", "DRAM_DQS2_N", "DRAM_DQS3_P", "DRAM_DQS3_N",
    ]
)

PAIRS = [
    ("DRAM_CLK1_P", "DRAM_CLK1_N"),
    ("DRAM_DQS0_P", "DRAM_DQS0_N"),
    ("DRAM_DQS1_P", "DRAM_DQS1_N"),
    ("DRAM_DQS2_P", "DRAM_DQS2_N"),
    ("DRAM_DQS3_P", "DRAM_DQS3_N"),
]

DIRS = [
    (1, 0, STEP), (-1, 0, STEP), (0, 1, STEP), (0, -1, STEP),
    (1, 1, STEP * math.sqrt(2)), (1, -1, STEP * math.sqrt(2)),
    (-1, 1, STEP * math.sqrt(2)), (-1, -1, STEP * math.sqrt(2)),
]

DIRS_DX = np.array([1, -1, 0, 0, 1, 1, -1, -1], dtype=np.int32)
DIRS_DY = np.array([0, 0, 1, -1, 1, -1, 1, -1], dtype=np.int32)
DIRS_LEN = np.array(
    [STEP, STEP, STEP, STEP, STEP * math.sqrt(2), STEP * math.sqrt(2), STEP * math.sqrt(2), STEP * math.sqrt(2)],
    dtype=np.float32,
)


@njit(cache=True)
def _astar_numba(
    src_arr, dst_arr,
    fixed_trk, fixed_via, dyn_trk, dyn_via, hist, hvia,
    allowed_mask, layer_bias,
    guide_mask, has_guide,
    allow_soft, soft_penalty, via_cost, heuristic_w, max_expansions,
    g_best, seen, parent, pdir_arr, gen_id,
    heap_f, heap_n,
    nx_sz, ny_sz, step_mm,
):
    """Zero-allocation C-speed multi-layer 8-connected A* with binary min-heap."""
    stride_l = ny_sz * nx_sz
    n_dst = dst_arr.shape[0]
    tx = 0.0
    ty = 0.0
    for i in range(n_dst):
        tx += dst_arr[i, 1]
        ty += dst_arr[i, 2]
    tx /= n_dst
    ty /= n_dst

    # Mark destination cells in a small check (usually <= 4 pts)
    hw = step_mm * heuristic_w
    diag_delta = (1.41421356 - 1.0) * hw

    hsize = 0
    max_heap = heap_f.shape[0] - 2

    for i in range(src_arr.shape[0]):
        li = src_arr[i, 0]
        ix = src_arr[i, 1]
        iy = src_arr[i, 2]
        if allowed_mask[li] == 0:
            continue
        node = li * stride_l + iy * nx_sz + ix
        seen[node] = gen_id
        g_best[node] = 0.0
        parent[node] = -1
        pdir_arr[node] = -1
        adx = abs(ix - tx)
        ady = abs(iy - ty)
        h0 = (adx + ady) * hw + (adx if adx < ady else ady) * (diag_delta - hw)
        # heap push
        hsize += 1
        pos = hsize
        while pos > 1:
            par = pos >> 1
            if heap_f[par] <= h0:
                break
            heap_f[pos] = heap_f[par]
            heap_n[pos] = heap_n[par]
            pos = par
        heap_f[pos] = h0
        heap_n[pos] = node

    dxs = (1, -1, 0, 0, 1, 1, -1, -1)
    dys = (0, 0, 1, -1, 1, -1, 1, -1)
    dlens = (
        step_mm, step_mm, step_mm, step_mm,
        step_mm * 1.41421356, step_mm * 1.41421356,
        step_mm * 1.41421356, step_mm * 1.41421356,
    )

    expansions = 0
    found_node = -1

    while hsize > 0 and expansions < max_expansions:
        # heap pop
        node = heap_n[1]
        top_f = heap_f[1]
        last_f = heap_f[hsize]
        last_n = heap_n[hsize]
        hsize -= 1
        if hsize > 0:
            pos = 1
            while True:
                lc = pos << 1
                if lc > hsize:
                    break
                rc = lc + 1
                best_c = rc if (rc <= hsize and heap_f[rc] < heap_f[lc]) else lc
                if last_f <= heap_f[best_c]:
                    break
                heap_f[pos] = heap_f[best_c]
                heap_n[pos] = heap_n[best_c]
                pos = best_c
            heap_f[pos] = last_f
            heap_n[pos] = last_n

        g = g_best[node]
        # Skip stale heap entries
        li = node // stride_l
        rem = node - li * stride_l
        iy = rem // nx_sz
        ix = rem - iy * nx_sz
        adx0 = abs(ix - tx)
        ady0 = abs(iy - ty)
        h_cur = (adx0 + ady0) * hw + (adx0 if adx0 < ady0 else ady0) * (diag_delta - hw)
        if top_f > g + h_cur + 1e-4:
            continue

        # Check goal
        hit_goal = False
        for k in range(n_dst):
            if dst_arr[k, 0] == li and dst_arr[k, 1] == ix and dst_arr[k, 2] == iy:
                hit_goal = True
                break
        if hit_goal:
            found_node = node
            break

        expansions += 1
        pdir = pdir_arr[node]
        lb = layer_bias[li]
        base_l = li * stride_l

        # 8 planar neighbors
        for d_idx in range(8):
            dx = dxs[d_idx]
            dy = dys[d_idx]
            nx = ix + dx
            ny = iy + dy
            if nx < 1 or nx >= nx_sz - 1 or ny < 1 or ny >= ny_sz - 1:
                continue
            is_dst = False
            for k in range(n_dst):
                if dst_arr[k, 0] == li and dst_arr[k, 1] == nx and dst_arr[k, 2] == ny:
                    is_dst = True
                    break
            if not is_dst:
                if fixed_trk[li, ny, nx] != 0:
                    continue
                if dx != 0 and dy != 0:
                    if fixed_trk[li, iy, nx] != 0 and fixed_trk[li, ny, ix] != 0:
                        continue
            dyn_hit = 0 if is_dst else int(dyn_trk[li, ny, nx])
            if dyn_hit != 0 and not allow_soft:
                continue
            if dx != 0 and dy != 0 and not is_dst and not allow_soft:
                if dyn_trk[li, iy, nx] != 0 and dyn_trk[li, ny, ix] != 0:
                    continue

            step_cost = dlens[d_idx] * lb
            if pdir != -1 and pdir != d_idx:
                step_cost += 0.04
            h_c = hist[li, ny, nx]
            if dyn_hit != 0:
                step_cost += (soft_penalty + h_c) * dyn_hit
            elif h_c > 0.0:
                step_cost += 0.35 * h_c
            if has_guide and guide_mask[li, ny, nx] != 0:
                step_cost *= 0.85

            ng = g + step_cost
            nnode = base_l + ny * nx_sz + nx
            if seen[nnode] != gen_id or ng < g_best[nnode]:
                seen[nnode] = gen_id
                g_best[nnode] = ng
                parent[nnode] = node
                pdir_arr[nnode] = d_idx
                adx = abs(nx - tx)
                ady = abs(ny - ty)
                hn = (adx + ady) * hw + (adx if adx < ady else ady) * (diag_delta - hw)
                nf = ng + hn
                if hsize < max_heap:
                    hsize += 1
                    pos = hsize
                    while pos > 1:
                        par = pos >> 1
                        if heap_f[par] <= nf:
                            break
                        heap_f[pos] = heap_f[par]
                        heap_n[pos] = heap_n[par]
                        pos = par
                    heap_f[pos] = nf
                    heap_n[pos] = nnode

        # Via transitions
        if fixed_via[iy, ix] == 0:
            dv = int(dyn_via[iy, ix])
            if dv == 0 or allow_soft:
                hv_pen = hvia[iy, ix]
                vc = via_cost + ((soft_penalty * 2.0 + hv_pen) * dv if dv != 0 else 0.3 * hv_pen)
                for nli in range(3):
                    if nli == li or allowed_mask[nli] == 0:
                        continue
                    if fixed_trk[nli, iy, ix] != 0:
                        continue
                    dt_n = int(dyn_trk[nli, iy, ix])
                    if dt_n != 0 and not allow_soft:
                        continue
                    ng = g + vc + ((soft_penalty + hist[nli, iy, ix]) * dt_n if dt_n != 0 else 0.0)
                    nnode = nli * stride_l + iy * nx_sz + ix
                    if seen[nnode] != gen_id or ng < g_best[nnode]:
                        seen[nnode] = gen_id
                        g_best[nnode] = ng
                        parent[nnode] = node
                        pdir_arr[nnode] = -1
                        nf = ng + h_cur
                        if hsize < max_heap:
                            hsize += 1
                            pos = hsize
                            while pos > 1:
                                par = pos >> 1
                                if heap_f[par] <= nf:
                                    break
                                heap_f[pos] = heap_f[par]
                                heap_n[pos] = heap_n[par]
                                pos = par
                            heap_f[pos] = nf
                            heap_n[pos] = nnode

    return found_node


def to_mm(val: int) -> float:
    return val / MM_SCALE


def from_mm(val: float) -> int:
    return int(round(val * MM_SCALE))


def xy_to_grid(x: float, y: float) -> tuple[int, int]:
    return int(round((x - X0) / STEP)), int(round((y - Y0) / STEP))


def grid_to_xy(ix: int, iy: int) -> tuple[float, float]:
    return round(X0 + ix * STEP, 4), round(Y0 + iy * STEP, 4)


def is_power_net(netname: str) -> bool:
    econ = Path(__file__).resolve().parent / "economy"
    if str(econ) not in sys.path:
        sys.path.insert(0, str(econ))
    import power_table
    return power_table.is_power(netname)


def stackup_z(board_path: str, board: pcbnew.BOARD) -> dict[int, float]:
    """Copper mid-plane depth (mm) per pcbnew layer id, matching test_ddr_length.py."""
    text = Path(board_path).read_text(encoding="utf-8")
    m = re.search(r"\(stackup\b", text)
    if not m:
        return {pcbnew.F_Cu: 0.0, pcbnew.In2_Cu: 0.535, pcbnew.B_Cu: 1.5625}
    depth, i, start = 0, m.end(), m.end()
    while depth >= 0 and i < len(text):
        depth += {"(": 1, ")": -1}.get(text[i], 0)
        i += 1
    block = text[start:i]
    std_to_id = {board.GetStandardLayerName(l): l for l in board.GetEnabledLayers().CuStack()}
    parts = re.split(r'\(layer "([^"]+)"', block)[1:]
    z, out, started = 0.0, {}, False
    for name, body in zip(parts[0::2], parts[1::2]):
        th = sum(float(t) for t in re.findall(r"\(thickness ([0-9.eE+-]+)", body))
        if name == "F.Cu":
            started = True
        if not started:
            continue
        if name in std_to_id:
            out[std_to_id[name]] = z + th / 2.0
        z += th
        if name == "B.Cu":
            break
    return out


# --------------------------------------------------------------------------- raster helpers
def stamp_disk(grid: np.ndarray, cx: float, cy: float, r: float, val: int = 1) -> None:
    ix0 = max(0, int(math.floor((cx - r - X0) / STEP)))
    ix1 = min(NX - 1, int(math.ceil((cx + r - X0) / STEP)))
    iy0 = max(0, int(math.floor((cy - r - Y0) / STEP)))
    iy1 = min(NY - 1, int(math.ceil((cy + r - Y0) / STEP)))
    if ix0 > ix1 or iy0 > iy1:
        return
    xs = X0 + np.arange(ix0, ix1 + 1) * STEP
    ys = Y0 + np.arange(iy0, iy1 + 1) * STEP
    dx = xs[None, :] - cx
    dy = ys[:, None] - cy
    mask = (dx * dx + dy * dy) <= (r * r)
    if val >= 0:
        grid[iy0:iy1 + 1, ix0:ix1 + 1] += (mask.astype(grid.dtype) * val)
    else:
        grid[iy0:iy1 + 1, ix0:ix1 + 1] = np.maximum(
            0, grid[iy0:iy1 + 1, ix0:ix1 + 1].astype(np.int32) + mask.astype(np.int32) * val
        ).astype(grid.dtype)


def stamp_box(grid: np.ndarray, x0: float, y0: float, x1: float, y1: float, pad: float, val: int = 1) -> None:
    ix0 = max(0, int(math.floor((x0 - pad - X0) / STEP)))
    ix1 = min(NX - 1, int(math.ceil((x1 + pad - X0) / STEP)))
    iy0 = max(0, int(math.floor((y0 - pad - Y0) / STEP)))
    iy1 = min(NY - 1, int(math.ceil((y1 + pad - Y0) / STEP)))
    if ix0 > ix1 or iy0 > iy1:
        return
    xs = X0 + np.arange(ix0, ix1 + 1) * STEP
    ys = Y0 + np.arange(iy0, iy1 + 1) * STEP
    dx = np.maximum(0.0, np.maximum(x0 - xs, xs - x1))[None, :]
    dy = np.maximum(0.0, np.maximum(y0 - ys, ys - y1))[:, None]
    mask = (dx * dx + dy * dy) <= (pad * pad)
    if val >= 0:
        grid[iy0:iy1 + 1, ix0:ix1 + 1] += (mask.astype(grid.dtype) * val)
    else:
        grid[iy0:iy1 + 1, ix0:ix1 + 1] = np.maximum(
            0, grid[iy0:iy1 + 1, ix0:ix1 + 1].astype(np.int32) + mask.astype(np.int32) * val
        ).astype(grid.dtype)


def stamp_segment(grid: np.ndarray, x1: float, y1: float, x2: float, y2: float, r: float, val: int = 1) -> None:
    minx, maxx = min(x1, x2) - r, max(x1, x2) + r
    miny, maxy = min(y1, y2) - r, max(y1, y2) + r
    ix0 = max(0, int(math.floor((minx - X0) / STEP)))
    ix1 = min(NX - 1, int(math.ceil((maxx - X0) / STEP)))
    iy0 = max(0, int(math.floor((miny - Y0) / STEP)))
    iy1 = min(NY - 1, int(math.ceil((maxy - Y0) / STEP)))
    if ix0 > ix1 or iy0 > iy1:
        return
    xs = X0 + np.arange(ix0, ix1 + 1) * STEP
    ys = Y0 + np.arange(iy0, iy1 + 1) * STEP
    vx, vy = x2 - x1, y2 - y1
    l2 = vx * vx + vy * vy
    px = xs[None, :] - x1
    py = ys[:, None] - y1
    if l2 < 1e-12:
        d2 = px * px + py * py
    else:
        t = np.clip((px * vx + py * vy) / l2, 0.0, 1.0)
        ex = px - t * vx
        ey = py - t * vy
        d2 = ex * ex + ey * ey
    mask = d2 <= (r * r)
    if val >= 0:
        grid[iy0:iy1 + 1, ix0:ix1 + 1] += (mask.astype(grid.dtype) * val)
    else:
        grid[iy0:iy1 + 1, ix0:ix1 + 1] = np.maximum(
            0, grid[iy0:iy1 + 1, ix0:ix1 + 1].astype(np.int32) + mask.astype(np.int32) * val
        ).astype(grid.dtype)


# --------------------------------------------------------------------------- router class
class DdrRouter:
    def __init__(self, board_path: str):
        self.board_path = board_path
        self.board = pcbnew.LoadBoard(board_path)
        self.z_map = stackup_z(board_path, self.board)
        self.layer_idx = {lid: i for i, lid in enumerate(LAYERS)}

        self.bga_crts = []
        self.in_bga = np.zeros((NY, NX), dtype=bool)
        xs = X0 + np.arange(NX) * STEP
        ys = Y0 + np.arange(NY) * STEP
        for ref in ("U1", "U2", "U3"):
            fp = self.board.FindFootprintByReference(ref)
            bb = fp.GetCourtyard(pcbnew.B_Cu).BBox()
            bx0, by0, bx1, by1 = to_mm(bb.GetX()), to_mm(bb.GetY()), to_mm(bb.GetRight()), to_mm(bb.GetBottom())
            self.bga_crts.append(box(bx0, by0, bx1, by1))
            mx = (xs >= bx0 + 0.06) & (xs <= bx1 - 0.06)
            my = (ys >= by0 + 0.06) & (ys <= by1 - 0.06)
            self.in_bga |= my[:, None] & mx[None, :]

        self.short_to_full: dict[str, str] = {}
        self.net_pads: dict[str, list[tuple[str, str, float, float, int]]] = collections.defaultdict(list)
        for fp in self.board.GetFootprints():
            ref = fp.GetReference()
            for p in fp.Pads():
                nn = p.GetNetname()
                if not nn:
                    continue
                short = nn.split("/")[-1]
                if short in ALL_SHORT_NETS:
                    self.short_to_full[short] = nn
                    lid = pcbnew.B_Cu if fp.IsFlipped() else pcbnew.F_Cu
                    self.net_pads[short].append((ref, p.GetNumber(), to_mm(p.GetX()), to_mm(p.GetY()), lid))

        self.full_dram_set = set(self.short_to_full.values())

        self.fixed_trk = np.zeros((3, NY, NX), dtype=np.uint16)
        self.fixed_via = np.zeros((NY, NX), dtype=np.uint16)
        self.dyn_trk = np.zeros((3, NY, NX), dtype=np.uint16)
        self.dyn_via = np.zeros((NY, NX), dtype=np.uint16)
        self.history = np.zeros((3, NY, NX), dtype=np.float32)
        self.history_via = np.zeros((NY, NX), dtype=np.float32)
        # Reusable Numba A* workspace (O(1) generation-counter reset!)
        total_nodes = 3 * NY * NX
        self._g_best = np.zeros(total_nodes, dtype=np.float32)
        self._seen = np.zeros(total_nodes, dtype=np.int32)
        self._parent = np.zeros(total_nodes, dtype=np.int32)
        self._pdir = np.zeros(total_nodes, dtype=np.int8)
        self._gen_id = 0
        self._heap_f = np.zeros(2_000_000, dtype=np.float32)
        self._heap_n = np.zeros(2_000_000, dtype=np.int32)
        self._guide_mask = np.zeros((3, NY, NX), dtype=np.uint8)

        # Fixed non-DRAM obstacles in shapely for exact escape & post-route verification
        self.fixed_vias_xy: list[tuple[float, float, float, float]] = []  # (x, y, pad_r, drill_r)
        self.fixed_bcu_lines: list[tuple[LineString, float, bool]] = []   # (ls, half_w, is_pwr)

        self.pad_shapes_by_net: dict[str, list[tuple]] = collections.defaultdict(list)
        self.dogbones: dict[tuple[str, str], tuple[float, float, float, float]] = {}
        # Pre-escaped B.Cu stubs for U1 rows AC/AD/AE: short -> (segs, end_ix, end_iy, extra_len_mm)
        self.u1_bcu_escapes: dict[str, tuple[list[tuple], int, int, float]] = {}
        self.reserved: set[str] = set()  # unrouted nets whose dogbones/escapes are currently stamped on dyn_*
        self.routed: dict[str, dict] = {}

        self._rip_existing_dram()
        self._build_fixed_obstacles()
        self._assign_u1_outer_escapes()
        self._assign_dogbones()
        # Reserve every net's dogbones/escapes once on dyn_* so earlier nets never entomb unrouted balls!
        for short in sorted(self.short_to_full):
            self._set_reserved(short, True)

    def _rip_existing_dram(self) -> None:
        removed = 0
        for t in list(self.board.GetTracks()):
            if t.GetNetname() in self.full_dram_set:
                self.board.RemoveNative(t)
                removed += 1
        print(f"Ripped {removed} existing tracks/vias on {len(self.full_dram_set)} DRAM signal nets.", flush=True)

    def _in_bga_xy(self, x: float, y: float) -> bool:
        pt = Point(x, y)
        return any(c.contains(pt) for c in self.bga_crts)

    def _seg_in_bga(self, x1: float, y1: float, x2: float, y2: float) -> bool:
        ls = LineString([(x1, y1), (x2, y2)])
        return any(c.intersects(ls) for c in self.bga_crts)

    def _build_fixed_obstacles(self) -> None:
        for fp in self.board.GetFootprints():
            ref = fp.GetReference()
            for p in fp.Pads():
                nn = p.GetNetname()
                px, py = to_mm(p.GetX()), to_mm(p.GetY())
                if px < X0 - 3 or px > X1 + 3 or py < Y0 - 3 or py > Y1 + 3:
                    continue
                bb = p.GetBoundingBox()
                bx0, by0, bx1, by1 = to_mm(bb.GetX()), to_mm(bb.GetY()), to_mm(bb.GetRight()), to_mm(bb.GetBottom())
                is_pwr = is_power_net(nn) and nn != "GND"
                in_bga_pad = ref in ("U1", "U2", "U3") or self._in_bga_xy(px, py)
                if in_bga_pad:
                    trk_clr = 0.038 + 0.092
                    via_clr = 0.355
                elif is_pwr:
                    trk_clr = 0.050 + 0.215
                    via_clr = 0.20 + 0.215
                else:
                    trk_clr = 0.050 + 0.105
                    via_clr = 0.362

                short = nn.split("/")[-1] if nn in self.full_dram_set else None
                layers_hit = [li for li, lid in enumerate(LAYERS) if p.IsOnLayer(lid)]
                drill = p.GetDrillSize()
                if min(drill.x, drill.y) > 0:
                    layers_hit = [0, 1, 2]
                    dr = max(to_mm(drill.x), to_mm(drill.y)) / 2.0
                    via_clr = max(via_clr, dr + 0.15 + 0.22)
                    trk_clr = max(trk_clr, dr + 0.05 + 0.22)

                is_round = p.GetShape() == pcbnew.PAD_SHAPE_CIRCLE
                rad = (bx1 - bx0) / 2.0 if is_round else 0.0
                if short is not None:
                    self.pad_shapes_by_net[short].append(
                        (layers_hit, is_round, px, py, rad, bx0, by0, bx1, by1, trk_clr, via_clr)
                    )
                for li in layers_hit:
                    if is_round:
                        stamp_disk(self.fixed_trk[li], px, py, rad + trk_clr, 1)
                    else:
                        stamp_box(self.fixed_trk[li], bx0, by0, bx1, by1, trk_clr, 1)
                if is_round:
                    stamp_disk(self.fixed_via, px, py, rad + via_clr, 1)
                else:
                    stamp_box(self.fixed_via, bx0, by0, bx1, by1, via_clr, 1)

        for t in self.board.GetTracks():
            nn = t.GetNetname()
            if nn in self.full_dram_set:
                continue
            is_pwr = is_power_net(nn) and nn != "GND"
            if t.Type() == pcbnew.PCB_VIA_T:
                vx, vy = to_mm(t.GetX()), to_mm(t.GetY())
                if vx < X0 - 2 or vx > X1 + 2 or vy < Y0 - 2 or vy > Y1 + 2:
                    continue
                vr = to_mm(t.GetWidth(pcbnew.F_Cu)) / 2.0
                vdr = to_mm(t.GetDrill()) / 2.0
                self.fixed_vias_xy.append((vx, vy, vr, vdr))
                in_bga_v = self._in_bga_xy(vx, vy)
                if in_bga_v:
                    trk_r = max(vr + 0.095 + 0.038, vdr + 0.205 + 0.038)
                    via_r = max(vr + 0.20 + 0.095, vdr + 0.20 + 0.205)
                else:
                    clr = 0.215 if is_pwr else 0.105
                    trk_r = max(vr + clr + 0.050, vdr + 0.210 + 0.050)
                    via_r = max(vr + clr + 0.200, vdr + 0.210 + 0.200)
                for li in range(3):
                    stamp_disk(self.fixed_trk[li], vx, vy, trk_r, 1)
                stamp_disk(self.fixed_via, vx, vy, via_r, 1)
            else:
                lid = t.GetLayer()
                if lid not in self.layer_idx:
                    continue
                li = self.layer_idx[lid]
                x1, y1 = to_mm(t.GetStart().x), to_mm(t.GetStart().y)
                x2, y2 = to_mm(t.GetEnd().x), to_mm(t.GetEnd().y)
                if max(x1, x2) < X0 - 2 or min(x1, x2) > X1 + 2 or max(y1, y2) < Y0 - 2 or min(y1, y2) > Y1 + 2:
                    continue
                tw = to_mm(t.GetWidth()) / 2.0
                if li == L_B:
                    self.fixed_bcu_lines.append((LineString([(x1, y1), (x2, y2)]), tw, is_pwr))
                in_bga_t = self._seg_in_bga(x1, y1, x2, y2)
                clr = 0.098 if in_bga_t else (0.220 if is_pwr else 0.115)
                hw = 0.038 if in_bga_t else 0.050
                stamp_segment(self.fixed_trk[li], x1, y1, x2, y2, tw + clr + hw, 1)
                v_clr = 0.350 if in_bga_t else max(0.20 + clr, 0.365)
                stamp_segment(self.fixed_via, x1, y1, x2, y2, tw + v_clr, 1)

    def _seg_clear_fixed_bcu(self, pts: list[tuple[float, float]], own_ball: tuple[float, float]) -> bool:
        """Exact geometric check for a 0.076 mm B.Cu escape polyline inside U1 against fixed vias, tracks, and other balls."""
        ls = LineString(pts)
        # Check fixed vias (hole clearance 0.205 + drill_r + 0.038 = 0.393)
        for vx, vy, vr, vdr in self.fixed_vias_xy:
            if ls.distance(Point(vx, vy)) < max(vr + 0.095, vdr + 0.205) + 0.038:
                return False
        # Check fixed B.Cu tracks
        for fls, fhw, _ in self.fixed_bcu_lines:
            if ls.distance(fls) < fhw + 0.038 + 0.095:
                return False
        # Check all U1 balls except own_ball
        u1 = self.board.FindFootprintByReference("U1")
        for p in u1.Pads():
            bx, by = to_mm(p.GetX()), to_mm(p.GetY())
            if abs(bx - own_ball[0]) < 0.05 and abs(by - own_ball[1]) < 0.05:
                continue
            if by < 107.0:
                continue
            if ls.distance(Point(bx, by)) < 0.175 + 0.038 + 0.092:  # 0.305 mm
                return False
        return True

    def _assign_u1_outer_escapes(self) -> None:
        """Escape U1 outer 3 rows (AC/AD/AE) of U2-bound nets (LANE0, LANE1, CLK1, ADDR/CMD/CTRL)
        straight south on B.Cu to y=110.5. Excludes LANE2/LANE3 so they dogbone cleanly to F.Cu/In2.Cu
        and fly east to U3 without colliding with U1->U2 south traffic."""
        y_exit = 110.5
        skip_south = set(LANE2 + LANE3)
        outer = []
        for short, plist in sorted(self.net_pads.items()):
            if short in skip_south:
                continue
            for ref, _pin, bx, by, _lid in plist:
                if ref == "U1" and by >= 107.9:
                    outer.append((round(by, 1), round(bx, 1), short, bx, by))
        outer.sort(key=lambda t: (-t[0], t[1]))
        used_lines: list[LineString] = []
        used_exits: set[int] = set()

        for rby, rbx, short, bx, by in outer:
            cands = []
            if rby >= 109.5:
                cands.append([(bx, by), (round(bx, 1), y_exit)])
                cands.append([(bx, by), (bx + 0.3, by + 0.3), (round(bx + 0.3, 1), y_exit)])
                cands.append([(bx, by), (bx - 0.3, by + 0.3), (round(bx - 0.3, 1), y_exit)])
            elif rby >= 108.7:
                for sgn in (1, -1):
                    cx = round(bx + sgn * 0.315, 4)
                    ex = round(bx + sgn * 0.3, 1)
                    cands.append([(bx, by), (cx, by + 0.315), (cx, 110.1), (ex, y_exit)])
                    cx2 = round(bx + sgn * 0.485, 4)
                    ex2 = round(bx + sgn * 0.5, 1)
                    cands.append([(bx, by), (cx2, by + 0.485), (cx2, 110.1), (ex2, y_exit)])
            else:
                for sgn in (1, -1):
                    cx2 = round(bx + sgn * 0.485, 4)
                    ex2 = round(bx + sgn * 0.5, 1)
                    cands.append([(bx, by), (cx2, by + 0.485), (cx2, 110.1), (ex2, y_exit)])
                    cx = round(bx + sgn * 0.315, 4)
                    ex = round(bx + sgn * 0.3, 1)
                    cands.append([(bx, by), (cx, by + 0.315), (cx, 110.1), (ex, y_exit)])

            chosen = None
            for pts in cands:
                ex_ix, ex_iy = xy_to_grid(pts[-1][0], pts[-1][1])
                if any(abs(ex_ix - ux) < 2 for ux in used_exits):
                    continue
                if self.fixed_trk[L_B, ex_iy, ex_ix]:
                    continue
                if not self._seg_clear_fixed_bcu(pts, (bx, by)):
                    continue
                ls = LineString(pts)
                if any(ls.distance(uls) < 0.076 + 0.095 for uls in used_lines):
                    continue
                chosen = (pts, ex_ix, ex_iy, ls)
                break

            if chosen is not None:
                pts, ex_ix, ex_iy, ls = chosen
                segs = []
                elen = 0.0
                for (ax, ay), (cx, cy) in zip(pts, pts[1:]):
                    w = W_BGA if self._seg_in_bga(ax, ay, cx, cy) else W_OUT
                    segs.append((L_B, ax, ay, cx, cy, w))
                    elen += math.hypot(cx - ax, cy - ay)
                self.u1_bcu_escapes[short] = (segs, ex_ix, ex_iy, elen)
                used_lines.append(ls)
                used_exits.add(ex_ix)

        print(f"Pre-escaped U1 AC/AD/AE (U2-bound) on B.Cu: {len(self.u1_bcu_escapes)}/{len(outer)}", flush=True)

    def _toggle_u1_escape(self, short: str, delta: int) -> None:
        return  # escape segments are stamped once as part of committed route in _commit_net

    def _assign_dogbones(self) -> None:
        """Assign clean 0.30/0.40 mm dogbone vias in BGA diagonal pockets via bipartite matching
        for U1 balls without B.Cu escapes, plus all U2 and U3 balls."""
        balls: list[tuple[str, str, float, float]] = []
        for short, plist in sorted(self.net_pads.items()):
            for ref, _pin, bx, by, _lid in plist:
                if ref == "U1" and short in self.u1_bcu_escapes:
                    continue
                if ref in ("U1", "U2", "U3"):
                    balls.append((short, ref, bx, by))

        cands: dict[tuple[str, str], list[tuple[int, int]]] = {}
        for short, ref, bx, by in balls:
            bix, biy = xy_to_grid(bx, by)
            offsets = (
                [(-4, 4), (4, 4), (-4, -4), (4, -4)] if ref == "U1"
                else ([(4, -4), (-4, -4), (4, 4), (-4, 4)] if ref == "U2" else [(-4, 4), (-4, -4), (4, 4), (4, -4)])
            )
            ok_p = []
            for dx, dy in offsets:
                px, py = bix + dx, biy + dy
                if px < 2 or px >= NX - 2 or py < 2 or py >= NY - 2:
                    continue
                if self.fixed_via[py, px]:
                    continue
                if self.fixed_trk[L_F, py, px] and self.fixed_trk[L_I2, py, px]:
                    continue
                ok_p.append((px, py))
            cands[(short, ref)] = ok_p

        order = sorted(balls, key=lambda b: len(cands[(b[0], b[1])]))
        match_pock: dict[tuple[int, int], tuple[str, str]] = {}
        match_ball: dict[tuple[str, str], tuple[int, int]] = {}

        def dfs(u: tuple[str, str], seen: set[tuple[int, int]]) -> bool:
            for p in cands[u]:
                if p in seen:
                    continue
                seen.add(p)
                if p not in match_pock or dfs(match_pock[p], seen):
                    match_pock[p] = u
                    match_ball[u] = p
                    return True
            return False

        for short, ref, _bx, _by in order:
            dfs((short, ref), set())

        for short, ref, bx, by in balls:
            key = (short, ref)
            if key in match_ball:
                px, py = match_ball[key]
                vx, vy = grid_to_xy(px, py)
                self.dogbones[key] = (vx, vy, bx, by)

        counts = collections.Counter(ref for _s, ref in self.dogbones)
        totals = collections.Counter(ref for _s, ref, _, _ in balls)
        print(
            f"Pre-assigned dogbones: U1(rem)={counts['U1']}/{totals['U1']}, "
            f"U2={counts['U2']}/{totals['U2']}, U3={counts['U3']}/{totals['U3']}",
            flush=True,
        )

    def _stamp_dogbone(self, vx: float, vy: float, bx: float, by: float, delta: int) -> None:
        for li in range(3):
            stamp_disk(self.dyn_trk[li], vx, vy, 0.393, delta)
        stamp_disk(self.dyn_via, vx, vy, 0.560, delta)
        stamp_segment(self.dyn_trk[L_B], bx, by, vx, vy, 0.038 + 0.038 + 0.095, delta)
        stamp_segment(self.dyn_via, bx, by, vx, vy, 0.038 + 0.355, delta)

    def _reservation_geom(self, short: str) -> tuple[list[tuple], list[tuple]]:
        """Return (segs, vias) for a net's pre-assigned escape + dogbones."""
        segs: list[tuple] = []
        vias: list[tuple] = []
        if short in self.u1_bcu_escapes:
            segs.extend(self.u1_bcu_escapes[short][0])
        for ref in ("U1", "U2", "U3"):
            if (short, ref) in self.dogbones:
                vx, vy, bx, by = self.dogbones[(short, ref)]
                segs.append((L_B, bx, by, vx, vy, W_BGA))
                vias.append((vx, vy))
        return segs, vias

    def _set_reserved(self, short: str, want: bool) -> None:
        """Maintain exact single-count reservation of unrouted net's dogbones/escapes on dyn_*."""
        if want and short not in self.reserved:
            segs, vias = self._reservation_geom(short)
            self._stamp_route_dyn(segs, vias, +1)
            self.reserved.add(short)
        elif not want and short in self.reserved:
            segs, vias = self._reservation_geom(short)
            self._stamp_route_dyn(segs, vias, -1)
            self.reserved.remove(short)

    def _toggle_net_dogbones(self, short: str, delta: int) -> None:
        return  # handled cleanly via _set_reserved

    def _toggle_u1_escape(self, short: str, delta: int) -> None:
        return  # handled cleanly via _set_reserved

    def _toggle_net_pads(self, short: str, delta: int) -> None:
        for (layers_hit, is_round, px, py, rad, bx0, by0, bx1, by1, trk_clr, _via_clr) in self.pad_shapes_by_net[short]:
            for li in layers_hit:
                if is_round:
                    stamp_disk(self.fixed_trk[li], px, py, rad + trk_clr, delta)
                else:
                    stamp_box(self.fixed_trk[li], bx0, by0, bx1, by1, trk_clr, delta)

    def _stamp_route_dyn(self, segs: list[tuple], vias: list[tuple], delta: int) -> None:
        for li, x1, y1, x2, y2, w in segs:
            in_bga = w < 0.085
            # Inside BGA: 0.038 + 0.038 + 0.091 = 0.167 (< 0.170 two-track channel pitch!)
            # Outside BGA: 0.050 + 0.050 + 0.095 = 0.195 (< 0.200 orth pitch, > 0.141 diag!)
            r_trk = (w / 2.0) + (0.038 + 0.091 if in_bga else 0.050 + 0.095)
            stamp_segment(self.dyn_trk[li], x1, y1, x2, y2, r_trk, delta)
            stamp_segment(self.dyn_via, x1, y1, x2, y2, (w / 2.0) + 0.358, delta)
        for vx, vy in vias:
            in_bga = self._in_bga_xy(vx, vy)
            r_trk = 0.393 if in_bga else 0.415
            for li in range(3):
                stamp_disk(self.dyn_trk[li], vx, vy, r_trk, delta)
            stamp_disk(self.dyn_via, vx, vy, 0.562, delta)

    def _commit_net(self, short: str, legs: list[list], segs: list[tuple], vias: list[tuple], esc_segs: list[tuple]) -> None:
        if short in self.routed:
            self._uncommit_net(short)
        # Swap reservation for actual committed route (exact count=1, never double-stamped!)
        self._set_reserved(short, False)
        self._stamp_route_dyn(esc_segs + segs, vias, +1)
        self.routed[short] = {"legs": legs, "segs": segs, "vias": vias, "esc_segs": esc_segs}

    def _uncommit_net(self, short: str) -> None:
        if short not in self.routed:
            return
        r = self.routed.pop(short)
        self._stamp_route_dyn(r["esc_segs"] + r["segs"], r["vias"], -1)
        self._set_reserved(short, True)

    # ----------------------------------------------------------------------- fast octile A*
    def _astar(
        self,
        src_pts: list[tuple[int, int, int]],
        dst_pts: list[tuple[int, int, int]],
        allowed_layers: tuple[int, ...],
        allow_soft: bool = True,
        soft_penalty: float = 4.0,
        via_cost: float = 1.0,
        layer_bias: tuple[float, float, float] = (1.0, 1.05, 1.15),
        guide_cells: set[tuple[int, int, int]] | None = None,
        heuristic_w: float = 1.08,
        max_expansions: int = 350_000,
    ) -> list[tuple[int, int, int]] | None:
        if not src_pts or not dst_pts:
            return None
        if HAS_NUMBA:
            self._gen_id += 1
            src_arr = np.array(src_pts, dtype=np.int32)
            dst_arr = np.array(dst_pts, dtype=np.int32)
            allowed_mask = np.array([1 if i in allowed_layers else 0 for i in range(3)], dtype=np.uint8)
            lb_arr = np.array(layer_bias, dtype=np.float32)
            has_guide = bool(guide_cells)
            if has_guide and guide_cells:
                for gli, gx, gy in guide_cells:
                    if 0 <= gx < NX and 0 <= gy < NY:
                        self._guide_mask[gli, gy, gx] = 1
            try:
                found = _astar_numba(
                    src_arr, dst_arr,
                    self.fixed_trk, self.fixed_via, self.dyn_trk, self.dyn_via,
                    self.history, self.history_via,
                    allowed_mask, lb_arr,
                    self._guide_mask, has_guide,
                    allow_soft, float(soft_penalty), float(via_cost), float(heuristic_w), int(max_expansions),
                    self._g_best, self._seen, self._parent, self._pdir, self._gen_id,
                    self._heap_f, self._heap_n,
                    NX, NY, float(STEP),
                )
            finally:
                if has_guide and guide_cells:
                    for gli, gx, gy in guide_cells:
                        if 0 <= gx < NX and 0 <= gy < NY:
                            self._guide_mask[gli, gy, gx] = 0
            if found < 0:
                return None
            stride_l = NY * NX
            path = []
            cur = int(found)
            parent = self._parent
            while cur != -1:
                cl = cur // stride_l
                crem = cur - cl * stride_l
                cy = crem // NX
                cx = crem - cy * NX
                path.append((cl, cx, cy))
                cur = int(parent[cur])
            path.reverse()
            return path
        dst_set = set(dst_pts)
        tx = sum(dx for _, dx, _ in dst_pts) / len(dst_pts)
        ty = sum(dy for _, _, dy in dst_pts) / len(dst_pts)
        allowed_mask = [i in allowed_layers for i in range(3)]
        fixed_trk = self.fixed_trk
        fixed_via = self.fixed_via
        dyn_trk = self.dyn_trk
        dyn_via = self.dyn_via
        hist = self.history
        hvia = self.history_via

        stride_l = NY * NX
        g_best: dict[int, float] = {}
        parent: dict[int, int] = {}
        heap: list[tuple[float, float, int, int]] = []
        hw = STEP * heuristic_w
        diag_delta = (1.41421356 - 1.0) * hw

        for li, ix, iy in src_pts:
            if not allowed_mask[li]:
                continue
            node = li * stride_l + iy * NX + ix
            g_best[node] = 0.0
            parent[node] = -1
            adx = abs(ix - tx)
            ady = abs(iy - ty)
            h0 = (adx + ady) * hw + (adx if adx < ady else ady) * (diag_delta - hw)
            heapq.heappush(heap, (h0, 0.0, -1, node))

        expansions = 0
        heappop = heapq.heappop
        heappush = heapq.heappush
        while heap and expansions < max_expansions:
            _f, g, pdir, node = heappop(heap)
            if g > g_best.get(node, 1e18) + 1e-9:
                continue
            li = node // stride_l
            rem = node - li * stride_l
            iy = rem // NX
            ix = rem - iy * NX

            if (li, ix, iy) in dst_set:
                path = []
                cur = node
                while cur != -1:
                    cl = cur // stride_l
                    crem = cur - cl * stride_l
                    cy = crem // NX
                    cx = crem - cy * NX
                    path.append((cl, cx, cy))
                    cur = parent[cur]
                path.reverse()
                return path

            expansions += 1
            lb = layer_bias[li]
            ft_l = fixed_trk[li]
            dt_l = dyn_trk[li]
            hi_l = hist[li]
            base_l = li * stride_l

            for d_idx, (dx, dy, dlen) in enumerate(DIRS):
                nx = ix + dx
                ny = iy + dy
                if nx < 1 or nx >= NX - 1 or ny < 1 or ny >= NY - 1:
                    continue
                is_dst = (li, nx, ny) in dst_set
                if not is_dst:
                    if ft_l[ny, nx]:
                        continue
                    if dx and dy and ft_l[iy, nx] and ft_l[ny, ix]:
                        continue
                dyn_hit = 0 if is_dst else int(dt_l[ny, nx])
                if dyn_hit and not allow_soft:
                    continue
                if dx and dy and not is_dst and not allow_soft and dt_l[iy, nx] and dt_l[ny, ix]:
                    continue

                step_cost = dlen * lb
                if pdir != -1 and pdir != d_idx:
                    step_cost += 0.04
                h_c = float(hi_l[ny, nx])
                if dyn_hit:
                    step_cost += (soft_penalty + h_c) * dyn_hit
                elif h_c > 0.0:
                    step_cost += 0.35 * h_c
                if guide_cells and (li, nx, ny) in guide_cells:
                    step_cost *= 0.85

                ng = g + step_cost
                nnode = base_l + ny * NX + nx
                if ng < g_best.get(nnode, 1e18):
                    g_best[nnode] = ng
                    parent[nnode] = node
                    adx = abs(nx - tx)
                    ady = abs(ny - ty)
                    hn = (adx + ady) * hw + (adx if adx < ady else ady) * (diag_delta - hw)
                    heappush(heap, (ng + hn, ng, d_idx, nnode))

            if fixed_via[iy, ix] == 0:
                dv = int(dyn_via[iy, ix])
                if dv == 0 or allow_soft:
                    hv_pen = float(hvia[iy, ix])
                    vc = via_cost + ((soft_penalty * 2.0 + hv_pen) * dv if dv else 0.3 * hv_pen)
                    adx = abs(ix - tx)
                    ady = abs(iy - ty)
                    hv = (adx + ady) * hw + (adx if adx < ady else ady) * (diag_delta - hw)
                    for nli in allowed_layers:
                        if nli == li or fixed_trk[nli, iy, ix]:
                            continue
                        dt_n = int(dyn_trk[nli, iy, ix])
                        if dt_n and not allow_soft:
                            continue
                        ng = g + vc + ((soft_penalty + float(hist[nli, iy, ix])) * dt_n if dt_n else 0.0)
                        nnode = nli * stride_l + iy * NX + ix
                        if ng < g_best.get(nnode, 1e18):
                            g_best[nnode] = ng
                            parent[nnode] = node
                            heappush(heap, (ng + hv, ng, -1, nnode))

        return None

    def _path_to_segs_vias(self, path: list[tuple[int, int, int]]) -> tuple[list[tuple], list[tuple]]:
        if len(path) < 2:
            return [], []
        segs: list[tuple] = []
        vias: list[tuple] = []
        i = 0
        while i < len(path) - 1:
            li0, x0, y0 = path[i]
            li1, x1, y1 = path[i + 1]
            if li0 != li1:
                vias.append(grid_to_xy(x0, y0))
                i += 1
                continue
            dx, dy = x1 - x0, y1 - y0
            in_b0 = bool(self.in_bga[y0, x0]) and bool(self.in_bga[y1, x1])
            j = i + 1
            while j < len(path) - 1:
                la, xa, ya = path[j]
                lb, xb, yb = path[j + 1]
                if la != lb or lb != li0 or (xb - xa, yb - ya) != (dx, dy):
                    break
                in_bj = bool(self.in_bga[ya, xa]) and bool(self.in_bga[yb, xb])
                if in_bj != in_b0:
                    break
                j += 1
            ax, ay = grid_to_xy(x0, y0)
            bx, by = grid_to_xy(path[j][1], path[j][2])
            w = W_BGA if self._seg_in_bga(ax, ay, bx, by) else W_OUT
            segs.append((li0, ax, ay, bx, by, w))
            i = j
        return segs, vias

    def _pad_node(self, short: str, ref: str) -> tuple[int, int, int]:
        for r, _pin, px, py, lid in self.net_pads[short]:
            if r == ref:
                ix, iy = xy_to_grid(px, py)
                return (self.layer_idx[lid], ix, iy)
        raise KeyError(f"Pad for {short} on {ref} not found")

    def _pad_endpoints(self, short: str, ref: str, allowed: tuple[int, ...]) -> list[tuple[int, int, int]]:
        if ref == "U1" and short in self.u1_bcu_escapes:
            _segs, ex_ix, ex_iy, _elen = self.u1_bcu_escapes[short]
            return [(L_B, ex_ix, ex_iy)]
        base = self._pad_node(short, ref)
        pts = [base] if base[0] in allowed else []
        if (short, ref) in self.dogbones:
            vx, vy, _bx, _by = self.dogbones[(short, ref)]
            vix, viy = xy_to_grid(vx, vy)
            for li in allowed:
                if not self.fixed_trk[li, viy, vix]:
                    pts.append((li, vix, viy))
        return pts

    def _prepend_append_dogbones(
        self, short: str, src_ref: str | None, dst_ref: str | None, path: list[tuple[int, int, int]]
    ) -> list[tuple[int, int, int]]:
        out = list(path)
        if src_ref and (short, src_ref) in self.dogbones:
            vx, vy, bx, by = self.dogbones[(short, src_ref)]
            vix, viy = xy_to_grid(vx, vy)
            bix, biy = xy_to_grid(bx, by)
            if out[0][1] == vix and out[0][2] == viy:
                sx = 1 if vix > bix else -1
                sy = 1 if viy > biy else -1
                prefix = [(L_B, bix + sx * k, biy + sy * k) for k in range(5)]
                out = (prefix + out[1:]) if out[0][0] == L_B else (prefix + out)
        if dst_ref and (short, dst_ref) in self.dogbones:
            vx, vy, bx, by = self.dogbones[(short, dst_ref)]
            vix, viy = xy_to_grid(vx, vy)
            bix, biy = xy_to_grid(bx, by)
            if out[-1][1] == vix and out[-1][2] == viy:
                sx = 1 if bix > vix else -1
                sy = 1 if biy > viy else -1
                suffix = [(L_B, vix + sx * k, viy + sy * k) for k in range(1, 5)]
                out = (out + suffix) if out[-1][0] == L_B else (out + [(L_B, vix, viy)] + suffix)
        return out

    def _route_single_net(
        self,
        short: str,
        allow_soft: bool = True,
        soft_penalty: float = 4.0,
        guide_from: str | None = None,
        max_expansions: int = 40_000,
    ) -> tuple[list[list], list[tuple], list[tuple], list[tuple]] | None:
        if short in OUTER_ONLY_NETS:
            allowed = (L_B, L_F)
            lb = (1.0, 1.02, 5.0)
            vc = 2.2
        elif short in LANE0 or short in LANE1:
            allowed = (L_B, L_F, L_I2)
            lb = (1.0, 1.08, 1.45)
            vc = 2.4
        elif short in LANE2 or short in LANE3:
            allowed = (L_B, L_F, L_I2)
            lb = (1.15, 1.0, 1.25)
            vc = 2.4
        else:
            allowed = (L_B, L_F, L_I2)
            lb = (1.35, 1.30, 1.0)  # A/C/CTL/RESET strongly prefer In2.Cu highway!
            vc = 2.2

        guide_cells = None
        if guide_from and guide_from in self.routed:
            guide_cells = set()
            for leg in self.routed[guide_from]["legs"]:
                for li, gx, gy in leg:
                    for ox in (-3, -2, 2, 3):
                        for oy in (-3, -2, 0, 2, 3):
                            if 4 <= ox * ox + oy * oy <= 13:
                                guide_cells.add((li, gx + ox, gy + oy))

        self._toggle_net_pads(short, -1)
        was_res = short in self.reserved
        if was_res:
            self._set_reserved(short, False)
        esc_segs = list(self.u1_bcu_escapes[short][0]) if short in self.u1_bcu_escapes else []
        try:
            u1_pts = self._pad_endpoints(short, "U1", allowed)
            if short in FLYBY_NETS:
                u2_pts = self._pad_endpoints(short, "U2", allowed)
                u3_pts = self._pad_endpoints(short, "U3", allowed)
                p1 = self._astar(
                    u1_pts, u2_pts, allowed, allow_soft=allow_soft, soft_penalty=soft_penalty,
                    via_cost=vc, layer_bias=lb, guide_cells=guide_cells, max_expansions=max_expansions,
                )
                if p1 is None:
                    return None
                p1 = self._prepend_append_dogbones(short, "U1", "U2", p1)
                s1, v1 = self._path_to_segs_vias(p1)
                u2_starts = list(
                    dict.fromkeys(
                        u2_pts + [pt for pt in p1 if math.hypot(pt[1] - u2_pts[0][1], pt[2] - u2_pts[0][2]) <= 6]
                    )
                )
                p2 = self._astar(
                    u2_starts, u3_pts, allowed, allow_soft=allow_soft, soft_penalty=soft_penalty,
                    via_cost=vc, layer_bias=lb, guide_cells=guide_cells, max_expansions=max_expansions,
                )
                if p2 is None:
                    return None
                p2 = self._prepend_append_dogbones(short, None, "U3", p2)
                s2, v2 = self._path_to_segs_vias(p2)
                legs = [p1, p2]
                segs = s1 + s2
                vias = list(dict.fromkeys(v1 + v2))

                for ref, _pin, _px, _py, _lid in self.net_pads[short]:
                    if ref in ("U1", "U2", "U3"):
                        continue
                    rnode = self._pad_node(short, ref)
                    taps = [pt for pt in (p1 + p2) if math.hypot(pt[1] - rnode[1], pt[2] - rnode[2]) <= 40]
                    if not taps:
                        taps = u2_pts
                    ps = self._astar(
                        taps, [rnode], (L_B, L_F, L_I2), allow_soft=allow_soft, soft_penalty=soft_penalty,
                        via_cost=vc, layer_bias=(1.0, 1.0, 1.2), max_expansions=max_expansions,
                    )
                    if ps is None:
                        return None
                    ss, vs = self._path_to_segs_vias(ps)
                    legs.append(ps)
                    segs.extend(ss)
                    vias = list(dict.fromkeys(vias + vs))
                return legs, segs, vias, esc_segs
            else:
                target_ref = "U2" if (short in LANE0 or short in LANE1) else "U3"
                dst_pts = self._pad_endpoints(short, target_ref, allowed)
                p1 = self._astar(
                    u1_pts, dst_pts, allowed, allow_soft=allow_soft, soft_penalty=soft_penalty,
                    via_cost=vc, layer_bias=lb, guide_cells=guide_cells, max_expansions=max_expansions,
                )
                if p1 is None:
                    return None
                p1 = self._prepend_append_dogbones(short, "U1", target_ref, p1)
                s1, v1 = self._path_to_segs_vias(p1)
                return [p1], s1, v1, esc_segs
        finally:
            if was_res and short not in self.routed:
                self._set_reserved(short, True)
            self._toggle_net_pads(short, +1)

    def _net_has_overlap(self, short: str) -> bool:
        """Check whether `short` conflicts with any OTHER routed DRAM net (fast grid check)."""
        r = self.routed[short]
        self._stamp_route_dyn(r["esc_segs"] + r["segs"], r["vias"], -1)
        hit = False
        try:
            for leg in r["legs"]:
                for li, ix, iy in leg:
                    if self.dyn_trk[li, iy, ix]:
                        hit = True
                        break
                if hit:
                    break
            if not hit:
                for vx, vy in r["vias"]:
                    ix, iy = xy_to_grid(vx, vy)
                    if self.dyn_via[iy, ix]:
                        hit = True
                        break
        finally:
            self._stamp_route_dyn(r["esc_segs"] + r["segs"], r["vias"], +1)
        return hit

    def route_all(self, max_rounds: int = 25) -> tuple[int, list[str]]:
        """PathFinder negotiated-congestion multi-layer router."""
        t0 = time.time()
        rng = random.Random(42)
        pair_map = {n: p for p, n in PAIRS}
        # Route CLK1 first, then fly-by ADDR/CMD/CTRL (on In2.Cu!), then DQS pairs, then lanes 2/3, then lanes 0/1!
        order = (
            CLK_NETS
            + ["DRAM_DQS0_P", "DRAM_DQS0_N", "DRAM_DQS1_P", "DRAM_DQS1_N"]
            + ["DRAM_DQS2_P", "DRAM_DQS2_N", "DRAM_DQS3_P", "DRAM_DQS3_N"]
            + ADDR_CMD
            + CTRL_NETS
            + [n for n in LANE2 + LANE3 if n not in OUTER_ONLY_NETS]
            + [n for n in LANE0 + LANE1 if n not in OUTER_ONLY_NETS]
            + RESET_NETS
        )
        order = [n for n in order if n in self.short_to_full]

        # Step 0: Route CLK1_P and CLK1_N first strictly clean so the clock fly-by stays short (<= 48 mm)
        pinned = set()
        for short in CLK_NETS:
            if short not in self.short_to_full:
                continue
            res = self._route_single_net(short, allow_soft=False, guide_from=pair_map.get(short), max_expansions=400_000)
            if res is not None:
                self._commit_net(short, *res)
                pinned.add(short)

        # Direct strict greedy pass first (with all unrouted dogbones cleanly reserved!)
        todo = []
        for short in order:
            if short in pinned:
                continue
            res = self._route_single_net(
                short, allow_soft=False, guide_from=pair_map.get(short), max_expansions=450_000
            )
            if res is not None:
                self._commit_net(short, *res)
            else:
                todo.append(short)
        print(
            f"Strict pass 0: routed={len(self.routed)}/{len(order)} pending={len(todo)} "
            f"{todo[:10]} ({time.time() - t0:.1f}s, numba={HAS_NUMBA})",
            flush=True,
        )

        def _victims_of(cand_legs: list[list], cand_vias: list[tuple]) -> list[str]:
            """Find which currently committed nets overlap the given soft-routed candidate."""
            pts_by_l: dict[int, set[tuple[int, int]]] = {0: set(), 1: set(), 2: set()}
            for lg in cand_legs:
                for li, ix, iy in lg:
                    pts_by_l[li].add((ix, iy))
            v_cells = {xy_to_grid(vx, vy) for vx, vy in cand_vias}
            # Test each committed net by unstamping it and seeing if any overlap disappears
            victims = []
            for other in list(self.routed):
                if other in pinned:
                    continue
                r = self.routed[other]
                # Fast bbox pre-check on segments/vias
                hit = False
                for li, x1, y1, x2, y2, w in r["esc_segs"] + r["segs"]:
                    if not pts_by_l[li]:
                        continue
                    minx, maxx = int(math.floor((min(x1, x2) - 0.3 - X0) / STEP)), int(math.ceil((max(x1, x2) + 0.3 - X0) / STEP))
                    miny, maxy = int(math.floor((min(y1, y2) - 0.3 - Y0) / STEP)), int(math.ceil((max(y1, y2) + 0.3 - Y0) / STEP))
                    for ix, iy in pts_by_l[li]:
                        if minx <= ix <= maxx and miny <= iy <= maxy:
                            hit = True
                            break
                    if hit:
                        break
                if not hit and v_cells:
                    for vx, vy in r["vias"]:
                        vix, viy = xy_to_grid(vx, vy)
                        if any((ix - vix) ** 2 + (iy - viy) ** 2 <= 40 for ix, iy in v_cells):
                            hit = True
                            break
                if hit:
                    # Exact verification by unstamping `other`
                    before_ov = sum(1 for li, s in pts_by_l.items() for ix, iy in s if self.dyn_trk[li, iy, ix] > 0)
                    before_ov += sum(1 for ix, iy in v_cells if self.dyn_via[iy, ix] > 0)
                    self._stamp_route_dyn(r["esc_segs"] + r["segs"], r["vias"], -1)
                    after_ov = sum(1 for li, s in pts_by_l.items() for ix, iy in s if self.dyn_trk[li, iy, ix] > 0)
                    after_ov += sum(1 for ix, iy in v_cells if self.dyn_via[iy, ix] > 0)
                    self._stamp_route_dyn(r["esc_segs"] + r["segs"], r["vias"], +1)
                    if after_ov < before_ov:
                        victims.append(other)
            return victims

        # Greedy strict + minimal-victim rip-up loop
        pending = list(todo)
        for rr in range(20):
            if not pending:
                break
            next_pending = []
            for short in pending:
                res = self._route_single_net(
                    short, allow_soft=False, guide_from=pair_map.get(short), max_expansions=500_000
                )
                if res is not None:
                    self._commit_net(short, *res)
                    continue
                # Blocked: soft-route with high penalty to find minimal victims
                sres = self._route_single_net(
                    short, allow_soft=True, soft_penalty=4.0 + 1.5 * rr,
                    guide_from=pair_map.get(short), max_expansions=400_000,
                )
                if sres is None:
                    next_pending.append(short)
                    continue
                s_legs, s_segs, s_vias, _ = sres
                vics = _victims_of(s_legs, s_vias)
                if not vics or len(vics) > 6:
                    next_pending.append(short)
                    continue
                # Rip victims, bump history on conflict zone, route `short` strictly, re-queue victims
                saved_vics = {v: self.routed[v] for v in vics}
                for v in vics:
                    self._uncommit_net(v)
                res_s = self._route_single_net(
                    short, allow_soft=False, guide_from=pair_map.get(short), max_expansions=500_000
                )
                if res_s is not None:
                    self._commit_net(short, *res_s)
                    for v in vics:
                        rv = self._route_single_net(
                            v, allow_soft=False, guide_from=pair_map.get(v), max_expansions=500_000
                        )
                        if rv is not None:
                            self._commit_net(v, *rv)
                        else:
                            next_pending.append(v)
                else:
                    # Restore victims if short still couldn't route strictly
                    for v, vr in saved_vics.items():
                        self._commit_net(v, vr["legs"], vr["segs"], vr["vias"], vr["esc_segs"])
                    next_pending.append(short)
            pending = list(dict.fromkeys(next_pending))
            rng.shuffle(pending)
            print(
                f"Strict RR {rr+1:2d}: routed={len(self.routed)}/{len(order)} pending={len(pending)} "
                f"{pending[:8]} ({time.time()-t0:.1f}s)",
                flush=True,
            )

        conflicts = [n for n in order if n in self.routed and self._net_has_overlap(n)]
        unrouted = [n for n in order if n not in self.routed]
        return len(self.routed), unrouted + conflicts

        return len(self.routed), unrouted + conflicts

    # ----------------------------------------------------------------------- exact length model
    def measure_leg_length(self, leg: list[tuple[int, int, int]]) -> float:
        total = 0.0
        for (l1, x1, y1), (l2, x2, y2) in zip(leg, leg[1:]):
            if l1 != l2:
                total += abs(self.z_map[LAYERS[l2]] - self.z_map[LAYERS[l1]])
            else:
                total += math.hypot(x2 - x1, y2 - y1) * STEP
        return total

    def net_lengths(self) -> dict[tuple[str, str], float]:
        out = {}
        for short, r in self.routed.items():
            legs = r["legs"]
            esc_extra = self.u1_bcu_escapes[short][3] if short in self.u1_bcu_escapes else 0.0
            if short in FLYBY_NETS:
                l1 = esc_extra + self.measure_leg_length(legs[0])
                join_pt = legs[1][0]
                prefix = l1
                if join_pt in legs[0]:
                    idx = legs[0].index(join_pt)
                    prefix = esc_extra + self.measure_leg_length(legs[0][: idx + 1])
                l2 = self.measure_leg_length(legs[1])
                out[(short, "U2")] = l1
                out[(short, "U3")] = prefix + l2
            else:
                dref = "U2" if (short in LANE0 or short in LANE1) else "U3"
                out[(short, dref)] = esc_extra + self.measure_leg_length(legs[0])
        return out

    # ----------------------------------------------------------------------- length tuning
    def _try_meander_leg(self, short: str, leg_idx: int, deficit: float) -> float:
        if deficit <= 0.05:
            return deficit
        r = self.routed[short]
        saved_legs = [list(lg) for lg in r["legs"]]
        esc_segs = r["esc_segs"]
        self._uncommit_net(short)
        self._set_reserved(short, False)
        self._toggle_net_pads(short, -1)

        try:
            leg = list(saved_legs[leg_idx])
            other_segs, other_vias = [], []
            for oi, olg in enumerate(saved_legs):
                if oi != leg_idx:
                    osg, ovs = self._path_to_segs_vias(olg)
                    other_segs.extend(osg)
                    other_vias.extend(ovs)
            if other_segs or other_vias:
                self._stamp_route_dyn(other_segs, other_vias, +1)

            try:
                for _pass in range(80):
                    if deficit <= 0.04:
                        break
                    i = 0
                    best_cand = None
                    while i < len(leg) - 5:
                        li0, x0, y0 = leg[i]
                        li1, x1, y1 = leg[i + 1]
                        dx, dy = x1 - x0, y1 - y0
                        if li0 != li1 or (dx != 0 and dy != 0) or (dx == 0 and dy == 0):
                            i += 1
                            continue
                        j = i + 1
                        while j < len(leg) - 1:
                            la, xa, ya = leg[j]
                            lb, xb, yb = leg[j + 1]
                            if la != li0 or lb != li0 or (xb - xa, yb - ya) != (dx, dy):
                                break
                            j += 1
                        if j - i >= 6:
                            for sign in (1, -1):
                                nx, ny = (-dy * sign, dx * sign)
                                for k in range(i + 1, j - 4, 2):
                                    _, px0, py0 = leg[k]
                                    if self.in_bga[py0, px0]:
                                        continue
                                    bw = 3
                                    if k + bw >= j:
                                        continue
                                    h_need = int(round(deficit / (2.0 * STEP)))
                                    h_max = min(22, max(2, h_need))
                                    best_h = 0
                                    for h in range(2, h_max + 1):
                                        sub = []
                                        ok = True
                                        for s in range(1, h + 1):
                                            sub.append((li0, px0 + nx * s, py0 + ny * s))
                                        for s in range(1, bw + 1):
                                            sub.append((li0, px0 + nx * h + dx * s, py0 + ny * h + dy * s))
                                        for s in range(h - 1, 0, -1):
                                            sub.append((li0, px0 + nx * s + dx * bw, py0 + ny * s + dy * bw))
                                        for _, cx, cy in sub:
                                            if cx < 2 or cx >= NX - 2 or cy < 2 or cy >= NY - 2:
                                                ok = False
                                                break
                                            if self.in_bga[cy, cx]:
                                                ok = False
                                                break
                                            if self.fixed_trk[li0, cy, cx] or self.dyn_trk[li0, cy, cx]:
                                                ok = False
                                                break
                                        if not ok:
                                            break
                                        own_ok = True
                                        for m, (ml, mx, my) in enumerate(leg):
                                            if ml != li0 or (k - 1 <= m <= k + bw + 1):
                                                continue
                                            for _, cx, cy in sub:
                                                if abs(cx - mx) <= 2 and abs(cy - my) <= 2:
                                                    if (cx - mx) ** 2 + (cy - my) ** 2 < 4:
                                                        own_ok = False
                                                        break
                                            if not own_ok:
                                                break
                                        if not own_ok:
                                            break
                                        best_h = h
                                    if best_h >= 2:
                                        added = 2.0 * best_h * STEP
                                        overshoot = max(0.0, added - deficit)
                                        if overshoot <= 0.12:
                                            sub = (
                                                [(li0, px0 + nx * s, py0 + ny * s) for s in range(1, best_h + 1)]
                                                + [(li0, px0 + nx * best_h + dx * s, py0 + ny * best_h + dy * s) for s in range(1, bw + 1)]
                                                + [(li0, px0 + nx * s + dx * bw, py0 + ny * s + dy * bw) for s in range(best_h - 1, 0, -1)]
                                            )
                                            score = added - 3.0 * overshoot
                                            if best_cand is None or score > best_cand[0]:
                                                best_cand = (score, k, k + bw, sub, added)
                        i = j

                    if best_cand is None:
                        break
                    _, ks, ke, sub, added = best_cand
                    leg = leg[: ks + 1] + sub + leg[ke:]
                    deficit -= added
                saved_legs[leg_idx] = leg
            finally:
                if other_segs or other_vias:
                    self._stamp_route_dyn(other_segs, other_vias, -1)
        finally:
            if was_res and short not in self.routed:
                self._set_reserved(short, True)
            self._toggle_net_pads(short, +1)

        all_segs, all_vias = [], []
        for lg in saved_legs:
            sg, vs = self._path_to_segs_vias(lg)
            all_segs.extend(sg)
            all_vias.extend(vs)
        self._commit_net(short, saved_legs, all_segs, list(dict.fromkeys(all_vias)), esc_segs)
        return deficit

    def _try_detour_leg(self, short: str, leg_idx: int, deficit: float) -> float:
        if deficit <= 0.6:
            return deficit
        r = self.routed[short]
        saved_legs = [list(lg) for lg in r["legs"]]
        esc_segs = r["esc_segs"]
        leg = saved_legs[leg_idx]
        src, dst = leg[0], leg[-1]
        cur_len = self.measure_leg_length(leg)
        target_len = cur_len + deficit
        allowed = (L_B, L_F) if short in OUTER_ONLY_NETS else (L_B, L_F, L_I2)

        self._uncommit_net(short)
        self._set_reserved(short, False)
        self._toggle_net_pads(short, -1)

        other_segs, other_vias = [], []
        for oi, olg in enumerate(saved_legs):
            if oi != leg_idx:
                osg, ovs = self._path_to_segs_vias(olg)
                other_segs.extend(osg)
                other_vias.extend(ovs)
        if other_segs or other_vias:
            self._stamp_route_dyn(other_segs, other_vias, +1)

        best_leg = None
        best_err = deficit
        try:
            mx = (src[1] + dst[1]) // 2
            my = (src[2] + dst[2]) // 2
            vx, vy = dst[1] - src[1], dst[2] - src[2]
            vn = math.hypot(vx, vy) or 1.0
            nx, ny = -vy / vn, vx / vn
            for d_mm in [deficit * 0.55, deficit * 0.72, deficit * 0.90, deficit * 0.40]:
                for sign in (1, -1):
                    wx = int(round(mx + nx * sign * (d_mm / STEP)))
                    wy = int(round(my + ny * sign * (d_mm / STEP)))
                    if wx < 4 or wx >= NX - 4 or wy < 4 or wy >= NY - 4:
                        continue
                    for wl in allowed:
                        if self.fixed_trk[wl, wy, wx] or self.dyn_trk[wl, wy, wx] or self.in_bga[wy, wx]:
                            continue
                        p_a = self._astar([src], [(wl, wx, wy)], allowed, allow_soft=False, max_expansions=60_000)
                        if p_a is None:
                            continue
                        sa, va = self._path_to_segs_vias(p_a[:-4] if len(p_a) > 6 else [])
                        self._stamp_route_dyn(sa, va, +1)
                        p_b = self._astar([(wl, wx, wy)], [dst], allowed, allow_soft=False, max_expansions=60_000)
                        self._stamp_route_dyn(sa, va, -1)
                        if p_b is None:
                            continue
                        cand = p_a + p_b[1:]
                        clen = self.measure_leg_length(cand)
                        if cur_len + 0.4 < clen <= target_len + 0.15:
                            err = target_len - clen
                            if err < best_err:
                                best_err = err
                                best_leg = cand
                                if err <= 0.35:
                                    break
                    if best_err <= 0.35:
                        break
                if best_err <= 0.35:
                    break
        finally:
            if other_segs or other_vias:
                self._stamp_route_dyn(other_segs, other_vias, -1)
            self._toggle_u1_escape(short, +1)
            self._toggle_net_dogbones(short, +1)
            self._toggle_net_pads(short, +1)

        if best_leg is not None:
            saved_legs[leg_idx] = best_leg
            deficit = best_err

        all_segs, all_vias = [], []
        for lg in saved_legs:
            sg, vs = self._path_to_segs_vias(lg)
            all_segs.extend(sg)
            all_vias.extend(vs)
        self._commit_net(short, saved_legs, all_segs, list(dict.fromkeys(all_vias)), esc_segs)
        return deficit

    def tune_lengths(self) -> None:
        def _tune_one(short: str, leg_idx: int, target_total: float, dram_ref: str) -> None:
            lens = self.net_lengths()
            cur = lens.get((short, dram_ref))
            if cur is None:
                return
            deficit = target_total - cur
            if deficit <= 0.05:
                return
            if deficit > 1.5:
                deficit = self._try_detour_leg(short, leg_idx, deficit)
            if deficit > 0.05:
                self._try_meander_leg(short, leg_idx, deficit)

        for _lname, nets, dref in [
            ("lane0", LANE0, "U2"), ("lane1", LANE1, "U2"),
            ("lane2", LANE2, "U3"), ("lane3", LANE3, "U3"),
        ]:
            lens = self.net_lengths()
            vals = [lens[(n, dref)] for n in nets if (n, dref) in lens]
            if not vals:
                continue
            tgt = max(vals) + 0.10
            for n in sorted(nets, key=lambda x: lens.get((x, dref), 999.0)):
                _tune_one(n, 0, tgt, dref)

        lens = self.net_lengths()
        u2_ac = [lens[(n, "U2")] for n in ADDR_CMD + CTRL_NETS if (n, "U2") in lens]
        u2_clk = [lens[(n, "U2")] for n in CLK_NETS if (n, "U2") in lens]
        u2_lanes = [lens[(n, "U2")] for n in LANE0 + LANE1 if (n, "U2") in lens]
        if u2_clk:
            ac_u2_tgt = max(u2_ac) + 0.10 if u2_ac else max(u2_clk)
            clk_u2_tgt = max(max(u2_clk) + 0.05, max(u2_lanes) + 0.20 if u2_lanes else 0.0, ac_u2_tgt + 0.25)
            for n in CLK_NETS:
                _tune_one(n, 0, clk_u2_tgt, "U2")
            lens = self.net_lengths()
            clk_u2_min = min(lens[(n, "U2")] for n in CLK_NETS if (n, "U2") in lens)
            ac_u2_tgt = min(clk_u2_min - 0.15, max(ac_u2_tgt, clk_u2_min - 0.35))
            for n in sorted(ADDR_CMD + CTRL_NETS, key=lambda x: lens.get((x, "U2"), 999.0)):
                _tune_one(n, 0, ac_u2_tgt, "U2")

        lens = self.net_lengths()
        u3_ac = [lens[(n, "U3")] for n in ADDR_CMD + CTRL_NETS if (n, "U3") in lens]
        u3_clk = [lens[(n, "U3")] for n in CLK_NETS if (n, "U3") in lens]
        u3_lanes = [lens[(n, "U3")] for n in LANE2 + LANE3 if (n, "U3") in lens]
        if u3_clk:
            ac_u3_tgt = max(u3_ac) + 0.10 if u3_ac else max(u3_clk)
            clk_u3_tgt = min(
                CLK_MAX_MM,
                max(max(u3_clk) + 0.05, max(u3_lanes) + 0.20 if u3_lanes else 0.0, ac_u3_tgt + 0.25),
            )
            for n in CLK_NETS:
                _tune_one(n, 1, clk_u3_tgt, "U3")
            lens = self.net_lengths()
            clk_u3_min = min(lens[(n, "U3")] for n in CLK_NETS if (n, "U3") in lens)
            ac_u3_tgt = min(clk_u3_min - 0.15, max(ac_u3_tgt, clk_u3_min - 0.35))
            for n in sorted(ADDR_CMD + CTRL_NETS, key=lambda x: lens.get((x, "U3"), 999.0)):
                _tune_one(n, 1, ac_u3_tgt, "U3")

    # ----------------------------------------------------------------------- write back
    def write_to_board(self, out_path: str) -> None:
        ntrks = nvias = 0
        for short, r in self.routed.items():
            full = self.short_to_full[short]
            net = self.board.FindNet(full)
            for li, x1, y1, x2, y2, w in r["esc_segs"] + r["segs"]:
                if math.hypot(x2 - x1, y2 - y1) < 1e-4:
                    continue
                tr = pcbnew.PCB_TRACK(self.board)
                tr.SetLayer(LAYERS[li])
                tr.SetStart(pcbnew.VECTOR2I(from_mm(x1), from_mm(y1)))
                tr.SetEnd(pcbnew.VECTOR2I(from_mm(x2), from_mm(y2)))
                tr.SetWidth(from_mm(w))
                tr.SetNet(net)
                self.board.Add(tr)
                ntrks += 1
            for vx, vy in r["vias"]:
                v = pcbnew.PCB_VIA(self.board)
                v.SetPosition(pcbnew.VECTOR2I(from_mm(vx), from_mm(vy)))
                v.SetViaType(pcbnew.VIATYPE_THROUGH)
                v.SetWidth(from_mm(VIA_DIA))
                v.SetDrill(from_mm(VIA_DRILL))
                v.SetFrontTentingMode(pcbnew.TENTING_MODE_TENTED)
                v.SetBackTentingMode(pcbnew.TENTING_MODE_TENTED)
                v.SetNet(net)
                self.board.Add(v)
                nvias += 1
        pcbnew.SaveBoard(out_path, self.board, True)
        print(f"Wrote {ntrks} tracks and {nvias} vias to {out_path}", flush=True)

    def print_length_summary(self) -> None:
        lens = self.net_lengths()
        for label, nets, dref, tol in [
            ("CLK1 @ U2", CLK_NETS, "U2", 5 * MIL),
            ("CLK1 @ U3", CLK_NETS, "U3", 5 * MIL),
            ("LANE0 @ U2", LANE0, "U2", 25 * MIL),
            ("LANE1 @ U2", LANE1, "U2", 25 * MIL),
            ("LANE2 @ U3", LANE2, "U3", 25 * MIL),
            ("LANE3 @ U3", LANE3, "U3", 25 * MIL),
            ("ADDR/CMD @ U2", ADDR_CMD, "U2", 25 * MIL),
            ("ADDR/CMD @ U3", ADDR_CMD, "U3", 25 * MIL),
            ("CTRL @ U2", CTRL_NETS, "U2", 50 * MIL),
            ("CTRL @ U3", CTRL_NETS, "U3", 50 * MIL),
        ]:
            vals = [(n, lens[(n, dref)]) for n in nets if (n, dref) in lens]
            if not vals:
                print(f"  {label:14s}: UNROUTED")
                continue
            lo = min(vals, key=lambda x: x[1])
            hi = max(vals, key=lambda x: x[1])
            sp = hi[1] - lo[1]
            ok = "PASS" if sp <= tol + 1e-6 else "FAIL"
            print(
                f"  {label:14s}: {len(vals):2d}/{len(nets):2d} min={lo[1]:6.3f} ({lo[0][5:]}) "
                f"max={hi[1]:6.3f} ({hi[0][5:]}) spread={sp:5.3f}mm ({sp/MIL:4.1f}mil) {ok}"
            )


def main() -> int:
    ap = argparse.ArgumentParser(description="Guided DDR3 fly-by + length-matching router")
    ap.add_argument("board", help="Path to rex.kicad_pcb")
    ap.add_argument("--out", help="Output PCB path (default: overwrite input)")
    ap.add_argument("--no-tune", action="store_true", help="Skip length matching pass")
    ap.add_argument("--rounds", type=int, default=25, help="Max PathFinder negotiation rounds")
    args = ap.parse_args()

    out_path = args.out or args.board
    router = DdrRouter(args.board)
    _routed_n, bad = router.route_all(max_rounds=args.rounds)
    print("\n--- Pre-tuning lengths ---")
    router.print_length_summary()
    if not args.no_tune:
        print("\n--- Running length tuning ---")
        router.tune_lengths()
        print("\n--- Post-tuning lengths ---")
        router.print_length_summary()
    router.write_to_board(out_path)
    return 0 if not bad else 1


if __name__ == "__main__":
    raise SystemExit(main())
