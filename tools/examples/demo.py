"""Demo: the MCU + a couple of passives; builds build/demo/ (sch, sym, pretty)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gen import balls as B, symbol, footprint
from gen.schematic import Design, Part, emit_schematic

ROOT = Path(__file__).resolve().parents[2]


def build(outdir=ROOT / "build" / "demo"):
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    rows = B.load_balls()
    sym = symbol.build_symbol(rows)
    soc = Part(
        "U1",
        sym.name,
        value=sym.name,
        lcsc="",
        fields={"MPN": "MIMXRT1062CVL5B"},
        unit_pos={i + 1: (60 + 70 * (i % 4), 80 + 150 * (i // 4)) for i in range(len(sym.units))},
        nets={
            r["ball"]: r["name"] + ("_" + r["ball"] if r["name"] in ("VSS",) else "")
            for r in rows
            if r["name"] == "ONOFF"
        }
        | {r["ball"]: "GND" for r in rows if r["name"] == "VSS"},
    )
    parts = [
        soc,
        Part(
            "R1",
            "R",
            "10k",
            "Resistor_SMD:R_0402_1005Metric",
            "C25744",
            nets={"1": "ONOFF", "2": "GND"},
            pos=(300, 60),
        ),
        Part(
            "C1",
            "C",
            "100nF",
            "Capacitor_SMD:C_0402_1005Metric",
            "C1525",
            nets={"1": "ONOFF", "2": "GND"},
            pos=(320, 60),
        ),
        Part(
            "C2",
            "C",
            "100nF",
            "Capacitor_SMD:C_0402_1005Metric",
            "C1525",
            nets={"1": "GND", "2": "GND"},
            pos=(340, 60),
        ),
    ]
    d = Design("demo", parts, {sym.name: sym})
    (outdir / "demo.kicad_sch").write_text(emit_schematic(d))
    (outdir / "mimxrt1062.kicad_sym").write_text(symbol.emit_symbol_lib(rows))
    pretty = outdir / "imx8nano.pretty"
    pretty.mkdir(exist_ok=True)
    (pretty / f"{footprint.NAME}.kicad_mod").write_text(footprint.emit_bga([r["ball"] for r in rows]))
    return outdir / "demo.kicad_sch"


if __name__ == "__main__":
    print(build())
