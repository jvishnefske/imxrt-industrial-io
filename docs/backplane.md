# Backplane interface — DIN 41612 C/2, 32-way

Connector: **Amphenol 86094327313755ELF**, DIN 41612 style **C/2**, rows **a** and **c** loaded (16
positions each), right-angle male header, through hole, 2.54 mm pitch, **1.5 A per contact**,
LCSC **C464622**. Mates with 86094328314745V1LF on the backplane.

Footprint: KiCad stock `Connector_DIN:DIN41612_C2_2x16_Male_Horizontal_THT` (pads `a1…a16`, `c1…c16`
plus the two flange mounting holes). Checked pad-for-pad against the vendor drawing — see
*Connector variant* and *Placement datum* below.

## Connector variant: …745ELF → …755ELF

The owner's production card (MS1.5 ADL 5500, Mechanical Systems Inc., Wichita KS) carries a header
marked **`AFCI 8609 432 73 13 755 ELF 24 44`**. This board previously specified `…745ELF`
(LCSC C464658). The two are the same part with one field of the 8609 ordering key changed.

The key is printed on the drawing itself (FCI **C-8609-2003 rev G**, ORDERING INFORMATION block):

```
8609 | 4 | 32 | 7 | 3 | 13 | 7 | 4/5/6 | 5 | ELF
  |     |   |    |   |    |    |    |     |    └ lead-free version
  |     |   |    |   |    |    |    |     └ pitch per row, 2.54 mm
  |     |   |    |   |    |    |    └ PERFORMANCE CLASS: 4 = class 3, 5 = class 2, 6 = class 1
  |     |   |    |   |    |    └ options: 7 = no harpoons
  |     |   |    |   |    └ termination: 13 = angled spill (right angle)
  |     |   |    |   └ method of mounting: 3 = standard mounting, style C/2
  |     |   |    └ type of insulator: 7 = 3-row male insulator
  |     |   └ number of contacts: 32
  |     └ rows fitted with contacts: 4 = rows a and c
  └ series 8609
```

So **745 → 755 changes the DIN 41612 performance class from 3 to 2 and nothing else**: same
insulator, same body, same 3 mm angled spill, same 2.54 mm pitch, same flanges. Class 2 is the
higher-durability grade (200 operations + 4 days SO₂ industrial atmosphere + 200 operations, against
class 3's 50 operations with no SO₂ exposure) — the right grade for a rack card in a plant, and it
is Amphenol's core catalogue item rather than the economy one.

| | 86094327313745ELF | 86094327313755ELF |
|---|---|---|
| performance class | DIN 41612 class 3 | **DIN 41612 class 2** |
| termination | 13, angled spill, 3 mm tail | same |
| PCB footprint | identical | identical |
| LCSC | C464658, stock 0 | **C464622, stock 64**, extended library |

**Footprint compatibility: identical.** Both part numbers are generated from the single PCB LAYOUT
view on C-8609-2003 rev G, and LCSC serves that same drawing as the datasheet for both catalogue
entries. The differing digit is in the plating/performance-class field only. The swap needs no PCB
change; the BOM line count is unchanged at 49.

## Placement datum: the housing overhangs the card edge

A DIN 41612 right-angle male is a **card-edge** connector, and its drawing says so: the PCB LAYOUT
view dimensions the hole pattern *from the PCB front edge*, and the plan view dimensions the mating
face *from the mounting-hole centres*. The board edge is therefore a dimensioned feature of the
part, and the housing deliberately hangs off it.

From C-8609-2003 rev G (all dimensioned on the drawing unless noted):

| from | to | mm | view |
|---|---|---|---|
| PCB front edge | row a | **5.3** ±0.1 | PCB LAYOUT |
| row a | mounting-hole centre | **2.54** ±0.1 | PCB LAYOUT |
| mating face | mounting-hole centre | **10.2** +0/−0.2 | plan |
| — | mounting-hole centres, c/c | 48.26 ±0.1 | plan / PCB LAYOUT |
| — | PCB mounting hole Ø | 2.8 +0.1/−0 (flange bore 2.5 MIN ⇒ **M2.5**) | PCB LAYOUT |
| — | contact hole Ø | 1.0 ±0.1 | PCB LAYOUT |
| — | contact field, 15 × 2.54 | 38.1 ±0.06 | PCB LAYOUT |
| — | body depth | 11.1 MAX | end view |
| — | overall length incl. flanges | 54 max | front |

Chaining the first three:

> **card edge → mating face = 10.2 − (5.3 − 2.54) = 7.44 mm**

So **7.44 mm of the 11.1 mm housing hangs off the laminate and 3.66 mm (33 %) sits on it** — only
the two flanges and the tail field are on the card. Layout consequences, all on the rear edge:

```
   y = -7.44 .. 0   housing, off the board (and -7.93 for the courtyard)
   y = 0            CARD EDGE  <- the datum, Edge.Cuts
   y = 2.76         flange mounting holes, Ø2.85 NPTH, 48.26 apart, x 25.865 / 74.125
   y = 5.3          row a
   y = 10.38        row c
   y = 11.66        rear of the courtyard
```

The 7.44 mm is *derived* rather than dimensioned — the drawing never calls out "board edge to mating
face" directly. Three independent cross-checks agree:

1. **The shoulder in the moulding.** On the plan view, calibrated against the 16 tails at 2.54 mm
   pitch (and checked against the dimensioned 10.2, which measures back as 10.07), the shroud steps
   out from ~48.2 mm wide to the 54 mm flange section **7.07 mm** behind the mating face — 0.4 mm in
   front of the derived card edge. That shoulder is what the card edge butts against.
2. **The TERMINATION section.** The three pin rows locate the board plane at 5.3 / 7.84 / 10.38
   (measured 5.5 / 8.1 / 10.7), and the housing lip drops below that plane **≈7.2 mm** in front of
   the mating face.
3. **The owner's photo.** The board edge runs along the moulding shoulder for the whole length of
   the connector: measured, the shoulder sits **0.9 ± 1.6 mm** behind the fitted board-edge line.
   Measuring the overhang directly off the photo gives **≈5.3 mm of an ≈11.2 mm body (≈47 %)**
   against the drawing's 7.44 / 11.1 (67 %); the photo is an oblique hand-held shot and the mating
   face is ~11 mm above the board plane, so it projects toward the camera and reads short. The body
   depth, which lies in the board plane, measures 11.2 mm against the drawing's 11.1 — i.e. the
   scale is right and the shortfall is the out-of-plane projection.

**Card insertion depth.** The card's leading edge stops **7.44 mm short of the mating plane**. Card
guides, the front panel and any rack hardware must leave that 7.44 mm (7.93 mm to the courtyard)
clear of laminate on the rear edge, and nothing may be fitted there. The backplane receptacle
swallows the overhanging shroud as the card seats; the shoulder in the moulding, not the laminate,
takes the insertion load.

## Why this board defines the pinout

The backplane reference (`mechanical-software-inc/MS1_board`, `Kristerj.sch` @ d3b5b30) is an RP2040
I/O board with a 2×20 Raspberry Pi umbilical (J8) and no DIN 41612 header at all. What this board
takes from it is the **electrical convention**, not a pinout: 24 V system rail, low-side discrete
outputs, divider-based 24 V discrete inputs, 150 Ω shunts into an external I²C ADC for 4-20 mA inputs.
The 32-pin assignment below is therefore defined here.

## Pin assignment

Source of truth: `BP_PINOUT` in `design/imx8nano.py`; `tests/test_industrial.py` asserts the counts and
the per-signal assignment, so this table and the schematic cannot drift apart.

| pin | signal | pin | signal |
|---|---|---|---|
| a1 | +24V_IN | c1 | +24V_IN |
| a2 | +24V_IN | c2 | +24V_IN |
| a3 | GND | c3 | GND |
| a4 | GND | c4 | GND |
| a5 | SMBCLK | c5 | GND |
| a6 | SMBDAT | c6 | GND |
| a7 | SMBALERT# | c7 | GND |
| a8 | BID0 | c8 | GND |
| a9 | BID1 | c9 | GND |
| a10 | BID2 | c10 | GND |
| a11 | PRESENT# | c11 | GND |
| a12 | reserved (n/c) | c12 | GND |
| a13 | reserved (n/c) | c13 | GND |
| a14 | reserved (n/c) | c14 | GND |
| a15 | GND | c15 | GND |
| a16 | +24V_IN | c16 | +24V_IN |

Totals: **6 × +24 V, 16 × GND, 10 signals** (3 SMBus, 3 slot ID, PRESENT#, 3 reserved).

Rationale:

* **+24 V on 6 contacts** = 9 A of contact rating against a 3.55 A worst case (below), and the pins sit
  at both ends of the connector so insertion force and current are spread.
* **16 GND returns**, i.e. more ground than power, with **one GND in row c facing every row-a signal**
  (c5…c14). Every signal therefore has an adjacent return for its whole length through the connector.
* **Reserved pins a12–a14** are left unconnected on this card, not grounded, so a later backplane
  revision can assign them without changing installed cards.
* **PRESENT#** is shorted to GND through `R` (`0R`, fit by default); the backplane pulls it up and reads
  it to detect an inserted card. Depopulate the 0 Ω to disable.

### SMBus

3-wire SMBus at **3.3 V** (SMBCLK, SMBDAT, SMBALERT#). All four of the SoC's hardware I²C instances
share the single `NVCC_I2C` supply, which this design keeps at **1.8 V** for the PCA9450 PMIC on I2C1.
Rather than add level translators, the backplane bus is **bit-banged on `NVCC_GPIO1` (3.3 V) pads**
with the Linux `i2c-gpio` driver: `GPIO1_IO14` = SMBCLK, `GPIO1_IO15` = SMBDAT, `GPIO1_IO10` =
SMBALERT#. No translator is needed and none is missing. Bus pull-ups (4k7 to 3V3) and the SMBALERT#
pull-up (10k) are fitted on this card and may be depopulated if the backplane master provides them.
See `docs/field-io.md` "I²C" for the same arrangement on the field analog bus and for what it costs
(~100 kHz, no DMA).

### Slot / board ID

`BID0..2` are pulled up to 3V3 by 10 kΩ on this card and read by `GPIO1_IO00`, `GPIO1_IO01`,
`GPIO1_IO03`. The backplane strapping a pin to GND reads as a `0`, so an unwired slot reads `0b111`
and a fully strapped slot reads `0b000` — 8 slot addresses.

## Power

The board is powered **from the backplane 24 V**, not from USB-C.

```
BP_24V ──┤D6 SS210├── P24V ──┬── D8 SMBJ33CA (TVS to GND)
   a1,a2,a16         (100 V    ├── TPS5430 (U6) ── L ── VBUS_5V ── PCA9450 VSYS / INB*
   c1,c2,c16         series    ├── 2 × 10u/50V + 100n/50V
                     Schottky, └── 0R (F1 position) ── P24V_FIELD → contact 7 of all 12 ports
                     reverse-
                     polarity)
```

* **U6 TPS5430DDAR** (LCSC **C9864**, `Package_SO:TI_SO-PowerPAD-8_ThermalVias`), the same regulator the
  imx6 reference design uses four of. 5.5–36 V in, 3 A, 500 kHz internal high-side FET, external catch
  diode. `EN` is left floating = always enabled (internal pull-up current source); it must **not** be
  tied to the 24 V rail.
* **L = 15 µH** (Sunlord SWPA6045S150MT, LCSC **C83374**, 2.05 A rated / 2.7 A saturation). Calculated:
  `L = Vout·(Vin−Vout)/(Vin·f·ΔI) = 5·19/(24·500k·0.45) = 17.6 µH` for 30 % ripple at 1.5 A, so 15 µH
  gives ~0.53 A ripple — inside the part's rating with margin.
* **Feedback**: VSENSE reference is 1.221 V. `(10k + 4k7) / 4k7` → `1.221 × (1 + 14.7/4.7) = 5.04 V`
  (+0.8 %). Built from existing BOM lines rather than adding a divider pair.
* **Catch diode D7: SS210** (LCSC **C14996**, SMA, JLC basic), the same 100 V part as the series input
  block and the field flyback — one BOM line for all three. TI's reference design uses a 40 V part
  (B340A), but the input TVS clamps at 53.3 V, so a 40 V diode would avalanche inside its own
  protection envelope. The cost is ~0.3 W: Vf 0.85 V at 2 A against a 40 V part's 0.55 V, so roughly
  **0.9 W at the 1.5 A design point** (≈0.6 W at a realistic 1.0 A). This is the dominant loss in the
  converter — give the SMA real copper.
* **Bootstrap**: 10 nF BOOT→PH (LCSC C15195).
* **F1 position**: the 0 Ω between `P24V` and `P24V_FIELD` is the place to fit a fuse for the field
  wiring; see *Open items*.

### Current budget at 24 V

| load | at | worst case | reflected to 24 V |
|---|---|---|---|
| SoC + LPDDR4 + PHY + PMIC losses | 5 V | 1.0 A (5 W) | 0.245 A (85 % buck η) |
| 6 × discrete output, at the per-channel budget | 24 V field | 6 × 0.5 A | 3.000 A |
| 8 × 4-20 mA in + 4 × 4-20 mA out | 24 V field | 12 × 20 mA | 0.240 A |
| 12 × digital input, IEC Type 1 load | 24 V field | 12 × 4.40 mA | 0.053 A |
| andon LEDs + indicators | 3.3 V | 30 mA | 0.010 A |
| | | | **3.55 A** |

6 contacts × 1.5 A = **9 A**, so 2.53× margin on a worst case where every output is on, every loop is
at 20 mA and all twelve inputs are energised.
`tests/test_industrial.py::test_backplane_24v_contacts_cover_the_current_budget` recomputes the whole
total from `N_DO` / `N_DI` / `N_AI` / `N_AO` and fails if the contact count stops covering 2× it.

**0.5 A per discrete output is a backplane number, not a FET number.** The HL2310A would do 2.4 A at
100 °C and the SOT-23 package ~1.0 A thermally; what caps a channel is its share of the 4.5 A the
six contacts allow at the 2× rule. **One** channel may still be loaded to 1.0 A as long as the card
total stays under budget — `test_the_do_channel_budget_is_what_the_contacts_allow` checks that the
headroom is actually there.

**This table is why the card has 12 inputs and 6 outputs.** The area freed by removing the Ethernet
magjack and the JTAG header was enough for a seventh populated port either way; six more inputs add
**26 mA** and land at 3.55 A, while six more outputs would add **3.0 A** and land at 6.55 A — past
the 4.5 A the 2× rule allows on six contacts, and past the 9 A absolute at any sane derating. Twelve
outputs need more 24 V contacts (a C/3 or a second connector), not more board.

### Field 24 V distribution and the F1 position

`P24V_FIELD` feeds **contact 7 of all twelve ports** (docs/field-io.md), fitted whether the port is
populated or not.

| limit | value | source |
|---|---|---|
| per 8P8C contact | **1.5 A** *(assumed — the drawing gives no rating)* | usual 8P8C figure |
| per port, as built | ≤ 0.5 A (one discrete-output channel) | the DO budget above |
| whole card, worst case | **3.55 A** | the table above |
| F1 position | 0 Ω link, **no fuse fitted** | see *Open items* |

A **4 A PTC or a 5 A slow-blow** in the F1 position between `P24V` and `P24V_FIELD` is the right
part: above the 3.55 A worst case, below the 9 A the contacts can carry, and it protects every
field conductor on the card from one place. The 0 Ω is what ships today.

## USB-C after the change

USB-C is **data / OTG only**. Its VBUS pins now land on `USB_VBUS`, which drives only the USB1_VBUS
sense divider (3 × 10k = 30 k, HDG Table 8 #2), the USBLC6 ESD array and a 1 µF cap. A `0R`
(**DNP by default**) bridges `USB_VBUS` to `VBUS_5V` so the board can be bench-powered from USB-C with
the backplane unplugged. The CC resistors stay as 2 × 4k7 pull-downs (UFP/sink), so a host still
supplies VBUS for OTG-device use.

## Board outline

**100 × 100 mm** (`board.BOARD_X`, `board.BOARD_Y`) — JLCPCB's lowest 6-layer price tier. The front
edge belongs entirely to the field I/O block; the other three carry everything else:

* **front edge** (y = 100): the **one** 12-port RJ45 block (Glgnet 45048-99M111, C2942265), centred.
  Body 87.18 mm wide, courtyard **89.66 × 32.75 mm** (the shield-tab pads overhang the body), mating
  face **flush with the edge**. That is **29 % of the board** and it leaves 5.17 mm at each end —
  nothing else fits there;
* **rear edge** (y = 0): the DIN 41612 header, centred — 43.2 mm of pads, 54.9 mm of courtyard,
  placed at x 22.55…77.44, on its **card-edge datum**: the housing overhangs the edge by 7.44 mm
  (courtyard 7.93 mm) and only y 0…11.66 of the card is spent on it, of which y 0…3.66 is under the
  body (see *Placement datum* and *Both card-edge connectors are placed on a datum*);
* **left edge** (x = 0): the UART console JST, USB-C (rotated 270° so its opening faces −x) and the
  microSD, all between the rear M3 keep-out (y ≤ 8) and the relocated front one (y 57.5…65.5);
* **right edge** (x = 100): the andon LED stack beside the field block at x ≈ 97, y 71…83. The
  16 × 21.5 mm the Ethernet magjack used to hold at y ≈ 27…49 is now the two **DNP pad clusters** —
  TP1–TP6 (PHY MDI breakout) at (85…91, 29…32) and TP7–TP14 (JTAG/SWD) at (84…93, 41…44) — plus the
  second digital-input front end that port 7 needed.

### The mounting holes had to move

The four M3 holes are no longer one per corner. The front pair moved from **(4, 96) and (96, 96)** to
**(4, 61.5) and (96, 61.5)** (`board.HOLE_FRONT_Y`); the rear pair is unchanged at (4, 4) and (96, 4).

The arithmetic, checked by `tests/test_pcb.py::test_the_field_block_owns_the_whole_front_edge` and
`test_four_grounded_corner_holes`:

* the block's courtyard is 89.66 mm of a 100 mm edge, so 5.17 mm is left at each end;
* an M3 keep-out is 8 mm across (`board.Grid.HOLE_KEEPOUT` = 4.0, around a 6 mm pad), so it does not
  fit beside the block in *x* at any inset;
* the courtyard reaches back to y 66.6, so 61.5 + 4.0 = 65.5 clears it by 1.1 mm — that is the
  rearmost the holes could have stayed and the frontmost they can now be.

The card is therefore supported over y 4…61.5 and the connector end overhangs 38 mm. In a rack the
front panel carries that end; on a bench, support it. This is a real mechanical change and the
alternative is a 100 × 160 mm outline.

### Both card-edge connectors are placed on a datum, not searched for

Neither of the two card-edge parts may be left to the first-fit placer. `EDGE_TOL` allowed 2 mm of
slop (the right figure for a USB-C shell, where the overhang is the connector's own business) and
the occupancy grid's `edge=0.3` floor stopped any search from reaching the edge at all, so both
parts sat short of it — the DIN header by **0.96 mm** and the field block by **0.63 mm**.

Both are now computed: `board.EDGE_FLUSH = ("J6", "J7")`, `board.flush_centre()` returns the bbox
centre that puts the part's **card-edge datum** on the edge, and `Grid.place_at()` marks that exact
cell set or raises — the nearest free cell is the wrong answer for a part whose position is
determined. What differs is where each part's datum is:

| | J7, 12-port field block | J6, DIN 41612 C/2 |
|---|---|---|
| datum | the mating face | the **card edge**, 7.44 mm behind the mating face |
| on the laminate | the whole housing | the flanges + tail field only (3.66 of 11.1 mm) |
| courtyard vs edge | ends at the edge | crosses it by **7.93 mm** |

`board.EDGE_OVERHANG = ("J6",)` is the single documented exception to "a courtyard stays on the
board", and `board.din_card_edge()` derives the datum from the footprint's own row-a pads
(datum = row a − 5.3) rather than a hard-coded offset, so changing the footprint moves the datum
with it. The datum measures **0.0000 mm** on the rear edge.

Making the DIN header's *face* flush instead — which is what this board did up to 6ecdc7f — put the
whole housing on the card, moved every contact 7.44 mm inboard and left the shroud nothing to plug
into. The header moved 7.93 mm rearward when this was fixed; the ~7.9 × 55 mm that freed up on the
rear edge went back to the first-fit crowd (148 parts re-flowed, no overlaps).

Three tests hold it: `test_j6_housing_overhangs_the_rear_edge_on_the_card_edge_datum` pins the datum
at 0 ± 0.1 mm *and* checks the overhang is 7.44 mm and every dimensioned feature is at its drawing
distance from the edge; `test_every_flush_connector_is_actually_flush` measures each entry in
`EDGE_FLUSH` at its own datum; and `test_stock_din41612_footprint_matches_the_amphenol_drawing`
checks the stock footprint pad-for-pad against C-8609-2003 rev G, which is what retired the
"footprint equivalence unverified" assumption this document used to carry.

The overhang exception buys the **body** only. Copper and holes stay inside the outline: the nearest
pad edge is 4.5 mm behind the board edge and the flange holes 1.34 mm, both far inside the 0.2 mm
copper-to-edge rule. KiCad DRC reports **no violation of any kind against J6** — no courtyard-
crossing-edge warning, no silk clipping (the stock footprint's silk starts 0.5 mm inside the edge).

One consequence had to be fixed in the footprint: the field block drew its front silk line and its
F.Fab value text 0.15 mm *ahead* of the mating face, which with a flush face is off the laminate
(DRC *silkscreen clipped by board edge*, 2 new warnings). Both moved 0.15 mm behind it instead.

### Why the magjack was not on the front edge

Of historical interest now that J1 is gone: it was never a question of millimetres. The field block
takes the whole front edge and the magjack needed 16.5 mm of it, so it lived on the right edge — and
that right-edge area is what paid for port 7 when the jack came off (docs/field-io.md).

Interior: the two BGAs sit at (58, 52) and (33, 52) on B.Cu with an 11.5 mm channel between them, and
`board.BGA_CHANNEL` keeps multi-pin parts 2 mm clear of both shadows for the fan-out
(docs/stackup.md). With the field block in place the F.Cu grid runs at **83.4 %** occupancy, which is
why `Grid.R` dropped to 0.25 mm and `Grid.MARGIN` to 0.15 mm — see docs/stackup.md "Placement
density". Anchored parts (the andon stack, the two DNP pad clusters) are placed *before* the first-fit
crowd now; otherwise ~380 passives flow into the area J1 freed and push the anchored parts to
whatever is left, which for a probe pad defeats the point.

4 × M3 grounded mounting holes stay 4 mm in from each corner (`board.hole_centres()`).

## Open items / assumptions

1. ~~**Footprint equivalence unverified.**~~ **Closed.** `DIN41612_C2_2x16_Male_Horizontal_THT` was
   checked against FCI drawing C-8609-2003 rev G and matches it: 32 contacts on 2.54 mm in rows a
   and c 5.08 apart, 15 × 2.54 = 38.1 field, Ø1.0 contact holes, two Ø2.85 NPTH flange holes 48.26
   apart and 2.54 in front of row a, F.Fab reaching the mating face 12.74 in front of row a, body
   54 max. `tests/test_pcb.py::test_stock_din41612_footprint_matches_the_amphenol_drawing` asserts
   all of it, so a stock-library change cannot undo it silently. One conservative difference
   remains: the stock F.Fab draws the body 12.74 mm deep from the mating face to the row-a line,
   where the real moulding is 11.1 mm — the fab outline is 1.64 mm larger than the part, never
   smaller, and the courtyard is drawn from the F.Fab, so the placer reserves slightly too much
   rather than too little.
2. **The TPS5430's own 40 V VIN absolute maximum is still below the 53.3 V TVS clamp.** Every diode on
   a 24 V node is now 100 V (SS210), so the buck IC is the single remaining part under-rated against
   its own clamp. No 600 W TVS stands off a 19.2–30 V rail *and* clamps below 40 V — the clamping
   factor does not allow it. The mitigation in place is the series input Schottky plus ~20 µF of bulk,
   which holds VIN down while the TVS absorbs the energy; **this has not been verified by analysis or
   test.** A 55 V-class buck (MP2459, 0.5 A) or a series input choke would close it properly.
3. **No fuse fitted.** The F1 position carries a 0 Ω link. That mattered less when four ports left
   the card; it matters more now that twelve contacts export +24 V. Fit a 4 A PTC or a 5 A slow-blow
   (see *Field 24 V distribution* above) unless the rack has per-slot protection upstream.
4. **`NVCC_I2C` is kept at 1.8 V**, so the SMBus is bit-banged rather than on hardware I²C. Moving the
   whole bank to 3.3 V would free four GPIOs and give 400 kHz hardware I²C, but the PCA9450 SCL/SDA
   absolute-maximum rating has not been read from the datasheet and the bank is shared by all four
   I²C instances. Keeping 1.8 V is the no-risk option.
6. **Hot-swap is not supported.** There is no sequencing, inrush limiting or staggered-contact scheme;
   the card must be inserted with backplane power off.
