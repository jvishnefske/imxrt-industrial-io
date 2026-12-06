# Field I/O — one 12-port RJ45 block (RS-422 + CAN, digital, analog)

Connector: **Shenzhen Glgnet 45048-99M111**, title `5931-Q-S-K11-2x6-L-8C-99(G/G)`, LCSC
**C2942265**, **one** off. A **2 × 6 block of twelve 8P8C jacks**: shielded, right angle, through
hole, two green LEDs in each of the six upper jacks. 87.18 × 32.5 × 25.30 mm, 96 contacts + 24 LED
pins + 4 shield tabs + 2 plastic pegs. Extended at JLC, ~84 in stock at the time of writing.

These are field-wiring ports, not Ethernet. **This card no longer has an Ethernet port at all**: the
HR911130A magjack (J1, C54408) was removed, the RTL8201F PHY and all its support parts stayed, and the
PHY's two MDI pairs now end on unpopulated DNP pads (TP1–TP6) a few millimetres from the QFN. Where
Ethernet physically leaves the board is an open decision — a magjack on a later revision, or two pairs
on a wider backplane connector. See *Open items* 16 and design.md.

> **What this replaced.** The previous revision carried four × **C77853**, believing each to be a
> single jack. It is not: DS1131-S80BP is itself an 8-port 2 × 4 block, 59.2 × 28.2 × 25.3 mm. The
> front edge was therefore budgeted for four single jacks and would have had to hold four 8-port
> blocks. C2942265 is the part that was actually wanted, and it gets placement priority over
> everything else on the card.

Source of truth for every table below: `RJ_PINOUT` / `PORT_FN` / `N_DO` / `N_DI` / `N_AI` / `N_AO` /
`N_CAN` in `design/imx8nano.py` and `RJ45_2X6` in `tools/gen/footprint.py`, asserted by
`tests/test_industrial.py` and `tests/test_gen.py`.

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
+y, so no rotation is needed), mating face on the board edge. Its courtyard is **89.66 × 32.75 mm** —
wider than the 87.18 mm body because the shield-tab pads overhang it — which is **29.4 % of a
100 × 100 mm board**.

Consequences, all enforced by `tests/test_pcb.py`:

* **The mating face is flush with the board edge**, not near it: `board.EDGE_FLUSH` places J6 and J7
  by computation rather than by first-fit search, and `tests/test_pcb.py` pins the face-to-edge
  distance at 0 ± 0.1 mm. The footprint draws nothing in front of that face either — silk 0.15 mm
  ahead of it would be off the laminate (DRC *silkscreen clipped by board edge*), so the front body
  line and the F.Fab value text sit 0.15 mm *behind* it instead
  (`tests/test_gen.py::test_rj45_2x6_draws_nothing_in_front_of_the_mating_face`).
* **Nothing else can be on the front edge.** 100 − 89.66 = 10.34 mm, i.e. 5.17 mm at each end, less
  than the 8 mm an M3 keep-out needs (and less than the 16.5 mm the removed magjack would have
  needed, when the right edge still had to hold it).
* **The two front M3 holes move inboard**, from (4, 96) and (96, 96) to **(4, 61.5) and (96, 61.5)**
  — immediately behind the block's courtyard, which starts at y 66.6. The rear pair stays at (4, 4)
  and (96, 4). The card is therefore supported over y 4…61.5 with the connector end overhanging
  38 mm; in a rack, the front panel carries that end. See docs/backplane.md "Board outline".
* **No top-side part sits under the body.** Inner-layer and bottom-side routing under it is fine
  (the 124 plated holes are the exclusion); the bottom side stays SoC + LPDDR4 only.
* The andon LED stack moves to the 6 mm strip right of the block, above the relocated M3 hole.

## Pinout: the same +24 V and GND on all twelve ports

**Every port, populated or not: contact 7 = `P24V_FIELD`, contact 8 = `GND`.** That is one pinout
family across the whole block, so a harness can be moved from port to port and the field supply can
never land on a signal contact.

Why **7/8** and not 4/5:

1. **10/100BASE-TX uses contacts 1, 2, 3 and 6 only** — and 10/100 is all the RTL8201F does. A patch
   cable plugged into a field port by mistake therefore puts no field power on any pair an Ethernet
   port would drive. That still matters with the magjack gone: the PHY's MDI pairs are live on pads
   and some later revision will terminate them in an 8P8C.
2. **A 6P6C (RJ12) or 4P4C plug forced into an 8P8C jack bridges the middle contacts** — a 6P6C
   reaches jack contacts 2…7 and a 4P4C 3…6. Neither can touch both 7 and 8, so neither closes the
   24 V circuit. On 4/5 a 6P6C plug would short the supply to its return.
3. It leaves **contacts 1-2, 3-6 and 4-5 free — three complete T568 twisted pairs** — so every
   differential bus still gets a twist of its own.
4. Supply and return share one pair (7-8), which keeps the output loop area small.

The 8P8C pairs are **1-2, 3-6, 4-5, 7-8** (T568), so pin order is not signal order.

### Port allocation

**Seven of twelve ports are populated.** Six after the 12-port rebuild, plus **port 7** — six more
digital inputs, paid for by the ~380 mm² that deleting the Ethernet magjack (J1, 344 mm² of
courtyard) and the JST-SH JTAG header (J5) freed. The limit on the remaining five is board area and,
for outputs specifically, the backplane's 24 V contacts — see *What fits in 100 × 100* below.

| port | function | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | RS-422 A (UART1) + CAN 1 | TXA+ | TXA− | RXA+ | CAN1_H | CAN1_L | RXA− | +24V | GND |
| 2 | RS-422 B (UART3) + CAN 2 | TXB+ | TXB− | RXB+ | CAN2_H | CAN2_L | RXB− | +24V | GND |
| 3 | digital out ×6 | DO0 | DO1 | DO2 | DO3 | DO4 | DO5 | +24V | GND |
| 4 | digital in ×6 | DI0 | DI1 | DI2 | DI3 | DI4 | DI5 | +24V | GND |
| 5 | analog in ×6 | AI0 | AI1 | AI2 | AI3 | AI4 | AI5 | +24V | GND |
| 6 | analog out ×4 + analog in ×2 | AO0 | AO1 | AO2 | AI6 | AI7 | AO3 | +24V | GND |
| 7 | digital in ×6 | DI6 | DI7 | DI8 | DI9 | DI10 | DI11 | +24V | GND |
| 8–12 | **spare** — contacts 1–6 NC | NC | NC | NC | NC | NC | NC | +24V | GND |

Ports 1 and 2 put each bus on its own twisted pair: TX on 1-2, RX on 3-6, CAN on 4-5.
Port 6 puts the four current outputs on pairs 1-2 and 3-6 and the last two current inputs on 4-5, so
both ADS1115s and the MCP4728 are fully used with nothing stranded.

Ports 4 and 7 are the twelve digital inputs, six per port and in channel order, so each port maps to
one contiguous half of the `GPIO3.IO[6..17]` field and a harness never splits a channel group.
Port 7 is the first jack of the *lower* row, directly under port 1.

**Why twelve inputs but still only six outputs.** Not area — six more low-side outputs would be
**+3.0 A** on the backplane's six 24 V contacts, and the card's worst-case draw is already 3.55 A
against a 50 %-derated 4.5 A (docs/backplane.md *Current budget at 24 V*;
`tests/test_industrial.py::field_24v_budget` recomputes it from `N_DO`/`N_DI`/`N_AI`/`N_AO` and
fails if the contacts stop covering it). Twelve inputs cost **26 mA**. Twelve outputs need a second
24 V feed path, not a second FET array.

**Spare ports keep their +24 V and GND.** They are unpopulated for area, not for want of connector:
a later build can fit channels on ports 8–12 without re-terminating or re-labelling the harness.

**Consequence of the common supply pin, stated plainly:** a 4-20 mA loop now runs out on the shared
contact 7 and back on its own signal contact, so the loop's two conductors are *not* a twisted pair
and several loops share one conductor. 12 loops × 20 mA = 240 mA on one 8P8C contact is well inside
its rating, and 4-20 mA into a 120 Ω shunt is a low-impedance DC signal, but for long or noisy runs
use screened cable or give a loop a port to itself. The previous revision gave every loop its own
pair; that is what "the same supply pins on every port" costs.

### Port LEDs

The 24 LED pins (two green LEDs in each of the six upper jacks) are **left unconnected**, and the
schematic carries explicit no-connect flags on them. There is no GPIO left after 6 DO + 6 DI + 2 CAN
chip selects and interrupts, and a permanently-on "port powered" indicator would cost 12 resistors
and ~40 mA of 3.3 V for no diagnostic value. Driving them would need an I²C or SPI port expander,
which is a BOM line and ~20 mm² this board does not have.

### Shield

All four shield tabs go to board **GND**. This card has no separate chassis net and no galvanic
isolation anywhere — field GND is board GND is backplane GND — so there is nothing else for them to
go to. The 4 grounded M3 holes tie the same net to the rack.

## What fits in 100 × 100

The brief allowed fewer channels than contacts if the board would not hold them. It will not.
Measured off the generated board, F.Cu courtyard inflated by the placer's 0.15 mm margin, as a
fraction of the 10 000 mm² outline:

| item | parts | mm² | % of board |
|---|---|---|---|
| the 12-port block | 1 | 2 973 | **29.7** |
| DIN 41612 backplane header | 1 | 1 098 | 11.0 |
| microSD + USB-C + 1 × JST | 3 | 349 | 3.5 |
| 4 × M3 keep-out (8 mm square) | 4 | 256 | 2.6 |
| **connectors and mounting** | | **4 675** | **46.8** |
| 14 × DNP test pad (Ethernet MDI + debug) | 14 | 110 | 1.1 |
| everything else | 381 | 2 885 | 28.9 |
| **total** | | **7 670** | **76.7** |

The block alone costs **29.7 %** of the board; the connectors with their keep-outs **46.8 %** — down
from 51.1 %, because the magjack (355 mm²) and the 7-pin JST (part of the old 425 mm²) are gone and
the fourteen pads that replaced them cost 110 mm². Including the quantisation of the 0.25 mm
placement grid, the F.Cu grid finishes **83.4 % occupied** (was 84.8 %; B.Cu, which holds only the
two BGAs, is at 7.1 %). Raw courtyard fill is 67.9 %, against 69.2 % before the two connectors came
off and 44 % before the 12-port rebuild.

**Those two connectors bought port 7.** Net effect: 44 more F.Cu parts (360 → 404) and the board is
1.4 points *less* occupied than before, because 2 of the 3 mm² each 0402 costs is nothing against
344 mm² of magjack courtyard.

Twelve fully populated ports — 12 DO + 12 DI + 12 AI + 12 AO plus the two bus ports — measured
**85 %** demand before quantisation and the placer could not seat the last forty parts
(`RuntimeError: board full`). Seven ports do place, and are what the repository builds. Ports 8–12
are not simply more of the same, either: 12 DO is a 24 V contact problem (above), and 12 AI/AO needs
another ADC, another DAC and another op-amp — three BOM lines, not spare area.

What a full 12-port card would need, in order of cheapness: a 100 × 160 mm Eurocard (the obvious
answer — the front edge relief alone pays for several ports), more 24 V contacts or a second feed
for the outputs, permission to put passives on B.Cu, or a DO flyback in SOD-123 instead of SMA
(12 × SMA is 290 mm² of the digital-output budget).

## Ports 1 / 2 — RS-422 full duplex

| contact | signal | pair |
|---|---|---|
| 1 | TX+ (driver Y) | 1-2 |
| 2 | TX− (driver Z) | 1-2 |
| 3 | RX+ (receiver A) | 3-6 |
| 6 | RX− (receiver B) | 3-6 |

* **U7 / U8 SP3077EEN-L/TR** (LCSC **C916162**, SOIC-8). 3.0–3.6 V, 16 Mbps, ±15 kV HBM, 1/8 unit
  load, and **true fail-safe on open, shorted *and* idle-terminated inputs** — which is why no
  fail-safe bias network is fitted. Pinout (MaxLinear 265DSR00 Table 16, independently confirmed
  against the identical SP3490 SOIC-8 assignment): `1 VCC, 2 RO, 3 DI, 4 GND, 5 Y, 6 Z, 7 B, 8 A`.
* **No DE / /RE pins** — the 8-pin full-duplex package has no pin budget for them, so driver and
  receiver are permanently enabled. Correct for point-to-point 4-wire RS-422, and it means **the TX
  pair cannot be shared on a multi-drop 4-wire bus**.
* **120 Ω across each receive pair** at this end; the TX pair is terminated by the far end.
* **PSM712-LF-T7** (LCSC **C32677**, SOT-23, JLC basic) protects each differential pair: pin 3 =
  common/GND, pins 1 and 2 = the protected lines. 600 W/line 8/20 µs, asymmetric 12 V / 7 V standoff,
  which brackets the RS-422 ±7 V common-mode range. Four arrays, one per pair.
* UART2 stays the console; UART4 is unused.

## Ports 1 / 2 — CAN FD

| contact | signal | pair |
|---|---|---|
| 4 | CANH | 4-5 |
| 5 | CANL | 4-5 |

**The i.MX 8M Nano has no CAN peripheral of any kind** — no FlexCAN, no m_can, nothing. Each bus is
therefore an external controller plus a transceiver:

```
            ECSPI1 (NVCC_ECSPI moved to 3V3)
  CAN_SCLK ──┬──────────────┐
  CAN_MOSI ──┼──────────────┤
  CAN_MISO ──┼──────────────┤          U17/U18 SN65HVD230
 CAN1_CS_N ──┘  U15         │   TXCAN ──► D          CANH ── 120R ─┬─ 0R ── CANL
 CAN1_INT_N ◄── MCP2518FD ──┘   RXCAN ◄── R                        │  (depopulate
                 │ OSC1/2                RS ── 10k ── GND       D13/D14 PSM712
              Y2 40 MHz                                            on a middle node)
```

* **U15 / U16 MCP2518FDT-E/SL** (LCSC **C626758**, SOIC-14, JLC *Extended*). External CAN FD
  controller, SPI up to 20 MHz, 8 Mbit/s data phase, 2.7–5.5 V so 3.3 V is in range. Pinout
  (DS20006027 Table 1-1): `1 TXCAN, 2 RXCAN, 3 CLKO/SOF, 4 INT, 5 OSC2, 6 OSC1, 7 VSS,
  8 INT1/GPIO1, 9 INT0/GPIO0/XSTBY, 10 SCK, 11 SDI, 12 SDO, 13 nCS, 14 VDD`. CLKO, INT0 and INT1 are
  unused; `INT` (pin 4) is the one the driver needs.
* **Both controllers share ECSPI1** — SCLK, MOSI and MISO in common, each with its own GPIO chip
  select and its own interrupt. ECSPI1 has a single hardware SS0, so both selects are GPIOs
  (`spi-imx` `cs-gpios`); `ECSPI2_SS0` is the second. The interrupts take the spare ECSPI2 pads. The
  whole bank moves from its 1.8 V park to **3.3 V**; `ECSPI2_MISO` is left over.
  SDO is declared **tri-state** in the symbol — it is high-Z while nCS is high, which is what makes
  a shared MISO legal and what keeps ERC quiet about two outputs on one net.
* **40 MHz crystal** (LCSC **C368753**, 3225 4-pad, the same footprint as the 24 and 25 MHz parts
  already on the board), 2 × 15 pF load. The MCP2518FD accepts **4, 20 or 40 MHz only**, and the
  datasheet recommends 20 or 40 for CAN FD — so neither crystal already on this board can serve, and
  that is the whole reason for the extra BOM line. One crystal per controller: chaining CLKO from
  the first would leave the second's SPI dead until firmware had configured the first.
* **U17 / U18 SN65HVD230DR** (LCSC **C12084**, SOIC-8, **JLC preferred**). 3.3 V CAN transceiver,
  ISO 11898-2, ±16 kV HBM on the bus pins, up to 120 nodes. Pinout (SLOS346O §7):
  `1 D, 2 GND, 3 VCC, 4 R, 5 Vref, 6 CANL, 7 CANH, 8 RS`.
* **RS to GND through 10 kΩ = slope-control mode**, ≈15 V/µs. The field cable is unscreened twisted
  pair in a cabinet full of contactors; the emissions are worth more than the extra bit rate, and
  10 kΩ is already a BOM line. 0 Ω would give high-speed mode, >75 kΩ standby.
* **Vref (VCC/2) is left open.** No split termination is fitted — it would need four resistors per
  bus to make 2 × 60 Ω out of the 120 Ω line.
* **Termination: 120 Ω in series with a fitted 0 Ω link.** Depopulate the 0 Ω on a node that is not
  at the end of the bus; you never have to desolder the 120 Ω.
* **PSM712 on each CAN pair** (D13, D14), the same array as the RS-422 pairs. Its 12 V / 7 V standoff
  brackets the ISO 11898-2 −2…+7 V common-mode range without loading the bus, and 12 V is inside the
  SN65HVD230's +16 V bus absolute maximum. **It does not bring the negative side inside the
  transceiver's −4 V DC rating** — no TVS does; the usual CAN arrays stand off ±24 V. That −4 V is a
  steady-state limit, and with no galvanic isolation on this card it is an installation constraint:
  the field GND must be common. Recorded in *Open items*.

## Port 3 — digital out, low-side FET with flyback

```
+24V_FIELD (contact 7) ─── solenoid / relay coil / stack light ─── DOn (contact 1..6)
        │                                                             │
        └──────────────── D15..D20 SS210 (flyback) ───────────────────┤
                                                                      │  Q1..Q6 HL2310A
   GPIO3.IO[n] ── 120R ──┬── gate                                drain │
   (3.3 V, NAND bank)    └── 100k ── GND                      source ──┴── GND
```

* **Q1–Q6 HL2310A** (LCSC **C7420347**, SOT-23). 60 V Vds, 3.0 A at 25 °C / 2.4 A at 100 °C,
  Rds(on) 125 mΩ max at Vgs = 4.5 V, Vgs(th) 2.0 V max, Vgs ±20 V. JLC's entire *Basic* MOSFET
  library tops out at 30 V; across Basic ∪ Preferred-extended the HL2310A is the only part that is
  simultaneously ≥60 V, ≥1 A and logic-level, and it is also the cheapest qualifying part anywhere.
* **Per-channel current: 0.30 A… but publish it as 0.5 A with all six on.** The limit is *not* the
  FET — at 0.5 A it dissipates ~50 mW in a package good for ~1.2 W. It is the backplane: six 24 V
  contacts at 1.5 A are 9 A, the card budget rule is 2× margin, and 6 × 0.5 A = 3.0 A of a 4.5 A
  allowance (docs/backplane.md). **A single channel may still be loaded to 1.0 A**, the SOT-23
  thermal ceiling, as long as the card total stays under the budget.
* **Gate**: 120 Ω series and 100 kΩ to GND, so the output is off while the GPIO is high-Z in reset.
* **Flyback D15–D20: SS210** (LCSC **C14996**, SMA, JLC basic), 100 V / 2 A, cathode on
  `+24V_FIELD`, anode on the drain. 100 V is deliberate: the on-board TVS clamps at 53.3 V, so a 40 V
  part would avalanche inside its own protection envelope. Same line as the 24 V input block and the
  buck catch diode, so no 40 V part appears on any 24 V node —
  `tests/test_industrial.py::test_every_diode_on_a_24v_node_outranks_the_tvs_clamp` enforces it, and
  finds the flybacks by connectivity rather than by refdes.
* **12 V loads need their own supply.** Contact 7 is the card's own 24 V; a 12 V solenoid must be fed
  externally and only switched by the DO contact.

## Port 4 — digital in, 74HC14 Schmitt inverter

```
DIn_FLD ──[4k7, 1206]──┬──[1k5 ∥ 1k5 = 750R]── GND
  (contact 1..6)       ├── 100n ── GND                  (RC filter, tau = 65 us)
                       ├── 1N5819WS ── +3V3             (clamp)
                       └── 74HC14 nA ──► nY = DIn_N ──► GPIO3.IO[6+n]
```

* **U12 and U19, 74HC14D,653** (Nexperia, LCSC **C5605**, SO-14, **JLC basic**): hex inverting
  Schmitt trigger, **six channels per package**, one package per six-channel port — U12 for port 4
  (DI0–DI5), U19 for port 7 (DI6–DI11). The refdes are explicit in `HC14_REFS`, not counted off U12:
  U13 is the second ADS1115 and U14 the second op-amp. Run at **3.3 V** off
  `NVCC_NAND` so its output swing matches the GPIO bank it drives. Pinning (rev 10 §6.1):
  `1 1A, 2 1Y, 3 2A, 4 2Y, 5 3A, 6 3Y, 7 GND, 8 4Y, 9 4A, 10 5Y, 11 5A, 12 6A… 13 6A, 14 VCC`.
* **It inverts, so firmware inverts back**: a closed field contact reads 0 at the GPIO. The net the
  SoC sees is `DIn_N`, which is what `DI_BALLS` maps.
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

## Ports 5 / 6 — analog, 4-20 mA

| | channels | silicon |
|---|---|---|
| in | **8** (AI0–AI5 on port 5, AI6–AI7 on port 6) | 2 × ADS1115, 0x48 and 0x49, 4 channels each |
| out | **4** (AO0–AO3 on port 6) | 1 × MCP4728 quad DAC, 2 × TLV9002 dual op-amp, 4 × HL2310A |

Every device is fully used: eight ADC channels for eight inputs, four DAC channels and four op-amp
channels for four outputs. Nothing is half-populated.

### Inputs — shunt into an I²C ADC

The i.MX 8M Nano has **no ADC**, so the field current flows into `AIn`, through a **120 Ω** shunt to
GND, and **U9 / U13 ADS1115IDGSR** (LCSC **C37593**, VSSOP-10, 16-bit, 4 single-ended channels,
internal reference and oscillator) measure it. 4-20 mA → **0.48–2.40 V**, inside the ±4.096 V PGA
range and inside the 3.3 V supply; 125 µV/LSB = **1.04 µA**, 0.0065 % of span. `ADDR` is strapped to
GND on U9 (**0x48**) and to VDD on U13 (**0x49**) — never two devices on one address.
Each input taps the shunt through **4k7 + 100 nF** (the ADC input is high impedance, so the series
resistor adds no error and the RC doubles as an anti-aliasing filter) with **two 1N5819WS clamps**,
to +3V3 and from GND.

### Outputs — DAC + ground-referenced current sink

The board **sources** the loop from contact 7 and regulates it with a low-side sink, so all the
sensing is ground-referenced and no high-side level shift is needed:

```
+24V_FIELD (contact 7) ── field receiver ── AOn ── Qn drain
                                                       │
   U10 MCP4728 VOUTx ──► U11/U14 TLV9002 +IN   Qn gate ◄── OUTx ──120R
                              −IN ◄── Qn source ──┬── 2 x 120R ── GND
                                                  │   (= 60 R sense)
                                    100n OUTx→−IN (loop compensation)
```

* **U10 MCP4728T-E/UN** (LCSC **C478093**, MSOP-10), quad 12-bit I²C DAC with a **2.048 V internal
  reference**, so full scale does not move with the 3.3 V rail. Address **0x60**. `LDAC` is driven by
  `GPIO1_IO11` — not optional: LDAC is the device-select qualifier for the I²C address-write command.
  Power-up default is code 0 = 0 V = 0 mA, a below-range fault indication rather than a live setpoint.
  **One DAC, so one address — no programming dance at commissioning.** A second MCP4728 would arrive
  at the same 0x60 and have to be re-addressed one device at a time through separate LDAC lines; that
  is the reason the card has four current outputs and not eight.
* **U11 / U14 TLV9002IDR** (LCSC **C398360**, SOIC-8), dual RRIO, 1.8–5.5 V, Vos 1.5 mV. **Supplied
  from the 5 V rail, not 24 V**: with this low-side sink a 24 V supply would slam the FET gate to
  24 V whenever the loop is open — a routine 4-20 mA fault — and exceed the HL2310A's ±20 V Vgs. On
  5 V the gate can never leave spec, and Vos 1.5 mV over a 60 Ω sense is 25 µA = **0.16 % of span**.
* **Sense = 2 × 120 Ω in parallel = 60 Ω**, so 20 mA needs **1.20 V** of setpoint — inside the DAC's
  2.048 V reference at gain ×1. Resolution 500 µV / 60 Ω = 8.3 µA = 0.052 % of span.
* **Q7–Q10** are the same HL2310A as the discrete outputs (same BOM line), with a 120 Ω gate resistor
  and a 100 nF compensation cap from the op-amp output to its inverting input.

## I²C

All four of the SoC's hardware I²C instances share the single **`NVCC_I2C`** supply, which this
design keeps at **1.8 V** for the PCA9450 PMIC on I2C1. The 3.3 V field bus (2 × ADC + DAC) and the
3.3 V backplane SMBus are therefore **bit-banged on `NVCC_GPIO1` pads** (Linux `i2c-gpio`):

| bus | pads | pull-ups |
|---|---|---|
| field analog (2 × ADS1115 + MCP4728) | `GPIO1_IO12` SCL, `GPIO1_IO13` SDA | 4k7 to 3V3 |
| backplane SMBus | `GPIO1_IO14` SMBCLK, `GPIO1_IO15` SMBDAT | 4k7 to 3V3 |

Zero level translators and zero BOM lines, at ~100 kHz with no DMA — ample for twelve analog
channels at control-loop rates.

## Pin budget

| bank | supply | use |
|---|---|---|
| `NVCC_GPIO1` | 3V3 | all 16 pads: 3 × slot ID, 4 × andon, SMBALERT#, DAC_LDAC, 2 × field I²C, 2 × SMBus, WDOG_B, SD_VSEL, PHY_RST_B |
| `NVCC_NAND` | 3V3 | **GPIO3.IO[0..5] = DO0..DO5** (NAND_ALE, CE0–CE3_B, CLE), **GPIO3.IO[6..17] = DI0_N..DI11_N** (NAND_DATA00..07, DQS, RE_B, READY_B, WE_B). 1 pad spare: NAND_WP_B = GPIO3.IO[18] |
| `NVCC_ECSPI` | 3V3 *(was a 1V8 park)* | CAN SPI: SCLK, MOSI, MISO, 2 × CS, 2 × IRQ. 1 pad spare |
| `NVCC_UART` | 3V3 | UART1 / UART3 to the RS-422 drivers, UART2 console |
| `NVCC_SD1`, `NVCC_SAI2/3/5` | 1V8 | unused, parked |

Each direction of the digital I/O is one contiguous field in one GPIO bank: **DO0–DO5 are
`GPIO3.IO[0..5]` and DI0–DI11 are `GPIO3.IO[6..17]`**, so firmware writes the outputs as one 6-bit
field and reads all twelve inputs as one 12-bit field out of a single gpiochip.
`tests/test_industrial.py::test_the_field_digital_io_is_two_contiguous_gpio3_fields` checks that
against `data/imx8mn_balls.csv` rather than against this table.

The NAND bank is now 18 of its 19 pads used, so **12 outputs would need another bank** — `NVCC_SD1`
(GPIO2.IO[0..11], exactly 12 pads) brought up to 3.3 V. The pads exist. What stops 12 outputs is the
backplane's 24 V contacts, not pads and not area (see *Port allocation*).

## Andon stack

Four 0805 LEDs on F.Cu, now in the 6 mm strip right of the field block (`board.REF_ANCHOR` D2–D5),
each GPIO-sunk (active low) through **120 Ω from 3V3**:

| ref | LCSC | MPN | colour | Vf | I at 120 Ω |
|---|---|---|---|---|---|
| D2 | C84256 | **NCD0805R1** (NationStar) | red, 630 nm | 1.6–2.6 V | ~10 mA |
| D3 | C2296 | **KT-0805Y** (KENTO) | yellow, 596 nm | 2.0–2.2 V | ~10 mA |
| D4 | C2297 | **KT-0805G** (KENTO) | green, 525 nm | 2.6–3.1 V | ~4 mA |
| D5 | C34499 | **KT-0805W** (KENTO) | white | 2.6–3.2 V | ~3 mA |

All four are **JLC Basic**; together with C2290 and C2286 they are the *only* LEDs in the Basic
library, and there is no Basic green or yellow in 0603 — which is why the stack is 0805. D1
(KT-0603R, C2286) is the 3V3 power-on indicator and **D5 (white) doubles as the user/heartbeat LED**.

**Note the LCSC-to-MPN traps** — the EasyEDA symbol titles differ from the real part numbers
(C84256 is titled `FC-2012HRK-620D`, C2296 `17-21SUYC/TR8`, C2297 `0805G (Green)`,
C34499 `whiteLEDSMD`). The BOM carries the real MPNs.

## Open items / assumptions

1. **Only seven of twelve ports are populated.** Ports 8–12 carry +24 V and GND but no signals. The
   reasons are measured board area for the analog channels and the backplane's six 24 V contacts for
   more outputs (see *Port allocation* and *What fits in 100 × 100*), not the connector. The obvious
   fix for area is 100 × 160 mm; the fix for outputs is more 24 V contacts.
2. **The footprint is generated from a drawing, not from a vendor library.** Every dimension in
   `tools/gen/footprint.RJ45_2X6` is transcribed from GLG-WL-209 and pinned by `tests/test_gen.py`,
   but **nothing has been checked against a physical part**. Print it 1:1 and offer the connector to
   it before committing a panel — in particular the asymmetric shield-tab depths, which are the one
   feature a mirrored transcription would hide.
3. **LCSC stock on C2942265 is thin** (~84 at the time of writing) and it is an Extended part. One
   per board, so a build of any size needs it ordered ahead.
4. **8P8C contact rating assumed 1.5 A.** The drawing gives the contact material (C5210, 0.35 × 0.44)
   but no current rating; 1.5 A is the usual 8P8C figure. The +24 V contact carries only its own
   port's load, so nothing on this card approaches it — but confirm before relying on it.
5. **The 4-20 mA loops share the +24 V conductor**, a direct consequence of the common supply pin
   (see *Pinout*). Use screened cable or one port per loop for long runs.
6. **The CAN pair TVS does not cover the transceiver's −4 V DC bus rating** (see *Ports 1/2 — CAN
   FD*). No TVS does; with no isolation on this card, the field GND must be common.
7. **Digital inputs are Type 1 on current but not on worst-case thresholds** (see *Port 4*). The
   typical switching points are inside IEC's undefined band; the guaranteed corners miss by ~13 %.
8. **HL2310A Rds(on) at Vgs = 3.3 V is not published.** Only the 4.5 V figure (125 mΩ max) is. With
   Vgs(th) max 2.0 V there is 1.3 V of overdrive; budget 150–200 mΩ. IRLML0060TRPbF (C67274),
   60 V / 2.7 A / 116 mΩ, is the pin-compatible, better-documented Extended alternative.
9. **No series protection on the 4-20 mA shunts.** 24 V applied directly to an `AIn` contact puts
   200 mA through the 120 Ω shunt (4.8 W). Add a PTC, a higher-wattage shunt or a series limit if the
   installation can do that.
10. **Analog accuracy is not budgeted end to end.** Two 1 % resistors in parallel for the sense, 1 %
    shunts, the DAC's ±2 % reference and the op-amp's 1.5 mV Vos have not been combined into a total
    error figure, and nothing is calibrated.
11. **RS-422 is point-to-point only** (no driver enable). Multi-drop 4-wire needs SN65HVD34DR
    (C2878579, SOIC-14, DE + /RE) instead.
12. **ADS1115 sourcing warning.** C37593 has documented LCSC pricing and authenticity problems
    (reported Oct 2025); re-quote against a live cart, and note the card now needs two of them.
13. **PSM712 is mislabelled "unidirectional" in JLC's database.** It is a 3-pin asymmetrical array;
    trust the ProTek datasheet.
14. **No galvanic isolation anywhere.** Field GND is board GND is backplane GND. Acceptable inside
    one cabinet; not across cabinets, and not with runs that can carry ground-potential differences.
15. **`c3499` → C34499 is an assumption.** The requested number does not exist at LCSC; C34499 is
    KT-0805W, the white member of the same KENTO 0805 family as the confirmed yellow and green.
    *Confirm before ordering.*
16. **This card has no Ethernet port, only an Ethernet PHY.** The HR911130A magjack (J1) is off the
    board and off the BOM. The RTL8201F, its 25 MHz crystal, its 2.47 kΩ RSET bias, its RMII-mode,
    reset and MDIO straps and the whole RMII/MDIO bus to the SoC are all still there and unchanged —
    only the jack went. The four MDI contacts plus the two magjack centre taps come out on
    **TP1–TP6**, unpopulated 1.5 mm F.Cu pads 14 mm right of the QFN, which keeps those nets off the
    ERC single-pin list and leaves the termination decision open. **Firmware note: there is no usable
    `fec`/ENET interface on this build** — the MAC and PHY will probe and MDIO will answer, but no
    link is possible until the MDI pairs are terminated. Nothing on the card depends on Ethernet.
    *No magnetics, no Bob-Smith termination and no common-mode choke are fitted* — whatever
    terminates these pairs has to bring its own, which is why the pads are the pairs and not a
    transformer secondary.
17. **Debug access is on pads, not a connector.** The 7-pin JST-SH (J5, SM07B-SRSS-TB, C160406) is
    off the BOM; **TP7–TP14** carry the same seven signals plus a 3V3 service pad: TMS, TCK, TDI,
    TDO, nRST (`POR_B`), VREF and GND. **VREF is `VDD_1P8`, because `NVCC_JTAG` is the 1.8 V bank** —
    the 3V3 pad is for a probe's target-power sense only, and wiring a 3.3 V probe to the JTAG pads
    would over-drive the bank. TMS/TCK double as SWDIO/SWCLK. None of this is needed to program the
    card: USB serial download (BOOT_MODE 0001 via the DNP 0 Ω strap, then USB-C) is unchanged.
