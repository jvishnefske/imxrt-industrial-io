# Field I/O — 4 × RJ45 (RS-422 ×2, digital, analog)

Connector: **CONNFLY DS1131-S80BP**, 8P8C through hole, **unshielded, no magnetics, no LEDs**,
LCSC **C77853**, four off. These are field-wiring ports, not Ethernet — the Ethernet magjack
(HR911130A, C54408) is unchanged and separate.

Source of truth for every table below: `BP_PINOUT` / `RJ_PINOUT` / `N_DO` / `N_DI` / `N_AI` / `N_AO`
in `design/imx8nano.py`, asserted by `tests/test_industrial.py`.

## Why these four ports

The task allowed changing the split; it is kept as suggested, with the channel counts chosen so that
**every pin of every connector is assigned** and **every differential pair and every current loop sits
on one twisted pair of the cable**. On an 8P8C the twisted pairs are **1-2, 3-6, 4-5, 7-8** (T568), so
the pin order is not the signal order.

| ref | port | placement |
|---|---|---|
| J7 | RS-422 port A (UART1) | front edge, x 9.3…25.7 |
| J8 | RS-422 port B (UART3) | front edge, x 27.3…43.7 |
| J9 | digital: 3 × DO (low-side 24 V) + 3 × DI (24 V) | front edge, x 45.3…61.7 |
| J10 | analog: 2 × 4-20 mA in + 2 × 4-20 mA out | front edge, x 63.3…79.7 |

All four at rotation 0: the 8P8C courtyard is asymmetric about the pads (−4.27…+14.47), so the jack
opening is already at +y, i.e. the front edge. Rotating them would aim the jacks into the board.

## J7 / J8 — RS-422, full duplex

| pin | signal | pair |
|---|---|---|
| 1 | TX+ (driver Y) | 1-2 |
| 2 | TX− (driver Z) | 1-2 |
| 3 | RX+ (receiver A) | 3-6 |
| 6 | RX− (receiver B) | 3-6 |
| 4 | GND | 4-5 |
| 5 | GND | 4-5 |
| 7 | GND | 7-8 |
| 8 | GND | 7-8 |

* **U7 / U8 SP3077EEN-L/TR** (LCSC **C916162**, SOIC-8). 3.0–3.6 V, 16 Mbps, ±15 kV HBM,
  1/8 unit load, and **true fail-safe on open, shorted *and* idle-terminated inputs** — which is why
  no fail-safe bias network is fitted. Pinout (MaxLinear 265DSR00 Table 16, independently confirmed
  against the identical SP3490 SOIC-8 assignment): `1 VCC, 2 RO, 3 DI, 4 GND, 5 Y, 6 Z, 7 B, 8 A`.
* **No DE / /RE pins** — the 8-pin full-duplex package has no pin budget for them, so driver and
  receiver are permanently enabled. That is correct for point-to-point 4-wire RS-422 and means **the
  TX pair cannot be shared on a multi-drop 4-wire bus**. LCSC's attribute table and MaxLinear's own
  product-page bullet both wrongly claim enables; the datasheet pin table is authoritative.
* **120 Ω across each receive pair** (`RXn_P`–`RXn_N`) at this end. The TX pair is terminated at the
  far end by the other device.
* **PSM712-LF-T7** (LCSC **C32677**, SOT-23, JLC basic, also used on the imx6 board) protects each
  differential pair: pin 3 = common/GND, pins 1 and 2 = the two protected lines. 600 W/line 8/20 µs,
  ±15 kV air / ±8 kV contact, 75 pF. Asymmetric 12 V (line positive) / 7 V (line negative) standoff,
  which brackets the RS-422 ±7 V common-mode range. **Four arrays** — one per pair, both ports.
* UART2 stays the console; UART4 is unused (no-connect).

## J9 — digital I/O

| pin | signal | pair |
|---|---|---|
| 1 | DO0 (low-side open drain) | 1-2 |
| 2 | DO1 | 1-2 |
| 3 | DO2 | 3-6 |
| 6 | DI0 | 3-6 |
| 4 | +24V_FIELD | 4-5 |
| 5 | GND | 4-5 |
| 7 | DI1 | 7-8 |
| 8 | DI2 | 7-8 |

3 outputs + 3 inputs + the field supply and its return fills all 8 contacts exactly. The supply and
its return share pair 4-5, which keeps the output loop inductance low.

### Discrete outputs — low-side FET with flyback

```
+24V_FIELD (pin 4) ──── solenoid / relay coil / stack light ──── DOn (pin 1,2,3)
        │                                                          │
        └──────────────── D8..D10 SS210 (flyback) ─────────────────┤
                                                                   │  Q1..Q3 HL2310A
   NAND_DATAnn ── 120R ──┬── gate                              drain│
   (3.3 V GPIO)          └── 100k ── GND                   source ──┴── GND
```

* **Q1–Q3 HL2310A** (LCSC **C7420347**, SOT-23). **60 V Vds, 3.0 A at 25 °C / 2.4 A at 100 °C**,
  Rds(on) 125 mΩ max at Vgs = 4.5 V, Vgs(th) 2.0 V max, Vgs ±20 V, ~$0.03.
  **Why this part:** JLC's entire *Basic* MOSFET library is four parts (2N7002, SI2301CDS, AO3401A,
  AO3400A) and none is above 30 V; across Basic ∪ Preferred-extended (1 235 parts) the HL2310A is the
  **only** part that is simultaneously ≥60 V, ≥1 A and logic-level — and it is also the cheapest
  qualifying part at any class. The MS1 reference's DMN10H220L (C102615) is Extended, 8× the price,
  rated only 1.6 A, and has a *worse* Vgs(th) max (2.5 V) for a 3.3 V gate.
  **Current rating:** with the flyback fitted the drain sees rail + Vf ≈ 30.9 V worst case, so 60 V is
  1.9× derated (the 2× rule of thumb is for *unclamped* turn-off, which this is not). The SOT-23
  thermal limit, not the 2.4 A silicon rating, is the real ceiling: **budget 1.0 A per channel
  continuous** — ≈125–200 mW at an assumed 150–200 mΩ, against a ~1.2 W / 104 °C-W package budget.
  That 1.0 A figure is what `docs/backplane.md` uses for the 24 V current budget. A 24 V coil at 1 A
  is 24 W, comfortably beyond the pilot valves, relays and stack lights this port is for.
* **Gate**: 120 Ω series (the MS1 board uses 180 Ω; 120 Ω is an existing BOM line and slews fast
  enough for solenoid switching) and **100 kΩ to GND**, so the output is off while the i.MX GPIO is
  high-Z in reset.
* **Flyback D8–D10: SS210** (LCSC **C14996**, SMA, JLC basic). **100 V / 2 A**, cathode on
  `+24V_FIELD`, anode on the drain. 100 V is deliberate: the on-board TVS clamps at 53.3 V, so a 40 V
  part (the imx6 SS54) would avalanche inside its own protection envelope. SS54 is also a bad fit on
  leakage: 50 mA max at 100 °C against SS210's 500 µA. The same line is used for the 24 V series input
  block (D6) and the buck catch diode (D7), so no 40 V part appears anywhere on a 24 V node —
  `tests/test_industrial.py::test_every_diode_on_a_24v_node_outranks_the_tvs_clamp` enforces that
  against the TVS's own datasheet clamp voltage.
* Driving an external 24 V andon/stack light tower from these outputs is the intended use; the on-board
  LEDs mirror it (see *Andon stack*).

### Discrete inputs — divider and clamp

```
DIn_FLD (pin 6,7,8) ── 100k ──┬── DIn ── 10k ── 4k7 ── GND
                              └── D11..D13 1N5819WS ── +3V3
```

100 kΩ over (10 kΩ + 4k7) = 114.7 kΩ divides 24 V to **3.08 V** and 30 V to **3.85 V**, with a
Schottky clamp (**1N5819WS**, LCSC **C191023**, imx6-sourced) holding the node at NVCC_GPIO1 + 0.3 V.
Built from existing resistor lines, so no new BOM line.

**Deviation from IEC 61131-2:** 114.7 kΩ sinks 209 µA at 24 V, below the ≥2 mA a Type 1 digital input
must draw. The MS1 reference does the same (68 k / 10 k, 308 µA). Fit a parallel load resistor from
`DIn_FLD` to GND if true Type 1 compliance or wetting current is required — see *Open items*.

## J10 — analog, 4-20 mA

| pin | signal | pair |
|---|---|---|
| 1 | AI0 (4-20 mA in) | 1-2 |
| 2 | GND (loop return) | 1-2 |
| 3 | AI1 (4-20 mA in) | 3-6 |
| 6 | GND (loop return) | 3-6 |
| 4 | +24V_LOOP (= +24V_FIELD) | 4-5 |
| 5 | AO0 (4-20 mA out) | 4-5 |
| 7 | +24V_LOOP | 7-8 |
| 8 | AO1 (4-20 mA out) | 7-8 |

Each of the four loops gets its own twisted pair.

### Inputs — shunt into an I²C ADC

The i.MX 8M Nano has **no ADC**, so the MS1 approach is reused: the field current flows into `AIn`,
through a **120 Ω** shunt to GND, and **U9 ADS1115IDGSR** (LCSC **C37593**, VSSOP-10, 16-bit, 4
single-ended channels, internal reference and oscillator) measures it. 4-20 mA → **0.48–2.40 V**,
inside the **±4.096 V** PGA range and inside the 3.3 V supply; 125 µV/LSB = **1.04 µA**, i.e. 0.0065 %
of span. (The MS1 board's 150 Ω shunt would give 3.0 V, which overflows the ±2.048 V range *and* the
3.3 V rail — hence 120 Ω, which is also an existing BOM line.)

Each input taps the shunt through **4k7 + 100 nF** (the ADC input is high impedance, so the series
resistor adds no error, and the RC doubles as an anti-aliasing filter) with **two 1N5819WS clamps**, to
+3V3 and from GND. `ADDR` is strapped to GND = **0x48**; `ALERT/RDY` is unused. `AIN2`/`AIN3` are tied
to GND.

### Outputs — DAC + ground-referenced current sink

The board **sources** the loop from `+24V_LOOP` and regulates it with a low-side sink, so all the
sensing is ground-referenced and no high-side level shift is needed:

```
+24V_LOOP (pin 4,7) ── field receiver ── AOn (pin 5,8) ── Qn drain
                                                              │
   U10 MCP4728 VOUTx ──► U11 TLV9002 +IN           Qn gate ◄── OUTx ──120R
                              −IN ◄── Qn source ──┬── 2 x 120R ── GND
                                                  │   (= 60 R sense)
                                    100n OUTx→−IN (loop compensation)
```

* **U10 MCP4728T-E/UN** (LCSC **C478093**, MSOP-10), quad 12-bit I²C DAC with a **2.048 V internal
  reference**, so full scale does not move with the 3.3 V rail. Address **0x60** (EEPROM,
  user-reprogrammable). `LDAC` is driven by `GPIO1_IO11` — it is not optional: LDAC is the
  device-select qualifier for the I²C address-write command. Power-up default is code 0 = 0 V = 0 mA,
  a below-range fault indication rather than a live setpoint.
* **U11 TLV9002IDR** (LCSC **C398360**, SOIC-8), dual RRIO, 1.8–5.5 V, Vos 1.5 mV.
  **Supplied from the 5 V rail, not 24 V.** The research recommendation was a 40 V op-amp
  (TLV9302) on the field rail, which is right for *high-side* sensing; with this low-side sink a 24 V
  supply would slam the FET gate to 24 V whenever the loop is open — a routine 4-20 mA fault — and
  exceed the HL2310A's ±20 V Vgs. On 5 V the gate can never leave spec, and Vos 1.5 mV over a 60 Ω
  sense is 25 µA = **0.16 % of span**.
* **Sense = 2 × 120 Ω in parallel = 60 Ω**, so 20 mA needs **1.20 V** of setpoint — inside the DAC's
  2.048 V reference at gain ×1 (gain ×2 would need 4.096 V and clips on 3.3 V). Resolution
  500 µV/60 Ω = 8.3 µA = 0.052 % of span. Paralleling two 1 % parts also halves the tolerance.
  A single 100 Ω 0.1 % shunt would use the DAC range better — see *Open items*.
* **Q4/Q5** are the same HL2310A as the discrete outputs (same BOM line), with a 120 Ω gate resistor
  and a 100 nF compensation cap from the op-amp output to its inverting input.

## I²C

All four of the SoC's hardware I²C instances share the single **`NVCC_I2C`** supply, which this design
keeps at **1.8 V** for the PCA9450 PMIC on I2C1. The 3.3 V field bus (ADC + DAC) and the 3.3 V
backplane SMBus are therefore **bit-banged on `NVCC_GPIO1` pads** (Linux `i2c-gpio`):

| bus | pads | pull-ups |
|---|---|---|
| field analog (ADS1115 + MCP4728) | `GPIO1_IO12` SCL, `GPIO1_IO13` SDA | 4k7 to 3V3 |
| backplane SMBus | `GPIO1_IO14` SMBCLK, `GPIO1_IO15` SMBDAT | 4k7 to 3V3 |

This costs **zero** level translators and zero BOM lines, and it removes the need to settle the
PCA9450 SCL/SDA absolute-maximum question before this board can be built. The cost is ~100 kHz
bit-banged throughput with no DMA — ample for two ADC channels and two DAC channels at control-loop
rates. If `NVCC_I2C` is later confirmed safe at 3.3 V, move these to hardware I2C2/I2C3 and free four
GPIOs.

## GPIO1 allocation (all 16 pads used)

| pad | net | | pad | net |
|---|---|---|---|---|
| IO00 | BID0 | | IO08 | ANDON_G |
| IO01 | BID1 | | IO09 | ANDON_W |
| IO02 | WDOG_B *(was)* | | IO10 | SMBALERT# |
| IO03 | BID2 | | IO11 | DAC_LDAC |
| IO04 | SD_VSEL *(was)* | | IO12 | FIO_SCL |
| IO05 | PHY_RST_B *(was)* | | IO13 | FIO_SDA |
| IO06 | ANDON_R | | IO14 | SMBCLK |
| IO07 | ANDON_Y | | IO15 | SMBDAT |

The field DI/DO use the **NAND bank**, moved from the 1.8 V park to **3.3 V** (`NVCC_NAND = VDD_3V3`):
`NAND_DATA00..02` → DO0..DO2, `NAND_DATA03..05` → DI0..DI2. 13 pads of that bank remain free for more
channels without touching any other bank.

## Andon stack

Four 0805 LEDs on F.Cu, grouped as a vertical stack at the front corner (`board.REF_ANCHOR` D2–D5),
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
visible indicators; if more brightness is wanted, drive them from the 5 V rail through one of the
spare NAND-bank GPIOs and a FET, or use the 24 V discrete outputs to run a real stack light.

**Note the LCSC-to-MPN traps** — the EasyEDA symbol titles differ from the real part numbers
(C84256 is titled `FC-2012HRK-620D`, C2296 `17-21SUYC/TR8`, C2297 `0805G (Green)`,
C34499 `whiteLEDSMD`). The BOM carries the real MPNs.

## Open items / assumptions

1. **`c3499` → C34499 is an assumption.** The requested `c3499` does not exist at LCSC. C34499 is
   **KT-0805W**, the white member of the same KENTO 0805 family as the confirmed yellow (C2296) and
   green (C2297), which is why it is the assumed intent. **Confirm before ordering.**
2. **RJ45 footprint unverified.** `Connector_RJ:RJ45_Connfly_DS1131-S80BP` does not exist in the KiCad
   stock library; `gen.board.ALIAS` maps it to `RJ45_Amphenol_54602-x08_Horizontal`, the nearest stock
   8P8C with exactly 8 contacts and 2 board locks and no shield or LED pads. The pad pattern has
   **not** been checked against the DS1131 drawing. Generate the real footprint (easyeda2kicad is not
   installed on this machine) before fabrication.
3. **HL2310A Rds(on) at Vgs = 3.3 V is not published.** Only the 4.5 V figure (125 mΩ max) is. With
   Vgs(th) max 2.0 V there is 1.3 V of overdrive; budget 150–200 mΩ. If Western-brand datasheet rigour
   matters more than the Preferred-part fee, **IRLML0060TRPbF (C67274)**, 60 V / 2.7 A / 116 mΩ, is a
   pin-compatible Extended alternative.
4. **No series protection on the 4-20 mA shunts.** A fault that applies 24 V directly to an `AIn` pin
   puts 200 mA through the 120 Ω shunt (4.8 W). The MS1 reference has the same exposure. Add a PTC, a
   higher-wattage shunt, or a series current limit if the installation can do that.
5. **Analog accuracy is not budgeted end to end.** Two 1 % resistors in parallel for the sense, 1 %
   shunts, the DAC's ±2 % reference and the op-amp's 1.5 mV Vos have not been combined into a total
   error figure, and nothing is calibrated. A 0.1 % / 25 ppm shunt is the first upgrade.
6. **Digital inputs are not IEC 61131-2 Type 1 compliant** (209 µA vs ≥2 mA) — see above.
7. **RS-422 is point-to-point only** (no driver enable). Multi-drop 4-wire needs SN65HVD34DR
   (C2878579, SOIC-14, DE + /RE) instead; note its pin 13 = VCC where SP3491/MAX3491 have NC, so tie
   pins 13 and 14 together if second-sourcing matters.
8. **ADS1115 sourcing warning.** C37593 has documented LCSC pricing and authenticity problems
   (reported Oct 2025) and quoted prices varied 3× between sources during research. Re-quote against a
   live cart and buy against a known reel.
9. **PSM712 is mislabelled "unidirectional" in JLC's database.** It is a 3-pin asymmetrical array;
   trust the ProTek datasheet.
10. **No galvanic isolation anywhere.** Field GND is board GND is backplane GND. Acceptable inside one
    cabinet; not acceptable across cabinets or with long runs that can carry ground-potential
    differences.
