# PCB stackup (6-layer, JLCPCB JLC06161H-3313, 1.6 mm nominal)

Generated into `kicad/imx8nano.kicad_pcb` by `tools/gen/board.py` (`just pcb`). Layer values follow JLCPCB's
published impedance stackup (https://jlcpcb.com/impedance, JLC06161H-3313); re-check against JLC's current download
before ordering. Board: **100 x 100 mm** -- JLCPCB's lowest 6-layer price tier (<= 100 x 100). All four edges
carry connectors to make that fit; see docs/backplane.md "Board outline" for the per-edge budget. Four M3 holes
(3.2 mm, 6 mm GND pad with vias) 4 mm from each corner.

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

## Double-sided load (assembly impact -- read before ordering)

**Only two footprints are on B.Cu: U1 (the i.MX 8M Nano BGA-486) and U3 (the LPDDR4 BGA-200).** Everything
else is on F.Cu. `tests/test_pcb.py::test_bottom_side_is_soc_and_lpddr4_only` fails if anything else lands
on the back, and also fails if any top-side part leaks a B.Paste, B.Mask or B.Silkscreen item.

The point of the arrangement is decoupling: `gen.board.place_all` keeps independent occupancy grids for the
two sides, reserves the F.Cu area directly opposite each bottom BGA for two-terminal parts only, and aims
each decoupling cap at the centroid of that BGA's balls on its rail. The result is 33 caps on F.Cu inside
the SoC outline and 17 caps plus one two-pin resistor inside the LPDDR4 outline -- directly opposite the
power balls, one via pair away, instead of ringing the package.

Two conditions gate that area. A part must be two-terminal and 0402..0805 size (`DECAP_MAX_PADS` /
`DECAP_MAX_AREA`), *and* it must be decoupling for that BGA, i.e. the placer aimed it at the centroid of
that BGA's balls on a shared net -- being small is not enough, or a status LED drifts in and takes a via
site. Beyond the shadow, `BGA_CHANNEL` (2 mm) reserves an escape-routing ring that no multi-pin part may
enter; at 100 x 100 the placer would otherwise pack a SOIC-8 flush against the package outline.
`tests/test_pcb.py::test_bga_shadow_reserve_is_honoured_by_every_front_part` and
`::test_bgas_keep_an_escape_routing_channel` enforce both in mm.

**Assembly consequence: this is no longer a single-side SMT job.** JLCPCB's standard SMT service assembles
one side; two fine-pitch BGAs on the opposite side mean either
* paying for **double-sided assembly** (top SMT + bottom SMT, two reflow passes), or
* having JLC populate F.Cu and **hand/rework-station placing the two BGAs** afterwards.

Either way:
* The bottom reflow must come first or the two BGAs must be glued/under-filled, since a 14 x 14 mm BGA will
  not stay put through a second inverted reflow on paste alone.
* There is no bottom silkscreen except U1/U3 (the check above enforces it), so bottom assembly has no
  reference designators to work from -- use the CPL/placement file.
* Keep both BGA shadows free of top-side **tall** parts; the generator only reserves the area for
  two-terminal 0402..0805-class parts, but nothing stops a later manual edit.
* Via-in-pad is **not** used; the BGA escape and the decoupling vias share the shadow area, so route the
  decoupling vias before the escape fan-out.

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
microSD shield pin 11 has no pad; PMIC and LPDDR4 use the
nearest stock footprints (`QFN-56 EP5.6x5.6` for the HVQFN-56 EP5.2, `BGA-200_10x14.5mm_Layout12x22_P0.8x0.65mm`);
USB-C pads are mapped from schematic pin numbers to A1/B12 names in `board.PIN_ALIAS`. Placement is a first-fit
starting arrangement only, except for the refdes in `board.REF_ANCHOR` (the edge connectors, the andon
stack and the two DNP pad clusters), which are placed from their anchor before the first-fit crowd, and
the two in `board.EDGE_FLUSH`, whose mating faces are computed onto the board edge rather than searched.

The HR911130A placeholder is **gone**: J1 was removed on the industrial-io branch, so `board.STUB_SIZE`
is empty and every footprint on the board now comes from the stock KiCad library or from
`tools/gen/footprint.py`. `board.stub_footprint()` remains as the fallback for the next missing part.

Added on the industrial-io branch: the DIN 41612 header uses KiCad's Harting-based
`DIN41612_C2_2x16_Male_Horizontal_THT`, now **verified** equivalent to the Amphenol 86094327313755ELF
against FCI drawing C-8609-2003 rev G, pad for pad, by
`tests/test_pcb.py::test_stock_din41612_footprint_matches_the_amphenol_drawing` (docs/backplane.md
"Placement datum"). It is also the one part on the board whose courtyard crosses Edge.Cuts: a DIN
41612 right-angle male hangs 7.44 mm of housing off the card edge by design, so it is placed on its
card-edge datum and listed in `board.EDGE_OVERHANG`. Rotation support is new: edge connectors carry
`(at x y rot)` plus the absolute orientation on every pad, as KiCad writes it.

The 12-port field block is **generated, not aliased**: `tools/gen/footprint.emit_rj45_2x6()` builds
`imx8nano:RJ45_Glgnet_45048-99M111_2x6_Shielded_THT` from the vendor drawing and `python3 -m gen mod`
writes it beside the BGA in `build/imx8nano.pretty/`. It is 124 plated holes + 2 NPTH pegs; the
dimensions and the JLC hole/pad minima are pinned by `tests/test_gen.py` (docs/field-io.md).

## Placement density

The 12-port block changed what the placer has to do. Its courtyard is 89.66 x 32.75 mm = **29 % of a
100 x 100 mm board**, and with the DIN header, the magjack, the microSD, USB-C, the two JSTs and the
four M3 keep-outs, **51 % of the board is spoken for before a single passive is placed**. The F.Cu
placement grid finishes **84.8 % occupied**; raw courtyard fill is 69.2 %, against 44 % before.

Three changes in `gen.board` were needed to seat everything at all, and all three are improvements
in their own right:

* **`Grid.R` 0.5 -> 0.25 mm.** Cell quantisation rounds every courtyard up to whole cells. On a
  board that is a third 0402s (1.86 x 0.94 mm) that was costing ~15 % of the area outright.
* **`Grid.MARGIN` 0.25 -> 0.15 mm.** A KiCad courtyard already carries its assembly clearance, so
  this is pure extra gap; 0.15 mm is still a visible one.
* **`bbox()` now reads `B.CrtYd` as well as `F.CrtYd`.** A footprint that has been through
  `flip_mod()` carries `B.CrtYd`, so the two bottom BGAs' bbox had been collapsing to their pad
  field — which silently shrank the escape-routing reserve around them by ~1.5 mm per side. Fixing
  it made `test_bgas_keep_an_escape_routing_channel` meaningful again.

The finer grid cost run time, so `Grid.free()` gained an early exit and `Grid.place()` a
centre-cell reject: `gen pcb` is ~18 s, against ~2 min for the naive 0.25 mm version.
