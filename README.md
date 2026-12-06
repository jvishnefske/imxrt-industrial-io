# imx8nano

Reproducible KiCad 8/9 project tooling and a generated schematic/PCB for the NXP **MIMX8MN1DVTJZAA**
(i.MX 8M Nano, FCBGA, 14x14 mm, 0.5 mm pitch).

On the `industrial-io` branch the board is a **rack I/O controller**: powered from a DIN 41612 C/2
backplane at 24 V, with **one 12-port (2 x 6) RJ45 block** on the front edge of which **7 ports are
populated** (2 x RS-422 + CAN FD, 6 digital out, 12 digital in, 8 x 4-20 mA in, 4 x 4-20 mA out), an
andon LED stack, and a double-sided load (SoC + LPDDR4 on B.Cu so their decoupling sits on F.Cu
directly opposite the power balls). See **docs/backplane.md**, **docs/field-io.md**,
**docs/parts-from-imx6.md** and the double-sided-load section of **docs/stackup.md**. The schematic
and PCB are generated and unrouted.

**No Ethernet port and no debug connector.** The RTL8201F PHY is on the board with all its support
parts, but the magjack (J1) is not: its MDI pairs end on unpopulated DNP pads (TP1-TP6) next to the
PHY, so where Ethernet leaves the card is still open. **Firmware: there is no usable ENET link on
this build.** Likewise the 7-pin JST-SH JTAG header (J5) is gone and TP7-TP14 carry the same signals
on DNP pads (VREF is 1.8 V - `NVCC_JTAG` is the 1.8 V bank). Flashing is unchanged: USB serial
download over USB-C. Neither pad cluster is a BOM line or a CPL row.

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
* `tools/imx6_parts.py` re-extracts `data/imx6_parts.csv`, the imx6 reference design's JLC-basic part set
  that `tests/test_parts_from_imx6.py` gates every commodity BOM line against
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
