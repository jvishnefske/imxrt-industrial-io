# design.md: imx8nano — i.MX 8M Nano industrial rack I/O controller

Goal: a KiCad project, generated from Python, with a minimum unique BOM and every commodity part taken
from the imx6 reference design's JLCPCB-basic set. Reference BOM ~115 lines → 46 (`bom/unique_parts.csv`).

Tooling: `nix develop --extra-experimental-features 'nix-command flakes' -c just check`
(pytest + BOM budget + ERC + PCB regeneration + DRC summary). Budget: `bom/budget.txt` (46, itemised).
**The schematic and PCB are generated** — edit `design/imx8nano.py` and `tools/gen/*`, then `just sch` /
`just pcb`. Never hand-edit `kicad/*.kicad_sch`.

## Decisions

Core (docs/requirements.md, docs/bom-rationalization.md): PCA9450B PMIC; 1 × LPDDR4 x32 (16-bit used);
RTL8201F RMII PHY + HR911130A; microSD boot + USB SDP; no flash.

Industrial I/O (docs/backplane.md, docs/field-io.md): powered from a **DIN 41612 C/2 32-way backplane at
24 V** (TPS5430 → 5 V → PMIC VSYS), USB-C demoted to data/OTG; **4 × RJ45 field ports** — RS-422 A/B on
UART1/UART3, 3 digital out (low-side 60 V FET + 100 V flyback) + 3 digital in, 2 × 4-20 mA in (I²C ADC)
and 2 × 4-20 mA out (I²C DAC + op-amp + ground-referenced sink); **andon LED stack** (red/yellow/green/
white, all JLC basic); 3-bit backplane slot ID; SMBus and the field analog bus bit-banged on 3.3 V GPIO
because the SoC's single `NVCC_I2C` bank stays at 1.8 V for the PMIC.

Layout (docs/stackup.md): 6-layer JLC06161H-3313, **100 × 100 mm** (JLCPCB's lowest 6-layer price
tier), **double-sided load — only the SoC and
the LPDDR4 on B.Cu**, their decoupling on F.Cu directly opposite the power balls.

## Tasks

| # | task | status |
|---|---|---|
| 1 | requirements + BOM rationalization | done, rail data is estimate [E], verify vs IMX8MNCEC/HDG |
| 2 | tooling: flake, generators, BOM check, ERC | done |
| 3 | ball map: 420 of 486 balls known (data/imx8mn_balls.csv) | open: find remaining 66 |
| 4 | alternate pin functions (imx8mn-pinfunc.h) | open: the industrial pin map assumes the standard ALT muxes (NAND bank → GPIO3, GPIO1 → i2c-gpio); not cross-checked against the pinfunc header |
| 5 | verify [E] items vs HDG (docs/hdg-verification.md) | HDG items done and applied; open: IMX8MNCEC/PCA9450 datasheet items, LCSC numbers of the 4 core ICs (SoC, PCA9450, LPDDR4, RTL8201F) |
| 6 | schematic generation: design/imx8nano.py → kicad/imx8nano.kicad_sch | done (stubs/TODO in docs/schematic-todo.md) |
| 7 | ERC clean + BOM within budget | done: 46 lines, 0 ERC errors. 510k replaced by 5 × 100k, so no passive carries an unverified LCSC; `tests/test_parts_from_imx6.py` gates every commodity line against `data/imx6_parts.csv` |
| 8 | PCB: 6-layer, placement, netlist import | partly done: `just pcb` → 100 × 100 mm, 265 footprints, 474 nets, 4 grounded M3 holes, double-sided load, connectors on all four edges rotated to face outward, 0 courtyard overlaps, 2 mm BGA escape channels, unrouted; DRC 368 silk violations (0 clearance/courtyard/hole) + 499 unconnected. Open: routing, GND/power planes, DDR length matching, netclass tuning, JLC DFM check |
| 9 | footprints | open: HR911130A (placeholder), microSD shield pad 11, DIN 41612 and field RJ45 aliased/unverified, PMIC + LPDDR4 stock-footprint aliases |
| 10 | backplane: DIN 41612 C/2 pinout, 24 V input, buck | done (docs/backplane.md); open items listed there |
| 11 | field I/O: 4 × RJ45, RS-422, DI/DO, 4-20 mA | done (docs/field-io.md); open items listed there |
| 12 | andon stack + user LED | done; C34499 is an assumption for the requested `c3499` |
| 13 | parts re-sourced to the imx6 basic set | done (docs/parts-from-imx6.md) |
| 14 | open electrical items | see *Assumptions and unverified items* below |

## Assumptions and unverified items

Everything below is a decision this branch made without a primary source, or a known gap. Each is also
recorded in the doc that owns it.

### Part numbers and footprints
1. **`c3499` → C34499 (KT-0805W white)**. The requested number does not exist at LCSC; C34499 is the white
   member of the same KENTO 0805 family as the confirmed yellow and green. *Confirm before ordering.*
   (docs/field-io.md)
2. **The four core ICs still carry LCSC `unverified`** — MIMX8MN1DVTJZAA, PCA9450BHNY, the LPDDR4 x32 and
   RTL8201F-VB-CG. (docs/parts-from-imx6.md)
3. **DIN 41612 footprint equivalence.** `DIN41612_C2_2x16_Male_Horizontal_THT` is KiCad's Harting-based
   C/2 footprint; the Amphenol 86094327313745ELF drawing has not been checked against it.
4. **Field RJ45 footprint.** `RJ45_Connfly_DS1131-S80BP` is not in the stock library; `gen.board.ALIAS`
   maps it to `RJ45_Amphenol_54602-x08_Horizontal`. Pad pattern unverified. `easyeda2kicad` is not
   installed on this machine, so the real footprint was not generated.
5. **HR911130A, microSD pad 11, PMIC and LPDDR4 footprints** — pre-existing gaps, unchanged
   (docs/stackup.md "Known gaps").
6. **HL2310A Rds(on) at Vgs = 3.3 V is not published**; only the 4.5 V figure (125 mΩ max).
   IRLML0060TRPbF (C67274) is the pin-compatible, better-documented Extended alternative.
7. **ADS1115 (C37593) sourcing.** Documented LCSC pricing/authenticity problems; quoted prices varied 3×
   between sources during research. Re-quote live and buy against a known reel.
8. **JLC basic/preferred classes and all stock/price figures are as of 2026-12-05** and are volatile. The
   22 µH inductors that TI's reference design prefers were all Extended with 484–2 638 pcs in stock, which
   is part of why the imx6 15 µH part (C83374) is used instead.

### Electrical
9. **The 24 V TVS clamps at 53.3 V, above the TPS5430's 40 V VIN absolute maximum.** No 600 W TVS stands
   off a 19.2–30 V rail and clamps below 40 V — the clamping factor does not allow it. Every *diode* on a
   24 V node is now 100 V (SS210), so the buck IC is the single remaining part under-rated against its
   own clamp. The mitigation in place is the series input Schottky plus ~20 µF of bulk, which holds VIN
   down while the TVS absorbs the energy. **This has not been verified by analysis or test.** A 55 V-class
   buck or a series input choke would close it properly. (docs/backplane.md)
10. **`NVCC_I2C` kept at 1.8 V** because the PCA9450 SCL/SDA absolute-maximum rating was not read from the
    datasheet and all four I²C instances share the bank. Consequence: the 3.3 V buses are bit-banged.
11. **Buck inductor ripple** is Kind ≈ 0.36 (0.53 A p-p) at 15 µH, against TI's 0.24 at 22 µH. Ipeak 1.77 A
    vs 2.7 A saturation, Irms 1.5 A vs 2.05 A rated — inside rating, above the usual ripple target.
12. **Catch-diode dissipation** ≈ 0.9 W at the 1.5 A design point and ≈0.6 W at a realistic 1.0 A — the
    dominant loss in the converter, and ~0.3 W more than a 40 V part because the 100 V SS210 has
    Vf 0.85 V rather than 0.55 V. That is the price of not having a 40 V diode under a 53.3 V clamp.
    Needs real copper under the SMA.
13. **Digital inputs are not IEC 61131-2 Type 1 compliant**: 209 µA at 24 V vs the ≥2 mA required. The MS1
    reference has the same deviation. (docs/field-io.md)
14. **No fuse fitted.** The F1 position between `P24V` and `P24V_FIELD` carries a 0 Ω link.
15. **No series protection on the 4-20 mA shunts**: 24 V applied to an `AIn` pin puts 4.8 W into a 120 Ω
    0402. Same exposure as the MS1 reference.
16. **Analog accuracy is not budgeted end to end** and nothing is calibrated; 1 % resistors, a ±2 % DAC
    reference and 1.5 mV of op-amp offset have not been combined into a total error figure.
17. **RS-422 is point-to-point only** — the SOIC-8 SP3077EEN has no driver enable, so the TX pair cannot be
    shared on a multi-drop 4-wire bus. SN65HVD34DR (C2878579) is the SOIC-14 alternative with DE//RE.
18. **No galvanic isolation anywhere**; field GND = board GND = backplane GND.
19. **Hot swap is not supported** — no sequencing, inrush limiting or staggered contacts.
20. **TPS5430 minimum output voltage**: at Vin = 24 V the no-load minimum is ~2.44 V, so this regulator can
    make 5 V but could not be re-purposed for 3.3 V from the same rail.

### Mechanical / assembly
21. **Double-sided assembly is required** (or hand placement of the two bottom BGAs). The bottom has no
    silkscreen except U1/U3, so bottom placement must come from the CPL file. (docs/stackup.md)
22. **The board is 100 × 100 mm** for JLCPCB's cheapest 6-layer tier; the mechanical envelope of the
    target rack has not been checked. That size is not a standard Eurocard — a 3U card is 100 × 160 mm,
    so this board needs its own carrier or an adapter. It fits the connectors with 1.19 mm between
    field-jack courtyards and 83.0 mm of usable front edge against 84.62 mm wanted, which is why the
    Ethernet magjack sits on the right edge (docs/backplane.md "Board outline"). Going back to
    100 × 160 mm would relieve the front edge and the 44% F.Cu courtyard fill.
23. **Placement is first-fit only** and the board is unrouted. Mating-face orientation is set only for
    the parts whose footprint courtyard is asymmetric enough to infer it (the DIN header, the four field
    RJ45s, USB-C); the microSD and JST courtyards are symmetric, so those parts are placed but not aimed.
24. **The SP3077EEN pin map is the 75179 full-duplex assignment** (1 VCC, 2 RO, 3 DI, 4 GND, 5 Y, 6 Z,
    7 B, 8 A), not the half-duplex MAX485 order that most 8-pin RS-485 parts use (VCC on 8, GND on 5).
    Two independent sources agree, but LCSC's attribute table and MaxLinear's own product page
    contradict the datasheet pin table on this part's feature set, so confirm against the primary PDF
    before fabrication.
