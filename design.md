# design.md: imx8nano (MIMX8MN1DVTJZAA, minimal unique BOM)

Goal: KiCad project, minimum unique BOM lines. Reference BOM ~115 lines -> proposed 26 (bom/unique_parts.csv).
Tooling: `nix develop -c tools/check.sh` (branch `tooling`, 11a490e). Budget: bom/budget.txt (placeholder 40; tighten to 26).

## Decisions (docs/requirements.md, docs/bom-rationalization.md)
PCA9450B PMIC (5 V in, no PD); 1x LPDDR4 x32; RTL8201F RMII PHY + HR911130A; microSD boot + USB SDP; no flash/RS485/RS232.

## Tasks
| # | task | status |
|---|---|---|
| 1 | requirements + BOM rationalization | done, rail data is estimate [E], verify vs IMX8MNCEC/HDG |
| 2 | tooling: flake, generators, BOM check, ERC | done |
| 3 | ball map: 420 of 486 balls known (data/imx8mn_balls.csv) | open: find remaining 66 |
| 4 | alternate pin functions (imx8mn-pinfunc.h) | open |
| 5 | verify [E] items vs HDG (docs/hdg-verification.md) | HDG items done and applied on branch hdg-fixes; open: IMX8MNCEC/PCA9450 datasheet items, LCSC numbers of new parts (SoC, PCA9450, LPDDR4, RTL8201F, 510k) |
| 6 | schematic generation: design/imx8nano.py -> kicad/imx8nano.kicad_sch | done (stubs/TODO in docs/schematic-todo.md) |
| 7 | ERC clean + BOM <= 26 lines, tighten budget | done: 26 lines (hdg-fixes: -xtal -ferrite +510k +100k), 0 ERC errors; pinouts for PMIC/LPDDR4/PHY/RJ45/SD done, SD/USB-C pad numbers unverified |
| 8 | PCB: footprint placement, netlist import | partly done on branch `pcb`: `just pcb` -> kicad/imx8nano.kicad_pcb (6-layer JLC06161H-3313, 100x100, 162 footprints, 413 nets, 4 grounded M3 holes, starting placement, unrouted; DRC 266 silk/placeholder violations + 499 unconnected). Open: HR911130A + microSD shield footprints (placeholder/unverified), PMIC/LPDDR4 stock-footprint aliases, routing, GND/power planes, DDR length matching, netclass tuning, JLC DFM check (docs/stackup.md) |
| 9 | open items: PMIC inductor, 10u/1u voltage rating, 24 MHz crystal CL, USB-C Rd 5k1, RJ45/RBIAS | open |
