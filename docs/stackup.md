# PCB stackup (6-layer, JLCPCB JLC06161H-3313, 1.6 mm nominal)

Generated into `kicad/imx8nano.kicad_pcb` by `tools/gen/board.py` (`just pcb`). Layer values follow JLCPCB's
published impedance stackup (https://jlcpcb.com/impedance, JLC06161H-3313); re-check against JLC's current download
before ordering. Board: 100 x 100 mm square, four M3 holes (3.2 mm, 6 mm GND pad with vias) 4 mm from each edge.

| # | Layer | Type | Thickness (mm) | Copper | er |
|---|-------|------|----------------|--------|----|
| 1 | F.Cu | signal | 0.035 | 1 oz | |
| | prepreg 3313 | dielectric | 0.0994 | | 4.1 |
| 2 | In1.Cu | plane (GND) | 0.0175 | 0.5 oz | |
| | core | dielectric | 0.55 | | 4.6 |
| 3 | In2.Cu | signal/power | 0.0175 | 0.5 oz | |
| | prepreg 2116 | dielectric | 0.1088 | | 4.16 |
| 4 | In3.Cu | signal/power | 0.0175 | 0.5 oz | |
| | core | dielectric | 0.55 | | 4.6 |
| 5 | In4.Cu | plane (GND) | 0.0175 | 0.5 oz | |
| | prepreg 3313 | dielectric | 0.0994 | | 4.1 |
| 6 | B.Cu | signal | 0.035 | 1 oz | |

Sum of copper + dielectric = 1.548 mm (JLC finished thickness ~1.55 mm; `general thickness` is the nominal 1.6).
JLC lists inner copper as ~15.2 um after processing; 17.5 um (0.5 oz) is used as specified. Plane roles are a plan
(no zones yet). Finish ENIG, mask 0.01 mm.

## Design rules (board setup, `.kicad_pro`)
JLCPCB 6-layer capability, conservative: min track/space 0.1 mm (JLC min 0.09), via 0.3/0.15 mm minimum
(default class 0.3/0.15; Power 0.6/0.3), annular ring 0.075 mm, copper-to-edge 0.2 mm, hole-to-hole 0.25 mm,
hole clearance 0.2 mm. Net classes: Default (0.1/0.1), Power (`VDD_*`, `NVCC_*`, `VBUS_5V`; 0.3 mm), DDR (`DDR_*`;
0.15 mm, pair gap 0.1 mm). Net names in the PCB drop the sheet-root `/` that KiCad adds to local labels.

## Impedance (approximate)
Outer-layer microstrip over 3313 (h = 0.0994 mm, er 4.1, t = 35 um), Hammerstad single-ended plus
Z_diff = 2 Z0 (1 - 0.48 exp(-0.96 s/h)); `board.diff_z()`:

| w / s (mm) | Z0 | Zdiff |
|------------|----|-------|
| 0.15 / 0.10 | 53 | 87 (chosen for DDR pairs, 85 ohm target; solder mask lowers this a few ohm) |
| 0.12 / 0.10 | 59 | 97 |
| 0.17 / 0.10 | 50 | ~92 |

Use 0.15/0.10 mm for DDR CK/DQS pairs on F.Cu/B.Cu referenced to In1/In4. Inner signal layers (In2/In3) sit 0.55 mm
from one plane and 0.109 mm from the other, so they are asymmetric striplines: do not use inner layers for
controlled impedance without JLC's field solver. Confirm all values with JLC's impedance calculator (they will adjust
trace width). Fine-pitch BGA escape (0.5 mm pitch, 0.25 mm pads) forces narrower tracks near the SoC.

## Known gaps
HR911130A has no stock footprint (placeholder THT outline); microSD shield pin 11 has no pad; PMIC and LPDDR4 use the
nearest stock footprints (`QFN-56 EP5.6x5.6` for the HVQFN-56 EP5.2, `BGA-200_10x14.5mm_Layout12x22_P0.8x0.65mm`);
USB-C pads are mapped from schematic pin numbers to A1/B12 names in `board.PIN_ALIAS`. Placement is a first-fit
starting arrangement only.
