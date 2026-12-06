#!/usr/bin/env bash
# Tests + BOM budget + ERC. Run inside `nix develop` (or have pytest/kicad-cli on PATH).
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONPATH="$PWD/tools${PYTHONPATH:+:$PYTHONPATH}"

echo "== pytest"
python3 -m pytest -q tests

echo "== generate demo project"
python3 tools/examples/demo.py

echo "== generate board schematic"
python3 design/imx8nano.py kicad
echo "== BOM budget"
python3 tools/bom_unique.py build/demo/demo.kicad_sch
python3 tools/bom_unique.py kicad/imx8nano.kicad_sch

echo "== ERC"
if command -v kicad-cli >/dev/null; then
  # demo is intentionally mostly unconnected: ignore expected classes, fail on anything else
  python3 -m gen erc build/demo/demo.kicad_sch \
    --ignore pin_not_connected,power_pin_not_driven,lib_symbol_issues,footprint_link_issues
  python3 -m gen bom build/demo/demo.kicad_sch
  # board: errors must be zero; 'warning' items (library-table, single-pin labels) are listed, not failing
  python3 -m gen erc kicad/imx8nano.kicad_sch -o build/imx8nano.erc.json --ignore lib_symbol_issues,footprint_link_issues,isolated_pin_label
else
  echo "kicad-cli not found: ERC skipped (use 'nix develop')" >&2
fi
if command -v kicad-cli >/dev/null; then
  echo "== PCB (generate + DRC summary; violations/unconnected are expected until routed)"
  # the BGA footprint/symbol are generated, not checked in: gen pcb needs build/imx8nano.pretty
  python3 -m gen mod
  python3 -m gen sym
  python3 -m gen pcb
  # --refill-zones: the generator emits the plane zones (In1/In4 GND, In3 +3V3) unfilled, because a
  # fill is a derived artefact like a routed board. DRC fills them in memory, so the clearances and
  # the isolated-copper state of the planes are checked for real (docs/stackup.md "Plane roles").
  kicad-cli pcb drc --severity-all --refill-zones --format json -o build/imx8nano.drc.json kicad/imx8nano.kicad_pcb | tail -3
  # ... and a filled copy under build/ for inspection (never committed; the planes are generated)
  cp kicad/imx8nano.kicad_pcb build/imx8nano.filled.kicad_pcb
  cp kicad/imx8nano.kicad_pro build/imx8nano.filled.kicad_pro
  kicad-cli pcb drc --refill-zones --save-board -o /dev/null build/imx8nano.filled.kicad_pcb >/dev/null
fi
echo "OK"
