# Backplane interface — DIN 41612 C/2, 32-way

Connector: **Amphenol 86094327313755ELF**, DIN 41612 style **C/2**, rows **a** and **c** loaded (16
positions each), right-angle male header, through hole, 2.54 mm pitch, **1.5 A per contact**,
LCSC **C464622**. Mates with an 8609-series C/2 female on the backplane.

### Connector variant: why …755ELF and not …745ELF

The owner's production card (MS1.5 ADL 5500) carries a header marked
`AFCI 8609 432 73 13 755 ELF 24 44` = Amphenol **86094327313755ELF**. This board specified
…745ELF until that was checked.

Reading the ORDERING INFORMATION block on FCI drawing **C-8609-2003 rev G**, the two differ in
exactly one field — PERFORMANCE CLASS, `5` = DIN 41612 class 2 against `4` = class 3 — and in
nothing else: same insulator, same body, same `13` angled spill with a 3 mm tail, same 2.54 mm
pitch, same flanges. LCSC serves that one drawing as the datasheet for both catalogue entries, so
**the PCB footprint is identical and the swap needs no layout change**.

Class 2 is also the better part for a plant: 200 operations + 4 days SO₂ industrial atmosphere +
200 operations, against class 3's 50 operations with no SO₂ exposure. It is the better-stocked one
too — LCSC **C464622** has 64 in the extended library where C464658 has 0.

The swap left the unique BOM line count unchanged (the count itself is 44 today, `bom/unique_parts.csv`).

Footprint: **generated from the part's own EDA model** — DigiKey
<https://www.digikey.com/en/models/1525750>, the Ultra Librarian `CONN_86094327313755ELF_AMP`,
vendored verbatim in `data/` and reproduced by `tools/gen/footprint.py::emit_din41612_c2` as
`imx8nano:DIN41612_C2_8609_Horizontal` (pads `a1…a16`, `b1…b16`, `c1…c16` plus two unnamed flange
holes). The board used KiCad's stock Harting-based C/2 footprint until the owner compared it with
that model and found discrepancies: the vendor model **drills all three rows** (48 holes, the
drawing's recommended pattern, one layout for every C/2 loading) where stock drilled only the 32
loaded contacts, and it uses **1.0922 mm holes in 1.6002 mm pads** where stock used 1.0 in 1.55.
Rows a + c are the loaded ones — the STEP model on the same DigiKey page has exactly 32 pin solids
in two rows 5.08 mm apart — so row b is drilled but empty and carries no net.
`tests/test_gen.py::test_din41612_reproduces_the_digikey_model` holds the generated footprint pad
for pad to the vendored download; `tests/test_pcb.py::test_din41612_footprint_matches_the_amphenol_drawing`
holds it to FCI drawing C-8609-2003 rev G.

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

* **+24 V on 6 contacts** = 9 A of contact rating against a 4.26 A worst case (below), and the pins sit
  at both ends of the connector so insertion force and current are spread.
* **16 GND returns**, i.e. more ground than power, with **one GND in row c facing every row-a signal**
  (c5…c14). Every signal therefore has an adjacent return for its whole length through the connector.
* **Reserved pins a12–a14** are left unconnected on this card, not grounded, so a later backplane
  revision can assign them without changing installed cards.
* **PRESENT#** is shorted to GND through `R` (`0R`, fit by default); the backplane pulls it up and reads
  it to detect an inserted card. Depopulate the 0 Ω to disable.

### SMBus

3-wire SMBus at **3.3 V** (SMBCLK, SMBDAT, SMBALERT#), on **hardware LPI2C4**:
`GPIO_EMC_12` = SMBCLK (ALT2 LPI2C4_SCL), `GPIO_EMC_11` = SMBDAT (ALT2 LPI2C4_SDA),
`GPIO_EMC_23` = SMBALERT# (GPIO4_IO23). Bus pull-ups (4k7 to 3V3) and the SMBALERT# pull-up (10k) are
fitted on this card and may be depopulated if the backplane master provides them.

**Changed on the `rt1062` branch.** On the i.MX 8M Nano variant all four of the SoC's hardware I²C
instances shared one `NVCC_I2C` supply, which had to stay at 1.8 V for the PCA9450 PMIC, so this bus
was bit-banged on 3.3 V GPIO with the Linux `i2c-gpio` driver (~100 kHz, no DMA). The RT1062 has four
LPI2Cs spread across pad banks that are all in the single 3.3 V `NVCC_GPIO`/`NVCC_EMC` domain, so the
bus is a real peripheral again: 400 kHz, DMA, clock stretching, SMBus timeout. No level translator is
needed and none is missing. It is one of two I²C buses on the card: the field analog bus on LPI2C1
(`FIO_SCL`/`FIO_SDA`) went with the MCP4728 DACs it served (the 4-20 mA outputs are a PWM setpoint now,
docs/field-io.md "4-20 mA outputs"), and `GPIO_SD_B1_04/05` carry the user-facing Qwiic bus of J4 instead
(docs/field-io.md "I²C — two hardware LPI2C buses"), kept off this one so a hot-plugged sensor cannot
hang the backplane management bus.

### Slot / board ID

`BID0..2` are pulled up to 3V3 by 10 kΩ on this card and read by `GPIO_EMC_14`, `GPIO_EMC_15`,
`GPIO_EMC_16` (GPIO4_IO14..16). The backplane strapping a pin to GND reads as a `0`, so an unwired slot reads `0b111`
and a fully strapped slot reads `0b000` — 8 slot addresses.

## Power

The board is powered **from the backplane 24 V**, not from USB-C.

```
BP_24V ──┤D6 SS210├── P24V ──┬── D8 SMBJ33CA (TVS to GND)
   a1,a2,a16         (100 V    ├── TPS5430 (U6) ── L2 ── VDD_3V3 ── the whole board
   c1,c2,c16         series    ├── 2 × 10u/50V + 100n/50V
                     Schottky, └── 0R (F1 position) ── P24V_FIELD → contact 7 of all 12 ports
                     reverse-
                     polarity)
```

**One stage, 24 V → 3.3 V** (changed on the `rt1062` branch). The i.MX 8M Nano variant made 5 V here
and let the PCA9450 PMIC derive VDD_SOC, VDD_ARM, NVCC_DRAM, the 1.8 V domains and 3.3 V from it. The
RT1062 needs only 3.3 V — its core rail comes from an on-chip DCDC fed from the same 3.3 V — and with
USB-C demoted to device-only nothing else on the board wants 5 V, so the intermediate rail is gone
along with the PMIC. See docs/requirements.md sec. 2.

* **U6 TPS5430DDAR** (LCSC **C9864**, `Package_SO:TI_SO-PowerPAD-8_ThermalVias`), the same regulator the
  imx6 reference design uses four of. 5.5–36 V in, 3 A, 500 kHz internal high-side FET, external catch
  diode. `EN` is left floating = always enabled (internal pull-up current source); it must **not** be
  tied to the 24 V rail.
* **L2 = 10 µH** (cjiang FNR6045S100MT, LCSC **C168076**, JLC extended: 10 µH ±20 % at 100 kHz 1 V,
  DCR 48 mΩ typ / **62 mΩ max**, **Isat 3.2 A guaranteed** (3.5 A typ; inductance down ~30 %),
  **Irms 2.45 A guaranteed** (2.7 A typ; 40 K rise from 20 °C ambient), SRF 15 MHz min, −40…+125 °C
  including self-heating, shielded, 6.0 × 6.0 ± 0.3 × 4.5 max mm). Its recommended land (2.8 mm gap,
  1.7 × 5.7 mm pads) is identical to the stock `L_Sunlord_SWPA6045S` footprint. The design uses the
  guaranteed column, not the 3.5 / 2.7 A typical figures LCSC's listing shows. It is **the same part
  as L1 on the RT1062's on-chip DCDC** — one inductor line for both converters. It replaces the
  15 µH SWPA6045S (C83374), which JLCPCB no longer lists, and the DMBJ PNLS6045-100M (C2849537,
  4.5 A, 57 mΩ) that stood in between; the swap saves no extended-line fee (both are extended, same
  land, same count). The datasheet says *"inductor values for use with the TPS5430 are in the range
  of 10 µH to 100 µH"*, so 10 µH is the **bottom of the range**: SLVS632L eq. 4 at 28.8 V in, 3.3 V
  out, 3 A, 500 kHz gives L_MIN = 9.74 µH for K_IND = 0.2 and 6.49 µH for K_IND = 0.3
  (`design/buck_comp.py`).
  * Ripple is `Vout·(1−D)/(L·f) = 3.3 × 0.8625 / (10 µ × 500 k) = 0.57 A` p-p at 24 V in and
    0.58 A at 28.8 V. It was 0.38 A with 15 µH; the higher ripple is the price of the single
    inductor line. The loop compensation (R1/R2/R3/C6/C7/C4 and the eight 10u/50V output capacitors,
    below) does not move: L is still 10 µH ±20 %, so F_LC and the zeros are unchanged.
  * At the **0.7 A design point** (the board's own load is about 0.49 A typical) the peak is
    1.07 A by eq. 6, and the converter stays in continuous conduction above about 0.29 A of load.
    The part dissipates 26–33 mW there (48–62 mΩ).
  * **This is not a 3 A inductor.** At the regulator's **full 3 A**: I_PK = 3.365 A (eq. 6),
    I_RMS = 3.007 A (eq. 5); the worst corner (Vin 28.8 V, L −20 % = 8 µH, f_sw 400 kHz) is
    **3.57 A peak, which exceeds the 3.2 A Isat by 11 %**, and 3.01 A RMS is over the 2.45 A Irms.
    The 10 µH *value* is right and the *current* is not. The compensating change is a **load limit:
    the 3.3 V rail is limited to `I_LOAD_LIMIT` = 2.0 A** (`design/buck_comp.py`, from
    `i_load_limit()`: Isat / 1.2 less the worst-corner ripple half-swing). At 2.0 A the worst-corner
    peak is 2.57 A against the 2.67 A (= 3.2 / 1.2) that keeps a 20 % saturation margin, Irms is
    2.01 A against 2.45 A, and the part dissipates up to 0.25 W (62 mΩ). K_IND at 2 A nominal is
    0.29. The card's own worst case is **0.93 A** (the 0.7 A design point plus the 0.226 A Qwiic
    cable), worst-corner peak 1.50 A, i.e. Isat is 2.1× that — the limit costs the card nothing; it
    only removes the regulator's headroom above 2 A.
  * **Limits of that margin, stated plainly.** The TPS5430's high-side current limit is
    4.0 / 5.0 / 6.0 A min/typ/max, so on a dead short the inductor saturates *inside* the
    current-limit window (Isat 3.2 A here, 1.3 A lower than the PNLS6045's 4.5 A; the 15 µH part
    had 2.5–2.7 A): a hard short can saturate it before the cycle-by-cycle limit trips. No 6 × 6 mm
    10 µH part at JLC clears 6 A; the ones that do are 12 × 12 mm (e.g. SXN SMDRI127-100MT, C9904,
    9 A). Unlike the PNLS6045, this datasheet does publish an Irms, so continuous load is checked
    thermally on paper (2.01 A at the limit, under 2.45 A); but the catalogue has **no
    L-versus-current curve for the 6045 and no core-loss data**, so the inductance at 2 A or 3 A is
    unknown — only that it has fallen ~30 % at the saturation current.
* **Minimum on-time** is the tightest spec on this converter now: `D ≈ 3.3/24 = 13.75 %`, so
  **275 ns** at 500 kHz against the TPS5430's roughly 200 ns minimum controllable on-time. It
  depends on Vin and Vout only, so the inductor change did not move it.
  `tests/test_industrial.py::test_buck_minimum_on_time_has_margin` pins it.
* **Output filter: 8 × 10u/50V 1206, all ceramic** — no polymer or electrolytic can. The datasheet
  wants the LC resonance at or below 7 kHz, i.e. at least 51.7 µF with 10 µH and 64.6 µF with the
  inductor at −20 % (8 µH); the eight are 77.6 µF derated (six, as fitted behind the 15 µH, were
  58.2 µF). With the decoupling that is on `VDD_3V3` anyway the effective Co is 117.6 µF, so
  F_LC = 4.64 kHz, and it stays under 7 kHz (6.70 kHz) with 40 % of the estimated capacitance
  removed *and* L at −20 %. Capacitive output ripple is under 5 mV.
* **Feedback and compensation** (SLVS632L sec. 7.2.3 "Circuit Using Ceramic Output Filter
  Capacitors", eq. 16–23, re-run for this LC in `design/buck_comp.py`; every value is an existing
  basic BOM line). VSENSE reference is 1.221 V.

  | element | built from | nets |
  |---|---|---|
  | R1 = 1395 Ω | 1k5 ∥ (10k + 10k) | `VDD_3V3` – `BUCK_FB`, the series pair via `BUCK_FB_A` |
  | R2 = 810 Ω | (1k5 ∥ 1k5) + (120R ∥ 120R) | `BUCK_FB` – `BUCK_FB_B` – GND |
  | R3 = 60 Ω | 120R ∥ 120R | `BUCK_FB_Z` – GND |
  | C6 = 10 nF | 10n | across R1 |
  | C7 = 880 nF | 4 × 220n | `BUCK_FB` – `BUCK_FB_Z` |
  | C4 = 1 nF | 1n | `BUCK_FB` – GND |

  `Vout = 1.221 × (1 + 1395.3/810) = 3.324 V` (+0.7 %), 3.23–3.42 V at the reference limits with
  1 % resistors, comfortably above the 3.0 V minimum of `DCDC_IN` and `NVCC_GPIO` (DS Table 10);
  divider current 1.5 mA. Fz2 = 11.41 kHz = 2.46 × F_LC (target 2.5, band 2.3–2.7), Fz1 = 3.01 kHz
  = 0.65 × F_LC (target 0.7), Fp1 = 353 Hz against a 356 Hz target. `tests/test_economy.py` runs
  the equations against the placed parts and
  `tests/test_industrial.py::test_buck_feedback_divider_gives_3v3` recomputes Vout from the
  placed divider. **The loop has not been simulated or measured: a load-step check on the first
  board is required.** This is also no longer TI's exact Figure 7-11 operating point (15 µH); it
  is the same procedure at 10 µH.
* **Catch diode D7: SS210** (LCSC **C14996**, SMA, JLC basic), the same 100 V part as the series input
  block and the field flyback — one BOM line for all three. TI's reference design uses a 40 V part
  (B340A), but the input TVS clamps at 53.3 V, so a 40 V diode would avalanche inside its own
  protection envelope. The cost is ~0.3 W: Vf 0.85 V at 2 A against a 40 V part's 0.55 V, so roughly
  **0.37 W at the 0.5 A average** this rail actually draws — a third of what it dissipated on the 5 V
  rail, because the output current is lower. Still the dominant loss in the converter; give the SMA
  real copper.
* **Bootstrap**: 10 nF BOOT→PH (LCSC C15195).
* **F1 position**: the 0 Ω between `P24V` and `P24V_FIELD` is the place to fit a fuse for the field
  wiring; see *Open items*.

### Current budget at 24 V

| load | at | worst case | reflected to 24 V |
|---|---|---|---|
| MCU + PHY + flash + microSD + logic | 3.3 V | 0.7 A (2.3 W) | 0.113 A (85 % buck η) |
| **12** × discrete output, at the per-channel budget | 24 V field | 12 × **0.3 A** | 3.600 A |
| **16** × 4-20 mA in | 24 V field | 16 × 20 mA | 0.320 A |
| **6** × 4-20 mA out | 24 V field | 6 × 20 mA | 0.120 A |
| LM2904 supply rail (CJ431 shunt, 4 x 4k7 from the field rail) | 24 V field | 18 mA at 30 V | 0.018 A |
| **18** × digital input, IEC Type 1 load | 24 V field | 18 × 4.40 mA | 0.079 A |
| andon LEDs + indicators | 3.3 V | 30 mA | 0.010 A |
| | | | **4.26 A** |

6 contacts × 1.5 A = **9 A**, so **2.11× margin** on a worst case where all twelve outputs are on,
all sixteen input loops and all six output loops are at 20 mA, the op-amp rail is at its 30 V worst
case and all eighteen inputs are energised. That margin is what sets the per-channel output budget —
see below. (The total was 4.12 A in the intermediate build that had no 4-20 mA outputs, and 4.24 A
with the first six; the new outputs, FlexPWM + LM2904 on an 8.6 V CJ431 rail, are in
docs/field-io.md "4-20 mA outputs". The op-amp rail term is `ao_pwm.rail_currents(30 V)`, not a
constant.)
`tests/test_industrial.py::test_backplane_24v_contacts_cover_the_current_budget` recomputes the whole
total from `N_DO` / `N_DI` / `N_AI` / `N_AO` and the op-amp rail and fails if the contact count stops covering 2× it.

**0.3 A per discrete output is a backplane number, not a FET number.** The HL2310A would do 2.4 A at
100 °C and the SOT-23 package ~1.0 A thermally; what caps a channel is its share of the 4.5 A the
six contacts allow at the 2× rule. 12 × 0.3 A = 3.6 A of that 4.5 A, with the loops, the op-amp rail, the inputs and
the logic taking 0.66 A more. **One** channel may still be loaded to 1.0 A as long as the card
total stays under budget — `test_the_do_channel_budget_is_what_the_contacts_allow` checks that the
headroom is actually there.

### Field 24 V distribution and the F1 position

`P24V_FIELD` feeds **contact 7 of all twelve ports** (docs/field-io.md), fitted whether the port is
populated or not.

| limit | value | source |
|---|---|---|
| per 8P8C contact | **1.5 A** *(assumed — the drawing gives no rating)* | usual 8P8C figure |
| per port, as built | ≤ 1.8 A (six discrete-output channels at 0.3 A) | the DO budget above |
| whole card, worst case | **4.26 A** | the table above |
| F1 position | 0 Ω link, **no fuse fitted** | see *Open items* |

A **5 A PTC or a 6.3 A slow-blow** in the F1 position between `P24V` and `P24V_FIELD` is the right
part: above the 4.26 A worst case, below the 9 A the contacts can carry, and it protects every
field conductor on the card from one place. (It was a 4 A part when the card had six outputs; 12 ×
0.3 A moved it up a size.) The 0 Ω is what ships today.

## USB-C after the change

USB-C is **data / OTG-device only**. Its VBUS pins land on `USB_VBUS`, which feeds `USB_OTG1_VBUS` —
the RT1062's on-chip `LDO_USB` input, 4.4–5.5 V (DS sec. 4.2.2.3) — plus the SRV05-4 ESD array's clamp rail and a
1 µF cap (HDG Table 2). The i.MX 8M Nano needed a 3 × 10k sense divider there instead; this part
takes VBUS directly. The CC resistors stay as 2 × 4k7 pull-downs (UFP/sink).

**The bench-power option is gone.** On the Nano variant a DNP `0R` bridged `USB_VBUS` to the 5 V rail.
5 V cannot feed a buck whose minimum input is 5.5 V, so there is no path from USB-C to `VDD_3V3` on
this variant: the board needs the backplane 24 V, or a bench supply on `BP_24V`/`a1`,`c1`.
`tests/test_industrial.py::test_usb_c_cannot_power_the_board` asserts that no such link exists.

## Board outline

**100 × 100 mm** (`board.BOARD_X`, `board.BOARD_Y`) — JLCPCB's lowest 6-layer price tier. The front
edge belongs entirely to the field I/O block; the other three carry everything else:

* **front edge** (y = 100): the **one** 12-port RJ45 block (Glgnet 45048-99M111, C2942265), centred.
  Body 87.18 mm wide, courtyard **89.66 × 32.75 mm** (the shield-tab pads overhang the body), placed
  on its **card-edge datum** (0.000 mm, computed not searched — `board.EDGE_FLUSH`): the mating face
  hangs **6.1 mm off the laminate**, as far as the ≥ 3.0 mm hole-edge rule allows
  (10.8 − 3.25/2 − 3.0 = 6.175, floored to the 0.1 mm grid — docs/field-io.md "Placement"). That is
  **29 % of the board** and it leaves 5.17 mm at each end — nothing else fits there;
* **rear edge** (y = 0): the DIN 41612 header, centred — 48.3 mm of holes (flange centres 48.26
  apart), 54.5 mm of courtyard, placed at x 22.75…77.25, on its **card-edge datum**: the datum is
  on the edge at 0.0000 mm and 7.44 mm of the housing overhangs the laminate. See *Placement
  datum* below;
* **left edge** (x = 0): USB-C J2 (rotated 270° so its opening faces −x) and the microSD J3
  (anchored on the edge, rotated 90°, slot facing −x; an inserted card overhangs the edge by
  3.2 mm), both between the rear M3 keep-out (y ≤ 8) and the relocated front one (y 63.5…71.5).
  The LPUART1 console JST-SH header J4 that used to sit here is gone — the console is on test pads
  TP16/TP17 in the debug cluster on the right edge (docs/field-io.md "Debug and console access");
  J4 is now the Qwiic / STEMMA QT connector, on the right edge as well;
* **right edge** (x = 100): the two **DNP pad clusters** — TP1…TP8 (PHY MDI breakout, centre taps
  and LED outputs) at x 85…94, y 27…30, and the debug cluster TP9, TP13…TP17 (3V3, ONOFF, WAKEUP, GND,
  and the LPUART1 console on TP16 = TXD / TP17 = RXD; six pads in rows of 4 + 2 at 3 mm
  pitch from (85, 38)), with the Tag-Connect SWD footprint J5 at (93, 15.5) — plus the andon LED stack beside the field
  block at x ≈ 97, y 71…83. This strip held the Ethernet magjack until J1 was removed; the pads inherited its area.

### The mounting holes had to move

The four M3 holes are no longer one per corner. The front pair moved from **(4, 96) and (96, 96)** to
**(4, 67.5) and (96, 67.5)** (`board.HOLE_FRONT_Y`); the rear pair is unchanged at (4, 4) and (96, 4).

The arithmetic, checked by `tests/test_pcb.py::test_the_field_block_owns_the_whole_front_edge` and
`test_four_grounded_corner_holes`:

* the block's courtyard is 89.66 mm of a 100 mm edge, so 5.17 mm is left at each end;
* an M3 keep-out is 8 mm across (`board.Grid.HOLE_KEEPOUT` = 4.0, around a 6 mm pad), so it does not
  fit beside the block in *x* at any inset;
* the block hangs 6.1 mm off the front edge, so its courtyard reaches back to y 73.35;
  67.5 + 4.0 = 71.5 clears that by 1.85 mm (1.6 mm to the courtyard's booked box). The keep-out
  band follows the courtyard, so the laminate the overhang frees stays usable by the placer.

The card is therefore supported over y 4…67.5 and the connector end overhangs 32.5 mm of board plus
6.1 mm of housing. In a rack the front panel carries that end; on a bench, support it. This is a
real mechanical change and the alternative is a 100 × 160 mm outline.

### Placement datum — the housing overhangs the card edge

A DIN 41612 right-angle male is a **card-edge part**, and FCI drawing **C-8609-2003 rev G** says so:
the PCB LAYOUT view dimensions the hole pattern **from the PCB front edge** (row a 5.3 ±0.1, mounting
hole 2.54 ±0.1 in front of it) and the plan view dimensions the mating face **from the hole centres**
(10.2 +0/−0.2). Chaining those:

```
card edge → mating face = 10.2 − (5.3 − 2.54) = 7.44 mm
```

So **7.44 mm of housing hangs off the laminate** and the flanges, the tail field and the rear of the
body land on it (about 5 mm of body, scaled off the plan view — the drawing prints no depth; its
11.1 mm is the connector *height* above the board, which an earlier revision of this note misread as
the depth). The backplane receptacle swallows the overhanging shroud
when the card seats. That is how the owner's card is built and what the backplane expects.

This board made the mating face *flush* until the `main` port of the card-edge work, which put the
whole housing on the card, moved every contact 7.44 mm inboard and left the shroud nothing to plug
into. J6 now sits on the datum: **0.0000 mm on the rear edge**, row a at 5.3, row c at 10.38, flange
holes at 2.76 and 48.26 apart.

The 7.44 is **derived, not dimensioned** — the drawing never calls out "board edge to mating face"
directly. Three independent cross-checks:

* the shoulder in the moulding (where the 48.2 mm shroud steps out to the 54 mm flange section)
  measures 7.07 mm behind the mating face on the calibrated plan view, i.e. it sits 0.4 mm in front
  of the derived card edge — that shoulder is what the card edge butts against;
* on the TERMINATION section the three pin rows locate the board at 5.3 / 7.84 / 10.38, and the
  housing lip drops below the board plane 7.2 mm in front of the mating face;
* the owner's production card (MS1.5 ADL 5500, photo) has its board edge on that same shoulder.

`gen.board.EDGE_OVERHANG` names the refdes whose courtyards may cross `Edge.Cuts` — the two
documented exceptions to "the courtyard stays on the board": J6 here (7.44 mm, from the vendor
drawing) and the 12-port field block J7 (6.1 mm off the front edge, from the ≥ 3.0 mm hole-edge
rule — docs/field-io.md "Placement"). Each exception buys the **body only**: on J6 the nearest pad
edge stays 4.5 mm inside the outline and the flange holes 1.31 mm, both far inside the 0.2 mm
copper-to-edge rule. `gen.board.din_card_edge()` and `rj45_card_edge()` derive each datum from the
footprint's own pads rather than from a constant, so changing a footprint moves its datum with it.

### Why there is no magjack at all

It stopped being a question of millimetres and became a question of whether it earned its place.
The field block takes the whole front edge, and a magjack needs 16.5 mm of it; on the right edge it
cost 429 mm² — 4.3 % of the board — for a port that nothing in the brief asks for, on a card whose
reason to exist is the twelve field ports. So J1 came off and the PHY's MDI pairs end on DNP pads on
that same strip. The PHY, its straps and the whole RMII + MDIO bus stay, so a later revision can
terminate them without touching the processor side. This build has **no working Ethernet port** —
see docs/field-io.md open item 18.

Interior: the one BGA — the RT1062, on F.Cu like every other part (single-sided load) — sits at
(52, 42); `board.FANOUT_APRON` keeps a 0.5 mm ring round its courtyard clear of every part for the
fan-out, and `board.BGA_CHANNEL` reserves a 2.5 mm band beyond that for its two-terminal decoupling,
which no multi-pin part may enter (docs/stackup.md "Decoupling around the BGA"). With the field
block in place the F.Cu grid runs at 84.3 % occupancy, which is why
`Grid.R` dropped to 0.25 mm and `Grid.MARGIN` to 0.15 mm — see docs/stackup.md "Placement density".

4 × M3 grounded mounting holes stay 4 mm in from each corner (`board.hole_centres()`).

## Open items / assumptions

1. *(closed twice)* ~~**Footprint equivalence unverified.**~~ First closed by checking KiCad's
   stock Harting-based C/2 footprint against FCI drawing C-8609-2003 rev G pad for pad; then the
   owner compared that footprint with the part's own DigiKey EDA model
   (<https://www.digikey.com/en/models/1525750>) and found it differed — all three rows drilled,
   1.0922 mm holes in 1.6002 mm pads — so the footprint is now **generated from the vendor model**
   (see *Backplane interface* at the top). Both anchors are tests:
   `tests/test_gen.py::test_din41612_reproduces_the_digikey_model` against the vendored download,
   and `tests/test_pcb.py::test_din41612_footprint_matches_the_amphenol_drawing` against the
   drawing (2.54 mm pitch, rows 5.08 apart, holes inside the drawing's 1.0 ±0.1 window, 2.8956 mm
   NPTH flange holes at 48.26 mm c/c and 2.54 mm in front of row a, an F.Fab that reaches the
   mating face 12.73 mm in front of row a). One conservative residual: the model draws the body
   12.73 mm deep where the moulding is 11.1 — larger than the part, never smaller.
2. **The TPS5430's own 40 V VIN absolute maximum is still below the 53.3 V TVS clamp.** Every diode on
   a 24 V node is now 100 V (SS210), so the buck IC is the single remaining part under-rated against
   its own clamp. No 600 W TVS stands off a 19.2–30 V rail *and* clamps below 40 V — the clamping
   factor does not allow it. The mitigation in place is the series input Schottky plus ~20 µF of bulk,
   which holds VIN down while the TVS absorbs the energy; **this has not been verified by analysis or
   test.** A 55 V-class buck (MP2459, 0.5 A) or a series input choke would close it properly.
3. **No fuse fitted.** The F1 position carries a 0 Ω link. That mattered less when four ports left
   the card; it matters more now that twelve contacts export +24 V. Fit a 5 A PTC or a 6.3 A slow-blow
   (see *Field 24 V distribution* above) unless the rack has per-slot protection upstream.
4. *(closed on the `rt1062` branch: the SMBus is hardware LPI2C4 at 3.3 V — this part has one I/O
   voltage domain, so the 1.8 V constraint below no longer exists.)* **`NVCC_I2C` is kept at 1.8 V**, so the SMBus is bit-banged rather than on hardware I²C. Moving the
   whole bank to 3.3 V would free four GPIOs and give 400 kHz hardware I²C, but the PCA9450 SCL/SDA
   absolute-maximum rating has not been read from the datasheet and the bank is shared by all four
   I²C instances. Keeping 1.8 V is the no-risk option.
6. **Hot-swap is not supported.** There is no sequencing, inrush limiting or staggered-contact scheme;
   the card must be inserted with backplane power off.
