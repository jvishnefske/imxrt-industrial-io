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

# Regenerate kicad/imx8nano.kicad_sch from design/imx8nano.py (+ design/rt1062_core.py)
sch:
    python3 design/imx8nano.py kicad

# Regenerate the BGA footprint and MCU symbol
lib:
    python3 -m gen mod
    python3 -m gen sym

# Regenerate kicad/imx8nano.kicad_pcb (6-layer, 100x100, footprints+nets, starting placement)
pcb: sch lib
    python3 -m gen pcb

# Regenerate docs/rt1062-pinmap.md from the design + the NXP data
pinmap:
    python3 tools/pinmap_doc.py

# F.Cu area budget of the generated board (docs/field-io.md "What fits in 100 x 100")
area:
    python3 tools/area_budget.py

# Unique-BOM-line count against bom/budget.txt
bom: sch
    python3 tools/bom_unique.py kicad/imx8nano.kicad_sch

# Guard for `fab`: the routed board must exist and be newer than the generated board (never starts the ~2 h route)
[private]
routed board:
    #!/usr/bin/env bash
    set -euo pipefail
    r="{{board}}"
    if [ ! -f "$r" ]; then echo "$r is missing: run 'just kopt' (~2 h) first" >&2; exit 1; fi
    if [ "$r" = kicad/imx8nano.routed.kicad_pcb ] && [ kicad/imx8nano.kicad_pcb -nt "$r" ]; then echo "$r is older than kicad/imx8nano.kicad_pcb: run 'just kopt' again" >&2; exit 1; fi

# JLCPCB fab+assembly package into fab/ (gerbers zip, BOM, CPL, manifest); needs a current routed board (just kopt); strict=true fails on unrouted
fab board="kicad/imx8nano.routed.kicad_pcb" strict="false": (routed board)
    python3 tools/fab.py --board "{{board}}" --strict "{{strict}}"

# Route kicad/imx8nano.kicad_pcb with kopt into kicad/imx8nano.routed.kicad_pcb (~2 h); arguments go to tools/route.sh: --quick --no-check --work DIR --out FILE
kopt *args:
    tools/route.sh {{args}}

# ERC on the board schematic (errors fail; library/footprint-link warnings ignored)
erc: sch
    mkdir -p build
    python3 -m gen erc kicad/imx8nano.kicad_sch -o build/imx8nano.erc.json --ignore lib_symbol_issues,footprint_link_issues,isolated_pin_label

clean:
    rm -rf build
