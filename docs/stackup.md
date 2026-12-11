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
| 6 | B.Cu | signal | 0.035 | 1 oz | |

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
| In3.Cu | power | island, priority 1 | `VDD_SOC` | 30.5 x 7 mm around the rail's pads |
| F.Cu | signal | pour, priority 1 | `P24V_FIELD` | 78.3 x 34.3 mm over the field block |

**Why In3 is the +3V3 plane and not In2.** U1 (the RT1062) is the only footprint on B.Cu, so its power balls break
out downwards: from B.Cu the first inner layer is In4 (GND, 0.0994 mm of 3313 away) and the second is In3, one
0.55 mm core further. In2 would be a second core beyond that, i.e. roughly twice the via stub on every one of the
processor's supply balls, on the layer pair that most needs a short one. Choosing In3 also fixes the problem that
prompted this change: In2 and In3 were both "signal/power" 0.1088 mm apart and 0.55 mm from the nearest plane, so
a track on one was broadside-coupled to a track on the other with no reference plane between them. With In3 a
plane, **In2 is the only inner signal layer** and it is referenced to the 3V3 plane 0.1088 mm above it -- which is
a usable reference because the rail carries 136 pads' worth of decoupling (28 caps inside the processor outline
alone, "Double-sided load" above).

**The one island in the 3V3 plane.** `VDD_SOC` is the ~1.15 V core rail of the RT1062's *internal* DC-DC: L1
(10 uH, `DCDC_LP` -> `VDD_SOC`) and 27.8 uF in C1..C7 have to get back to the `VDD_SOC_IN` balls F6-F9/G6/G9/H6/
H9/J9 (design/rt1062_core.py). That is 18 pads spanning 28.5 x 5 mm, so a 30.5 x 7 mm island (213 mm2 filled,
~2 % of the plane) puts solid copper under the inductor-to-ball path and still leaves the 3V3 plane continuous
around it -- 48 mm of plane to its left and 21 mm to its right. It fills at priority 1, so the plane keeps clear
of it. No other rail earns one: `NVCC_PLL`, `PHY_VDD1V2`, `VDD_HIGH_CAP`, `VDD_SNVS_CAP` and `VDD_USB_CAP` are
2--3 pad filtered taps that want a track and a bead, not plane area, and `VDDA_ADC_3P3` (ball N14) is **not** a
separate net on this variant -- it is tied straight to `VDD_3V3` with its own 220 nF + 1 uF, so the In3 plane
already is its supply.

**Why the 24 V field rail is a pour on F.Cu instead.** `P24V_FIELD`'s 31 pads span 76 x 32 mm, a quarter of the
board, so an In3 island would cost a quarter of the 3V3 plane *and* put the field rail 0.1088 mm from the In2
signal layer -- and this rail is where the twelve D9..D20 SS210 freewheel diodes dump their inductive-load energy
every time a digital output turns off (`DO{n}` anode, `P24V_FIELD` cathode, design/imx8nano.py), which is not
current to run broadside to signals. Every one of its pads is on F.Cu anyway: J7's 12 through-hole field-supply
contacts, those twelve diodes, C83..C85 (100 nF), the three TLV9302 op-amps U14..U16, and R57, the 0 ohm
`P24V` -> `P24V_FIELD` link that is also the F1 fuse position. F.Cu is 1 oz against the inner 0.5 oz, so the same
shape out there carries twice the current: the pour stays on F.Cu, bounded to the field block, and fills
1914 mm2 in 2 pieces. `P24V` (the 24 V input) and `BP_24V` (the backplane feed) have 7 pads each spread over
47 x 43 mm and 38 x 9 mm -- too spread for a pour to be anything but a stray antenna, so they stay routed tracks
in the `Power` netclass (0.3 mm track, 0.6/0.3 via).

**Fill settings** (`gen.board` constants, `tests/test_pcb.py::test_jlc_safe_zone_fill_settings_on_every_zone`):
0.25 mm outline inset from Edge.Cuts (JLC copper-to-edge is 0.2 mm), 0.2 mm zone clearance to foreign copper
(stricter than the 0.1/0.15 mm netclass clearances), 0.25 mm minimum fill thickness so no sliver goes below the
fab minimum, and pad connection **thermal reliefs for through-hole pads only** (0.3 mm gap, 0.5 mm spokes) --
SMD pads and vias land solid on the plane, which is what the BGA fan-out and the decoupling want. Island removal
is KiCad's default, "always", so an unconnected fragment is removed rather than left floating.

**The zones are emitted unfilled.** A fill is a derived artefact, like a routed board: KiCad computes it
(`kicad-cli pcb drc --refill-zones`, which is how `tools/check.sh` runs DRC, and which also writes a filled copy
to `build/imx8nano.filled.kicad_pcb` for inspection). Filled areas on the generated board: In1 GND 9309 mm2,
In4 GND 9309 mm2 and In3 +3V3 8878 mm2 of a 9900 mm2 sheet, the balance being pad and hole clearances. (Each
figure dropped ~55 mm2 when J6 adopted its DigiKey model footprint: 16 netless row-b holes plus slightly larger
drills — docs/backplane.md "Backplane interface".) Each GND plane fills as **one** piece, and the 3V3 plane as
one 8877 mm2 piece spanning the full 100 x 100 outline plus two sub-mm2 slivers trapped in a pad cluster near
(88, 65): the connector hole fields do not cut it in two.

**Isolated copper on In3 is the unrouted state, and the only warning left.** DRC reports four
`isolated_copper` warnings, all on In3: the three fill pieces of the `VDD_3V3` plane (the whole-board piece and
the two slivers) and the one `VDD_SOC` island. Neither net has a single through-hole pad anywhere on the board --
136 and 18 pads, all SMD -- so until something drops a via there is nothing on In3 for the fill to connect to,
and KiCad keeps an entirely unconnected zone rather than deleting it. `GND` has 80 THT pads (the M3 pad-and-via
holes, J6, J7) and `P24V_FIELD` 12, which is why those three zones are connected as generated. The first via into
the 3V3 plane clears all four warnings and takes the two slivers with it (island removal is "always");
`tests/test_pcb.py::test_the_zones_fill_the_planes` asserts that no *other* zone is ever isolated.

**Keeping signals off In3.** The KiCad layer type is `power`, which is what a fab reads, but neither KiCad's
router nor kopt treats it as a routing keep-out: **kopt has no layer allow/deny for routing** (`kopt.toml`
`[[rules.region]] layers` only scopes a region's rules, and `[tune] layers` only scopes the meander tuner). What
kopt does do is skip zone nets when selecting nets to route, so `GND`, `VDD_3V3` and `VDD_SOC` are left to their
planes, and `kopt legacy route --zone-fills obstacle` can make the filled polygons obstacles for foreign nets.
The guard that travels with the design is `tests/test_pcb.py::test_no_tracks_on_the_plane_layers`.

## Double-sided load (assembly impact -- read before ordering)

**Only one footprint is on B.Cu: U1, the RT1062 BGA-196 (10 x 10 mm, 0.65 mm pitch).** Everything else
is on F.Cu. `tests/test_pcb.py::test_bottom_side_is_the_processor_only` fails if anything else lands on
the back, and also fails if any top-side part leaks a B.Paste, B.Mask or B.Silkscreen item. The
i.MX 8M Nano variant also had U3 (the LPDDR4 BGA-200) down there; this variant has no DRAM, so the
processor is the whole bottom-side load. `kicad/kopt.toml` says the same thing to the router
(`[gate] bottom_allow = ['U1']`).

The point of the arrangement is decoupling: `gen.board.place_all` keeps independent occupancy grids for
the two sides, reserves the F.Cu area directly opposite the bottom BGA for two-terminal parts only, and
aims each decoupling cap at the centroid of that BGA's balls on its rail -- which is exactly what
HDG Table 2 asks for ("place at least one 4.7 uF capacitor and three 0.22 uF capacitors next to balls
F6, F7, F8"). The result is **28 caps on F.Cu inside the 11 x 11 mm processor outline**, directly
opposite the power balls, one via pair away, instead of ringing the package.

Two generator fixes on this branch made that number what it is:

* `gen.board.bbox` now accepts **`B.CrtYd`** as well as `F.CrtYd`. `flip_mod` renames the courtyard
  layer when it mirrors a footprint, so the bottom BGA's courtyard had been invisible to `bbox`, which
  fell back to the pad span -- 4.375 mm instead of 5.5 mm. The reserved escape channel around the
  package was therefore 1.1 mm narrower than intended on the i.MX 8M Nano board too.
* `gen.board.Grid.R` is **0.25 mm**, not 0.5 mm. `_cells` rounds a footprint's bbox outwards to whole
  cells, so at 0.5 mm a 1.82 x 0.92 mm 0402 courtyard booked 3.0 x 2.0 mm of board and only 15 caps
  fitted in the shadow; at 0.25 mm it books 2.5 x 1.5 mm and 28 fit. The cost is the placement run:
  `just pcb` takes about 14 s instead of about 2 s.
* `Grid.place` takes an `inside` rectangle, used to confine shadow-bound decoupling to the BGA
  outline before it is allowed to spill into the ring. Without it the spiral from a ball centroid near
  the package edge threw half the caps outside the shadow.

Three conditions gate that area. A part must be two-terminal and 0402..0805 size (`DECAP_MAX_PADS` /
`DECAP_MAX_AREA`), it must be a **C or R refdes** (a 3.2 x 1.5 mm crystal passes the size test but has
no business under the processor), *and* it must be decoupling for that BGA, i.e. the placer aimed it at
the centroid of that BGA's balls on a shared net -- being small is not enough, or a status LED drifts in
and takes a via site. Beyond the shadow, `BGA_CHANNEL` (2 mm) reserves an escape-routing ring that no
multi-pin part may enter; at 100 x 100 the placer would otherwise pack a SOIC-8 flush against the
package outline. `tests/test_pcb.py::test_bga_shadow_reserve_is_honoured_by_every_front_part` and
`::test_bgas_keep_an_escape_routing_channel` enforce both in mm.

**Assembly consequence: this is no longer a single-side SMT job.** JLCPCB's standard SMT service assembles
one side; a fine-pitch BGA on the opposite side means either
* paying for **double-sided assembly** (top SMT + bottom SMT, two reflow passes), or
* having JLC populate F.Cu and **hand/rework-station placing the one BGA** afterwards.

Either way:
* The bottom reflow must come first or the BGA must be glued/under-filled, since a 10 x 10 mm BGA will
  not stay put through a second inverted reflow on paste alone. (It is a smaller and lighter part than
  the i.MX 8M Nano's 14 x 14 mm FCBGA-486, so this is less marginal than it was -- but still a risk.)
* There is no bottom silkscreen except U1 (the check above enforces it), so bottom assembly has no
  reference designators to work from -- use the CPL/placement file.
* Keep the BGA shadow free of top-side **tall** parts; the generator only reserves the area for
  two-terminal 0402..0805-class parts, but nothing stops a later manual edit.
* Via-in-pad is **not** used; the BGA escape and the decoupling vias share the shadow area, so route the
  decoupling vias before the escape fan-out. At 0.65 mm pitch there is room for a 0.3/0.15 mm via
  between balls, which there was not at the Nano's 0.5 mm pitch -- the single biggest layout
  simplification of this fork.

## Design rules (board setup, `.kicad_pro`)
JLCPCB 6-layer capability, conservative: min track/space 0.1 mm (JLC min 0.09), via 0.3/0.15 mm minimum
(default class 0.3/0.15; Power 0.6/0.3), annular ring 0.075 mm, copper-to-edge 0.2 mm, hole-to-hole 0.25 mm,
hole clearance 0.2 mm. Net classes: **Default** (0.1/0.1), **Power** (`VDD_*`, `NVCC_*`, `P24V*`,
`BP_24V`, `DCDC_LP`; 0.3 mm track, 0.6/0.3 via), **Eth** (`ETH_T*`, `ETH_R*`; 0.16 mm, pair gap
0.27 mm, 100 ohm), **USB** (`USB_DP`, `USB_DN`; 0.18 mm, pair gap 0.19 mm, 90 ohm). The DDR class is
gone with the DRAM. Net names in the PCB drop the sheet-root `/` that KiCad adds to local labels.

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
(there are 136 3V3 pads' worth) rather than a stitching via. At 0.65 mm pitch and 0.30 mm pads the BGA
escape is comfortable on 0.1 mm tracks with a via between balls.

## Known gaps
No footprint on this board is a placeholder any more: `gen.board.STUB_SIZE` is **empty**, because the
HR911130A magjack was the only part that needed one and the part is off the card. microSD shield
pin 11 has no pad; the
KSZ8081RNBCA uses `QFN-32-1EP_5x5mm_P0.5mm_EP3.1x3.1mm` with the exposed-pad size **assumed**; the
RT1062's own footprint is generated with a **0.30 mm NSMD land that is a convention, not a datasheet
number** (docs/pin-data.md gap 1); USB-C pads are mapped from schematic pin numbers to A1/B12 names in
`board.PIN_ALIAS`. The PMIC and LPDDR4 footprint aliases are gone with those parts.

Placement is no longer "a first-fit starting arrangement only": `place_all` runs a pull-ordered
first-fit and then four refinement sweeps, and `tools/place_metric.py` scores the result (see
*Placement optimisation*). It is still a **generated** placement, not a reviewed one — nothing in
this repo knows about thermal spreading, EMC zoning or the mechanical clearances of a populated
rack, and the one measurement that got worse with the optimisation is the escape balance on U1's
right-hand side (0.89 of its track capacity).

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
a 100 x 100 mm board**, and with the DIN header, the microSD, USB-C, the console JST and the four M3
keep-outs, **46.4 % of the board is spoken for before a single passive is placed** (it was 51.8 %
while the Ethernet magjack and the debug header were fitted; dropping both returned 393 mm²)
(docs/field-io.md "What fits in 100 x 100" has the measured table, and
`tests/test_pcb.py::test_the_published_area_budget_is_the_measured_one` holds it to the board).

As built: **477 footprints, 476 of them on F.Cu, 80.6 % of the outline consumed** (453 / 452 / 79.2 %
before the JLC-basic rework added 24 small parts, docs/economy-bom.md). The one part on
B.Cu is the processor, at 1.3 %.

The board used to be full in the literal sense: the ceiling measured about 84 %, and every
field-channel allocation reaching the 12th port raised `RuntimeError: board full`. That is no longer
true. At 79.2 % the limit has moved from the board to the connector -- `12 / 24 / 16 / 6`, 58
channels on all twelve ports, places at 82.0 %, and the allocations that still fail now fail the
twelve-port contact count rather than the area (docs/field-io.md "Where the ceiling is, measured").
The built allocation is unchanged; the headroom is recorded, not spent.

Three changes in `gen.board` were needed to seat everything at all, and all three are improvements
in their own right:

* **`Grid.R` 0.5 -> 0.25 mm.** Cell quantisation rounds every courtyard up to whole cells. On a
  board that is a third 0402s (1.86 x 0.94 mm) that was costing ~15 % of the area outright.
* **`Grid.MARGIN` 0.25 -> 0.15 mm.** A KiCad courtyard already carries its assembly clearance, so
  this is pure extra gap; 0.15 mm is still a visible one.
* **`bbox()` now reads `B.CrtYd` as well as `F.CrtYd`.** A footprint that has been through
  `flip_mod()` carries `B.CrtYd`, so the bottom BGA's bbox had been collapsing to its pad field
  (±4.375 mm instead of ±5.5 mm) — which silently shrank the escape-routing reserve around it.
  Fixing it made `test_bgas_keep_an_escape_routing_channel` meaningful again.

The finer grid cost run time, so `Grid.free()` gained an early exit and `Grid.place()` a
centre-cell reject: `gen pcb` is ~18 s, against ~2 min for the naive 0.25 mm version.

## The buck cluster

The one exception to "placement is wire length" is the TPS5430 (U6): a switching converter is a
pair of fast current loops -- PH -> L2 -> C_OUT -> GND -> catch diode -> PH, and VIN -> input caps
-> GND -- and HPWL prices the feedback divider and the switch node alike. `gen.board.CLUSTERS`
therefore places the loop parts around the IC by connectivity, before the first-fit crowd exists to
take the space.

The rule is **pad to pad**. The first cluster rule measured each part's CENTRE to the nearest U6
pad of a shared net, and fell back to U6's centre when the IC had no pin on the net -- which it
never does for VDD_3V3, so the 220 uF output cap was never measured against the loop it closes: it
passed at 4.9 mm "from U6" while sitting 21.95 mm (pad to pad) from the inductor pad that feeds it
and 12.96 from the catch diode's ground. Every loop pair below is now measured pad centre to pad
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
| C54 3V3 -> L2 output pad              |    5.0 |  7.96 |   9.0 |
| C54 GND -> D8 anode / U6 GND          |    5.0 |  6.54 |   7.0 |
| FB divider centre -> U6 FB            |    5.0 | <=3.9 |   5.0 |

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
needs cells the catch diode or the flank cap owns, so L2's floor is ~5.6 and its limit 6; with
L2's output in the north-east corner the 8.9 mm output can reaches 7.96/6.54, so 9/7.

Mechanically, a rule with `pads` constraints seats its part by pad geometry: each 90-degree
rotation is aimed at the centre that would land every constrained pad on its anchor, the spiral
is confined to where every constraint can still hold, and a candidate centre is accepted only if
every pad really is within its limit (`Grid.place(fits=...)`); the rotation with the shortest
total pad-to-pad distance wins, the task targets are always attempted before the relaxed limits,
and a part with no seat at the relaxed limits fails the build. Members still skip the `refine`
pull pass: the seat IS the constraint, and refine was measured dragging the 100n input cap from
4.7 mm off VIN to 6.9, toward the P24V pour's other pads. The cost of the tight loops is 2 % of
wire length (HPWL 9 735 -> 9 949 mm, congestion peak 7.754 -> 7.735) and none of the connector
guard work: `tools/path_metric.py` is unchanged for every field group, and the 24 V entry
improved (series_max 10.75 -> 6.64, the Schottky now seated between J6's tail field and VIN).
`tests/test_pcb.py::test_the_buck_cluster_is_tight` pins every pair in mm,
`test_one_input_10u_holds_the_tight_seat` the flank seat, and
`test_the_buck_loop_windows_hold_only_the_cluster` the reservations.

## Placement optimisation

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
* **escape** — U1 is a 196-ball 0.65 mm MAPBGA alone on B.Cu with a 2 mm channel kept clear around
  its F.Cu shadow. Every signal net has to leave through one of the four sides of that ring, and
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
   USDHC1. Parts aimed into a BGA shadow still go first, in refdes order, because the shadow is
   11 × 11 mm and the HDG Table 2 decoupling is most of what fits.
3. **Then four refinement sweeps.** `refine()` re-places each movable part at the weighted centroid
   of the pads it connects to, keeping a move only when it shortens that part's own weighted pull —
   monotonic by construction, and every move goes through `Grid.place`, so it cannot break a
   courtyard, an edge, the escape-channel reservation or a shadow confinement. Four, because the
   fifth and sixth sweeps buy 13 mm of 10 414 and make the congestion peak worse.
4. **A BGA shadow is earned structurally.** Being a small two-pin part is not enough: the net shared
   with the BGA must be a zone net, or a net that nothing but bypass elements touches (`is_bypass`).
   A 4-20 mA input's 4u7 is a two-pad cap to ground on a net that reaches an ADC ball — structurally
   identical to the 220n on `VDD_HIGH_CAP` — and used to compete for the space the processor's own
   decoupling exists to occupy.

What did **not** move: U1 is still alone on B.Cu, its decoupling is still on F.Cu directly opposite
the matching power balls, J7 and J6 keep their card-edge datums, the four M3 keep-outs are where
they were, and the area budget is unchanged (placement does not change a courtyard's size).

The one number that got worse is the escape balance: the right-hand side of U1's ring now carries 49
of the 129 escaping nets against 40 before, 0.89 of its capacity. That is the 4-20 mA group being
pulled toward the ADC columns, which are all on U1's right — it is the cost of the shorter analog
nets, and it is the first thing to look at if a later change makes the escape worse rather than
better.

## Routing

The generated board is unrouted and stays that way: `just pcb` is the source and
`kicad/imx8nano.routed.kicad_pcb` is a derived artefact, committed only so a reviewer can open the
result without a two-hour run. **`tools/route.sh` is how it was made** — fixed seeds, fixed wall
clocks, one kopt pass after another, no manual step and no KiCad GUI. Re-running it on the same
generated board with the same kopt (0.2.0) reproduces the committed file.

### What the board asks of a router, and what it can give

| | |
|---|---|
| signal nets to route | 283 (of 360; the rest are the four zone nets) |
| pads | 1 492 |
| **routing layers** | **3** — F.Cu, In2.Cu, B.Cu |
| plane layers (no tracks allowed) | 3 — In1/In4 GND, In3 +3V3 |
| vias | **through only** (JLCPCB 6-layer), 0.3 mm / 0.15 mm drill minimum |
| the hard part | U1: a 196-ball 0.65 mm MAPBGA, alone on B.Cu, 129 signal nets to get out |

Three routing layers for a full-grid 14 × 14 BGA is the binding constraint, and it is worth stating
plainly: the usual rule of thumb is about one signal layer per two ball rows beyond the outermost
two, which for seven rows a side wants four. This board has three, because the owner's stackup
spends In1, In3 and In4 on planes. Everything below is what that costs.

Geometrically the escape does fit. The diagonal gap between four 0.65 mm-pitch balls has its centre
0.46 mm from each ball; a 0.3 mm via leaves 0.16 mm to a 0.30 mm ball land against a 0.1 mm
clearance rule, and a 0.1 mm track runs between two adjacent lands in the 0.35 mm gap with 0.125 mm
either side. There are 169 such via sites under the package. What runs out is not room for one
dog-bone — it is room for all of them at once.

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

Ordering matters because the first net to ask for a via site gets it. Routing `VDD_3V3` and
`VDD_SOC` on the empty board, before anything else, closes six more of their pads than letting them
take what is left (16 open against 22) for 91 segments and 121 vias. `GND` goes second — it has two
planes and fifty-odd balls, and it wins anyway, but only because it asks early. Then the buses that
cannot be taken the long way round (FlexSPI, RMII, the USB pair, USDHC1, the crystals, DCDC_LP),
then the whole board, then two rounds that write back only the zone nets to pick up whatever the
later signal copper opened up.
