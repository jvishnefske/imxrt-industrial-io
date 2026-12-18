# Field I/O — one 12-port RJ45 block (RS-422 + CAN, digital, analog)

**11 of 12 ports, 52 channels plus the two buses**: 2 bus ports (RS-422 full duplex + CAN each),
12 discrete outputs, 18 discrete inputs, 16 × 4-20 mA in and 6 × 4-20 mA out, on 64 signal contacts.
Port 7 is the one spare. The six outputs are a filtered-PWM circuit on JLC free parts (see
*4-20 mA outputs*); an earlier rework had removed them. Every port carries the same +24 V on
contact 7 and GND on contact 8.

Connector: **Shenzhen Glgnet 45048-99M111**, title `5931-Q-S-K11-2x6-L-8C-99(G/G)`, LCSC
**C2942265**, **one** off. A **2 × 6 block of twelve 8P8C jacks**: shielded, right angle, through
hole, two green LEDs in each of the six upper jacks. 87.18 × 32.5 × 25.30 mm, 96 contacts + 24 LED
pins + 4 shield tabs + 2 plastic pegs. Extended at JLC, ~84 in stock at the time of writing.

These are field-wiring ports, not Ethernet. **There is no Ethernet jack on this card at all**: the
HR911130A magjack (C54408) was removed and the PHY's MDI pairs end on DNP pads on the right edge
(design.md "Ethernet"). The contact allocation below still keeps +24 V off the pairs 10/100BASE-TX
uses, because something will terminate those pads eventually.

> **What this replaced.** The previous revision carried four × **C77853**, believing each to be a
> single jack. It is not: DS1131-S80BP is itself an 8-port 2 × 4 block, 59.2 × 28.2 × 25.3 mm. The
> front edge was therefore budgeted for four single jacks and would have had to hold four 8-port
> blocks. C2942265 is the part that was actually wanted, and it gets placement priority over
> everything else on the card.

Source of truth for every table below: `RJ_PINOUT` / `PORT_FN` in `design/imx8nano.py`, the port
layout `GROUP_PORTS` / `SPARE_PORTS` in `design/fieldmap.py`, the channel counts `N_DO` / `N_DI` /
`N_AI` / `N_AO` / `N_CAN` and the pad pools in `design/rt1062_core.py`, and `RJ45_2X6` in
`tools/gen/footprint.py` — all asserted by `tests/test_industrial.py`,
`tests/test_rt1062.py` and `tests/test_gen.py`.

## The footprint is generated, from the drawing

No stock KiCad footprint exists and the vendor ships no KiCad library, so
`tools/gen/footprint.emit_rj45_2x6()` builds it from drawing **GLG-WL-209**, whose
*RECOMMENDED P.C.B LAYOUT TOP VIEW* is toleranced ±0.05 mm. `python3 -m gen mod` writes it to
`build/imx8nano.pretty/RJ45_Glgnet_45048-99M111_2x6_Shielded_THT.kicad_mod`.

**Datum.** The drawing measures every hole from the row of the two Ø3.25 mm peg holes, positive
towards the back of the connector; the side view puts the mating face 10.8 mm in *front* of that
row. The footprint keeps that datum: local (0, 0) is the centre of the peg row, local **+y points at
the mating face**, and a hole at drawing depth *d* sits at local *y* = −*d*.

| feature | count | hole Ø | pad Ø | position |
|---|---|---|---|---|
| signal contacts | 96 | 1.02 | 1.60 | 12 jacks × 8, see below |
| LED pins | 24 | 1.10 | 1.62 | depth 18.47, upper jacks only |
| shield tabs | 4 | 1.70 | 2.30 | x ±43.43 (span 86.86) |
| plastic pegs | 2 | 3.25 | NPTH | x ±40.65 (span 81.30), depth 0 |

* **Port pitch 13.98 mm**; six columns, so the column centres are at x = −34.95 … +34.95.
* Within one jack the eight contacts are on **1.27 mm** x-pitch, alternating between two half-rows
  **2.54 mm** apart in depth — the standard staggered 8P8C pattern.
* **Upper jacks** (ports 1–6): odd contacts at depth 15.14, even at 12.60, contact 1 at **+x**.
* **Lower jacks** (ports 7–12): odd contacts at depth 6.35, even at 8.89, contact 1 at **−x**. The
  two jacks of a column are mirror images, which is why their contact 1 is at opposite ends.
* **LED pins** sit at depth 18.47, four per upper jack: 13 and 16 are 12.19 mm apart and 14 / 15 are
  2.54 mm inside them, centred on the column.
* The **four shield tabs are asymmetric in depth** — 3.05 and 15.47 on the left, 3.05 and 11.38 on
  the right. That is the block's keying. The side view confirms it by projecting all three depths at
  once; the top view only dimensions the right-hand pair.

**Pad numbering** (ours — there is no vendor numbering for a 12-port block):

```
signal   port p = 1..12, contact n = 1..8      pad (p - 1) * 8 + n          1..96
LED      upper port p = 1..6, LED pin 13..16   pad 96 + (p-1) * 4 + (pin-12)  97..120
shield   the four 1.70 mm tabs                 pads                         121..124
pegs     the two 3.25 mm holes                 NPTH, no pad number
```

Ports 1–6 are the upper row and 7–12 the lower row; within a row the index increases with local +x,
i.e. left to right on the drawing's top view. **Viewed from the front the order mirrors**, because a
front elevation reverses x against a top view — label the harness from the board, not from memory.

**Clearances** (`tests/test_gen.py::test_rj45_2x6_holes_and_pads_clear_jlc_minima`): minimum
hole-to-hole 0.69 mm against JLC's 0.25, minimum pad-to-pad 0.17 mm against 0.10. The binding pair is
LED pin 16 of one column against LED pin 13 of the next, 1.79 mm apart — which is why the LED pads
are 1.62 mm and not the 1.70 the other through-holes could take.

## Placement

The block is centred on the **front edge** at rotation 0 (the footprint's mating face is at local
+y, so no rotation is needed), on a **card-edge datum**: the mating face hangs **6.1 mm off the
board edge**, the way the DIN header hangs off the rear edge (`board.EDGE_OVERHANG`). The overhang
is sized by the owner's hole rule — **every footprint hole keeps at least 3.0 mm of board between
the hole edge (drill edge, not centre) and the board edge**. The binding holes are the two 3.25 mm
pegs, whose drill edge sits 10.8 − 3.25/2 = 9.175 mm behind the face — nearer the face than the
shield tabs (13.0) or any contact (16.64) — so

```
overhang_max = 10.8 − 3.25/2 − 3.0 = 6.175 mm  →  6.1 used (floored to the 0.1 mm grid)
```

(`footprint.RJ45_HOLE_EDGE_MARGIN`, `RJ45_2X6["overhang"]` / `["overhang_max"]`). On the placed
board the peg edges keep 3.075 mm, the shield tabs 6.9, the nearest contacts 10.5; the fab's
0.2 mm copper-to-edge rule is never the binding one — the nearest pad copper stays 6.6 mm inside.
`tests/test_pcb.py::test_every_j7_hole_edge_keeps_its_laminate` measures every one of the 126
holes, and fails if the overhang grows by even one more 0.1 mm step. The courtyard is **89.66 ×
32.75 mm** — wider than the 87.18 mm body because the shield-tab pads overhang it — which is
**29.4 % of a 100 × 100 mm board**, 26.65 mm of it on the laminate.

Consequences, all enforced by `tests/test_pcb.py`:

* **Nothing else can be on the front edge.** 100 − 89.66 = 10.34 mm, i.e. 5.17 mm at each end, less
  than the 8 mm an M3 keep-out needs. (It was also far less than the 16.5 mm the Ethernet magjack
  needed, which is why that stayed on the right edge for as long as it was fitted.)
* **The two front M3 holes move inboard**, from (4, 96) and (96, 96) to **(4, 67.5) and (96, 67.5)**
  — immediately behind the block's courtyard, which starts at y 73.35. The keep-out band moves with
  the courtyard, so the 6.1 mm of laminate the overhang frees is ordinary placer board. The rear
  pair stays at (4, 4) and (96, 4). The card is therefore supported over y 4…67.5 with the
  connector end overhanging 32.5 mm of board plus 6.1 mm of housing; in a rack, the front panel
  carries that end. See docs/backplane.md "Board outline".
* **No top-side part sits under the body.** Inner-layer and bottom-side routing under it is fine
  (the 124 plated holes are the exclusion); no part goes on the bottom side at all (single-sided
  load, docs/stackup.md "Single-sided load").
* The andon LED stack moves to the 6 mm strip right of the block, above the relocated M3 hole.

## Pinout: the same +24 V and GND on all twelve ports

**Every port, populated or not: contact 7 = `P24V_FIELD`, contact 8 = `GND`.** That is one pinout
family across the whole block, so a harness can be moved from port to port and the field supply can
never land on a signal contact.

Why **7/8** and not 4/5:

1. **10/100BASE-TX uses contacts 1, 2, 3 and 6 only** — and 10/100 is all this board's Ethernet port
   does. A patch cable mis-plugged between a field port and the Ethernet jack therefore puts no field
   power on any pair the PHY is wired to.
2. **A 6P6C (RJ12) or 4P4C plug forced into an 8P8C jack bridges the middle contacts** — a 6P6C
   reaches jack contacts 2…7 and a 4P4C 3…6. Neither can touch both 7 and 8, so neither closes the
   24 V circuit. On 4/5 a 6P6C plug would short the supply to its return.
3. It leaves **contacts 1-2, 3-6 and 4-5 free — three complete T568 twisted pairs** — so every
   differential bus still gets a twist of its own.
4. Supply and return share one pair (7-8), which keeps the output loop area small.

The 8P8C pairs are **1-2, 3-6, 4-5, 7-8** (T568), so pin order is not signal order.

### Port allocation

**Eleven of twelve ports are populated: 52 channels plus the two buses, on 64 signal contacts.** One
port does one thing, so every group is a whole number of ports and the harness is labelled per port.
Port 7 is the spare (contacts 1-6 not connected, +24 V and GND as on every port).

| port | row | function | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | upper | RS-422 A (LPUART4) + CAN 1 (FlexCAN1) | TXA+ | TXA− | RXA+ | CAN1_H | CAN1_L | RXA− | +24V | GND |
| 2 | upper | RS-422 B (LPUART5) + CAN 2 (FlexCAN2) | TXB+ | TXB− | RXB+ | CAN2_H | CAN2_L | RXB− | +24V | GND |
| 3 | upper | digital in ×6 | DI0 | DI1 | DI2 | DI3 | DI4 | DI5 | +24V | GND |
| 4 | upper | digital in ×6 | DI6 | DI7 | DI8 | DI9 | DI10 | DI11 | +24V | GND |
| 5 | upper | digital in ×6 | DI12 | DI13 | DI14 | DI15 | DI16 | DI17 | +24V | GND |
| 6 | upper | analog out ×6 (4-20 mA, current sink) | AO0 | AO1 | AO2 | AO3 | AO4 | AO5 | +24V | GND |
| 7 | lower | **spare** — contacts 1–6 NC | NC | NC | NC | NC | NC | NC | +24V | GND |
| 8 | lower | digital out ×6 | DO0 | DO1 | DO2 | DO3 | DO4 | DO5 | +24V | GND |
| 9 | lower | digital out ×6 | DO6 | DO7 | DO8 | DO9 | DO10 | DO11 | +24V | GND |
| 10 | lower | analog in ×6 | AI0 | AI1 | AI2 | AI3 | AI4 | AI5 | +24V | GND |
| 11 | lower | analog in ×6 | AI6 | AI7 | AI8 | AI9 | AI10 | AI11 | +24V | GND |
| 12 | lower | analog in ×4 | AI12 | AI13 | AI14 | AI15 | NC | NC | +24V | GND |

(`tools/channel_map.py --ports` prints the same table from `design/fieldmap.py`.) This is the map
the first double-sided board had, and it is **not** the one this branch carried while the outputs
were removed and U1 sat on the top side at 180° (DI 3–5, AI 7–9, DO 10–11, ports 6 and 12 spare), so
**a harness made for that intermediate map does not fit this card**.

Ports 1 and 2 put each bus on its own twisted pair: TX on 1-2, RX on 3-6, CAN on 4-5.

**Which group sits on which port is a routing decision, and it was searched for.** A channel's
copper runs MCU ball → its stage → its port contact, and both ends permute freely without changing
what the channel does (every port has the same six signal contacts and the same supply pair; the
twelve outputs are twelve pads of GPIO4 whichever twelve they are). `design/fieldmap.py` holds the
layout and `tools/channel_map.py --search` is the search that produced it: over every layout that
keeps each group on **consecutive** ports — a group scattered across the block is a field-wiring
error waiting to happen — minimising the total ball-to-contact Manhattan distance of the 52 channels
that have an MCU pad each. The 120 contiguous layouts are ranked best first; the chosen one is first,
at 2 756 mm, and the next is 2 781 mm (DO 3–4, DI 7–9, AI 10–12, AO 5).

Measured for U1 on F.Cu at `gen.board.BGA_ROT` = 0 (`tools/channel_map.py`):

| layout | DO | DI | AI | AO | total |
|---|---|---|---|---|---|
| brief order (DO 3–4, DI 5–7, AI 8–10, AO 11), channel *i* on pad *i* | 495.5 | 1 265.7 | 855.8 | 351.5 | **2 968.5 mm** |
| brief order, pads matched to contacts | 486.4 | 1 251.4 | 855.4 | 351.5 | **2 944.7 mm** |
| chosen (above): DI 3–5, AO 6, DO 8–9, AI 10–12 | 662.5 | 863.1 | 817.6 | 413.1 | **2 756.3 mm** |

The eighteen digital inputs take the upper row because they are the biggest group, and the six
outputs complete it at port 6: their MCU end is a FlexPWM pad, and those pads are on U1's left and
top edges, near port 6. The sixteen 4-20 mA inputs take the lower right because the ADC-capable pads
are in the package's right-hand columns at this orientation. Against the matched brief order the
digital inputs save 388 mm and the analog inputs 38 mm; the discrete outputs give up 176 mm and the
analog outputs 62 mm, a net 188 mm (6.4 %).

**The chosen layout is the best contiguous one, and it leaves one spare port.** The U1-on-F.Cu
placement at 180°, searched while the outputs were off the card, had come out with DI 3–5, AI 7–9,
DO 10–11 and ports 6 and 12 spare (an end-for-end swap of the lower row); with U1 at 0° and the
outputs in the objective the search returns the layout the double-sided board had (the same
groups on the same ports), at a cost of 2 756 mm. The guard lane behind the connector
(`gen.board.GUARD_LANE`) is shared by an upper and a lower port in the same column and sets how
close a protection part can stand to its contact; with no column empty, the worst
contact-to-protection distance on the generated, unrouted board (`tools/path_metric.py`) is 29.6 mm
for the outputs, 28.7 mm for the digital inputs and 37.4 mm for the analog inputs. Those are
measurements of today's placement; the earlier layout's figures (26.0 and 33.9 mm) are not
comparable and are not kept. While U1 was on B.Cu the unconstrained optimum (groups not on
consecutive ports) was 25 mm, 1 %, better than the best contiguous layout and was not taken, for a
connector map no one can read; that margin is a figure from the double-sided board, not re-measured.

Inside a group the pad↔contact matching is solved exactly (Hungarian, `fieldmap.assign`) at
generation time rather than written down, so it cannot go stale against the footprints. The
consequence for firmware: **a channel's index is no longer its GPIO bit position.** The GPIO4 masks
are unchanged (`0x000027FF` out, `0xFFFFC000` in) because the permutation is inside each set, but
the per-channel bit and the per-channel ADC instance now come out of
[rt1062-pinmap.md](rt1062-pinmap.md), which is generated from the same source.

**How this grew.** The merge from `industrial-io` arrived with 24 channels on 6 ports — the most the
i.MX 8M Nano build could seat once its PMIC, LPDDR4, two SPI CAN controllers and two I²C ADCs had
taken their area. Removing those (the processor swap, then the two native-peripheral commits) freed
enough for 28 more channels and 5 more ports (52 on 11), in the priority order the brief set. The
half-extended BOM rework then took the six analog outputs off (46 channels on 10 ports), and they
came back on JLC free parts (*4-20 mA outputs*), which is the card as built:

| | merged | now | ×  | what set the limit |
|---|---|---|---|---|
| digital in | 6 | **18** | 3.0 | board area, at the time it was chosen |
| digital out | 6 | **12** | 2.0 | the backplane's six 24 V contacts, not area |
| analog in (4-20 mA) | 8 | **16** | 2.0 | **ADC pads**: 16 is every one the silicon can spare |
| analog out (4-20 mA) | 4 | **6** | 1.5 | **PWM pads**: six is every FlexPWM pad the pin map had left; no JLC basic or preferred DAC exists, so the setpoint is a filtered PWM |
| CAN / RS-422 | 2 / 2 | 2 / 2 | — | one of each per bus port, unchanged |
| **channels** | **24** | **52** | 2.2 | |
| **ports populated** | **6** | **11** | | port 7 is spare |

**Only two contacts in eleven populated ports are dead** (port 12 contacts 5–6), and that is a
silicon limit, not sloppiness: 16 analog inputs are the 16 `GPIO_AD_B1_*` pads, which is every ADC
pad left once the LPUART1 console and the microSD card detect have taken `GPIO_AD_B0_12..14`. They
are the *last* two contacts of the last analog-in port, never a hole in the middle of a port
(`fieldmap.slots` fills a group's contacts in reading order).

**The spare port keeps its +24 V and GND.** Port 7 is empty because the layout search left it empty
and because the card has no pads for it (*Pad allocation*: five usable spare pads against six
contacts); it is not empty for want of connector, so a later build can put channels on it without
re-terminating or re-labelling the rest of the harness.

**Consequence of the common supply pin, stated plainly:** a 4-20 mA loop runs out on the shared
contact 7 and back on its own signal contact, so the loop's two conductors are *not* a twisted pair
and up to six loops share one conductor. Six loops × 20 mA = 120 mA on one 8P8C contact is well
inside its rating, and 4-20 mA into a 120 Ω shunt is a low-impedance DC signal, but for long or
noisy runs use screened cable or give a loop a port to itself. The revision before the 12-port
rebuild gave every loop its own pair; that is what "the same supply pins on every port" costs.

### Port LEDs

The 24 LED pins (two green LEDs in each of the six upper jacks) are **left unconnected**, and the
schematic carries explicit no-connect flags on them. A permanently-on "port powered" indicator
would cost 12 resistors and ~40 mA of 3.3 V for no diagnostic value, and driving them per-port needs
24 GPIOs — the card has six spare pads left, and the area is 84.3 % used. Driving them would need an I²C or SPI port expander,
which is a BOM line and ~20 mm² this board does not have.

### Shield

All four shield tabs go to board **GND**. This card has no separate chassis net and no galvanic
isolation anywhere — field GND is board GND is backplane GND — so there is nothing else for them to
go to. The 4 grounded M3 holes tie the same net to the rack.

## What fits in 100 × 100

The brief allowed fewer channels than contacts if the board would not hold them. The card is now
84.3 % full with 11 of 12 ports populated, so area is again part of the argument for the one spare
port, next to the pad count (*Pad allocation*). Everything in the table below is **measured**
off the generated board by `tools/area_budget.py`: F.Cu courtyard inflated by the placer's own
0.15 mm margin, as a fraction of the 10 000 mm² outline.
`tests/test_pcb.py::test_the_published_area_budget_is_the_measured_one` holds this table to the
board, so it cannot drift into an estimate.

| item | parts | mm² | % of board |
|---|---|---|---|
| the 12-port block | 1 | 2 973 | **29.7** |
| DIN 41612 backplane header | 1 | 1 064 | 10.6 |
| microSD + USB-C | 2 | 293 | 2.9 |
| 4 × M3 keep-out (8 mm square) | 4 | 256 | 2.6 |
| **connectors and mounting** | | **4 586** | **45.9** |
| everything else | 505 | 3 847 | 38.5 |
| **total** | 513 | **8 433** | **84.3** |

The block alone costs **29.7 %** of the board and the connectors with their keep-outs **45.9 %**,
which leaves about 5 400 mm² for every IC, passive and discrete on the card. The design uses 3 847
of it — 513 footprints, all on F.Cu, none on B.Cu (the processor moved to the top for the
single-sided load; with it on B.Cu the table read 467 / 3 421 / 34.2 % and 476 / 8 063 / 80.6 %).

The 513 are 494 parts with an LCSC number, 14 DNP pads (TP1…TP9, TP13…TP17), the pogo footprint J5
(copper only) and the 4 mounting holes.

There is no console-header row any more: the JST-SH header was dropped for two DNP pads, TP16
(`CONSOLE_TXD`) and TP17 (`CONSOLE_RXD`), in the debug pad cluster; the row fell from 349 to
293 mm². (J4 is now the Qwiic connector, SM04B-SRSS-TB, and J5 the Tag-Connect pogo footprint; both
are small parts and fall under "everything else".) The microSD (J3) is now anchored on the left
board edge beside the USB-C (J2), with the inserted card overhanging the edge by 3.2 mm.

There is no "Ethernet magjack" row and no second JST row either: J1 and the old 7-pin SWD header
(then J5) were dropped for DNP pads, which returned **393 mm² (3.9 % of the board)**, measured: the magjack's 429.0 mm² plus the
header's 76.1 mm², less the 117.6 mm² the fifteen 1.5 mm pads cost (7.84 mm² each), plus the ~4 mm²
of the two magjack LED anode resistors. The pads are small parts and fall under "everything else"
like anything else that size. That 3.9 % is why the occupancy figures moved from 83.5 % / 51.8 % at
the time and why the ceiling below was re-measured then.

### Where the room came from

The i.MX 8M Nano build seated 24 channels on 6 ports. Three things freed area, in this order:

| change | what left the board |
|---|---|
| processor swap (before the merge) | PCA9450 PMIC + its 5 buck inductors and 5 bulk caps, LPDDR4 x32 and its whole rail set, RTL8201F, the 25 MHz crystal, ~15 decoupling caps |
| native FlexCAN | 2 × MCP2518FD SOIC-14, 2 × 40 MHz crystal, 4 × 15 pF, 4 bypass caps |
| native ADC | 2 × ADS1115 MSOP-10, 2 bypass caps |

That paid for **28 more channels and 5 more ports**: 297 footprints at 72.5 % became 442 at 83.5 %.
Dropping J1 and the SWD header afterwards took the same 52 channels down to **453 footprints at 79.2 %**, and the
JLC-basic rework (docs/economy-bom.md) put 24 small parts back: **477 footprints at 80.6 %**, and
moving U1 from B.Cu to F.Cu for the single-sided load counts its courtyard on F.Cu: **81.9 %**.
The half-extended rework then took the six outputs and a second inductor off (**433 footprints at
78.3 %**); the Qwiic connector and the pogo footprint put it at 79.8 % (the comment above
`AREA_TOTAL_PCT` in `tests/test_pcb.py`) and the outputs' return on free parts, with the 18 HL2310A
now placed (12 outputs and 6 current sinks), to today's **513 footprints at 84.3 %**.

### Where the ceiling is, measured

> **Both sweeps in this section are figures from the double-sided board, not re-measured.** They
> were taken with U1 on B.Cu and the DAC-based 4-20 mA output circuit, so none of the areas includes
> the processor on F.Cu or the PWM / LM2904 outputs. Today's card is the `12 / 18 / 16 / 6` row on a
> single-sided board: 8 433 mm², 84.3 %, which is not a row of either table. They are kept as the
> record of how the 12 / 18 / 16 / 6 split was chosen.

The placer is first-fit on a 0.25 mm grid with a 0.15 mm courtyard margin and it raises
`RuntimeError: board full` rather than overlapping anything, so the limit is a real measurement.
Sweeping the channel counts (DO / DI / AI / AO):

**With the Ethernet magjack and the debug header fitted** (the measurement the built allocation was
chosen from):

| DO | DI | AI | AO | mm² | % | result |
|---|---|---|---|---|---|---|
| 6 | 6 | 8 | 4 | 7 248 | 72.5 | placed — what the field-I/O rebuild arrived with |
| 12 | 12 | 8 | 4 | 7 783 | 77.8 | placed |
| 12 | 12 | 12 | 8 | 8 114 | 81.1 | placed |
| 12 | 18 | 16 | 4 | 8 214 | 82.1 | placed |
| **12** | **18** | **16** | **6** | **8 348** | **83.5** | **placed — chosen, and built** |
| 12 | 18 | 18 | 6 | 8 394 | 83.9 | placed, but 18 AI has no pads |
| 18 | 12 | 12 | 8 | 8 405 | 84.1 | placed, but DI is the first priority |
| 12 | 18 | 16 | 8 | — | ~84.7 | board full |
| 12 | 24 | 16 | 4 | — | ~84.4 | board full |
| 18 | 18 | 16 | 4 | — | ~84.7 | board full |
| 18 | 18 | 18 | 8 | — | ~86 | board full |

The cliff was at about **84 %** — roughly 8 420 mm² — and no allocation that reached the 12th port
got under it.

**Re-measured after J1 and the old SWD header came off**, which freed 393 mm²:

| DO | DI | AI | AO | mm² | % | ports | result |
|---|---|---|---|---|---|---|---|
| **12** | **18** | **16** | **6** | **7 922** | **79.2** | 11 | **built** (8 063 / 80.6 after the JLC-basic rework, 8 190 / 81.9 with U1 on F.Cu, and 8 433 / 84.3 on today's board with the PWM outputs, Qwiic and pogo parts; the rows below were not re-measured) |
| 12 | 18 | 18 | 6 | 8 002 | 80.0 | 11 | placed, but 18 AI has no pads |
| 18 | 12 | 12 | 8 | 8 013 | 80.1 | 11 | placed |
| 12 | 18 | 16 | 8 | 8 059 | 80.6 | 11 | placed *(was board full)* |
| 12 | 24 | 16 | 4 | 8 065 | 80.7 | **12** | placed *(was board full)* |
| 18 | 18 | 16 | 4 | 8 112 | 81.1 | **12** | placed *(was board full)* |
| 12 | 24 | 18 | 4 | 8 112 | 81.1 | **12** | placed |
| 12 | 18 | 24 | 6 | 8 142 | 81.4 | **12** | placed, but >16 AI has no pads |
| 12 | 24 | 16 | 5 | 8 170 | 81.7 | **12** | placed |
| 12 | 18 | 16 | 10 | 8 193 | 81.9 | **12** | placed |
| **12** | **24** | **16** | **6** | **8 199** | **82.0** | **12** | **placed — the full connector** |
| 18 | 18 | 16 | 6 | 8 246 | 82.5 | **12** | placed |
| 18 | 18 | 18 | 8 | — | — | 13 | needs a 13th port: fails the contact count, not the area |
| 12 | 24 | 24 | 6 | — | — | 13 | needs a 13th port |
| 18 | 24 | 18 | 8 | — | — | 14 | needs a 14th port |

**The 12th port fitted, on that board.** `12 / 24 / 16 / 6` — 58 channels on all twelve ports, six
more digital inputs than the card built then — placed at 82.0 %. Nothing in the table fails on *area*: every
remaining failure is `assert set(PORT_FN) <= set(range(1, 13))`, i.e. an allocation that would need
a thirteenth port on a twelve-port block. The ceiling had moved from the board to the connector.

The built allocation is **52 channels on 11 ports**: 12 / 18 / 16 / 6, the row marked built above,
and port 7 is free. Both caps in the next section still hold, and the card has only five usable
spare pads (*Pad allocation*), so a full port of six channels of any kind could not be given pads.
At 8 433 mm² the card sits at about the 84 % where the double-sided board stopped placing, but that
cliff was measured with U1 on B.Cu: the single-sided placement fits all 513 footprints with no
courtyard overlap, and **no allocation that fills port 7 has been placed on it**.

### Why this allocation and not another

Two things are not area, and both bite before it does:

* **Analog in is capped at 16 by the silicon, not by the board.** An ADC input on this part has to
  be a `GPIO_AD_B1_*` or `GPIO_AD_B0_12..15` pad, and `GPIO_AD_B0_12/13/14` carry the LPUART1
  console (which the boot ROM owns) and the microSD card detect. That leaves the sixteen
  `GPIO_AD_B1` pads and one spare, and taking the 17th would cost `GPIO_AD_B0_15` for one channel.
  Getting even to 16 meant moving both RS-422 ports onto LPUART4/LPUART5 on `GPIO_B1` spares (and
  keeping LPI2C1 on its `GPIO_SD_B1_04/05` alternates, which now carry the Qwiic bus).
* **Digital out is capped at 12 by the backplane, not by the board.** Twelve outputs at the
  published 0.3 A each is 3.6 A of the 4.5 A the six 24 V contacts allow at 2× derating
  (docs/backplane.md "Current budget at 24 V"). Eighteen outputs *did* fit the area at 84.1 % in the
  first sweep above, but
  only at 0.22 A per channel — and a 24 V discrete output that cannot hold a quarter of an amp with
  every channel on is a worse product than twelve that hold 0.3 A. One channel may still peak at
  1.0 A.

With those two fixed, the brief's priority order (DI, DO, AI, AO) picked the rest: DI takes three
ports (18), DO two (12), AI three (16) and AO one (6), where six is every FlexPWM pad left.
`18 / 12 / 12 / 8` also placed in the sweeps and was 0.6 % denser, but it
buys digital *outputs* with digital *inputs*, against the stated priority.

### What a full 12-port card would need

A full 12-port card means filling port 7 as well, and that needs pads before it needs area: only five
usable spare pads remain. In order of cheapness: a **100 × 160 mm Eurocard** (the obvious answer — the front-edge relief alone
pays for the extra ports, and it is a standard 3U size where 100 × 100 is not), or a DO flyback in SOD-123 instead of SMA (12 × SMA is 230 mm² of the
digital-output budget, and a 100 V SOD-123 would be a new BOM line). Passives on B.Cu are no longer
an option: the card is a single-sided load for JLCPCB Economic PCBA (one placement side,
docs/economy-bom.md), and a single bottom-side part would bring back the two-sided assembly that
moving U1 to the top removed. Note that even with unlimited
area the analog inputs stop at 17 — that one is silicon.

## Ports 1 / 2 — RS-422 full duplex

| contact | signal | pair |
|---|---|---|
| 1 | TX+ (driver Y) | 1-2 |
| 2 | TX− (driver Z) | 1-2 |
| 3 | RX+ (receiver A) | 3-6 |
| 6 | RX− (receiver B) | 3-6 |

* **U10–U13 SP3485EN-L/TR** (LCSC **C8963**, SOIC-8, **JLC basic**), two per port: U10/U12 are
  the drivers (DE = /RE = 3V3), U11/U13 the receivers (DE = /RE = DI = GND). 3.3 V ±5 %, 10 Mbps,
  ±200 mV receiver threshold over −7…+12 V. Pinout (MaxLinear SP3485 pin table):
  `1 RO, 2 /RE, 3 DE, 4 DI, 5 GND, 6 A, 7 B, 8 VCC`; A is the non-inverting line in both roles.
  They replace one full-duplex SP3077EEN per port, an extended part (docs/economy-bom.md).
* **Fail-safe bias, 4 × 1k5 per receive pair** — RX+ to 3V3 and RX− to GND through 750 Ω each. The
  SP3485 is fail-safe on *open* inputs only, and an unplugged port is not open: the 120 Ω
  termination holds the pair at 0 V. The bias puts 244 mV across it (228 mV worst case), so an
  idle port reads mark. The SP3077EEN did this internally.
* **Driver and receiver are strapped permanently on.** Correct for point-to-point 4-wire RS-422,
  and it means **the TX pair cannot be shared on a multi-drop 4-wire bus** as built.
* **120 Ω across each receive pair** at this end; the TX pair is terminated by the far end.
* **PSM712-LF-T7** (LCSC **C32677**, SOT-23, JLC basic) protects each differential pair: pin 3 =
  common/GND, pins 1 and 2 = the protected lines. 600 W/line 8/20 µs, asymmetric 12 V / 7 V standoff,
  which brackets the RS-422 ±7 V common-mode range. Four arrays, one per pair.
* The ports are LPUART4 (A) and LPUART5 (B). LPUART1 stays the console, now on DNP pads
  TP16 / TP17 rather than a header.

## Ports 1 / 2 — CAN (native FlexCAN)

| contact | signal | pair |
|---|---|---|
| 4 | CANH | 4-5 |
| 5 | CANL | 4-5 |

The RT1062 has **three FlexCAN instances** (FlexCAN3 is the CAN-FD-capable one), so a bus is a
transceiver and four passives — nothing else:

```
   GPIO_B0_02  CAN1_TX ──► D  U18 SN65HVD230  CANH ── 120R ─┬─ 0R ── CANL
   GPIO_B0_03  CAN1_RX ◄── R                                 │  (depopulate
   (ALT2 FLEXCAN1)            RS ── 10k ── GND          D75/D76 PSM712
                                                            on a middle node)
```

**This is the one place the processor swap pays for itself twice.** The i.MX 8M Nano has no CAN
peripheral of any kind — no FlexCAN, no m_can — so the `industrial-io` build needed an **MCP2518FD
SPI controller plus a 40 MHz crystal and two load capacitors per bus**, a shared SPI bus with two
chip selects and two interrupt lines, and three BOM lines (controller, crystal, and the SPI bank
re-levelled to 3.3 V). All of that is gone:

| | i.MX 8M Nano build | RT1062 build |
|---|---|---|
| controller | 2 × MCP2518FD SOIC-14 | on-chip FlexCAN1 / FlexCAN2 |
| clock | 2 × 40 MHz crystal + 4 × 15 pF | the MCU's own 24 MHz |
| MCU pads | 7 (SPI ×3, 2 × CS, 2 × IRQ) | 4 (TX/RX per bus) |
| BOM lines | 3 (MCP2518FD, 40 MHz, SN65HVD230) | 1 (SN65HVD230) |
| placed parts per bus | 9 | 5 |

* **FlexCAN1 on `GPIO_B0_02`/`GPIO_B0_03` (ALT2), FlexCAN2 on `GPIO_AD_B0_02`/`GPIO_AD_B0_03`
  (ALT0).** The merge first held `GPIO_EMC_17`/`18` and `GPIO_EMC_09`/`10` unconnected for the two
  buses; the discrete channels then took the whole EMC bank and the buses moved to these
  alternates. `tests/test_industrial.py::test_flexcan_pads_came_out_of_the_reserved_set` holds that
  the four EMC pads are in use and that FlexCAN3 is still reserved.
* **FlexCAN3 (`GPIO_EMC_36`/`37`, ALT9) stays reserved and unconnected.** It is the CAN-FD instance;
  nothing on this card needs a third bus, and a CAN-FD build would move a bus onto it rather than
  add one. Note that *this* build is therefore **classic CAN, not CAN FD** — FlexCAN1/2 are
  2.0B-only on the RT1062 — which is a capability the MCP2518FD had and this does not. The
  transceiver (1 Mbit/s class) was never the FD bottleneck; the controller was.
* **U18 / U19 SN65HVD230DR** (LCSC **C12084**, SOIC-8, **JLC preferred**). 3.3 V CAN transceiver,
  ISO 11898-2, ±16 kV HBM on the bus pins, up to 120 nodes. Pinout (SLOS346O §7):
  `1 D, 2 GND, 3 VCC, 4 R, 5 Vref, 6 CANL, 7 CANH, 8 RS`. 100 nF bypass to GND.
* **RS to GND through 10 kΩ = slope-control mode**, ≈15 V/µs. The field cable is unscreened twisted
  pair in a cabinet full of contactors; the emissions are worth more than the extra bit rate, and
  10 kΩ is already a BOM line. 0 Ω would give high-speed mode, >75 kΩ standby.
* **Vref (VCC/2) is left open.** No split termination is fitted — it would need four resistors per
  bus to make 2 × 60 Ω out of the 120 Ω line.
* **Termination: 120 Ω in series with a fitted 0 Ω link.** Depopulate the 0 Ω on a node that is not
  at the end of the bus; you never have to desolder the 120 Ω.
* **PSM712 on each CAN pair** (D75, D76), the same array as the RS-422 pairs. Its 12 V / 7 V standoff
  brackets the ISO 11898-2 −2…+7 V common-mode range without loading the bus, and 12 V is inside the
  SN65HVD230's +16 V bus absolute maximum. **It does not bring the negative side inside the
  transceiver's −4 V DC rating** — no TVS does; the usual CAN arrays stand off ±24 V. That −4 V is a
  steady-state limit, and with no galvanic isolation on this card it is an installation constraint:
  the field GND must be common. Recorded in *Open items*.

## Ports 8–9 — digital out, low-side FET with flyback

```
+24V_FIELD (contact 7) ─── solenoid / relay coil / stack light ─── DOn (contact 1..6)
        │                                                             │
        └──────────────── D9..D20 SS210 (flyback) ────────────────────┤
                                                                      │  Q1..Q12 HL2310A
   GPIO4.IO[n] ── 120R ──┬── gate                                drain │
   (3.3 V, NAND bank)    └── 100k ── GND                      source ──┴── GND
```

* **Q1–Q12 HL2310A** (LCSC **C7420347**, SOT-23). 60 V Vds, 3.0 A at 25 °C / 2.4 A at 100 °C,
  Rds(on) 125 mΩ max at Vgs = 4.5 V, Vgs(th) 2.0 V max, Vgs ±20 V. JLC's entire *Basic* MOSFET
  library tops out at 30 V; across Basic ∪ Preferred-extended the HL2310A is the only part that is
  simultaneously ≥60 V, ≥1 A and logic-level, and it is also the cheapest qualifying part anywhere.
* **Per-channel current: 0.3 A with all twelve on.** The limit is *not* the FET — at 0.3 A it
  dissipates ~11 mW at the 125 mΩ figure, in a package good for ~1.2 W. It is the backplane: six
  24 V contacts at 1.5 A are 9 A, the card budget rule is 2× margin, and 12 × 0.3 A = 3.6 A of a
  4.5 A allowance. The whole card's worst case is 4.2–4.3 A, which includes the six 20 mA output
  loops and the 18 mA op-amp rail
  (`tests/test_industrial.py::test_backplane_24v_contacts_cover_the_current_budget`). **A single channel may still be loaded to 1.0 A**, the SOT-23
  thermal ceiling, as long as the card total stays under the budget.
* **Gate**: 120 Ω series and 100 kΩ to GND, so the output is off while the GPIO is high-Z in reset.
* **Flyback D9–D20: SS210** (LCSC **C14996**, SMA, JLC basic), 100 V / 2 A, cathode on
  `+24V_FIELD`, anode on the drain. 100 V is deliberate: the on-board TVS clamps at 53.3 V, so a 40 V
  part would avalanche inside its own protection envelope. Same line as the 24 V input block and the
  buck catch diode, so no 40 V part appears on any 24 V node —
  `tests/test_industrial.py::test_every_diode_on_a_24v_node_outranks_the_tvs_clamp` enforces it, and
  finds the flybacks by connectivity rather than by refdes.
* **12 V loads need their own supply.** Contact 7 is the card's own 24 V; a 12 V solenoid must be fed
  externally and only switched by the DO contact.

## Ports 3–5 — digital in, 74HC14 Schmitt inverter

```
DIn_FLD ──[4k7, 1206]──┬──[1k5 ∥ 1k5 = 750R]── GND
  (contact 1..6)       ├── 100n ── GND                  (RC filter, tau = 65 us)
                       ├── 1N5819WS ── +3V3             (clamp)
                       └── 74HC14 nA ──► nY = DIn_N ──► GPIO4.IO[14..31]
```

* **U7 / U8 / U9 74HC14D,653** (Nexperia, LCSC **C5605**, SO-14, **JLC basic**): hex inverting
  Schmitt trigger, **six channels per package**, one package per six-channel port, so three
  packages for the three input ports and none half-used. Run at **3.3 V** off `NVCC_EMC` so its
  output swing matches the GPIO4 bank it drives. Pinning (rev 10 §6.1):
  `1 1A, 2 1Y, 3 2A, 4 2Y, 5 3A, 6 3Y, 7 GND, 8 4Y, 9 4A, 10 5Y, 11 5A, 12 6A… 13 6A, 14 VCC`.
* **It inverts, so firmware inverts back**: a closed field contact reads 0 at the GPIO. The net the
  MCU sees is `DIn_N`, which is what `rt1062_core.DI_PADS` maps.
* **Divider: 4k7 over 750 Ω, k = 0.1376.** The top resistor is **1206** (LCSC **C17936**, JLC basic,
  250 mW) and the bottom is two existing 1k5 0402s in parallel.

**Current — this *is* an IEC 61131-2 Type 1 load now:**

| at | current | top-resistor dissipation |
|---|---|---|
| 15 V (the Type 1 test point) | **2.75 mA** — the spec wants ≥ 2 mA | 35 mW |
| 24 V | 4.40 mA | 91 mW |
| 28.8 V (IEC maximum continuous) | 5.36 mA (clamped) | 135 mW |
| 30 V | 5.62 mA (clamped) | 148 mW, 59 % of the 1206's 250 mW |

The previous divider (100 k over 14.7 k) drew **209 µA**, an order of magnitude short. The price of
compliance is exactly this dissipation: ≥2 mA at 15 V means ≤7.5 kΩ, which means ~150 mW at 30 V
however you divide it up — which is why the top resistor had to leave 0402 and become the card's only
1206 resistor.

**Thresholds — and the one deviation, stated rather than claimed away.** The 74HC14 datasheet gives
no 3.3 V column; interpolating linearly between its 2.0 V and 4.5 V rows over −40…+125 °C gives
VT+ = 1.32 / 1.80 / 2.36 V and VT− = 0.61 / 0.98 / 1.47 V (min / typ / max).

| | field voltage | IEC 61131-2 Type 1 |
|---|---|---|
| typical ON (rising) | **13.1 V** | — (5…15 V is undefined) |
| typical OFF (falling) | **7.1 V** | — (5…15 V is undefined) |
| guaranteed OFF below | **4.37 V** | wants ≤ 5 V ✗ by 0.6 V |
| guaranteed ON above | **17.43 V** | wants ≥ 15 V ✗ by 2.4 V |

Both typical switching points land inside IEC's undefined 5–15 V band, which is where they belong.
The guaranteed corners miss by ~13 % each way, and **they cannot both be met with any divider**: the
74HC14's worst-case threshold ratio at 3.3 V is VT+max / VT−min = 3.85, wider than the Type 1 window
of 15 / 5 = 3.0. A compliant worst case needs a comparator or a dedicated DI front end, not a
Schmitt gate. What the design does guarantee is that **any field supply inside this card's
19.2–30 V range reads ON** (17.43 < 19.2) and that nothing below 4.37 V reads ON.
`test_digital_input_worst_case_window_is_the_documented_deviation` pins all of it, including the
inequality that makes the compliant case impossible — if a future part narrows it, the test fails and
asks for the divider back.

**Clamp.** At 24 V the node sits at 3.30 V, below the Schottky's ~3.6 V conduction knee, so no
channel pumps current into the 3.3 V rail in normal service. At 30 V the node would be 4.13 V, the
**1N5819WS** (LCSC **C191023**) holds it, and ~0.8 mA per channel — under 5 mA for all six — flows
into 3V3, which the board absorbs many times over. The 74HC14 also has its own input clamp diodes
and the datasheet explicitly sanctions driving it above VCC through a series resistor; the external
Schottky is there to take that current first.

**RC filter.** 100 nF against the 647 Ω the node sees gives τ = 65 µs, ≈2.5 kHz — EMI and contact
bounce, not a bandwidth limit for a 24 V input.

## Ports 10–12 — analog in, 4-20 mA

| | channels | silicon |
|---|---|---|
| in | **16** (AI0–AI15 on ports 10, 11, 12) | **on-chip**: 11 on ADC1, 5 on ADC2 |
| out | **6** (AO0–AO5 on port 6) | FlexPWM pads and an LM2904 each — see *4-20 mA outputs* below |

There is no external ADC and no DAC: the input side of this card is the sixteen shunts and the MCU's
own converters, and the output side is six PWM pads and their loop drivers.

### Inputs — shunt straight into the on-chip 12-bit ADC

```
+24V_FIELD (contact 7) ── field transmitter ── AIn (contact 1..6)
                                                 │
                                                 ├── 120 R shunt ── GND
                                                 │
                                       120 R ────┴──── AIn_S ──┬── 4u7 ── GND
                                     (RAS limit)               ├── 1N5819WS ── +3V3
                                                               ├── GND ── 1N5819WS
                                                               └── GPIO_AD_B1_00..15 (ADC pad)
```

The i.MX 8M Nano has **no ADC at all**, which is why the `industrial-io` build needed two
ADS1115IDGSR (LCSC C37593, 16-bit, 4 single-ended channels each) on a bit-banged I²C bus. The
RT1062 has **two 12-bit ADCs**, so the shunt node goes straight to a pad.

**Which pads, and which ADC.** Sixteen channels do **not** fit on ADC1 alone, and sixteen is the
ceiling: these are every ADC-capable pad the board can spare. The pad table for this family is:

| | channel map |
|---|---|
| ADC1 | IN0 = `GPIO_AD_B1_11`; **IN1–IN4 = `GPIO_AD_B0_12..15`**; IN5–IN15 = `GPIO_AD_B1_00..10` |
| ADC2 | IN0–IN4 = `GPIO_AD_B1_11..15`; IN5–IN15 = `GPIO_AD_B1_00..10` |

ADC1's IN1–IN4 are on `GPIO_AD_B0_12..15`, and this board spends three of those on the LPUART1
console (which the boot ROM owns, so it cannot move) and the microSD card detect. That leaves the
sixteen `GPIO_AD_B1` pads, and the only way to use sixteen *distinct* channels on them is the low
eleven on ADC1 (IN5–IN15) and the high five on ADC2 (IN0–IN4) — a channel number exists on both
instances, so what has to be unique is the (instance, channel) pair:

| net | pad | ball | channel | port contact |
|---|---|---|---|---|
| `AI0_S` | `GPIO_AD_B1_07` | K10 | **ADC1_IN12** | 10.1 |
| `AI1_S` | `GPIO_AD_B1_00` | J11 | **ADC1_IN5** | 10.2 |
| `AI2_S` | `GPIO_AD_B1_03` | M12 | **ADC1_IN8** | 10.3 |
| `AI3_S` | `GPIO_AD_B1_14` | G12 | **ADC2_IN3** | 10.4 |
| `AI4_S` | `GPIO_AD_B1_15` | J14 | **ADC2_IN4** | 10.5 |
| `AI5_S` | `GPIO_AD_B1_13` | H11 | **ADC2_IN2** | 10.6 |
| `AI6_S` | `GPIO_AD_B1_12` | H12 | **ADC2_IN1** | 11.1 |
| `AI7_S` | `GPIO_AD_B1_06` | J12 | **ADC1_IN11** | 11.2 |
| `AI8_S` | `GPIO_AD_B1_09` | M13 | **ADC1_IN14** | 11.3 |
| `AI9_S` | `GPIO_AD_B1_05` | K12 | **ADC1_IN10** | 11.4 |
| `AI10_S` | `GPIO_AD_B1_08` | H13 | **ADC1_IN13** | 11.5 |
| `AI11_S` | `GPIO_AD_B1_10` | L13 | **ADC1_IN15** | 11.6 |
| `AI12_S` | `GPIO_AD_B1_04` | L12 | **ADC1_IN9** | 12.1 |
| `AI13_S` | `GPIO_AD_B1_02` | L11 | **ADC1_IN7** | 12.2 |
| `AI14_S` | `GPIO_AD_B1_01` | K11 | **ADC1_IN6** | 12.3 |
| `AI15_S` | `GPIO_AD_B1_11` | J13 | **ADC2_IN0** | 12.4 |

The channel index follows the port contact, not the pad number: `fieldmap.assign` matches the
sixteen pads to the sixteen contacts for shortest copper, so firmware must take the (instance,
channel) pair per `AIn` from this table or from [rt1062-pinmap.md](rt1062-pinmap.md), never from
*n*.

Both instances are the same converter and share the one `VDDA_ADC_3P3` ball, so using two costs
nothing and buys two independent sequencers — eleven channels sampled on one and five on the other,
concurrently. Getting to sixteen cost the `GPIO_AD_B1` bank its other jobs: the two RS-422 ports
moved from LPUART3/LPUART2 to LPUART4/LPUART5 on `GPIO_B1` spares (and LPI2C1, whose other pads
are ADC inputs, is on `GPIO_SD_B1_04/05` for the Qwiic bus). An ADC input here is **not** an IOMUXC ALT function: the pad is muxed to its plain
GPIO (ALT5) and the analog path is always present, which is what NXP's own
`driver_examples/adc/polling/pin_mux.c` does and what the ALT column of docs/rt1062-pinmap.md
records.

> **This corrects what this repo used to say.** The old reserved-pad table extrapolated the
> `GPIO_AD_B1_n = ADC1_IN(5+n)` rule past n = 11 and called `GPIO_AD_B1_12..15` "ADC1_IN1..IN4".
> They are **ADC2_IN1..IN4**. Source: NuttX `arch/arm/src/imxrt/hardware/rt106x/imxrt106x_pinmux.h`
> (this exact family), which agrees with every one of the six channels the MCUXpresso SDK examples
> pin down and with `~/src/middleware/board-pins/src/imxrt/evkb.rs`. Still not an NXP table —
> recorded in *Open items*.

**Scaling.** 120 Ω shunt, unchanged, because it is already a BOM line and nothing nearer 155 Ω is:
4-20 mA → **0.48–2.40 V** against VREFH = VDDA = `VDDA_ADC_3P3` = 3.3 V. That is 73 % of full scale,
and the headroom reads an over-range to **27.5 mA** — comfortably past NAMUR NE 43's 23 mA
out-of-range band, and 0 mA (a cut loop) reads 0 V.

**Resolution, honestly, in mA.** The code width is 3.3 V / 4096 = 805.7 µV = **6.71 µA**, but that
is not the resolution. The datasheet's ENOB for 12-bit mode with 32× hardware averaging is
**10.1 bits minimum, 10.7 typical** (IMXRT1060CEC Table 55), so:

| | ADS1115 (was) | on-chip ADC (is) |
|---|---|---|
| nominal LSB | 125 µV = **1.04 µA** | 805.7 µV = 6.71 µA |
| at datasheet ENOB | — (16-bit, noise-free code dominated) | **25.1 µA** min, 16.5 µA typ |
| as % of the 16 mA span | 0.0065 % | **0.157 %** min, 0.103 % typ |
| reference | internal, ±0.05 % typ | **VDDA = the 3.3 V buck output** |

So this is roughly **24× coarser** than the part it replaces, and still better than 0.2 % of span —
which is finer than the 1 % shunt resistor in front of it. The real loss is not resolution but
**absolute accuracy**: VREFH *is* the switching regulator's output, nominally 3.3226 V and good to
about ±3 % over reference tolerance and divider tolerance, so the gain error of every channel tracks
the rail rather than a reference. A board that needs an absolute 4-20 mA reading has to be
calibrated — store a per-board gain and offset, or measure the rail against a known voltage. The
ADS1115 did not need that. `tests/test_industrial.py::test_the_twelve_bit_resolution_is_stated_in_milliamps`
holds every number in this table.

**Why the series resistor is 120 Ω and not 4k7.** IMXRT1060CEC **Table 54** caps the analog source
resistance at **RAS = 1 kΩ** for 12-bit mode at the fastest sample setting (Tsamp 150 ns, ADLSMP=0
ADSTS=10 ADHSC=1); higher RAS is legal only with a longer sample time, off a chart in the reference
manual. The ADS1115's 4k7 would have made the sample-time setting a board constraint. 120 Ω — in
series with the 120 Ω shunt, so 240 Ω at worst with the loop open — meets RAS at **every** setting.
The sampling capacitor is 2 pF max (Table 54) against a 4.7 µF filter, i.e. 1000:1, so charge
sharing is not an error term either.

**The filter moved with it.** 120 Ω × 4.7 µF = 564 µs, **282 Hz**, where the ADS1115's 4k7 × 100 nF
gave 339 Hz — so the anti-alias behaviour is preserved, not traded away. Both values are existing
BOM lines, and the part count per channel is unchanged (2 resistors, 1 capacitor, 2 clamp diodes).
Caveat: 4.7 µF in 0402 is a high-density X5R with a real DC-bias coefficient, so the effective
capacitance at 0.5–2.4 V may be ~30 % low and the corner correspondingly ~400 Hz. That only affects
settling time (~3 ms to 0.1 %), which a 4-20 mA loop does not care about.

**Clamps.** Two 1N5819WS per channel, to +3V3 and from GND, unchanged. The 4k7 used to limit fault
current into the pad as well; at 120 Ω it no longer does, but the dominant fault limit was always
the 120 Ω shunt itself — 24 V on an `AIn` contact puts 200 mA through it either way, which is
*Open items* #9 and was never the series resistor's job.

## 4-20 mA outputs: filtered PWM, an LM2904 and an 8.6 V rail

Six outputs, AO0–AO5 on **port 6**, back on parts JLC does not charge a feeder fee for. They were
an MCP4728 DAC and a TLV9302 op-amp, both extended, and went away in the half-extended rework
(docs/economy-bom.md "What was removed"). They are back at the owner's request ("replace DAC and op
amp with basic or promotional") as a new circuit. **It has not been built, simulated or measured**:
every number below is arithmetic from datasheet limits (`design/ao_pwm.py`, held by
`tests/test_industrial.py`).

```
                                     AO_VCC 8.0 V
FlexPWM pad ─┬─ 1k5 ─ A ─ 1k5 ─ SET ─┤+ LM2904 ├─ OUT ─ 1k5 ─ gate  HL2310A ─ drain = AOn (port 6 contact)
          100k      │        │       │-         │ 100n            source = SNS ─┬─ 120R ─ GND
            │      1u       1u       └─ SNS ────┴─────────────────────────────┴─ 120R ─ GND
           GND      │        │
                   GND      GND
```

| part | LCSC | JLC class (live, 2026-12-14) | why |
|---|---|---|---|
| LM2904DR2G × 3 | C18229 | **preferred** | dual op-amp; the LM358 die in the −40…+105 °C grade |
| CJ431 × 1 | C3113 | **basic** | the shunt regulator that makes the op-amps' 8.6 V rail |
| 4k7 1206, 1k5, 1u, 100k, 120R, 10k, 100n | existing lines | basic | everything else is more of what the card already has |

**The DAC.** No DAC is basic or preferred: a sweep of all 1 586 parts JLC lists in those two classes
(351 basic, 1 235 preferred) found none, and no digital potentiometer either. MCP4725, MCP4728,
MCP4822, MCP4921, DAC5571/8571, DAC7311, AD5693, MAX5216, MCP41010 are all extended. The RT1062 has
no DAC on chip. The setpoint is therefore the **duty cycle of a FlexPWM pad**, averaged by two RC
stages. An R-2R ladder on GPIO was not taken: it needs matched 20 kΩ parts that are not in the BOM,
and ten GPIOs a channel.

**The pads.** Six free pads carry FlexPWM: `GPIO_EMC_33/34` (FLEXPWM3 module 2, A/B), `GPIO_EMC_38/39`
(FLEXPWM1 module 3) and `GPIO_AD_B0_00/01` (FLEXPWM2 module 3). Each A/B pair shares one submodule
counter and the three pairs are independent timebases. This took every PWM-capable pad the pin map
had left (`design/rt1062_core.py` `AO_PWM`); six pads remain spare, none of them PWM. Which pad drives which port-6 contact is
`fieldmap.assign`'s answer, like the other groups.

### Resolution

12-bit PWM: 150 MHz IPG clock / 4096 counts = **36.6 kHz**. The setpoint is 3.324 V × duty, and the
loop current is the setpoint over the 60 Ω sense (2 × 120 Ω):

| quantity | value |
|---|---|
| one PWM code | 3.324 V / 4096 = 0.812 mV = **13.5 µA** |
| duty at 4 / 20 / 22 mA | 7.2 % / 36.1 % / 39.7 % |
| codes across 4–20 mA | 16 mA / 13.5 µA = **1 183 = 10.2 bits** (target: 10 bits) |
| setpoint needed at the over-range | 1.32 V; the op-amp reaches V+ − 1.7 V = 6.3 V |

The target is met with 15 % to spare, not by much. Only 36 % of the PWM range is used, because the
sense resistor was sized for the MCP4728's 2.048 V reference; a larger sense resistor would use more
of it and cost compliance. A fractional-edge PWM (FlexPWM FRACVAL, five more bits) is available to
firmware and not relied on here.

### The filter: ripple and settling

Two RC stages, 1k5 + 1u each (X5R, derated for DC bias and tolerance in the ripple figure, taken at
nominal + 20 % in the settling figure). Poles at **40.5 Hz and 278 Hz** (loaded cascade).

| | value | against |
|---|---|---|
| ripple at the setpoint, worst case | **0.069 mV pp** (fundamental of a 50 % square wave through the smallest capacitors) | 0.81 mV per code: 0.08 LSB |
| settling, 0 → 20 mA, to half a 12-bit LSB | **38 ms** | to half a 10-bit LSB: 32 ms |
| bias current through the two 1k5 | 250 nA max × 3 kΩ = 0.75 mV = 12.5 µA | LM2904 input bias, max |

Single-stage was rejected: at 4u7 a single 1k5 stage leaves about 6 mV of ripple, seven LSB. 4u7 in
two stages settles to half a 12-bit LSB in 181 ms with 0.008 mV of ripple; 1u was chosen because 38 ms
is a more useful process output and the ripple is already a tenth of a code. The 100k pull-down at
each pad costs 0.05 % (the driver's ~50 Ω against 100k) and makes the setpoint 0 mA until firmware
configures the pad (the pad is high impedance, with a keeper, out of reset).

### Accuracy, uncalibrated and calibrated

| source | size | in current |
|---|---|---|
| gain: the PWM swings 0 to the 3V3 rail (3.324 V ±3 %) and the sense is two 1 % resistors | ±4 % of the setting | 0.4 mA at 10 mA |
| LM2904 input offset (25 °C / over temperature) | 7 mV / 10 mV through 60 Ω | 117 µA / 167 µA = 0.73 % / 1.04 % of the 16 mA span |
| input bias × filter resistance | 12.5 µA | 0.08 % of span |
| **worst case, uncalibrated, 12 mA** | 0.66 mA | 4.1 % of span; **8.5 % of the reading at 4 mA** |

That is not an output anyone would ship uncalibrated, and the MCP4728 it replaces, with its own 2.048 V reference, was better on gain. **A two-point calibration per channel at commissioning** removes gain and
offset: the offset trim is 12 codes at 10 mV, inside the PWM's resolution (13.5 µA a code), and the gain
trim is a multiplier on the duty. What calibration does not remove is drift:

* LM2904 offset drift 7 µV/°C: over a 65 K excursion 0.46 mV = **7.6 µA, 0.05 % of span**.
* The 3V3 rail's own variation with temperature and load. The PWM is referenced to it, so a calibration
  done at one rail voltage is wrong by the rail's change; the rail's temperature behaviour is **not
  quantified here** and is bounded only by the ±3 % design tolerance. If that matters, the sixteen
  4-20 mA *inputs* are ratiometric to the same rail (the ADC reference is `VDDA_ADC_3P3`, the same
  net), so an output looped back into an input at commissioning measures the current independently of
  the rail; or a second calibration point per temperature.
* Resistor tolerance and temperature coefficient of the 60 Ω sense (two 1 % parts).

### Why the op-amps are on an 8.6 V rail and not on the field rail

The LM358 and LM2904 are 3–32 V parts with an **absolute maximum of 32 V**. The field rail runs to
30 V in service (IEC 61131-2) and its SMBJ33CA TVS does not conduct until 36.7 V, so there is a
32–36.7 V band in which nothing protects them, and no TVS fits between a 30 V working rail and a 32 V
limit (this was the objection that removed the outputs the first time). So they do not run from it:

* **AO_REG**: a CJ431 (2.5 V ±1 % reference, 1 mA minimum cathode current, 36 V, 100 mA) set by
  10k + 1k5 over 4k7 to 2.5 × (1 + 11.5/4.7) = **8.64 V** (8.36–8.92 V over reference and resistor
  tolerance), fed from `P24V_FIELD` through four 4k7 1206 in parallel (1.175 kΩ).
* **AO_VCC**: AO_REG through 120 Ω, with 1u and 3 × 100n on it. A TL431-class part is not stable with
  capacitance straight on its cathode; the 120 Ω isolates it. The op-amps see 8.0 V.

| | 19.2 V in | 24 V | 30 V | 53.3 V (TVS clamp) |
|---|---|---|---|---|
| current from the field rail | 9.0 mA | 13.1 mA | 18.2 mA | 38 mA |
| into the CJ431 (op-amps at their worst, 1.4 mA each) | 4.3 mA (min 1.0) | 8.4 mA | 13.5 mA | ≈ 33 mA (max 100) |
| each 4k7 1206 | | 50 mW | 97 mW | (a surge, microseconds) |
| CJ431 | | 82 mW | 126 mW | |

The CJ431 therefore keeps its minimum current at the lowest rail with the worst reference, and
nothing is over a rating at the top; the op-amp's 32 V limit is never approached because the supply
cannot exceed about 9 V whatever the field rail does. The CJ431's range is −25…+85 °C (JLC listing),
narrower than the LM2904's. The 24 V budget (docs/backplane.md) grows by the rail's 18 mA.

**Headroom.** The gate needs 3.33 V at 22 mA (1.32 V of sense plus the HL2310A's 2.0 V maximum
Vgs(th)); the LM2904 output reaches V+ − 1.7 V = 6.3 V. That is why the 2 × 10k gate divider the 30 V
version needed (to keep an open loop inside the FET's ±20 V Vgs limit) is gone: an open loop drives
the gate to the rail, 8.7 V at most. A 1k5 stopper sits between the op-amp and the gate, and the 120 R + 100n
from the output to the sense node is the loop compensation. **Loop stability is modelled in
docs/4-20ma.md (>= 46 deg over the swept Ro / GBW / Ciss corners; Ro and GBW are assumptions, nothing is measured).** Input
common mode is 0 to V+ − 1.7 V, so ground sensing works; the inputs never exceed 1.4 V.

**Compliance** is unchanged from the 30 V version: 20 mA into 500 Ω leaves 8 V across the FET at the
IEC 61131-2 minimum rail; the worst-case loop at the full 20 mA is 875 Ω; a shorted loop puts 0.58 W in
the SOT-23 (`tests/test_industrial.py::test_the_loop_reaches_20ma_into_500_ohms_with_margin`).

**Not safe by hardware:** the setpoint is not limited. A PWM stuck at 100 % commands 3.3 V / 60 Ω =
55 mA. Firmware must clamp the duty at 40 % (22 mA); the pull-down only covers reset.

## I²C — two hardware LPI2C buses

| bus | pads | ALT | pull-ups | what is on it |
|---|---|---|---|---|
| backplane SMBus | `GPIO_EMC_12` SMBCLK, `GPIO_EMC_11` SMBDAT | ALT2 LPI2C4 | 4k7 to 3V3 | the backplane (DIN 41612) |
| Qwiic | `GPIO_SD_B1_04` QWIIC_SCL, `GPIO_SD_B1_05` QWIIC_SDA | ALT2 LPI2C1 | 4k7 to 3V3 | J4, the Qwiic / STEMMA QT connector |

**There is no field I²C bus.** `FIO_SCL` / `FIO_SDA` (LPI2C1 on the same two pads) existed only to
reach the MCP4728 DACs; the 4-20 mA outputs are a filtered PWM setpoint now (*4-20 mA outputs*), and
the pads carry the user-facing Qwiic bus instead. J4 is a different bus from the backplane SMBus on
purpose: a hot-plugged sensor must not be able to hang the backplane management bus. The other
LPI2C1 pads, `GPIO_AD_B1_00/01`, are ADC inputs, which is why the SD_B1 alternates are the ones used.

On the i.MX 8M Nano variant all four of the SoC's hardware I²C instances shared one `NVCC_I2C`
supply that had to stay at 1.8 V for the PCA9450 PMIC, so its 3.3 V buses were bit-banged on GPIO
with Linux `i2c-gpio` — about 100 kHz, no DMA, and an open question about the PMIC's SCL/SDA
absolute maximum. The RT1062 has four LPI2Cs and **one 3.3 V I/O domain** (`NVCC_GPIO` 3.0–3.6 V,
`NVCC_EMC`/`SD0`/`SD1` in their 3.3 V mode), so the backplane bus is a real peripheral: 400 kHz,
DMA, clock stretching and SMBus timeout, with zero level translators and zero BOM lines.
`tests/test_industrial.py::test_the_backplane_bus_is_native_i2c` checks the pads carry the LPI2C4
functions rather than plain GPIO.

The LPI2C3 pair this section used to list as a reserved third bus (`GPIO_EMC_21` / `GPIO_EMC_22`)
is not available: both pads are digital inputs (`rt1062_core.DI_PADS`). A third bus would have to
come from `GPIO_B0_04/05` (LPI2C2), which are boot straps.

## CAN pad reservation, after the fact

| function | pad | ball | ALT | state |
|---|---|---|---|---|
| FLEXCAN1_TX / RX | `GPIO_B0_02` / `GPIO_B0_03` | E8 / D8 | ALT2 | **wired** to U18 |
| FLEXCAN2_TX / RX | `GPIO_AD_B0_02` / `GPIO_AD_B0_03` | M11 / G11 | ALT0 | **wired** to U19 |
| FLEXCAN3_TX / RX (CAN-FD) | `GPIO_EMC_36` / `GPIO_EMC_37` | C3 / E4 | ALT9 | reserved, unconnected |

## Pad allocation

The full table is generated into **docs/rt1062-pinmap.md**; this is the field-I/O slice of it. 52
channels take a pad each, and with the buses, housekeeping and the rest of the card the generated
map leaves **6 of the 124 IOMUXC pads spare** (14 while the 4-20 mA outputs were removed). The rows below show the first two and last two channels of each group; the channel
↔ pad order inside a group is `fieldmap.assign`'s matching, so it is not sequential.

**The EMC bank is now the digital-channel bank, and nothing else.** All 30 discrete channels live
there, i.e. entirely within `GPIO4`, so each direction is **one masked access to one 32-bit
register** — `GPIO4` mask `0x000027FF` for the twelve outputs and `0xFFFFC000` for the eighteen
inputs. `GPIO_EMC_11/12` sit in the middle of the bank carrying the backplane SMBus, which is why
the output field is not contiguous: LPI2C4 has no other pads on this package except
`GPIO_AD_B0_12/13`, and the boot ROM owns those for the serial downloader. The eighteen inputs get
the contiguous field.

Everything the channels displaced moved to the `GPIO_B0` / `GPIO_B1` / `GPIO_SD_B1` / `GPIO_AD_B0`
spares — including both CAN buses, which started this merge on the reserved `GPIO_EMC_17/18` and
`09/10` and now sit on their `FLEXCAN1`/`FLEXCAN2` alternates.

**digital out, GPIO4_IO[10:0] + IO13**

| net | pad | ball | ALT / function |
|---|---|---|---|
| `DO0_G` | `GPIO_EMC_06` | H5 | ALT5 GPIO4_IO06 |
| `DO1_G` | `GPIO_EMC_09` | C2 | ALT5 GPIO4_IO09 |
| … | … | … | … |
| `DO10_G` | `GPIO_EMC_02` | F4 | ALT5 GPIO4_IO02 |
| `DO11_G` | `GPIO_EMC_00` | E3 | ALT5 GPIO4_IO00 |

**digital in, GPIO4_IO[31:14]**

| net | pad | ball | ALT / function |
|---|---|---|---|
| `DI0_N` | `GPIO_EMC_15` | B1 | ALT5 GPIO4_IO15 |
| `DI1_N` | `GPIO_EMC_21` | C1 | ALT5 GPIO4_IO21 |
| … | … | … | … |
| `DI16_N` | `GPIO_EMC_26` | B3 | ALT5 GPIO4_IO26 |
| `DI17_N` | `GPIO_EMC_31` | C5 | ALT5 GPIO4_IO31 |

**4-20 mA in, every GPIO_AD_B1 pad**

| net | pad | ball | ALT / function |
|---|---|---|---|
| `AI0_S` | `GPIO_AD_B1_07` | K10 | ALT5 GPIO1_IO23 |
| `AI1_S` | `GPIO_AD_B1_00` | J11 | ALT5 GPIO1_IO16 |
| … | … | … | … |
| `AI14_S` | `GPIO_AD_B1_01` | K11 | ALT5 GPIO1_IO17 |
| `AI15_S` | `GPIO_AD_B1_11` | J13 | ALT5 GPIO1_IO27 |

**4-20 mA out, the six FlexPWM pads**

| net | pad | ball | ALT / function |
|---|---|---|---|
| `AO0_PWM` | `GPIO_AD_B0_00` | M14 | ALT0 FLEXPWM2_PWMA03 |
| `AO1_PWM` | `GPIO_AD_B0_01` | H10 | ALT0 FLEXPWM2_PWMB03 |
| `AO2_PWM` | `GPIO_EMC_38` | D6 | ALT1 FLEXPWM1_PWMA03 |
| `AO3_PWM` | `GPIO_EMC_39` | B7 | ALT1 FLEXPWM1_PWMB03 |
| `AO4_PWM` | `GPIO_EMC_33` | C4 | ALT1 FLEXPWM3_PWMA02 |
| `AO5_PWM` | `GPIO_EMC_34` | D4 | ALT1 FLEXPWM3_PWMB02 |

**buses and housekeeping**

| net | pad | ball | ALT / function |
|---|---|---|---|
| `SMBCLK` | `GPIO_EMC_12` | H1 | ALT2 LPI2C4_SCL |
| `SMBDAT` | `GPIO_EMC_11` | G3 | ALT2 LPI2C4_SDA |
| `SMBALERT_N` | `GPIO_SD_B1_03` | M4 | ALT5 GPIO3_IO03 |
| `QWIIC_SCL` | `GPIO_SD_B1_04` | P2 | ALT2 LPI2C1_SCL |
| `QWIIC_SDA` | `GPIO_SD_B1_05` | N3 | ALT2 LPI2C1_SDA |
| `RS422A_TXD` | `GPIO_B1_00` | A11 | ALT2 LPUART4_TX |
| `RS422A_RXD` | `GPIO_B1_01` | B11 | ALT2 LPUART4_RX |
| `RS422B_TXD` | `GPIO_B1_12` | D13 | ALT1 LPUART5_TX |
| `RS422B_RXD` | `GPIO_B1_13` | D14 | ALT1 LPUART5_RX |
| `CAN1_TX` | `GPIO_B0_02` | E8 | ALT2 FLEXCAN1_TX |
| `CAN1_RX` | `GPIO_B0_03` | D8 | ALT2 FLEXCAN1_RX |
| `CAN2_TX` | `GPIO_AD_B0_02` | M11 | ALT0 FLEXCAN2_TX |
| `CAN2_RX` | `GPIO_AD_B0_03` | G11 | ALT0 FLEXCAN2_RX |
| `ANDON_R` | `GPIO_B0_00` | D7 | ALT5 GPIO2_IO00 |
| `ANDON_Y` | `GPIO_B0_01` | E7 | ALT5 GPIO2_IO01 |
| `ANDON_G` | `GPIO_B1_02` | C11 | ALT5 GPIO2_IO18 |
| `ANDON_W` | `GPIO_B1_03` | D11 | ALT5 GPIO2_IO19 |
| `BID0` | `GPIO_SD_B1_00` | L5 | ALT5 GPIO3_IO00 |
| `BID1` | `GPIO_SD_B1_01` | M5 | ALT5 GPIO3_IO01 |
| `BID2` | `GPIO_SD_B1_02` | M3 | ALT5 GPIO3_IO02 |

**What is left.** Six spare pads: `GPIO_EMC_32` and `GPIO_EMC_35`, `GPIO_B1_14/15`, `GPIO_AD_B0_15`
and `GPIO_AD_B0_11` (JTAG_TRSTB), which must stay unconnected — so **five are usable**. The four
the 4-20 mA outputs' removal had given back are spent again: `GPIO_AD_B0_00/01` and
`GPIO_EMC_33/34/38/39` are the six PWM setpoints, and `GPIO_SD_B1_04/05` the Qwiic bus.
`GPIO_EMC_36/37` are still reserved for the CAN-FD-capable FlexCAN3. The i.MX 8M Nano variant had to spread six
outputs and six inputs over the NAND bank re-levelled from 1.8 V to 3.3 V *and* bit-bang its I²C
buses; here one 42-pad bank holds thirty channels and every bus is a hardware peripheral.

`tests/test_industrial.py::test_field_io_pin_allocation_is_complete_and_unique` asserts every net
above has exactly one pad and no pad carries two nets;
`tests/test_rt1062.py::test_no_pad_is_used_twice` covers the whole package.

## Debug and console access

Nothing here is a part: no connector sits on the card for debug or console, so none of it is a BOM
line or a CPL row.

### Console (LPUART1, also the ROM serial downloader)

| access | where | nets | notes |
|---|---|---|---|
| **test pads** | TP16 / TP17, with GND on TP15 and 3V3 on TP9 (one 3 mm cluster) | `CONSOLE_TXD` GPIO_AD_B0_12 / `CONSOLE_RXD` GPIO_AD_B0_13, 3.3 V logic | the JST-SH console header's four pins, as pads; both lines keep a 10k pull-up to 3V3 (a floating RX reads as a start bit) |
| **ROM serial downloader** | the same two pads (HDG Table 8) | | with BOOT_MODE set for serial download; USB-C J2 reaches the same ROM loader, which is the normal way to program a blank card |
| RJ45 | **not provided** | | see below |

**Why the console is not on a spare RJ45 port.** The request allowed either. The pin convention
would allow it: every port carries +24 V on contact 7 and GND on contact 8, so contacts 1-6 of the
the spare port 7 are free signals. It was not done because (1) a bare 3.3 V UART on a field connector,
one contact from +24 V on every cable, is one miswired patch cord from putting 24 V on the MCU;
the AI/DI front end (120 R + two 1N5819WS clamps) would be needed on both lines, and a UART at
115 200 baud through 120 R and clamps is fine but it is six more parts and two more nets crossing
the card, from the middle of the board to the front edge, for a function the pads already serve;
and (2) the console is a bring-up tool, used with the lid off, and the pogo footprint below already
brings 3V3, GND and reset to a probe. (A third reason, that the placer kept port 12 empty to leave
the guard lane free, no longer holds: the spare port is 7 now and `fieldmap.GROUP_PORTS` fills
12.) If a field-reachable console is wanted, put TXD/RXD on port 7 contacts 1-2 behind that front end.

### SWD / JTAG pogo footprint J5 (Tag-Connect TC2050-IDC-NL)

Ten copper pads at 1.27 mm and three 0.99 mm alignment holes (`footprint.TC2050`; 12.4 x 6.7 mm
plug-head courtyard; no solder paste; no foreign copper within 0.508 mm of a pad, held by
`board.PAD_KEEPOUT`), on F.Cu at the right edge at (93, 15.5), long axis along the edge. The pad
numbers are the ARM Cortex Debug 10-pin numbers, because the cable wires pad n to IDC pin n:

| pad | ARM name | net | MCU pad | note |
|---|---|---|---|---|
| 1 | VTref | `VDD_3V3` | | NVCC_GPIO is 3.3 V, so SWD is 3.3 V logic |
| 2 | SWDIO / TMS | `SWDIO` | GPIO_AD_B0_06, ALT0 JTAG_TMS | |
| 3 | GND | `GND` | | |
| 4 | SWCLK / TCK | `SWCLK` | GPIO_AD_B0_07, ALT0 JTAG_TCK | |
| 5 | GND | `GND` | | |
| 6 | SWO / TDO | open | JTAG_TDO = GPIO_AD_B0_10 | **not wired**: that pad is `PHY_INT_B` |
| 7 | key | open | | the cable's key position; copper, unwired |
| 8 | TDI | open | JTAG_TDI = GPIO_AD_B0_09 | **not wired**: that pad is `PHY_RST_B` |
| 9 | GNDDetect | `GND` | | |
| 10 | nRESET | `POR_B` | | the RT1062's power-on-reset input |

SWO and TDI are open because the RT1062's TDO/TDI pads are given to the KSZ8081's INTRP and RESET
lines so the MIMXRT1050-EVKB firmware profile ports unchanged. SWD (two wires) is the RT1060's
default debug port, so the only thing lost is SWO trace; moving the PHY lines would be a firmware
change. `tests/test_industrial.py::test_the_pogo_footprint_wires_the_arm_10_pin_swd_pinout` pins the
table; `tests/test_pcb.py` checks every pad is netted or declared open, the placement, and the
0.508 mm clearance on the generated board. Tag-Connect's cable does not connect pins 5 and 9 on
the plain TC2050-IDC-050 (the "-ALL" variant does); the card puts GND on both anyway.

### Qwiic / STEMMA QT connector J4

JST SM04B-SRSS-TB (C160404), side entry, right edge at (95, 56), cable leaving the right edge.
Pin order is SparkFun's: 1 GND, 2 3V3, 3 SDA, 4 SCL. LPI2C1 (above); 4k7 pull-ups; the second
SRV05-4 array (one channel per line, rail pin on 3V3) as ESD protection, the same array and
mechanism the USB data lines use. **3V3 budget:** the supply goes through F2, a 0R position like F1
on the 24 V side (fit a PTC or fuse to turn it into a limit) and 1u at the connector; the Qwiic
cable's own conservative figure is 226 mA (SparkFun), on top of the card's 0.7 A design point:
0.93 A on a 3 A regulator (31 %), under the half-rating SparkFun's FAQ recommends and inside the
inductor's limit (docs/economy-bom.md "One inductor").

## Andon stack

Four 0805 LEDs on F.Cu, now in the 6 mm strip right of the field block (`board.REF_ANCHOR` D2–D5),
each GPIO-sunk (active low) through **120 Ω from 3V3**:

| ref | LCSC | MPN | colour | Vf | I at 120 Ω |
|---|---|---|---|---|---|
| D2 | C84256 | **NCD0805R1** (NationStar) | red, 630 nm | 1.6–2.6 V | ~10 mA |
| D3 | C2296 | **KT-0805Y** (KENTO) | yellow, 596 nm | 2.0–2.2 V | ~10 mA |
| D4 | C2297 | **KT-0805G** (KENTO) | green, 525 nm | 2.6–3.1 V | ~4 mA |
| D5 | C34499 | **KT-0805W** (KENTO) | white | 2.6–3.2 V | ~3 mA |

All four are **JLC Basic**; together with C2290 (KT-0603W) and C2286 (KT-0603R) they are the *only*
LEDs in the Basic library, and there is **no Basic green or yellow in 0603** — which is why the stack
is 0805. D1 (KT-0603R, C2286) is retained as the 3V3 power-on indicator, and **D5 (white) doubles as
the user/heartbeat LED**.

Green and white run at 3–4 mA because their Vf is close to 3.3 V. At 350–430 mcd these are clearly
visible indicators; if more brightness is wanted, use the 24 V discrete outputs to run a real stack
light (there is no 5 V rail on this variant to boost them from).

**Note the LCSC-to-MPN traps** — the EasyEDA symbol titles differ from the real part numbers
(C84256 is titled `FC-2012HRK-620D`, C2296 `17-21SUYC/TR8`, C2297 `0805G (Green)`,
C34499 `whiteLEDSMD`). The BOM carries the real MPNs.

## Open items / assumptions

1. **Eleven of twelve ports are populated; port 7 carries +24 V and GND but no signals**, and two
   contacts of port 12 are dead — the 16-pad ADC ceiling. Port 7 is where the routing search in
   *Port allocation* left the gap. Which group sits where comes from that search, not from the order
   the brief listed the groups in, and the map differs from the one this branch carried while the
   outputs were off the card — a harness made for that intermediate map does not fit.
2. **The footprint is generated from a drawing, not from a vendor library.** Every dimension in
   `tools/gen/footprint.RJ45_2X6` is transcribed from GLG-WL-209 and pinned by `tests/test_gen.py`,
   but **nothing has been checked against a physical part**. Print it 1:1 and offer the connector to
   it before committing a panel — in particular the asymmetric shield-tab depths, which are the one
   feature a mirrored transcription would hide.
3. **LCSC stock on C2942265 is thin** (~84 at the time of writing) and it is an Extended part. One
   per board, so a build of any size needs it ordered ahead.
4. **8P8C contact rating assumed 1.5 A.** The drawing gives the contact material (C5210, 0.35 × 0.44)
   but no current rating; 1.5 A is the usual 8P8C figure.
5. **The 4-20 mA loops, inputs and outputs, share the +24 V conductor**, a direct consequence of the common supply pin
   (see *Pinout*). Use screened cable or one port per loop for long runs.
6. **The CAN pair TVS does not cover the transceiver's −4 V DC bus rating.** No TVS does; with no
   isolation on this card, the field GND must be common.
6b. **These are classic CAN buses, not CAN FD.** FlexCAN1 and FlexCAN2 are 2.0B-only on this part;
   FlexCAN3 is the FD instance and is reserved but unwired. The `industrial-io` build's MCP2518FD
   did FD at 8 Mbit/s. Moving a bus to FlexCAN3 is a two-line pin-map change, not a BOM change.
6c. **CAN has not been clocked, enumerated or driven.** FlexCAN bit timing from the 24 MHz crystal
   has not been computed for any bit rate, and nothing has been built or probed.
7. **Digital inputs are Type 1 on current but not on worst-case thresholds** (see *Port 4*). The
   typical switching points are inside IEC's undefined band; the guaranteed corners miss by ~13 %.
8. **HL2310A Rds(on) at Vgs = 3.3 V is not published.** Only the 4.5 V figure (125 mΩ max) is. With
   Vgs(th) max 2.0 V there is 1.3 V of overdrive; budget 150–200 mΩ. IRLML0060TRPbF (C67274),
   60 V / 2.7 A / 116 mΩ, is the pin-compatible, better-documented Extended alternative.
9. **No series protection on the 4-20 mA shunts.** 24 V applied directly to an `AIn` contact puts
   200 mA through the 120 Ω shunt (4.8 W). Add a PTC, a higher-wattage shunt or a series limit if the
   installation can do that.
10. **Analog accuracy is not budgeted end to end.** The 1 % shunts, the ADC's own error and the
    inputs' dependence on the 3.3 V rail as their reference have not been combined into a total
    error figure, and **nothing is calibrated**. The inputs need per-board calibration. (The output
    chain is budgeted separately in *4-20 mA outputs*, uncalibrated and calibrated; that is arithmetic,
    not a measurement.)
11. **RS-422 is point-to-point only** (no driver enable). Multi-drop 4-wire needs SN65HVD34DR
    (C2878579, SOIC-14, DE + /RE) instead; note its pin 13 = VCC where SP3491/MAX3491 have NC.
12. **The ADC channel map is not from an NXP table.** `design/rt1062_core.ADC_PADS` follows NuttX's
    RT106x pad header, cross-checked against six channels the MCUXpresso SDK examples pin down and
    against the owner's `board-pins` crate. Three sources agree and it only affects firmware, not
    the netlist — any `GPIO_AD_B1_*` pad is an ADC input on this part — but the *channel number*
    per pad has not been read out of IMXRT1060RM.
13. **PSM712 is mislabelled "unidirectional" in JLC's database.** It is a 3-pin asymmetrical array;
    trust the ProTek datasheet.
14. **No galvanic isolation anywhere.** Field GND is board GND is backplane GND. Acceptable inside
    one cabinet; not across cabinets, and not with runs that can carry ground-potential differences.
15. **`c3499` → C34499 is an assumption.** The requested number does not exist at LCSC; C34499 is
    KT-0805W, the white member of the same KENTO 0805 family as the confirmed yellow and green.
    *Confirm before ordering.*
16. **The AO sink FET's short-loop dissipation is arithmetic.** A shorted loop puts 0.58 W in the
    HL2310A's SOT-23 (*4-20 mA outputs*, Compliance); nothing has been built, so no thermal
    measurement backs it.
17. **The 4-20 mA inputs are 12-bit on the 3.3 V rail, not 16-bit on a reference.** Resolution
    0.157 % of span worst case (was 0.0065 %), and the gain error of every channel is the buck's
    output error because VREFH = VDDA. **Nothing is calibrated** — see #10. A board that needs an
    absolute reading must store a per-board gain and offset.
18. **The Ethernet magjack is gone and nothing replaces it.** The HR911130A (C54408) was removed and
    the PHY's two MDI pairs, the magjack's two centre taps and the PHY's two LED outputs end on
    unpopulated DNP pads TP1…TP8. The card therefore has an **Ethernet PHY and no Ethernet port**:
    no magnetics, no Bob-Smith network, no termination, and the `Eth` netclass's 100 Ω pair geometry
    is not carried through to the pads. Deciding where Ethernet leaves the board — a magjack on a
    later revision, or two pairs on a wider backplane connector — is deferred, not resolved.
19. **The debug and console headers are gone and the pads have never been probed.** SWD is the
    pogo footprint J5 and the console is TP16/TP17 (*Debug and console access*); the Qwiic connector
    took the console header's slot. They are the right nets at 3.3 V on paper; no probe has been
    clipped to them and no Tag-Connect cable has been seated on J5, and no clearance check was done
    for a probe body or a cable around either.
20. **One port is spare and has not been taken.** See *Where the ceiling is, measured*: on the
    double-sided board 12 DO / 24 DI / 16 AI / 6 AO placed at 82.0 %. The build is now 52 channels on
    11 ports at 84.3 % on the single-sided board, no fuller allocation has been placed, and only five
    usable spare pads remain.
21. **The 4-20 mA outputs are a new circuit that has not been built.** A filtered-PWM setpoint, an
    LM2904 (C18229, JLC preferred) and an HL2310A sink on an 8.6 V CJ431 (C3113, basic) rail
    (*4-20 mA outputs*): every figure is arithmetic from datasheet limits, the loop's stability with
    the LM2904 is not simulated, the channels need a two-point calibration, and the setpoint is not
    limited in hardware (firmware must clamp the duty at 40 %).
22. **The board is unrouted.** Every placement figure in this file is from the generated,
    unrouted board; `tools/route.sh` has not been run since the routed board was removed.
