# Backplane interface — DIN 41612 C/2, 32-way

Connector: **Amphenol 86094327313745ELF**, DIN 41612 style **C/2**, rows **a** and **c** loaded (16
positions each), right-angle male header, through hole, 2.54 mm pitch, **1.5 A per contact**,
LCSC **C464658**. Mates with 86094328314745V1LF on the backplane.

Footprint: KiCad stock `Connector_DIN:DIN41612_C2_2x16_Male_Horizontal_THT` (pads `a1…a16`, `c1…c16`
plus two unnamed board-lock posts). **Assumed** equivalent to the Amphenol part — see *Assumptions*.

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

* **+24 V on 6 contacts** = 9 A of contact rating against a ~1.4 A worst case (below), and the pins sit
  at both ends of the connector so insertion force and current are spread.
* **16 GND returns**, i.e. more ground than power, with **one GND in row c facing every row-a signal**
  (c5…c14). Every signal therefore has an adjacent return for its whole length through the connector.
* **Reserved pins a12–a14** are left unconnected on this card, not grounded, so a later backplane
  revision can assign them without changing installed cards.
* **PRESENT#** is shorted to GND through `R` (`0R`, fit by default); the backplane pulls it up and reads
  it to detect an inserted card. Depopulate the 0 Ω to disable.

### SMBus

3-wire SMBus at **3.3 V** (SMBCLK, SMBDAT, SMBALERT#). The SoC I²C pads are all in the single
`NVCC_I2C` bank, which this design keeps at **1.8 V** for the PCA9450 PMIC on I2C1, so the backplane
bus is level-shifted — see *Open items*. Bus pull-ups (4k7 to 3V3) and the SMBALERT# pull-up (10k) are
fitted on this card and may be depopulated if the backplane master provides them. SMBALERT# is read by
`GPIO1_IO10` (NVCC_GPIO1 = 3.3 V), so the alert line needs no shifting.

### Slot / board ID

`BID0..2` are pulled up to 3V3 by 10 kΩ on this card and read by `GPIO1_IO00`, `GPIO1_IO01`,
`GPIO1_IO03`. The backplane strapping a pin to GND reads as a `0`, so an unwired slot reads `0b111`
and a fully strapped slot reads `0b000` — 8 slot addresses.

## Power

The board is powered **from the backplane 24 V**, not from USB-C.

```
BP_24V ──┤D6 SS54├── P24V ──┬── TPS5430 (U6) ── L ── VBUS_5V ── PCA9450 VSYS / INB*
   a1,a2,a16        (series   ├── 2 × 10u/50V + 100n/50V
   c1,c2,c16        Schottky, └── 0R (F1 position) ── P24V_FIELD → RJ45 field 24 V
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
* **Bootstrap**: 10 nF BOOT→PH (LCSC C15195).
* **F1 position**: the 0 Ω between `P24V` and `P24V_FIELD` is the place to fit a fuse for the field
  wiring; see *Open items*.

### Current budget at 24 V

| load | at | worst case | reflected to 24 V |
|---|---|---|---|
| SoC + LPDDR4 + PHY + PMIC losses | 5 V | 1.0 A (5 W) | 0.25 A (85 % buck η) |
| 3 × discrete output, DMN10H220L limit | 24 V field | 3 × 0.33 A | 1.0 A |
| 2 × 4-20 mA loop | 24 V field | 2 × 20 mA | 0.04 A |
| andon LEDs + indicators | 3.3 V | 30 mA | 0.01 A |
| | | | **≈ 1.3 A** |

6 contacts × 1.5 A = **9 A**, so ~7× margin; even a single contact would carry it. The pin count is
driven by return-path quality and insertion-wear headroom, not by the current.

## USB-C after the change

USB-C is **data / OTG only**. Its VBUS pins now land on `USB_VBUS`, which drives only the USB1_VBUS
sense divider (3 × 10k = 30 k, HDG Table 8 #2), the USBLC6 ESD array and a 1 µF cap. A `0R`
(**DNP by default**) bridges `USB_VBUS` to `VBUS_5V` so the board can be bench-powered from USB-C with
the backplane unplugged. The CC resistors stay as 2 × 4k7 pull-downs (UFP/sink), so a host still
supplies VBUS for OTG-device use.

## Board outline

Grown from 100 × 100 mm to **120 × 140 mm** (`board.BOARD_X`, `board.BOARD_Y`):

* **rear edge** (y = 0): the DIN 41612 header, centred — 43.2 mm of pads, 54.8 mm of courtyard,
  placed at x 32.6…87.4, mating face 1.2 mm inside the edge;
* **front edge** (y = 140): the four field-I/O RJ45s on 18 mm centres (16.4 mm courtyard each) at
  x 9.3…79.7, jacks 1.1 mm inside the edge, with the Ethernet magjack to their right at x 86…102;
* **left edge**: USB-C, microSD and the two JST debug connectors;
* **front-right corner**: the andon stack at x 114.3…117.7, y 105…119;
* the extra 40 mm of height carries the 24 V input stage and the field I/O circuits.

Both the DIN 41612 C/2 and the 8P8C footprints place their pads at one end of the body, so at
rotation 0 the DIN header's mating face is at −y and the RJ45's at +y. That is why the backplane header
goes on the rear edge and the jacks on the front edge with **no rotation** — rotating the jacks 180°
would aim them into the board. `tests/test_pcb.py::test_edge_connectors_reach_their_board_edge` asserts
each placed courtyard actually reaches its intended edge without overhanging, and
`test_edge_connector_courtyards_do_not_collide` asserts the six edge connectors fit side by side.

4 × M3 grounded mounting holes stay 4 mm in from each corner (`board.hole_centres()`).

## Open items / assumptions

1. **Footprint equivalence unverified.** `DIN41612_C2_2x16_Male_Horizontal_THT` is KiCad's Harting-based
   C/2 footprint; the Amphenol 86094327313745ELF drawing has not been checked against it. Verify pad
   pattern, body outline and board-lock positions before fabrication.
2. **Catch/flyback diode voltage rating.** See `docs/field-io.md` — the 40 V SMA Schottky is below the
   TVS clamp voltage, which is why it is an open item rather than a settled choice.
3. **No fuse fitted.** The F1 position carries a 0 Ω link. A rack with per-slot protection upstream
   makes that acceptable; a card feeding field wiring directly should get a real fuse or PTC.
4. **I²C level shifting not yet in the schematic.** The SMBus and the field analog bus both need a
   1.8 V ↔ 3.3 V translator; the part is not selected yet (`docs/field-io.md`, Open items). Until then
   `SMBCLK`/`SMBDAT` reach only their pull-ups.
5. **`NVCC_I2C` is kept at 1.8 V.** Moving the whole I²C bank to 3.3 V would delete the translators, but
   the PCA9450 SCL/SDA absolute-maximum rating has not been read from the datasheet, and the bank is
   shared by all four I²C instances. Keeping 1.8 V is the no-risk option.
6. **Hot-swap is not supported.** There is no sequencing, inrush limiting or staggered-contact scheme;
   the card must be inserted with backplane power off.
