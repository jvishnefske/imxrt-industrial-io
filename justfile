# Run inside `nix develop`, or prefix with `nix develop -c just <recipe>`.
set shell := ["bash", "-euo", "pipefail", "-c"]
export PYTHONPATH := justfile_directory() / "tools"

default:
    @just --list

# Full gate: tests + BOM budget + ERC
check:
    tools/check.sh

test:
    python3 -m pytest -q tests

# Regenerate kicad/imx8nano.kicad_sch from design/imx8nano.py
sch:
    python3 design/imx8nano.py kicad

# Regenerate the BGA footprint and SoC symbol
lib:
    python3 -m gen mod
    python3 -m gen sym

# Regenerate kicad/imx8nano.kicad_pcb (6-layer, 100x100, footprints+nets, starting placement)
pcb: sch lib
    python3 -m gen pcb

# Unique-BOM-line count against bom/budget.txt
bom: sch
    python3 tools/bom_unique.py kicad/imx8nano.kicad_sch

# ERC on the board schematic (errors fail; library/footprint-link warnings ignored)
erc: sch
    mkdir -p build
    python3 -m gen erc kicad/imx8nano.kicad_sch -o build/imx8nano.erc.json --ignore lib_symbol_issues,footprint_link_issues,isolated_pin_label

clean:
    rm -rf build
