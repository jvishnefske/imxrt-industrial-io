# design.md: imx8nano — i.MX 8M Nano industrial rack I/O controller

Goal: a KiCad project, generated from Python, with a minimum unique BOM and every commodity part taken
from the imx6 reference design's JLCPCB-basic set. Reference BOM ~115 lines → 49 (`bom/unique_parts.csv`).

Tooling: `nix develop --extra-experimental-features 'nix-command flakes' -c just check`
(pytest + BOM budget + ERC + PCB regeneration + DRC summary). Budget: `bom/budget.txt` (49, itemised).
**The schematic and PCB are generated** — edit `design/imx8nano.py` and `tools/gen/*`, then `just sch` /
`just pcb`. Never hand-edit `kicad/*.kicad_sch`.

## Decisions

Core (docs/requirements.md, docs/bom-rationalization.md): PCA9450B PMIC; 1 × LPDDR4 x32 (16-bit used);
**RTL8201F RMII PHY with no magjack** — the HR911130A (J1) was removed and the PHY's MDI pairs end on
unpopulated DNP pads, so this card has an Ethernet PHY but **no Ethernet port** (assumption 26);
microSD boot + USB SDP; no flash. **Debug is on DNP pads too**, not the 7-pin JST-SH (J5, removed):
same signals, VREF at 1.8 V (assumption 27).

Industrial I/O (docs/backplane.md, docs/field-io.md): powered from a **DIN 41612 C/2 32-way backplane
at 24 V** (TPS5430 → 5 V → PMIC VSYS), USB-C demoted to data/OTG; **one 12-port (2 × 6) RJ45 block**
(Glgnet 45048-99M111, C2942265) owning the front edge, every port with the same **+24 V on contact 7
and GND on contact 8** and six signal contacts on three twisted pairs — 2 × (RS-422 full duplex on
UART1/UART3 **+ CAN FD** via MCP2518FD/SN65HVD230), 6 digital out (low-side 60 V FET + 100 V flyback),
**12** digital in (2 × **74HC14** Schmitt, IEC 61131-2 Type 1 load), 8 × 4-20 mA in (2 × I²C ADC)
and 4 × 4-20 mA out (I²C DAC + op-amp + ground-referenced sink); **7 of 12 ports populated**, 8–12
spare for board area. 12 in / 6 out is deliberate: six more inputs cost 26 mA on the backplane's
24 V contacts, six more outputs would cost 3.0 A and blow the contact budget.
**Andon LED stack** (red/yellow/green/white, all JLC basic); 3-bit backplane slot ID; SMBus and the
field analog bus bit-banged on 3.3 V GPIO because the SoC's single `NVCC_I2C` bank stays at 1.8 V for
the PMIC.

Layout (docs/stackup.md): 6-layer JLC06161H-3313, **100 × 100 mm** (JLCPCB's lowest 6-layer price
tier), **double-sided load — only the SoC and the LPDDR4 on B.Cu**, their decoupling on F.Cu
directly opposite the power balls. The field block is 29.4 % of F.Cu on its own, so the two front M3
holes moved inboard to y 61.5 and the placer runs a 0.25 mm grid that finishes **83.4 %** occupied
(84.8 % before J1 and J5 came off, with 44 fewer parts on it). Both card-edge mating faces — the DIN
header and the field block — are **flush with their board edge** by computed placement
(`board.EDGE_FLUSH`), measured 0.000 mm and asserted at 0 ± 0.1 mm.

## Tasks

| # | task | status |
|---|---|---|
| 1 | requirements + BOM rationalization | done, rail data is estimate [E], verify vs IMX8MNCEC/HDG |
| 2 | tooling: flake, generators, BOM check, ERC | done |
| 3 | ball map: 420 of 486 balls known (data/imx8mn_balls.csv) | open: find remaining 66 |
| 4 | alternate pin functions (imx8mn-pinfunc.h) | open: the industrial pin map assumes the standard ALT muxes (NAND bank → GPIO3, GPIO1 → i2c-gpio); not cross-checked against the pinfunc header |
| 5 | verify [E] items vs HDG (docs/hdg-verification.md) | HDG items done and applied; open: IMX8MNCEC/PCA9450 datasheet items, LCSC numbers of the 4 core ICs (SoC, PCA9450, LPDDR4, RTL8201F) |
| 6 | schematic generation: design/imx8nano.py → kicad/imx8nano.kicad_sch | done (stubs/TODO in docs/schematic-todo.md) |
| 7 | ERC clean + BOM within budget | done: 49 lines, 0 ERC errors. 510k replaced by 5 × 100k, so no passive carries an unverified LCSC; `tests/test_parts_from_imx6.py` gates every commodity line against `data/imx6_parts.csv` |
| 8 | PCB: 6-layer, placement, netlist import | partly done: `just pcb` → 100 × 100 mm, **406 footprints, 589 nets**, 4 grounded M3 holes (front pair moved inboard to y 61.5, behind the field block), double-sided load, 0 courtyard overlaps, 2 mm BGA escape channels, **both card-edge mating faces flush (0.000 mm)**, unrouted; DRC **0 errors**, 400 silk warnings, 499 unconnected. Open: routing, GND/power planes, DDR length matching, netclass tuning, JLC DFM check |
| 9 | footprints | **field RJ45 done** — C2942265 generated from drawing GLG-WL-209 (`tools/gen/footprint.py`), every dimension pinned by `tests/test_gen.py`, not yet offered to a physical part. **No placeholder footprints left** (`board.STUB_SIZE` is empty: the HR911130A was the only one and J1 is gone). Open: microSD shield pad 11, DIN 41612 unverified, PMIC + LPDDR4 stock-footprint aliases |
| 10 | backplane: DIN 41612 C/2 pinout, 24 V input, buck | done (docs/backplane.md); open items listed there |
| 11 | field I/O: 12-port block, RS-422 + CAN, DI/DO, 4-20 mA | done (docs/field-io.md); **7 of 12 ports populated** (port 7 = DI6–DI11, on the area J1 and J5 freed) — board area for analog, the backplane's 24 V contacts for more outputs; never the connector |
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
3. ~~**DIN 41612 footprint equivalence.**~~ **Closed.** `DIN41612_C2_2x16_Male_Horizontal_THT` was
   checked against FCI drawing C-8609-2003 rev G and matches the Amphenol 86094327313755ELF; the
   assertion lives in `tests/test_pcb.py::test_stock_din41612_footprint_matches_the_amphenol_drawing`.
   What the check also established is that the header is a **card-edge** part: 7.44 mm of its
   11.1 mm housing overhangs the rear board edge and only the flanges and tail field land on the
   laminate, so J6 is placed on its card-edge datum (`board.EDGE_OVERHANG`) rather than with its
   mating face flush. The BOM moved from the …745ELF (class 3, LCSC C464658, stock 0) to the
   …755ELF (class 2, **C464622**) the owner's production card carries — same footprint, same body,
   different performance-class digit only. (docs/backplane.md "Connector variant", "Placement datum")
   One residual: the stock F.Fab draws the body 12.74 mm deep where the moulding is 11.1 mm, i.e.
   1.64 mm conservative, never undersized.
4. **The field RJ45 footprint is generated from a drawing, not measured.** Every dimension of
   `RJ45_Glgnet_45048-99M111_2x6_Shielded_THT` is transcribed from Glgnet drawing GLG-WL-209 and
   pinned by `tests/test_gen.py`, but **no physical part has been offered to it**. Print it 1:1 and
   check before committing a panel — especially the asymmetric shield-tab depths (3.05/15.47 left,
   3.05/11.38 right), which are the one feature a mirrored transcription would hide.
   (docs/field-io.md)
5. **microSD pad 11, PMIC and LPDDR4 footprints** — pre-existing gaps, unchanged
   (docs/stackup.md "Known gaps"). The HR911130A placeholder is no longer one of them: J1 is gone,
   so every footprint on the board now comes from the stock library or from `tools/gen/footprint.py`.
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
13. **Digital inputs are Type 1 on current but not on worst-case thresholds.** The 74HC14 front end
    draws 2.75 mA at 15 V (Type 1 wants ≥2 mA; the divider it replaces drew 209 µA) and its typical
    switching points — ON 13.1 V, OFF 7.1 V — sit inside IEC's undefined 5–15 V band. But the
    74HC14's worst-case threshold ratio at 3.3 V (3.85) is wider than the Type 1 window (3.0), so no
    divider can meet both corners; this one guarantees OFF ≤ 4.37 V and ON ≥ 17.43 V. A compliant
    worst case needs a comparator or a dedicated DI front end. (docs/field-io.md)
14. **No fuse fitted.** The F1 position between `P24V` and `P24V_FIELD` carries a 0 Ω link, and it
    now feeds twelve field contacts rather than four. A 4 A PTC or 5 A slow-blow is the right part
    (docs/backplane.md "Field 24 V distribution").
14b. **The CAN pair TVS does not cover the SN65HVD230's −4 V DC bus rating.** The PSM712 stands off
    −7 V; no TVS covers −4 V (the usual CAN arrays are ±24 V). With no isolation on this card the
    field GND must be common. (docs/field-io.md)
14c. **CAN has not been clocked, enumerated or driven.** The MCP2518FD pinout, the shared-SPI wiring
    and the 40 MHz crystal are from datasheets only; nothing has been built or probed.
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
    target rack has not been checked. That size is not a standard Eurocard — a 3U card is
    100 × 160 mm, so this board needs its own carrier or an adapter. **With the 12-port block the
    size is still the binding constraint for analog channels**: the block alone is 29.4 % of F.Cu,
    connectors and mounting holes are 46.8 % together (down from 51 % now J1 and J5 are off), and
    7 of 12 ports are populated. Going to 100 × 160 mm would populate more
    (docs/field-io.md "What fits in 100 × 100") — but for *outputs* the binding constraint is the
    backplane's six 24 V contacts, not the outline, and a bigger board does not fix that.
23. **The two front M3 holes are no longer in the corners** — (4, 61.5) and (96, 61.5), behind the
    field block — so the connector end of the card overhangs 38 mm unsupported. In a rack the front
    panel carries it; on a bench it needs a prop. (docs/backplane.md "Board outline")
24. **Placement is first-fit except where it is anchored**, and the board is unrouted, now at 83.4 %
    grid occupancy — the placer needed 0.25 mm cells and a 0.15 mm courtyard margin to seat
    everything at all. `board.REF_ANCHOR` parts (edge connectors, andon stack, the two DNP pad
    clusters) are placed from their anchor before the first-fit crowd, and `board.EDGE_FLUSH`
    (J6, J7) is placed by computation so the mating face lands exactly on the board edge. Mating-face
    *orientation* is still only set for the parts whose footprint courtyard is asymmetric enough to
    infer it (the DIN header, the field block, USB-C); the microSD and JST courtyards are symmetric,
    so those parts are placed but not aimed.
25. **The SP3077EEN pin map is the 75179 full-duplex assignment** (1 VCC, 2 RO, 3 DI, 4 GND, 5 Y, 6 Z,
    7 B, 8 A), not the half-duplex MAX485 order that most 8-pin RS-485 parts use (VCC on 8, GND on 5).
    Two independent sources agree, but LCSC's attribute table and MaxLinear's own product page
    contradict the datasheet pin table on this part's feature set, so confirm against the primary PDF
    before fabrication.
### Removed connectors (J1 magjack, J5 JTAG header)
26. **This card has an Ethernet PHY and no Ethernet port.** J1 (HR911130A, C54408) was removed; the
    RTL8201F and every support part stayed. `ETH_TXP/N` and `ETH_RXP/N` end on DNP pads TP1–TP6,
    together with pads for the two magjack centre taps. **No magnetics, Bob-Smith termination or
    common-mode choke is fitted** — whatever terminates the pairs brings its own, which is also why
    the pairs are not length- or impedance-tuned to anything (100 Ω differential is the target, HDG
    Table 33, and is not yet designed in). **Firmware: there is no usable ENET link on this build.**
    Nothing on the card depends on Ethernet. The open decision is where it leaves the board
    (docs/requirements.md §8, docs/field-io.md *Open items* 16).
27. **Debug access is unpopulated pads, not a connector.** J5 (SM07B-SRSS-TB, C160406) was removed;
    TP7–TP14 carry TMS, TCK, TDI, TDO, nRST (`POR_B`), VREF, 3V3 and GND. **VREF is `VDD_1P8`** —
    `NVCC_JTAG` is the 1.8 V bank, so JTAG/SWD on this card is 1.8 V logic and the 3V3 pad is a
    service rail only. Attaching a 3.3 V probe to the signal pads would over-drive the bank. The
    pads have **not** been probed or used to attach a debugger; they are 1.5 mm F.Cu squares at a
    3.0 mm pitch and no mechanical check against any probe adapter has been made. Programming is
    unaffected (USB serial download). (docs/requirements.md §7)
28. **Both DNP pad clusters are placed by anchor, not verified for probe access.** TP1–TP6 sit at
    (85…91, 29…32) and TP7–TP14 at (84…93, 41…44) — in the right-edge area the magjack used to
    occupy, which is where they are *reachable*, but no clearance check against a probe body, a clip
    or a pogo fixture has been done.
