# Field I/O — one 12-port RJ45 block (RS-422 + CAN, digital, analog)

Connector: **Shenzhen Glgnet 45048-99M111**, title `5931-Q-S-K11-2x6-L-8C-99(G/G)`, LCSC
**C2942265**, **one** off. A **2 × 6 block of twelve 8P8C jacks**: shielded, right angle, through
hole, two green LEDs in each of the six upper jacks. 87.18 × 32.5 × 25.30 mm, 96 contacts + 24 LED
pins + 4 shield tabs + 2 plastic pegs. Extended at JLC, ~84 in stock at the time of writing.

These are field-wiring ports, not Ethernet — the Ethernet magjack (HR911130A, C54408) is unchanged
and separate, on the right edge.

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

* **Nothing else can be on the front edge.** 100 − 89.66 = 10.34 mm, i.e. 5.17 mm at each end, less
  than the 8 mm an M3 keep-out needs and far less than the magjack's 16.5 mm.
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

Six of twelve ports are populated. The limit is board area, not the connector — see *What fits in
100 × 100* below.

| port | function | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | RS-422 A (LPUART3) + CAN 1 (FlexCAN1) | TXA+ | TXA− | RXA+ | CAN1_H | CAN1_L | RXA− | +24V | GND |
| 2 | RS-422 B (LPUART2) + CAN 2 (FlexCAN2) | TXB+ | TXB− | RXB+ | CAN2_H | CAN2_L | RXB− | +24V | GND |
| 3 | digital out ×6 | DO0 | DO1 | DO2 | DO3 | DO4 | DO5 | +24V | GND |
| 4 | digital in ×6 | DI0 | DI1 | DI2 | DI3 | DI4 | DI5 | +24V | GND |
| 5 | analog in ×6 | AI0 | AI1 | AI2 | AI3 | AI4 | AI5 | +24V | GND |
| 6 | analog out ×4 + analog in ×2 | AO0 | AO1 | AO2 | AI6 | AI7 | AO3 | +24V | GND |
| 7–12 | **spare** — contacts 1–6 NC | NC | NC | NC | NC | NC | NC | +24V | GND |

Ports 1 and 2 put each bus on its own twisted pair: TX on 1-2, RX on 3-6, CAN on 4-5.
Port 6 puts the four current outputs on pairs 1-2 and 3-6 and the last two current inputs on 4-5, so
the MCP4728's four channels and all eight ADC channels are used with nothing stranded.

**Spare ports keep their +24 V and GND.** They are unpopulated for area, not for want of connector:
a later build can fit channels on ports 7–12 without re-terminating or re-labelling the harness.

**Consequence of the common supply pin, stated plainly:** a 4-20 mA loop now runs out on the shared
contact 7 and back on its own signal contact, so the loop's two conductors are *not* a twisted pair
and several loops share one conductor. 12 loops × 20 mA = 240 mA on one 8P8C contact is well inside
its rating, and 4-20 mA into a 120 Ω shunt is a low-impedance DC signal, but for long or noisy runs
use screened cable or give a loop a port to itself. The previous revision gave every loop its own
pair; that is what "the same supply pins on every port" costs.

### Port LEDs

The 24 LED pins (two green LEDs in each of the six upper jacks) are **left unconnected**, and the
schematic carries explicit no-connect flags on them. A permanently-on "port powered" indicator
would cost 12 resistors and ~40 mA of 3.3 V for no diagnostic value, and driving them per-port needs
24 GPIOs — spare pads exist on this part, but the area does not. Driving them would need an I²C or SPI port expander,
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
| Ethernet magjack | 1 | 355 | 3.6 |
| microSD + USB-C + 2 × JST | 4 | 425 | 4.2 |
| 4 × M3 keep-out (8 mm square) | 4 | 256 | 2.6 |
| **connectors and mounting** | | **5 107** | **51.1** |
| everything else | 349 | 2 641 | 26.4 |
| **total** | | **7 748** | **77.5** |

The block alone costs **29.7 %** of the board and the connectors with their keep-outs **51.1 %**,
which leaves under 4 900 mm² for every IC, passive and discrete on the card. Including the
quantisation of the 0.25 mm placement grid, the F.Cu grid finishes **84.8 % occupied** (B.Cu, which
holds only the two BGAs, is at 7.1 %). Raw courtyard fill is 69.2 %, against 44 % before this change.

Twelve fully populated ports — 12 DO + 12 DI + 12 AI + 12 AO plus the two bus ports — measured
**85 %** demand before quantisation and the placer could not seat the last forty parts
(`RuntimeError: board full`). The allocation above does place, and is what the repository builds.

What a full 12-port card would need, in order of cheapness: a 100 × 160 mm Eurocard (the obvious
answer — the front edge relief alone pays for the two extra ports), or permission to put passives on
B.Cu, or a DO flyback in SOD-123 instead of SMA (12 × SMA is 290 mm² of the digital-output budget).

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

## Ports 1 / 2 — CAN (native FlexCAN)

| contact | signal | pair |
|---|---|---|
| 4 | CANH | 4-5 |
| 5 | CANL | 4-5 |

The RT1062 has **three FlexCAN instances** (FlexCAN3 is the CAN-FD-capable one), so a bus is a
transceiver and four passives — nothing else:

```
   GPIO_EMC_17  CAN1_TX ──► D  U15 SN65HVD230  CANH ── 120R ─┬─ 0R ── CANL
   GPIO_EMC_18  CAN1_RX ◄── R                                │  (depopulate
   (ALT3 FLEXCAN1)             RS ── 10k ── GND          D13/D14 PSM712
                                                            on a middle node)
```

**This is the one place the processor swap pays for itself twice.** The i.MX 8M Nano has no CAN
peripheral of any kind — no FlexCAN, no m_can — so the `industrial-io` build needed an **MCP2518FD
SPI controller plus a 40 MHz crystal and two load capacitors per bus**, a shared SPI bus with two
chip selects and two interrupt lines, and three BOM lines (controller, crystal, and the ECSPI bank
re-levelled to 3.3 V). All of that is gone:

| | i.MX 8M Nano build | RT1062 build |
|---|---|---|
| controller | 2 × MCP2518FD SOIC-14 | on-chip FlexCAN1 / FlexCAN2 |
| clock | 2 × 40 MHz crystal + 4 × 15 pF | the MCU's own 24 MHz |
| MCU pads | 7 (SPI ×3, 2 × CS, 2 × IRQ) | 4 (TX/RX per bus) |
| BOM lines | 3 (MCP2518FD, 40 MHz, SN65HVD230) | 1 (SN65HVD230) |
| placed parts per bus | 9 | 5 |

* **FlexCAN1 on `GPIO_EMC_17`/`GPIO_EMC_18`, FlexCAN2 on `GPIO_EMC_09`/`GPIO_EMC_10`**, both ALT3.
  These four pads were held unconnected through the field-I/O merge for exactly this
  (`design/rt1062_core.RESERVED`, now `PINMAP`), and they are in the EMC bank — the same corner of
  the package as the field digital I/O — so they fan out towards the field block rather than across
  it. `tests/test_industrial.py::test_flexcan_pads_came_out_of_the_reserved_set` holds that.
* **FlexCAN3 (`GPIO_EMC_36`/`37`, ALT9) stays reserved and unconnected.** It is the CAN-FD instance;
  nothing on this card needs a third bus, and a CAN-FD build would move a bus onto it rather than
  add one. Note that *this* build is therefore **classic CAN, not CAN FD** — FlexCAN1/2 are
  2.0B-only on the RT1062 — which is a capability the MCP2518FD had and this does not. The
  transceiver (1 Mbit/s class) was never the FD bottleneck; the controller was.
* **U15 / U16 SN65HVD230DR** (LCSC **C12084**, SOIC-8, **JLC preferred**). 3.3 V CAN transceiver,
  ISO 11898-2, ±16 kV HBM on the bus pins, up to 120 nodes. Pinout (SLOS346O §7):
  `1 D, 2 GND, 3 VCC, 4 R, 5 Vref, 6 CANL, 7 CANH, 8 RS`. 100 nF bypass to GND.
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

* **U12 74HC14D,653** (Nexperia, LCSC **C5605**, SO-14, **JLC basic**): hex inverting Schmitt
  trigger, **six channels per package**, one package per six-channel port. Run at **3.3 V** off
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
| in | **8** (AI0–AI5 on port 5, AI6–AI7 on port 6) | **on-chip**: 4 on ADC1, 4 on ADC2 |
| out | **4** (AO0–AO3 on port 6) | 1 × MCP4728 quad DAC, 2 × TLV9302 dual op-amp **on the 24 V field rail**, 4 × HL2310A |

Every device is fully used: eight ADC channels for eight inputs, four DAC channels and four op-amp
channels for four outputs. Nothing is half-populated. There is no external ADC — the MCP4728 DAC
stays because this part has **no DAC** of any kind.

### Inputs — shunt straight into the on-chip 12-bit ADC

```
+24V_FIELD (contact 7) ── field transmitter ── AIn (contact 1..6)
                                                 │
                                                 ├── 120 R shunt ── GND
                                                 │
                                       120 R ────┴──── AIn_S ──┬── 4u7 ── GND
                                     (RAS limit)               ├── 1N5819WS ── +3V3
                                                               ├── GND ── 1N5819WS
                                                               └── GPIO_AD_B1_08..15 (ADC pad)
```

The i.MX 8M Nano has **no ADC at all**, which is why the `industrial-io` build needed two
ADS1115IDGSR (LCSC C37593, 16-bit, 4 single-ended channels each) on a bit-banged I²C bus. The
RT1062 has **two 12-bit ADCs**, so the shunt node goes straight to a pad.

**Which pads, and which ADC.** Eight channels do **not** fit on ADC1 alone. The pad table for this
family is:

| | channel map |
|---|---|
| ADC1 | IN0 = `GPIO_AD_B1_11`; **IN1–IN4 = `GPIO_AD_B0_12..15`**; IN5–IN15 = `GPIO_AD_B1_00..10` |
| ADC2 | IN0–IN4 = `GPIO_AD_B1_11..15`; IN5–IN15 = `GPIO_AD_B1_00..10` |

ADC1's IN1–IN4 are on `GPIO_AD_B0_12..15`, and this board spends three of those on the LPUART1
console and the microSD card detect. So the eight reserved `GPIO_AD_B1_08..15` pads are four ADC1
channels and four ADC2 channels:

| net | pad | ball | channel | port contact |
|---|---|---|---|---|
| `AI0_S` | `GPIO_AD_B1_08` | H13 | **ADC1_IN13** | 5.1 |
| `AI1_S` | `GPIO_AD_B1_09` | M13 | **ADC1_IN14** | 5.2 |
| `AI2_S` | `GPIO_AD_B1_10` | L13 | **ADC1_IN15** | 5.3 |
| `AI3_S` | `GPIO_AD_B1_11` | J13 | **ADC1_IN0** | 5.4 |
| `AI4_S` | `GPIO_AD_B1_12` | H12 | **ADC2_IN1** | 5.5 |
| `AI5_S` | `GPIO_AD_B1_13` | H11 | **ADC2_IN2** | 5.6 |
| `AI6_S` | `GPIO_AD_B1_14` | G12 | **ADC2_IN3** | 6.4 |
| `AI7_S` | `GPIO_AD_B1_15` | J14 | **ADC2_IN4** | 6.5 |

Both instances are the same converter and share the one `VDDA_ADC_3P3` ball, so using two costs
nothing and buys two independent sequencers — the eight channels can be read as two simultaneous
groups of four. An ADC input here is **not** an IOMUXC ALT function: the pad is muxed to its plain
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

### Outputs — DAC + ground-referenced current sink

The board **sources** the loop from contact 7 and regulates it with a low-side sink, so all the
sensing is ground-referenced and no high-side level shift is needed:

```
+24V_FIELD (contact 7) ── field receiver ── AOn ── Qn drain
        │                                              │
        └── V+ of U10/U11 ──┐                          │
                            │                  Qn gate ◄── AOn_GR ──┬── 10k ── GND
   U9 MCP4728 VOUTx ──► TLV9302 +IN                                 │
                             −IN ◄── Qn source ──┬── 2 x 120R ── GND│
                            OUTx ────────────────┼───── 10k ────────┘
                                                 │  (= 60 R sense)
                                   100n OUTx→−IN (loop compensation)
```

* **U9 MCP4728T-E/UN** (LCSC **C478093**, MSOP-10), quad 12-bit I²C DAC with a **2.048 V internal
  reference**, so full scale does not move with the 3.3 V rail. Address **0x60** (EEPROM,
  user-reprogrammable). `LDAC` is driven by `GPIO_EMC_24` (GPIO4_IO24) — not optional: LDAC is the
  device-select qualifier for the I²C address-write command. Power-up default is code 0 = 0 V = 0 mA,
  a below-range fault indication rather than a live setpoint.
  **One DAC, so one address — no programming dance at commissioning.** A second MCP4728 would arrive
  at the same 0x60 and have to be re-addressed one device at a time through separate LDAC lines; that
  is the reason the card has four current outputs and not eight.

#### The compliance problem, and the fix

This is the one circuit the processor swap made *worse*, and it took two tries to get right.

The i.MX 8M Nano build supplied the op-amp from the **5 V** rail that the TPS5430 made for the PMIC.
The RT1062 build has no 5 V rail, so the merge landed the op-amp on **3.3 V** — and that does not
work:

| | needs | has |
|---|---|---|
| **drain** (loop compliance) | 10.0 V across a 500 Ω loop + 1.20 V of sense | 19.2 V minimum rail → **8.0 V of Vds spare** ✔ |
| **gate** (drive) | 1.20 V (source) + up to 2.0 V (`Vgs(th)` max) = **3.20 V** | a 3.3 V RRIO output, ≈3.20 V → **0 V of margin** ✘ |

So the loop compliance was never the problem — the *gate* was. A 3.3 V rail leaves nothing, and
"nothing" is not a design.

**The fix: supply the loop driver from the 24 V field rail and divide the gate drive.**

* **U10 / U11 TLV9302IDR** (LCSC **C882648**, SOIC-8, JLC *Extended*) replaces the TLV9002IDR
  (C398360). **4.5–40 V**, abs max 42 V, dual, rail-to-rail *output*, Vos ±0.5 mV typ / **±2.75 mV
  max** over −40…125 °C (TI SBOS941D). **Same SOIC-8 pinout as the TLV9002** — `1 OUTA, 2 −INA,
  3 +INA, 4 V−, 5 +INB, 6 −INB, 7 OUTB, 8 V+` — so the symbol, footprint and BOM line count are all
  unchanged; it is a one-for-one swap. Both inputs sit within 1.20 V of GND, which is inside the
  `(V−) − 0.2 V` end of its common-mode range; the `(V+) − 2 V` end is never approached. 100 nF/50 V
  bypass on the field rail.
* **The gate goes through 2 × 10 kΩ to GND**, not a 120 Ω series resistor. A 24 V-supplied op-amp
  would otherwise slam the gate to the rail whenever the loop is open — a routine 4-20 mA fault —
  and the HL2310A's `Vgs` limit is **±20 V**. Halving it:

  | | value |
  |---|---|
  | op-amp output needed at 20 mA | 2 × 3.20 V = **6.40 V** |
  | available at the 19.2 V minimum rail | 19.2 − 0.075 = **19.13 V** → 12.7 V of margin |
  | worst-case `Vgs`, loop open at the 30 V maximum rail | (30 − 0.075) / 2 = **14.96 V** → 5.0 V inside the ±20 V limit |
  | divider current at full scale | 320 µA, **to GND** |

  The divider returns to **GND, not to the source**, which is the whole point: its current never
  passes through the 60 Ω sense resistor, so it contributes **no measurement error**. Returning it
  to the sense node would have added ~1.6 % to the reading.
* **Maximum loop the sink drives to full scale**: 875 Ω at the IEC 61131-2 minimum 19.2 V rail,
  1115 Ω at 24 V nominal — **1.75× the 500 Ω requirement at the worst corner**.
* **Sense = 2 × 120 Ω in parallel = 60 Ω**, so 20 mA needs **1.20 V** of setpoint — inside the DAC's
  2.048 V reference at gain ×1. DAC resolution 500 µV / 60 Ω = 8.3 µA = 0.052 % of span.
* **Q7–Q10** are the same HL2310A as the discrete outputs (same BOM line), with the 100 nF
  compensation cap from the op-amp output to its inverting input, unchanged.

Every number above is held by `tests/test_industrial.py` —
`test_the_loop_driver_is_on_the_field_rail_not_on_3v3`,
`test_the_gate_divider_keeps_vgs_inside_the_fet_rating` and
`test_the_output_loop_reaches_20ma_into_500_ohms_with_margin`.

**What the fix costs.** Vos went from ±1.5 mV to ±2.75 mV worst case, which through the 60 Ω sense
is **0.29 % of span** instead of 0.16 % — the largest single error term in the output chain, and
calibratable at the DAC. The op-amp is JLC *Extended* where the TLV9002 was too, so no class change,
and the BOM line count is identical. And the FET now dissipates up to **0.576 W** in a SOT-23 with a
shorted loop at the top of the rail range (28.8 V × 20 mA) — unchanged from the previous revision,
because the topology did not change, but worth recording now that the loop has been looked at.
See *Open items*.

## I²C — hardware LPI2C on both buses

| bus | pads | ALT | pull-ups |
|---|---|---|---|
| field analog (MCP4728 DAC only) | `GPIO_AD_B1_00` SCL, `GPIO_AD_B1_01` SDA | ALT3 LPI2C1, SION | 4k7 to 3V3 |
| backplane SMBus | `GPIO_EMC_12` SMBCLK, `GPIO_EMC_11` SMBDAT | ALT2 LPI2C4 | 4k7 to 3V3 |
| *(spare)* | `GPIO_EMC_22` SCL, `GPIO_EMC_21` SDA | ALT2 LPI2C3 | reserved, unconnected |

**Changed on the `rt1062` branch.** On the i.MX 8M Nano variant all four of the SoC's hardware I²C
instances shared one `NVCC_I2C` supply that had to stay at 1.8 V for the PCA9450 PMIC, so both 3.3 V
buses were bit-banged on GPIO with Linux `i2c-gpio` — about 100 kHz, no DMA, and an open question
about the PMIC's SCL/SDA absolute maximum. The RT1062 has four LPI2Cs and **one 3.3 V I/O domain**
(`NVCC_GPIO` 3.0–3.6 V, `NVCC_EMC`/`SD0`/`SD1` in their 3.3 V mode), so both buses are real
peripherals: 400 kHz, DMA, clock stretching and SMBus timeout, still with zero level translators and
zero BOM lines. `tests/test_industrial.py::test_field_and_backplane_buses_are_native_i2c` checks the
pads carry the LPI2C functions rather than plain GPIO.

A third bus (LPI2C3) is left reserved on two adjacent EMC pads in case the field-I/O rework wants to
split the analog devices off the backplane bus.

## CAN pad reservation, after the fact

| function | pad | ball | ALT | state |
|---|---|---|---|---|
| FLEXCAN1_TX / RX | `GPIO_EMC_17` / `GPIO_EMC_18` | A4 / B2 | ALT3 | **wired** to U15 |
| FLEXCAN2_TX / RX | `GPIO_EMC_09` / `GPIO_EMC_10` | C2 / G1 | ALT3 | **wired** to U16 |
| FLEXCAN3_TX / RX (CAN-FD) | `GPIO_EMC_36` / `GPIO_EMC_37` | C3 / E4 | ALT9 | reserved, unconnected |

## Pad allocation

The full table is generated into **docs/rt1062-pinmap.md**; this is the field-I/O slice of it. Every
one of these pads is in the **EMC bank** (42 pads, `NVCC_EMC` at 3.3 V) except the two I²C and four
RS-422 pads, which are in `AD_B1`:

| net | pad | ball | GPIO / ALT | | net | pad | ball | GPIO / ALT |
|---|---|---|---|---|---|---|---|---|
| DO0_G | `GPIO_EMC_00` | E3 | GPIO4_IO00 | | ANDON_R | `GPIO_EMC_06` | H5 | GPIO4_IO06 |
| DO1_G | `GPIO_EMC_01` | F3 | GPIO4_IO01 | | ANDON_Y | `GPIO_EMC_07` | H4 | GPIO4_IO07 |
| DO2_G | `GPIO_EMC_02` | F4 | GPIO4_IO02 | | ANDON_G | `GPIO_EMC_08` | H3 | GPIO4_IO08 |
| DI0 | `GPIO_EMC_03` | G4 | GPIO4_IO03 | | ANDON_W | `GPIO_EMC_13` | A6 | GPIO4_IO13 |
| DI1 | `GPIO_EMC_04` | F2 | GPIO4_IO04 | | BID0 | `GPIO_EMC_14` | B6 | GPIO4_IO14 |
| DI2 | `GPIO_EMC_05` | G5 | GPIO4_IO05 | | BID1 | `GPIO_EMC_15` | B1 | GPIO4_IO15 |
| SMBCLK | `GPIO_EMC_12` | H1 | LPI2C4_SCL | | BID2 | `GPIO_EMC_16` | A5 | GPIO4_IO16 |
| SMBDAT | `GPIO_EMC_11` | G3 | LPI2C4_SDA | | SMBALERT# | `GPIO_EMC_23` | G2 | GPIO4_IO23 |
| FIO_SCL | `GPIO_AD_B1_00` | J11 | LPI2C1_SCL | | DAC_LDAC | `GPIO_EMC_24` | D3 | GPIO4_IO24 |
| FIO_SDA | `GPIO_AD_B1_01` | K11 | LPI2C1_SDA | | RS422A_TXD/RXD | `GPIO_AD_B1_06/07` | J12/K10 | LPUART3 |
| | | | | | RS422B_TXD/RXD | `GPIO_AD_B1_02/03` | L11/M12 | LPUART2 |

**15 EMC pads stay free** on top of the six reserved for FlexCAN and the two for LPI2C3, so more
digital channels cost no other bank. The i.MX 8M Nano variant had to spread the same signals over all
16 `GPIO1` pads plus the NAND bank (re-levelled from 1.8 V to 3.3 V) and bit-bang both I²C buses;
here one 42-pad 3.3 V bank holds the whole field side with room left over.

`tests/test_industrial.py::test_field_io_pin_allocation_is_complete_and_unique` asserts every net
above has exactly one pad and no pad carries two nets.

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

1. **Only six of twelve ports are populated.** Ports 7–12 carry +24 V and GND but no signals. The
   reason is measured board area, not the connector (see *What fits in 100 × 100*).
2. **The footprint is generated from a drawing, not from a vendor library.** Every dimension in
   `tools/gen/footprint.RJ45_2X6` is transcribed from GLG-WL-209 and pinned by `tests/test_gen.py`,
   but **nothing has been checked against a physical part**. Print it 1:1 and offer the connector to
   it before committing a panel — in particular the asymmetric shield-tab depths, which are the one
   feature a mirrored transcription would hide.
3. **LCSC stock on C2942265 is thin** (~84 at the time of writing) and it is an Extended part. One
   per board, so a build of any size needs it ordered ahead.
4. **8P8C contact rating assumed 1.5 A.** The drawing gives the contact material (C5210, 0.35 × 0.44)
   but no current rating; 1.5 A is the usual 8P8C figure.
5. **The 4-20 mA loops share the +24 V conductor**, a direct consequence of the common supply pin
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
10. **Analog accuracy is not budgeted end to end.** Two 1 % resistors in parallel for the sense,
    1 % shunts, the DAC's ±2 % reference, the TLV9302's ±2.75 mV Vos (0.29 % of output span) and the
    input side's dependence on the 3.3 V rail as its reference have not been combined into a total
    error figure, and **nothing is calibrated**. Both directions now need per-board calibration
    rather than just the output.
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
16. **The 4-20 mA sink FET dissipates up to 0.576 W into a shorted loop** (28.8 V × 20 mA) in a
    SOT-23, which is above what a SOT-23 handles without real copper under it. Unchanged from the
    previous revision — the topology did not change — but it is a thermal item for layout, and
    four channels can do it at once. *Not analysed or measured.* (see *Outputs*)
17. **The 4-20 mA inputs are 12-bit on the 3.3 V rail, not 16-bit on a reference.** Resolution
    0.157 % of span worst case (was 0.0065 %), and the gain error of every channel is the buck's
    output error because VREFH = VDDA. **Nothing is calibrated** — see #10. A board that needs an
    absolute reading must store a per-board gain and offset.
