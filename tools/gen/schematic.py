"""Emit a flat .kicad_sch from a Python netlist description.

Connectivity is made with local labels placed exactly on pin end points (no wires).
"""

import uuid as _uuid
from dataclasses import dataclass, field
from .model import symbol_text, builtin, FONT, FONT_HIDE
from .sexp import q, num

SCH_VERSION = "20250114"


@dataclass
class Part:
    ref: str
    symbol: str  # key in Design.symbols or builtin name (R, C, Conn_N)
    value: str = ""
    footprint: str = ""
    lcsc: str = ""
    nets: dict = field(default_factory=dict)  # pin number -> net name
    pos: tuple = (50.8, 50.8)  # single-unit parts
    unit_pos: dict = field(default_factory=dict)  # multi-unit: unit -> (x, y)
    fields: dict = field(default_factory=dict)
    in_bom: bool = True  # False -> exclude_from_bom (e.g. mounting holes)
    dnp: bool = False  # True -> (dnp yes): footprint placed, part not fitted


@dataclass
class Design:
    name: str
    parts: list
    symbols: dict = field(default_factory=dict)  # name -> SymbolDef
    paper: str = "A1"

    def sym(self, key):
        return self.symbols[key] if key in self.symbols else builtin(key)


def _uid(seed):
    return str(_uuid.uuid5(_uuid.NAMESPACE_URL, seed))


def _label_angle(pin_angle):
    return (pin_angle + 180) % 360


def emit_schematic(d: Design):
    root = _uid("root:" + d.name)
    keys = []
    for p in d.parts:
        if p.symbol not in keys:
            keys.append(p.symbol)
    out = [
        f'(kicad_sch (version {SCH_VERSION}) (generator "imx8nano-gen") (generator_version "0.1")',
        f"(uuid {q(root)})",
        f"(paper {q(d.paper)})",
        "(lib_symbols",
    ]
    for k in keys:
        out.append(symbol_text(d.sym(k), lib_prefix="gen:"))
    out.append(")")
    labels = []
    ncs = []
    for p in d.parts:
        s = d.sym(p.symbol)
        placements = p.unit_pos or {1: p.pos}
        for unit, (X, Y) in sorted(placements.items()):
            X, Y = round(X / 2.54) * 2.54, round(Y / 2.54) * 2.54  # keep pins on the 1.27 grid
            u = s.units[unit]
            top = u.rect[1]
            props = {
                "Reference": p.ref,
                "Value": p.value or s.value,
                "Footprint": p.footprint or s.footprint,
                "Datasheet": s.datasheet,
                "LCSC": p.lcsc,
                **p.fields,
            }
            out.append(
                f"(symbol (lib_id {q('gen:' + s.name)}) (at {num(X)} {num(Y)} 0) (unit {unit}) "
                f"(exclude_from_sim no) (in_bom {'yes' if p.in_bom else 'no'}) (on_board yes) "
                f"(dnp {'yes' if p.dnp else 'no'}) "
                f"(uuid {q(_uid(f'{d.name}:{p.ref}:{unit}'))})"
            )
            for i, (k, v) in enumerate(props.items()):
                vis = FONT if k in ("Reference", "Value") else FONT_HIDE
                dy = (-top - 2.54 - 2.54 * i) if k in ("Reference", "Value") else 0
                out.append(f"(property {q(k)} {q(v)} (at {num(X)} {num(Y + dy)} 0) {vis})")
            for pin in u.pins:
                out.append(f"(pin {q(pin.number)} (uuid {q(_uid(f'{d.name}:{p.ref}:{unit}:{pin.number}'))}))")
                net = p.nets.get(pin.number)
                if net == "NC":
                    ncs.append((X + pin.x, Y - pin.y, f"{p.ref}.{pin.number}"))
                elif net:
                    labels.append(
                        (net, X + pin.x, Y - pin.y, _label_angle(pin.angle), f"{p.ref}.{pin.number}")
                    )
            out.append(
                f"(instances (project {q(d.name)} (path {q('/' + root)} "
                f"(reference {q(p.ref)}) (unit {unit}))))"
            )
            out.append(")")
    for net, x, y, ang, tag in labels:
        out.append(
            f"(label {q(net)} (at {num(x)} {num(y)} {ang}) {FONT} (uuid {q(_uid(f'{d.name}:lbl:{tag}'))}))"
        )
    for x, y, tag in ncs:
        out.append(f"(no_connect (at {num(x)} {num(y)}) (uuid {q(_uid(f'{d.name}:nc:{tag}'))}))")
    out.append('(sheet_instances (path "/" (page "1")))')
    out.append(")")
    return "\n".join(out) + "\n"
