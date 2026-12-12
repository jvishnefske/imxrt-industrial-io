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
| In3.Cu | power | island, priority 1 | `VDD_SOC` | 15.5 x 14.1 mm around the rail's pads |
| F.Cu | signal | pour, priority 1 | `P24V_FIELD` | 79.9 x 66.8 mm around the rail's pads |
| F.Cu | signal | pour, priority 2 | `BP_24V` | 41.7 x 14.9 mm at the backplane header |
| F.Cu | signal | pour, priority 3 | `P24V` | 19.7 x 17.8 mm at the buck's input |

(Outlines read from the generated single-sided board: each island is the rectangle round its net's
pad copper plus the 1 mm `gen.board.ISLANDS` margin.)

**Why In3 is the +3V3 plane and not In2 -- and why it stayed there.** The choice was made when U1 (the RT1062)
stood on B.Cu: from the back its power balls reached In3 through one prepreg and one core, and In2 was a second
core further away. U1 is on F.Cu now ("Single-sided load" below) and **that argument no longer holds; it has
turned round**. From the top In2 is the nearer of the two, by the one 0.1088 mm prepreg between them: 0.65 mm of
barrel to In2 against 0.76 mm to In3. The roles are kept anyway, for three reasons (`gen.board.PLANE_NET`
carries the same text):

* every via is a through via, so the barrel is the same 1.6 mm either way and only the current-carrying part
  of it changes, by that 0.11 mm;
* the stack is symmetric about its centre, so swapping the two layers changes no impedance;
* the swap would move the one inner signal layer that `kicad/kopt.toml`, the netclass widths and the
  routed-board tests are written against.

What the top-side load does gain is unconditional: every decoupling capacitor now stands 0.0994 mm above the
In1 GND plane, on the same side as the balls it serves.

The second reason for the arrangement is unchanged. In2 and In3 were once both "signal/power", 0.1088 mm apart
and 0.55 mm from the nearest plane, so a track on one was broadside-coupled to a track on the other with no
reference plane between them. With In3 a plane, **In2 is the only inner signal layer** and it is referenced to
the 3V3 plane 0.1088 mm above it -- a usable reference because the rail carries 148 pads' worth of decoupling
and loads.

**The one island in the 3V3 plane.** `VDD_SOC` is the ~1.15 V core rail of the RT1062's *internal* DC-DC: L1
(10 uH, `DCDC_LP` -> `VDD_SOC`) and 27.8 uF in C1..C7 have to get back to the `VDD_SOC_IN` balls F6-F9/G6/G9/H6/
H9/J9 (design/rt1062_core.py). That is 18 pads whose centres span 12.5 x 11.5 mm, all on one side of the
package, because the converter is seated as a placement cluster ("Single-sided load" below). The island is the
rectangle round their copper plus a 1 mm margin, 15.5 x 14.1 mm (~2 % of the plane), which puts solid copper
under the inductor-to-ball path and leaves the 3V3 plane continuous around it -- about 50 mm of plane to its
left and 34 mm to its right. It fills at priority 1, so the plane keeps clear of it. The size is watched:
`tests/test_pcb.py::test_the_on_chip_dcdc_is_one_compact_cluster` holds the pad-centre box plus 1 mm a side
under 230 mm2 (it measures ~195; it was 152 on the double-sided board, and 342 on the first single-sided
attempt, which took the 3V3 plane under its 89 % fill floor). No other rail earns an island: `NVCC_PLL`,
`PHY_VDD1V2`, `VDD_HIGH_CAP`, `VDD_SNVS_CAP` and `VDD_USB_CAP` are 2--3 pad filtered taps that want a track and
a bead, not plane area, and `VDDA_ADC_3P3` (ball N14) is **not** a separate net on this variant -- it is tied
straight to `VDD_3V3` with its own 220 nF + 1 uF, so the In3 plane already is its supply.

**Why the 24 V rails are pours on F.Cu instead.** `P24V_FIELD`'s 25 pads span 76 x 64 mm (pad centres), about
half the board, so an In3 island would cost most of the 3V3 plane *and* put the field rail 0.1088 mm from the
In2 signal layer -- and this rail is where the twelve D9..D20 SS210 freewheel diodes dump their inductive-load
energy every time a digital output turns off (`DO{n}` anode, `P24V_FIELD` cathode, design/imx8nano.py), which
is not current to run broadside to signals. Every one of its pads is on F.Cu anyway: J7's 12 through-hole
field-supply contacts, those twelve diodes, and R61, the 0 ohm `P24V` -> `P24V_FIELD` link that is also the
F1 fuse position. (The three TLV9302 op-amps and their 100 nF capacitors that used to hang on this rail went
with the 4-20 mA outputs.) F.Cu is 1 oz against the inner 0.5 oz, so the same shape out there carries twice
the current. The pour's outline is the rectangle round the rail's pads, so it reaches from the field block back
to R61 beside the buck. Its filled area was 1914 mm2 in 2 pieces on the double-sided board -- figure from the
double-sided board, not re-measured.

`BP_24V` (the backplane feed: J6's six 24 V contacts to D6, 7 pads over 38 x 11 mm) and `P24V` (D6 to the
TPS5430's VIN, the TVS, the input capacitors and R61, 7 pads over 16 x 14 mm) are F.Cu pours too, for a
measured reason recorded in `gen.board.ISLANDS`: on the first routed board the router took `BP_24V` across
In2 as a 0.31 mm track with a 0.55 mm narrowest cross-section, good for 0.47 A at a 10 C rise, against a
worst-case card draw that was then 4.24 A and is 4.12 A now (the six 20 mA output loops are gone). IPC-2221
wants 2.21 mm of 1 oz outer copper for 4.24 A, and
`tests/test_pcb.py::test_every_24v_rail_is_an_outer_pour_wide_enough_for_its_current` still holds each pour to
that width. The three F.Cu pours overlap (D6 has a pad on two of them), so they carry distinct priorities,
smallest area highest.

**Fill settings** (`gen.board` constants, `tests/test_pcb.py::test_jlc_safe_zone_fill_settings_on_every_zone`):
0.25 mm outline inset from Edge.Cuts (JLC copper-to-edge is 0.2 mm), 0.2 mm zone clearance to foreign copper
(stricter than the 0.1/0.15 mm netclass clearances), 0.25 mm minimum fill thickness so no sliver goes below the
fab minimum, and pad connection **thermal reliefs for through-hole pads only** (0.3 mm gap, 0.5 mm spokes) --
SMD pads and vias land solid on the plane, which is what the BGA fan-out and the decoupling want. Island removal
is KiCad's default, "always", so an unconnected fragment is removed rather than left floating.

**The zones are emitted unfilled.** A fill is a derived artefact, like a routed board: KiCad computes it
(`kicad-cli pcb drc --refill-zones`, which is how `tools/check.sh` runs DRC, and which also writes a filled copy
to `build/imx8nano.filled.kicad_pcb` for inspection). `tests/test_pcb.py::test_the_zones_fill_the_planes`
holds the floors on the single-sided board: each GND plane above 90 % of the 9900 mm2 sheet and the 3V3 plane
above 89 %, the balance being pad and hole clearances. The absolute areas below are figures from the
double-sided board, not re-measured: In1 GND 9309 mm2, In4 GND 9309 mm2 and In3 +3V3 8878 mm2. (Each figure
dropped ~55 mm2 when J6 adopted its DigiKey model footprint: 16 netless row-b holes plus slightly larger
drills — docs/backplane.md "Backplane interface".) On that board each GND plane filled as **one** piece, and
the 3V3 plane as one 8877 mm2 piece spanning the full 100 x 100 outline plus two sub-mm2 slivers trapped in a
pad cluster near (88, 65): the connector hole fields did not cut it in two.

**Isolated copper on In3 is the unrouted state, and the only warning of its kind.** DRC reports
`isolated_copper` warnings on In3 only: the fill pieces of the `VDD_3V3` plane and the `VDD_SOC` island (four
warnings on the double-sided board -- the whole-board piece, two slivers and the island; the count was not
re-measured). Neither net has a single through-hole pad anywhere on the board -- 148 and 18 pads, all SMD --
so until something drops a via there is nothing on In3 for the fill to connect to, and KiCad keeps an entirely
unconnected zone rather than deleting it. `GND` has 80 THT pads (the M3 pad-and-via holes, J6, J7),
`P24V_FIELD` 12 and `BP_24V` 6, and the F.Cu pours land on their own SMD pads, which is why those zones are
connected as generated. The first via into the
3V3 plane clears its warnings and takes any slivers with it (island removal is "always");
`tests/test_pcb.py::test_the_zones_fill_the_planes` asserts that no zone off In3 is ever isolated.

**Keeping signals off In3.** The KiCad layer type is `power`, which is what a fab reads, but neither KiCad's
router nor kopt treats it as a routing keep-out: **kopt has no layer allow/deny for routing** (`kopt.toml`
`[[rules.region]] layers` only scopes a region's rules, and `[tune] layers` only scopes the meander tuner). What
kopt does do is skip zone nets when selecting nets to route, so `GND`, `VDD_3V3` and `VDD_SOC` are left to their
planes, and `kopt legacy route --zone-fills obstacle` can make the filled polygons obstacles for foreign nets.
The guard that travels with the design is `tests/test_pcb.py::test_no_tracks_on_the_plane_layers`.

## Single-sided load (assembly impact -- read before ordering)

**Every assembled part is on F.Cu, the RT1062 BGA included. B.Cu carries copper and no footprint.**
`gen.board.BOTTOM_FP` is empty, `tests/test_pcb.py::test_every_part_is_on_the_top_side` fails if any
footprint lands on the back or any surface-mount pad opens B.Paste / B.Mask, and `kicad/kopt.toml` says the
same thing to the router (`[gate] bottom_allow = []`). The flip machinery (`is_bottom`, `flip_mod`, the
second placement grid) is kept and unit-tested, with nothing assigned to it.

**Why.** JLCPCB's Economic PCBA places one side only. Until this rework U1 was the one part on B.Cu -- the
owner's standard for a BGA, so that its decoupling could sit on F.Cu directly opposite the power balls --
and a second-side BGA is a separate operation on a different (Standard) price list. U1 came to the top and
its decoupling moved beside it. Placement side no longer stands between this card and Economic PCBA; the
board is still unrouted ("Routing" below).

U1 sits at (52, 42), rotated 180 degrees (`gen.board.BGA_ROT`,
`tests/test_pcb.py::test_the_bga_is_on_top_and_turned_180`). On B.Cu the package was mirrored in y, which
put the oscillator and FlexSPI balls on its north side, towards the open board behind the backplane header;
unmirrored on F.Cu at rotation 0 those balls face the field block and the crystals have nowhere to stand.
All four rotations were generated and measured (`tools/place_metric.py`; crystal pad to its ball), at the
stage of the rework when the choice was made:

| rotation | 0 | 90 | **180** | 270 |
|---|---:|---:|---:|---:|
| HPWL, mm | 8 713 | 8 738 | **8 615** | 8 626 |
| congestion peak | 6.79 | 7.06 | **5.90** | 7.04 |
| escape worst (busiest side / its capacity) | 1.20 | 1.13 | **1.00** | 1.04 |
| 24 MHz crystal, mm | 15.3 | 12.9 | **12.6** | 20.6 |
| 32.768 kHz crystal, mm | 13.0 | 9.8 | 7.5 | 7.0 |

180 wins or ties every row but the last. `design/fieldmap.py` reads the same constant for the ball
positions, which is why the field-block port allocation changed with the move (docs/field-io.md). On the
board as generated now the 24 MHz crystal's pads are 6.9 / 8.6 mm from the XTALI / XTALO balls (11.0 / 13.9
on the double-sided board) and the 32.768 kHz crystal's 11.4 / 11.5 mm (7.1 / 5.2).

### What it costs: decoupling is beside the balls, not opposite them

HDG Table 2 asks for the 0.22 uF / 4.7 uF parts next to named balls. With the BGA underneath that meant
through the board, one via pair away. With U1 on F.Cu its own courtyard owns those cells, and the power
balls are in the middle of a 10 mm ball field, so the nearest seat is beside the package. Measured, cap pad
on the rail to the nearest U1 ball of that rail:

| group | single-sided (now) | double-sided (before) |
|---|---|---|
| LDO-output rails (`VDD_HIGH_CAP`, `VDD_SNVS_CAP`, `VDD_USB_CAP`, `NVCC_PLL`), 8 caps | 2.3-6.4 mm | 3.7-7.9 mm |
| `VDD_SOC`, C1..C7 | 6.5-8.8 mm | 0.5-2.4 mm |
| HDG Table 2 parts on the 3V3 balls, C8..C28 (21 caps) | 3.8-8.7 mm, median 6.3 | 0.2-4.2 mm |

The LDO rails improved because they were never under the package and now seat first; the other two rows are
the price of the single-sided load. What stands against it: the In1 GND plane is 0.0994 mm under F.Cu, and
the In3 3V3 plane serves the 3V3 balls directly.
`tests/test_pcb.py::test_decoupling_stands_in_the_ring_beside_the_bga` holds each group to its measured worst
case plus about 10 % (7.0 / 9.5 / 13.5 mm, and a 10.0 mm median for the 21).

### How the ring works

`gen.board.place_all` places the BGA first and reserves a ring **`DECAP_RING` = 3.75 mm** wide around its
courtyard -- sized for one radial and one tangential rank of 0402 -- before any other part is placed.

* **Who may enter.** Only a two-terminal C or R of 0402..0805 size (`DECAP_MAX_PADS` / `DECAP_MAX_AREA`), and
  only for a rail of that BGA: the net it shares with the BGA must be a zone net, or a net that nothing but
  bypass elements touches (`is_bypass`). Being small is not enough -- a 4-20 mA input's 4u7 anti-alias cap
  is a two-pad part to ground on a net that reaches an ADC ball, and a 3.2 x 1.5 mm crystal passes the size
  test, and neither has any business hard against the processor. The one other part in the ring is L1, the
  on-chip DCDC's inductor, which its cluster rule seats there.
* **Where each lands.** Each part is aimed at the centroid of the BGA's balls on its rail. That point is
  under the package, so the search is confined to the ring (`Grid.place(inside=...)`) and takes the nearest
  free seat beside it. Both orientations are tried -- an 0402 lying along the package edge takes 2.1 mm of
  it, one standing end-on takes 1.2 mm and has a pad 0.5 mm nearer the balls -- and the seat nearer the ball
  centroid is kept. Ring parts are booked with a 0.125 mm margin, tighter than `Grid.MARGIN`; the
  courtyard-overlap test is the real gate.
* **Order.** The LDO-output rails seat first: there the capacitor *is* the regulator's output filter and no
  plane stands behind it. Then the rest in refdes order, which is source order and puts the HDG Table 2
  decoupling ahead of the boot straps. What does not fit spills outwards in that order.
* **The ring is also the escape channel.** Every multi-pin part keeps 3.75 mm clear of the package
  courtyard (it was a 2 mm `BGA_CHANNEL` around the F.Cu shadow of the bottom-side BGA). It has to be wider
  than it was: the 0402s in it stand on F.Cu, so the ball field's F.Cu fan-out leaves between them or drops
  to In2 / B.Cu on dog-bone vias and leaves underneath.

On the generated board 42 parts stand in the ring: 39 capacitors, 2 resistors and L1.
`tests/test_pcb.py::test_the_ring_holds_decoupling_and_the_dcdc_inductor_only` requires at least 30, all
two-terminal, C / R / L refdes only and L1 the only inductor; `::test_the_bga_keeps_an_escape_routing_channel`
holds every multi-pin part outside it, to within one 0.25 mm grid cell.

### The on-chip DCDC is a cluster

`DCDC_LP` balls -> L1 -> `VDD_SOC` -> C1..C7 -> `VDD_SOC_IN` balls. While the package was on B.Cu this needed
no rule: the seven capacitors stood opposite the balls. On F.Cu nothing can stand there, and left to the
ring and the crowd the eight parts spread over three sides of the package; the `VDD_SOC` island on In3, which
is the rectangle round their pads, grew from 152 to 342 mm2 and took the 3V3 plane under its 89 % fill
floor. So the converter is seated as a cluster (the second entry of `gen.board.CLUSTERS`), the way the
TPS5430's loop is, and before the ring fills:

| part | pad -> anchor | target | relaxed limit |
|---|---|---:|---:|
| L1 | `DCDC_LP` pad -> U1 `DCDC_LP` balls | 4.0 | 6.0 |
| L1 | `VDD_SOC` pad -> U1 `VDD_SOC` balls | 12.0 | 14.0 |
| C1..C7 | `VDD_SOC` pad -> L1 output pad | 6.0 | 9.0 |
| C1..C7 | `VDD_SOC` pad -> U1 `VDD_SOC` balls | 7.0 | 10.0 |

Built: L1's `DCDC_LP` pad is 3.2 mm from the `DCDC_LP` balls (15.1 mm on the double-sided board, where no
rule seated it; HDG sec. 3 wants it next to the balls), and the rail's 18 pads fit a 12.5 x 11.5 mm box on
one side of the package -- ~195 mm2 with a 1 mm margin, and the plane's fill floor holds again.
`tests/test_pcb.py::test_the_on_chip_dcdc_is_one_compact_cluster` pins the 4.0 and 12.0 mm figures and the
box.

### Assembly consequences

* **One SMT side, one reflow.** The two through-hole connectors (J6 DIN 41612, J7 field block) are
  hand-fitted, as before.
* **No bottom silkscreen, paste or mask opening** belongs to any part; the test above enforces it. (U6's
  thermal-via land is bare B.Cu copper, not an assembled pad.)
* **JLC Economic's other conditions are unchanged and met as generated:** 6 layers, 1.6 mm, JLC06161H-3313,
  100 x 100 mm, 0402 the smallest part, BGA pitch 0.65 mm (>= 0.5 mm).
* **Via-in-pad is not used.** At 0.65 mm pitch there is room for a 0.3/0.15 mm via between balls. The
  escape and the power-ball vias share the area under the package; nothing else competes for it now that
  no decoupling stands opposite.
* **Lost:** decoupling directly opposite the BGA power balls (now 2.3-8.8 mm lateral, table above).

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
(there are 148 3V3 pads' worth) rather than a stitching via. At 0.65 mm pitch and 0.30 mm pads the BGA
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
rack, and the measurement to watch is the escape balance of U1's ring: its busiest side (the left,
50 nets) stands at 0.91 of its track capacity.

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

F.Cu area budget as built (`tools/area_budget.py`, `just area`):

| claim | mm² | % of outline |
|---|---:|---:|
| the 12-port field block | 2 973 | 29.7 |
| DIN 41612 backplane header | 1 064 | 10.6 |
| microSD + USB-C | 293 | 2.9 |
| 4 x M3 keep-out | 256 | 2.6 |
| **connectors and mounting** | **4 586** | **45.9** |
| everything else, 425 parts | 3 245 | 32.4 |
| **total, 433 parts** | **7 831** | **78.3** |

**433 footprints, all of them on F.Cu, 78.3 % of the outline consumed.** The last double-sided board
was 477 footprints with F.Cu at 80.6 % and the processor alone on B.Cu. U1 and its decoupling ring came
to the top and the card is still less full than it was, because the six 4-20 mA outputs took their
parts with them; no feature had to be cut for area.

The board used to be full in the literal sense: the ceiling measured about 84 %, and every
field-channel allocation reaching the 12th port raised `RuntimeError: board full`. Dropping the
magjack and the debug header moved the limit from the board to the connector: on the double-sided
board `12 / 24 / 16 / 6` (DO / DI / AI / AO), 58 channels on all twelve ports, placed at 82.0 %
(figure from the double-sided board, not re-measured; that allocation includes the six 4-20 mA
outputs, which this build no longer has).

Three changes in `gen.board` were needed to seat everything at all, and all three are improvements
in their own right:

* **`Grid.R` 0.5 -> 0.25 mm.** Cell quantisation rounds every courtyard up to whole cells. On a
  board that is a third 0402s (1.86 x 0.94 mm) that was costing ~15 % of the area outright. The same
  arithmetic now sizes the decoupling ring.
* **`Grid.MARGIN` 0.25 -> 0.15 mm.** A KiCad courtyard already carries its assembly clearance, so
  this is pure extra gap; 0.15 mm is still a visible one.
* **`bbox()` reads `B.CrtYd` as well as `F.CrtYd`.** A footprint that has been through
  `flip_mod()` carries `B.CrtYd`, so the then bottom-side BGA's bbox had been collapsing to its pad
  field (±4.375 mm instead of ±5.5 mm) — which silently shrank the escape-routing reserve around it.
  Nothing is flipped on this board any more; the fix stays with the flip machinery.

The finer grid cost run time, so `Grid.free()` gained an early exit and `Grid.place()` a
centre-cell reject. Generating the single-sided board takes about 1 min 55 s (about 1 min 20 s for
the last double-sided one).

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
L2 is the same part as L1 now, the DMBJ PNLS6045-100M (C2849537, 10 uH), on the same
`Inductor_SMD:L_Sunlord_SWPA6045S` footprint the 15 uH used, so the inductor's seat and the
arithmetic around it below are unchanged.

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

**Where the numbers stand now.** `tools/place_metric.py` on the generated single-sided board against
the last committed double-sided one:

| | double-sided (last committed) | single-sided (now) |
|---|---:|---:|
| HPWL, mm | 10 180 | **8 463** |
| congestion peak | 7.49 | **6.22** |
| congestion p99 | 5.41 | **4.59** |
| U1 escape, worst side | 1.09 (right, 60 nets) | **0.91** (left, 50 nets) |

The rest of this section is the history of how the placer got there. **Its tables and figures were
measured on the double-sided board** (U1 on B.Cu, 453 parts at the time) and have not been
re-measured; the mechanisms they describe are still the ones in `gen.board.place_all`, with the
decoupling ring in place of the old F.Cu shadow ("Single-sided load" above).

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
* **escape** — U1 is a 196-ball 0.65 mm MAPBGA with a ring kept clear of multi-pin parts around it
  (`DECAP_RING`, 3.75 mm, on F.Cu now; a 2 mm channel around the F.Cu shadow of the bottom-side
  package when the table below was measured). Every signal net has to leave through one of the four
  sides of that ring, and `escape_worst` is the most demanded side as a fraction of its track
  capacity at the Default pitch.

Measured on the double-sided board:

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
   USDHC1. Parts aimed into the BGA's decoupling ring still go first -- the LDO-output rails, then
   refdes order -- because the ring holds fewer parts than qualify for it and the HDG Table 2
   decoupling has first call on it. (When this was written the reserve was the 11 × 11 mm F.Cu
   shadow of the bottom-side package.) The hottest pull tier, the crystal networks and L1, then
   claims its seats before the remaining big parts place.
3. **Then four refinement sweeps.** `refine()` re-places each movable part at the weighted centroid
   of the pads it connects to, keeping a move only when it shortens that part's own weighted pull —
   monotonic by construction, and every move goes through `Grid.place`, so it cannot break a
   courtyard, an edge, the escape-channel reservation or a ring confinement. Four, because the
   fifth and sixth sweeps buy 13 mm of 10 414 and make the congestion peak worse.
4. **A seat in the BGA's ring is earned structurally.** Being a small two-pin part is not enough: the net shared
   with the BGA must be a zone net, or a net that nothing but bypass elements touches (`is_bypass`).
   A 4-20 mA input's 4u7 is a two-pad cap to ground on a net that reaches an ADC ball — structurally
   identical to the 220n on `VDD_HIGH_CAP` — and used to compete for the space the processor's own
   decoupling exists to occupy.

What did **not** move in that optimisation: U1 (then alone on B.Cu, with its decoupling on F.Cu
directly opposite the matching power balls), J7 and J6 on their card-edge datums, the four M3
keep-outs, and the area budget (placement does not change a courtyard's size). The single-sided
rework is what moved U1; J6, J7 and the holes are still where they were. One part gained a datum
with it: the microSD socket J3 is anchored by refdes at the left board edge (rotation 90, slot
facing -x, the inserted card overhanging the edge by 3.2 mm). As a free part, with the processor on
F.Cu, the pull of the six SD nets walked it to mid-board with its slot facing the backplane header.
The edge parts are now J2 USB-C and J3 microSD (left), J6 DIN (rear) and J7 field block (front).

The one number that got worse in that optimisation was the escape balance: the right-hand side of
U1's ring carried 49 of the 129 escaping nets against 40 before, 0.89 of its capacity -- the
4-20 mA group being pulled toward the ADC columns. On the last double-sided board it had reached
1.09 (right, 60 nets). On the single-sided board, with U1 turned 180 degrees and the field block
re-allocated to match, the worst side is the left at 0.91 (50 nets). It is still the first thing
to look at if a later change makes the escape worse rather than better.

## Routing

**The single-sided board has not been routed.** There is no `kicad/imx8nano.routed.kicad_pcb` on
this branch: the routed board was removed ahead of the JLC-basic BOM rework, and `tools/route.sh`
(kopt, about 2 h) has not been run on the single-sided placement. Everything below this paragraph
-- net and pad counts, open-connection tables, pass orderings -- was measured on the double-sided
board (U1 on B.Cu, 360 nets) and has not been re-measured; it is kept as the record of what the
router needed. The generated board now has 433 footprints, 332 nets and 1 399 netted pads, and U1's
ball field starts on F.Cu instead of B.Cu.

The generated board is unrouted and stays that way: `just pcb` is the source and
`kicad/imx8nano.routed.kicad_pcb` is a derived artefact. **`tools/route.sh` is how it is made** —
fixed seeds, fixed wall clocks, one kopt pass after another, no manual step and no KiCad GUI.

### What the board asks of a router, and what it can give

| | |
|---|---|
| signal nets to route | 283 (of 360; the rest are the four zone nets) -- double-sided board |
| pads | 1 492 -- double-sided board |
| **routing layers** | **3** — F.Cu, In2.Cu, B.Cu |
| plane layers (no tracks allowed) | 3 — In1/In4 GND, In3 +3V3 |
| vias | **through only** (JLCPCB 6-layer), 0.3 mm / 0.15 mm drill minimum |
| the hard part | U1: a 196-ball 0.65 mm MAPBGA (then alone on B.Cu), 129 signal nets to get out |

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
