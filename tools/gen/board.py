"""Emit kicad/imx8nano.kicad_pcb: 6-layer JLC stackup, 100x100 outline, schematic footprints with nets.

Flow: kicad-cli netlist (from the generated schematic) -> footprints from KiCad libs (+ build/imx8nano.pretty)
-> nets assigned to pads -> first-fit starting placement -> the plane zones (not routed; the zones are
emitted unfilled and KiCad fills them, see zone_rect).
Net names have the sheet-root '/' prefix stripped (schematic uses local labels).

Double-sided load: on this variant only the RT1062 BGA is flipped onto B.Cu (there is no DRAM), and
its decoupling is targeted at F.Cu directly opposite the matching power balls; front and back have
independent placement grids.
"""
import math
import os
import re
import subprocess
import uuid as _uuid
from pathlib import Path
from . import sexp
from .footprint import DIN41612_C2_8609 as DIN_C2
from .sexp import Sym, q, num

ROOT = Path(__file__).resolve().parents[2]
PCB_VERSION = "20241229"

# Outline: 100x100 mm, JLCPCB's lowest 6-layer price tier (<=100x100). All four edges carry connectors;
# see docs/backplane.md "Board outline" for the per-edge budget that makes it fit.
BOARD_X, BOARD_Y = 100.0, 100.0
ORIGIN = (60.0, 40.0)         # board top-left on the KiCad page (A3, 420x297)
HOLE_INSET = 4.0              # rear hole centres 4 mm from each edge
# The front pair cannot stay in the front corners: the 12-port field block is 87.18 mm wide and
# 32.5 mm deep, so it owns the whole front edge and the first 33 mm of board behind it. The two
# front M3 holes therefore move inboard to just behind its courtyard (which starts at y 66.6);
# 61.5 leaves the 4.5 mm keep-out clear of it by 0.6 mm. docs/backplane.md "Board outline".
HOLE_FRONT_Y = 61.5
HOLE_FP = "MountingHole:MountingHole_3.2mm_M3_Pad_Via"

# Double-sided load: only this footprint goes on B.Cu (the RT1062 BGA), so its decoupling can sit on
# F.Cu directly opposite the power balls. Everything else stays on F.Cu, which is the single side
# JLCPCB assembles; the bottom BGA is hand/second-pass work (docs/stackup.md). The owner's standard is
# "only the processor (and DRAM, of which this variant has none) on B.Cu".
BOTTOM_FP = ("BGA-196",)


def is_bottom(fpid):
    name = fpid.split(":", 1)[-1]
    return name.startswith(BOTTOM_FP)


LAYER_FLIP = {f"{a}.{s}": f"{b}.{s}" for s in ("Cu", "SilkS", "Mask", "Paste", "CrtYd", "Fab", "Adhes")
              for a, b in (("F", "B"), ("B", "F"))}


def flip_mod(node):
    """Mirror a library footprint onto the back, the way KiCad writes a flipped footprint: swap F/B layer
    names, negate every child y coordinate, and mirror text. Must run before the footprint-level (at ...)
    is inserted. Exact for our rotation-0 bottom BGAs (circular pads, no rotated graphics)."""
    for lay in sexp.walk(node, "layer"):
        lay[1] = LAYER_FLIP.get(lay[1], lay[1])
    for lays in sexp.walk(node, "layers"):
        for i in range(1, len(lays)):
            lays[i] = LAYER_FLIP.get(lays[i], lays[i])
    for key in ("at", "start", "end", "center", "mid", "xy"):
        for n in sexp.walk(node, key):
            n[2] = Sym(num(-float(n[2])))
    for e in sexp.walk(node, "effects"):
        j = sexp.find1(e, "justify")
        if j is None:
            e.append([Sym("justify"), Sym("mirror")])
        elif "mirror" not in j:
            j.append(Sym("mirror"))
    return node


def rotate_pt(x, y, ang):
    """KiCad footprint rotation: counter-clockwise on screen (y down)."""
    a = math.radians(ang)
    c, s = math.cos(a), math.sin(a)
    return x * c + y * s, -x * s + y * c


def rot_bbox(bb, ang):
    pts = [rotate_pt(x, y, ang) for x in bb[0::2] for y in bb[1::2]]
    return (min(p[0] for p in pts), min(p[1] for p in pts),
            max(p[0] for p in pts), max(p[1] for p in pts))


# ---- stackup: JLCPCB JLC06161H-3313 (6 layers, nominal 1.6 mm). Source: jlcpcb.com/impedance
# (layer table; er 4.1 prepreg 3313 / 4.16 prepreg 2116 / 4.6 core 0.55 as listed by JLC). Outer 1 oz (35 um),
# inner 0.5 oz (17.5 um; JLC lists 15.2 um after processing, 17.5 used per project spec).
CU_OUTER, CU_INNER = 0.035, 0.0175
STACKUP = [  # (name, type, thickness mm, er, material)
    ("F.Cu", "copper", CU_OUTER, None, None),
    ("dielectric 1", "prepreg", 0.0994, 4.1, "3313 prepreg"),
    ("In1.Cu", "copper", CU_INNER, None, None),
    ("dielectric 2", "core", 0.55, 4.6, "FR4 core"),
    ("In2.Cu", "copper", CU_INNER, None, None),
    ("dielectric 3", "prepreg", 0.1088, 4.16, "2116 prepreg"),
    ("In3.Cu", "copper", CU_INNER, None, None),
    ("dielectric 4", "core", 0.55, 4.6, "FR4 core"),
    ("In4.Cu", "copper", CU_INNER, None, None),
    ("dielectric 5", "prepreg", 0.0994, 4.1, "3313 prepreg"),
    ("B.Cu", "copper", CU_OUTER, None, None),
]
COPPER = ["F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "B.Cu"]

# ---- copper planes (zones). In1/In4 are GND and In3 is the +3V3 plane, which leaves In2 as the only
# inner signal layer: 0.1088 mm from the 3V3 plane above it and 0.55 mm from the In1 GND plane below.
# In3 rather than In2 for the 3V3 plane because U1, the only footprint on B.Cu, reaches In3 through
# one prepreg and one core from the back -- the shortest via stub its power balls can have to a plane
# that is not GND -- while In2 would be a second core further away. docs/stackup.md "Plane roles".
PLANE_NET = {"In1.Cu": "GND", "In3.Cu": "VDD_3V3", "In4.Cu": "GND"}
ZONE_EDGE = 0.25          # zone outline inset from Edge.Cuts; RULES min_copper_edge_clearance is 0.2
ZONE_CLEARANCE = 0.2      # zone to foreign copper (netclass clearance is 0.1 Default / 0.15 Power)
ZONE_MIN_THICKNESS = 0.25  # no slivers: JLC's inner-layer minimum is 0.09 mm
THERMAL_GAP, THERMAL_SPOKE = 0.3, 0.5   # relief on THT pads only; SMD pads and vias connect solid

# Rails that get plane copper of their own rather than a routed track, as (layer, net, margin mm):
# a rectangle around that net's pads, at a higher priority than the plane sharing the layer, so the
# plane fills around it.
#   VDD_SOC    -- the ~1.15 V core rail of the RT1062's internal DC-DC: L1 and C1..C7 back to U1's
#                 VDD_SOC_IN balls. Its 18 pads span 28.5 x 5 mm, so the island is ~2 % of the In3
#                 plane and the plane stays continuous around it (48 mm of plane one side, 21 the other).
#   P24V_FIELD -- the field supply, and deliberately *not* on In3: its 31 pads span 76 x 32 mm, a
#                 quarter of the board, so an inner island would cost a quarter of the 3V3 plane and
#                 sit 0.1088 mm from the In2 signal layer. It is also the rail the D9..D20 freewheel
#                 diodes dump 12 inductive loads into, which is current no one wants broadside to a
#                 signal layer. Every one of its pads is on F.Cu (J7's 12 THT supply contacts, those
#                 diodes, C83..C85, U14..U16, R57), and F.Cu is 1 oz against the inner 0.5 oz, so the
#                 outer pour carries twice the current of the same shape on In3.
ISLANDS = (("In3.Cu", "VDD_SOC", 1.0), ("F.Cu", "P24V_FIELD", 1.0))

# ---- JLCPCB 6-layer capabilities used as board rules (mm)
RULES = dict(min_clearance=0.1, min_track_width=0.1, min_via_diameter=0.3, min_through_hole_diameter=0.15,
             min_via_annular_width=0.075, min_copper_edge_clearance=0.2, min_hole_clearance=0.2,
             min_hole_to_hole=0.25, min_text_height=0.8, min_text_thickness=0.15,
             min_silk_clearance=0.0, min_connection_width=0.1)

# Differential pairs on this variant: 100 ohm Ethernet MDI (ETH_*) and 90 ohm USB (USB_DP/DN).
# Widths from diff_z() on F.Cu over the 0.0994 mm 3313 prepreg; see docs/stackup.md.
ETH_W, ETH_GAP = 0.16, 0.27      # diff_z -> 99.9 ohm
USB_W, USB_GAP = 0.18, 0.19      # diff_z -> 90.0 ohm


def diff_z(w, s, h=0.0994, t=0.035, er=4.1):
    """Approximate outer-layer microstrip (Hammerstad + thickness) single-ended and differential impedance, ohm."""
    weff = w + (t / math.pi) * (1 + math.log(2 * h / t))
    u = weff / h
    ee = (er + 1) / 2 + (er - 1) / 2 * (1 + 12 / u) ** -0.5
    z0 = 60 / math.sqrt(ee) * math.log(8 / u + u / 4) if u <= 1 else \
        120 * math.pi / (math.sqrt(ee) * (u + 1.393 + 0.667 * math.log(u + 1.444)))
    return z0, 2 * z0 * (1 - 0.48 * math.exp(-0.96 * s / h))


def project_json(name="imx8nano"):
    def nc(n, track, via, drill, clr=0.1, dpw=0.15, dpg=0.1):
        return {"bus_width": 12, "clearance": clr, "diff_pair_gap": dpg, "diff_pair_via_gap": 0.25,
                "diff_pair_width": dpw, "line_style": 0, "microvia_diameter": 0.3, "microvia_drill": 0.1,
                "name": n, "pcb_color": "rgba(0, 0, 0, 0.000)", "priority": 0, "schematic_color": "rgba(0, 0, 0, 0.000)",
                "track_width": track, "via_diameter": via, "via_drill": drill, "wire_width": 6}
    classes = [nc("Default", 0.1, 0.3, 0.15), nc("Power", 0.3, 0.6, 0.3, 0.15),
               nc("Eth", ETH_W, 0.3, 0.15, 0.15, ETH_W, ETH_GAP),
               nc("USB", USB_W, 0.3, 0.15, 0.15, USB_W, USB_GAP)]
    for i, c in enumerate(classes):
        c["priority"] = 2147483647 if c["name"] == "Default" else i
    pats = ([("Power", p) for p in ("VDD_*", "NVCC_*", "P24V*", "BP_24V", "DCDC_LP")]
            + [("Eth", "ETH_T*"), ("Eth", "ETH_R*"), ("USB", "USB_DP"), ("USB", "USB_DN")])
    return {"meta": {"filename": f"{name}.kicad_pro", "version": 1}, "sheets": [], "text_variables": {},
            "board": {"design_settings": {"rules": dict(RULES), "track_widths": [0.0, 0.1, 0.15, 0.3],
                                          "via_dimensions": [{"diameter": 0.0, "drill": 0.0}, {"diameter": 0.3, "drill": 0.15},
                                                             {"diameter": 0.6, "drill": 0.3}],
                                          "diff_pair_dimensions": [{"gap": 0.0, "via_gap": 0.0, "width": 0.0},
                                                                   {"gap": ETH_GAP, "via_gap": 0.25, "width": ETH_W},
                                                                   {"gap": USB_GAP, "via_gap": 0.25, "width": USB_W}]}},
            "net_settings": {"classes": classes, "meta": {"version": 3}, "net_colors": None,
                             "netclass_assignments": None,
                             "netclass_patterns": [{"netclass": c, "pattern": p} for c, p in pats]}}


# ------------------------------------------------------------------ library / netlist
def footprint_dir():
    d = os.environ.get("KICAD10_FOOTPRINT_DIR") or os.environ.get("KICAD9_FOOTPRINT_DIR")
    if d and Path(d).is_dir():
        return Path(d)
    exe = subprocess.run(["which", "kicad-cli"], capture_output=True, text=True).stdout.strip()
    if exe:  # nix wrapper script embeds the default
        m = re.search(r"KICAD\d+_FOOTPRINT_DIR-'([^']+)'", Path(exe).read_text(errors="ignore"))
        if m and Path(m.group(1)).is_dir():
            return Path(m.group(1))
    for d in Path("/usr/share/kicad").glob("footprints"):
        return d
    raise RuntimeError("KiCad footprint library not found; set KICAD10_FOOTPRINT_DIR")


# BOM footprint ids that differ from the stock library names (nearest stock equivalent; verify before fab)
# Empty on this variant: every footprint it used to redirect belonged to a part that is gone. The
# i.MX 8M Nano's BGA-200/HVQFN-56 went with the SoC and the PMIC; the four Connfly DS1131-S80BP
# 8P8C jacks went with the 12-port rebuild. tools/gen/footprint.py generates the real 12-port
# footprint from the vendor drawing into build/imx8nano.pretty (load_mod picks it up there), so it
# is not aliased to a stock part either.
ALIAS = {}


def load_mod(fpid, libdirs):
    lib, name = ALIAS.get(fpid, fpid).split(":", 1)
    cands = [Path(p) / f"{lib}.pretty" / f"{name}.kicad_mod" for p in libdirs]
    if lib == "imx8nano":
        cands.insert(0, ROOT / "build/imx8nano.pretty" / f"{name}.kicad_mod")
    for c in cands:
        if c.exists():
            return sexp.parse(c.read_text())
    return None


# Body w x h mm for footprints that need a placeholder. Empty since J1 (the HR911130A magjack, the
# only part on this board with no stock footprint) was removed: every footprint now comes either
# from the stock library or from tools/gen/footprint.py. stub_footprint stays as the fallback.
STUB_SIZE = {}


def stub_footprint(fpid, pins):
    """Placeholder for footprints missing from the stock library (e.g. HR911130A): body outline + numbered THT
    pads on a 2.54 mm grid, two rows. Replace with the vendor footprint before fabrication."""
    name = fpid.split(":", 1)[1]
    w, h = STUB_SIZE.get(name, (10.0, 10.0))
    pins = sorted(set(pins), key=lambda p: (not p.isdigit(), int(p) if p.isdigit() else 0, p))
    half = -(-len(pins) // 2)
    pads = ""
    for i, p in enumerate(pins):
        x, y = (i % half - (half - 1) / 2) * 2.54, -2.54 if i < half else 2.54
        pads += (f'(pad {q(p)} thru_hole circle (at {num(x)} {num(y)}) (size 1.6 1.6) (drill 1) '
                 f'(layers "*.Cu" "*.Mask"))\n')
    c = f'(layer "F.CrtYd") (stroke (width 0.05) (type default)) (fill no)'
    txt = (f'(footprint {q(name)} (version 1) (layer "F.Cu") (descr "PLACEHOLDER generated by gen.board: replace")\n'
           f'(property "Reference" "REF**" (at 0 {num(-h / 2 - 1)} 0) (layer "F.SilkS"))\n'
           f'(property "Value" {q(name)} (at 0 {num(h / 2 + 1)} 0) (layer "F.Fab"))\n'
           f'(attr through_hole)\n(fp_rect (start {num(-w / 2)} {num(-h / 2)}) (end {num(w / 2)} {num(h / 2)}) {c})\n'
           f'(fp_rect (start {num(-w / 2)} {num(-h / 2)}) (end {num(w / 2)} {num(h / 2)}) '
           f'(layer "F.SilkS") (stroke (width 0.12) (type default)) (fill no))\n{pads})')
    return sexp.parse(txt)


def read_netlist(path):
    t = sexp.parse(Path(path).read_text())
    comps = {}
    for c in sexp.find(sexp.find1(t, "components"), "comp"):
        comps[sexp.find1(c, "ref")[1]] = dict(value=sexp.find1(c, "value")[1], fp=sexp.find1(c, "footprint")[1])
    nets = {}   # name -> [(ref, pin)]
    for n in sexp.find(sexp.find1(t, "nets"), "net"):
        name = sexp.find1(n, "name")[1].lstrip("/")
        nodes = [(sexp.find1(x, "ref")[1], sexp.find1(x, "pin")[1]) for x in sexp.find(n, "node")]
        nets.setdefault(name, []).extend(nodes)
    return comps, nets


# ------------------------------------------------------------------ s-expression output
def dump(n, ind=0):
    if not isinstance(n, list):
        return str(n) if isinstance(n, Sym) else q(n)
    parts = [dump(c, ind + 1) for c in n]
    flat = "(" + " ".join(parts) + ")"
    if not any(isinstance(c, list) and any(isinstance(x, list) for x in c) for c in n) and len(flat) < 140:
        return flat
    pad = "\t" * (ind + 1)
    head = [p for c, p in zip(n, parts) if not isinstance(c, list)]
    body = [p for c, p in zip(n, parts) if isinstance(c, list)]
    return "(" + " ".join(head) + "".join("\n" + pad + b for b in body) + "\n" + "\t" * ind + ")"


def uid(seed):
    return str(_uuid.uuid5(_uuid.NAMESPACE_URL, "imx8nano-pcb:" + seed))


def _pts(node):
    for k in ("start", "end", "center", "mid"):
        for c in sexp.find(node, k):
            yield float(c[1]), float(c[2])
    for xy in sexp.walk(node, "xy"):
        yield float(xy[1]), float(xy[2])


def bbox(mod):
    """Courtyard bbox (fallback: pads) relative to footprint origin; pads always included.

    Both courtyard layers count: `flip_mod` has already renamed F.CrtYd to B.CrtYd on a bottom-side
    footprint, and missing that made the bottom BGA's bbox its pad span (+/-4.375 mm) instead of its
    courtyard (+/-5.5 mm), which shrank the reserved escape channel around it by 1.1 mm."""
    xs, ys = [], []
    for k in ("fp_line", "fp_rect", "fp_circle", "fp_poly", "fp_arc"):
        for g in sexp.find(mod, k):
            ly = sexp.find1(g, "layer")
            if ly and ly[1] in ("F.CrtYd", "B.CrtYd"):
                for x, y in _pts(g):
                    xs.append(x); ys.append(y)
    for p in sexp.find(mod, "pad"):
        a, s = sexp.find1(p, "at"), sexp.find1(p, "size")
        if a and s:
            ax, ay, w, h = float(a[1]), float(a[2]), float(s[1]), float(s[2])
            xs += [ax - w / 2, ax + w / 2]; ys += [ay - h / 2, ay + h / 2]
    if not xs:
        return (-1, -1, 1, 1)
    return (min(xs), min(ys), max(xs), max(ys))


# schematic pin number -> stock footprint pad name where the schematic uses its own numbering
PIN_ALIAS = {"USB_C_Receptacle_HRO_TYPE-C-31-M-12": {
    "1": "A1", "2": "B12", "15": "B1", "16": "A12", "3": "A4", "4": "B9", "13": "B4", "14": "A9", "6": "A5", "12": "B5",
    "8": "A6", "9": "A7", "10": "B6", "7": "B7", "11": "A8", "5": "B8",
    "17": "SH", "18": "SH", "19": "SH", "20": "SH"}}
UNMATCHED = []


def build_footprint(mod, ref, value, at, pinnet, netcode, rot=0):
    """Turn a library footprint node into a board footprint instance.

    `rot` is the footprint orientation in degrees; child coordinates stay in the footprint frame (KiCad
    applies the rotation), but every pad carries its absolute orientation, as KiCad writes it."""
    out = [mod[0], mod[1]]
    for c in mod[2:]:
        if isinstance(c, list) and c and c[0] in ("version", "generator", "generator_version", "uuid"):
            continue
        out.append(c)
        if isinstance(c, list) and c[0] == "layer" and len(out) <= 4:
            out.append([Sym("uuid"), uid(ref)])
            out.append([Sym("at"), Sym(num(at[0])), Sym(num(at[1]))] + ([Sym(num(rot))] if rot else []))
    for p in sexp.find(out, "property"):
        if p[1] == "Reference":
            p[2] = ref
        elif p[1] == "Value":
            p[2] = value
    pads = sexp.find(out, "pad")
    alias = PIN_ALIAS.get(mod[1], {})
    pinnet = {alias.get(k, k): v for k, v in pinnet.items()}
    UNMATCHED.extend((ref, k) for k in pinnet if k not in {p[1] for p in pads} and not (k == "EP"))
    ep = max((p[1] for p in pads if p[1].isdigit()), key=int, default=None)
    if "EP" in pinnet and "EP" not in [p[1] for p in pads] and ep:
        pinnet = {**pinnet, ep: pinnet["EP"]}   # stock QFN footprints number the exposed pad N+1
    for i, pad in enumerate(pads):
        net = pinnet.get(pad[1])
        for u in [x for x in pad if isinstance(x, list) and x[0] == "uuid"]:
            pad.remove(u)
        if rot:
            a = sexp.find1(pad, "at")
            if len(a) == 3:
                a.append(Sym(num(rot)))
            else:
                a[3] = Sym(num((float(a[3]) + rot) % 360))
        if net:
            pad.append([Sym("net"), Sym(str(netcode[net])), net])
        pad.append([Sym("uuid"), uid(f"{ref}:{i}")])
    # fresh uuids on remaining child objects (lib uuids repeat across instances)
    for j, u in enumerate(list(sexp.walk(out, "uuid"))):
        if u[1] == uid(ref) or u[1].startswith("") and False:
            continue
        if not (len(u) == 2 and u[1] in (uid(ref),)):
            u[1] = uid(f"{ref}:u{j}")
    return out


# ------------------------------------------------------------------ placement
def hole_centres():
    return [(x, y) for x in (HOLE_INSET, BOARD_X - HOLE_INSET) for y in (HOLE_INSET, HOLE_FRONT_Y)]


class Grid:
    """Occupancy grid for one board side.

    `_cells` rounds a footprint's bbox outwards to whole cells, so the cell size sets how much
    space a part really consumes: at R = 0.5 a 1.82 x 0.92 mm 0402 courtyard booked 3.0 x 2.0 mm
    and only 15 of them fitted in the processor's 11 x 11 mm shadow. R = 0.25 books 2.5 x 1.5 mm
    and fits 23. The cost is the `offs` spiral, which is O((2 * BOARD / R)^2) to build."""
    R = 0.25
    # Gap left between two placed courtyards. A KiCad courtyard already carries the assembly
    # clearance, so this is pure extra; 0.15 mm (was 0.25) is what the 12-port field block leaves
    # room for -- it alone is 29% of the board (docs/stackup.md "Placement density").
    MARGIN = 0.15
    HOLE_KEEPOUT = 4.0      # M3 pad is 6 mm across, so this is 1 mm of clear board round it

    def __init__(self):
        self.occ = set()
        self.reserved = set()
        n = int(max(BOARD_X, BOARD_Y) / self.R)
        self.n = n
        self.offs = sorted(((dx, dy) for dx in range(-n, n + 1) for dy in range(-n, n + 1)),
                           key=lambda o: o[0] ** 2 + o[1] ** 2)
        for cx, cy in hole_centres():   # keep-out around the 6 mm hole pads
            k = self.HOLE_KEEPOUT
            self._mark(cx - k, cy - k, cx + k, cy + k)

    def _cells(self, x0, y0, x1, y1):
        R = self.R
        for i in range(math.floor(x0 / R), math.ceil(x1 / R)):
            for j in range(math.floor(y0 / R), math.ceil(y1 / R)):
                yield i, j

    def _mark(self, *b):
        self.occ.update(self._cells(*b))

    def reserve(self, b):
        """Mark a region usable only by parts placed with honour_reserved=False."""
        self.reserved.update(self._cells(*b))

    def free(self, b, honour_reserved=False):
        # Short-circuit on the first blocked cell: most candidate positions in the spiral fail
        # immediately, and at R = 0.25 a candidate covers enough cells that materialising them all
        # dominates the placement run.
        for c in self._cells(*b):
            if c in self.occ:
                return False
            if honour_reserved and c in self.reserved:
                return False
        return True

    def place_at(self, centre, bb, margin=MARGIN):
        """Mark `bb` at exactly `centre` and return it. No search: for a part whose position is
        computed (a flush card-edge connector), where the nearest free cell is the wrong answer --
        if the spot is taken the placement is wrong and must be fixed, not nudged."""
        w, h = bb[2] - bb[0] + 2 * margin, bb[3] - bb[1] + 2 * margin
        b = (centre[0] - w / 2, centre[1] - h / 2, centre[0] + w / 2, centre[1] + h / 2)
        if not self.free(b):
            raise RuntimeError(f"exact placement at {centre} for bbox {bb} is already occupied")
        self._mark(*b)
        return centre

    def place(self, target, bb, margin=MARGIN, edge=1.0, honour_reserved=False, inside=None):
        """First free centre for bbox `bb` nearest `target` (board coords).

        `inside` confines the whole footprint bbox to a rectangle. It is how the BGA shadow gets
        filled before the ring around it: without it the spiral from a ball centroid near the
        package edge spills half its decoupling outside the shadow, which is the one place the
        double-sided load exists to use."""
        w, h = bb[2] - bb[0] + 2 * margin, bb[3] - bb[1] + 2 * margin
        tx, ty = round(target[0] / self.R), round(target[1] / self.R)
        for dx, dy in self.offs:
            cx, cy = (tx + dx) * self.R, (ty + dy) * self.R
            b = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
            if b[0] < edge or b[1] < edge or b[2] > BOARD_X - edge or b[3] > BOARD_Y - edge:
                continue
            if (int(cx // self.R), int(cy // self.R)) in self.occ:
                continue            # cheap reject: the centre cell alone kills most candidates
            if inside and not (inside[0] <= b[0] and b[2] <= inside[2]
                               and inside[1] <= b[1] and b[3] <= inside[3]):
                continue
            if self.free(b, honour_reserved):
                self._mark(*b)
                return cx, cy
        if inside:
            return self.place(target, bb, margin, edge, honour_reserved)   # shadow full: spill out
        raise RuntimeError(f"board full placing bbox {bb}")


ANCHORS = {  # footprint-name prefix -> target centre (board mm); everything else clusters around its main IC
    "BGA-196": (52, 42),                            # RT1062, the only part on B.Cu
    "QFN-32": (76, 34),                             # Ethernet PHY, inboard of its DNP MDI pads
    "SOIC-8_5.3x5.3": (52, 60),                     # QSPI boot flash, close to the MCU's SD_B1 balls
    # The 12-port field block owns the whole front edge and everything from y 66.6 forward, so the
    # left and right edge parts have to fit between the rear M3 keep-out (y <= 8.5) and the
    # relocated front one (y 57.5..65.5). Nothing is anchored into the block's courtyard.
    # The right edge is no longer a magjack: J1 is gone and that 16 x 21.5 mm is where the two DNP
    # pad clusters sit (TP_CLUSTERS below), with the rest re-flowed into what is left.
    "microSD": (8.5, 45),
    "JST_SH_SM04": (5.5, 21),
    "TI_SO-PowerPAD-8": (28, 26),                   # 24 V -> 3.3 V buck, next to the backplane header
    "Crystal_SMD_3225": (40, 60), "Crystal_SMD_3215": (62, 56),   # 24 MHz and 32.768 kHz
}

# Refdes-keyed hints for the edge connectors and the andon stack: (centre, rotation deg, board edge).
# The edge is the one the part's mating face must reach; tests/test_pcb.py checks that the placed
# courtyard actually gets there and does not overhang. Mirrors the refdes assignment in
# design/imx8nano.py, which tests/test_pcb.py also asserts.
#
# Both the DIN 41612 C/2 and the 8P8C footprints put their pads at one end of the body, so at rotation 0
# the mating face is at -y for the DIN header (courtyard -13.23..+6.36) and at +y for the RJ45
# (courtyard -4.27..+14.47). That is why the backplane header goes on the rear edge and the field jacks
# on the front edge with no rotation: rotating the jacks 180 degrees would aim them into the board.
# TP pad clusters. Anchored by refdes because a 1.5 mm probe pad the first-fit placer scatters over
# the board is not reachable with a probe, and because both clusters belong next to something
# specific. 3.0 mm pitch leaves 0.5 mm between 2.5 mm courtyards and lands on the 0.25 mm grid.
# Both sit on the right-edge strip the HR911130A magjack used to occupy, between the rear M3
# keep-out (y <= 8) and the relocated front one (y 57.5..65.5).
#   TP1..TP8   PHY MDI breakout + centre taps + the two LED outputs, 4 x 2, outboard of the QFN-32
#   TP9..TP15  SWD + nRESET + ONOFF/WAKEUP + VREF/3V3 + GND, 4 x 2, in the header's own pin order
# Mirrors ETH_PADS / DEBUG_PADS in design/rt1062_core.py; tests/test_pcb.py asserts both clusters
# are placed, are on F.Cu and keep their pitch.
TP_PITCH = 3.0
TP_CLUSTERS = {"eth": (1, 8, 4, (85.0, 27.0)), "debug": (9, 7, 4, (85.0, 38.0))}


def tp_anchors():
    """{refdes: (centre, rotation, edge)} for the DNP pad clusters."""
    out = {}
    for first, n, cols, (x0, y0) in TP_CLUSTERS.values():
        for i in range(n):
            out[f"TP{first + i}"] = ((x0 + TP_PITCH * (i % cols), y0 + TP_PITCH * (i // cols)), 0, None)
    return out


REF_ANCHOR = {
    "J6": ((BOARD_X / 2, 10.8), 0, "rear"),                     # DIN 41612 backplane header
    # The one 12-port field block, centred on the front edge. Its courtyard is 89.66 x 32.75 mm
    # (the shield-tab pads overhang the 87.18 mm body), i.e. 29% of the board, and the mating face
    # is the board edge. Nothing else can share the front edge -- see docs/field-io.md.
    "J7": ((BOARD_X / 2, 83.0), 0, "front"),
    # andon stack: the 6 mm strip right of the field block, above the relocated M3 hole at y 61.5
    "D2": ((97.3, 71.0), 0, None), "D3": ((97.3, 75.0), 0, None),            # red / yellow
    "D4": ((97.3, 79.0), 0, None), "D5": ((97.3, 83.0), 0, None),            # green / white, F.Cu
    # USB-C: same courtyard asymmetry as an RJ45 (opening at +y), so rotation 270 aims it at -x.
    "J2": ((5.3, 30.0), 270, "left"),
    **tp_anchors(),
}
EDGE_TOL = 2.0          # mm: how far a mating face may sit inside its board edge

# Card-edge connectors, whose position on their edge is COMPUTED and asserted, never searched: a
# gap there is not a tolerance, it is a mis-built card. Both are right-angle parts, but they put
# their card-edge datum in different places, so each has its own rule:
#
#   J7, the 12-port field block -- the mating face IS the board edge. The whole housing is on the
#       laminate and the courtyard ends at the face (tools/gen/footprint.py emits it that way).
#
#   J6, the DIN 41612 C/2 backplane header -- the HOUSING OVERHANGS the card edge by 7.44 mm and
#       only the flange/tail field is on the laminate. That is how the part is drawn (see
#       DIN41612_C2_8609 in tools/gen/footprint.py) and how the owner's production card is built;
#       the backplane receptacle swallows the overhanging shroud when the card seats. Making the
#       face flush instead -- which is what this board did up to the previous commit -- pushes
#       every contact 7.44 mm further into the card and leaves the shroud nothing to plug into.
#
# EDGE_OVERHANG lists the refdes allowed to break the "courtyard stays on the board" rule, and is
# the single documented exception to it; tests/test_pcb.py keeps the exception honest by checking
# that the tails and the mounting holes stay inside with the fab's copper-to-edge clearance.
EDGE_FLUSH = ("J6", "J7")
EDGE_FLUSH_TOL = 0.1
EDGE_OVERHANG = ("J6",)


def din_card_edge(mod, spec=DIN_C2):
    """Local y of the DIN header's card-edge datum, read off the footprint's own row-a pads.

    The drawing puts row a 5.3 mm behind the PCB front edge, so the datum is that far in front of
    the row-a pad line. Derived from the placed pads rather than hard-coded, so a change of
    footprint moves the datum with it instead of silently mis-placing the part."""
    ys = [float(sexp.find1(p, "at")[2]) for p in sexp.find(mod, "pad")
          if isinstance(p[1], str) and p[1][:1] == spec["rows"][0] and p[1][1:].isdigit()]
    assert len(ys) == spec["positions"], ("row-a pads", len(ys))
    return min(ys) - spec["edge_to_row_a"]


def edge_datum(ref, mod, bb):
    """Distance from the leading (board-edge-facing) side of `bb` back to the part's card-edge
    datum: 0 for a part whose mating face is the board edge, > 0 for one that overhangs."""
    if ref not in EDGE_OVERHANG:
        return 0.0
    # din_card_edge returns a y offset, so it only reads correctly for a part on the rear edge at
    # rotation 0. The one entry in EDGE_OVERHANG is J6, which is both; anything else needs the
    # datum resolved on its own axis first, so fail loudly rather than place it 7.44 mm wrong.
    assert REF_ANCHOR[ref][2] == "rear" and REF_ANCHOR[ref][1] == 0, (ref, REF_ANCHOR[ref])
    return din_card_edge(mod) - bb[1]


def flush_centre(bb, edge, target, datum=0.0):
    """Bbox centre that puts the part's card-edge datum exactly on the named board edge.

    `datum` is the distance from the leading side of `bb` back to that datum (see edge_datum): at 0
    the bbox's leading side lands on the edge, and above 0 the bbox hangs that far off the board.
    Only the axis the edge constrains is replaced; the other comes from `target`, so a flush part is
    still positioned along its edge by its anchor."""
    w, h = bb[2] - bb[0], bb[3] - bb[1]
    x, y = target
    return {"rear": (x, h / 2 - datum), "front": (x, BOARD_Y - h / 2 + datum),
            "left": (w / 2 - datum, y), "right": (BOARD_X - w / 2 + datum, y)}[edge]


# A part may sit in the F.Cu area opposite a bottom BGA only if it is a two-terminal part this small:
# that area exists for the BGA's decoupling, not for the next IC the placer happens to pull inwards.
DECAP_MAX_PADS, DECAP_MAX_AREA = 2, 10.0    # mm^2 of courtyard; admits 0402..0805 and SOD-323

# Escape-routing channel kept clear of multi-pin parts around each bottom BGA's F.Cu shadow. At
# 100x100 the board is dense enough that the placer otherwise parks a SOIC-8 flush against the shadow
# (measured 0.0 mm before this), leaving the 0.5 mm-pitch BGA fan-out nowhere to come out. Decoupling
# still goes inside the shadow -- the ring is only reserved, and decaps ignore reservations.
BGA_CHANNEL = 2.0


def pad_centroid(mod, pad_names):
    """Mean local (x, y) of the named pads of a footprint, or None."""
    pts = [(float(sexp.find1(p, "at")[1]), float(sexp.find1(p, "at")[2]))
           for p in sexp.find(mod, "pad") if p[1] in pad_names]
    if not pts:
        return None
    return sum(x for x, _ in pts) / len(pts), sum(y for _, y in pts) / len(pts)


def place_all(comps, mods, nets):
    """First-fit starting placement. Returns {ref: (x, y, rotation)} footprint origins in board mm.

    Front and back get independent occupancy grids, so the F.Cu decoupling may sit on top of the
    B.Cu BGAs. A part whose strongest shared net belongs to a bottom BGA is aimed at the centroid of
    that BGA's balls on that net, i.e. directly opposite them -- the point of the double-sided load."""
    pins_of, pads_on = {}, {}
    for n, nodes in nets.items():
        for r, pad in nodes:
            pads_on.setdefault((r, n), set()).add(pad)
            if n.lower() != "gnd":
                pins_of.setdefault(r, []).append((n, len(nodes)))
    rot = {r: REF_ANCHOR[r][1] if r in REF_ANCHOR else 0 for r in comps}
    bbs = {r: rot_bbox(bbox(mods[r]), rot[r]) for r in comps}
    area = {r: (b[2] - b[0]) * (b[3] - b[1]) for r, b in bbs.items()}
    big = [r for r in comps if area[r] > 30 and not r.startswith("H")]
    centre = (BOARD_X / 2, BOARD_Y / 2)
    anchor = {}
    for r in big:
        name = comps[r]["fp"].split(":")[1]
        anchor[r] = (REF_ANCHOR[r][0] if r in REF_ANCHOR else
                     next((v for k, v in ANCHORS.items() if name.startswith(k) or k in name), centre))
    gf, gb, pos = Grid(), Grid(), {}

    def grid(r):
        return gb if is_bottom(comps[r]["fp"]) else gf

    for r, c in zip(sorted(r for r in comps if r.startswith("H")), hole_centres()):
        pos[r] = c
    # Bottom BGAs first, then reserve their F.Cu shadow, so no front-side IC can take the area the
    # decoupling needs; only then place the rest of the big parts.
    for r in sorted(big, key=lambda r: -area[r]):
        if is_bottom(comps[r]["fp"]):
            pos[r] = gb.place(anchor[r], bbs[r], margin=0.25)
            b, c = bbs[r], BGA_CHANNEL
            gf.reserve((pos[r][0] + b[0] - c, pos[r][1] + b[1] - c,
                        pos[r][0] + b[2] + c, pos[r][1] + b[3] + c))
    for r in sorted(big, key=lambda r: -area[r]):
        if r in pos:
            continue
        if r in EDGE_FLUSH:
            datum = edge_datum(r, mods[r], bbs[r])
            pos[r] = gf.place_at(flush_centre(bbs[r], REF_ANCHOR[r][2], anchor[r], datum),
                                 bbs[r], margin=0.25)
        else:
            pos[r] = gf.place(anchor[r], bbs[r], margin=0.25,
                              edge=0.3 if r in REF_ANCHOR else 0.5, honour_reserved=True)
    # Everything else that is anchored by refdes (the andon stack, the DNP pad clusters) is placed
    # before the first-fit crowd. Otherwise the passives flow into the freed right-edge area first
    # and push the anchored parts to wherever is left, which for a probe pad defeats the point.
    for r in sorted(set(REF_ANCHOR) & set(comps) - set(pos)):
        pos[r] = grid(r).place(REF_ANCHOR[r][0], bbs[r], edge=0.3, honour_reserved=True)
    npads = {}
    for (r, _), pads in pads_on.items():
        npads[r] = npads.get(r, set()) | pads
    nets_of = {}
    for n, nodes in nets.items():
        for r, _ in nodes:
            nets_of.setdefault(r, set()).add(n)

    def origin_of(r):
        return (pos[r][0] - (bbs[r][0] + bbs[r][2]) / 2, pos[r][1] - (bbs[r][1] + bbs[r][3]) / 2)

    for r in sorted(comps, key=lambda r: (re.sub(r"\d+", "", r), int(re.sub(r"\D", "", r) or 0))):
        if r in pos:
            continue
        # Only a two-terminal passive may be aimed into a BGA shadow: a crystal is small enough to
        # pass the pad and area tests but has no business sitting under the processor.
        decap = (len(npads.get(r, ())) <= DECAP_MAX_PADS and area[r] <= DECAP_MAX_AREA
                 and r[0] in "CR")
        score, shadow = {}, False
        for n, size in pins_of.get(r, []):
            for b in big:
                if n in nets_of.get(b, ()):
                    # weight by how many pads the big part has on that net: a BGA rail outranks the
                    # two-pin regulator that feeds it, so decoupling lands on the BGA
                    score[(b, n)] = score.get((b, n), 0) + len(pads_on[(b, n)]) / size
        tgt, inside = centre, None
        if score:
            b, n = max(score, key=lambda k: (score[k], len(pads_on[k])))
            c = pad_centroid(mods[b], pads_on[(b, n)]) if (decap and is_bottom(comps[b]["fp"])) else None
            if c is None:
                tgt = anchor[b]
            else:
                ox, oy = origin_of(b)
                tgt, shadow = (ox + c[0], oy + c[1]), True
                bb = bbs[b]
                inside = (pos[b][0] + bb[0], pos[b][1] + bb[1],
                          pos[b][0] + bb[2], pos[b][1] + bb[3])
        # Being small is not enough to earn a place in a BGA shadow: the part must be decoupling *for
        # that BGA*, i.e. aimed at the centroid of its balls on a shared net. Otherwise a status LED or
        # a field-input clamp diode drifts in and takes a via site the fan-out needs.
        # Decoupling aimed into a BGA shadow gets a placement margin tighter still than Grid.MARGIN:
        # these are the most closely coupled parts on the board, and the default is what otherwise
        # pushes a third of them out of the 11 x 11 mm shadow (the courtyard-overlap test is the
        # real gate, and it is checked exactly).
        pos[r] = grid(r).place(tgt, bbs[r], margin=0.125 if shadow else Grid.MARGIN,
                               edge=0.5, honour_reserved=not shadow, inside=inside)
    # convert bbox centre -> footprint origin
    return {r: (pos[r][0], pos[r][1], 0) if r.startswith("H") else
            (*origin_of(r), rot[r]) for r in pos}


# ------------------------------------------------------------------ board text
def layers_block():
    # Copper layer order is F, In1..In4, B; the KiCad layer *type* is "power" on the three plane
    # layers (PLANE_NET) and "signal" on the rest, which is what a fab house reads off the stackup.
    L = [(0, "F.Cu"), (4, "In1.Cu"), (6, "In2.Cu"), (8, "In3.Cu"), (10, "In4.Cu"), (2, "B.Cu")]
    U = [(9, "F.Adhes", "F.Adhesive"), (11, "B.Adhes", "B.Adhesive"), (13, "F.Paste", None), (15, "B.Paste", None),
         (5, "F.SilkS", "F.Silkscreen"), (7, "B.SilkS", "B.Silkscreen"), (1, "F.Mask", None), (3, "B.Mask", None),
         (17, "Dwgs.User", "User.Drawings"), (19, "Cmts.User", "User.Comments"), (21, "Eco1.User", "User.Eco1"),
         (23, "Eco2.User", "User.Eco2"), (25, "Edge.Cuts", None), (27, "Margin", None),
         (31, "F.CrtYd", "F.Courtyard"), (29, "B.CrtYd", "B.Courtyard"), (35, "F.Fab", None), (33, "B.Fab", None)]
    s = ["\t(layers"]
    s += [f'\t\t({i} {q(n)} {"power" if n in PLANE_NET else "signal"})' for i, n in L]
    s += [f'\t\t({i} {q(n)} user' + (f' {q(a)}' if a else "") + ")" for i, n, a in U]
    return "\n".join(s + ["\t)"])


def setup_block():
    s = ["\t(setup", "\t\t(stackup"]
    for n, t, th in (("F.SilkS", "Top Silk Screen", None), ("F.Paste", "Top Solder Paste", None),
                     ("F.Mask", "Top Solder Mask", 0.01)):
        s.append(f'\t\t\t(layer {q(n)} (type {q(t)})' + (f" (thickness {th})" if th else "") + ")")
    for n, t, th, er, mat in STACKUP:
        if t == "copper":
            s.append(f'\t\t\t(layer {q(n)} (type "copper") (thickness {th}))')
        else:
            s.append(f'\t\t\t(layer {q(n)} (type {q(t)}) (thickness {th}) (material {q(mat)}) '
                     f'(epsilon_r {er}) (loss_tangent 0.02))')
    s.append('\t\t\t(layer "B.Mask" (type "Bottom Solder Mask") (thickness 0.01))')
    s.append('\t\t\t(layer "B.Paste" (type "Bottom Solder Paste"))')
    s.append('\t\t\t(layer "B.SilkS" (type "Bottom Silk Screen"))')
    s += ['\t\t\t(copper_finish "ENIG")', "\t\t\t(dielectric_constraints no)", "\t\t)",
          "\t\t(pad_to_mask_clearance 0)", "\t\t(allow_soldermask_bridges_in_footprints no)", "\t)"]
    return "\n".join(s)


# ------------------------------------------------------------------ plane zones
def pad_boxes(fps, wanted):
    """Bounding box (x0, y0, x1, y1) of the pads of each net in `wanted`, in board coordinates.

    Pad coordinates stay in the footprint frame -- KiCad applies the footprint orientation -- so this
    repeats that rotation, exactly as `rotate_pt` defines it."""
    box = {}
    for fp in fps:
        at = sexp.find1(fp, "at")
        fx, fy = float(at[1]), float(at[2])
        ang = float(at[3]) if len(at) > 3 else 0.0
        for pad in sexp.find(fp, "pad"):
            net = sexp.find1(pad, "net")
            if net is None or net[2] not in wanted:
                continue
            pat = sexp.find1(pad, "at")
            dx, dy = rotate_pt(float(pat[1]), float(pat[2]), ang)
            x, y, b = fx + dx, fy + dy, box.get(net[2])
            box[net[2]] = (min(b[0], x), min(b[1], y), max(b[2], x), max(b[3], y)) if b else (x, y, x, y)
    return box


def zone_rect(net, code, layer, rect, priority=0, name=None):
    """One rectangular zone. Emitted *unfilled*: the fill is a derived artefact like a routed board,
    and KiCad computes it (`kicad-cli pcb drc --refill-zones`, tools/check.sh) rather than the
    generator approximating a polygon fill. Pad connection is thermal reliefs for through-hole pads
    only, so SMD pads and vias land solid on the plane."""
    x0, y0, x1, y1 = rect
    pts = " ".join(f"(xy {num(x)} {num(y)})" for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)))
    name = name or f"{layer} {net}"
    s = [f'\t(zone (net {code}) (net_name {q(net)}) (layer {q(layer)}) (uuid {q(uid("zone:" + name))})',
         f'\t\t(name {q(name)})',
         '\t\t(hatch edge 0.5)']
    if priority:
        s.append(f'\t\t(priority {priority})')
    s += [f'\t\t(connect_pads thru_hole_only (clearance {ZONE_CLEARANCE}))',
          f'\t\t(min_thickness {ZONE_MIN_THICKNESS})',
          '\t\t(filled_areas_thickness no)',
          f'\t\t(fill yes (thermal_gap {THERMAL_GAP}) (thermal_bridge_width {THERMAL_SPOKE}))',
          f'\t\t(polygon (pts {pts}))',
          '\t)']
    return "\n".join(s)


def zone_blocks(fps, codes, outline):
    """The plane zones: PLANE_NET over the whole board inside ZONE_EDGE, plus the ISLANDS rails."""
    x0, y0, x1, y1 = outline
    plane = (x0 + ZONE_EDGE, y0 + ZONE_EDGE, x1 - ZONE_EDGE, y1 - ZONE_EDGE)
    s = [zone_rect(net, codes[net], layer, plane, name=f"{layer} {net} plane")
         for layer, net in PLANE_NET.items()]
    boxes = pad_boxes(fps, {net for _l, net, _m in ISLANDS})
    for layer, net, margin in ISLANDS:
        bb = boxes.get(net)
        if bb is None:
            raise RuntimeError(f"island net {net} has no pads on the board")
        r = (max(plane[0], bb[0] - margin), max(plane[1], bb[1] - margin),
             min(plane[2], bb[2] + margin), min(plane[3], bb[3] + margin))
        s.append(zone_rect(net, codes[net], layer, r, priority=1, name=f"{layer} {net} island"))
    return s


def emit_pcb(comps, nets, mods, pos):
    ox, oy = ORIGIN
    codes = {n: i + 1 for i, n in enumerate(sorted(nets))}
    pinnet = {}
    for n, nodes in nets.items():
        for r, p in nodes:
            pinnet.setdefault(r, {})[p] = n
    out = [f'(kicad_pcb (version {PCB_VERSION}) (generator "imx8nano-gen") (generator_version "0.1")',
           '\t(general (thickness 1.6) (legacy_teardrops no))', '\t(paper "A3")', layers_block(), setup_block(),
           '\t(net 0 "")']
    out += [f"\t(net {c} {q(n)})" for n, c in codes.items()]
    x0, y0, x1, y1 = ox, oy, ox + BOARD_X, oy + BOARD_Y
    out.append(f'\t(gr_rect (start {num(x0)} {num(y0)}) (end {num(x1)} {num(y1)}) (stroke (width 0.1) (type default)) '
               f'(fill no) (layer "Edge.Cuts") (uuid {q(uid("outline"))}))')
    fps = []
    for r in sorted(comps):
        x, y, rot = pos[r]
        fps.append(build_footprint(mods[r], r, comps[r]["value"], (ox + x, oy + y), pinnet.get(r, {}), codes, rot))
    out += ["\t" + dump(fp, 1) for fp in fps]
    out += zone_blocks(fps, codes, (x0, y0, x1, y1))
    out.append(")")
    return "\n".join(out) + "\n"


def generate(sch, out_pcb, netlist=None):
    from . import kicli
    netlist = netlist or ROOT / "build/imx8nano.net"
    Path(netlist).parent.mkdir(parents=True, exist_ok=True)
    kicli.export_netlist(sch, netlist)
    comps, nets = read_netlist(netlist)
    libs = [footprint_dir()]
    pins_of = {}
    for n, nodes in nets.items():
        for r, p in nodes:
            pins_of.setdefault(r, []).append(p)
    mods, stubs = {}, []
    for r, c in comps.items():
        mods[r] = load_mod(c["fp"], libs)
        if mods[r] is None:
            mods[r] = stub_footprint(c["fp"], pins_of.get(r, []))
            stubs.append(c["fp"])
        if is_bottom(c["fp"]):
            flip_mod(mods[r])
    if stubs:
        print("WARNING placeholder footprints (not in stock library):", sorted(set(stubs)))
    pos = place_all(comps, mods, nets)
    UNMATCHED.clear()
    Path(out_pcb).write_text(emit_pcb(comps, nets, mods, pos))
    if UNMATCHED:
        print("WARNING netlist pins without footprint pad:", UNMATCHED)
    return len(comps), len(nets)
