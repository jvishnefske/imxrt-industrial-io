"""Symbol model shared by the .kicad_sym and .kicad_sch emitters."""

from dataclasses import dataclass, field
from .sexp import q, num

PIN_LEN = 2.54
FONT = "(effects (font (size 1.27 1.27)))"
FONT_HIDE = "(effects (font (size 1.27 1.27)) (hide yes))"


@dataclass
class Pin:
    number: str
    name: str
    etype: str = "passive"
    x: float = 0.0
    y: float = 0.0
    angle: int = 0  # direction the pin line points, from connection point to body
    length: float = PIN_LEN


@dataclass
class Unit:
    pins: list
    rect: tuple  # (x1, y1, x2, y2)
    label: str = ""


@dataclass
class SymbolDef:
    name: str
    ref_prefix: str
    units: dict  # unit number -> Unit
    value: str = ""
    footprint: str = ""
    datasheet: str = ""
    description: str = ""
    extra: dict = field(default_factory=dict)
    in_bom: bool = True


def _grid(v, g=2.54):
    return round(v / g) * g


def layout_two_sided(pins, min_half=2):
    """Place pins on left/right sides of a box on the 2.54 grid. Returns (pins, rect)."""
    n = len(pins)
    half = max((n + 1) // 2, min_half)
    top = -(-half // 2) * 2.54  # ceil(half/2) * 2.54
    w = 25.4
    placed = []
    for i, p in enumerate(pins):
        side_left = i < half
        row = i if side_left else i - half
        placed.append(
            Pin(
                p.number,
                p.name,
                p.etype,
                (-w / 2 - PIN_LEN) if side_left else (w / 2 + PIN_LEN),
                top - 2.54 * (row + 1) + 2.54 / 2 * 0,
                0 if side_left else 180,
            )
        )
    return placed, (-w / 2, top, w / 2, -top)


def _prop(name, val, x, y, hide=False):
    return f"(property {q(name)} {q(val)} (at {num(x)} {num(y)} 0) {FONT_HIDE if hide else FONT})"


def symbol_text(s: SymbolDef, lib_prefix="", indent="  "):
    """S-expression for one symbol. lib_prefix 'lib:' for embedding in a schematic."""
    top = max(u.rect[1] for u in s.units.values())
    out = [
        f"(symbol {q(lib_prefix + s.name)} (exclude_from_sim no) (in_bom {'yes' if s.in_bom else 'no'}) (on_board yes)",
        _prop("Reference", s.ref_prefix, 0, top + 2.54),
        _prop("Value", s.value or s.name, 0, top + 5.08),
        _prop("Footprint", s.footprint, 0, 0, True),
        _prop("Datasheet", s.datasheet, 0, 0, True),
        _prop("Description", s.description, 0, 0, True),
    ]
    for k, v in s.extra.items():
        out.append(_prop(k, v, 0, 0, True))
    for n, u in sorted(s.units.items()):
        x1, y1, x2, y2 = u.rect
        out.append(f"(symbol {q(s.name + f'_{n}_1')}")
        out.append(
            f"(rectangle (start {num(x1)} {num(y1)}) (end {num(x2)} {num(y2)}) "
            f"(stroke (width 0.254) (type default)) (fill (type background)))"
        )
        for p in u.pins:
            out.append(
                f"(pin {p.etype} line (at {num(p.x)} {num(p.y)} {p.angle}) (length {num(p.length)}) "
                f"(name {q(p.name)} {FONT}) (number {q(p.number)} {FONT}))"
            )
        out.append(")")
    out.append(")")
    return "\n".join(out)


# ---- small built-in library of passives / connectors ---------------------


def two_pin(name, prefix, value=""):
    pins = [Pin("1", "~", "passive", 0, 3.81, 270), Pin("2", "~", "passive", 0, -3.81, 90)]
    return SymbolDef(name, prefix, {1: Unit(pins, (-1.016, 2.54, 1.016, -2.54))}, value=value)


def connector(name, n):
    pins = [Pin(str(i + 1), f"Pin_{i + 1}", "passive", -5.08, (n - 1) * 1.27 - i * 2.54, 0) for i in range(n)]
    h = n * 1.27
    return SymbolDef(name, "J", {1: Unit(pins, (-2.54, h, 2.54, -h))})


def builtin(name):
    if name == "R":
        return two_pin("R", "R", "R")
    if name == "C":
        return two_pin("C", "C", "C")
    if name.startswith("Conn_"):
        return connector(name, int(name.split("_")[1]))
    raise KeyError(name)
