"""Spike: max-flow escape capacity of U1's DRAM balls (node-capacity-1 grid at track pitch).

  kpy.sh escape_flow.py BOARD [LAYERS]      LAYERS e.g. B,I  or  B,I,F  (default B,I,F)

Each DRAM net is a source (its ball on B.Cu + its router dog-bone via on every allowed layer); the sink is the ring
0.3..0.6 mm outside U1's courtyard. Grid pitch 0.17 mm = 0.076 track + 0.094 gap (JLC 0.09 min), cells blocked when
closer than 0.09 + 0.038 mm to foreign copper (pads, vias, non-DRAM tracks, other nets' dog-bones). Max flow = the
most DRAM nets that can leave U1 at once on those layers (an upper bound for any router under these rules).
"""
import importlib.util
import sys

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import maximum_flow

board_path = sys.argv[1]
lay_arg = (sys.argv[2] if len(sys.argv) > 2 else 'B,I,F').split(',')
spec = importlib.util.spec_from_file_location('rs', '/home/j/.hermes/cache/scratch/imx6spike/route_spike.py')
rs = importlib.util.module_from_spec(spec)
argv = sys.argv
sys.argv = ['x', board_path]
spec.loader.exec_module(rs)
sys.argv = argv
import pcbnew

r = rs.DdrRouter(board_path)
b = r.board
u1 = b.FindFootprintByReference('U1')
cb = u1.GetCourtyard(pcbnew.B_CrtYd).BBox()
cx0, cy0, cx1, cy1 = cb.GetX() / 1e6, cb.GetY() / 1e6, cb.GetRight() / 1e6, cb.GetBottom() / 1e6
import os
P = float(os.environ.get("PITCH", "0.17"))
OFF = float(os.environ.get("OFF", "0"))
X0, X1, Y0, Y1 = cx0 - 0.7 + OFF, cx1 + 0.7, cy0 - 0.7 + OFF, cy1 + 0.7
nx, ny = int((X1 - X0) / P) + 1, int((Y1 - Y0) / P) + 1
xs = X0 + np.arange(nx) * P
ys = Y0 + np.arange(ny) * P
GX, GY = np.meshgrid(xs, ys)
LID = {'B': pcbnew.B_Cu, 'I': pcbnew.In2_Cu, 'F': pcbnew.F_Cu}
layers = [LID[k] for k in lay_arg]
CLR = 0.09 + 0.038
blocked = np.zeros((len(layers), ny, nx), dtype=bool)


def block_disk(li, x, y, rad):
    blocked[li] |= (GX - x) ** 2 + (GY - y) ** 2 < (rad + CLR) ** 2


def block_box(li, x0, y0, x1, y1):
    dx = np.maximum(np.maximum(x0 - GX, 0), GX - x1)
    dy = np.maximum(np.maximum(y0 - GY, 0), GY - y1)
    blocked[li] |= dx * dx + dy * dy < CLR ** 2


def block_seg(li, x1, y1, x2, y2, hw):
    vx, vy = x2 - x1, y2 - y1
    L2 = vx * vx + vy * vy or 1e-12
    t = np.clip(((GX - x1) * vx + (GY - y1) * vy) / L2, 0, 1)
    d2 = (GX - x1 - t * vx) ** 2 + (GY - y1 - t * vy) ** 2
    blocked[li] |= d2 < (hw + CLR) ** 2


near = lambda x, y: X0 - 1 < x < X1 + 1 and Y0 - 1 < y < Y1 + 1
dram_full = r.full_dram_set
src_pts = {}  # short -> [(li, x, y, rad)]
for fp in b.GetFootprints():
    for p in fp.Pads():
        x, y = p.GetX() / 1e6, p.GetY() / 1e6
        if not near(x, y):
            continue
        nn = p.GetNetname()
        short = nn.split('/')[-1]
        bb = p.GetBoundingBox()
        w, h = bb.GetWidth() / 1e6, bb.GetHeight() / 1e6
        through = min(p.GetDrillSize().x, p.GetDrillSize().y) > 0
        for li, lid in enumerate(layers):
            if through or p.IsOnLayer(lid):
                if fp.GetReference() == 'U1' and nn in dram_full:
                    src_pts.setdefault(short, []).append((li, x, y, w / 2))
                if p.GetShape() == pcbnew.PAD_SHAPE_CIRCLE:
                    block_disk(li, x, y, w / 2)
                else:
                    block_box(li, x - w / 2, y - h / 2, x + w / 2, y + h / 2)
for t in b.GetTracks():
    if t.GetNetname() in dram_full:
        continue
    if t.Type() == pcbnew.PCB_VIA_T:
        x, y = t.GetX() / 1e6, t.GetY() / 1e6
        if near(x, y):
            for li in range(len(layers)):
                block_disk(li, x, y, t.GetWidth(pcbnew.F_Cu) / 2e6)
    elif t.GetLayer() in layers:
        li = layers.index(t.GetLayer())
        block_seg(li, t.GetStart().x / 1e6, t.GetStart().y / 1e6, t.GetEnd().x / 1e6, t.GetEnd().y / 1e6,
                  t.GetWidth() / 2e6)
# router dog-bones of U1 DRAM balls: via on all layers (obstacle for others, source for own)
for (short, ref), (vx, vy, bx, by) in r.dogbones.items():
    if ref != 'U1':
        continue
    for li in range(len(layers)):
        block_disk(li, vx, vy, 0.20)
        src_pts.setdefault(short, []).append((li, vx, vy, 0.20))
    if 'B' in lay_arg:
        li = lay_arg.index('B')
        block_seg(li, bx, by, vx, vy, 0.038)
        src_pts[short].append((li, (bx + vx) / 2, (by + vy) / 2, 0.29))

free = ~blocked
L = len(layers)
N = L * ny * nx
idx = lambda li, iy, ix: (li * ny + iy) * nx + ix
S, T = 2 * N, 2 * N + 1
nets = sorted(src_pts)
net_node = {n: 2 * N + 2 + k for k, n in enumerate(nets)}
V = 2 * N + 2 + len(nets)
rows, cols, caps = [], [], []


def edge(a, c, cap):
    rows.append(a)
    cols.append(c)
    caps.append(cap)


BIG = 1000
for li in range(L):
    for iy in range(ny):
        for ix in range(nx):
            if not free[li, iy, ix]:
                continue
            n = idx(li, iy, ix)
            edge(2 * n, 2 * n + 1, 1)  # node capacity 1
            for dy, dx in ((0, 1), (1, 0), (0, -1), (-1, 0)):
                jy, jx = iy + dy, ix + dx
                if 0 <= jy < ny and 0 <= jx < nx and free[li, jy, jx]:
                    edge(2 * n + 1, 2 * idx(li, jy, jx), 1)
            x, y = xs[ix], ys[iy]
            dxo = max(cx0 - x, x - cx1, 0)
            dyo = max(cy0 - y, y - cy1, 0)
            if 0.3 <= max(dxo, dyo) <= 0.6:
                edge(2 * n + 1, T, 1)
attached = {}
for n in nets:
    edge(S, net_node[n], 1)
    k = 0
    for li, x, y, rad in src_pts[n]:
        m = (GX - x) ** 2 + (GY - y) ** 2 < (rad + CLR + 0.13) ** 2
        for iy, ix in zip(*np.nonzero(m & free[li])):
            edge(net_node[n], 2 * idx(li, iy, ix), 1)
            k += 1
    attached[n] = k
G = csr_matrix((np.array(caps, dtype=np.int32), (np.array(rows), np.array(cols))), shape=(V, V))
G.sum_duplicates()
res = maximum_flow(G, S, T)
print(f'layers={lay_arg} grid={nx}x{ny} pitch={P} nets={len(nets)} no_access={[n for n in nets if attached[n] == 0]}')
print(f'MAXFLOW_ESCAPE={res.flow_value}/{len(nets)}')
