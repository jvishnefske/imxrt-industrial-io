"""Emit kicad/imx8nano.kicad_pcb: 6-layer JLC stackup, 100x100 outline, schematic footprints with nets.

Flow: kicad-cli netlist (from the generated schematic) -> footprints from KiCad libs (+ build/imx8nano.pretty)
-> nets assigned to pads -> first-fit starting placement (not routed, no zones).
Net names have the sheet-root '/' prefix stripped (schematic uses local labels).
"""
import math
import os
import re
import subprocess
import uuid as _uuid
from pathlib import Path
from . import sexp
from .sexp import Sym, q, num

ROOT = Path(__file__).resolve().parents[2]
PCB_VERSION = "20241229"

BOARD = 100.0                 # mm, square
ORIGIN = (100.0, 80.0)        # board top-left on the KiCad page (A3)
HOLE_INSET = 4.0              # hole centres 4 mm from each edge
HOLE_FP = "MountingHole:MountingHole_3.2mm_M3_Pad_Via"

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

# ---- JLCPCB 6-layer capabilities used as board rules (mm)
RULES = dict(min_clearance=0.1, min_track_width=0.1, min_via_diameter=0.3, min_through_hole_diameter=0.15,
             min_via_annular_width=0.075, min_copper_edge_clearance=0.2, min_hole_clearance=0.2,
             min_hole_to_hole=0.25, min_text_height=0.8, min_text_thickness=0.15,
             min_silk_clearance=0.0, min_connection_width=0.1)

DDR_W, DDR_GAP = 0.15, 0.10   # 85 ohm differential on F.Cu over 3313 (see docs/stackup.md)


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
               nc("DDR", DDR_W, 0.3, 0.15, 0.1, DDR_W, DDR_GAP)]
    for i, c in enumerate(classes):
        c["priority"] = 2147483647 if c["name"] == "Default" else i
    pats = [("Power", p) for p in ("VDD_*", "NVCC_*", "VBUS_5V", "VSYS*")] + [("DDR", "DDR_*")]
    return {"meta": {"filename": f"{name}.kicad_pro", "version": 1}, "sheets": [], "text_variables": {},
            "board": {"design_settings": {"rules": dict(RULES), "track_widths": [0.0, 0.1, 0.15, 0.3],
                                          "via_dimensions": [{"diameter": 0.0, "drill": 0.0}, {"diameter": 0.3, "drill": 0.15},
                                                             {"diameter": 0.6, "drill": 0.3}],
                                          "diff_pair_dimensions": [{"gap": 0.0, "via_gap": 0.0, "width": 0.0},
                                                                   {"gap": DDR_GAP, "via_gap": 0.25, "width": DDR_W}]}},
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
ALIAS = {"Package_BGA:BGA-200_10.0x14.5mm_Layout12x22_P0.80x0.65mm": "Package_BGA:BGA-200_10x14.5mm_Layout12x22_P0.8x0.65mm",
         "Package_DFN_QFN:HVQFN-56-1EP_7x7mm_P0.4mm_EP5.2x5.2mm": "Package_DFN_QFN:QFN-56-1EP_7x7mm_P0.4mm_EP5.6x5.6mm"}


def load_mod(fpid, libdirs):
    lib, name = ALIAS.get(fpid, fpid).split(":", 1)
    cands = [Path(p) / f"{lib}.pretty" / f"{name}.kicad_mod" for p in libdirs]
    if lib == "imx8nano":
        cands.insert(0, ROOT / "build/imx8nano.pretty" / f"{name}.kicad_mod")
    for c in cands:
        if c.exists():
            return sexp.parse(c.read_text())
    return None


STUB_SIZE = {"RJ45_Hanrun_HR911130A": (16.0, 21.5)}   # body w x h mm, from Hanrun datasheet outline (approx.)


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
    """Courtyard bbox (fallback: pads) relative to footprint origin; pads always included."""
    xs, ys = [], []
    for k in ("fp_line", "fp_rect", "fp_circle", "fp_poly", "fp_arc"):
        for g in sexp.find(mod, k):
            ly = sexp.find1(g, "layer")
            if ly and ly[1] == "F.CrtYd":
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


def build_footprint(mod, ref, value, at, pinnet, netcode):
    """Turn a library footprint node into a board footprint instance."""
    out = [mod[0], mod[1]]
    for c in mod[2:]:
        if isinstance(c, list) and c and c[0] in ("version", "generator", "generator_version", "uuid"):
            continue
        out.append(c)
        if isinstance(c, list) and c[0] == "layer" and len(out) <= 4:
            out.append([Sym("uuid"), uid(ref)])
            out.append([Sym("at"), Sym(num(at[0])), Sym(num(at[1]))])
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
class Grid:
    R = 0.5

    def __init__(self):
        self.occ = set()
        n = int(BOARD / self.R)
        self.n = n
        self.offs = sorted(((dx, dy) for dx in range(-n, n + 1) for dy in range(-n, n + 1)),
                           key=lambda o: o[0] ** 2 + o[1] ** 2)
        for cx, cy in ((HOLE_INSET,) * 2, (BOARD - HOLE_INSET, HOLE_INSET), (HOLE_INSET, BOARD - HOLE_INSET),
                       (BOARD - HOLE_INSET,) * 2):   # keep-out around the 6 mm hole pads
            self._mark(cx - 4.5, cy - 4.5, cx + 4.5, cy + 4.5)

    def _cells(self, x0, y0, x1, y1):
        R = self.R
        for i in range(math.floor(x0 / R), math.ceil(x1 / R)):
            for j in range(math.floor(y0 / R), math.ceil(y1 / R)):
                yield i, j

    def _mark(self, *b):
        self.occ.update(self._cells(*b))

    def free(self, b):
        return all(c not in self.occ for c in self._cells(*b))

    def place(self, target, bb, margin=0.25, edge=1.0):
        """First free centre for bbox `bb` nearest `target` (board coords). Returns origin offset-corrected centre."""
        w, h = bb[2] - bb[0] + 2 * margin, bb[3] - bb[1] + 2 * margin
        tx, ty = round(target[0] / self.R), round(target[1] / self.R)
        for dx, dy in self.offs:
            cx, cy = (tx + dx) * self.R, (ty + dy) * self.R
            b = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
            if b[0] < edge or b[1] < edge or b[2] > BOARD - edge or b[3] > BOARD - edge:
                continue
            if self.free(b):
                self._mark(*b)
                return cx, cy
        raise RuntimeError(f"board full placing bbox {bb}")


ANCHORS = {  # footprint-name prefix -> target centre (board mm); everything else clusters around its main IC
    "BGA-486": (50, 48), "BGA-200": (22, 46), "HVQFN-56": (78, 22), "QFN-32": (78, 50),
    "RJ45": (86, 82), "USB_C": (50, 92), "microSD": (20, 84), "JST_SH_SM07": (10, 62), "JST_SH_SM04": (10, 72),
}


def place_all(comps, mods, nets):
    pins_of = {}
    for n, nodes in nets.items():
        if n.lower() != "gnd":
            for r, _ in nodes:
                pins_of.setdefault(r, []).append((n, len(nodes)))
    bbs = {r: bbox(mods[r]) for r in comps}
    area = {r: (b[2] - b[0]) * (b[3] - b[1]) for r, b in bbs.items()}
    big = [r for r in comps if area[r] > 30 and not r.startswith("H")]
    anchor = {}
    for r in big:
        name = comps[r]["fp"].split(":")[1]
        anchor[r] = next((v for k, v in ANCHORS.items() if name.startswith(k) or k in name), (50, 50))
    g, pos = Grid(), {}
    corners = [(HOLE_INSET, HOLE_INSET), (BOARD - HOLE_INSET, HOLE_INSET),
               (HOLE_INSET, BOARD - HOLE_INSET), (BOARD - HOLE_INSET, BOARD - HOLE_INSET)]
    for r, c in zip(sorted(r for r in comps if r.startswith("H")), corners):
        pos[r] = c
    for r in sorted(big, key=lambda r: -area[r]):
        pos[r] = g.place(anchor[r], bbs[r], margin=0.5)
    nets_of = {}
    for n, nodes in nets.items():
        for r, _ in nodes:
            nets_of.setdefault(r, set()).add(n)
    for r in sorted(comps, key=lambda r: (re.sub(r"\d+", "", r), int(re.sub(r"\D", "", r) or 0))):
        if r in pos:
            continue
        score = {}
        for n, size in pins_of.get(r, []):
            for b in big:
                if n in nets_of.get(b, ()):
                    score[b] = score.get(b, 0) + 1.0 / size
        tgt = anchor[max(score, key=score.get)] if score else (50, 50)
        pos[r] = g.place(tgt, bbs[r])
    # convert bbox centre -> footprint origin
    return {r: (pos[r][0] - (bbs[r][0] + bbs[r][2]) / 2 if not r.startswith("H") else pos[r][0],
                pos[r][1] - (bbs[r][1] + bbs[r][3]) / 2 if not r.startswith("H") else pos[r][1]) for r in pos}


# ------------------------------------------------------------------ board text
def layers_block():
    L = [(0, "F.Cu", "signal"), (4, "In1.Cu", "signal"), (6, "In2.Cu", "signal"), (8, "In3.Cu", "signal"),
         (10, "In4.Cu", "signal"), (2, "B.Cu", "signal")]
    U = [(9, "F.Adhes", "F.Adhesive"), (11, "B.Adhes", "B.Adhesive"), (13, "F.Paste", None), (15, "B.Paste", None),
         (5, "F.SilkS", "F.Silkscreen"), (7, "B.SilkS", "B.Silkscreen"), (1, "F.Mask", None), (3, "B.Mask", None),
         (17, "Dwgs.User", "User.Drawings"), (19, "Cmts.User", "User.Comments"), (21, "Eco1.User", "User.Eco1"),
         (23, "Eco2.User", "User.Eco2"), (25, "Edge.Cuts", None), (27, "Margin", None),
         (31, "F.CrtYd", "F.Courtyard"), (29, "B.CrtYd", "B.Courtyard"), (35, "F.Fab", None), (33, "B.Fab", None)]
    s = ["\t(layers"]
    s += [f'\t\t({i} {q(n)} signal)' for i, n, _ in L]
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
    x0, y0, x1, y1 = ox, oy, ox + BOARD, oy + BOARD
    out.append(f'\t(gr_rect (start {num(x0)} {num(y0)}) (end {num(x1)} {num(y1)}) (stroke (width 0.1) (type default)) '
               f'(fill no) (layer "Edge.Cuts") (uuid {q(uid("outline"))}))')
    for r in sorted(comps):
        fp = build_footprint(mods[r], r, comps[r]["value"], (ox + pos[r][0], oy + pos[r][1]),
                             pinnet.get(r, {}), codes)
        out.append("\t" + dump(fp, 1))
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
    if stubs:
        print("WARNING placeholder footprints (not in stock library):", sorted(set(stubs)))
    pos = place_all(comps, mods, nets)
    UNMATCHED.clear()
    Path(out_pcb).write_text(emit_pcb(comps, nets, mods, pos))
    if UNMATCHED:
        print("WARNING netlist pins without footprint pad:", UNMATCHED)
    return len(comps), len(nets)
