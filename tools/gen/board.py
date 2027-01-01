"""Emit kicad/imx8nano.kicad_pcb: 6-layer JLC stackup, 100x100 outline, schematic footprints with nets.

Flow: kicad-cli netlist (from the generated schematic) -> footprints from KiCad libs (+ build/imx8nano.pretty)
-> nets assigned to pads -> first-fit starting placement -> the plane zones (not routed; the zones are
emitted unfilled and KiCad fills them, see zone_rect).
Net names have the sheet-root '/' prefix stripped (schematic uses local labels).

Single-sided load: every footprint is on F.Cu, the RT1062 BGA included, so the board qualifies for
JLCPCB Economic PCBA (docs/stackup.md "Single-sided load"). The BGA keeps a fan-out apron clear of
everything, its decoupling stands in a band around the apron aimed at the balls it serves, and its
dog-bone fan-out (gen.fanout) is emitted as copper: plain through vias, none in a pad.
"""

import fnmatch
import math
import os
import re
import subprocess
import uuid as _uuid
from pathlib import Path
from . import sexp, fanout
from .footprint import DIN41612_C2_8609 as DIN_C2, RJ45_2X6 as RJ45
from .sexp import Sym, q, num

ROOT = Path(__file__).resolve().parents[2]
PCB_VERSION = "20241229"

# Outline: 100x100 mm, JLCPCB's lowest 6-layer price tier (<=100x100). All four edges carry connectors;
# see docs/backplane.md "Board outline" for the per-edge budget that makes it fit.
BOARD_X, BOARD_Y = 100.0, 100.0
ORIGIN = (60.0, 40.0)  # board top-left on the KiCad page (A3, 420x297)
HOLE_INSET = 4.0  # rear hole centres 4 mm from each edge
# The front pair cannot stay in the front corners: the 12-port field block owns the whole front
# edge, and even hanging 6.1 mm off it (footprint.RJ45_2X6["overhang"]) its 32.75 mm courtyard
# still claims the first 26.65 mm of board behind the edge -- it starts at y 73.35. The two front
# M3 holes sit inboard, just behind that courtyard: 67.5 + 4.0 (Grid.HOLE_KEEPOUT) = 71.5 clears
# the courtyard's booked box (73.1 with the placer margin) by 1.6 mm. The keep-out band moves with
# the courtyard, so the laminate the overhang frees stays usable by the placer.
# docs/backplane.md "Board outline".
HOLE_FRONT_Y = 67.5
HOLE_FP = "MountingHole:MountingHole_3.2mm_M3_Pad_Via"

# The processor. Everything is on F.Cu now (single-sided load); this is how the placer and the
# fan-out recognise the one BGA.
BGA_FP = ("BGA-196",)

# Orientation of the BGA on F.Cu. 0, not main's 180: the dog-bone fan-out plan (gen.fanout) and the
# In3 VDD_SOC island are written in the unrotated package frame (the island leaves the land field on
# its left, the fan-out asserts rotation 0), so a turned package would need both re-derived.
# design/fieldmap.py reads this for the ball positions of the field-port assignment.
BGA_ROT = 0


def is_bga(fpid):
    name = fpid.split(":", 1)[-1]
    return name.startswith(BGA_FP)


def rotate_pt(x, y, ang):
    """KiCad footprint rotation: counter-clockwise on screen (y down)."""
    a = math.radians(ang)
    c, s = math.cos(a), math.sin(a)
    return x * c + y * s, -x * s + y * c


def rot_bbox(bb, ang):
    pts = [rotate_pt(x, y, ang) for x in bb[0::2] for y in bb[1::2]]
    return (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))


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
# In3 rather than In2 for the 3V3 plane keeps In2 the only inner signal layer, referenced to the
# 3V3 plane 0.1088 mm above it, with no broadside-coupled signal pair; docs/stackup.md "Plane roles".
PLANE_NET = {"In1.Cu": "GND", "In3.Cu": "VDD_3V3", "In4.Cu": "GND"}
ZONE_EDGE = 0.25  # zone outline inset from Edge.Cuts; RULES min_copper_edge_clearance is 0.2
ZONE_CLEARANCE = 0.2  # zone to foreign copper (netclass clearance is 0.1 Default / 0.15 Power);
#                           enforced by the .kicad_dru outside U1's courtyard, see dru_text
ZONE_MIN_THICKNESS = 0.25  # no slivers: JLC's inner-layer minimum is 0.09 mm
THERMAL_GAP, THERMAL_SPOKE = 0.3, 0.5  # relief on THT pads only; SMD pads and vias connect solid

# Rails that get plane copper of their own rather than a routed track, as
# (layer, net, margin mm, zone priority): a rectangle around that net's pads, at a higher priority
# than the plane sharing the layer, so the plane fills around it. Two islands on the same layer
# whose rectangles overlap need DIFFERENT priorities, or KiCad has no rule for which net owns the
# copper where they cross -- which is why P24V sits above P24V_FIELD here.
#   VDD_SOC    -- the ~1.15 V core rail of the RT1062's internal DC-DC: L1 and C1..C7 back to U1's
#                 VDD_SOC_IN balls. Its 18 pads span 14 x 11 mm, so the island is ~2 % of the In3
#                 plane and the plane stays continuous around it.
#   P24V_FIELD -- the field supply, and deliberately *not* on In3: its 31 pads span 85 x 64 mm, so
#                 an inner island would cost most of the 3V3 plane and sit 0.1088 mm from the In2
#                 signal layer. It is also the rail the D9..D20 freewheel diodes dump 12 inductive
#                 loads into, which is current no one wants broadside to a signal layer. Every one
#                 of its pads is on F.Cu (J7's 12 THT supply contacts, those diodes, C83..C85,
#                 U14..U16, R57), and F.Cu is 1 oz against the inner 0.5 oz, so the outer pour
#                 carries twice the current of the same shape on In3.
#   BP_24V     -- the backplane feed: J6's six 24 V contacts to D6. 38 x 9 mm at the rear edge,
#                 almost all of it the DIN header's own tail field.
#   P24V       -- D6 to the TPS5430's VIN and to R57, the F1 link. 10 x 11 mm, the tightest of the
#                 four.
#
# BP_24V and P24V are pours for the same reason P24V_FIELD is, and the reason is measured rather
# than argued: `kopt check <routed> power` on the first routed board put BP_24V's narrowest
# cross-section at 0.55 mm of INNER copper -- the router had taken it across In2 as a 0.31 mm
# Power-class track -- which carries 0.47 A at a 10 C rise against this rail's published 4.24 A
# worst case (docs/backplane.md "Current budget at 24 V"). IPC-2221 wants 2.21 mm on 1 oz outer
# copper for that current, or 11.47 mm on the 0.5 oz inner layers, and no track of either width
# fits through this board. A pour on the outer layer is the only shape that does, and it is what
# the rail had on the owner's own card: copper, not a trace.
# Priorities: the three F.Cu pours overlap (D6 has one pad on BP_24V and one on P24V, so the two
# boxes cannot be disjoint), and two same-priority zones of different nets have no rule for who
# owns the copper where they cross. Smallest area wins, which is the usual convention and the one
# that loses the least copper: P24V (120 mm2) over BP_24V (380) over P24V_FIELD (5 600).
ISLANDS = (
    ("In3.Cu", "VDD_SOC", 1.0, 1),
    ("F.Cu", "P24V_FIELD", 1.0, 1),
    ("F.Cu", "BP_24V", 1.0, 2),
    ("F.Cu", "P24V", 1.0, 3),
)

# ---- JLCPCB 6-layer capabilities used as board rules (mm). Vias are JLC's smallest NO-SURCHARGE
# through via, not its capability minimum: "0.1mm or 0.15mm hole size with any size via diameter,
# and 0.2mm or 0.25mm hole size with via diameter less than 0.45mm, will cost more"
# (jlcpcb.com/capabilities/pcb-capabilities, read 2026-12-13). The owner chose 0.20 drill / 0.40
# pad, ring 0.10, accepting that surcharge (docs/stackup.md "Vias"). The Power class keeps 0.6 / 0.3:
# it carries the 24 V rails (4.24 A worst case, docs/backplane.md) where a router stitches pours and
# rail tracks, and a 0.3 mm barrel carries about 1.5 x the current of a 0.2 mm one at the same
# plating, so fewer vias per amp. No blind, buried or micro vias and no via-in-pad anywhere.
VIA_DIA, VIA_DRILL = fanout.VIA_DIA, fanout.VIA_DRILL
POWER_VIA = (0.6, 0.3)
RULES = dict(
    min_clearance=0.1,
    min_track_width=0.1,
    min_via_diameter=VIA_DIA,
    min_through_hole_diameter=VIA_DRILL,
    min_via_annular_width=round((VIA_DIA - VIA_DRILL) / 2, 4),
    min_copper_edge_clearance=0.2,
    min_hole_clearance=0.2,
    min_hole_to_hole=0.25,
    min_text_height=0.8,
    min_text_thickness=0.15,
    min_silk_clearance=0.0,
    min_connection_width=0.1,
)

# Differential pairs on this variant: 100 ohm Ethernet MDI (ETH_*) and 90 ohm USB (USB_DP/DN).
# Widths from diff_z() on F.Cu over the 0.0994 mm 3313 prepreg; see docs/stackup.md.
ETH_W, ETH_GAP = 0.16, 0.27  # diff_z -> 99.9 ohm
USB_W, USB_GAP = 0.18, 0.19  # diff_z -> 90.0 ohm


def diff_z(w, s, h=0.0994, t=0.035, er=4.1):
    """Approximate outer-layer microstrip (Hammerstad + thickness) single-ended and differential impedance, ohm."""
    weff = w + (t / math.pi) * (1 + math.log(2 * h / t))
    u = weff / h
    ee = (er + 1) / 2 + (er - 1) / 2 * (1 + 12 / u) ** -0.5
    z0 = (
        60 / math.sqrt(ee) * math.log(8 / u + u / 4)
        if u <= 1
        else 120 * math.pi / (math.sqrt(ee) * (u + 1.393 + 0.667 * math.log(u + 1.444)))
    )
    return z0, 2 * z0 * (1 - 0.48 * math.exp(-0.96 * s / h))


def project_json(name="imx8nano"):
    def nc(n, track, via, drill, clr=0.1, dpw=0.15, dpg=0.1):
        return {
            "bus_width": 12,
            "clearance": clr,
            "diff_pair_gap": dpg,
            "diff_pair_via_gap": 0.25,
            "diff_pair_width": dpw,
            "line_style": 0,
            "microvia_diameter": 0.3,
            "microvia_drill": 0.1,
            "name": n,
            "pcb_color": "rgba(0, 0, 0, 0.000)",
            "priority": 0,
            "schematic_color": "rgba(0, 0, 0, 0.000)",
            "track_width": track,
            "via_diameter": via,
            "via_drill": drill,
            "wire_width": 6,
        }

    classes = [
        nc("Default", 0.1, VIA_DIA, VIA_DRILL),
        nc("Power", 0.3, *POWER_VIA, 0.15),
        nc("Eth", ETH_W, VIA_DIA, VIA_DRILL, 0.15, ETH_W, ETH_GAP),
        nc("USB", USB_W, VIA_DIA, VIA_DRILL, 0.15, USB_W, USB_GAP),
    ]
    for i, c in enumerate(classes):
        c["priority"] = 2147483647 if c["name"] == "Default" else i
    pats = [("Power", p) for p in ("VDD_*", "NVCC_*", "P24V*", "BP_24V", "DCDC_LP")] + [
        ("Eth", "ETH_T*"),
        ("Eth", "ETH_R*"),
        ("USB", "USB_DP_SOC"),
        ("USB", "USB_DN_SOC"),
    ]
    return {
        "meta": {"filename": f"{name}.kicad_pro", "version": 1},
        "sheets": [],
        "text_variables": {},
        "board": {
            "design_settings": {
                "rules": dict(RULES),
                "track_widths": [0.0, 0.1, 0.15, 0.3],
                "via_dimensions": [
                    {"diameter": 0.0, "drill": 0.0},
                    {"diameter": VIA_DIA, "drill": VIA_DRILL},
                    {"diameter": POWER_VIA[0], "drill": POWER_VIA[1]},
                ],
                "diff_pair_dimensions": [
                    {"gap": 0.0, "via_gap": 0.0, "width": 0.0},
                    {"gap": ETH_GAP, "via_gap": 0.25, "width": ETH_W},
                    {"gap": USB_GAP, "via_gap": 0.25, "width": USB_W},
                ],
            }
        },
        "net_settings": {
            "classes": classes,
            "meta": {"version": 3},
            "net_colors": None,
            "netclass_assignments": None,
            "netclass_patterns": [{"netclass": c, "pattern": p} for c, p in pats],
        },
    }


# The one place the netclass clearances cannot hold: inside the BGA's land field. A no-surcharge
# 0.45 mm via on a site is 0.4596 mm from four 0.25 mm lands, which is 0.1096 mm of copper; the
# Power / Eth / USB classes ask 0.15. JLCPCB's own BGA row is "BGA pad to trace clearance >= 0.1 mm
# (min. 0.09 mm for multilayer boards)" (jlcpcb.com/capabilities/pcb-capabilities), so inside U1's
# courtyard -- and only there -- the clearance between two items both touching it is 0.10, the
# Default class value. The plane zones get the same 0.10 there (their own setting is 0.2 everywhere
# else): at 0.2 a plane cannot pass between two diagonal vias (0.919 - 0.45 - 2 x 0.2 = 0.069 mm,
# under the 0.25 mm fill minimum) and every plane via inside the field is cut off; at 0.10 it passes
# with 0.269 mm. docs/stackup.md "BGA fan-out".
BGA_FIELD_CLEARANCE = 0.1


def dru_text(ref="U1"):
    """kicad/imx8nano.kicad_dru: the custom rules (KiCad reads it beside the .kicad_pro).

    Units are explicit: KiCad 10 reads a bare number in a .kicad_dru as something far smaller than
    a millimetre, and a rule written `(min 0.1)` silently never fires (measured: a global
    `(min 1.0)` raised nothing, `(min 1mm)` flagged 499 items).

    Two rules. The zones carry ZONE_CLEARANCE in their own settings only inside U1's courtyard
    (zone_rect writes BGA_FIELD_CLEARANCE, because KiCad's zone setting is a floor no custom rule can
    lower); the first rule puts ZONE_CLEARANCE back for every zone-to-item pair outside it. The
    second gives two items that both touch U1's courtyard the BGA clearance."""

    def mm(v):
        return f"{v:g}mm"

    return (
        f"(version 1)\n"
        f'(rule "plane clearance outside the BGA"\n'
        f"  (condition \"(A.Type == 'Zone' && !B.intersectsCourtyard('{ref}')) || "
        f"(B.Type == 'Zone' && !A.intersectsCourtyard('{ref}'))\")\n"
        f"  (constraint clearance (min {mm(ZONE_CLEARANCE)})))\n"
        f'(rule "{ref} fan-out clearance"\n'
        f"  (condition \"A.intersectsCourtyard('{ref}') && B.intersectsCourtyard('{ref}')\")\n"
        f"  (constraint clearance (min {mm(BGA_FIELD_CLEARANCE)})))\n"
    )


# ------------------------------------------------------------------ library / netlist
def footprint_dir():
    d = os.environ.get("KICAD10_FOOTPRINT_DIR") or os.environ.get("KICAD9_FOOTPRINT_DIR")
    if d and Path(d).is_dir():
        return Path(d)
    exe = subprocess.run(["which", "kicad-cli"], capture_output=True, text=True).stdout.strip()
    if exe:  # nix wrapper script embeds the default
        m = re.search(r"KICAD\d+_FOOTPRINT_DIR-'([^']+)'", Path(exe).read_text(errors="ignore"))
        if m:
            lib = os.path.realpath(m.group(1))
            if not lib.startswith("/nix/store/"):
                raise RuntimeError(
                    f"{exe}: footprint directory {lib} is not in the Nix store; set KICAD10_FOOTPRINT_DIR"
                )
            if Path(lib).is_dir():
                return Path(lib)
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
        pads += (
            f"(pad {q(p)} thru_hole circle (at {num(x)} {num(y)}) (size 1.6 1.6) (drill 1) "
            f'(layers "*.Cu" "*.Mask"))\n'
        )
    c = '(layer "F.CrtYd") (stroke (width 0.05) (type default)) (fill no)'
    txt = (
        f'(footprint {q(name)} (version 1) (layer "F.Cu") (descr "PLACEHOLDER generated by gen.board: replace")\n'
        f'(property "Reference" "REF**" (at 0 {num(-h / 2 - 1)} 0) (layer "F.SilkS"))\n'
        f'(property "Value" {q(name)} (at 0 {num(h / 2 + 1)} 0) (layer "F.Fab"))\n'
        f"(attr through_hole)\n(fp_rect (start {num(-w / 2)} {num(-h / 2)}) (end {num(w / 2)} {num(h / 2)}) {c})\n"
        f"(fp_rect (start {num(-w / 2)} {num(-h / 2)}) (end {num(w / 2)} {num(h / 2)}) "
        f'(layer "F.SilkS") (stroke (width 0.12) (type default)) (fill no))\n{pads})'
    )
    return sexp.parse(txt)


def read_netlist(path):
    t = sexp.parse(Path(path).read_text())
    comps = {}
    for c in sexp.find(sexp.find1(t, "components"), "comp"):
        comps[sexp.find1(c, "ref")[1]] = dict(
            value=sexp.find1(c, "value")[1], fp=sexp.find1(c, "footprint")[1]
        )
    nets = {}  # name -> [(ref, pin)]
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
    # Leading atoms stay on the opening line; from the first sub-list on, every child gets its
    # own line, in order. Child order is significant (KiCad 7 writes a bare `hide` after
    # `(at ...)`), so atoms that follow a list must not be hoisted in front of it.
    head, body = [], []
    for c, p in zip(n, parts):
        if body or isinstance(c, list):
            body.append(p)
        else:
            head.append(p)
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

    Both courtyard layers count, so a library footprint drawn on the back still books its real
    courtyard; the board is single-sided, so in practice that is always F.CrtYd."""
    xs, ys = [], []
    for k in ("fp_line", "fp_rect", "fp_circle", "fp_poly", "fp_arc"):
        for g in sexp.find(mod, k):
            ly = sexp.find1(g, "layer")
            if ly and ly[1] in ("F.CrtYd", "B.CrtYd"):
                for x, y in _pts(g):
                    xs.append(x)
                    ys.append(y)
    for p in sexp.find(mod, "pad"):
        a, s = sexp.find1(p, "at"), sexp.find1(p, "size")
        if a and s:
            ax, ay, w, h = float(a[1]), float(a[2]), float(s[1]), float(s[2])
            xs += [ax - w / 2, ax + w / 2]
            ys += [ay - h / 2, ay + h / 2]
    if not xs:
        return (-1, -1, 1, 1)
    return (min(xs), min(ys), max(xs), max(ys))


# schematic pin number -> stock footprint pad name where the schematic uses its own numbering
PIN_ALIAS = {
    "USB_C_Receptacle_HRO_TYPE-C-31-M-12": {
        "1": "A1",
        "2": "B12",
        "15": "B1",
        "16": "A12",
        "3": "A4",
        "4": "B9",
        "13": "B4",
        "14": "A9",
        "6": "A5",
        "12": "B5",
        "8": "A6",
        "9": "A7",
        "10": "B6",
        "7": "B7",
        "11": "A8",
        "5": "B8",
        "17": "SH",
        "18": "SH",
        "19": "SH",
        "20": "SH",
    }
}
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
        pinnet = {**pinnet, ep: pinnet["EP"]}  # stock QFN footprints number the exposed pad N+1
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
    of board. R = 0.25 books 2.5 x 1.5 mm, which is what lets the BGA's decoupling band hold its
    caps. The cost is the `offs` spiral, which is O((2 * BOARD / R)^2) to build."""

    R = 0.25
    # Gap left between two placed courtyards. A KiCad courtyard already carries the assembly
    # clearance, so this is pure extra; 0.15 mm (was 0.25) is what the 12-port field block leaves
    # room for -- it alone is 29% of the board (docs/stackup.md "Placement density").
    MARGIN = 0.15
    HOLE_KEEPOUT = 4.0  # M3 pad is 6 mm across, so this is 1 mm of clear board round it

    def __init__(self):
        self.occ = set()
        self.reserved = set()
        n = int(max(BOARD_X, BOARD_Y) / self.R)
        self.n = n
        self.offs = sorted(
            ((dx, dy) for dx in range(-n, n + 1) for dy in range(-n, n + 1)),
            key=lambda o: o[0] ** 2 + o[1] ** 2,
        )
        for cx, cy in hole_centres():  # keep-out around the 6 mm hole pads
            k = self.HOLE_KEEPOUT
            self._mark(cx - k, cy - k, cx + k, cy + k)

    def _cells(self, x0, y0, x1, y1):
        R = self.R
        for i in range(math.floor(x0 / R), math.ceil(x1 / R)):
            for j in range(math.floor(y0 / R), math.ceil(y1 / R)):
                yield i, j

    def _mark(self, *b):
        self.occ.update(self._cells(*b))

    def release(self, b):
        """Give back the cells of a box this grid marked. Exact, because `place`/`place_at` only
        ever mark a box whose every cell was free, so no two placed boxes share a cell and no
        placed box can contain a hole keep-out cell. `reserved` is untouched: a reservation is a
        property of the board, not of the part that was allowed to ignore it."""
        self.occ.difference_update(self._cells(*b))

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

    def place(
        self, target, bb, margin=MARGIN, edge=1.0, honour_reserved=False, inside=None, fits=None, keepout=()
    ):
        """First free centre for bbox `bb` nearest `target` (board coords).

        `inside` confines the whole footprint bbox to a rectangle. It is how the BGA's decoupling
        band gets filled before anything further out: the courtyard and the fan-out apron are
        booked, so inside the band's outer box the spiral can only land in the band itself.

        `fits(cx, cy) -> bool` accepts or rejects a candidate CENTRE on top of the occupancy test.
        It is how a buck-cluster member is seated by its pad geometry -- centre-to-anchor distance
        cannot express "this pad within 3 mm of that pin" once the part may rotate -- and a search
        with `fits` never spills out of `inside`: a loop part with no legal seat is a build error,
        not a part to park elsewhere.

        `keepout` is a list of boxes the footprint bbox may not touch, in the spill-out search as
        well: unlike `inside` it is never given up when the preferred area is full."""
        w, h = bb[2] - bb[0] + 2 * margin, bb[3] - bb[1] + 2 * margin
        tx, ty = round(target[0] / self.R), round(target[1] / self.R)
        # `offs` is sorted by distance, so with an `inside` box the search can stop once the
        # spiral is farther from the target than any centre the box admits (its far corner).
        rmax2 = None
        if inside:
            far = max(
                math.hypot(x - tx * self.R, y - ty * self.R)
                for x in (inside[0], inside[2])
                for y in (inside[1], inside[3])
            )
            rmax2 = (far / self.R + 1) ** 2
        for dx, dy in self.offs:
            if rmax2 is not None and dx * dx + dy * dy > rmax2:
                break
            cx, cy = (tx + dx) * self.R, (ty + dy) * self.R
            b = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
            if b[0] < edge or b[1] < edge or b[2] > BOARD_X - edge or b[3] > BOARD_Y - edge:
                continue
            if (int(cx // self.R), int(cy // self.R)) in self.occ:
                continue  # cheap reject: the centre cell alone kills most candidates
            if inside and not (
                inside[0] <= b[0] and b[2] <= inside[2] and inside[1] <= b[1] and b[3] <= inside[3]
            ):
                continue
            if fits is not None and not fits(cx, cy):
                continue
            if any(b[0] < k[2] and k[0] < b[2] and b[1] < k[3] and k[1] < b[3] for k in keepout):
                continue
            if self.free(b, honour_reserved):
                self._mark(*b)
                return cx, cy
        if inside and fits is None:
            return self.place(
                target, bb, margin, edge, honour_reserved, keepout=keepout
            )  # box full: spill out
        raise RuntimeError(f"board full placing bbox {bb}")


ANCHORS = {  # footprint-name prefix -> target centre (board mm); everything else clusters around its main IC
    "BGA-196": (52, 42),  # RT1062
    "QFN-32": (
        76,
        40,
    ),  # Ethernet PHY, inboard of its DNP MDI pads (was y 34; at 34 its VDD_3V3 pad found no via seat once the 4-20 mA parts crowded the right side)
    "SOIC-8_5.3x5.3": (52, 60),  # QSPI boot flash, close to the MCU's SD_B1 balls
    # The 12-port field block owns the whole front edge and everything from y 73.35 forward, so
    # the left and right edge parts have to fit between the rear M3 keep-out (y <= 8.5) and the
    # relocated front one (y 63.5..71.5). Nothing is anchored into the block's courtyard.
    # The right edge is no longer a magjack: J1 is gone and that 16 x 21.5 mm is where the two DNP
    # pad clusters sit (TP_CLUSTERS below), with the rest re-flowed into what is left.
    "TI_SO-PowerPAD-8": (28, 26),  # 24 V -> 3.3 V buck, next to the backplane header
    "Crystal_SMD_3225": (40, 60),
    "Crystal_SMD_3215": (62, 56),  # 24 MHz and 32.768 kHz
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
# keep-out (y <= 8) and the relocated front one (y 63.5..71.5).
#   TP1..TP8   PHY MDI breakout + centre taps + the two LED outputs, 4 x 2, outboard of the QFN-32
#   TP9..TP17  SWD + nRESET + ONOFF/WAKEUP + VREF/3V3 + GND in the old debug header's pin order,
#              then the LPUART1 console TX/RX that the JST-SH header J4 used to carry; 4 + 4 + 1
# Mirrors ETH_PADS / DEBUG_PADS in design/rt1062_core.py; tests/test_pcb.py asserts both clusters
# are placed, are on F.Cu and keep their pitch.
TP_PITCH = 3.0
# The debug cluster is TP9 (3V3), TP13/TP14 (ONOFF, WAKEUP), TP15 (GND) and the console TP16/TP17;
# TP10..TP12 (SWDIO, SWCLK, nRESET) are gone because the same three signals are pads 2, 4 and 10 of
# the Tag-Connect pogo footprint J5 now. Slots are the cluster's grid positions, refdes -> slot.
TP_CLUSTERS = {
    "eth": ((1, 2, 3, 4, 5, 6, 7, 8), 4, (85.0, 27.0)),
    "debug": ((9, 13, 14, 15, 16, 17), 4, (85.0, 38.0)),
}


def tp_anchors():
    """{refdes: (centre, rotation, edge)} for the DNP pad clusters."""
    out = {}
    for refs, cols, (x0, y0) in TP_CLUSTERS.values():
        for i, n in enumerate(refs):
            out[f"TP{n}"] = ((x0 + TP_PITCH * (i % cols), y0 + TP_PITCH * (i // cols)), 0, None)
    return out


REF_ANCHOR = {
    "J6": ((BOARD_X / 2, 10.8), 0, "rear"),  # DIN 41612 backplane header
    # The one 12-port field block, centred on the front edge on its card-edge datum: the mating
    # face hangs RJ45["overhang"] = 6.1 mm off the board (the hole-edge rule that sizes the
    # overhang lives with the footprint, tools/gen/footprint.py). Its courtyard is 89.66 x 32.75 mm
    # (the shield-tab pads overhang the 87.18 mm body), 26.65 mm of it on the laminate. Nothing
    # else can share the front edge -- see docs/field-io.md.
    "J7": ((BOARD_X / 2, 83.0), 0, "front"),
    # andon stack: the 6 mm strip right of the field block, above the relocated M3 hole at y 67.5
    "D2": ((97.3, 71.0), 0, None),
    "D3": ((97.3, 75.0), 0, None),  # red / yellow
    "D4": ((97.3, 79.0), 0, None),
    "D5": ((97.3, 83.0), 0, None),  # green / white, F.Cu
    # USB-C: same courtyard asymmetry as an RJ45 (opening at +y), so rotation 270 aims it at -x.
    "J2": ((5.3, 30.0), 270, "left"),
    # microSD: the card goes in from the footprint's -y side (its outline on F.Fab runs to
    # y = -9.7, past the contact row), so rotation 90 aims the slot at -x and the inserted card
    # hangs 3.2 mm off the left edge. Anchored by refdes like the USB-C jack: as a footprint-
    # anchored part it was free for `refine` to move, and with the processor on F.Cu the pull of
    # the six SD nets walked it to mid-board, slot facing the backplane header.
    "J3": ((7.2, 47.0), 90, "left"),
    # Qwiic connector: JST SH side entry, opening at +y like the USB-C jack, so rotation 90 aims it
    # at +x and the cable leaves the right edge. Right edge, below the DNP pad clusters.
    "J4": ((95.0, 56.0), 90, "right"),
    # Tag-Connect pogo footprint J5: copper only, no part to overhang; long axis along the right
    # edge so the cable's plug head (courtyard 12.4 x 6.7 mm) stands over the laminate and the
    # cable can leave towards the edge. Outside the BGA band (U1 is at (52, 42)), above the pads.
    "J5": ((93.0, 15.5), 90, None),
    **tp_anchors(),
}
EDGE_TOL = 2.0  # mm: how far a mating face may sit inside its board edge
# Footprints whose pads keep a bigger clearance than the netclass to every other net's copper: the
# Tag-Connect pogo pads want 0.020 in (0.508 mm) of nothing around each contact, or the spring pin
# lands on a via's rim (footprint.TC2050["clearance"]). The generated plane-pad vias honour it.
PAD_KEEPOUT = {"J5": 0.508}

# Card-edge connectors, whose position on their edge is COMPUTED and asserted, never searched: a
# gap there is not a tolerance, it is a mis-built card. Both are right-angle parts that hang their
# housing off the card, but each overhang has a different authority, so each has its own reader
# (edge_datum):
#
#   J6, the DIN 41612 C/2 backplane header -- the HOUSING OVERHANGS the card edge by 7.44 mm and
#       only the flange/tail field is on the laminate. That is how the part is drawn (see
#       DIN41612_C2_8609 in tools/gen/footprint.py) and how the owner's production card is built;
#       the backplane receptacle swallows the overhanging shroud when the card seats. Making the
#       face flush instead pushes every contact 7.44 mm further into the card and leaves the
#       shroud nothing to plug into.
#
#   J7, the 12-port field block -- the mating face hangs RJ45["overhang"] = 6.1 mm off the front
#       edge, like J6 hangs off the rear. Here the overhang is the owner's RULE, not a vendor
#       drawing: extend the block as far as every footprint hole keeping >= 3.0 mm of laminate
#       between its DRILL EDGE and the board edge allows. The peg row binds:
#       10.8 - 3.25/2 - 3.0 = 6.175 mm, floored to the 0.1 mm grid. The derivation lives with the
#       footprint (footprint.RJ45_HOLE_EDGE_MARGIN, RJ45["overhang_max"]).
#
# EDGE_OVERHANG lists the refdes allowed to break the "courtyard stays on the board" rule -- the
# two documented exceptions to it; tests/test_pcb.py keeps each exception honest by checking that
# the copper stays inside with the fab's copper-to-edge clearance and that every J7 hole edge
# keeps its 3.0 mm of board.
EDGE_FLUSH = ("J6", "J7")
EDGE_FLUSH_TOL = 0.1
EDGE_OVERHANG = ("J6", "J7")


def din_card_edge(mod, spec=DIN_C2):
    """Local y of the DIN header's card-edge datum, read off the footprint's own row-a pads.

    The drawing puts row a 5.3 mm behind the PCB front edge, so the datum is that far in front of
    the row-a pad line. Derived from the placed pads rather than hard-coded, so a change of
    footprint moves the datum with it instead of silently mis-placing the part."""
    ys = [
        float(sexp.find1(p, "at")[2])
        for p in sexp.find(mod, "pad")
        if isinstance(p[1], str) and p[1][:1] == spec["rows"][0] and p[1][1:].isdigit()
    ]
    assert len(ys) == spec["positions"], ("row-a pads", len(ys))
    return min(ys) - spec["edge_to_row_a"]


def rj45_card_edge(mod, spec=RJ45):
    """Local y of the 12-port block's card-edge datum, read off the footprint's own NPTH pegs.

    The board edge sits spec["overhang"] behind the mating face, and the face is face_to_peg in
    front of the peg row. Reading the peg row off the placed pads (local y 0 today) keeps the
    datum attached to the footprint, like din_card_edge, so a footprint change moves the datum
    with it instead of silently mis-placing the part."""
    ys = {round(float(sexp.find1(p, "at")[2]), 6) for p in sexp.find(mod, "pad") if p[2] == "np_thru_hole"}
    assert len(ys) == 1, ("peg row", sorted(ys))
    return ys.pop() + spec["face_to_peg"] - spec["overhang"]


def edge_datum(ref, mod, bb):
    """Distance from the leading (board-edge-facing) side of `bb` back to the part's card-edge
    datum: 0 for a part whose mating face is the board edge, > 0 for one that overhangs."""
    if ref not in EDGE_OVERHANG:
        return 0.0
    # Each card-edge reader below works in the footprint's own frame, so it is only correct for
    # the edge and rotation its part is anchored at; anything else needs the datum resolved on its
    # own axis first, so fail loudly rather than place an overhanging part millimetres wrong.
    edge, rot = REF_ANCHOR[ref][2], REF_ANCHOR[ref][1]
    if ref == "J6":  # DIN header: mating face at -y, datum behind the leading (min-y) side
        assert (edge, rot) == ("rear", 0), (ref, REF_ANCHOR[ref])
        return din_card_edge(mod) - bb[1]
    # 12-port field block: mating face at +y, datum behind the leading (max-y) side
    assert ref == "J7" and (edge, rot) == ("front", 0), (ref, REF_ANCHOR[ref])
    return bb[3] - rj45_card_edge(mod)


def flush_centre(bb, edge, target, datum=0.0):
    """Bbox centre that puts the part's card-edge datum exactly on the named board edge.

    `datum` is the distance from the leading side of `bb` back to that datum (see edge_datum): at 0
    the bbox's leading side lands on the edge, and above 0 the bbox hangs that far off the board.
    Only the axis the edge constrains is replaced; the other comes from `target`, so a flush part is
    still positioned along its edge by its anchor."""
    w, h = bb[2] - bb[0], bb[3] - bb[1]
    x, y = target
    return {
        "rear": (x, h / 2 - datum),
        "front": (x, BOARD_Y - h / 2 + datum),
        "left": (w / 2 - datum, y),
        "right": (BOARD_X - w / 2 + datum, y),
    }[edge]


# ---- converter clusters
# A switching converter is a pair of fast current loops, not just nets: PH -> L -> COUT -> GND ->
# catch diode -> PH, and VIN -> CIN -> GND. Wire length alone cannot see that -- HPWL prices the
# feedback divider and the switch node alike -- so first-fit + refine spread the TPS5430's loop
# parts over 20 mm of board (catch diode 9.6 mm from the PH pin, inductor 16.4, output cap 19.8).
# Each cluster names its IC by footprint prefix and its loop parts by connectivity, and place_all
# seats every member before the first-fit crowd exists to take the space. Rule fields, first match
# per part wins:
#   role   name other rules' pad anchors refer to (and the handle the tests use)
#   ref    refdes prefix: a catch diode is a D on the switch node; the TVS is a D on the input
#          rail and stays with the P24V pour instead
#   net    fnmatch pattern the part must have a net matching
#   also   a net the part must also touch (selects the loop caps: two-pin rail-to-GND)
#   value  fnmatch on the BOM value, for a part whose nets are global rails (the bulk output cap
#          lives on VDD_3V3/GND, which every decap on the board shares)
#   pads   PAD-TO-PAD loop rules, (member net, target mm, relaxed mm, anchor roles): the member's
#          own pad on `member net` must land within `target` (pad centre to pad centre) of the
#          nearest pad of that net on an anchor -- "ic" is the owner, any other name the members
#          of that role, so the output cap measures to the INDUCTOR's output pad, not to an IC pin
#          it does not have. All of a rule's constraints bind at once; the part may rotate in 90
#          degree steps. If no seat meets every `target` the search reruns at `relaxed` -- each
#          relaxation is a measured geometric impossibility, documented in docs/stackup.md "The
#          buck cluster" -- and a part with no seat at `relaxed` fails the build.
#   r      for rules without `pads`: window half-width, mm, bounding the part's CENTRE around the
#          IC's pads of the shared nets (the IC's own centre when it has no pin on any of them).
#          For rules with `keep` it is also the reservation radius.
#   keep   reserve the +/- r box around the IC's pads of the shared nets against non-cluster
#          parts, so the loop area still exists when the member seats
#   toward for rules without `pads`: a net of the member whose far end (the nearest placed pad
#          of that net on another part) decides which side of the window it is aimed at
# Rule order is placement order AND anchor order: the spots against the IC are scarce, so the loop
# parts claim them in loop priority -- catch diode, bootstrap, input caps -- and a rule that
# anchors on another role (the output cap on the inductor) must come after it.
# tests/test_pcb.py::test_the_buck_cluster_* assert the distances in mm; docs/stackup.md
# "The buck cluster".
# Relaxed limits of the buck cluster rules that changed when the output filter went all-ceramic.
# Each is a measured figure, pinned by tests/test_pcb.py BUCK_LOOPS. The one polymer can held
# 9 / 7 mm; six 1206 bodies cannot all stand that close to one inductor pad. The search was run at
# 9/7, 11/9 and 12/10 and each left the fifth or sixth cap without a seat; at 14/12 the six measure
# 2.8..13.4 mm to the inductor's output pad (three of them inside 5.5) and 5.9..11.8 mm to the
# catch diode / IC ground. They are in parallel on a pour and return through the GND plane under
# them, so the caps at the back add capacitance, not switching-loop area.
COUT_VOUT_MM, COUT_GND_MM = 14.0, 12.0
FB_WINDOW_MM = 6.0

CLUSTERS = (
    {
        "ic": "TI_SO-PowerPAD-8",  # TPS5430, the 24 V -> 3.3 V buck
        "rules": (
            # The catch diode conducts the full inductor current every switching cycle: its cathode is
            # the PH node, its anode the power ground. Both ends pad-to-pad at the pins they serve.
            dict(
                role="catch",
                ref="D",
                net="BUCK_PH",
                also="GND",
                r=5.0,
                keep=True,
                pads=(("BUCK_PH", 3.5, 3.5, ("ic",)), ("GND", 3.5, 3.5, ("ic",))),
            ),
            # Bootstrap cap: the BOOT trace is the noise-sensitive end and holds its 3 mm. The PH end
            # relaxes to 8: the one seat with both pads <= 3 (astride the package top, "the crown")
            # is geometrically inside the only band where the catch diode can hold 3.5/3.5, and the
            # diode's amp-scale loop outranks the boot cap's mA refresh charge.
            dict(
                role="boot",
                ref="C",
                net="BUCK_BOOT",
                r=5.0,
                keep=True,
                pads=(("BUCK_BOOT", 3.0, 3.0, ("ic",)), ("BUCK_PH", 3.0, 8.0, ("ic",))),
            ),
            # Input bypass: the loop the datasheet calls out first. U6's courtyard affords exactly one
            # seat with both pads <= 3 (the VIN/GND flank), and the task of holding it goes to a 10 uF
            # by size order; the second 10 uF relaxes to VIN 5.5 (its VIN run is P24V pour copper) but
            # keeps its ground on the same via row at 3.
            dict(
                role="cin",
                ref="C",
                net="P24V",
                also="GND",
                value="10u*",
                r=5.0,
                keep=True,
                pads=(("P24V", 3.0, 5.5, ("ic",)), ("GND", 3.0, 3.0, ("ic",))),
            ),
            # The 100n HF bypass would like the flank seat too; with the 10 uF holding it (the task's
            # stated priority) it relaxes to 5/5 and tucks into the next gap along the VIN side.
            dict(
                role="cin_hf",
                ref="C",
                net="P24V",
                also="GND",
                r=5.0,
                keep=True,
                pads=(("P24V", 3.0, 5.0, ("ic",)), ("GND", 3.0, 5.0, ("ic",))),
            ),
            # Inductor: PH pad to PH pin. 4 is unreachable once the catch diode owns the band above
            # U6 and the 10 uF the VIN/GND flank: every centre whose pad would come within 4 needs
            # cells one of them has booked, and the 6.6 mm body cannot get its pad closer than ~5.6
            # from any centre left. 6 keeps the PH island one compact corner.
            dict(role="ind", ref="L", net="BUCK_PH", pads=(("BUCK_PH", 4.0, 6.0, ("ic",)),)),
            # The entry Schottky (BP_24V -> P24V) is the one part with a pad on both 24 V pours, so
            # wherever it drifts, BOTH rectangles follow. It seats BEFORE the output caps: six 1206s
            # are a crowd of their own, and placed first they took the band behind J6 and left the
            # Schottky 23.6 mm from its contact (tools/path_metric.py "24V" series, limit 12).
            # Seated right after the loop parts it takes
            # the band between J6's tail field and the buck, which is the order the entry path wants
            # (tools/path_metric.py "24V") and what keeps the BP_24V pour against the header.
            # r=9, not 8: the loop parts now own the ring around U6, and the Schottky's seat on the
            # entry path -- the band between D8 and J6's tail -- starts 0.6 mm outside an 8 mm window.
            # toward="BP_24V": inside its window the Schottky takes the side facing J6's 24 V
            # contacts. Aimed at the window centre it used to land there only because the polymer can
            # held the nearer seats; with the can gone it sat on the far side of U6, 16.8 mm of
            # surge-exposed BP_24V copper from the contact instead of 6.6.
            dict(role="entry", ref="D", net="BP_24V", r=9.0, toward="BP_24V"),  # entry Schottky
            dict(role="fuse", ref="R", net="P24V", also="P24V_FIELD", r=8.0),  # F1 fuse-link position
            # Output caps, anchored on the INDUCTOR's output pad and on the power ground they share
            # with the catch diode -- U6 has no VDD_3V3 pin, which is exactly the hole the old
            # centre-to-IC rule fell through. Six 10 uF 1206 ceramics now stand where the one 6.3 mm
            # polymer can stood (docs/economy-bom.md "Buck output filter"); they are told apart from
            # every other VDD_3V3 decoupler by value, and from the two input 10 uF by net (the `cin`
            # rule above has already taken those).
            dict(
                role="cout",
                ref="C",
                net="VDD_3V3",
                also="GND",
                value="10u*",
                pads=(("VDD_3V3", 5.0, COUT_VOUT_MM, ("ind",)), ("GND", 5.0, COUT_GND_MM, ("catch", "ic"))),
            ),
            # Before the TVS: the divider is a loop element (the FB node is the noise-sensitive
            # input), so it outranks a part that is only here for the pour's shape -- measured, the
            # TVS otherwise took the south-west corner and pushed two of the five resistors past 5 mm
            # from the FB pin. Its window centres on U6's FB pad (the owner's pads matching the
            # rule's own net), not on U6's centre.
            dict(role="fb", ref="R", net="BUCK_FB*", r=FB_WINDOW_MM),  # feedback divider + R3
            # The ceramic-output compensation capacitors (C6 across R1, C7 in series with R3, C4 on
            # VSENSE) hang on the same node and share the divider's window.
            dict(role="fbc", ref="C", net="BUCK_FB*", r=FB_WINDOW_MM),
            # Last of the cluster: the TVS clamps across the rail rather than carrying a loop, so it
            # takes whatever seat the loop and the divider leave. It still rides along so the P24V
            # pour stays one small rectangle: the pour is sized from its pads' bounding box, and a
            # TVS that drifts across the board drags hundreds of mm^2 of F.Cu with it (and inverted
            # the smallest-pour-wins priority order).
            dict(role="tvs", ref="D", net="P24V", also="GND", r=9.0),  # entry TVS
        ),
    },
)


# ---- connector guards
# A protection part belongs at the connector contact it protects, ahead of everything else on the
# channel: a PSM712 that stands 20 mm inboard of its port clamps a surge only after the surge has
# crossed 20 mm of track past everything else, and a flyback diode across the board from its
# contact turns the inductive kick into a board-sized loop. CONNECTOR_PULL alone could not deliver
# that -- measured with tools/path_metric.py, the refine equilibrium left the DI/AI clamp diodes
# 32..64 mm from their contacts and the USB ESD array 51.6 mm from J2, because a clamp's channel
# net does not itself touch the connector and the receiving IC pulls the whole node inboard.
#
# So, like CLUSTERS, the guard parts are named by connectivity and placed before the first-fit
# crowd exists to take the space: each is aimed at the connector's OWN pad of its channel net, and
# the spiral finds the nearest legal cell behind the connector's courtyard (J7's contacts sit
# 7..14 mm inside its 32.5 mm-deep body, so that courtyard edge -- not zero -- is the floor on the
# distance; tests/test_pcb.py sets its thresholds from that geometry). Guards skip `refine` for
# the same reason cluster members do: the pull pass would trade the contact seat for wire length.
#
# Rule fields, first match per part wins, rule order = placement order (first element on the
# path seats first, so it gets the row nearest its contact):
#   conn   the connector refdes the part guards
#   ref    refdes prefix
#   net    anchored regex; the part must have a pad on a matching net
#   via    optional regex template (re.Match.expand on the `net` match) giving the CONNECTOR net
#          whose pad anchors the part, for the second rank of a channel -- the parts of a node one
#          hop inboard (a DI clamp lives on DI<i>, but its contact is J7's pad on DI<i>_FLD).
#          Without `via` the matched net itself must be on the connector.
GUARDS = (
    dict(conn="J2", ref="U", net=r"USB_D[PN]_SOC"),  # USB ESD array
    dict(conn="J7", ref="D", net=r"(?:TX|RX)[AB]_[PN]|CAN\d+_[HL]"),  # PSM712 pair arrays
    dict(conn="J7", ref="R", net=r"RX[AB]_[PN]|CAN\d+_[HL]"),  # 120R pair terminations
    dict(conn="J7", ref="D", net=r"DO\d+"),  # DO flyback diodes
    dict(conn="J7", ref="R", net=r"DI\d+_FLD"),  # DI divider top 4k7
    dict(conn="J7", ref="R", net=r"AI\d+"),  # AI 120R shunt + 120R series
    dict(conn="J7", ref="D", net=r"(DI\d+)", via=r"\1_FLD"),  # DI clamp diodes
    dict(conn="J7", ref="D", net=r"(AI\d+)_S", via=r"\1"),  # AI clamp diode pairs
    dict(conn="J7", ref="Q", net=r"DO\d+"),  # output FETs: drain = contact
    # The receiving ICs seat behind their own port's protection ranks: each 74HC14 serves exactly
    # one port's six dividers and each transceiver one port's pairs. Left to the big-part
    # first-fit they anchored at board centre, landed NORTH of U1 (the guards had the south), and
    # dragged all 18 DI<i>_N nets across the BGA fan-out (congestion peak 9.37 against 7.13).
    # They rank above the gate/divider-bottom resistors because an IC needs a courtyard-sized free
    # rectangle while an 0402 fits any gap, and lane=False because by now their own lane is full
    # and ring packing from the contact finds the slack beside the quiet ports.
    dict(conn="J7", ref="U", net=r"(?:TX|RX)[AB]_[PN]|CAN\d+_[HL]", lane=False),
    dict(conn="J7", ref="U", net=r"(DI\d+)", via=r"\1_FLD", lane=False),
    dict(conn="J7", ref="R", net=r"(DO\d+)_GR", via=r"\1"),  # gate 120R + 100k pulldown
    dict(conn="J7", ref="R", net=r"(DI\d+)", via=r"\1_FLD"),  # 2 x 1k5 divider bottom
    # NOT the per-channel 100n / 4u7 anti-alias caps: they are filters, not protection, and the
    # band behind J7's courtyard does not hold them as well -- guarded, they overflowed it (the
    # last-placed 4u7 measured 45 mm out) and pushed the clamps with them. The crowd aims them at
    # their channel's contact anyway and `refine` then pulls each onto its own node's parts.
)


# A small guard is confined to a LANE perpendicular to its connector's edge, centred on its
# contact: without it the spiral packs each rule's parts in rings and a crowded channel cascades
# sideways into the next port's seats. GUARD_LANE = 7.0 is half the field block's 13.98 mm port
# pitch, so a port's channels stay out of the neighbouring port's lane. GUARD_DEPTH bounds how far
# down the lane a guard may be pushed before it is better off beside its port than 30 mm behind
# it: an upper-row and a lower-row port stack in the SAME column (port 3 sits over port 9), and
# with full-height lanes the overloaded shared columns drove parts to mid-board (a DI divider top
# measured 49 mm from its contact). A guard whose lane is full spills to plain ring packing
# (Grid.place retries without `inside`), which then finds the slack beside the quiet ports.
GUARD_LANE = 7.0
GUARD_DEPTH = 28.0


def guard_plan(comps, nets, taken=()):
    """{ref: (connector, connector_net, rule_index)} for GUARDS.

    Matched on the netlist alone, exactly like cluster_plan: a part qualifies when its refdes
    starts with `ref`, one of its nets fullmatches `net`, and the derived connector net (the match
    itself, or `via` expanded from it) really has a pad on `conn` -- so a rule can never aim a
    part at a contact that does not exist."""
    conn_nets = {}
    nets_of = {}
    for n, nodes in nets.items():
        for r, _ in nodes:
            nets_of.setdefault(r, set()).add(n)
            if r in {g["conn"] for g in GUARDS}:
                conn_nets.setdefault(r, set()).add(n)
    plan = {}
    for i, rule in enumerate(GUARDS):
        pat = re.compile(rule["net"])
        for r in sorted(comps):
            if (
                r in plan
                or r in taken
                or r in REF_ANCHOR
                or r == rule["conn"]
                or not r.startswith(rule["ref"])
                or is_bga(comps[r]["fp"])
            ):
                continue  # (the processor is the far end, never a guard)
            for n in sorted(nets_of.get(r, ())):
                m = pat.fullmatch(n)
                if not m:
                    continue
                cnet = m.expand(rule["via"]) if "via" in rule else n
                if cnet in conn_nets.get(rule["conn"], ()):
                    plan[r] = (rule["conn"], cnet, i)
                    break
    return plan


def cluster_plan(comps, nets):
    """{owner_ref: {member_ref: (anchor_nets, rule)}} for CLUSTERS.

    anchor_nets are the member's nets the owner also has, GND excluded: the member's window is
    centred on the owner's pads of those nets, or on the owner itself when the member reaches it
    only through a net the owner has no pin on (the lower feedback resistors, the output cap)."""
    nets_of = {}
    for n, nodes in nets.items():
        for r, _ in nodes:
            nets_of.setdefault(r, set()).add(n)
    plan = {}
    for spec in CLUSTERS:
        own = [r for r, c in comps.items() if c["fp"].split(":", 1)[-1].startswith(spec["ic"])]
        if len(own) != 1:
            raise RuntimeError(f"cluster IC {spec['ic']!r}: expected exactly one owner, got {own}")
        owner, members = own[0], {}
        for r, c in comps.items():
            if r == owner or r in REF_ANCHOR or r.startswith("H"):
                continue
            for rule in spec["rules"]:
                if not r.startswith(rule["ref"]):
                    continue
                ns = nets_of.get(r, set())
                if not any(fnmatch.fnmatchcase(n, rule["net"]) for n in ns):
                    continue
                if rule.get("also") and rule["also"] not in ns:
                    continue
                if rule.get("value") and not fnmatch.fnmatchcase(c["value"], rule["value"]):
                    continue
                members[r] = (sorted((ns & nets_of[owner]) - {"GND"}), rule, spec["rules"].index(rule))
                break
        plan[owner] = members
    return plan


# A part may stand in the decoupling band around the BGA only if it is a two-terminal part this small:
# the band exists for the BGA's decoupling, not for the next IC the placer happens to pull inwards.
DECAP_MAX_PADS, DECAP_MAX_AREA = 2, 10.0  # mm^2 of courtyard; admits 0402..0805 and SOD-323

# Single-sided load: the BGA is on F.Cu, so the board around it carries three things in order.
#   1. FANOUT_APRON: kept clear of every part, all round the 11 x 11 mm courtyard. The courtyard is
#      already 1.15 mm beyond the outer lands, so the F.Cu fan-out (rings 0/1 and the dog-bones of
#      the outer rings, gen.fanout) has 1.15 + 0.5 = 1.65 mm of free copper to spread into before it
#      meets a part, and the corner vias of the four corner GND balls sit in it.
#   2. BGA_CHANNEL: a 2.5 mm ring beyond the apron that only the BGA's decoupling may enter (a reserve,
#      honoured by everything else). That is where the caps go, rail pad towards the package, aimed
#      at the balls of their rail (`decap_band_target`), so the loop is cap -> via -> plane -> the
#      ball's dog-bone via, 1.65..4.15 mm from the land field. 2.5 and not 2.0 because an 0402
#      standing radially books 1.86 + 2 x 0.125 mm plus grid rounding, which 2.0 cannot hold.
#   3. beyond it, the rest of the board. Measured before the ring existed, the placer parked a
#      SOIC-8 flush against the BGA and left the fan-out nowhere to go.
FANOUT_APRON = 0.5
BGA_CHANNEL = 2.5


def pad_centroid(mod, pad_names):
    """Mean local (x, y) of the named pads of a footprint, or None."""
    pts = [
        (float(sexp.find1(p, "at")[1]), float(sexp.find1(p, "at")[2]))
        for p in sexp.find(mod, "pad")
        if p[1] in pad_names
    ]
    if not pts:
        return None
    return sum(x for x, _ in pts) / len(pts), sum(y for _, y in pts) / len(pts)


# ---- refinement
# Every net a zone serves rather than a track: the three planes and the four ISLANDS rails. Used by
# the BGA decoupling test below and by tools/place_metric.py, which must not count a pour's pad bounding
# box as wire length.
ZONE_NETS = frozenset(PLANE_NET.values()) | {net for _l, net, _m, _p in ISLANDS}
# Nets that must not pull on `refine`, which is NOT the same set. What disqualifies a net from the
# pull is being big, not being a zone: every part on the board touches GND and most touch VDD_3V3,
# so a centroid that counted them would drag the whole load to the middle of the board and leave
# the real connectivity -- which is what costs copper -- unimproved. P24V_FIELD is in here because
# it spans a quarter of the board by design. BP_24V and P24V are pours too but are NOT in here: a
# pour wants its parts close for exactly the reason a track does, only more so, because the pour is
# sized from their bounding box and every extra millimetre of it is F.Cu the router loses.
NO_PULL = frozenset({"GND", "VDD_3V3", "VDD_SOC", "P24V_FIELD"})
NOT_A_NET = frozenset({"NC"})

# Nets whose length the board cares about, as a multiplier on the clique weight. The netclasses in
# project_json are not enough on their own: the FlexSPI bus and the crystals are Default class
# there because they have no impedance target, but the flash still has to sit at the FlexSPI balls
# and a crystal that is not tight against its oscillator pins does not start. Matched anchored, in
# order, first match wins.
PULL_WEIGHT = (
    (r"XTAL\d+_[IO]", 8.0),  # load caps and bias R tight to the ball
    (r"DCDC_LP", 8.0),  # the on-chip buck's inductor: HDG sec.3 wants it
    (r"ETH_.*|RMII_.*|ENET_.*", 4.0),  # 100 ohm MDI pairs and the RMII bus
    (r"USB_D[PN](_SOC)?", 4.0),  # 90 ohm pair
    (r"FLASH_.*", 3.0),  # FlexSPI A, the boot path
    (r"SD_(CMD|CLK|D[0-3])", 2.0),
)  # USDHC1
# Parts whose pads are this board's outside world: the two card-edge connectors and the USB-C jack.
# A net that reaches one of them pulls harder, which is what puts a protection or series element at
# the connector it protects instead of halfway to the processor -- the PSM712 arrays on the RS-422
# and CAN pairs, the USB ESD array, the 4k7/750R field-input dividers and their clamp diodes. It is
# also the rule that aims each field-I/O channel at the J7 port contact that channel serves.
HOT_PULL = 8.0  # the tier of PULL_WEIGHT that places before the big parts (place_all)
EDGE_CONNECTORS = ("J2", "J6", "J7")
CONNECTOR_PULL = 3.0


def pull_weight(net, nodes):
    """How hard one net pulls its parts together in `refine`.

    Base is the clique weight 1 / (nodes - 1), so a two-pin net pulls at full strength and a 30-way
    bus at 1/29 per member; PULL_WEIGHT and CONNECTOR_PULL then say what this board cares about."""
    w = 1.0 / max(1, len(nodes) - 1)
    for pat, k in PULL_WEIGHT:
        if re.fullmatch(pat, net):
            w *= k
            break
    if any(r in EDGE_CONNECTORS for r, _ in nodes):
        w *= CONNECTOR_PULL
    return w


# How many sweeps of the board the refinement makes. Measured with tools/place_metric.py, HPWL in
# mm against generation time, everything else on this commit:
#
#   rounds   0        1        2        3        4        6
#   HPWL     12 456   11 192   10 578   10 440   10 414   10 401
#   seconds  15       23       29       36       43       55
#
# Four, because rounds five and six buy 13 mm of the 10 414 and make the congestion peak worse
# (8.118 -> 8.316): past the fourth sweep the pass is only trading length for crowding. Each round
# moves a part only when the move shortens that part's own weighted pull, so the HPWL sequence is
# monotonic and more rounds can never undo the work, only cost time.
REFINE_ROUNDS = 4


def refine(pos, slots, nets, net_refs, pad_local, origin_of, rounds=REFINE_ROUNDS):
    """Pull every movable part onto the parts it is wired to, one part at a time.

    First-fit placement aims each part at one anchor -- the main IC of its strongest net -- which
    is why the generated board used to put all twelve output FETs in a heap at the centre of the
    field block instead of each one behind the port contact it drives. This is the standard fix:
    iterate, and give each part the weighted centroid of the pads it actually connects to.

    For part `r` and each of its nets `n`, the target is the centroid of `n`'s pads that are NOT on
    `r`, weighted 1 / (nodes(n) - 1) -- the clique model, so a two-pin net pulls at full strength
    and a 30-way bus pulls at 1/29 per member. The part moves to the nearest free position to the
    weighted mean of those targets, and the move is kept only if it lowers the same weighted sum of
    distances. That makes the pass monotonic: it cannot make a part worse, and it cannot make the
    placement illegal because every move goes through `Grid.place`, which is the only thing that
    books cells.

    `slots[ref]` is how the part was booked -- (grid, bb, margin, edge, honour_reserved, inside) --
    so a part re-placed here obeys exactly the constraints it was first placed under: a decoupling
    cap in the BGA's band stays in that band, and a part that had to honour the escape channel
    still honours it.
    """

    def pad_board(r, n):
        ox, oy = origin_of(r)
        return [(ox + dx, oy + dy) for dx, dy in pad_local[(r, n)]]

    def targets(r):
        """[(weight, x, y)] -- one per net of `r` that has pads elsewhere on the board."""
        out = []
        for n in net_refs.get(r, ()):
            pts = [p for r2 in nets_at[n] if r2 != r for p in pad_board(r2, n)]
            if pts:
                out.append((weight[n], sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)))
        return out

    def cost(c, tg):
        return sum(w * math.dist(c, (x, y)) for w, x, y in tg)

    weight = {n: pull_weight(n, nodes) for n, nodes in nets.items()}
    nets_at = {n: sorted({r for r, _ in nodes}) for n, nodes in nets.items()}
    # Heaviest parts first: a part with a strong pull should claim its spot before the ones that
    # only want to be near it, and the order has to be deterministic (the board is generated).
    movable = sorted(slots, key=lambda r: (-sum(weight[n] for n in net_refs.get(r, ())), r))
    moved = 0
    for _rnd in range(rounds):
        for r in movable:
            tg = targets(r)
            if not tg:
                continue
            w = sum(t[0] for t in tg)
            tx = sum(t[0] * t[1] for t in tg) / w
            ty = sum(t[0] * t[2] for t in tg) / w
            before = cost(pos[r], tg)
            g, bb, margin, edge, hon, inside = slots[r]
            old = box_of(pos[r], bb, margin)
            g.release(old)
            try:
                new = g.place((tx, ty), bb, margin, edge, hon, inside)
            except RuntimeError:
                new = None
            if new is None or cost(new, tg) >= before - 1e-6:
                if new is not None:
                    g.release(box_of(new, bb, margin))
                g._mark(*old)
            else:
                pos[r] = new
                moved += 1
    return moved


def box_of(centre, bb, margin):
    """The cell box `Grid.place` books for bbox `bb` placed at `centre` with `margin`."""
    w, h = bb[2] - bb[0] + 2 * margin, bb[3] - bb[1] + 2 * margin
    return (centre[0] - w / 2, centre[1] - h / 2, centre[0] + w / 2, centre[1] + h / 2)


def decap_band_target(bga_mod, balls, k, half, avoid_left=False):
    """Where the k-th decoupling cap of a rail goes, relative to the BGA centre, and which side.

    The rail's balls are taken outermost first (the ones nearest a package edge are the ones a cap
    beside the package can actually be close to), and the k-th cap is aimed at ball k modulo their
    number, projected radially onto the middle of the decoupling band. So the caps of a rail spread
    along the edges nearest its balls, one per ball before any ball gets a second -- the
    single-sided equivalent of HDG Table 2's "next to balls F6, F7, F8". When `avoid_left` is set
    (VDD_3V3, because the In3 VDD_SOC island owns the strip left of U1), balls that would project
    onto the left edge project onto the top or bottom edge instead."""
    pts = {
        p[1]: (float(sexp.find1(p, "at")[1]), float(sexp.find1(p, "at")[2]))
        for p in sexp.find(bga_mod, "pad")
        if p[1] in balls
    }
    order = sorted(pts, key=lambda b: (-max(abs(pts[b][0]), abs(pts[b][1])), b))
    x, y = pts[order[k % len(order)]]
    d = half + FANOUT_APRON + BGA_CHANNEL / 2
    side = ("left" if x < 0 else "right") if abs(x) > abs(y) else ("top" if y < 0 else "bottom")
    if avoid_left and side == "left":
        side = "bottom" if k % 3 == 0 else "top"
        return (max(-d, min(d, x)), -d if side == "top" else d), side
    t = d / max(abs(x), abs(y), 1e-9)
    return (x * t, y * t), side


SOC_CAP_STEP = 1.25  # mm along the band between VDD_SOC caps (an 0402 courtyard is 0.94 tall)


def soc_band_target(k, half):
    """The k-th VDD_SOC cap: on the LEFT side of the band, alternating above and below the island's
    spine (fanout.SOC_SPINE), because that is where the In3 VDD_SOC island leaves the land field
    (soc_island_rects): the caps sit on the island, not across the 3V3 plane from it."""
    y0 = fanout.site_xy(fanout.SOC_SPINE, 0)[1]
    step = (k + 1) // 2 * (1 if k % 2 else -1)
    return (-(half + FANOUT_APRON + BGA_CHANNEL / 2), y0 + step * SOC_CAP_STEP), "left"


def place_all(comps, mods, nets):
    """First-fit starting placement. Returns {ref: (x, y, rotation)} footprint origins in board mm.

    One side, one occupancy grid: every part is on F.Cu. The BGA goes first and books its fan-out
    apron; its decoupling then takes the band around the apron, each cap aimed at the balls of its
    own rail (`decap_band_target`)."""
    pins_of, pads_on = {}, {}
    for n, nodes in nets.items():
        for r, pad in nodes:
            pads_on.setdefault((r, n), set()).add(pad)
            if n.lower() != "gnd":
                pins_of.setdefault(r, []).append((n, len(nodes)))
    rot = {
        r: REF_ANCHOR[r][1] if r in REF_ANCHOR else BGA_ROT if is_bga(comps[r]["fp"]) else 0 for r in comps
    }
    bbs = {r: rot_bbox(bbox(mods[r]), rot[r]) for r in comps}
    area = {r: (b[2] - b[0]) * (b[3] - b[1]) for r, b in bbs.items()}
    big = [r for r in comps if area[r] > 30 and not r.startswith("H")]
    centre = (BOARD_X / 2, BOARD_Y / 2)
    anchor = {}
    for r in big:
        name = comps[r]["fp"].split(":")[1]
        anchor[r] = (
            REF_ANCHOR[r][0]
            if r in REF_ANCHOR
            else next((v for k, v in ANCHORS.items() if name.startswith(k) or k in name), centre)
        )
    gf, pos = Grid(), {}
    # How each part was booked, for `refine` to re-place it under exactly the same constraints:
    # ref -> (grid, bbox, margin, edge, honour_reserved, inside). Only parts in here may move, so
    # the mounting holes, the two card-edge connectors, the BGA and everything anchored
    # by refdes (the andon stack, the DNP probe clusters, the USB-C jack) stay where they are put.
    slots = {}

    def grid(r):
        return gf

    for r, c in zip(sorted(r for r in comps if r.startswith("H")), hole_centres()):
        pos[r] = c
    # The BGA first: its courtyard plus the fan-out apron is booked outright (no part may enter), and
    # the decoupling band beyond it is reserved, so no IC can take the area the decoupling needs;
    # only then place the rest of the big parts.
    for r in sorted(big, key=lambda r: -area[r]):
        if is_bga(comps[r]["fp"]):
            pos[r] = gf.place(anchor[r], bbs[r], margin=FANOUT_APRON)
            b, c = bbs[r], FANOUT_APRON + BGA_CHANNEL
            gf.reserve(
                (pos[r][0] + b[0] - c, pos[r][1] + b[1] - c, pos[r][0] + b[2] + c, pos[r][1] + b[3] + c)
            )
    # Converter owners before the rest of the big parts: each cluster IC takes its anchor first,
    # and its `keep` loop windows are reserved so the space the loops need still exists once the
    # other big parts and the crowd have been placed. The members themselves follow the
    # refdes-anchored parts below.
    clusters = cluster_plan(comps, nets)
    in_cluster = {m for ms in clusters.values() for m in ms}

    def origin_of(r):
        return (pos[r][0] - (bbs[r][0] + bbs[r][2]) / 2, pos[r][1] - (bbs[r][1] + bbs[r][3]) / 2)

    def pad_point(r, names):
        """Board point of `r`'s pads named in `names` (their centroid), else its bbox centre."""
        c = pad_centroid(mods[r], names) if names else None
        if c is None:
            return pos[r]
        dx, dy = rotate_pt(c[0], c[1], rot[r])
        ox2, oy2 = origin_of(r)
        return (ox2 + dx, oy2 + dy)

    # The on-chip DCDC's inductor (L1) is the largest part on the VDD_SOC rail and sets how far the
    # In3 VDD_SOC island reaches (soc_island_rects stretches it over every VDD_SOC pad), so it is
    # seated straight after the BGA, before any other big part can take the strip left of the band.
    # Seated late it landed 18 mm from the package, and the island then covered two RS-422 chips and
    # their 3V3 decoupling, whose 3V3 pads had no plane to land a via on.
    for r in sorted(comps):
        if r in pos or not r.startswith("L"):
            continue
        rn = {n for n, nodes in nets.items() if any(x == r for x, _p in nodes)}
        bgas = [x for x in pos if x in comps and is_bga(comps[x]["fp"])]
        if fanout.SOC_NET in rn and "DCDC_LP" in rn and bgas:
            b = bgas[0]
            cyl = pad_point(b, pads_on[(b, "DCDC_LP")])[1]
            half = (bbs[b][2] - bbs[b][0]) / 2
            w2 = (bbs[r][2] - bbs[r][0]) / 2
            tgt = (pos[b][0] - half - FANOUT_APRON - BGA_CHANNEL - Grid.MARGIN - w2, cyl)
            box = (
                0.5,
                pos[b][1] - 2 * half,
                pos[b][0] - half - FANOUT_APRON - BGA_CHANNEL,
                pos[b][1] + 2 * half,
            )
            pos[r] = gf.place(tgt, bbs[r], margin=Grid.MARGIN, edge=0.5, honour_reserved=True, inside=box)
            slots[r] = (gf, bbs[r], Grid.MARGIN, 0.5, True, box)

    windows = {}
    for o, members in sorted(clusters.items()):
        if o not in anchor:  # an owner below the `big` threshold still aims like one
            name = comps[o]["fp"].split(":")[1]
            anchor[o] = next((v for k, v in ANCHORS.items() if name.startswith(k) or k in name), centre)
        if o not in pos:  # (the BGA owns a cluster too, and already stands)
            pos[o] = gf.place(anchor[o], bbs[o], margin=0.25, edge=0.5, honour_reserved=True)
        for m, (anets, rule, _i) in sorted(members.items()):
            pads = set().union(*(pads_on[(o, n)] for n in anets)) if anets else set()
            if not pads:
                # No shared net (the lower FB resistors): anchor on the owner's pads matching the
                # rule's own net pattern -- the FB pin for the divider -- before falling back to
                # the owner's centre.
                pads = set().union(
                    set(),
                    *(
                        pts
                        for (r2, n), pts in pads_on.items()
                        if r2 == o and fnmatch.fnmatchcase(n, rule["net"])
                    ),
                )
            cx, cy = pad_point(o, pads)
            if rule.get("keep"):
                # The reservation protects the loop area against the big parts and the crowd
                # until the member seats; +/- r around the owner's pads of the shared nets.
                gf.reserve((cx - rule["r"], cy - rule["r"], cx + rule["r"], cy + rule["r"]))
            if "pads" in rule:
                continue  # seated by pad-to-pad rules below, not by a centre window
            # The window bounds the member's CENTRE to +/- r of the anchor, so it is the anchor
            # box grown by the member's own half-size: the IC occupies the middle of the window
            # and a part constrained courtyard-and-all to +/- r has nowhere legal left to stand.
            w2 = (bbs[m][2] - bbs[m][0]) / 2 + Grid.MARGIN
            h2 = (bbs[m][3] - bbs[m][1]) / 2 + Grid.MARGIN
            windows[m] = (cx - rule["r"] - w2, cy - rule["r"] - h2, cx + rule["r"] + w2, cy + rule["r"] + h2)
    # The refdes-anchored big parts first -- the three edge connectors among them -- because the
    # connector guards below are aimed at connector pads and must run before the OTHER big parts:
    # measured before this split, the 74HC14s and the boot flash (anchored mid-board) had already
    # taken the band behind J7's courtyard, and the guards landed 30..40 mm from their contacts.
    for r in sorted(big, key=lambda r: -area[r]):
        if r in pos or r in in_cluster or r not in REF_ANCHOR:
            continue
        if r in EDGE_FLUSH:
            datum = edge_datum(r, mods[r], bbs[r])
            pos[r] = gf.place_at(
                flush_centre(bbs[r], REF_ANCHOR[r][2], anchor[r], datum), bbs[r], margin=0.25
            )
        else:
            pos[r] = gf.place(anchor[r], bbs[r], margin=0.25, edge=0.3, honour_reserved=True)
    # Everything else that is anchored by refdes (the andon stack, the DNP pad clusters) is placed
    # before the first-fit crowd. Otherwise the passives flow into the freed right-edge area first
    # and push the anchored parts to wherever is left, which for a probe pad defeats the point.
    for r in sorted(set(REF_ANCHOR) & set(comps) - set(pos)):
        pos[r] = grid(r).place(REF_ANCHOR[r][0], bbs[r], edge=0.3, honour_reserved=True)
    # Cluster members, in rule order (= loop priority): the spots against the IC are scarce, so the
    # catch diode and the bootstrap claim them before the input caps, and those before the
    # inductor. honour_reserved=False: the `keep` areas were reserved for exactly these parts.
    #
    # A member with `pads` rules is seated by its pad geometry: for each 90-degree rotation the
    # search aims at the centre that would land every constrained pad on its anchor, confines the
    # spiral to the region where every constraint can still hold, and accepts only centres where
    # every pad really is within its limit (`Grid.place(fits=...)`). The rotation with the
    # shortest total pad-to-pad distance wins. All rotations are tried at the `target` limits
    # first; only if no seat exists anywhere does the search rerun at `relaxed` -- so the task's
    # numbers are always attempted before the documented fallbacks.
    role_pads = {}  # role -> [(net, board pad points)] of its placed members, for anchors

    def pad_pts(r, net):
        """Every board point of `r`'s pads on `net` (repeated pad names kept, e.g. U6's vias)."""
        names = pads_on.get((r, net), ())
        ox2, oy2 = origin_of(r)
        return [
            (ox2 + dx, oy2 + dy)
            for p in sexp.find(mods[r], "pad")
            if p[1] in names
            for dx, dy in [rotate_pt(float(sexp.find1(p, "at")[1]), float(sexp.find1(p, "at")[2]), rot[r])]
        ]

    def place_pads_member(o, m, rule):
        mbb = bbox(mods[m])
        cons = []  # (member net, local pad centroid, anchor points, target, relaxed)
        for net, tgt, relax, srcs in rule["pads"]:
            apts = []
            for s in srcs:
                for r2 in [o] if s == "ic" else role_pads.get(s, ()):
                    apts += pad_pts(r2, net)
            if not apts:
                raise RuntimeError(f"cluster {m}: no anchor pads for {net} on {srcs}")
            lc = pad_centroid(mods[m], pads_on[(m, net)])
            cons.append((net, lc, apts, tgt, relax))
        for strict in (True, False):
            best = None
            for ang in (0, 90, 180, 270):
                bb = rot_bbox(mbb, ang)
                bc = ((bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2)
                offs, dom, tpts = [], (0.5, 0.5, BOARD_X - 0.5, BOARD_Y - 0.5), []
                for net, lc, apts, tgt, relax in cons:
                    lim = tgt if strict else relax
                    dx, dy = rotate_pt(*lc, ang)
                    off = (dx - bc[0], dy - bc[1])
                    offs.append((off, apts, lim))
                    # centres where SOME anchor can still satisfy this constraint
                    dom = (
                        max(dom[0], min(a[0] for a in apts) - off[0] - lim),
                        max(dom[1], min(a[1] for a in apts) - off[1] - lim),
                        min(dom[2], max(a[0] for a in apts) - off[0] + lim),
                        min(dom[3], max(a[1] for a in apts) - off[1] + lim),
                    )
                    n = len(apts)
                    tpts.append((sum(a[0] for a in apts) / n - off[0], sum(a[1] for a in apts) / n - off[1]))
                if dom[0] > dom[2] or dom[1] > dom[3]:
                    continue
                w2 = (bb[2] - bb[0]) / 2 + Grid.MARGIN
                h2 = (bb[3] - bb[1]) / 2 + Grid.MARGIN
                inside = (dom[0] - w2, dom[1] - h2, dom[2] + w2, dom[3] + h2)
                target = (sum(p[0] for p in tpts) / len(tpts), sum(p[1] for p in tpts) / len(tpts))

                def fits(cx, cy, offs=offs):
                    return all(
                        min(math.dist((cx + off[0], cy + off[1]), a) for a in apts) <= lim + 1e-9
                        for off, apts, lim in offs
                    )

                try:
                    c = gf.place(
                        target,
                        bb,
                        margin=Grid.MARGIN,
                        edge=0.5,
                        honour_reserved=False,
                        inside=inside,
                        fits=fits,
                    )
                except RuntimeError:
                    continue
                cost = sum(
                    min(math.dist((c[0] + off[0], c[1] + off[1]), a) for a in apts)
                    for off, apts, _lim in offs
                )
                gf.release(box_of(c, bb, Grid.MARGIN))
                if best is None or cost < best[0]:
                    best = (cost, ang, bb, c)
            if best is not None:
                _cost, ang, bb, c = best
                gf.place_at(c, bb, margin=Grid.MARGIN)
                rot[m], bbs[m], pos[m] = ang, bb, c
                return
        raise RuntimeError(f"cluster {m} has no seat within its relaxed pad limits {rule['pads']}")

    for o, members in sorted(clusters.items()):
        for m, (_anets, rule, _i) in sorted(members.items(), key=lambda kv: (kv[1][2], -area[kv[0]], kv[0])):
            if "pads" in rule:
                place_pads_member(o, m, rule)
            else:
                w = windows[m]
                tgt = ((w[0] + w[2]) / 2, (w[1] + w[3]) / 2)
                if rule.get("toward"):
                    # Aim at the side of the window that faces the far end of the member's own
                    # net: the nearest already-placed pad of `toward` on any other part, clamped
                    # into the window.
                    far = [
                        p
                        for r2 in sorted({r2 for r2, _ in nets.get(rule["toward"], ())})
                        if r2 not in (m, o) and r2 in pos
                        for p in pad_pts(r2, rule["toward"])
                    ]
                    if far:
                        fx, fy = min(far, key=lambda p: math.dist(p, tgt))
                        tgt = (min(max(fx, w[0]), w[2]), min(max(fy, w[1]), w[3]))
                pos[m] = gf.place(tgt, bbs[m], margin=Grid.MARGIN, edge=0.5, honour_reserved=False, inside=w)
            role_pads.setdefault(rule["role"], []).append(m)
            # No `slots` entry: members stay where the spiral put them. The spiral minimises
            # distance to the loop anchor, which is the whole point here; `refine` would trade
            # that for wire length -- measured on C52, it pulled the 100n input cap from 4.7 mm
            # off VIN to 6.9, toward the P24V pour's other pads.
    npads = {}
    for (r, _), pads in pads_on.items():
        npads[r] = npads.get(r, set()) | pads
    nets_of = {}
    for n, nodes in nets.items():
        for r, _ in nodes:
            nets_of.setdefault(r, set()).add(n)

    def is_bypass(b, n):
        """Is `n` a net of `b` that exists only to be bypassed -- i.e. every node of it other than
        `b`'s own is a two-pad part whose other pad is ground?

        This is the structural test for "decoupling for that part", and it is what decides who may
        stand in the decoupling band around the BGA. Being a small two-pin C or R is not enough: a
        4-20 mA input's 4u7 anti-alias cap is a two-pad part to ground on a net that touches an ADC
        ball, structurally identical to the 220n on VDD_HIGH_CAP, and before this test it competed
        for the band with the HDG Table 2 decoupling that the band exists for. The ADC net fails
        here because it also carries the 120 R series resistor and the two clamp diodes."""
        for r2, _pad in nets[n]:
            if r2 == b:
                continue
            if len(npads.get(r2, ())) != 2 or nets_of.get(r2, set()) - {n} != {"GND"}:
                return False
        return True

    def crowd_target(r):
        """(big part, net, is_bga_decap) the crowd part `r` should be aimed at, or None."""
        decap = len(npads.get(r, ())) <= DECAP_MAX_PADS and area[r] <= DECAP_MAX_AREA and r[0] in "CR"
        score = {}
        for n, size in pins_of.get(r, []):
            for b in big:
                if n in nets_of.get(b, ()):
                    # weight by how many pads the big part has on that net: a BGA rail outranks the
                    # two-pin regulator that feeds it, so decoupling lands on the BGA. A net in
                    # PULL_WEIGHT's top tier counts that many times over: L1 has one pad on
                    # DCDC_LP (two balls) and one on VDD_SOC (eleven), and aimed at the rail it
                    # stood 18.9 mm from the switch-node balls HDG sec. 3 wants it next to.
                    # Only the top tier: applied to every weighted net it re-aimed the RMII
                    # series parts at U1 and they dragged the PHY off its MDI pads (measured).
                    hot = next((k for pat, k in PULL_WEIGHT if k >= HOT_PULL and re.fullmatch(pat, n)), 1.0)
                    score[(b, n)] = score.get((b, n), 0) + hot * len(pads_on[(b, n)]) / size
        if not score:
            return None
        b, n = max(score, key=lambda k: (score[k], len(pads_on[k])))
        # Only a two-terminal passive may take the BGA's decoupling band, and only for a rail of that
        # BGA: a zone net (the plane serves the current; the band is about the decoupling being at
        # the balls) or a net that nothing but bypass elements touches. A crystal is small enough to
        # pass the pad and area tests but has no business in the band.
        band = decap and is_bga(comps[b]["fp"]) and (n in ZONE_NETS or is_bypass(b, n))
        return b, n, band

    guards = guard_plan(comps, nets, taken=in_cluster)
    aim = {r: crowd_target(r) for r in comps if r not in pos}
    # Order of the first-fit crowd. Two phases, because the two groups want opposite things:
    #
    #   1. the BGA's decoupling, in refdes order: refdes order is source order, which puts the
    #      HDG Table 2 decoupling first and leaves the boot straps to take what is left.
    #   2. everything else, strongest pull first (`pull_weight`). This is the fix for the one thing
    #      a single greedy pass cannot undo: the ground around the processor is the most valuable
    #      space on the board and in refdes order it went to whichever passive happened to be
    #      called C40. With the crystals, the DCDC inductor and the FlexSPI flash's parts asking
    #      first, `refine` starts from a placement that is already close to right -- the 24 MHz
    #      crystal came out 24 mm from its oscillator balls before this, and 2.6 mm after.
    pull_of = {r: sum(pull_weight(n, nets[n]) for n in nets_of.get(r, ()) if n not in NO_PULL) for r in aim}
    refdes = {r: (re.sub(r"\d+", "", r), int(re.sub(r"\D", "", r) or 0)) for r in aim}
    in_band = [r for r in aim if aim[r] and aim[r][2]]
    rest = [r for r in aim if r not in set(in_band)]

    # Inside the band the rails that are nothing but their capacitors go first: VDD_HIGH_CAP,
    # VDD_SNVS_CAP, VDD_USB_CAP and NVCC_PLL are the outputs of on-chip LDOs, the capacitor IS the
    # regulator's output filter and no plane stands behind it -- where a VDD_3V3 part that loses
    # its seat still has In3 under it. Within the LDO rails, deeper balls (e.g. K8 = VDD_USB_CAP,
    # four rows inside the field) claim their direct band seats before outer-row balls (P8/P10)
    # so no LDO cap gets pushed to the corner of the bottom band (7.3 mm -> <= 5.5 mm). Capacitors
    # only, and every capacitor before any resistor: a boot strap is "a rail nothing but a two-pad
    # part to ground touches" too, and a strap is DC; it can stand anywhere.
    def band_rank(r):
        if not r.startswith("C"):
            return (2, 0.0)
        b, n, _ = aim[r]
        if n in ZONE_NETS:
            return (1, 0.0)
        pts = [pad_centroid(mods[b], {p}) for p in pads_on[(b, n)]]
        outer_reach = max(max(abs(x), abs(y)) for x, y in pts if x is not None)
        return (0, round(outer_reach, 4))

    order = sorted(in_band, key=lambda r: (band_rank(r), refdes[r])) + sorted(
        rest, key=lambda r: (-pull_of[r], refdes[r])
    )
    band_turn = {}  # net -> how many of its caps have been aimed so far (round robin)

    def band_seat(r, b, n):
        """(target, rotation, inside box) for BGA decap `r` on rail `n`: see decap_band_target."""
        balls = sorted(pads_on[(b, n)])
        k = band_turn.get(n, 0)
        band_turn[n] = k + 1
        half = (bbs[b][2] - bbs[b][0]) / 2
        if n == fanout.SOC_NET:
            tgt, side = soc_band_target(k, half)
        else:
            tgt, side = decap_band_target(mods[b], balls, k, half, avoid_left=(n == "VDD_3V3"))
        tgt = (pos[b][0] + tgt[0], pos[b][1] + tgt[1])
        lc = pad_centroid(mods[r], pads_on.get((r, n), ())) or (0.0, 0.0)
        want = {"top": (0, 1), "bottom": (0, -1), "left": (1, 0), "right": (-1, 0)}[side]
        # Radial (rail pad towards the package) when the part's length fits the band's depth;
        # otherwise tangential, which a 2.5 mm band holds for anything up to 0805.
        b0 = bbox(mods[r])
        if max(b0[2] - b0[0], b0[3] - b0[1]) + 2 * 0.125 + Grid.R > BGA_CHANNEL:
            want = (want[1], want[0])
        ang = max(
            (0, 90, 180, 270),
            key=lambda a: (sum(p * w for p, w in zip(rotate_pt(lc[0], lc[1], a), want)), -a),
        )
        outer = half + FANOUT_APRON + BGA_CHANNEL
        inside = (pos[b][0] - outer, pos[b][1] - outer, pos[b][0] + outer, pos[b][1] + outer)
        return tgt, ang, inside

    def soc_island_keepout():
        """The In3 VDD_SOC island's parts box so far, grown past its margin by a via and its clearance.

        A VDD_3V3 pad inside it has no legal via seat (plane_pad_vias keeps 3V3 vias off the island),
        so the 3V3 caps, which the band seats first-fit and spills out of when it is full, may not
        take the strip. The VDD_SOC caps (C1..C7, L1) seat before any 3V3 cap that needs it."""
        boxes = [
            box_of(pos[q], bbs[q], 0.0)
            for q in pos
            if (q, fanout.SOC_NET) in pads_on and not is_bga(comps[q]["fp"])
        ]
        if not boxes:
            return ()
        g = next(mm for _l, net, mm, _p in ISLANDS if net == fanout.SOC_NET) + VIA_DIA / 2 + ZONE_CLEARANCE
        return (
            (
                min(x[0] for x in boxes) - g,
                min(x[1] for x in boxes) - g,
                max(x[2] for x in boxes) + g,
                max(x[3] for x in boxes) + g,
            ),
        )

    def place_crowd(r):
        tgt, inside, band = centre, None, False
        if aim[r]:
            b, n, band = aim[r]
            if band:
                tgt, ang, inside = band_seat(r, b, n)
                rot[r] = ang
                bbs[r] = rot_bbox(bbox(mods[r]), ang)
            else:
                # Aim at the *pads* of the strongest net on that big part, not at the part's
                # anchor. The anchor is one point per IC, so aiming at it put all twelve output
                # FETs in a heap at the centre of the field block instead of each one behind the
                # port contact it drives. The pad centroid is per net, so each channel's parts
                # start out at the contact they serve. `rotate_pt` because a pad's stored
                # coordinate is in the footprint frame and KiCad applies the orientation.
                c = pad_centroid(mods[b], pads_on[(b, n)])
                if c is None:
                    tgt = anchor[b]
                else:
                    ox, oy = origin_of(b)
                    dx, dy = rotate_pt(c[0], c[1], rot[b])
                    tgt = (ox + dx, oy + dy)
        # The BGA's decoupling gets a placement margin tighter still than Grid.MARGIN: these are
        # the most closely coupled parts on the board and the band is only BGA_CHANNEL (2.5 mm) deep (the
        # courtyard-overlap test is the real gate, and it is checked exactly).
        m = 0.125 if band else Grid.MARGIN
        pos[r] = grid(r).place(
            tgt,
            bbs[r],
            margin=m,
            edge=0.5,
            honour_reserved=not band,
            inside=inside,
            keepout=soc_island_keepout() if aim[r] and aim[r][1] == "VDD_3V3" else (),
        )
        slots[r] = (grid(r), bbs[r], m, 0.5, not band, inside)

    # The crowd's hottest pull tier -- the crystal networks and the on-chip DCDC's L1, the nets
    # PULL_WEIGHT prices at 8.0 -- claims its seats before the connector guards and the still-
    # unplaced big parts. With U1 unrotated on F.Cu, the oscillator balls (P9/N9, P11/N11) sit on
    # U1's south edge facing J7: placing the J7 guard diodes first buried the strip directly south
    # of U1's decoupling band and pushed the 24 MHz crystal from ~6.5 mm out to 10.4/12.8 mm.
    #
    # "Hottest tier" is asked of the NET, not of the part's summed pull: pull_weight divides by
    # the net's node count, and DCDC_LP has two balls on U1, so L1 summed to 4.0 and was never
    # early at all -- it stood 15 mm from its balls on the last double-sided board and 18.9 mm on
    # the first single-sided one.
    def top_tier(r):
        return any(
            k >= HOT_PULL and re.fullmatch(pat, n) for n in nets_of.get(r, ()) for pat, k in PULL_WEIGHT
        )

    # Largest body first (the crystals before their 0402 load caps), ahead of both guards and big parts.
    for r in sorted(order, key=lambda r: -area[r]):
        # Only a part whose aim IC already stands can place early: two Eth-class nets also sum to
        # 8.0, and those parts aim at the PHY, which is itself still waiting in the big-part pass.
        if (
            r not in pos
            and r not in in_band
            and r not in guards
            and (pull_of[r] >= HOT_PULL or top_tier(r))
            and aim[r]
            and aim[r][0] in pos
        ):
            place_crowd(r)
    # Connector guards, in rule order (= path order: the first element of a channel seats first and
    # takes the row nearest its contact), then by channel net so adjacent channels interleave
    # deterministically. Aimed at the connector's own pad of the channel net; the spiral lands them
    # on the nearest legal cells behind the connector's courtyard. honour_reserved=True: a guard
    # may not eat the BGA's decoupling ring or a buck loop window. No `slots` entry, like the cluster
    # members: `refine` would trade the contact seat for wire length, which is backwards here.
    for g, (conn, cnet, _i) in sorted(guards.items(), key=lambda kv: (kv[1][2], kv[1][1], kv[0])):
        if g in pos:
            continue
        tgt, lane = pad_point(conn, pads_on[(conn, cnet)]), None
        if GUARDS[_i].get("lane", True):
            lane = {
                "front": (tgt[0] - GUARD_LANE, tgt[1] - GUARD_DEPTH, tgt[0] + GUARD_LANE, BOARD_Y - 0.5),
                "rear": (tgt[0] - GUARD_LANE, 0.5, tgt[0] + GUARD_LANE, tgt[1] + GUARD_DEPTH),
                "left": (0.5, tgt[1] - GUARD_LANE, tgt[0] + GUARD_DEPTH, tgt[1] + GUARD_LANE),
                "right": (tgt[0] - GUARD_DEPTH, tgt[1] - GUARD_LANE, BOARD_X - 0.5, tgt[1] + GUARD_LANE),
            }[REF_ANCHOR[conn][2]]
        pos[g] = gf.place(tgt, bbs[g], margin=Grid.MARGIN, edge=0.5, honour_reserved=True, inside=lane)
    # ... then the rest of the big parts, so a mid-board IC can take neither a guard's seat nor a
    # hot part's ...
    for r in sorted(big, key=lambda r: -area[r]):
        if r in pos or r in in_cluster:
            continue
        pos[r] = gf.place(anchor[r], bbs[r], margin=0.25, edge=0.5, honour_reserved=True)
        slots[r] = (gf, bbs[r], 0.25, 0.5, True, None)
    # ... and only then the crowd.
    for r in order:
        if r not in pos:
            place_crowd(r)
    # Second pass: pull every movable part onto the pads it is wired to (see `refine`). First-fit
    # gives each part one target; this is what makes a twelve-channel stage line up behind its
    # twelve port contacts instead of clustering at the one anchor they share.
    pad_local = {
        k: [
            rotate_pt(float(sexp.find1(p, "at")[1]), float(sexp.find1(p, "at")[2]), rot[r])
            for p in sexp.find(mods[r], "pad")
            if p[1] in pads
        ]
        for k, pads in pads_on.items()
        for r in (k[0],)
    }
    pull_nets = {r: sorted(ns - NO_PULL - NOT_A_NET) for r, ns in nets_of.items()}
    refine(pos, slots, nets, pull_nets, pad_local, origin_of)
    # Grid.place quietly spills out of a full `inside` box; for a cluster member that would be a
    # mis-built loop, so it fails the build instead.
    for m, w in windows.items():
        b = box_of(pos[m], bbs[m], Grid.MARGIN)
        eps = 1e-9
        if not (w[0] <= b[0] + eps and w[1] <= b[1] + eps and b[2] <= w[2] + eps and b[3] <= w[3] + eps):
            raise RuntimeError(f"cluster part {m} escaped its window {w}: {b}")
    # convert bbox centre -> footprint origin
    return {r: (pos[r][0], pos[r][1], 0) if r.startswith("H") else (*origin_of(r), rot[r]) for r in pos}


# ------------------------------------------------------------------ board text
def layers_block():
    # Copper layer order is F, In1..In4, B; the KiCad layer *type* is "power" on the three plane
    # layers (PLANE_NET) and "signal" on the rest, which is what a fab house reads off the stackup.
    L = [(0, "F.Cu"), (4, "In1.Cu"), (6, "In2.Cu"), (8, "In3.Cu"), (10, "In4.Cu"), (2, "B.Cu")]
    U = [
        (9, "F.Adhes", "F.Adhesive"),
        (11, "B.Adhes", "B.Adhesive"),
        (13, "F.Paste", None),
        (15, "B.Paste", None),
        (5, "F.SilkS", "F.Silkscreen"),
        (7, "B.SilkS", "B.Silkscreen"),
        (1, "F.Mask", None),
        (3, "B.Mask", None),
        (17, "Dwgs.User", "User.Drawings"),
        (19, "Cmts.User", "User.Comments"),
        (21, "Eco1.User", "User.Eco1"),
        (23, "Eco2.User", "User.Eco2"),
        (25, "Edge.Cuts", None),
        (27, "Margin", None),
        (31, "F.CrtYd", "F.Courtyard"),
        (29, "B.CrtYd", "B.Courtyard"),
        (35, "F.Fab", None),
        (33, "B.Fab", None),
    ]
    s = ["\t(layers"]
    s += [f"\t\t({i} {q(n)} {'power' if n in PLANE_NET else 'signal'})" for i, n in L]
    s += [f"\t\t({i} {q(n)} user" + (f" {q(a)}" if a else "") + ")" for i, n, a in U]
    return "\n".join(s + ["\t)"])


def setup_block():
    s = ["\t(setup", "\t\t(stackup"]
    for n, t, th in (
        ("F.SilkS", "Top Silk Screen", None),
        ("F.Paste", "Top Solder Paste", None),
        ("F.Mask", "Top Solder Mask", 0.01),
    ):
        s.append(f"\t\t\t(layer {q(n)} (type {q(t)})" + (f" (thickness {th})" if th else "") + ")")
    for n, t, th, er, mat in STACKUP:
        if t == "copper":
            s.append(f'\t\t\t(layer {q(n)} (type "copper") (thickness {th}))')
        else:
            s.append(
                f"\t\t\t(layer {q(n)} (type {q(t)}) (thickness {th}) (material {q(mat)}) "
                f"(epsilon_r {er}) (loss_tangent 0.02))"
            )
    s.append('\t\t\t(layer "B.Mask" (type "Bottom Solder Mask") (thickness 0.01))')
    s.append('\t\t\t(layer "B.Paste" (type "Bottom Solder Paste"))')
    s.append('\t\t\t(layer "B.SilkS" (type "Bottom Silk Screen"))')
    s += [
        '\t\t\t(copper_finish "ENIG")',
        "\t\t\t(dielectric_constraints no)",
        "\t\t)",
        "\t\t(pad_to_mask_clearance 0)",
        "\t\t(allow_soldermask_bridges_in_footprints no)",
        "\t)",
    ]
    return "\n".join(s)


# ------------------------------------------------------------------ plane zones
def pad_boxes(fps, wanted):
    """Bounding box (x0, y0, x1, y1) of the pads of each net in `wanted`, in board coordinates.

    The box covers the pads' COPPER, not their centres. That distinction is what an ISLANDS margin
    means: a 1.6 mm through-hole pad whose centre is on the zone outline has 0.8 mm of itself
    outside the zone, and a THT pad with a thermal relief needs `THERMAL_GAP + ZONE_MIN_THICKNESS`
    = 0.55 mm of zone copper beyond its own edge before a spoke has anything to connect to. Taking
    the box off the centres instead spent the whole margin getting back to the pad edge, which is
    how the field pour ended up with starved thermals and unconnected supply contacts on J7.

    Pad coordinates stay in the footprint frame -- KiCad applies the footprint orientation -- so
    this repeats that rotation, exactly as `rotate_pt` defines it. A rotated pad's own size rotates
    with it, so the half-size is taken on the rotated axes too (circular THT pads make this moot,
    but the field block's pads are the ones that matter and a later footprint may not be)."""
    box = {}
    for fp in fps:
        at = sexp.find1(fp, "at")
        fx, fy = float(at[1]), float(at[2])
        ang = float(at[3]) if len(at) > 3 else 0.0
        for pad in sexp.find(fp, "pad"):
            net = sexp.find1(pad, "net")
            if net is None or net[2] not in wanted:
                continue
            pat, size = sexp.find1(pad, "at"), sexp.find1(pad, "size")
            dx, dy = rotate_pt(float(pat[1]), float(pat[2]), ang)
            pang = ang + (float(pat[3]) if len(pat) > 3 else 0.0)
            hw, hh = rot_bbox((0.0, 0.0, float(size[1]), float(size[2])), pang)[2:]
            x, y, b = fx + dx, fy + dy, box.get(net[2])
            n = (x - hw / 2, y - hh / 2, x + hw / 2, y + hh / 2)
            box[net[2]] = (min(b[0], n[0]), min(b[1], n[1]), max(b[2], n[2]), max(b[3], n[3])) if b else n
    return box


def zone_rect(net, code, layer, rect, priority=0, name=None):
    x0, y0, x1, y1 = rect
    return zone_poly(net, code, layer, ((x0, y0), (x1, y0), (x1, y1), (x0, y1)), priority, name)


def zone_poly(net, code, layer, poly, priority=0, name=None):
    """One rectangular zone. Emitted *unfilled*: the fill is a derived artefact like a routed board,
    and KiCad computes it (`kicad-cli pcb drc --refill-zones`, tools/check.sh) rather than the
    generator approximating a polygon fill. Pad connection is thermal reliefs for through-hole pads
    only, so SMD pads and vias land solid on the plane."""
    pts = " ".join(f"(xy {num(x)} {num(y)})" for x, y in poly)
    name = name or f"{layer} {net}"
    s = [
        f"\t(zone (net {code}) (net_name {q(net)}) (layer {q(layer)}) (uuid {q(uid('zone:' + name))})",
        f"\t\t(name {q(name)})",
        "\t\t(hatch edge 0.5)",
    ]
    if priority:
        s.append(f"\t\t(priority {priority})")
    s += [
        f"\t\t(connect_pads thru_hole_only (clearance {BGA_FIELD_CLEARANCE}))",
        f"\t\t(min_thickness {ZONE_MIN_THICKNESS})",
        "\t\t(filled_areas_thickness no)",
        f"\t\t(fill yes (thermal_gap {THERMAL_GAP}) (thermal_bridge_width {THERMAL_SPOKE}))",
        f"\t\t(polygon (pts {pts}))",
        "\t)",
    ]
    return "\n".join(s)


def soc_island_rects(fps, plane):
    """The In3 VDD_SOC island: one outline, the union of two boxes.

      field   the band of sites fanout.SOC_ROWS x fanout.SOC_COLS, from the BGA courtyard's left
              edge plus the apron to half a site past the last column: every VDD_SOC ball's via is
              in it and no 3V3 via is (fanout.site_allowed);
      parts   the bounding box of every other VDD_SOC pad (L1 and the caps soc_band_target puts on
              the left of the band), grown by ISLANDS' margin and stretched to meet the field box.
    The parts box must stay left of the BGA courtyard: inside it, it would enclose 3V3 vias."""
    bga = [f for f in fps if is_bga(f[1])]
    (u1,) = bga
    at = sexp.find1(u1, "at")
    X, Y = float(at[1]), float(at[2])
    half = -min(
        float(sexp.find1(g, "start")[1])
        for g in sexp.find(u1, "fp_rect")
        if sexp.find1(g, "layer")[1] == "F.CrtYd"
    )
    (r0, r1), (c0, c1) = fanout.SOC_ROWS, fanout.SOC_COLS
    h = fanout.PITCH / 2
    fx0 = X - half - FANOUT_APRON
    fx1 = X + fanout.site_xy(r0, c1)[0] + h
    fy0 = Y + fanout.site_xy(r0, c0)[1] - h
    fy1 = Y + fanout.site_xy(r1, c0)[1] + h
    others = pad_boxes([f for f in fps if f is not u1], {fanout.SOC_NET}).get(fanout.SOC_NET)
    if others is None:
        return [((fx0, fy0), (fx1, fy0), (fx1, fy1), (fx0, fy1))]
    m = next(mm for _l, net, mm, _p in ISLANDS if net == fanout.SOC_NET)
    px0, py0, px1, py1 = others[0] - m, others[1] - m, others[2] + m, others[3] + m
    px1 = min(px1, X - half)  # the margin may not carry the island into the land field
    if others[2] > X - half + 1e-6:
        bad = sorted(
            next(p[2] for p in sexp.find(f, "property") if p[1] == "Reference")
            for f in fps
            if f is not u1
            and (pad_boxes([f], {fanout.SOC_NET}).get(fanout.SOC_NET, (0, 0, -1e9, 0))[2] > X - half)
        )
        raise RuntimeError(
            f"VDD_SOC parts {bad} reach past the BGA courtyard's left edge "
            f"({px1:.2f} > {X - half:.2f}); the island would enclose 3V3 vias"
        )
    px0, py0, py1 = max(plane[0], px0), max(plane[1], min(py0, fy0)), min(plane[3], max(py1, fy1))
    px1 = max(px1, fx0)
    # One outline, the union of the two boxes (an L / T: the parts box spans the field box's height
    # and ends where the field box begins). Two overlapping zones of one net are a KiCad
    # `zones_intersect` error, and two abutting ones fill as two pieces.
    return [((px0, py0), (px1, py0), (px1, fy0), (fx1, fy0), (fx1, fy1), (px1, fy1), (px1, py1), (px0, py1))]


def zone_blocks(fps, codes, outline):
    """The plane zones: PLANE_NET over the whole board inside ZONE_EDGE, plus the ISLANDS rails."""
    x0, y0, x1, y1 = outline
    plane = (x0 + ZONE_EDGE, y0 + ZONE_EDGE, x1 - ZONE_EDGE, y1 - ZONE_EDGE)
    s = [
        zone_rect(net, codes[net], layer, plane, name=f"{layer} {net} plane")
        for layer, net in PLANE_NET.items()
    ]
    boxes = pad_boxes(fps, {net for _l, net, _m, _p in ISLANDS})
    for layer, net, margin, prio in ISLANDS:
        if net == fanout.SOC_NET and any(is_bga(f[1]) for f in fps):
            (poly,) = soc_island_rects(fps, plane)
            s.append(zone_poly(net, codes[net], layer, poly, priority=prio, name=f"{layer} {net} island"))
            continue
        bb = boxes.get(net)
        if bb is None:
            raise RuntimeError(f"island net {net} has no pads on the board")
        r = (
            max(plane[0], bb[0] - margin),
            max(plane[1], bb[1] - margin),
            min(plane[2], bb[2] + margin),
            min(plane[3], bb[3] + margin),
        )
        s.append(zone_rect(net, codes[net], layer, r, priority=prio, name=f"{layer} {net} island"))
    return s


def fanout_blocks(comps, pinnet, codes, pos, origin):
    """The BGA's dog-bone fan-out as board copper: one F.Cu stub per ball that needs a via, and the
    through vias (gen.fanout, cached in data/u1_fanout.csv). The plan is read in the package frame
    and translated onto the placed BGA; the BGA is placed unrotated, which this asserts."""
    bga = [r for r in comps if is_bga(comps[r]["fp"])]
    if not bga:
        return []
    (r,) = bga
    x, y, ang = pos[r]
    assert ang == BGA_ROT == 0, ("the fan-out plan is in the unrotated package frame", r, ang)
    plan = fanout.load(dict(pinnet.get(r, {})))
    ox, oy = origin[0] + x, origin[1] + y
    out = []
    for i, (kind, net, data) in enumerate(plan.copper()):
        code = codes[net]
        if kind == "via":
            vx, vy = data
            out.append(
                f"\t(via (at {num(ox + vx)} {num(oy + vy)}) (size {num(VIA_DIA)}) "
                f'(drill {num(VIA_DRILL)}) (layers "F.Cu" "B.Cu") (net {code}) '
                f"(uuid {q(uid(f'fanout:via:{i}'))}))"
            )
        else:
            (x0, y0), (x1, y1) = data
            out.append(
                f"\t(segment (start {num(ox + x0)} {num(oy + y0)}) (end {num(ox + x1)} "
                f'{num(oy + y1)}) (width {num(fanout.STUB_W)}) (layer "F.Cu") (net {code}) '
                f"(uuid {q(uid(f'fanout:stub:{i}'))}))"
            )
    return out


def emit_pcb(comps, nets, mods, pos):
    ox, oy = ORIGIN
    codes = {n: i + 1 for i, n in enumerate(sorted(nets))}
    pinnet = {}
    for n, nodes in nets.items():
        for r, p in nodes:
            pinnet.setdefault(r, {})[p] = n
    out = [
        f'(kicad_pcb (version {PCB_VERSION}) (generator "imx8nano-gen") (generator_version "0.1")',
        "\t(general (thickness 1.6) (legacy_teardrops no))",
        '\t(paper "A3")',
        layers_block(),
        setup_block(),
        '\t(net 0 "")',
    ]
    out += [f"\t(net {c} {q(n)})" for n, c in codes.items()]
    x0, y0, x1, y1 = ox, oy, ox + BOARD_X, oy + BOARD_Y
    out.append(
        f"\t(gr_rect (start {num(x0)} {num(y0)}) (end {num(x1)} {num(y1)}) (stroke (width 0.1) (type default)) "
        f'(fill no) (layer "Edge.Cuts") (uuid {q(uid("outline"))}))'
    )
    fps = []
    for r in sorted(comps):
        x, y, rot = pos[r]
        fps.append(
            build_footprint(mods[r], r, comps[r]["value"], (ox + x, oy + y), pinnet.get(r, {}), codes, rot)
        )
    out += ["\t" + dump(fp, 1) for fp in fps]
    out += fanout_blocks(comps, pinnet, codes, pos, (ox, oy))
    out += zone_blocks(fps, codes, (x0, y0, x1, y1))
    out.append(")")
    return "\n".join(out) + "\n"


# Every SMD pad on a plane net gets its own via beside it in the generated board (gen.padvia): the
# decoupling caps' rail and ground pads, the pull-downs, the ICs' ground pins. Measured on the first
# single-sided route without this: kopt's plane fan-out dropped 462 vias INTO pads (344 of them on
# GND / VDD_3V3 / VDD_SOC pads of passives), and moving them out after routing failed for 140,
# because the routed copper had taken the room. Placed before routing, the via is where the
# generator wants it -- beside the pad, on the side away from the part -- and kopt finds the pad
# already on its plane. A VDD_SOC via must land on the In3 island and a VDD_3V3 via must keep off it
# (by a via radius plus the plane clearance), or it reaches the wrong copper.
PLANE_PAD_NETS = frozenset(PLANE_NET.values()) | {"VDD_SOC"}


def plane_pad_vias(tree, comps):
    from . import padvia

    island = None
    for z in sexp.find(tree, "zone"):
        if sexp.find1(z, "name")[1] == f"In3.Cu {fanout.SOC_NET} island":
            island = [
                (float(p[1]), float(p[2]))
                for p in sexp.find(sexp.find1(sexp.find1(z, "polygon"), "pts"), "xy")
            ]
    keep = VIA_DIA / 2 + ZONE_CLEARANCE

    def inside(p, poly, grow):
        x0 = min(q[0] for q in poly) - grow
        x1 = max(q[0] for q in poly) + grow
        if not (x0 <= p[0] <= x1):
            return False
        if padvia._in_poly(p, poly):
            return True
        return any(padvia._pt_seg(p, a, b) <= grow for a, b in zip(poly, poly[1:] + poly[:1]))

    def ok(net, p):
        if island is None:
            return True
        if net == fanout.SOC_NET:
            # well inside the island: a via radius plus the fill's minimum width from every edge
            return padvia._in_poly(p, island) and all(
                padvia._pt_seg(p, a, b) >= VIA_DIA / 2 + ZONE_MIN_THICKNESS
                for a, b in zip(island, island[1:] + island[:1])
            )
        if net == "VDD_3V3":
            return not inside(p, island, keep)
        return True

    bga = {r for r, c in comps.items() if is_bga(c["fp"])}
    return padvia.fanout_plane_pads(tree, PLANE_PAD_NETS, ok=ok, exclude_refs=bga)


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
    text = emit_pcb(comps, nets, mods, pos)
    tree = sexp.parse(text)
    rep = plane_pad_vias(tree, comps)
    if rep["failed"]:
        print("WARNING plane pads with no via seat (left to the router):", rep["failed"])
    Path(out_pcb).write_text(dump(tree) + "\n")
    if UNMATCHED:
        print("WARNING netlist pins without footprint pad:", UNMATCHED)
    return len(comps), len(nets)
