"""Emit a BGA .kicad_mod from a ball map."""

from . import balls as B
from .sexp import q, num

FP_VERSION = "20241229"  # KiCad 9 footprint format

NAME = f"BGA-196_{B.BODY:.0f}x{B.BODY:.0f}mm_P{B.PITCH}mm"
# 0.31 mm NSMD land (was 0.25; 0.30 before the single-sided fan-out). The ball diameter is in
# Figure 53 of IMXRT1060CEC, a drawing `pdftotext` cannot read, so 0.30 mm (the usual ball of a
# 0.65 mm-pitch MAPBGA) is a convention, not a datasheet number -- docs/pin-data.md gap 1. No NXP
# recommended land for this package was found either; NXP's PBGA guidance (AN5126) puts the land at
# about half the pitch, 0.325 here. The land is the largest that keeps the JLC-preferred 0.10 mm to
# a 0.40 mm via on the site between four balls (0.4596 mm from each land centre):
#   land 0.30 -> 0.110, 0.31 -> 0.1046, 0.32 -> 0.0996 (under 0.10), 0.33 -> 0.0946
# so 0.31 (103 % of the conventional ball). NSMD: the mask opening equals the land, which JLC's
# 1:1 LDI soldermask capability holds (docs/stackup.md "BGA fan-out").
PAD_DIA = 0.31


def emit_bga(
    ball_names,
    name=NAME,
    body=B.BODY,
    pitch=B.PITCH,
    pad_dia=PAD_DIA,
    solder_mask_defined=False,
    mask_defined_copper_extra=0.05,
    courtyard_margin=0.5,
    descr="NXP MAPBGA-196 10x10mm 0.65mm pitch, MIMXRT1062CVL5B (generated)",
):
    """ball_names: iterable of ball ids (e.g. 'A1').
    solder_mask_defined: copper pad is pad_dia+extra, mask opening is pad_dia.
    Otherwise copper == pad_dia with mask margin 0 (NSMD, the default here)."""
    copper = pad_dia + (mask_defined_copper_extra if solder_mask_defined else 0.0)
    margin = -(mask_defined_copper_extra / 2) if solder_mask_defined else 0.0
    h = body / 2
    cy = h + courtyard_margin
    L = [
        f'(footprint {q(name)} (version {FP_VERSION}) (generator "imx8nano-gen") (generator_version "0.1")',
        '(layer "F.Cu")',
        f"(descr {q(descr)})",
        f'(tags "BGA 196 {pitch}mm i.MXRT1062")',
        "(attr smd)",
        f'(property "Reference" "REF**" (at 0 {num(-h - 1.5)} 0) (layer "F.SilkS") '
        "(effects (font (size 1 1) (thickness 0.15))))",
        f'(property "Value" {q(name)} (at 0 {num(h + 1.5)} 0) (layer "F.Fab") '
        "(effects (font (size 1 1) (thickness 0.15))))",
    ]
    c = 1.5  # A1 chamfer
    L.append(
        f"(fp_poly (pts (xy {num(-h + c)} {num(-h)}) (xy {num(h)} {num(-h)}) (xy {num(h)} {num(h)}) "
        f"(xy {num(-h)} {num(h)}) (xy {num(-h)} {num(-h + c)})) (stroke (width 0.1) (type solid)) "
        '(fill none) (layer "F.Fab"))'
    )
    L.append(
        f"(fp_rect (start {num(-cy)} {num(-cy)}) (end {num(cy)} {num(cy)}) "
        '(stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd"))'
    )
    for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        x, y = sx * (h + 0.1), sy * (h + 0.1)
        L.append(
            f"(fp_line (start {num(x)} {num(y)}) (end {num(x - sx * 1.5)} {num(y)}) "
            '(stroke (width 0.12) (type solid)) (layer "F.SilkS"))'
        )
        L.append(
            f"(fp_line (start {num(x)} {num(y)}) (end {num(x)} {num(y - sy * 1.5)}) "
            '(stroke (width 0.12) (type solid)) (layer "F.SilkS"))'
        )
    L.append(
        f"(fp_circle (center {num(-h - 0.9)} {num(-h - 0.9)}) (end {num(-h - 0.6)} {num(-h - 0.9)}) "
        '(stroke (width 0.12) (type solid)) (fill solid) (layer "F.SilkS"))'
    )
    for b in sorted(set(ball_names), key=B.split_ball):
        x, y = B.ball_xy(b, pitch)
        L.append(
            f"(pad {q(b)} smd circle (at {num(x)} {num(y)}) (size {num(copper)} {num(copper)}) "
            f'(layers "F.Cu" "F.Mask" "F.Paste") (solder_mask_margin {num(margin)}) '
            f"(solder_paste_margin_ratio -0.1))"
        )
    L.append(")")
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------------------------------------
# Shenzhen Glgnet 45048-99M111 (LCSC C2942265): 2 x 6 stacked 8P8C, shielded, right angle, THT.
# Every dimension below is read off the vendor drawing GLG-WL-209 ("5931-Q-S-K11-2x6-L-8C-99(G/G)"),
# which carries a RECOMMENDED P.C.B LAYOUT TOP VIEW at +/-0.05.  No stock KiCad footprint exists.
#
# Datum.  The drawing measures every hole from the row of the two 3.25 mm plastic pegs, positive
# towards the *back* of the connector; the side view puts the mating face 10.8 mm in *front* of that
# row.  This footprint keeps that datum: local (0, 0) is the centre of the peg row, local +y points
# at the mating face (so the part goes on the front edge at rotation 0, exactly like the stock 8P8C
# footprints), and a hole at drawing depth d sits at local y = -d.
#
# Pad numbering (there is no vendor numbering for a 12-port block, so this is the project's):
#   signal  port p = 1..12, contact n = 1..8   ->  pad (p - 1) * 8 + n          (1..96)
#   LED     upper port p = 1..6, LED pin 13..16 ->  pad 96 + (p - 1) * 4 + (pin - 12)   (97..120)
#   shield  the four 1.70 mm tabs               ->  pads 121..124
#   pegs    the two 3.25 mm holes               ->  NPTH, no pad number
# Ports 1..6 are the upper row (the jacks that carry the two green LEDs), ports 7..12 the lower row;
# within each row the port index increases with local +x, i.e. left to right on this drawing's top
# view.  Contact 1 of an upper port is its +x-most contact and contact 1 of a lower port its -x-most,
# because the two jacks of a column are mirror images (see docs/field-io.md).
RJ45_2X6 = dict(
    name="RJ45_Glgnet_45048-99M111_2x6_Shielded_THT",
    body_w=87.18,
    body_d=32.5,
    body_h=25.30,
    shield_w=86.98,
    port_pitch=13.98,  # between adjacent jack columns
    contact_pitch=1.27,  # between adjacent contacts of one jack (the stagger)
    row_step=2.54,  # depth between the two staggered half-rows of one jack
    d_upper=15.14,  # depth of the upper jack's odd contacts (1, 3, 5, 7)
    d_lower=8.89,  # depth of the lower jack's even contacts (2, 4, 6, 8)
    d_led=18.47,
    led_span=12.19,  # LED pin 13 to LED pin 16
    led_pair=2.54,  # 13 to 14, and 15 to 16
    tab_span=86.86,  # between the outer 1.70 mm shield-tab holes
    tab_depth_front=3.05,  # both sides
    tab_depth_left=15.47,  # the second left-hand tab ...
    tab_depth_right=11.38,  # ... sits deeper than the second right-hand one: the block is keyed
    peg_span=81.30,
    face_to_peg=10.8,  # mating face is this far in front of the peg row (side view)
    dia_signal=1.02,
    dia_led=1.10,
    dia_tab=1.70,
    dia_peg=3.25,
    ann_signal=0.29,
    ann_led=0.26,
    ann_tab=0.30,  # LED pads: 1.79 mm between columns, so 1.62 max
    courtyard=0.25,
)


def rj45_2x6_pads(S=RJ45_2X6):
    """[(pad_number, x, y, drill, pad_dia, kind)] in the footprint frame. kind: signal/led/tab/peg."""
    out = []
    xc = [(j - 2.5) * S["port_pitch"] for j in range(6)]
    d_up_even = S["d_upper"] - S["row_step"]
    d_lo_odd = S["d_lower"] - S["row_step"]
    for j, x0 in enumerate(xc):
        for n in range(1, 9):
            # upper port: contact 1 at +x, odd contacts on the deeper half-row
            p = j + 1
            x = x0 + (4.5 - n) * S["contact_pitch"]
            y = -(S["d_upper"] if n % 2 else d_up_even)
            out.append(
                ((p - 1) * 8 + n, x, y, S["dia_signal"], S["dia_signal"] + 2 * S["ann_signal"], "signal")
            )
            # lower port: mirrored, contact 1 at -x, odd contacts on the shallower half-row
            p = j + 7
            x = x0 + (n - 4.5) * S["contact_pitch"]
            y = -(d_lo_odd if n % 2 else S["d_lower"])
            out.append(
                ((p - 1) * 8 + n, x, y, S["dia_signal"], S["dia_signal"] + 2 * S["ann_signal"], "signal")
            )
        # the two green LEDs of the upper jack: pins 13/14 left, 15/16 right (drawing "LED PIN DEFINE")
        half, pair = S["led_span"] / 2, S["led_pair"]
        for k, x in enumerate((-half, -half + pair, half - pair, half)):
            out.append(
                (
                    96 + j * 4 + k + 1,
                    x0 + x,
                    -S["d_led"],
                    S["dia_led"],
                    S["dia_led"] + 2 * S["ann_led"],
                    "led",
                )
            )
    tx = S["tab_span"] / 2
    for k, (x, d) in enumerate(
        (
            (-tx, S["tab_depth_front"]),
            (-tx, S["tab_depth_left"]),
            (tx, S["tab_depth_front"]),
            (tx, S["tab_depth_right"]),
        )
    ):
        out.append((121 + k, x, -d, S["dia_tab"], S["dia_tab"] + 2 * S["ann_tab"], "tab"))
    for x in (-S["peg_span"] / 2, S["peg_span"] / 2):
        out.append((None, x, 0.0, S["dia_peg"], S["dia_peg"], "peg"))
    return out


# How far the block hangs off the front board edge (board.EDGE_OVERHANG places it on this datum,
# the way J6 is placed on its drawing datum). The owner's rule sets the limit: every footprint
# hole -- the two 3.25 mm pegs, the four 1.70 mm shield tabs, the 120 signal/LED holes -- keeps at
# least RJ45_HOLE_EDGE_MARGIN of laminate between the hole's EDGE (drill edge, not centre) and the
# board edge. The binding hole is whichever drill edge comes nearest the mating face, which is the
# peg row: 10.8 - 3.25/2 = 9.175 mm behind the face, against 13.85 - 1.70/2 = 13.0 for the front
# shield tabs and 17.15 - 1.02/2 = 16.64 for the nearest signal row. So
#   overhang_max = face_to_peg - dia_peg/2 - 3.0 = 10.8 - 1.625 - 3.0 = 6.175 mm,
# and the board uses 6.1, the limit floored to the 0.1 mm grid. overhang_max is derived over ALL
# the holes rather than assuming the pegs, so a footprint change re-derives the limit instead of
# silently breaking the rule. (The fab's 0.2 mm copper-to-edge rule is never the binding one here:
# the nearest pad copper, the front shield tabs', stays 13.85 - 2.30/2 - 6.1 = 6.6 mm inside.)
RJ45_HOLE_EDGE_MARGIN = 3.0
RJ45_2X6["overhang_max"] = round(
    min(RJ45_2X6["face_to_peg"] - y - drill / 2 for _n, _x, y, drill, _dia, _k in rj45_2x6_pads())
    - RJ45_HOLE_EDGE_MARGIN,
    6,
)  # 6.175
RJ45_2X6["overhang"] = 6.1
assert RJ45_2X6["overhang"] <= RJ45_2X6["overhang_max"] < RJ45_2X6["overhang"] + 0.1


def emit_rj45_2x6(S=RJ45_2X6):
    """Emit the 12-port field-I/O jack .kicad_mod (see RJ45_2X6 for the drawing references)."""
    hw, cm = S["body_w"] / 2, S["courtyard"]
    y_face, y_back = S["face_to_peg"], S["face_to_peg"] - S["body_d"]  # +10.8 .. -21.7
    y_edge = y_face - S["overhang"]  # the board edge: the face hangs 6.1 beyond the laminate
    L = [
        f'(footprint {q(S["name"])} (version {FP_VERSION}) (generator "imx8nano-gen") '
        '(generator_version "0.1")',
        '(layer "F.Cu")',
        '(descr "Shenzhen Glgnet 45048-99M111 / 5931-Q-S-K11-2x6-L-8C-99(G/G), LCSC C2942265: '
        "12-port (2x6) shielded right-angle 8P8C with 2 green LEDs per upper jack. "
        'Generated from drawing GLG-WL-209 by tools/gen/footprint.py")',
        '(tags "RJ45 8P8C 2x6 12-port shielded THT right-angle Glgnet 45048-99M111")',
        "(attr through_hole)",
        f'(property "Reference" "REF**" (at 0 {num(y_back - 1.5)} 0) (layer "F.SilkS") '
        "(effects (font (size 1 1) (thickness 0.15))))",
        f'(property "Value" {q(S["name"])} (at 0 {num(y_edge - 1.5)} 0) (layer "F.Fab") '
        "(effects (font (size 1 1) (thickness 0.15))))",
    ]
    L.append(
        f"(fp_rect (start {num(-hw)} {num(y_back)}) (end {num(hw)} {num(y_face)}) "
        '(stroke (width 0.1) (type solid)) (fill none) (layer "F.Fab"))'
    )
    # Silkscreen: the two long body edges plus corner ticks only. The four shield tabs sit 1.08 mm
    # inside the body edge, so their pads overhang the body outline -- a full silk rectangle would
    # cross them.
    #
    # Nothing is drawn in front of the LAMINATE edge. The rear line clears the body by g, but the
    # mating face hangs S["overhang"] off the board (board.EDGE_OVERHANG), so silk anywhere near it
    # would print past the routed edge: DRC "silkscreen clipped by board edge", and in fab a line
    # the router cuts through. The front line goes g inside the board edge instead -- the same clip
    # the DIN header applies at its own card edge -- and the F.Fab value text above sits behind it.
    # Both are asserted in tests/test_gen.py.
    g, tick = 0.15, 4.0
    for y in (y_back - g, y_edge - g):
        L.append(
            f"(fp_line (start {num(-hw - g)} {num(y)}) (end {num(hw + g)} {num(y)}) "
            '(stroke (width 0.12) (type solid)) (layer "F.SilkS"))'
        )
    for sx in (-1, 1):
        for y, sy in ((y_back - g, 1), (y_edge - g, -1)):
            L.append(
                f"(fp_line (start {num(sx * (hw + g))} {num(y)}) "
                f"(end {num(sx * (hw + g))} {num(y + sy * tick)}) "
                '(stroke (width 0.12) (type solid)) (layer "F.SilkS"))'
            )
    # Courtyard: must enclose the overhanging shield-tab pads, and reaches the mating face even
    # though the face is off the board, so the placer reserves the overhanging housing -- exactly
    # as the DIN header's courtyard carries its shroud (docs/field-io.md "Placement").
    cx = max(hw, S["tab_span"] / 2 + (S["dia_tab"] + 2 * S["ann_tab"]) / 2) + cm
    L.append(
        f"(fp_rect (start {num(-cx)} {num(y_back - cm)}) (end {num(cx)} {num(y_face)}) "
        '(stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd"))'
    )
    # pin-1 marker of port 1 (upper row, +x contact of the -x-most column)
    p1 = [p for p in rj45_2x6_pads(S) if p[0] == 1][0]
    L.append(
        f"(fp_circle (center {num(p1[1])} {num(p1[2] - 1.6)}) (end {num(p1[1] + 0.3)} "
        f'{num(p1[2] - 1.6)}) (stroke (width 0.12) (type solid)) (fill solid) (layer "F.SilkS"))'
    )
    for num_, x, y, drill, dia, kind in rj45_2x6_pads(S):
        if kind == "peg":
            L.append(
                f'(pad "" np_thru_hole circle (at {num(x)} {num(y)}) (size {num(drill)} {num(drill)}) '
                f'(drill {num(drill)}) (layers "F&B.Cu" "*.Mask"))'
            )
        else:
            shape = "rect" if num_ == 1 else "circle"
            L.append(
                f"(pad {q(num_)} thru_hole {shape} (at {num(x)} {num(y)}) (size {num(dia)} {num(dia)}) "
                f'(drill {num(drill)}) (layers "*.Cu" "*.Mask"))'
            )
    L.append(")")
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------------------------------------
# Amphenol ICC (FCI) 8609, DIN 41612 style C/2, 2 x 16 (rows a + c), right-angle male, THT.
#
# Source for every number below: FCI product customer drawing C-8609-2003 rev G, one A3 sheet,
# scale 3:2, "DIN STANDARD HEADER / DIN 41612 STYLE C/2" (AutoCAD 2009, released 2011-05-13).
# LCSC serves that same drawing as the datasheet for BOTH C464658 (...745ELF) and C464622
# (...755ELF): the drawing's ORDERING INFORMATION block generates the two from one geometry and
# the only field that differs is PERFORMANCE CLASS (4 = DIN 41612 class 3, 5 = class 2), so the
# PCB layout is identical. docs/backplane.md records the 745/755 comparison.
#
# The footprint is GENERATED (emit_din41612_c2 below) to reproduce the part's own EDA model --
# DigiKey https://www.digikey.com/en/models/1525750, the Ultra Librarian footprint
# CONN_86094327313755ELF_AMP, vendored verbatim in data/CONN_86094327313755ELF_AMP.kicad_mod and
# asserted against pad for pad in tests/test_gen.py. The board used KiCad's stock Connector_DIN
# C/2 footprint until the owner compared it with that model and found discrepancies: the vendor
# model drills ALL THREE rows (a, b, c -- 48 holes, so one pattern serves every C/2 loading and
# the drawing's recommended layout) where the stock footprint drilled only the 32 loaded contacts,
# and it uses 1.0922 mm finished holes in 1.6002 mm pads where the stock part used 1.0 in 1.55.
# Rows a + c are the loaded ones on this 32-way part (the STEP model off the same DigiKey page has
# exactly 32 pin solids in two rows 5.08 mm apart); row b is drilled but carries no pin and no net.
#
# What the vendor model cannot carry is this board's orientation convention and the CARD-EDGE
# DATUM, so the generator normalises it: rotated 180 deg (a1 at the origin, x increasing a1->a16,
# the mating face at -y, exactly where the stock footprint put them), pads renamed A1->a1 to match
# the generated symbol, the two flange holes unnamed NPTH as stock KiCad does, and the silkscreen
# clipped at the laminate (the shroud overhangs the board edge by 7.44 mm; the model draws silk
# out to the mating face, which no fab can print) with its back-side pin-1 marker dropped (this
# board's back carries nothing but the BGA). Pads, drills, body, and courtyard are the DigiKey
# model's own numbers, untouched.
#
# Datum.  A DIN 41612 right-angle male is a card-edge part. The drawing's PCB LAYOUT view measures
# the hole pattern from the PCB FRONT EDGE, and the plan view measures the mating face from the
# mounting-hole centres, so the board edge is a dimensioned feature of the connector and the
# housing deliberately hangs off it:
#
#     mating face                        card edge                row a           row c
#         |<------------ 7.44 ----------->|<-2.76->|              |               |
#         |            (overhang)         |     hole centre       |               |
#         |                               |<-2.54->|<---- 5.3 --->|<--- 5.08 ---->|
#         |<-------------- 10.2 ------------------>|              |               |
#         |<------------------------ 12.74 ----------------------->|              |
#         (11.1 is the connector HEIGHT above the board, not a depth along the mating axis: the
#          TERMINATION section dimensions it perpendicular to the board)
#
#   PCB front edge -> row a         5.3  +/-0.1    [dimensioned, PCB LAYOUT view]
#   row a          -> hole centre   2.54 +/-0.1    [dimensioned, PCB LAYOUT view]
#   mating face    -> hole centre  10.2  +0/-0.2   [dimensioned, plan view]
#   => card edge   -> mating face  10.2 - (5.3 - 2.54) = 7.44 mm of housing beyond the laminate.
#
# The 7.44 is derived, not dimensioned -- the drawing never calls out "board edge to mating face"
# directly. Three independent cross-checks, all in docs/backplane.md "Placement datum":
#   * the shoulder in the moulding (where the 48.2 mm shroud steps out to the 54 mm flange section)
#     measures 7.07 mm behind the mating face on the calibrated plan view, i.e. it sits 0.4 mm in
#     front of the derived card edge -- that shoulder is what the card edge butts against;
#   * on the TERMINATION section the three pin rows locate the board at 5.3 / 7.84 / 10.38, and the
#     housing lip drops below the board plane 7.2 mm in front of the mating face;
#   * the owner's production card (MS1.5 ADL 5500, photo) has its board edge on that same shoulder.
STEP_FILE = "86094327313755ELF.stp"
DIN41612_C2_8609 = dict(
    # the generated footprint this describes; tests/test_pcb.py asserts conformance
    name="DIN41612_C2_8609_Horizontal",
    fp="imx8nano:DIN41612_C2_8609_Horizontal",
    rows=("a", "c"),
    positions=16,  # the LOADED rows: 32 contacts on a C/2 "432"
    drilled_rows=("a", "b", "c"),  # the DigiKey model drills row b too: 48 holes
    pitch=2.54,  # contact pitch within a row: 15 x 2.54 = 38.1 +/-0.06
    row_pitch=2.54,  # a -> b -> c; rows a and c are 5.08 apart on a C/2
    row_span=38.1,
    edge_to_row_a=5.3,  # +/-0.1   PCB LAYOUT view
    row_a_to_hole=2.54,  # +/-0.1   PCB LAYOUT view (the hole is IN FRONT of row a)
    face_to_hole=10.2,  # +0/-0.2  plan view
    hole_span=48.26,  # +/-0.1   mounting hole centres
    pcb_hole_dia=2.8,  # +0.1/-0  PCB LAYOUT view; flange bore is "2.5 MIN" => M2.5
    pcb_hole_dia_max=2.9,
    signal_hole_dia=1.0,  # +/-0.1, positional tolerance 0.05 (drawing nominal)
    # ... and the DigiKey EDA model's own numbers (0.043" hole, 0.063" pad, 0.114" flange bore):
    # the hole sits at the top of the drawing's 1.0 +/-0.1 window, which tests/test_pcb.py asserts
    dk_drill=1.0922,
    dk_pad_dia=1.6002,
    dk_npth_dia=2.8956,
    body_len=54.0,  # "54 max" overall, including both flanges
    shroud_len=44.6,  # +0.2/-0
    body_height=11.1,  # "11.1 MAX": height above the board (TERMINATION section), NOT depth
    tail=3.0,  # +0.3/-0.4 solder tail below the seating plane (3.2 +/-0.1 tip)
    tail_dia=0.65,  # "0.65 MAX"
    mating_screw="M2.5",
)
# card edge -> mounting-hole centre, and card edge -> mating face (the overhang)
DIN41612_C2_8609["edge_to_hole"] = round(
    DIN41612_C2_8609["edge_to_row_a"] - DIN41612_C2_8609["row_a_to_hole"], 6
)  # 2.76
DIN41612_C2_8609["overhang"] = round(
    DIN41612_C2_8609["face_to_hole"] - DIN41612_C2_8609["edge_to_hole"], 6
)  # 7.44
DIN41612_C2_8609["face_to_row_a"] = round(
    DIN41612_C2_8609["face_to_hole"] + DIN41612_C2_8609["row_a_to_hole"], 6
)  # 12.74


# Everything the generator draws besides the pads, in this board's frame (a1 at the origin, the
# mating face at -y). Each number is the DigiKey model's own coordinate with the sign flipped --
# the 180 deg normalisation -- and tests/test_gen.py recomputes every one of them from the
# vendored data/CONN_86094327313755ELF_AMP.kicad_mod, so none of these can drift from the source.
DIN41612_C2_8609["dk_graphics"] = dict(
    courtyard=(-8.2042, -12.9846, 46.3042, 6.1341),
    fab=(-7.9502, -12.7306, 46.0502, 5.405),
    silk_x=(-8.0772, 46.1772),  # the two body verticals
    silk_rear_y=5.532,  # the dashed line behind row c
    silk_gap_half=1.03876,  # half of the dash gap over each row-c pad
    silk_w=0.1524,
    fab_w=0.0254,
    pin1_fab=(0.0, -1.905),  # open circle beside a1 on F.Fab
    pin1_silk=(-8.7122, 0.0),  # open circle beside a1 (the model also prints it on B.SilkS;
    pin1_r=0.381,
    pin1_w=0.508,  #  dropped -- this board keeps its back empty (single-sided load,
)  #  ::test_no_footprint_and_no_item_on_the_bottom_side)


def din41612_pads(S=DIN41612_C2_8609):
    """[(name, x, y, drill, pad_dia, kind)] in the footprint frame. kind: signal/peg.

    The DigiKey model's hole pattern: all three rows drilled at 2.54 x 2.54 (a at y 0, b at 2.54,
    c at 5.08; only a and c carry pins on this 32-way part) plus the two flange holes 48.26 apart,
    2.54 in FRONT of row a. Names are lowercase to match the generated symbol's pins."""
    out = []
    for k, r in enumerate(S["drilled_rows"]):
        for i in range(1, S["positions"] + 1):
            out.append(
                (
                    f"{r}{i}",
                    (i - 1) * S["pitch"],
                    k * S["row_pitch"],
                    S["dk_drill"],
                    S["dk_pad_dia"],
                    "signal",
                )
            )
    hx = (S["row_span"] - S["hole_span"]) / 2  # -5.08
    for x in (hx, hx + S["hole_span"]):  # ... and 43.18
        out.append((None, x, -S["row_a_to_hole"], S["dk_npth_dia"], S["dk_npth_dia"], "peg"))
    return out


def emit_din41612_c2(S=DIN41612_C2_8609):
    """Emit the backplane header .kicad_mod: the DigiKey EDA model in this board's frame.

    See the block comment above DIN41612_C2_8609 for what is reproduced verbatim (pads, drills,
    body, courtyard) and what is normalised (orientation, pad names, the silk clip at the
    laminate). The clip: the model draws its silk box out to the mating face, 7.44 mm beyond the
    board edge; the two verticals stop 0.15 mm inside the edge instead -- the same margin the
    12-port jack uses -- and the front line is not drawn at all."""
    G = S["dk_graphics"]
    L = [
        f'(footprint {q(S["name"])} (version {FP_VERSION}) (generator "imx8nano-gen") '
        '(generator_version "0.1")',
        '(layer "F.Cu")',
        '(descr "Amphenol ICC (FCI) 86094327313755ELF, DIN 41612 C/2 right-angle male, rows a+c '
        "loaded (32 of 48 drilled positions), 2.54 mm. Reproduces the DigiKey EDA model "
        "https://www.digikey.com/en/models/1525750 (Ultra Librarian CONN_86094327313755ELF_AMP, "
        "vendored in data/), rotated 180 deg onto the card-edge datum of FCI drawing C-8609-2003 "
        'rev G; generated by tools/gen/footprint.py")',
        '(tags "DIN 41612 IEC 60603 C/2 backplane Amphenol FCI 8609")',
        "(attr through_hole)",
        '(property "Reference" "REF**" (at -5.08 1 0) (layer "F.SilkS") '
        "(effects (font (size 1 1) (thickness 0.15))))",
        f'(property "Value" {q(S["name"])} (at 19.05 7.62 0) (layer "F.Fab") '
        "(effects (font (size 1 1) (thickness 0.15))))",
    ]
    for (x0, y0, x1, y1), layer, w in ((G["courtyard"], "F.CrtYd", 0.05), (G["fab"], "F.Fab", G["fab_w"])):
        L.append(
            f"(fp_rect (start {num(x0)} {num(y0)}) (end {num(x1)} {num(y1)}) "
            f'(stroke (width {num(w)}) (type solid)) (fill none) (layer "{layer}"))'
        )
    # pin-1 markers: the model's open circles beside a1 (front layers only -- see dk_graphics)
    for (cx, cy), layer in ((G["pin1_fab"], "F.Fab"), (G["pin1_silk"], "F.SilkS")):
        L.append(
            f"(fp_circle (center {num(cx)} {num(cy)}) (end {num(cx + G['pin1_r'])} "
            f"{num(cy)}) (stroke (width {num(G['pin1_w'])}) (type solid)) (fill none) "
            f'(layer "{layer}"))'
        )
    # silkscreen: the model's body box, clipped at the laminate (nothing prints past the edge)
    clip = -(S["edge_to_row_a"] - 0.15)
    sx0, sx1, sy, sw = G["silk_x"][0], G["silk_x"][1], G["silk_rear_y"], G["silk_w"]
    for x in (sx0, sx1):
        L.append(
            f"(fp_line (start {num(x)} {num(clip)}) (end {num(x)} {num(sy)}) "
            f'(stroke (width {num(sw)}) (type solid)) (layer "F.SilkS"))'
        )
    # ... and its rear line, dashed so it never crosses a row-c pad
    gh = G["silk_gap_half"]
    runs = [(sx0, -gh)]
    runs += [(k * S["pitch"] + gh, (k + 1) * S["pitch"] - gh) for k in range(S["positions"] - 1)]
    runs += [(S["row_span"] + gh, sx1)]
    for x0, x1 in runs:
        L.append(
            f"(fp_line (start {num(x0)} {num(sy)}) (end {num(x1)} {num(sy)}) "
            f'(stroke (width {num(sw)}) (type solid)) (layer "F.SilkS"))'
        )
    for name, x, y, drill, dia, kind in din41612_pads(S):
        if kind == "peg":
            L.append(
                f'(pad "" np_thru_hole circle (at {num(x)} {num(y)}) '
                f"(size {num(drill)} {num(drill)}) (drill {num(drill)}) "
                '(layers "F&B.Cu" "*.Mask"))'
            )
        else:
            L.append(
                f"(pad {q(name)} thru_hole circle (at {num(x)} {num(y)}) "
                f"(size {num(dia)} {num(dia)}) (drill {num(drill)}) "
                '(layers "*.Cu" "*.Mask"))'
            )
    # 3D body: the vendor STEP (kicad/3d/, same DigiKey page). Its frame is Creo's: mating face at
    # y = 2.33, row a at y = 14.97 with row c 5.08 behind it, pin a1 at the HIGH-x end (x = 43.43;
    # only a 180 deg turn about z keeps the part right-handed with the face at -y), seating plane
    # (body underside) at z = -10.035 with the tail tips 3.2 below it.
    L.append(
        f'(model "${{KIPRJMOD}}/3d/{STEP_FILE}" (offset (xyz 43.43 14.97 10.035)) '
        "(scale (xyz 1 1 1)) (rotate (xyz 0 0 180)))"
    )
    L.append(")")
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------------------------------------
# Tag-Connect TC2050-IDC-NL: the 10-pin spring-pin (pogo) debug footprint, "no legs" version.
#
# This is copper and holes only -- no component stands on it, so it has no BOM line, no CPL row and
# no LCSC number. The plug is the TC2050-IDC-NL cable, a six-dollar tool that is not part of the
# card. Geometry from Tag-Connect's own drawing (TC2050-IDC-NL_Datasheet_8.pdf, sheet 1):
#
#   contact pads      0.031 in +/-0.003  = 0.787 mm, bare copper, no paste
#   pitch             1.27 mm, the two rows +/-0.635 mm either side of the centreline
#   alignment holes   0.039 in +/-0.003  = 0.991 mm, non-plated, three of them: one at x = -3.81 on
#                     the centreline and two at x = +3.81, y = +/-1.016 (0.040 in)
#   keep-out          no track or via between the two pad rows; no other track or signal within
#                     0.020 in (0.508 mm) of a contact pad; no solder paste on the pads
#
# The tool's own pin numbers are a U: pads 1..5 along y = +0.635 left to right, pads 10..6 along
# y = -0.635 left to right (10 above 1, 6 above 5), pin 1 next to the single alignment hole. The
# cable wires plug pad n to IDC pin n, so the pad numbers ARE the ARM Cortex Debug 10-pin numbers
# (docs/field-io.md "Debug and console access"). The same numbers and coordinates as KiCad's stock
# Connector:Tag-Connect_TC2050-IDC-NL_2x05_P1.27mm_Vertical, which tests/test_gen.py compares with.
TC2050 = dict(
    name="TC2050-IDC-NL_2x05_P1.27mm",
    fp="imx8nano:TC2050-IDC-NL_2x05_P1.27mm",
    pitch=1.27,
    row_y=0.635,
    pad_dia=0.7874,
    hole_dia=0.9906,
    holes=((-3.81, 0.0), (3.81, -1.016), (3.81, 1.016)),
    # the plug head, which is wider than the pattern: 0.49 in x 0.265 in (sheet 2). It is the
    # courtyard, so the placer keeps every part out from under the cable's plug.
    head_w=12.446,
    head_d=6.731,
    clearance=0.508,  # pad to any other copper
)


def tc2050_pads(S=TC2050):
    """[(number, x, y)] in the footprint frame: 1..5 on y = +row_y, 10..6 on y = -row_y."""
    p = S["pitch"]
    return [(str(i + 1), (i - 2) * p, S["row_y"]) for i in range(5)] + [
        (str(10 - i), (i - 2) * p, -S["row_y"]) for i in range(5)
    ]


def emit_tc2050_nl(S=TC2050):
    """Emit the TC2050-IDC-NL footprint (see TC2050 for the sources)."""
    hw, hd = S["head_w"] / 2, S["head_d"] / 2
    L = [
        f'(footprint {q(S["name"])} (version {FP_VERSION}) (generator "imx8nano-gen") '
        '(generator_version "0.1")',
        '(layer "F.Cu")',
        '(descr "Tag-Connect TC2050-IDC-NL, 10-pin 1.27 mm spring-pin footprint without legs: '
        "copper pads and three alignment holes, no part. Generated from the Tag-Connect drawing by "
        'tools/gen/footprint.py")',
        '(tags "Tag-Connect TC2050 pogo pin debug SWD no legs")',
        "(attr exclude_from_pos_files exclude_from_bom)",
        '(property "Reference" "REF**" (at 0 -4.2 0) (layer "F.SilkS") '
        "(effects (font (size 1 1) (thickness 0.15))))",
        f'(property "Value" {q(S["name"])} (at 0 4.2 0) (layer "F.Fab") '
        "(effects (font (size 1 1) (thickness 0.15))))",
    ]
    # silk: the bevelled outline of the contact field (x +/-5.08, y +/-2.05 in the stock footprint)
    # and the pin-1 tick, on the 1.27 mm pad grid so it never crosses a pad
    for (x0, y0), (x1, y1) in (
        ((-5.08, -0.65), (-3.1, -2.05)),
        ((-5.08, 0.65), (-5.08, -0.65)),
        ((-3.1, -2.05), (4.48, -2.05)),
        ((-3.1, 2.05), (-5.08, 0.65)),
        ((4.48, -2.05), (5.08, -1.45)),
        ((4.48, 2.05), (-3.1, 2.05)),
        ((4.48, 2.05), (5.08, 1.45)),
        ((5.08, -1.45), (5.08, 1.45)),
        ((-3.175, 1.27), (-3.175, 0.635)),
        ((-2.54, 1.27), (-3.175, 1.27)),
    ):
        L.append(
            f"(fp_line (start {num(x0)} {num(y0)}) (end {num(x1)} {num(y1)}) "
            '(stroke (width 0.12) (type solid)) (layer "F.SilkS"))'
        )
    L.append(
        f"(fp_rect (start {num(-2.54)} {num(-S['row_y'])}) (end {num(2.54)} {num(S['row_y'])}) "
        '(stroke (width 0.1) (type dash)) (fill none) (layer "Cmts.User"))'
    )
    L.append(
        '(fp_text user "no track or via between the rows; 0.508 mm to other copper" '
        '(at 0 3.2 0) (layer "Cmts.User") (effects (font (size 0.5 0.5) (thickness 0.1))))'
    )
    L.append(
        f"(fp_rect (start {num(-hw)} {num(-hd)}) (end {num(hw)} {num(hd)}) "
        '(stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd"))'
    )
    for n_, x, y in tc2050_pads(S):
        L.append(
            f"(pad {q(n_)} smd circle (at {num(x)} {num(y)}) "
            f'(size {num(S["pad_dia"])} {num(S["pad_dia"])}) (layers "F.Cu" "F.Mask"))'
        )
    for x, y in S["holes"]:
        L.append(
            f'(pad "" np_thru_hole circle (at {num(x)} {num(y)}) '
            f"(size {num(S['hole_dia'])} {num(S['hole_dia'])}) (drill {num(S['hole_dia'])}) "
            '(layers "F&B.Cu" "*.Mask"))'
        )
    L.append(")")
    return "\n".join(L) + "\n"
