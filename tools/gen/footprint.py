"""Emit a BGA .kicad_mod from a ball map."""
from . import balls as B
from .sexp import q, num

FP_VERSION = "20241229"  # KiCad 9 footprint format

NAME = f"BGA-196_{B.BODY:.0f}x{B.BODY:.0f}mm_P{B.PITCH}mm"
# 0.30 mm NSMD land is the usual choice for a 0.65 mm-pitch MAPBGA (JLCPCB BGA guidance: NSMD,
# land ~80 % of the ball). The ball diameter is in Figure 53 of IMXRT1060CEC, which is a drawing
# `pdftotext` cannot read, so this is a convention, not a datasheet number -- see docs/pin-data.md.
PAD_DIA = 0.30


def emit_bga(ball_names, name=NAME, body=B.BODY, pitch=B.PITCH, pad_dia=PAD_DIA,
             solder_mask_defined=False, mask_defined_copper_extra=0.05, courtyard_margin=0.5,
             descr="NXP MAPBGA-196 10x10mm 0.65mm pitch, MIMXRT1062CVL5B (generated)"):
    """ball_names: iterable of ball ids (e.g. 'A1').
    solder_mask_defined: copper pad is pad_dia+extra, mask opening is pad_dia.
    Otherwise copper == pad_dia with mask margin 0 (NSMD, the default here)."""
    copper = pad_dia + (mask_defined_copper_extra if solder_mask_defined else 0.0)
    margin = -(mask_defined_copper_extra / 2) if solder_mask_defined else 0.0
    h = body / 2
    cy = h + courtyard_margin
    L = [f'(footprint {q(name)} (version {FP_VERSION}) (generator "imx8nano-gen") (generator_version "0.1")',
         '(layer "F.Cu")', f'(descr {q(descr)})',
         f'(tags "BGA 196 {pitch}mm i.MXRT1062")', "(attr smd)",
         f'(property "Reference" "REF**" (at 0 {num(-h - 1.5)} 0) (layer "F.SilkS") '
         '(effects (font (size 1 1) (thickness 0.15))))',
         f'(property "Value" {q(name)} (at 0 {num(h + 1.5)} 0) (layer "F.Fab") '
         '(effects (font (size 1 1) (thickness 0.15))))']
    c = 1.5  # A1 chamfer
    L.append(f'(fp_poly (pts (xy {num(-h + c)} {num(-h)}) (xy {num(h)} {num(-h)}) (xy {num(h)} {num(h)}) '
             f'(xy {num(-h)} {num(h)}) (xy {num(-h)} {num(-h + c)})) (stroke (width 0.1) (type solid)) '
             '(fill none) (layer "F.Fab"))')
    L.append(f'(fp_rect (start {num(-cy)} {num(-cy)}) (end {num(cy)} {num(cy)}) '
             '(stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd"))')
    for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        x, y = sx * (h + 0.1), sy * (h + 0.1)
        L.append(f'(fp_line (start {num(x)} {num(y)}) (end {num(x - sx * 1.5)} {num(y)}) '
                 '(stroke (width 0.12) (type solid)) (layer "F.SilkS"))')
        L.append(f'(fp_line (start {num(x)} {num(y)}) (end {num(x)} {num(y - sy * 1.5)}) '
                 '(stroke (width 0.12) (type solid)) (layer "F.SilkS"))')
    L.append(f'(fp_circle (center {num(-h - 0.9)} {num(-h - 0.9)}) (end {num(-h - 0.6)} {num(-h - 0.9)}) '
             '(stroke (width 0.12) (type solid)) (fill solid) (layer "F.SilkS"))')
    for b in sorted(set(ball_names), key=B.split_ball):
        x, y = B.ball_xy(b, pitch)
        L.append(f'(pad {q(b)} smd circle (at {num(x)} {num(y)}) (size {num(copper)} {num(copper)}) '
                 f'(layers "F.Cu" "F.Mask" "F.Paste") (solder_mask_margin {num(margin)}) '
                 f'(solder_paste_margin_ratio -0.1))')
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
    body_w=87.18, body_d=32.5, body_h=25.30, shield_w=86.98,
    port_pitch=13.98,            # between adjacent jack columns
    contact_pitch=1.27,          # between adjacent contacts of one jack (the stagger)
    row_step=2.54,               # depth between the two staggered half-rows of one jack
    d_upper=15.14,               # depth of the upper jack's odd contacts (1, 3, 5, 7)
    d_lower=8.89,                # depth of the lower jack's even contacts (2, 4, 6, 8)
    d_led=18.47,
    led_span=12.19,              # LED pin 13 to LED pin 16
    led_pair=2.54,               # 13 to 14, and 15 to 16
    tab_span=86.86,              # between the outer 1.70 mm shield-tab holes
    tab_depth_front=3.05,        # both sides
    tab_depth_left=15.47,        # the second left-hand tab ...
    tab_depth_right=11.38,       # ... sits deeper than the second right-hand one: the block is keyed
    peg_span=81.30,
    face_to_peg=10.8,            # mating face is this far in front of the peg row (side view)
    dia_signal=1.02, dia_led=1.10, dia_tab=1.70, dia_peg=3.25,
    ann_signal=0.29, ann_led=0.26, ann_tab=0.30,   # LED pads: 1.79 mm between columns, so 1.62 max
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
            out.append(((p - 1) * 8 + n, x, y, S["dia_signal"], S["dia_signal"] + 2 * S["ann_signal"], "signal"))
            # lower port: mirrored, contact 1 at -x, odd contacts on the shallower half-row
            p = j + 7
            x = x0 + (n - 4.5) * S["contact_pitch"]
            y = -(d_lo_odd if n % 2 else S["d_lower"])
            out.append(((p - 1) * 8 + n, x, y, S["dia_signal"], S["dia_signal"] + 2 * S["ann_signal"], "signal"))
        # the two green LEDs of the upper jack: pins 13/14 left, 15/16 right (drawing "LED PIN DEFINE")
        half, pair = S["led_span"] / 2, S["led_pair"]
        for k, x in enumerate((-half, -half + pair, half - pair, half)):
            out.append((96 + j * 4 + k + 1, x0 + x, -S["d_led"], S["dia_led"],
                        S["dia_led"] + 2 * S["ann_led"], "led"))
    tx = S["tab_span"] / 2
    for k, (x, d) in enumerate(((-tx, S["tab_depth_front"]), (-tx, S["tab_depth_left"]),
                                (tx, S["tab_depth_front"]), (tx, S["tab_depth_right"]))):
        out.append((121 + k, x, -d, S["dia_tab"], S["dia_tab"] + 2 * S["ann_tab"], "tab"))
    for x in (-S["peg_span"] / 2, S["peg_span"] / 2):
        out.append((None, x, 0.0, S["dia_peg"], S["dia_peg"], "peg"))
    return out


def emit_rj45_2x6(S=RJ45_2X6):
    """Emit the 12-port field-I/O jack .kicad_mod (see RJ45_2X6 for the drawing references)."""
    hw, cm = S["body_w"] / 2, S["courtyard"]
    y_face, y_back = S["face_to_peg"], S["face_to_peg"] - S["body_d"]      # +10.8 .. -21.7
    L = [f'(footprint {q(S["name"])} (version {FP_VERSION}) (generator "imx8nano-gen") '
         '(generator_version "0.1")', '(layer "F.Cu")',
         '(descr "Shenzhen Glgnet 45048-99M111 / 5931-Q-S-K11-2x6-L-8C-99(G/G), LCSC C2942265: '
         '12-port (2x6) shielded right-angle 8P8C with 2 green LEDs per upper jack. '
         'Generated from drawing GLG-WL-209 by tools/gen/footprint.py")',
         '(tags "RJ45 8P8C 2x6 12-port shielded THT right-angle Glgnet 45048-99M111")',
         "(attr through_hole)",
         f'(property "Reference" "REF**" (at 0 {num(y_back - 1.5)} 0) (layer "F.SilkS") '
         '(effects (font (size 1 1) (thickness 0.15))))',
         f'(property "Value" {q(S["name"])} (at 0 {num(y_face - 1.5)} 0) (layer "F.Fab") '
         '(effects (font (size 1 1) (thickness 0.15))))']
    L.append(f'(fp_rect (start {num(-hw)} {num(y_back)}) (end {num(hw)} {num(y_face)}) '
             '(stroke (width 0.1) (type solid)) (fill none) (layer "F.Fab"))')
    # Silkscreen: the two long body edges plus corner ticks only. The four shield tabs sit 1.08 mm
    # inside the body edge, so their pads overhang the body outline -- a full silk rectangle would
    # cross them.
    #
    # Nothing is drawn in FRONT of the mating face. The rear line clears the body by g, but the front
    # face is the board edge (the part is in board.EDGE_FLUSH), so the matching +g there would put
    # silk 0.15 mm off the laminate: DRC "silkscreen clipped by board edge", and in fab a line that
    # ends at the routed edge. The front line goes g *inside* the face instead; same for the F.Fab
    # value text above. Both are asserted in tests/test_gen.py.
    g, tick = 0.15, 4.0
    for y in (y_back - g, y_face - g):
        L.append(f'(fp_line (start {num(-hw - g)} {num(y)}) (end {num(hw + g)} {num(y)}) '
                 '(stroke (width 0.12) (type solid)) (layer "F.SilkS"))')
    for sx in (-1, 1):
        for y, sy in ((y_back - g, 1), (y_face - g, -1)):
            L.append(f'(fp_line (start {num(sx * (hw + g))} {num(y)}) '
                     f'(end {num(sx * (hw + g))} {num(y + sy * tick)}) '
                     '(stroke (width 0.12) (type solid)) (layer "F.SilkS"))')
    # Courtyard: must enclose the overhanging shield-tab pads, and is flush with the mating face
    # because that face is the board edge (docs/field-io.md "Placement").
    cx = max(hw, S["tab_span"] / 2 + (S["dia_tab"] + 2 * S["ann_tab"]) / 2) + cm
    L.append(f'(fp_rect (start {num(-cx)} {num(y_back - cm)}) (end {num(cx)} {num(y_face)}) '
             '(stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd"))')
    # pin-1 marker of port 1 (upper row, +x contact of the -x-most column)
    p1 = [p for p in rj45_2x6_pads(S) if p[0] == 1][0]
    L.append(f'(fp_circle (center {num(p1[1])} {num(p1[2] - 1.6)}) (end {num(p1[1] + 0.3)} '
             f'{num(p1[2] - 1.6)}) (stroke (width 0.12) (type solid)) (fill solid) (layer "F.SilkS"))')
    for num_, x, y, drill, dia, kind in rj45_2x6_pads(S):
        if kind == "peg":
            L.append(f'(pad "" np_thru_hole circle (at {num(x)} {num(y)}) (size {num(drill)} {num(drill)}) '
                     f'(drill {num(drill)}) (layers "F&B.Cu" "*.Mask"))')
        else:
            shape = "rect" if num_ == 1 else "circle"
            L.append(f'(pad {q(num_)} thru_hole {shape} (at {num(x)} {num(y)}) (size {num(dia)} {num(dia)}) '
                     f'(drill {num(drill)}) (layers "*.Cu" "*.Mask"))')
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
# This is NOT a footprint generator: KiCad's stock Connector_DIN footprint already matches the
# drawing, and tests/test_pcb.py asserts that pad for pad against the dict below. What the dict
# adds is the one thing a footprint cannot carry -- the CARD-EDGE DATUM.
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
#         |<---------- body 11.1 deep ---------->|  (3.66 of it on the laminate)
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
DIN41612_C2_8609 = dict(
    # the KiCad stock footprint this describes; tests/test_pcb.py asserts conformance
    fp="Connector_DIN:DIN41612_C2_2x16_Male_Horizontal_THT",
    rows=("a", "c"), positions=16,
    pitch=2.54,                  # contact pitch within a row: 15 x 2.54 = 38.1 +/-0.06
    row_pitch=2.54,              # a -> b -> c; rows a and c are 5.08 apart on a C/2
    row_span=38.1,
    edge_to_row_a=5.3,           # +/-0.1   PCB LAYOUT view
    row_a_to_hole=2.54,          # +/-0.1   PCB LAYOUT view (the hole is IN FRONT of row a)
    face_to_hole=10.2,           # +0/-0.2  plan view
    hole_span=48.26,             # +/-0.1   mounting hole centres
    pcb_hole_dia=2.8,            # +0.1/-0  PCB LAYOUT view; flange bore is "2.5 MIN" => M2.5
    pcb_hole_dia_max=2.9,
    signal_hole_dia=1.0,         # +/-0.1, positional tolerance 0.05
    body_len=54.0,               # "54 max" overall, including both flanges
    shroud_len=44.6,             # +0.2/-0
    body_depth=11.1,             # "11.1 MAX"; measured 11.18 off the calibrated plan view
    tail=3.0,                    # +0.3/-0.4 solder tail below the seating plane (3.2 +/-0.1 tip)
    tail_dia=0.65,               # "0.65 MAX"
    mating_screw="M2.5",
)
# card edge -> mounting-hole centre, and card edge -> mating face (the overhang)
DIN41612_C2_8609["edge_to_hole"] = round(
    DIN41612_C2_8609["edge_to_row_a"] - DIN41612_C2_8609["row_a_to_hole"], 6)          # 2.76
DIN41612_C2_8609["overhang"] = round(
    DIN41612_C2_8609["face_to_hole"] - DIN41612_C2_8609["edge_to_hole"], 6)            # 7.44
DIN41612_C2_8609["face_to_row_a"] = round(
    DIN41612_C2_8609["face_to_hole"] + DIN41612_C2_8609["row_a_to_hole"], 6)           # 12.74
# how much of the 11.1 mm body actually lands on the laminate
DIN41612_C2_8609["body_on_board"] = round(
    DIN41612_C2_8609["body_depth"] - DIN41612_C2_8609["overhang"], 6)                  # 3.66
