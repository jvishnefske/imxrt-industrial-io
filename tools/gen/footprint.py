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
