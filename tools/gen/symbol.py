"""Emit a multi-unit .kicad_sym for the SoC from the ball CSV."""

from . import balls as B, footprint
from .model import Pin, Unit, SymbolDef, layout_two_sided, symbol_text

LIB_VERSION = "20241209"  # KiCad 9 symbol-lib format (readable by 8.99+/9/10)


def _ball_key(ball):
    r, c = B.split_ball(ball)
    return (r, c)


def build_symbol(rows, name="MIMXRT1062CVL5B", split_max=60):
    """Group balls by function group into units. Groups bigger than split_max are chunked."""
    by_group = {}
    for r in rows:
        by_group.setdefault(r["group"], []).append(r)
    order = [g for g in B.GROUP_ORDER if g in by_group] + sorted(set(by_group) - set(B.GROUP_ORDER))
    units, n = {}, 1
    for g in order:
        grp = sorted(by_group[g], key=lambda r: (r["name"], _ball_key(r["ball"])))
        chunks = [grp[i:i + split_max] for i in range(0, len(grp), split_max)]
        for i, ch in enumerate(chunks):
            pins = [Pin(r["ball"], r["name"], r["kicad_type"]) for r in ch]
            placed, rect = layout_two_sided(pins)
            label = g if len(chunks) == 1 else f"{g} {i + 1}"
            units[n] = Unit(placed, rect, label)
            n += 1
    return SymbolDef(name, "U", units, value=name,
                     footprint=f"imx8nano:{footprint.NAME}",
                     description="NXP i.MX RT1062 Cortex-M7, MAPBGA-196 10x10mm 0.65mm (generated; units: "
                                 + ", ".join(u.label for u in units.values()) + ")",
                     datasheet="https://www.nxp.com/docs/en/data-sheet/IMXRT1060IEC.pdf")


def emit_symbol_lib(rows, name="MIMXRT1062CVL5B", **kw):
    s = build_symbol(rows, name, **kw)
    return (f'(kicad_symbol_lib (version {LIB_VERSION}) (generator "imx8nano-gen") '
            f'(generator_version "0.1")\n{symbol_text(s)}\n)\n')
