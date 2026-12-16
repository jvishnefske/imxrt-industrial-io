# PCB stackup (6-layer, JLCPCB JLC06161H-3313, 1.6 mm nominal)

Generated into `kicad/imx8nano.kicad_pcb` by `tools/gen/board.py` (`just pcb`). Layer values follow JLCPCB's
published impedance stackup (https://jlcpcb.com/impedance, JLC06161H-3313); re-check against JLC's current download
before ordering. Board: **100 x 100 mm** -- JLCPCB's lowest 6-layer price tier (<= 100 x 100). All four edges
carry connectors to make that fit; see docs/backplane.md "Board outline" for the per-edge budget. Four M3 holes
(3.2 mm, 6 mm GND pad with vias): the rear pair 4 mm in from the rear corners, the front pair **inboard at y 67.5**,
immediately behind the 12-port field block, which hangs 6.1 mm off the front edge (as far as the >= 3.0 mm
hole-edge rule allows, docs/field-io.md "Placement") and owns the first 26.65 mm of board behind it
(`board.hole_centres()` -> (4, 4), (96, 4), (4, 67.5), (96, 67.5);
`tests/test_pcb.py::test_four_grounded_corner_holes`).

| # | Layer | Type | Thickness (mm) | Copper | er |
|---|-------|------|----------------|--------|----|
| 1 | F.Cu | signal | 0.035 | 1 oz | |
| | prepreg 3313 | dielectric | 0.0994 | | 4.1 |
| 2 | In1.Cu | power: **GND** plane | 0.0175 | 0.5 oz | |
| | core | dielectric | 0.55 | | 4.6 |
| 3 | In2.Cu | signal (the only inner signal layer) | 0.0175 | 0.5 oz | |
| | prepreg 2116 | dielectric | 0.1088 | | 4.16 |
| 4 | In3.Cu | power: **+3V3** plane (`VDD_3V3`) | 0.0175 | 0.5 oz | |
| | core | dielectric | 0.55 | | 4.6 |
| 5 | In4.Cu | power: **GND** plane | 0.0175 | 0.5 oz | |
| | prepreg 3313 | dielectric | 0.0994 | | 4.1 |
| 6 | B.Cu | signal (copper only -- no part is assembled on this side) | 0.035 | 1 oz | |

Sum of copper + dielectric = 1.548 mm (JLC finished thickness ~1.55 mm; `general thickness` is the nominal 1.6).
JLC lists inner copper as ~15.2 um after processing; 17.5 um (0.5 oz) is used as specified. Finish ENIG, mask
0.01 mm. The three plane layers carry the KiCad layer type `power` and a generated zone each -- see "Plane roles
and zones" below.

## Plane roles and zones

The plane roles used to be a plan in this file; they are copper now. `gen.board.PLANE_NET` assigns the layer and
`gen.board.zone_blocks()` emits the zones, so `just pcb` produces them and `tests/test_pcb.py` holds them:

| layer | KiCad type | zone | net | outline |
|-------|-----------|------|-----|---------|
| In1.Cu | power | plane | `GND` | whole board, 0.25 mm inside Edge.Cuts |
| In2.Cu | signal | *(none -- the only inner signal layer)* | | |
| In3.Cu | power | plane | `VDD_3V3` | whole board, 0.25 mm inside Edge.Cuts |
| In3.Cu | power | island, priority 1 | `VDD_SOC` | one L-shaped outline: U1's SOC band of via sites + the box round L1 and C1..C7 (`gen.board.soc_island_rects`) |
| F.Cu | signal | pour, priority 1 | `P24V_FIELD` | 79.9 x 69.9 mm bounding box: the field block, its twelve flyback diodes, R61 beside the buck and the four op-amp rail resistors R154..R157 |

**Why In3 is the +3V3 plane and not In2.** The reason this used to give -- U1 on B.Cu, so its supply balls broke
out downwards and In3 was one core nearer than In2 -- went with the bottom-side BGA (U1 is on F.Cu now, "Single-
sided load" below). The reason that still holds is the one that prompted the change: In2 and In3 were both
"signal/power" 0.1088 mm apart and 0.55 mm from the nearest plane, so a track on one was broadside-coupled to a
track on the other with no reference plane between them. With In3 a plane, **In2 is the only inner signal layer**
and it is referenced to the 3V3 plane 0.1088 mm from it -- a usable reference because the rail carries 153 pads'
worth of decoupling. From F.Cu, a decoupling or fan-out via reaches In3 through In1 and In2; it is a through via
either way (JLC standard vias, "Vias" below), so the plane's position does not change the drilled length, only
where along the barrel the plane connects. Moving 3V3 to In2 now would buy nothing measured and would cost the
only inner signal layer.

**The one island in the 3V3 plane.** `VDD_SOC` is the ~1.15 V core rail of the RT1062's *internal* DC-DC: L1
(10 uH, `DCDC_LP` -> `VDD_SOC`) and 27.8 uF in C1..C7 have to get back to the `VDD_SOC_IN` balls in the ring round
the package centre (design/rt1062_core.py). With U1 on F.Cu those balls reach In3 through their dog-bone vias
inside the land field, among the 3V3 vias, so the island is **one L-shaped zone** (`gen.board.soc_island_rects`):
the band of via sites rows 5..7 (`gen.fanout.SOC_ROWS`) from the field's left edge to column 7, plus the box round
the left-side caps and L1 ("Decoupling around the BGA" below). No `VDD_3V3` via may stand in that band
(`gen.fanout.site_allowed`), and row 6, columns 0..4, is a `VDD_SOC`-only spine, so the fill stays one piece:
**79.1 mm2 filled** (it was a 30.5 x 7 mm, 213 mm2 rectangle opposite the bottom-side BGA). The narrowest point is
the 0.70 mm neck between the foreign vias either side of the spine (2 x 0.65 - 2 x (0.20 + 0.10), the BGA-field
plane clearance). For a 1 A core
rail over a few mm of 0.5 oz copper that is roughly a 9 mOhm-class path -- an estimate from sheet resistance, not
a measurement. It fills at priority 1, so the plane keeps clear of it, and
`tests/test_pcb.py::test_the_in3_island_is_the_core_rail_and_leaves_the_3v3_plane_whole` holds it. No other rail
earns one: `NVCC_PLL`, `PHY_VDD1V2`, `VDD_HIGH_CAP`, `VDD_SNVS_CAP` and `VDD_USB_CAP` are
2--3 pad filtered taps that want a track and a bead, not plane area, and `VDDA_ADC_3P3` (ball N14) is **not** a
separate net on this variant -- it is tied straight to `VDD_3V3` with its own 220 nF + 1 uF, so the In3 plane
already is its supply.

**Why the 24 V rails are pours on F.Cu instead.** `P24V_FIELD`'s 29 pads span 76 x 66 mm (pad centres), about
half the board, so an In3 island would cost most of the 3V3 plane *and* put the field rail 0.1088 mm from the
In2 signal layer -- and this rail is where the twelve D9..D20 SS210 freewheel diodes dump their inductive-load
energy every time a digital output turns off (`DO{n}` anode, `P24V_FIELD` cathode, design/imx8nano.py), which
is not current to run broadside to signals. Every one of its pads is on F.Cu anyway: J7's 12 through-hole
field-supply contacts, those twelve diodes, R61, the 0 ohm `P24V` -> `P24V_FIELD` link that is also the
F1 fuse position, and R154..R157, the four 4k7 resistors that feed the six 4-20 mA outputs' LM2904 supply
(a CJ431 shunt rail, docs/field-io.md "4-20 mA outputs"). (The three TLV9302 op-amps and their 100 nF
capacitors that hung on this rail in the earlier circuit are not in the BOM.) F.Cu is 1 oz against the inner 0.5 oz, so the same shape out there carries twice
the current. The pour's outline is the rectangle round the rail's pads, so it reaches from the field block back
to R61 beside the buck and out to R154..R157. Its filled area is 3 502 mm2 in 1 piece on the generated board (KiCad `--refill-zones`; it was 1914 mm2 in
2 pieces on the double-sided board, a different pad set).

`BP_24V` (the backplane feed: J6's six 24 V contacts to D6, 7 pads over 38 x 11 mm) and `P24V` (D6 to the
TPS5430's VIN, the TVS, the input capacitors and R61, 7 pads over 16 x 14 mm) are F.Cu pours too, for a
measured reason recorded in `gen.board.ISLANDS`: on the first routed board the router took `BP_24V` across
In2 as a 0.31 mm track with a 0.55 mm narrowest cross-section, good for 0.47 A at a 10 C rise, against a
worst-case card draw that was then 4.24 A and is 4.26 A now (the six 4-20 mA outputs are back, with their
op-amp rail; docs/backplane.md "Current budget at 24 V"). IPC-2221 wants about 2.2 mm of 1 oz outer copper for
that (2.21 mm, the figure the test uses, is the 4.24 A one), and
`tests/test_pcb.py::test_every_24v_rail_is_an_outer_pour_wide_enough_for_its_current` still holds each pour to
that width. The three F.Cu pours overlap (D6 has a pad on two of them), so they carry distinct priorities,
smallest area highest.

**Fill settings** (`gen.board` constants, `tests/test_pcb.py::test_jlc_safe_zone_fill_settings_on_every_zone`):
0.25 mm outline inset from Edge.Cuts (JLC copper-to-edge is 0.2 mm), 0.2 mm zone clearance to foreign copper
everywhere except inside U1's courtyard, where it is 0.10 (below), 0.25 mm minimum fill thickness so no sliver goes
below the fab minimum, and pad connection **thermal reliefs for through-hole pads only** (0.3 mm gap, 0.5 mm
spokes) -- SMD pads and vias land solid on the plane, which is what the BGA fan-out and the decoupling want. Island
removal is KiCad's default, "always", so an unconnected fragment is removed rather than left floating.

The 0.2 / 0.10 split lives in **`kicad/imx8nano.kicad_dru`**, generated by `gen.board.dru_text` and written by
`design/imx8nano.py` next to the `.kicad_pro`. The zones' own clearance setting is `BGA_FIELD_CLEARANCE` (0.10),
because KiCad's zone setting is a floor that custom rules cannot lower; rule 1 puts the 0.2 mm plane clearance back
for every zone-to-item pair outside U1's courtyard, and rule 2 gives 0.10 mm to any item pair that both touch U1's
courtyard (JLC's BGA row, "Vias" below). At 0.2 inside the field a plane cannot pass between two diagonal vias
(0.919 - 0.40 - 2 x 0.2 = 0.119 mm, under the 0.25 mm minimum width), and every plane via there was cut off; at
0.10 it passes with 0.319 mm. `tests/test_pcb.py::test_the_dru_is_generated_and_scopes_both_clearances_to_the_bga`
holds the file to the generator. **KiCad 10 lesson:** a bare number in a `.kicad_dru` (`(min 0.1)`) silently never
fires; the unit is required (`0.1mm`). Measured: a global `(min 1.0)` flagged nothing, `(min 1mm)` flagged 499
items. `tools/route.sh` copies the file beside every pass and beside the routed output, or KiCad's gate would call
every fan-out via a Power-class clearance error and refill the planes at 0.10 everywhere.

**The zones are emitted unfilled.** A fill is a derived artefact, like a routed board: KiCad computes it
(`kicad-cli pcb drc --refill-zones`, which is how `tools/check.sh` runs DRC, and which also writes a filled copy
to `build/imx8nano.filled.kicad_pcb` for inspection). Filled areas on the generated board: In1 GND 9201 mm2,
In4 GND 9201 mm2 and In3 +3V3 8865 mm2 of a 9900 mm2 sheet, each **one** piece, the balance being pad, hole and
fan-out-via clearances; the `VDD_SOC` island 79.1 mm2. (Each plane figure dropped ~55 mm2 when J6 adopted its
DigiKey model footprint: 16 netless row-b holes plus slightly larger drills -- docs/backplane.md "Backplane
interface".) The connector hole fields do not cut any plane in two. DRC on the generated board: **0 errors**, 476 warnings (silk overlap and silk over copper, 73 dangling vias and 5 silk-to-edge); ERC 0.

**No isolated copper.** Before the fan-out was generated, DRC reported four `isolated_copper` warnings on In3:
neither `VDD_3V3` nor `VDD_SOC` has a through-hole pad anywhere (153 and 18 pads, all SMD), so until something
dropped a via there was nothing on In3 for the fill to connect to. The generated fan-out now drops vias into every
plane: 35 plane vias (19 GND, 10 `VDD_3V3`, 6 `VDD_SOC`), i.e. 54 via-to-plane landings counting both GND planes,
and every one of them lands on the **main** piece of its plane -- inside the land field the fill only passes between
diagonal vias, so a via walled in by foreign vias would land on a stranded scrap.
`tests/test_pcb.py::test_the_zones_fill_the_planes` asserts the fill areas, no `isolated_copper` at all and the
main-piece landing of every plane via.

**Keeping signals off In3.** The KiCad layer type is `power`, which is what a fab reads, but neither KiCad's
router nor kopt treats it as a routing keep-out: **kopt has no layer allow/deny for routing** (`kopt.toml`
`[[rules.region]] layers` only scopes a region's rules, and `[tune] layers` only scopes the meander tuner). What
kopt does do is skip zone nets when selecting nets to route, so `GND`, `VDD_3V3` and `VDD_SOC` are left to their
planes, and `kopt legacy route --zone-fills obstacle` can make the filled polygons obstacles for foreign nets.
The guard that travels with the design is `tests/test_pcb.py::test_no_tracks_on_the_plane_layers`.

## Single-sided load (assembly impact -- read before ordering)

**All 513 footprints are on F.Cu, U1 included; nothing is on B.Cu.** U1, the RT1062 MAPBGA-196 (10 x 10 mm,
0.65 mm pitch), moved from B.Cu to F.Cu in commit 4608e31, so the card is a single-sided load and can go through
JLCPCB **Economic PCBA** (one placement side; docs/economy-bom.md "Does the board qualify").
`tests/test_pcb.py::test_no_footprint_and_no_item_on_the_bottom_side` fails if any footprint or any footprint item
lands on a bottom layer; the only bottom-layer things it allows are the through-hole pads' `*.Mask` openings and
U6's bare B.Cu PowerPAD thermal copper. `::test_the_bga_is_on_top_unmirrored_with_its_fanout_lands` checks U1
itself. `kicad/kopt.toml` says the same thing to the router (`[gate] bottom_allow = []`,
`::test_kopt_allows_nothing_on_the_bottom_side`), `tests/test_routed.py::test_nothing_is_on_the_bottom` checks the
routed board, and `tools/fab.py` refuses to write a CPL row for a JLC-assembled part that is not on the top side.
`flip_mod`, `is_bottom` and the second (B.Cu) occupancy grid are gone from `gen.board`.

Assembly consequence:
* **One SMT side, one reflow.** No second inverted reflow, so no question of the BGA falling off on paste alone and
  no glue or underfill decision.
* **No hand-placed BGA.** U1 is placed and reflowed by JLC with everything else.
* **Top silkscreen only**; there is no bottom assembly to need reference designators for.
* **No via-in-pad, no filled or capped vias.** The fan-out is dog-bones on plain through vias ("Vias", "BGA
  fan-out").

What it cost is the decoupling loop: on the double-sided board 28 caps stood on F.Cu inside the processor's
shadow, one via pair from the balls they serve; single-sided, they stand in a band round the package and the loop
is longer ("Decoupling around the BGA").

## Vias

Every via on the board is a **plain through via, 0.40 mm pad / 0.20 mm drill, annular ring 0.10 mm** (Power
netclass 0.6 / 0.3). No blind, buried or micro vias, no via-in-pad, no filled or capped vias. JLCPCB's capability
page, https://jlcpcb.com/capabilities/pcb-capabilities (read 2026-12-13):

* multilayer capability minimum: "0.15 mm hole size / 0.25 mm via diameter";
* "Via diameter should be 0.1mm(0.15mm preferred) larger than Via hole size";
* "Preferred Min. Via hole size: 0.2mm";
* "0.1mm or 0.15mm hole size with any size via diameter, and 0.2mm or 0.25mm hole size with via diameter less
  than 0.45mm, will cost more. Please select corresponding via size option when placing order.";
* "BGA pad to trace clearance >= 0.1 mm (min. 0.09 mm for multilayer boards)";
* "Via hole to Track 0.2mm";
* "Min. track/spacing 0.1 mm".

**Surcharge, accepted.** Until 2026-12-13 the via was 0.45 / 0.20, the smallest at the base price. The owner then
chose **0.40 / 0.20** ("make bga pads a bit larger and shrink vias to .4mm with .2mm minimum hole size"), knowing
that by the page's own words a 0.20 mm hole with a via diameter under 0.45 mm "will cost more" and needs the
small-via option selected on the order. **The amount is not known here**: the order page and a quote were not read
(they need an account session), so no price is quoted. The drill stays at the 0.20 mm the page calls the preferred
minimum, the ring (0.10) is the page's "0.1mm larger" rule exactly, and nothing goes down to the 0.1 / 0.15 mm
holes the page also prices up.

The Power class keeps **0.6 / 0.3**. It carries the 24 V rails (4.26 A worst case, docs/backplane.md "Current
budget at 24 V") where the router stitches pours and rail tracks; a 0.3 mm barrel carries roughly 1.5 x the current
of a 0.2 mm one at the same plating, so the larger via means fewer vias per amp. Plane-pad and fan-out vias of the
`VDD_*` rails are the standard 0.40 / 0.20 -- each carries one pad's share, well under that.

The board rules follow (`gen.board.RULES`, `VIA_DIA` / `VIA_DRILL` from `gen.fanout`): min via 0.40, min drill
0.20, min annular 0.10. `tools/via_policy.py` fails on any non-through via, any via under 0.40 / 0.20 (ring under
0.10) and any via centre inside a pad; it runs on the generated board
(`tests/test_fanout.py::test_the_generated_board_obeys_the_via_policy`) and on the routed one
(`tests/test_routed.py::test_every_via_obeys_the_jlc_standard_via_policy`). `tools/fab.py`'s manifest repeats the
via size, the surcharge and the no-via-in-pad rule for the order page.

## BGA fan-out

`tools/gen/fanout.py` plans a **dog-bone fan-out** for U1 and `gen.board` emits it as copper on the generated
board: 89 vias (81 interior sites + 8 outside the ball field) and their 0.10 mm F.Cu stubs. The geometry (mm), `gen.fanout.geometry_margins()`:

| | |
|---|---|
| land | **0.31** NSMD (`gen.footprint.PAD_DIA`; 0.30 on the double-sided board, 0.25 with the 0.45 via) |
| via | 0.40 / 0.20, ring 0.10 |
| via site | centre of four balls, 0.65 / sqrt(2) = 0.4596 from each ball centre; 13 x 13 = 169 sites, never in a pad |
| via copper to land | 0.4596 - 0.200 - 0.155 = **0.1046** (JLC BGA row: >= 0.1, min 0.09) |
| via hole to land | 0.4596 - 0.100 - 0.155 = **0.2046** (JLC hole-to-track 0.2) |
| vias on orthogonally adjacent sites | 0.65 - 0.40 = 0.25 gap: no track |
| vias on diagonal sites | 0.919 - 0.40 = 0.519 gap: one 0.10 track |
| vias two sites apart | three tracks |

**The land: 0.31 mm.** With the 0.40 via the land could grow. Via-to-land at the site, by land size: 0.30 ->
0.110, 0.31 -> 0.1046, 0.32 -> 0.0996, 0.33 -> 0.0946 (a rounded table, as in the request, shows 0.32 at 0.100;
exactly it is 0.0996, under the 0.10 rule KiCad checks). **0.31 is the largest on a 0.01 mm step that keeps
JLC's preferred 0.10**, and the BGA clearance rule in `kicad/imx8nano.kicad_dru` stays 0.10 mm. Datasheet: the ball
and land are in IMXRT1060CEC's package drawing (Figure 53), which `pdftotext` cannot read, and no NXP recommended
land for the 10 x 10 mm 0.65 mm MAPBGA-196 was found (the forum figures NXP staff give -- 0.305 mm, 0.34 mm -- are
for the 0.8 mm-pitch LFBGA196); NXP's PBGA guidance (AN5126) puts the land at about half the pitch, 0.325 mm here.
0.31 is 103 % of the conventional 0.30 mm ball and 95 % of that half-pitch figure. NSMD: the mask opening equals
the land (JLC: "Pad size:soldermask opening can be 1:1"). Still a convention: docs/pin-data.md gap 1 stays open.

**Escape check.** Signal balls in the outer two rings (`gen.fanout.TOP_RINGS = 2`, 39 in ring 1 and 30 in ring 2)
escape strictly on F.Cu with no interior via in the ball field, and all 8 ring-1 plane balls (4 corners plus
`L1`, `N1`, `N14`, `P12`) step outward on short F.Cu stubs to vias just outside the ball field so they do not
block outer F.Cu escape lanes (ring-2 plane balls keep interior sites where pushing them all inward into
`1..11` would crowd `L3`/`J4` to 133/134). A max-flow model over F.Cu, In2.Cu and B.Cu on a PITCH/3 (0.2167 mm)
lattice, all three layers at once, proves **all 134 signal balls escape**: 79 on F.Cu, 44 by via to In2, 11 by
via to B.Cu (before the outer-two-ring rule: 61 / 55 / 18 with 108 vias — 104 interior + 4 corner). 17 balls are
unconnected. Every GND, `VDD_3V3` and `VDD_SOC` ball has a via into its plane; 81 of the 169 interior sites are
used (19 fewer vias overall, 23 fewer inside the ball field). The lattice only under-counts real copper, so a
plan that escapes there has margin.

**The plan is cached.** The site assignment is a seeded local search (about 30 s), so it lives in
`data/u1_fanout.csv` (`python -m gen fanout`, `just fanout`); seed 1 reached 134/134.
`gen.fanout.load` refuses a cache whose nets no longer match the schematic. `tests/test_fanout.py` checks the
geometry against the JLC numbers, the escape model, the cached plan (134/134), that the board copper is exactly the
plan, and the via policy.

**Clearance inside the field.** The Power / Eth / USB netclasses ask 0.15 mm, which a site via (0.1046 to the land)
cannot give, so `kicad/imx8nano.kicad_dru` scopes a 0.10 mm clearance to item pairs that both touch U1's courtyard
and keeps the planes' 0.2 mm everywhere else ("Fill settings" above). Plane connectivity: every one of the 54
via-to-plane landings is on the main piece of its plane, and the `VDD_SOC` vias stay inside the In3 island because
`gen.fanout.site_allowed` keeps 3V3 out of its band and SOC out of everything else.

## Decoupling around the BGA

With U1 on F.Cu there is no shadow to put caps in, so `gen.board` books two zones round the 11 x 11 mm courtyard and leaves the rest of the board to the ordinary
placer:

* **`FANOUT_APRON`, 0.5 mm**, clear of every part. The courtyard is already 1.15 mm beyond the outer lands, so the
  F.Cu escape of rings 0/1 and the corner vias have 1.65 mm of free copper.
  `tests/test_pcb.py::test_the_bga_fanout_apron_is_clear_of_every_part`.
* **`BGA_CHANNEL`, 2.5 mm** beyond the apron, reserved for U1's two-terminal decoupling. 2.5 and not 2.0 because a
  radially standing 0402 books 1.86 + 2 x 0.125 mm plus grid rounding. A part may stand there only if it is a two-
  terminal C or R of 0402..0805 size (`DECAP_MAX_PADS` / `DECAP_MAX_AREA`) aimed at a rail of U1 (a zone net, or a
  net only bypass parts touch, `is_bypass`). `::test_the_bga_decoupling_stands_in_its_band`,
  `::test_multi_pin_parts_keep_out_of_the_decoupling_band`.

`decap_band_target` aims each rail's k-th cap at the rail's k-th outermost ball, projected radially onto the band.
A cap stands radially, rail pad towards the package, when its length fits the band depth, otherwise tangentially.
The `VDD_SOC` caps C1..C7 (5 x 220n, 4u7, 22u 0805) all go on the **left** side (`soc_band_target`, alternating
above and below the island's spine), because that is where the In3 `VDD_SOC` island leaves the land field, and L1
(the on-chip DCDC's inductor, `DCDC_LP` -> `VDD_SOC`) is seated left of the band level with its `DCDC_LP` balls
M1/M2.

Result, measured off the generated board (U1 at `gen.board.BGA_ROT` = 0): **28 caps in the band** -- the same
count as stood in the processor's shadow on the double-sided board -- 21 `VDD_3V3` (C8..C28) + 7 `VDD_SOC`
(C1..C7); by side left 8, top 6, bottom 7, right 7, plus one two-pad resistor (R10, top); the nearest cap
courtyard is 0.77 mm from U1's courtyard.

**What the band holds, and in what order.** The eight LDO-output caps (`VDD_HIGH_CAP`, `VDD_SNVS_CAP`,
`VDD_USB_CAP`, `NVCC_PLL`; C29..C36) are the first into it (`gen.board` `band_rank`: they are the rails that are
nothing but their capacitors, with no plane behind them), then the plane decouplers in source order. In source
order alone the LDO caps came last and spilled out of the band, 11.5-19.5 mm from their balls; ranked first they
stand 2.6-7.3 mm from them, and it is some of the 21 HDG 3V3 decouplers that spill instead (2.7-14.2 mm,
median 6.1; docs/hdg-verification.md, HDG Table 2). L1 is seated straight after the BGA, left of the band.
These are measured, not designed.

**The loop is longer, and that is the honest cost of single-sided.** It is cap -> via -> plane -> the ball's
dog-bone via, with the cap 1.65..4.15 mm from the land field. On the double-sided board the same caps were one via
pair away, directly opposite the balls. HDG Table 2 asks for caps "next to balls F6, F7, F8"; beside the package
is as close as a single-sided load gets, and the extra loop inductance has not been measured or simulated.

**Every plane pad has its own via, chosen by the generator.** `gen.board.plane_pad_vias` (the seat search is
`gen.padvia`) gives each SMD pad on `GND`, `VDD_3V3` or `VDD_SOC` -- the band caps, every other decoupling cap, the
pull-downs, the ICs' ground pins -- a 0.40 / 0.20 mm through via beside it, joined by a 0.25 mm F.Cu stub from the
pad centre, preferring the side away from the part. The via copper keeps 0.1 mm from every pad (a mask web, own net
included), its stub and via clear foreign copper by the clearance KiCad applies, a `VDD_SOC` via lands well inside
the In3 island and a `VDD_3V3` via keeps off it. 483 plane vias on the generated board (316 GND, 153 VDD_3V3,
14 VDD_SOC, U1's fan-out included), every one on the main piece of its plane
(`tests/test_pcb.py::test_the_zones_fill_the_planes`, `tests/test_fanout.py::test_every_plane_pad_has_its_own_via_beside_it`).
One pad cannot have one: U2's exposed pad (GND), fenced in by its 32 pins at 0.5 mm pitch; it is left to the router.

Why this is in the generator and not left to the router: on the first single-sided route kopt's plane fan-out put
**462 vias into pads** (344 of them on GND / 3V3 / SOC pads of passives) -- kopt treats a via in a pad as a normal
join and has no switch to stop it -- and moving them out afterwards failed for 140 because the routed copper had
taken the room. `tools/via_out_of_pad.py` (step 5b of `tools/route.sh`) still runs on every routed board: whatever
via the router put in a pad is moved out with a stub, or removed and reported as an unrouted connection, never kept.

`gen pcb` takes about 20 s (`Grid.place` now stops its spiral at an `inside` box; it was about 100 s before that
fix). The generated board fits the outline as placed: no expanded-area placement or kopt compression was needed.

## Design rules (board setup, `.kicad_pro` + `.kicad_dru`)
JLCPCB 6-layer capability, conservative: min track/space 0.1 mm (JLC min 0.09), via **0.40 / 0.20 mm minimum,
annular ring 0.10 mm** (the owner's choice, in JLC's surcharged small-via option, "Vias" above), copper-to-edge 0.2 mm, hole-to-hole
0.25 mm, hole clearance 0.2 mm. Net classes: **Default** (0.1/0.1, via 0.40/0.20), **Power** (`VDD_*`, `NVCC_*`,
`P24V*`, `BP_24V`, `DCDC_LP`; 0.3 mm track, 0.15 mm clearance, 0.6/0.3 via), **Eth** (`ETH_T*`, `ETH_R*`; 0.16 mm,
pair gap 0.27 mm, 100 ohm, 0.15 mm clearance, via 0.40/0.20), **USB** (`USB_DP_SOC`, `USB_DN_SOC`; 0.18 mm, pair gap
0.19 mm, 90 ohm, 0.15 mm clearance, via 0.40/0.20). Custom rules in the generated `kicad/imx8nano.kicad_dru`:
0.10 mm between items both touching U1's courtyard, 0.2 mm plane clearance everywhere else ("Fill settings"). The
DDR class is gone with the DRAM. Net names in the PCB drop the sheet-root `/` that KiCad adds to local labels.

## Impedance (approximate)
Outer-layer microstrip over 3313 (h = 0.0994 mm, er 4.1, t = 35 um), Hammerstad single-ended plus
Z_diff = 2 Z0 (1 - 0.48 exp(-0.96 s/h)); `board.diff_z()`:

| w / s (mm) | Z0 | Zdiff | used for |
|------------|----|-------|----------|
| 0.16 / 0.27 | 55 | **99.9** | Ethernet MDI pairs (`ETH_TXP/N`, `ETH_RXP/N`), 100 ohm target |
| 0.18 / 0.19 | 52 | **90.0** | USB 2.0 (`USB_DP`, `USB_DN`), 90 ohm target |
| 0.15 / 0.10 | 53 | 87 | *(the i.MX 8M Nano board's DDR pair geometry, for reference)* |

`tests/test_pcb.py::test_differential_pair_geometry_hits_its_target` checks both netclass widths land
within 5 % of their target, so the numbers in `.kicad_pro` cannot drift from what they are for. There
are only two differential pairs on this board now: the PHY's two MDI pairs and USB. The MDI pairs no
longer reach a magjack — J1 is gone and they end on DNP pads TP1…TP4 — so the `Eth` netclass's 100 Ω
geometry governs the PHY-to-pad stubs and **nothing beyond them has been designed**. The RMII bus is
single-ended at 50 MHz, so it wants length control (keep the eight `RMII_*` lines and `ENET_REF_CLK`
within a few hundred ps of each other) rather than impedance control.

**In2, the one inner signal layer, is an asymmetric stripline referenced to the +3V3 plane.** It sits
0.1088 mm (2116 prepreg, er 4.16) under the In3 3V3 plane and 0.55 mm (core, er 4.6) over the In1 GND
plane. Treating that as two microstrips in parallel (`Z0 ~ Za Zb / (Za + Zb)`, Za to the near plane and
Zb to the far one, both from `board.diff_z()`) gives a **rough 44 ohm for a 0.1 mm track**, falling to
~38 ohm at 0.15 mm and ~33 ohm at 0.2 mm. Those are estimates on the high side -- the microstrip
effective-er the formula uses still has air above the line, which an embedded one does not -- so read
them as "In2 is a low-40s layer, not a 50 ohm one". **Nothing on this board is routed to a controlled
impedance on In2, and nothing should be without JLC's field solver**: confirm every value with JLC's
impedance calculator (they will adjust trace width). Return paths on In2 run in the 3V3 plane, not in
GND, so a signal that must change layer between F.Cu and In2 needs a nearby 3V3-to-GND decoupling cap
(there are 153 3V3 pads' worth) rather than a stitching via. The BGA escape at 0.65 mm pitch with 0.31 mm lands
and 0.40 mm site vias is "BGA fan-out" above.

## Known gaps
No footprint on this board is a placeholder any more: `gen.board.STUB_SIZE` is **empty**, because the
HR911130A magjack was the only part that needed one and the part is off the card. microSD shield
pin 11 has no pad; the
KSZ8081RNBCA uses `QFN-32-1EP_5x5mm_P0.5mm_EP3.1x3.1mm` with the exposed-pad size **assumed**; the
RT1062's own footprint is generated with a **0.31 mm NSMD land** sized from a **0.30 mm ball that is a
convention, not a datasheet number** (docs/pin-data.md gap 1; "BGA fan-out" for why 0.25); USB-C pads are mapped from schematic pin numbers to A1/B12 names in
`board.PIN_ALIAS`. The PMIC and LPDDR4 footprint aliases are gone with those parts.

Placement is no longer "a first-fit starting arrangement only": `place_all` runs a pull-ordered
first-fit and then four refinement sweeps, and `tools/place_metric.py` scores the result (see
*Placement optimisation*). It is still a **generated** placement, not a reviewed one — nothing in
this repo knows about thermal spreading, EMC zoning or the mechanical clearances of a populated
rack, and the measurement to watch is the escape balance of U1's ring: its busiest side (the right,
58 nets) stands at 1.05 of its track capacity at the Default pitch (`tools/place_metric.py`; an estimate from
net bounding boxes, not the max-flow check, which passes 134/134).

The DIN 41612 header uses `imx8nano:DIN41612_C2_8609_Horizontal`, generated from the Amphenol
86094327313755ELF's own DigiKey EDA model (all three rows drilled, 1.0922 mm holes — see
docs/backplane.md "Backplane interface" for why the stock Harting-based footprint was replaced). It
is checked pad for pad against the vendored model by
`tests/test_gen.py::test_din41612_reproduces_the_digikey_model` and against FCI drawing C-8609-2003
rev G by `tests/test_pcb.py::test_din41612_footprint_matches_the_amphenol_drawing`
(docs/backplane.md "Placement datum"). The header is placed on its **card-edge datum**, so 7.44 mm of
its housing overhangs the rear board edge — `gen.board.EDGE_OVERHANG` lists it, together with the
12-port field block (6.1 mm off the front edge, sized by the >= 3.0 mm hole-edge rule:
10.8 − 3.25/2 − 3.0 = 6.175, floored to 6.1 — docs/field-io.md "Placement"), as the two documented
exceptions to "every courtyard stays inside the outline".
Rotation support is new: edge connectors carry `(at x y rot)` plus the absolute orientation on every
pad, as KiCad writes it.

The 12-port field block is **generated, not aliased**: `tools/gen/footprint.emit_rj45_2x6()` builds
`imx8nano:RJ45_Glgnet_45048-99M111_2x6_Shielded_THT` from the vendor drawing and `python3 -m gen mod`
writes it beside the BGA in `build/imx8nano.pretty/`. It is 124 plated holes + 2 NPTH pegs; the
dimensions and the JLC hole/pad minima are pinned by `tests/test_gen.py` (docs/field-io.md).

## Placement density

The 12-port block changed what the placer has to do. Its courtyard is 89.66 x 32.75 mm = **29.7 % of
a 100 x 100 mm board**, and with the DIN header, the microSD, USB-C and the four M3 keep-outs,
**45.9 % of the board is spoken for before a single passive is placed** (it was 51.8 % while the
Ethernet magjack and the debug header were fitted; dropping both returned 393 mm², and the console
header another 56) (docs/field-io.md "What fits in 100 x 100" has the measured table, and
`tests/test_pcb.py::test_the_published_area_budget_is_the_measured_one` holds it to the board).

As built: **513 footprints, all of them on F.Cu, 84.3 % of the outline consumed** (`tools/area_budget.py`:
8 433 mm2; connectors and mounting 4 586 mm2, 45.9 %; "everything else" 505 parts, 3 847 mm2, 38.5 %). The
generated placement still fits the outline without expanded-area placement or kopt compression, and the board
is 372 nets. History: with U1 on the bottom it was 476 on F.Cu at 80.6 %, plus the processor on B.Cu at 1.3 %;
477 / 81.9 % single-sided before the Qwiic connector, the single inductor and the six 4-20 mA outputs came
back; 453 / 452 / 79.2 % before the JLC-basic rework added 24 small parts (docs/economy-bom.md).

The board used to be full in the literal sense: the ceiling measured about 84 %, and every
field-channel allocation reaching the 12th port raised `RuntimeError: board full`. Dropping the
magjack and the debug header moved the limit from the board to the connector: on the double-sided
board `12 / 24 / 16 / 6` (DO / DI / AI / AO), 58 channels on all twelve ports, placed at 82.0 %
(figure from the double-sided board, not re-measured; that allocation had 24 digital inputs where this build
has 18, on one more port than the 11 populated here).

Three changes in `gen.board` were needed to seat everything at all, and all three are improvements
in their own right:

* **`Grid.R` 0.5 -> 0.25 mm.** Cell quantisation rounds every courtyard up to whole cells. On a
  board that is a third 0402s (1.86 x 0.94 mm) that was costing ~15 % of the area outright. The same
  arithmetic now sizes the decoupling band.
* **`Grid.MARGIN` 0.25 -> 0.15 mm.** A KiCad courtyard already carries its assembly clearance, so
  this is pure extra gap; 0.15 mm is still a visible one.
* *(history, double-sided board)* **`bbox()` read `B.CrtYd` as well as `F.CrtYd`.** A footprint
  that had been through `flip_mod()` carried `B.CrtYd`, so the bottom BGA's bbox had been collapsing
  to its pad field (±4.375 mm instead of ±5.5 mm), which silently shrank the escape-routing reserve
  around it. `flip_mod` is gone with the bottom side; nothing is mirrored any more.

The finer grid cost run time, so `Grid.free()` gained an early exit and `Grid.place()` a
centre-cell reject, and later an `inside` box that stops its spiral: `gen pcb` is ~20 s (it was
~100 s with the single-sided band before the `inside` stop, ~2 min for the naive 0.25 mm version).

## The buck cluster

The one exception to "placement is wire length" is the TPS5430 (U6): a switching converter is a
pair of fast current loops -- PH -> L2 -> C_OUT -> GND -> catch diode -> PH, and VIN -> input caps
-> GND -- and HPWL prices the feedback divider and the switch node alike. `gen.board.CLUSTERS`
therefore places the loop parts around the IC by connectivity, before the first-fit crowd exists to
take the space.

The rule is **pad to pad**. The first cluster rule measured each part's CENTRE to the nearest U6
pad of a shared net, and fell back to U6's centre when the IC had no pin on the net -- which it
never does for VDD_3V3, so the output cap (then one 220 uF polymer can) was never measured against
the loop it closes: it passed at 4.9 mm "from U6" while sitting 21.95 mm (pad to pad) from the
inductor pad that feeds it and 12.96 from the catch diode's ground. Every loop pair below is now
measured pad centre to pad
centre, at the pads the current actually enters and leaves, and a constraint may anchor on another
MEMBER's pad rather than the IC (the output cap on the inductor's output and on the catch diode's
anode). The limits are **design targets derived from the datasheet's qualitative guidance**
(TPS5430 sec. 7.4.1: minimise the VIN-bypass loop; GND pin to the thermal pad; catch diode, boot
cap and inductor on minimal PH copper; output capacitor ground on the same power-ground path as
the input bypass) -- they are not datasheet numbers, and where a target is geometrically
impossible around this courtyard the enforced limit is the measured relaxation:

| pair (pad -> pad)                     | target | built | limit |
|---------------------------------------|-------:|------:|------:|
| C53 boot BOOT -> U6 BOOT              |    3.0 |  1.89 |   3.0 |
| C53 boot PH -> U6 PH                  |    3.0 |  6.36 |   8.0 |
| D8 cathode -> U6 PH                   |    3.5 |  3.20 |   3.5 |
| D8 anode -> nearest U6 GND            |    3.5 |  3.20 |   3.5 |
| C50 10u VIN -> U6 VIN / GND -> GND    |    3.0 | 2.92 / 2.92 | 3.0 / 3.0 (one 10u must) |
| C51 10u VIN / GND                     |    3.0 | 5.14 / 2.76 | 5.5 / 3.0 |
| C52 100n VIN / GND                    |    3.0 | 4.93 / 3.34 | 5.0 / 5.0 |
| L2 PH pad -> U6 PH                    |    4.0 |  5.59 |   6.0 |
| C54..C61 (8 x 10u) 3V3 -> L2 output pad |  5.0 | 2.79..13.35 | 14.0 |
| C54..C61 GND -> D8 anode / U6 GND     |    5.0 | 5.88..11.81 | 12.0 |
| FB divider (R52..R60, 9 parts) centre -> U6 FB | 5.0 | <=5.05 | 5.5 |
| compensation caps (C63..C68, 6 parts) centre -> U6 FB | -- | <=5.83 | 6.0 |

The "built" column is read from the generated single-sided board. The output network is the one
re-derived for the 10 uH inductor (design/buck_comp.py, docs/economy-bom.md): **eight** 10 uF / 50 V
1206 output capacitors (six behind the old 15 uH), a feedback divider of **nine** resistors (R1 three
parts, R2 four, R3 two -- built from lines the BOM already has) and **six** compensation capacitors.
L2 is the same part as L1 now, the cjiang FNR6045S100MT (C168076, 10 uH; it replaced the DMBJ
PNLS6045-100M, C2849537), on the same `Inductor_SMD:L_Sunlord_SWPA6045S` footprint the 15 uH used
(the part's own recommended land is identical to it), so the inductor's seat and the arithmetic
around it below are unchanged.

The relaxations are measured impossibilities, not taste. On the 0.25 mm placement grid U6's
courtyard books x 24..32, y 23..29 (centre (28, 26), margin 0.25), and three collisions follow:
the one seat where the 0402 boot cap holds both pads <= 3 is a single grid cell astride the
package top (both pads measure 2.88 from (28, 22.25)), and it sits inside the only band where the
catch diode -- whose anode must reach the exposed pad's via field -- holds 3.5/3.5; the diode's
amp-scale loop wins the band and the boot cap keeps its noise-critical BOOT end at 3 with the PH
return relaxed to 8 (it carries only the bootstrap refresh charge). Second, the VIN/GND flank
affords exactly one seat with an input cap's both pads <= 3 (a vertical 1206 column at the VIN
and GND pins); by the input-loop priority a 10 uF holds it
(`test_one_input_10u_holds_the_tight_seat`), the second 10 uF keeps its ground on the same via
row at 2.8 and runs its VIN over the P24V pour (5.5), and the 100n takes the next gap along the
flank at 5/5. Third, every centre that would put the 6.6 mm inductor's pad within 4 of the PH pin
needs cells the catch diode or the flank cap owns, so L2's floor is ~5.6 and its limit 6.

The output bank has its own relaxation (`gen.board.COUT_VOUT_MM` / `COUT_GND_MM`). The one polymer
can it replaced held 9 / 7 mm; several 1206 bodies cannot all stand that close to one inductor pad.
The search was run at 9/7, 11/9 and 12/10 and each left a cap without a seat; at 14 / 12 all eight
seat. They are in parallel on a pour and return through the GND plane under them, so the caps at
the back add capacitance, not switching-loop area -- but the front of the bank must still be at the
inductor: `test_half_the_output_caps_stand_at_the_inductor` requires at least three within 5.5 mm
of L2's output pad, and four are (C54, C55, C57, C58).

The feedback limits moved with the part count, not with the single-sided load: the divider's
centre limit went 5.0 -> 5.5 mm because the ninth resistor measures 5.05 mm from the VSENSE pad,
and the compensation capacitors' 5.5 -> 6.0 mm because with fifteen 0402s round one pin the
outermost capacitor measures 5.83 mm, which is also the edge of the placer's own window
(`gen.board.FB_WINDOW_MM`). The divider is 1k4 / 810R now, so the node impedance is 60-510 R rather
than the 3k7 of the old 20k / 11k6 one, and the outermost part is correspondingly less exposed.

Mechanically, a rule with `pads` constraints seats its part by pad geometry: each 90-degree
rotation is aimed at the centre that would land every constrained pad on its anchor, the spiral
is confined to where every constraint can still hold, and a candidate centre is accepted only if
every pad really is within its limit (`Grid.place(fits=...)`); the rotation with the shortest
total pad-to-pad distance wins, the task targets are always attempted before the relaxed limits,
and a part with no seat at the relaxed limits fails the build. Members still skip the `refine`
pull pass: the seat IS the constraint, and refine was measured dragging the 100n input cap from
4.7 mm off VIN to 6.9, toward the P24V pour's other pads. When the cluster was introduced, on the
double-sided board, the tight loops cost 2 % of wire length (HPWL 9 735 -> 9 949 mm, congestion
peak 7.754 -> 7.735) and none of the connector guard work, and the 24 V entry improved (series_max
10.75 -> 6.64, the Schottky seated between J6's tail field and VIN); those figures are from the
double-sided board, not re-measured. On the single-sided board the worst protection distances
(`tools/path_metric.py`, contact to protection part) are DI 29.0, AI 33.9, DO 26.0, RS-422 11.5,
CAN 10.4, USB 3.8 and 24 V 13.7 mm, all inside the unchanged limits.
`tests/test_pcb.py::test_the_buck_cluster_is_tight` pins every pair in mm,
`test_one_input_10u_holds_the_tight_seat` the flank seat,
`test_half_the_output_caps_stand_at_the_inductor` the front of the output bank, and
`test_the_buck_loop_windows_hold_only_the_cluster` the reservations.

## Placement optimisation

*The measurements in this section were taken on the double-sided board (U1 on B.Cu, 453 parts) and
have not been repeated on the single-sided one; the method is unchanged.*

Seating 453 parts is one problem; seating them where the copper is short is another, and the
generated board used to do only the first. `gen.board.place_all` was a pure first-fit from one
anchor per functional block, which meant every part whose strongest net touched J7 was aimed at the
*centre of the field block*: all twelve output FET stages in one heap, all sixteen 4-20 mA input RCs
in another, and the ring of board next to the processor handed out in refdes order.

`tools/place_metric.py` is what made this measurable instead of arguable. Three numbers, on the
committed board, in the order they matter:

* **HPWL** — for every net, the half-perimeter of the bounding box of its pads, summed; the standard
  lower-bound proxy for the copper a net will cost. Reported per netclass, with the nets a zone
  serves (the three planes and the four `ISLANDS` pours) split out, because a pour's pad bounding
  box is not wire length.
* **congestion** — each net spreads its HPWL over its own bounding box on a 2 mm grid (the textbook
  probabilistic-demand estimate); `peak` is the busiest cell in mm of demand per mm².
* **escape** — U1 is a 196-ball 0.65 mm MAPBGA with a ring kept clear around it (then: alone on
  B.Cu with a 2 mm channel round its F.Cu shadow; now: on F.Cu with the 0.5 mm apron and the 2.5 mm
  decoupling band, "Decoupling around the BGA"). Every signal net has to leave through one of the four sides of that ring, and
  `escape_worst` is the most demanded side as a fraction of its track capacity at the Default pitch.

| | base (`7491f7c`) | + placer | + channel map |
|---|---|---|---|
| HPWL, mm | 16 017 | 10 414 | **9 974** |
| &nbsp;&nbsp;USB pair | 12 ⁽*⁾ | 89 | 89 |
| &nbsp;&nbsp;Eth (MDI) | 94 | 98 | 94 |
| congestion peak | 8.67 | 8.12 | **7.23** |
| U1 ring mean | 6.28 | 5.33 | **4.85** |
| escape worst side | 0.73 | 0.76 | 0.89 |
| `gen pcb` seconds | 18 | 43 | 43 |
| **kopt trial, unrouted** | **166** | **102** | **108** |
| &nbsp;&nbsp;segments / vias | 9 822 / 1 606 | 4 882 / 1 513 | 5 294 / 1 552 |

⁽*⁾ the base board's 12 mm is not a win: it had the USB ESD array against the connector and the
whole 90 Ω pair length hidden in `USB_DP_SOC`/`USB_DN_SOC`, which are Default class. The pair's two
halves together went 202 → 104 mm.

Every trial is `kopt route --preset best --time 10m --seed 1` on the same machine, and every one
reported **0 new DRC violations** against its own unrouted board.

### What the placer does now

1. **Aim at pads, not at anchors.** A part is targeted at the centroid of the pads its strongest net
   has on the big part, not at that part's one anchor point, so a twelve-channel stage starts out
   spread across the twelve port contacts it drives.
2. **Order by pull, not by refdes.** `pull_weight` is the clique weight 1/(nodes−1) times what this
   board cares about: ×8 for a crystal or the on-chip buck's inductor, ×4 for the RMII bus and the
   USB pair, ×3 for FlexSPI and for anything reaching an edge connector (which is what puts a
   protection or series element *at* the connector rather than halfway to the processor), ×2 for
   USDHC1. Parts aimed into the BGA's decoupling band still go first, in refdes order, because the
   band is small and the HDG Table 2 decoupling is most of what fits (on the double-sided board this
   was the 11 × 11 mm shadow).
3. **Then four refinement sweeps.** `refine()` re-places each movable part at the weighted centroid
   of the pads it connects to, keeping a move only when it shortens that part's own weighted pull —
   monotonic by construction, and every move goes through `Grid.place`, so it cannot break a
   courtyard, an edge, the decoupling-band reservation or a band confinement. Four, because the
   fifth and sixth sweeps buy 13 mm of 10 414 and make the congestion peak worse.
4. **A place in the BGA's band is earned structurally.** Being a small two-pin part is not enough: the net shared
   with the BGA must be a zone net, or a net that nothing but bypass elements touches (`is_bypass`).
   A 4-20 mA input's 4u7 is a two-pad cap to ground on a net that reaches an ADC ball — structurally
   identical to the 220n on `VDD_HIGH_CAP` — and used to compete for the space the processor's own
   decoupling exists to occupy.

What did **not** move in that work: U1 (then alone on B.Cu) and its decoupling on F.Cu directly
opposite the matching power balls, J7 and J6 keep their card-edge datums, the four M3 keep-outs are where
they were, and the area budget is unchanged (placement does not change a courtyard's size).

The one number that got worse in that optimisation was the escape balance: the right-hand side of
U1's ring carried 49 of the 129 escaping nets against 40 before, 0.89 of its capacity -- the
4-20 mA group being pulled toward the ADC columns. On the last double-sided board it had reached
1.09 (right, 60 nets). On the current single-sided board (U1 at `BGA_ROT` = 0, the field block
re-allocated to match, `tools/place_metric.py`) the worst side is the right at 1.05 (58 nets; left 0.46,
top 0.66, bottom 0.26), the worst figure so far -- an estimate from net bounding boxes, while the max-flow
escape of the generated fan-out passes 134/134. It is still the first thing
to look at if a later change makes the escape worse rather than better.

## Routing

The generated board carries U1's fan-out (108 vias and their F.Cu stubs) and is otherwise unrouted,
and stays that way: `just pcb` is the source and
`kicad/imx8nano.routed.kicad_pcb` is a derived artefact, committed only so a reviewer can open the
result without a two-hour run (there is none at the moment, see Status). **`tools/route.sh` is how it was made** — fixed seeds, fixed wall
clocks, one kopt pass after another, no manual step and no KiCad GUI. Re-running it on the same
generated board with the same kopt (0.2.0) reproduces the file it wrote.
`tests/test_routed.py::test_the_router_moves_only_what_it_may` holds a routed board to the generated
one: same footprints, none changed side, only `kopt.toml` `[place]` movable refs moved and by at most
`[gate] max_move`, the frozen refs not moved, none outside the outline.

**Status: the board is unrouted, and no routed board is committed on this branch.** `kicad/imx8nano.routed.*`
was deleted because the schematic changed under it (Qwiic connector, one inductor, the 4-20 mA outputs back:
513 footprints and 372 nets now, against 477 and 360 when the routes below were made). `nix develop -c just
kopt` (about 2 h, `tools/route.sh`) is the next job. The generated board has 0 DRC errors and 476 warnings
(silk, dangling vias) and 499 unconnected items before routing. The routes below were made with stock
kopt 0.2.0 (`../kopt/result/bin/kopt`) on that earlier single-sided board, output kept under `build/` and not
committed, and are **history of a board that no longer matches the netlist**.
Everything below the table of what the board asks -- the pass orderings and their counts under "The passes" --
was measured on the previous, double-sided board (U1 on B.Cu, router-assigned via sites, 0.3 / 0.15 mm vias) and
describes that board, not this one.

### The single-sided routes (2026-12-13; the 477-footprint, 360-net board, history)

Two runs of the same `tools/route.sh`, open connections by KiCad's count (the `--nets`-limited first passes
report the capped whole-board figure, 499):

| pass | 0.45 via, 0.25 land (e267818) | **0.40 via, 0.31 land (fd29ebc)** |
|---|---:|---:|
| plane (VDD_3V3 / VDD_SOC) | nothing to add | nothing to add |
| gnd / crit | +35 / +48 vias | +35 / +35 vias |
| p1 | 97 (581 vias) | **82** (897 vias) |
| p2 / p3 / p4 | 90 / 89 / 87 | 77 / 76 / 75 |
| z1 / z2 (zone nets) | 71 / 71 | 60 / **58** |
| vias found in pads (step 5b) | 112: 88 moved, 24 removed | 140: 109 moved (stub <= 2.17 mm), 31 removed |
| **hand-off, KiCad DRC `--refill-zones`** | **97 unconnected** | **90 unconnected** |

DRC new 0 after every pass of both runs. The hand-off of the 0.40 run: **90 unconnected items** on 86 nets,
**0 DRC errors**, 1 539 vias, all through, all 0.40 / 0.20 mm or larger, none in a pad (`tools/via_policy.py`:
0 violations), nothing on the bottom (`kopt check ... sides vias`: PASS / PASS, kopt's own unrouted count 89),
every plane via on the main piece of its plane (350 GND, 153 VDD_3V3, 14 VDD_SOC), `tests/test_routed.py` 7/7.
The smaller via helped the router (58 open before the in-pad step against 71) and cost some of it back in the
in-pad step: the router laid 316 more vias and put 28 more of them in pads, and 31 could not be moved out.

The open nets run all over the board, not only at U1: U1's buses and straps (SD_CLK/SD_D0..D3/SD_CD_B,
FLASH_SCLK, RMII_* and ENET_MDC, BT_CFG4/9/10, BOOT_MODE1, JTAG_MOD, TEST_MODE, SWCLK, DCDC_LP/DCDC_PSW, the cap pins
VDD_HIGH_CAP / VDD_SNVS_CAP / VDD_USB_CAP / NVCC_PLL), USB_DP_SOC, XTAL24_O / XTAL32_I, the PHY (PHY_INT_B,
PHY_RST_B, PHY_REXT), the field I/O (AI*_S, AO*, DI*, DO*_G), CAN and RS-422, the console, andon LEDs, one GND and
two P24V_FIELD (the F.Cu pour is cut into 15 pieces by crossing tracks). The length check fails accordingly
(flexspi, rmii, usb, sdio: open members).

**The board does not route to zero open connections.** It is a router-and-density result, not a fan-out one: the
escape plan proves all 134 signal balls can leave the package, and the open nets end everywhere on the board.

### What the board asks of a router, and what it can give

| | |
|---|---|
| signal nets to route | 283 (of 360; the rest are the four zone nets) -- double-sided board; the generated board has 372 nets, not re-counted |
| pads | 1 492 -- double-sided board |
| **routing layers** | **3** — F.Cu, In2.Cu, B.Cu |
| plane layers (no tracks allowed) | 3 — In1/In4 GND, In3 +3V3 |
| vias | **plain through vias only**, 0.40 mm / 0.20 mm drill (JLC small-via option, surcharge accepted), no via-in-pad ("Vias"); `kicad/kopt.toml` region `U1-fanout` holds the router to the same via and 0.10 mm clearance/width inside a 0.5 mm margin round U1 |
| the hard part | U1: a 196-ball 0.65 mm MAPBGA on F.Cu, 134 signal balls to get out -- its fan-out is generated, not routed ("BGA fan-out"), and `[place]` / `[spread]` in `kopt.toml` freeze U1, J2, J6, J7 and the holes |

Three routing layers for a full-grid 14 × 14 BGA is the binding constraint, and it is worth stating
plainly: the usual rule of thumb is about one signal layer per two ball rows beyond the outermost
two, which for seven rows a side wants four. This board has three, because the owner's stackup
spends In1, In3 and In4 on planes. Everything below is what that costs.

Geometrically the escape does fit, and on this board it is proved rather than argued: the site
between four 0.65 mm-pitch balls is 0.4596 mm from each; a 0.40 mm via there leaves 0.1046 mm to a
0.31 mm land against the 0.10 mm BGA clearance, a 0.1 mm track runs between two adjacent lands in
the 0.34 mm gap with 0.12 mm either side, and the max-flow check of `gen.fanout` shows all 134
signal balls escaping over F.Cu / In2 / B.Cu with 104 of the 169 sites used ("BGA fan-out"). *(On
the double-sided board the numbers were a 0.3 mm via, 0.30 mm lands, 0.16 mm and 0.125 mm, and the
169 sites were the router's to hand out -- which is where it ran out of room for all of them at
once.)*

### The passes, and why there is more than one

A single `kopt route` does not converge here. A pass keeps the copper it is given (the never-worse
guard) and spends its budget on what is still open, so feeding each result back in with a new seed
keeps finding connections the previous pass could not fit. Three orderings were measured on the
committed placement, 10-15 min per pass:

Open connections after each full pass, KiCad's own count:

| ordering | pass 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|
| plain iteration, seeds 1-4 | 109 | 99 | 98 | 98 | — |
| one bus-only stage first, then seeds 2-5 | 105 | 92 | 92 | 92 | 92 |
| **planes, GND, buses, then seeds 1-4** — what `tools/route.sh` does | see *Result* | | | | |

A stage that runs with `--nets` writes back only its own nets' copper, so it does not show up as a
drop in the whole-board count: the bus-only stage laid 495 segments and 26 vias, and the two plane
stages 218 segments and 445 vias, all of it before the first full pass.

Ordering mattered (double-sided board) because the first net to ask for a via site got it; on the
single-sided board the BGA's sites are assigned by the generated fan-out and the ordering only
decides the rest of the board (`tools/route.sh` comment). Routing `VDD_3V3` and
`VDD_SOC` on the empty board, before anything else, closes six more of their pads than letting them
take what is left (16 open against 22) for 91 segments and 121 vias. `GND` goes second — it has two
planes and fifty-odd balls, and it wins anyway, but only because it asks early. Then the buses that
cannot be taken the long way round (FlexSPI, RMII, the USB pair, USDHC1, the crystals, DCDC_LP),
then the whole board, then two rounds that write back only the zone nets to pick up whatever the
later signal copper opened up.
