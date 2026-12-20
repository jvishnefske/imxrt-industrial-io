"""Through vias beside pads, never in them: the seat search shared by the generator's plane-pad
fan-out (`fanout_plane_pads`, run by gen.board on every generated board) and the post-route
legaliser (`legalise`, tools/via_out_of_pad.py).

A seat is legal when the via, its stub and any track extension clear every foreign item by the
netclass clearance (inside U1's courtyard the BGA rule's), the via hole keeps min_hole_clearance from
foreign tracks and min_hole_to_hole from every hole, the via copper keeps VIA_PAD_GAP from every pad
(a solder-mask web, own net included, so it is never a via in or touching a pad) and everything stays
min_copper_edge_clearance inside the outline.
"""

import fnmatch
import math

from . import board, sexp
from .sexp import Sym, num

VIA_PAD_GAP = 0.1  # via copper to any pad copper (mask web)
MAX_STUB = 2.5  # mm, farthest seat searched from the pad centre
RING_STEP = 0.05
ANGLES = 48
EPS = 1e-6
CELL = 1.0  # spatial index cell, mm


# ---------------------------------------------------------------- geometry
def _pt_seg(p, a, b):
    ax, ay = a
    dx, dy = b[0] - ax, b[1] - ay
    L = dx * dx + dy * dy
    t = 0.0 if L == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L))
    return math.hypot(p[0] - ax - t * dx, p[1] - ay - t * dy)


def _seg_seg(a, b, c, d):
    def orient(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    o1, o2, o3, o4 = orient(a, b, c), orient(a, b, d), orient(c, d, a), orient(c, d, b)
    if (o1 > 0) != (o2 > 0) and (o3 > 0) != (o4 > 0) and o1 and o2 and o3 and o4:
        return 0.0
    return min(_pt_seg(a, c, d), _pt_seg(b, c, d), _pt_seg(c, a, b), _pt_seg(d, a, b))


def _in_poly(p, poly):
    c = False
    for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]):
        if (y0 > p[1]) != (y1 > p[1]) and p[0] < x0 + (p[1] - y0) * (x1 - x0) / (y1 - y0):
            c = not c
    return c


class Shape:
    """A copper shape: a capsule (segment a-b of half-width r; a point when a == b) or a convex
    polygon (rect / roundrect pads, taken as their rectangle) of extra half-width r."""

    def __init__(self, a=None, b=None, r=0.0, poly=None):
        self.a, self.b, self.r, self.poly = a, b if b is not None else a, r, poly

    def bbox(self):
        pts = self.poly if self.poly else [self.a, self.b]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        return min(xs) - self.r, min(ys) - self.r, max(xs) + self.r, max(ys) + self.r


def gap(s, t):
    """Edge-to-edge distance of two shapes (<= 0 when they touch or overlap)."""
    if s.poly and t.poly:
        if any(_in_poly(p, t.poly) for p in s.poly) or any(_in_poly(p, s.poly) for p in t.poly):
            return -1.0
        d = min(
            _seg_seg(a, b, c, e)
            for a, b in zip(s.poly, s.poly[1:] + s.poly[:1])
            for c, e in zip(t.poly, t.poly[1:] + t.poly[:1])
        )
        return d - s.r - t.r
    if t.poly:
        s, t = t, s
    if s.poly:  # polygon vs capsule
        if _in_poly(t.a, s.poly) or _in_poly(t.b, s.poly):
            return -1.0
        d = min(_seg_seg(a, b, t.a, t.b) for a, b in zip(s.poly, s.poly[1:] + s.poly[:1]))
        return d - s.r - t.r
    return _seg_seg(s.a, s.b, t.a, t.b) - s.r - t.r


# ---------------------------------------------------------------- board model
class Item:
    __slots__ = ("kind", "net", "layers", "shape", "hole", "ref", "pad", "node")

    def __init__(self, kind, net, layers, shape, hole=None, ref=None, pad=None, node=None):
        self.kind, self.net, self.layers, self.shape = kind, net, set(layers), shape
        self.hole, self.ref, self.pad, self.node = hole, ref, pad, node


class Index:
    def __init__(self):
        self.cells = {}

    def _keys(self, bb):
        for i in range(math.floor(bb[0] / CELL), math.floor(bb[2] / CELL) + 1):
            for j in range(math.floor(bb[1] / CELL), math.floor(bb[3] / CELL) + 1):
                yield i, j

    def add(self, it):
        for k in self._keys(it.shape.bbox()):
            self.cells.setdefault(k, []).append(it)

    def remove(self, it):
        for k in self._keys(it.shape.bbox()):
            lst = self.cells.get(k, [])
            if it in lst:
                lst.remove(it)

    def near(self, bb, grow):
        seen = set()
        for k in self._keys((bb[0] - grow, bb[1] - grow, bb[2] + grow, bb[3] + grow)):
            for it in self.cells.get(k, ()):
                if id(it) not in seen:
                    seen.add(id(it))
                    yield it


def _netclass_of():
    pj = board.project_json()
    cls = {c["name"]: c for c in pj["net_settings"]["classes"]}
    pats = [(p["pattern"], p["netclass"]) for p in pj["net_settings"]["netclass_patterns"]]

    def of(net):
        for pat, c in pats:
            if fnmatch.fnmatchcase(net or "", pat):
                return cls[c]
        return cls["Default"]

    return of


COPPER = list(board.COPPER)


def _layers(spec):
    out = set()
    for s in spec:
        s = str(s)
        if s == "*.Cu":
            out.update(COPPER)
        elif s == "F&B.Cu":
            out.update(("F.Cu", "B.Cu"))
        elif s.endswith(".Cu"):
            out.add(s)
    return out


def load(tree):
    names = {n[1]: n[2] for n in sexp.find(tree, "net")}

    def net_of(node):
        n = sexp.find1(node, "net")
        if n is None:
            return ""
        return n[2] if len(n) > 2 else names.get(n[1], str(n[1]))

    items = []
    u1 = None
    for f in sexp.find(tree, "footprint"):
        ref = next((p[2] for p in sexp.find(f, "property") if p[1] == "Reference"), "?")
        at = sexp.find1(f, "at")
        fx, fy = float(at[1]), float(at[2])
        frot = float(at[3]) if len(at) > 3 else 0.0
        if board.is_bga(f[1]):
            hx = max(
                abs(float(sexp.find1(g, "start")[1]))
                for g in sexp.find(f, "fp_rect")
                if sexp.find1(g, "layer")[1] == "F.CrtYd"
            )
            u1 = (fx - hx, fy - hx, fx + hx, fy + hx)
        for p in sexp.find(f, "pad"):
            pa, size = sexp.find1(p, "at"), sexp.find1(p, "size")
            dx, dy = board.rotate_pt(float(pa[1]), float(pa[2]), frot)
            ang = float(pa[3]) if len(pa) > 3 else 0.0
            w, h = float(size[1]), float(size[2])
            cx, cy = fx + dx, fy + dy
            shape_kind = str(p[3])
            if shape_kind == "circle":
                shp = Shape((cx, cy), r=w / 2)
            elif shape_kind == "oval":
                r = min(w, h) / 2
                half = max(w, h) / 2 - r  # the straight part, along the long axis
                ax = board.rotate_pt(-half, 0, ang) if w >= h else board.rotate_pt(0, -half, ang)
                bx = board.rotate_pt(half, 0, ang) if w >= h else board.rotate_pt(0, half, ang)
                shp = Shape((cx + ax[0], cy + ax[1]), (cx + bx[0], cy + bx[1]), r=r)
            else:
                poly = [
                    (cx + q[0], cy + q[1])
                    for q in (
                        board.rotate_pt(sx * w / 2, sy * h / 2, ang)
                        for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))
                    )
                ]
                shp = Shape(poly=poly)
            drill = sexp.find1(p, "drill")
            hole = (
                float(drill[1])
                if drill is not None
                and len(drill) > 1
                and not isinstance(drill[1], list)
                and str(drill[1]) != "oval"
                else None
            )
            items.append(
                Item(
                    "pad",
                    net_of(p),
                    _layers(sexp.find1(p, "layers")[1:]),
                    shp,
                    hole=hole,
                    ref=ref,
                    pad=str(p[1]),
                )
            )
    for t in sexp.find(tree, "segment"):
        a = (float(sexp.find1(t, "start")[1]), float(sexp.find1(t, "start")[2]))
        b = (float(sexp.find1(t, "end")[1]), float(sexp.find1(t, "end")[2]))
        items.append(
            Item(
                "track",
                net_of(t),
                [str(sexp.find1(t, "layer")[1])],
                Shape(a, b, float(sexp.find1(t, "width")[1]) / 2),
                node=t,
            )
        )
    for t in sexp.find(tree, "arc"):
        pts = [(float(sexp.find1(t, k)[1]), float(sexp.find1(t, k)[2])) for k in ("start", "mid", "end")]
        for a, b in zip(pts, pts[1:]):
            items.append(
                Item(
                    "track",
                    net_of(t),
                    [str(sexp.find1(t, "layer")[1])],
                    Shape(a, b, float(sexp.find1(t, "width")[1]) / 2),
                    node=t,
                )
            )
    for v in sexp.find(tree, "via"):
        at = sexp.find1(v, "at")
        c = (float(at[1]), float(at[2]))
        items.append(
            Item(
                "via",
                net_of(v),
                COPPER,
                Shape(c, r=float(sexp.find1(v, "size")[1]) / 2),
                hole=float(sexp.find1(v, "drill")[1]),
                node=v,
            )
        )
    rect = next(r for r in sexp.find(tree, "gr_rect") if sexp.find1(r, "layer")[1] == "Edge.Cuts")
    outline = (
        float(sexp.find1(rect, "start")[1]),
        float(sexp.find1(rect, "start")[2]),
        float(sexp.find1(rect, "end")[1]),
        float(sexp.find1(rect, "end")[2]),
    )
    return items, u1, outline


# ---------------------------------------------------------------- the seat search
class Board:
    """The board's copper in a spatial index, and the legality test for new copper."""

    def __init__(self, tree):
        self.tree = tree
        self.items, self.u1, self.outline = load(tree)
        self.idx = Index()
        for it in self.items:
            self.idx.add(it)
        self.pads = [it for it in self.items if it.kind == "pad"]
        self.nclass = _netclass_of()
        self.added = 0

    def in_u1(self, p):
        return self.u1 is not None and self.u1[0] <= p[0] <= self.u1[2] and self.u1[1] <= p[1] <= self.u1[3]

    def touches_u1(self, shape):
        if self.u1 is None:
            return False
        b = shape.bbox()
        return b[0] <= self.u1[2] and b[2] >= self.u1[0] and b[1] <= self.u1[3] and b[3] >= self.u1[1]

    def clearance(self, n1, n2, a, b):
        """The rule KiCad applies between shapes a and b: the BGA clearance only when BOTH touch
        U1's courtyard (kicad/imx8nano.kicad_dru), the larger netclass clearance otherwise."""
        if self.touches_u1(a) and self.touches_u1(b):
            return board.BGA_FIELD_CLEARANCE
        return max(self.nclass(n1)["clearance"], self.nclass(n2)["clearance"])

    def pads_at(self, p):
        return [
            pd
            for pd in self.idx.near((p[0], p[1], p[0], p[1]), 0.0)
            if pd.kind == "pad" and gap(pd.shape, Shape(p)) <= EPS
        ]

    def legal(self, new, net, skip):
        """new: [(Shape, layers, hole or None)] of one net; skip: items not to test against."""
        R = board.RULES
        edge = R["min_copper_edge_clearance"]
        o = self.outline
        for shp, lays, hole in new:
            bb = shp.bbox()
            if bb[0] < o[0] + edge or bb[1] < o[1] + edge or bb[2] > o[2] - edge or bb[3] > o[3] - edge:
                return False
            for it in self.idx.near(bb, 1.0):
                if it in skip:
                    continue
                shared = lays & it.layers
                if hole is not None and it.kind == "pad" and shared:
                    if gap(shp, it.shape) < VIA_PAD_GAP - EPS:  # mask web, own net included
                        return False
                if it.net != net or not it.net:
                    need = self.clearance(net, it.net, shp, it.shape)
                    if it.kind == "pad" and it.ref in board.PAD_KEEPOUT:
                        need = max(need, board.PAD_KEEPOUT[it.ref])
                    if shared and gap(shp, it.shape) < need - EPS:
                        return False
                    # a foreign (or unplated) hole goes through every layer: the new copper keeps
                    # min_hole_clearance from its drill edge (KiCad "hole_clearance"; the Tag-Connect
                    # alignment holes are the case that found it)
                    if it.kind == "pad" and it.hole is not None and not it.shape.poly:
                        if gap(shp, Shape(it.shape.a, r=it.hole / 2)) < R["min_hole_clearance"] - EPS:
                            return False
                    if hole is not None and it.kind == "track":
                        if gap(Shape(shp.a, r=hole / 2), it.shape) < R["min_hole_clearance"] - EPS:
                            return False
                if hole is not None and it.hole is not None:
                    if math.dist(shp.a, it.shape.a) - hole / 2 - it.hole / 2 < R["min_hole_to_hole"] - EPS:
                        return False
        return True

    def seat(
        self,
        origin,
        pad,
        net,
        r,
        hole,
        stub_layer,
        stub_w,
        ends=(),
        skip=(),
        ok=None,
        start=None,
        prefer=None,
    ):
        """Nearest (p, new copper) for a via of radius r / drill `hole` on `net`, searched on rings
        round `origin`, with a stub from the pad centre on `stub_layer` and an extension of every
        track in `ends` (ending at `origin`) on its own layer. `ok(p)` vetoes a seat (e.g. a plane
        via outside its plane); `prefer` (a unit vector) orders each ring so that direction is
        tried first. None when nothing within MAX_STUB is legal."""
        d = r if start is None else start
        angs = [2 * math.pi * k / ANGLES for k in range(ANGLES)]
        if prefer is not None:
            angs.sort(key=lambda a: -(math.cos(a) * prefer[0] + math.sin(a) * prefer[1]))
        while d <= MAX_STUB + EPS:
            for a in angs:
                p = (origin[0] + d * math.cos(a), origin[1] + d * math.sin(a))
                if ok is not None and not ok(p):
                    continue
                vshape = Shape(p, r=r)
                if any(
                    gap(pd.shape, vshape) < VIA_PAD_GAP - EPS
                    for pd in self.idx.near(vshape.bbox(), 0.5)
                    if pd.kind == "pad"
                ):
                    continue
                new = [(vshape, set(COPPER), hole)]
                if pad is not None:
                    new.append((Shape(pad_center(pad), p, stub_w / 2), {stub_layer}, None))
                for t in ends:
                    lay = next(iter(t.layers))
                    if lay != stub_layer:
                        new.append((Shape(origin, p, float(sexp.find1(t.node, "width")[1]) / 2), {lay}, None))
                if self.legal(new, net, set(skip) | ({pad} if pad else set())):
                    return p, new
            d += RING_STEP
        return None

    def commit(self, net, new, via_node=None, tag="v"):
        """Write `new` copper into the tree and the index. `new[0]` is the via: moved when
        `via_node` is given, created otherwise."""
        vshape, _l, hole = new[0]
        p = vshape.a
        if via_node is None:
            via_node = [
                Sym("via"),
                [Sym("at"), Sym(num(p[0])), Sym(num(p[1]))],
                [Sym("size"), Sym(num(vshape.r * 2))],
                [Sym("drill"), Sym(num(hole))],
                [Sym("layers"), "F.Cu", "B.Cu"],
                self.net_node(net),
                [Sym("uuid"), board.uid(f"{tag}:via:{p}")],
            ]
            self.tree.append(via_node)
        else:
            at = sexp.find1(via_node, "at")
            at[1], at[2] = Sym(num(p[0])), Sym(num(p[1]))
        self.idx.add(Item("via", net, COPPER, Shape(p, r=vshape.r), hole=hole, node=via_node))
        for shp, lays, _h in new[1:]:
            lay = next(iter(lays))
            seg = [
                Sym("segment"),
                [Sym("start"), Sym(num(shp.a[0])), Sym(num(shp.a[1]))],
                [Sym("end"), Sym(num(shp.b[0])), Sym(num(shp.b[1]))],
                [Sym("width"), Sym(num(shp.r * 2))],
                [Sym("layer"), lay],
                self.net_node(net),
                [Sym("uuid"), board.uid(f"{tag}:seg:{lay}:{shp.a}:{shp.b}")],
            ]
            self.tree.append(seg)
            self.idx.add(Item("track", net, [lay], Shape(shp.a, shp.b, shp.r), node=seg))
        self.added += 1
        return via_node

    def net_node(self, net):
        """`(net CODE)` on a board with a net table (the generated KiCad 9 file), `(net "NAME")`
        without one (KiCad 10 saves no table)."""
        for n in sexp.find(self.tree, "net"):
            if len(n) > 2 and n[2] == net:
                return [Sym("net"), Sym(str(n[1]))]
        return [Sym("net"), net]


# ---------------------------------------------------------------- the legaliser
def legalise(tree):
    """Move every via out of its pad, in place on `tree`. Returns a report dict."""
    bd = Board(tree)
    report = {"in_pad": 0, "moved": 0, "removed": [], "max_stub": 0.0}
    for via in [it for it in bd.items if it.kind == "via"]:
        c = via.shape.a
        hits = bd.pads_at(c)
        if not hits:
            continue
        report["in_pad"] += 1
        pad = next((h for h in hits if h.net == via.net), hits[0])
        ends = [
            it
            for it in bd.idx.near(via.shape.bbox(), 0.01)
            if it.kind == "track"
            and it.net == via.net
            and (math.dist(it.shape.a, c) < 1e-4 or math.dist(it.shape.b, c) < 1e-4)
        ]
        stub_layer = "F.Cu" if "F.Cu" in pad.layers else sorted(pad.layers)[0]
        stub_w = min(0.25, max(bd.nclass(via.net)["track_width"], 0.1))
        bd.idx.remove(via)
        found = bd.seat(c, pad, via.net, via.shape.r, via.hole, stub_layer, stub_w, ends=ends, skip=set(ends))
        if found is None:
            report["removed"].append({"net": via.net, "pad": f"{pad.ref}.{pad.pad}", "at": c})
            _drop(tree, via.node)
            continue
        p, new = found
        report["moved"] += 1
        report["max_stub"] = max(report["max_stub"], math.dist(pad_center(pad), p))
        bd.commit(via.net, new, via_node=via.node, tag=f"vop{report['moved']}")
    return report


def fanout_plane_pads(tree, nets, ok=None, exclude_refs=(), dia=None, drill=None):
    """Give every SMD pad on a plane net in `nets` its own through via beside it, before routing:
    the decoupling and pull-down pads reach their plane through a via the generator chose, not
    through one a router drops into the pad. Skipped: refs in `exclude_refs` (U1 has its own
    fan-out), and pads of a footprint that already joins that net through a plated hole of its
    own (U6's PowerPAD thermal vias). `ok(net, p)` vetoes a seat (a plane via must land on its
    plane). The stub runs from the pad centre, preferring the direction away from the part.
    Returns {"placed": n, "failed": [(ref, pad, net)]}."""
    bd = Board(tree)
    dia = dia or board.VIA_DIA
    drill = drill or board.VIA_DRILL
    by_ref = {}
    for pd in bd.pads:
        by_ref.setdefault(pd.ref, []).append(pd)
    out = {"placed": 0, "failed": []}
    for ref in sorted(by_ref, key=lambda r: re_key(r)):
        if ref in exclude_refs:
            continue
        pads = by_ref[ref]
        cx = sum(pad_center(p)[0] for p in pads) / len(pads)
        cy = sum(pad_center(p)[1] for p in pads) / len(pads)
        tht_nets = {p.net for p in pads if p.hole is not None}
        for pd in pads:
            if pd.net not in nets or pd.hole is not None or pd.net in tht_nets:
                continue
            if "F.Cu" not in pd.layers:
                continue
            pc = pad_center(pd)
            v = (pc[0] - cx, pc[1] - cy)
            n = math.hypot(*v)
            prefer = (v[0] / n, v[1] / n) if n > 1e-6 else None
            bb = pd.shape.bbox()
            start = max(bb[2] - bb[0], bb[3] - bb[1]) / 2 + VIA_PAD_GAP + dia / 2
            # the pad-to-via neck of a decoupling loop: 0.25 mm whatever the net's class width
            # (GND is Default class, 0.1), capped by the pad itself
            w = min(0.25, bb[2] - bb[0], bb[3] - bb[1])
            found = bd.seat(
                pc,
                pd,
                pd.net,
                dia / 2,
                drill,
                "F.Cu",
                w,
                start=start * 0.7,
                prefer=prefer,
                ok=(lambda p, net=pd.net: ok(net, p)) if ok else None,
            )
            if found is None:
                out["failed"].append((ref, pd.pad, pd.net))
                continue
            bd.commit(pd.net, found[1], tag=f"ppv:{ref}:{pd.pad}")
            out["placed"] += 1
    return out


def re_key(ref):
    import re

    m = re.match(r"([A-Za-z]+)(\d*)", ref)
    return (m.group(1), int(m.group(2) or 0)) if m else (ref, 0)


def pad_center(pad):
    s = pad.shape
    if s.poly:
        return (sum(p[0] for p in s.poly) / 4, sum(p[1] for p in s.poly) / 4)
    return ((s.a[0] + s.b[0]) / 2, (s.a[1] + s.b[1]) / 2)


def _drop(root, node):
    for i, c in enumerate(root):
        if c is node:
            del root[i]
            return


def _insert(root, node):
    root.append(node)
