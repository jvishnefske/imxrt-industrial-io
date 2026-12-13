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

# Re-plan the BGA dog-bone fan-out into data/u1_fanout.csv (~30 s; only when U1's nets change)
fanout: sch
    python3 -m gen fanout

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

# JLCPCB fab+assembly package into fab/ (gerbers zip, BOM, CPL, manifest); strict=true fails on unrouted
fab board="kicad/imx8nano.routed.kicad_pcb" strict="false":
    python3 tools/fab.py --board "{{board}}" --strict "{{strict}}"

# Release package into dist/ (what the release workflow runs): browser-viewable renders/SVG/PDF first, fab zip only if fab.py --strict true passes
release tag="dev" *args:
    python3 tools/release.py --tag "{{tag}}" {{args}}

# Route kicad/imx8nano.kicad_pcb with kopt into kicad/imx8nano.routed.kicad_pcb (~2 h); arguments go to tools/route.sh: --quick --no-check --work DIR --out FILE
kopt *args:
    tools/route.sh {{args}}

# ERC on the board schematic (errors fail; library/footprint-link warnings ignored)
erc: sch
    mkdir -p build
    python3 -m gen erc kicad/imx8nano.kicad_sch -o build/imx8nano.erc.json --ignore lib_symbol_issues,footprint_link_issues,isolated_pin_label

# Fuzz every atheris target for `seconds` each (needs `pip install atheris`; see fuzz/README.md)
fuzz seconds="60":
    for t in sexp pinparse pinmux balls; do mkdir -p fuzz/work/$t; python3 fuzz/fuzz_$t.py -max_total_time={{seconds}} fuzz/work/$t fuzz/corpus/$t; done

clean:
    rm -rf build fuzz/work fuzz/artifacts
