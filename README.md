# imx8nano

Reproducible KiCad 8/9 project tooling for the NXP **MIMX8MN1DVTJZAA** (i.MX 8M Nano, FCBGA, 14x14 mm,
0.5 mm pitch). This repo currently holds tooling only; the board is not designed yet.

## Environment
```
nix develop --extra-experimental-features 'nix-command flakes'   # harmless "unknown setting" warnings may print
```
Provides `kicad-cli` (nixpkgs KiCad, currently 10.0.x; reads/writes 8/9-era formats, generated files
use KiCad 9 format versions), python3 with `pytest` and `sexpdata`, and poppler (`pdftotext`).
Notes: nixpkgs KiCad exposes no `pcbnew` Python module in this shell, so the generators write
s-expressions directly (`tools/gen/sexp.py`) and do not need it. `easyeda2kicad` is not in nixpkgs:
`pipx install easyeda2kicad` (a copy exists in `~/.local/bin` on this machine) for LCSC parts.

## Layout
* `data/imx8mn_balls.csv` ball map (420 balls) parsed from the NXP datasheet; see `docs/pin-data.md` (gaps!)
* `tools/gen/` generators: `symbol.py` (multi-unit .kicad_sym by function group), `footprint.py`
  (BGA .kicad_mod), `schematic.py` (flat .kicad_sch from `Design`/`Part` Python objects, nets by labels),
  `kicli.py` (ERC / BOM / netlist via kicad-cli), `bom.py`, `pinparse.py`
* `tools/bom_unique.py` fails if unique (value, footprint, LCSC) lines exceed `bom/budget.txt`
* `tools/examples/demo.py` end-to-end sample into `build/demo/`
* `tools/check.sh` pytest + BOM budget + ERC (the pre-push gate)

## Usage
```
export PYTHONPATH=$PWD/tools
python -m gen sym   -o build/imx8mn.kicad_sym
python -m gen mod   -o build/imx8nano.pretty/BGA-486_14x14mm_P0.5mm.kicad_mod [--pad 0.25] [--no-smd-mask]
python -m gen erc   some.kicad_sch --ignore pin_not_connected
python -m gen bom   some.kicad_sch
python tools/bom_unique.py some.kicad_sch   # or a kicad-cli BOM csv
tools/check.sh
```
Footprint note: default is solder-mask-defined: 0.25 mm mask opening on 0.30 mm copper
(`solder_mask_margin -0.025`); `--no-smd-mask` gives plain 0.25 mm pads. Datasheet ball is 0.3 mm.
