# design.md: the industrial rack I/O controller — **i.MX RT1062 variant**

Goal: a KiCad project, generated from Python, with a minimum unique BOM and every commodity part
taken from the imx6 reference design's JLCPCB-basic set. Reference BOM ~115 lines → **47**
(`bom/unique_parts.csv`).

Tooling: `nix develop --extra-experimental-features 'nix-command flakes' -c just check`
(pytest + BOM budget + ERC + PCB regeneration + DRC summary). Budget: `bom/budget.txt` (47, itemised).
**The schematic and PCB are generated** — edit `design/rt1062_core.py` (processor) or
`design/imx8nano.py` (board), then `just sch` / `just pcb` / `just pinmap`. Never hand-edit
`kicad/*.kicad_sch` or `kicad/*.kicad_pcb`.

## Naming, and the deprecated Nano variant

**The i.MX 8M Nano variant is deprecated.** This board — the RT1062 — is the product, and it lives
on `main` as linear history. The Nano work is reference only, archived on two branches that are not
maintained and that nothing should be ported *to*:

* **`industrial-io`** — the 12-port field-I/O rebuild carried out on the i.MX 8M Nano. Its newer
  commits (dropping J1/J5 for DNP pads, the DIN 41612 card-edge datum) have been ported here.
* **`pcb`** — the Nano board before that rework, with the owner's local KiCad GUI edits.

`main` was built as: the common history to the 100 × 100 outline, then the four `industrial-io`
12-port commits, then the eight RT1062 fork commits replayed on top of them (the merge rebased
away), then the RT1062's native-peripheral and channel-count work, then these ports. No merge
commits.

**The repository, `design/imx8nano.py`, `kicad/imx8nano.*` and the `imx8nano:` footprint library
keep their names**: keeping them is what let the fork and the field-I/O rework combine without a
rename-plus-content conflict. Everything processor-specific lives in `design/rt1062_core.py`, which
`design/imx8nano.py` calls through a small helper namespace.

Rename the paths now that no other branch is in flight.

## Decisions

**Processor** (docs/requirements.md): NXP **MIMXRT1062CVL5B** (C2990557), Cortex-M7 528 MHz,
MAPBGA-196 10 x 10 mm 0.65 mm pitch, 1 MB on-chip RAM, **no internal flash**, industrial grade.
No DRAM: the 1 MB OCRAM is the working memory and no SEMC SDRAM is fitted, which frees all 42 EMC
pads for field I/O.

**Power** (docs/backplane.md): backplane 24 V → series Schottky + SMBJ33CA TVS → **TPS5430 → 3.3 V
in one stage**. The processor's core rail comes from its own on-chip DCDC (3.3 V in, 10 µH external
inductor, 1.15 V out). There is **no 5 V rail**: the PMIC is gone and USB-C is device-only, so
nothing needs one. Consequence: USB-C can no longer bench-power the board.

**Boot** (docs/requirements.md sec. 5): **W25Q128JVSIQ QSPI NOR on FlexSPI A** (JLC basic), with
`BOOT_MODE = 0b10` and all 12 `BT_CFG` pads strapped low. Recovery by ROM serial downloader over
USB OTG1 or LPUART1. The firmware's HyperFlash driver needs a QSPI equivalent — see *Firmware* below.

**Ethernet — a PHY, and no port**: **KSZ8081RNBCA** (C89763) on RMII in 50 MHz reference-clock mode,
at MDIO address 2. Chosen because it is the PHY the owner's firmware already drives on the
MIMXRT1050-EVKB; it also needs no crystal of its own. The **HR911130A magjack is not fitted**: the
two MDI pairs, the magjack's two centre taps and the PHY's two LED outputs end on unpopulated DNP
pads TP1…TP8, a short run from the QFN-32. Everything on the processor side stays, so a jack can
come back on a later revision without touching the MAC — but **there is no usable ENET link on this
build**: no magnetics, no Bob-Smith network, and no impedance work on the pair stubs. Where Ethernet
leaves the board (a magjack, or two pairs on a wider backplane connector) is deliberately open.

**Debug — DNP pads, not a connector**: SWD (the RT1060 defaults to SWD) on **TP9…TP15**: 3V3, SWDIO,
SWCLK, POR_B, ONOFF, WAKEUP, GND, in the order the deleted 7-pin JST-SH (SM07B-SRSS-TB, C160406) had
them, so an existing fly-lead harness still maps 1:1. **VREF is 3.3 V** — the RT1062 has one I/O
domain and `NVCC_GPIO` = `VDD_3V3`, so TP9 is both the probe's level reference and the 3V3 service
pad. (On the i.MX 8M Nano `NVCC_JTAG` was the 1.8 V bank, so there VREF had to be a separate 1.8 V
pad; this is the one place the two builds' debug pads differ.) No SWO: it needs `JTAG_TDO` on
`GPIO_AD_B0_10`, which carries `PHY_INT_B`. LPUART1 console stays on the 4-pin JST-SH. Flashing is
unaffected — ROM serial downloader over USB-C.

**One 3.3 V I/O domain**: every pad bank (`NVCC_GPIO`, `NVCC_EMC`, `NVCC_SD0`, `NVCC_SD1`) is at
3.3 V, so there is no level translation anywhere and both I²C buses — the field analog bus (LPI2C1)
and the backplane SMBus (LPI2C4) — are **hardware peripherals**. On the i.MX 8M Nano both had to be
bit-banged because its single `NVCC_I2C` bank stayed at 1.8 V for the PMIC.

**CAN is native FlexCAN** (docs/field-io.md "Ports 1 / 2"): FlexCAN1 on `GPIO_EMC_17/18` and
FlexCAN2 on `GPIO_EMC_09/10` drive the two SN65HVD230 transceivers directly. The `industrial-io`
build needed an MCP2518FD SPI controller and a 40 MHz crystal per bus because the i.MX 8M Nano has
no CAN peripheral at all; that is 2 BOM lines, 8 placed parts and 3 MCU pads saved. The cost is that
FlexCAN1/2 are classic CAN, not CAN FD — FlexCAN3 (`GPIO_EMC_36/37`, ALT9) is the FD instance and
stays reserved. Eight `GPIO_AD_B1_*` ADC1 pads are still reserved for the 4-20 mA inputs.

**Industrial I/O** (docs/backplane.md, docs/field-io.md): DIN 41612 C/2 32-way backplane at 24 V;
**one 12-port (2 × 6) RJ45 block** (Glgnet 45048-99M111, C2942265) owning the front edge, every port
with the same **+24 V on contact 7 and GND on contact 8** and six signal contacts on three twisted
pairs. **11 of the 12 ports populated, 52 channels**:

| ports | channels | how |
|---|---|---|
| 1–2 | 2 × RS-422 full duplex + 2 × CAN | 2 × SP3485EN per port (driver + receiver, JLC basic) on LPUART4/LPUART5; SN65HVD230 on **native FlexCAN1/2** |
| 3–4 | **12** digital out | low-side 60 V FET + 100 V flyback, 0.3 A per channel all-on |
| 5–7 | **18** digital in | **74HC14** Schmitt, IEC 61131-2 Type 1 load |
| 8–10 | **16** 4-20 mA in | **on-chip ADC1 (11 ch) + ADC2 (5 ch)**, no external ADC |
| 11 | **6** 4-20 mA out | MCP4728 DAC → **TLV9302 on the 24 V field rail** → ground-referenced sink |
| 12 | spare | +24 V and GND only |

Plus an **andon LED stack** and a 3-bit backplane slot ID. The field-I/O rebuild arrived with 24
channels on 6 ports; dropping the PMIC, the LPDDR4, the two SPI CAN controllers and the two I²C ADCs
paid for 28 more channels and 5 more ports.

Port 12 is unpopulated because that is what the area measured out at **when the Ethernet magjack and
the debug header were still fitted**. Dropping both for DNP pads handed 393 mm² back, and the
12th port now *does* place: 12 DO / 24 DI / 16 AI / 6 AO — 58 channels on all twelve ports — places
at **82.0 %** (re-measured). It has not been built, because that is an allocation decision and not
part of porting the connector changes. See docs/field-io.md "What fits in 100 × 100" and open
item 18d.

**Layout** (docs/stackup.md): 6-layer JLC06161H-3313, **100 × 100 mm** (JLCPCB's lowest 6-layer price
tier), **single-sided load — every part on F.Cu, the processor included**, its decoupling in a
2.5 mm band round the package and its balls on a generated dog-bone fan-out of 0.45 / 0.20 mm through
vias (docs/stackup.md "Single-sided load", "BGA fan-out"). The field block is 29.7 % of F.Cu on its
own and the connectors with their keep-outs 46.4 %; the board finishes **81.9 % full at 477
footprints** (80.6 % with U1 on B.Cu; 79.2 % / 453 before the JLC-basic rework, docs/economy-bom.md)
(docs/field-io.md "What fits in 100 × 100"). The backplane header is placed on its **card-edge datum**, so 7.44 mm of its housing
overhangs the rear edge — the one documented exception to "every courtyard stays on the board"
(docs/backplane.md "Placement datum").

## Firmware

The board is designed to be easy for `~/src/middleware/firmware-imxrt` (read-only reference) to
support. What ports unchanged:

* LPUART1 console on `GPIO_AD_B0_12`/`13`.
* KSZ8081 PHY on RMII with the MAC driving `ENET_REF_CLK`; PHY reset on **GPIO1_IO09** and PHY
  interrupt on **GPIO1_IO10**, which are the same GPIO lines `board_pins::imxrt::evkb` documents.
* MDIO address **2**, which `enet.rs`'s probe expects.
* USB OTG1 device for CDC.

What needs work:

* **CAN is FlexCAN, not SPI.** The `industrial-io` design drove two MCP2518FD controllers over SPI;
  this board has nothing on SPI. The firmware wants `FLEXCAN1` on `GPIO_B0_02/03` (ALT2) and
  `FLEXCAN2` on `GPIO_AD_B0_02/03` (ALT0), bit timing derived from the 24 MHz crystal through the
  CAN clock root, and no chip-select or interrupt GPIO at all. There is no CAN FD on these two
  instances; `FLEXCAN3` is the FD-capable one and its pads are unconnected.
* **The field I/O is wide now, and it is register-shaped.** 12 discrete outputs are `GPIO4` mask
  `0x000020FF`, 18 discrete inputs are `GPIO4` mask `0xFFFFC000` — one masked access per direction,
  and the inputs are inverted by the 74HC14. 16 analog inputs are `ADC1` channels IN5–IN15 and
  `ADC2` channels IN0–IN4, which can be sequenced concurrently. 6 analog outputs are two MCP4728s
  that both arrive at I²C 0x60 and have to be re-addressed one at a time through `DAC_LDAC0` /
  `DAC_LDAC1` at commissioning — that is the one piece of real firmware work the channel count
  added. docs/rt1062-pinmap.md is the generated pad table.
* **RS-422 is LPUART4 / LPUART5**, not LPUART3 / LPUART2: the analog inputs took the whole
  `GPIO_AD_B1` bank. The field I²C bus is LPI2C1 on its `GPIO_SD_B1_04/05` alternates.

* **Flash driver.** `src/hyperflash.rs` is HyperFlash-specific. QSPI NOR needs its own FlexSPI LUT,
  a new Flash Configuration Block (cf. `fixtures/rt1050-evkb-factory-fcb.bin`) and a 16 MB /
  4 kB-sector flash map in `src/layout.rs`. The ROM reads the FCB from the device, so the board
  straps do not change — only the image does.
* **Board profile.** `board-pins` needs an `imxrt::<thisboard>` module beside `evkb`:
  docs/rt1062-pinmap.md is the draft table for it.
* **RT1062 vs RT1052.** The crate's pad/GPIO/ALT rules carry over unchanged (the HDG says the two
  parts are pin-to-pin compatible), but `board-pins` documents RT1050 register bases; confirm them
  for the RT1062 before trusting the daisy-chain addresses.

## Tasks

| # | task | status |
|---|---|---|
| 1 | requirements + BOM rationalization | done; every rail number now cites IMXRT1060CEC or the HDG, not an estimate |
| 2 | tooling: flake, generators, BOM check, ERC | done |
| 3 | ball map: 196 of 196 balls (data/rt1062_balls.csv) | **done** — datasheet Tables 82/83, cross-checked ball-by-ball against the EasyEDA/LCSC C2990557 symbol, zero mismatches (docs/pin-data.md) |
| 4 | alternate pin functions | **done** — `data/rt1062_pinmux.csv`, 984 ALT options from NXP's own `fsl_iomuxc.h`; every ALT the design uses is checked against it by a test |
| 5 | verify items against the HDG / datasheet (docs/hdg-verification.md) | done and applied; open: the **industrial** datasheet IMXRT1060IEC has not been read, and there is no external reset supervisor |
| 6 | schematic generation: design/rt1062_core.py + design/imx8nano.py → kicad/imx8nano.kicad_sch | done (remaining placeholders in docs/schematic-todo.md) |
| 7 | ERC clean + BOM within budget | done: 47 lines, 0 ERC errors, **no LCSC `unverified` anywhere** |
| 8 | PCB: 6-layer, placement, netlist import | partly done: `just pcb` → 100 × 100 mm, **477 footprints, 360 nets, 81.9 % of F.Cu**, single-sided load (nothing on B.Cu), 0 courtyard overlaps, 0.5 mm fan-out apron + 2.5 mm decoupling band round U1, U1's dog-bone fan-out generated (130/130 signal balls proved to escape), plane zones generated; DRC **0 errors** on the generated board. Open: routing the single-sided board (pending, docs/stackup.md "Routing"), RMII length matching, JLC DFM check |
| 9 | footprints | **field RJ45 done** — C2942265 generated from drawing GLG-WL-209 (`tools/gen/footprint.py`), every dimension pinned by `tests/test_gen.py`, not yet offered to a physical part. **DIN 41612 done** — generated from the part’s DigiKey EDA model (digikey.com/en/models/1525750, vendored in `data/`), checked pad for pad against both the model and FCI C-8609-2003 rev G; all three rows drilled, rows a + c loaded. **No placeholder footprints left** (`gen.board.STUB_SIZE` is empty; the HR911130A was the last one and the part is gone). Open: microSD shield pad 11, KSZ8081 exposed-pad size assumed, the RT1062 BGA land is a convention |
| 10 | backplane: DIN 41612 C/2 pinout, 24 V input, buck | done (docs/backplane.md); re-targeted to 3.3 V on this branch |
| 11 | field I/O: 12-port block, RS-422 + CAN, DI/DO, 4-20 mA | done (docs/field-io.md): **52 channels on 11 of 12 ports**, CAN on native FlexCAN, 4-20 mA in on the native ADCs, both I²C buses native. Board area was what stopped the 12th port at 83.5 % occupancy; at 79.2 % it no longer does (open item 18d). The ADC pad count is still what stops a 17th analog input |
| 12 | andon stack + user LED | done; C34499 is an assumption for the requested `c3499` |
| 13 | parts re-sourced to the imx6 basic set | done (docs/parts-from-imx6.md) |
| 14 | open electrical items | see *Assumptions and unverified items* below |
| 15 | JLCPCB fab/assembly package | **done** — `just fab` (tools/fab.py) → fab/: gerber+drill zip, JLC BOM/CPL, manifest with order settings; gates on DRC errors, warns (or fails with `strict=true`) on the open connections; JLC's server-side DFM check remains open |

## Assumptions and unverified items

Everything below is a decision made without a primary source, or a known gap. Each is also recorded
in the doc that owns it.

### Processor and its data
1. **The industrial datasheet (IMXRT1060IEC) has not been read.** Every electrical number in this
   repo comes from IMXRT1060**C**EC (consumer). Section 6 — the ballout — is the same package and the
   same table, so the pin data is safe; the operating ranges, currents and temperature tables are
   not necessarily. The one known difference is VDD_SOC_IN maximum: 1.3 V consumer, **1.26 V
   industrial**. *Re-read before fabrication.* (docs/pin-data.md gap 6)
2. **The ball map's second source is third-party.** The datasheet's own Tables 82/83 are primary, and
   the EasyEDA/LCSC symbol for C2990557 agrees on all 196 balls — but that symbol is a vendor
   library, not an NXP document. No public BSDL or IBIS for MIMXRT1062 was found.
   (docs/pin-data.md gap 4)
3. **The BGA land pattern is sized from a conventional ball, not a datasheet number.** The land is
   0.25 mm NSMD (83 % of the usual 0.30 mm ball for this pitch; 0.25 rather than 0.30 so a 0.45 mm
   site via clears it by 0.1096 mm, docs/stackup.md "BGA fan-out"). The ball diameter is in
   Figure 53, which `pdftotext` renders as an image. (docs/pin-data.md gap 1)
4. **ADC channel numbers are rule-derived.** Only ADC1_IN0, IN5, IN6, IN9, IN10 and IN15 are
   confirmed from SDK examples; the rest follow the pad rule documented in `board-pins`. This affects
   documentation and firmware, not the netlist. (docs/pin-data.md gap 2)
5. **ALT numbers come from the SDK's `fsl_iomuxc.h`**, not from IMXRT1060RM's IOMUXC chapter. They
   agree with the HDG's own ROM pinmux table everywhere the two overlap. (docs/pin-data.md gap 5)
6. **`BOOT_CFG = 0x00` is taken to select FlexSPI serial NOR** on the strength of HDG Table 11; the
   `BOOT_CFG1[7:4]` encoding was not read out of the reference manual. All 12 straps are resistor
   positions, so any value can be set without a board cut. (docs/schematic-todo.md)

### Electrical
7. **No external reset supervisor on POR_B.** HDG Table 10 #1 *recommends* one with a threshold above
   2.6 V "to guarantee the chip safety during power down"; this board relies on the internal POR
   module, which the datasheet permits, and brings POR_B to the debug header. For a card that can
   brown out on a 24 V backplane this should be fitted before production.
   (docs/hdg-verification.md open item 2)
8. **DCDC_PSWITCH discharge is not analysed.** HDG Table 10 #1 note 2 requires it below 0.5 V before
   power-up. The 100 nF discharges back through the 10 k into DCDC_IN, which is the EVK's topology,
   but no bleed resistor is fitted and a fast 24 V removal was not modelled.
9. **About 5 µF short of the DCDC's "about 33 µF"** of external capacitance (27.8 µF on VDD_SOC_IN).
   HDG Table 2's per-rail minimum is met; the 33 µF figure is in the prose of HDG sec. 3. One more
   22 µF 0805 closes it at no new BOM line.
10. **TPS5430 minimum on-time** is the tightest spec on the converter: 275 ns at a 13.75 % duty cycle
    against roughly 200 ns. Pinned by a test, not measured on hardware.
11. **The 24 V TVS clamps at 53.3 V, above the TPS5430's 40 V VIN absolute maximum.** No 600 W TVS
    stands off a 19.2–30 V rail and clamps below 40 V. Every *diode* on a 24 V node is 100 V (SS210),
    so the buck IC is the single remaining part under-rated against its own clamp. The mitigation is
    the series input Schottky plus ~20 µF of bulk. **Not verified by analysis or test.** A 55 V-class
    buck or a series input choke would close it. (docs/backplane.md)
12. **Crystal load capacitors are 15p for both crystals** because that is already a BOM line. The
    24 MHz part's own CL was never read; the 32.768 kHz part wants ~19p, so the RTC runs about
    +15 ppm (1.3 s/day) fast. 18p (C1549, also an imx6 part) is the drop-in.
    (docs/hdg-verification.md open item 5)
13. **XTALI bias is 2 M, not the HDG's 2.2 M** (−9 %). It sets start-up time, not frequency.
14. **PHY MDIO and INTRP pull-ups are 1k5, not the datasheet's 1.0 k** (+50 %). MDC runs at ≤ 2.5 MHz.
15. **No series damping resistor on `FLASH_SCLK`.** Common at 100+ MHz FlexSPI clocks; the trace is
    short and there is no 22R BOM line. Add it if the first board rings.
16. **The 4-20 mA loop driver runs from the 24 V field rail**, because neither 5 V (gone with the
    PMIC) nor 3.3 V can make the FET gate drive. TLV9302 (40 V) with a 2 × 10k gate divider, which
    caps Vgs at 15.0 V against the ±20 V limit. Loop compliance 875 Ω at the 19.2 V worst-case
    rail, 1.75× the 500 Ω requirement. Vos cost: 0.29 % of span, up from 0.16 %.
    **Not measured on hardware.** (docs/field-io.md "The compliance problem, and the fix")
16b. **The sink FET dissipates up to 0.576 W into a shorted loop** in a SOT-23, four channels at
    once. Unchanged from the previous revision, not analysed. (docs/field-io.md open item 16)
17. **Digital inputs are Type 1 on current but not on worst-case thresholds.** The 74HC14 front end
    draws 2.75 mA at 15 V (Type 1 wants ≥ 2 mA; the divider it replaced drew 209 µA) and its typical
    switching points — ON 13.1 V, OFF 7.1 V — sit inside IEC's undefined 5–15 V band. But the
    74HC14's worst-case threshold ratio at 3.3 V (3.85) is wider than the Type 1 window (3.0), so no
    divider can meet both corners; this one guarantees OFF ≤ 4.37 V and ON ≥ 17.43 V. A compliant
    worst case needs a comparator or a dedicated DI front end. (docs/field-io.md)
18. **No fuse fitted.** The F1 position between `P24V` and `P24V_FIELD` carries a 0 Ω link, and it
    now feeds twelve field contacts rather than four, at a 4.24 A worst case. A 5 A PTC or
    6.3 A slow-blow is the right part
    (docs/backplane.md "Field 24 V distribution").
18b. **The CAN pair TVS does not cover the SN65HVD230's −4 V DC bus rating.** The PSM712 stands off
    −7 V; no TVS covers −4 V (the usual CAN arrays are ±24 V). With no isolation on this card the
    field GND must be common. (docs/field-io.md)
18c. **CAN has not been clocked, enumerated or driven.** The wiring is from datasheets only; nothing
    has been built or probed.
18d. **The 12th field port now fits, and has not been taken.** The published "the 12th port does not
    place" result was measured with the Ethernet magjack and the debug header fitted. Dropping both
    for DNP pads freed 393 mm² (3.9 % of the board, measured), and re-sweeping the counts shows
    12 DO / 24 DI / 16 AI / 6 AO — 58 channels filling all twelve ports — places at 82.0 %. The
    built allocation is still 52 channels on 11 ports: taking the port is an allocation decision,
    not a consequence of the connector change. (docs/field-io.md "Where the ceiling is, measured")
18e. **No Ethernet magnetics, no Bob-Smith network, no pair-stub impedance work.** The MDI pairs end
    on DNP pads, so this build has an Ethernet PHY and **no working Ethernet port**. A magjack (or
    whatever terminates them) brings its own transformer, common-mode choke and terminations; none of
    that is on this card and the `Eth` netclass's 100 Ω geometry is not carried through to the pads.
18f. **The debug pads have never been probed.** TP9…TP15 are the right nets at the right voltage on
    paper. No probe has been clipped to them, and no clearance check was done for a probe body, a
    pogo fixture or a tack-on connector around the cluster — they were placed on an anchor grid, not
    to a fixture drawing. Same for TP1…TP8.
19. **No series protection on the 4-20 mA shunts**: 24 V applied to an `AIn` pin puts 4.8 W into a
    120 Ω 0402. Same exposure as the MS1 reference.
20. **Analog accuracy is not budgeted end to end** and nothing is calibrated.
21. **RS-422 is point-to-point only** — each port is two SP3485EN with the driver strapped on
    (DE = /RE = 3V3) and the receiver strapped on (DE = /RE = GND). The enables exist on the part
    now, so a multi-drop build is two GPIOs and two straps away (docs/economy-bom.md).
22. **No galvanic isolation anywhere**; field GND = board GND = backplane GND.
23. **Hot swap is not supported** — no sequencing, inrush limiting or staggered contacts.
24. **HL2310A Rds(on) at Vgs = 3.3 V is not published**; only the 4.5 V figure (125 mΩ max).
    IRLML0060TRPbF (C67274) is the pin-compatible, better-documented Extended alternative.
25. **The ADC channel numbers are not from an NXP table.** `rt1062_core.ADC_PADS` follows NuttX's
    RT106x pad header, which agrees with the six channels the MCUXpresso SDK examples pin down and
    with the owner's `board-pins` crate, but not with IMXRT1060RM directly. It affects firmware,
    not the netlist. (docs/field-io.md open item 12)
26. **JLC basic/preferred classes and all stock/price figures are as of 2026-12-05** and are volatile.

### Part numbers and footprints
27. **`c3499` → C34499 (KT-0805W white)**. The requested number does not exist at LCSC; C34499 is the
    white member of the same KENTO 0805 family as the confirmed yellow and green. *Confirm before
    ordering.* (docs/field-io.md)
28. **KSZ8081RNBCA exposed-pad size** 3.1 × 3.1 mm, taken from the stock KiCad footprint rather than
    the PHY's package drawing.
29. *(closed twice)* ~~**DIN 41612 footprint equivalence.**~~ First closed by checking KiCad's
    stock C/2 footprint against FCI drawing C-8609-2003 rev G; then the owner compared it with the
    part's own DigiKey EDA model (digikey.com/en/models/1525750) and found discrepancies — the
    model drills all three rows (48 holes) and uses 1.0922 mm holes in 1.6002 mm pads — so the
    footprint is now generated from the vendored model
    (`tests/test_gen.py::test_din41612_reproduces_the_digikey_model`,
    `tests/test_pcb.py::test_din41612_footprint_matches_the_amphenol_drawing`). The header is
    placed on its card-edge datum, housing overhanging the rear edge by 7.44 mm
    (docs/backplane.md "Placement datum").
30. **The field RJ45 footprint is generated from a drawing, not measured.** Every dimension of
    `RJ45_Glgnet_45048-99M111_2x6_Shielded_THT` is transcribed from Glgnet drawing GLG-WL-209 and
    pinned by `tests/test_gen.py`, but **no physical part has been offered to it**. Print it 1:1 and
    check before committing a panel — especially the asymmetric shield-tab depths (3.05/15.47 left,
    3.05/11.38 right), which are the one feature a mirrored transcription would hide.
    (docs/field-io.md)
31. **microSD pad 11** — pre-existing gap, unchanged (docs/stackup.md "Known gaps"). The HR911130A
    placeholder-footprint gap is closed by deletion: the part is off the card.
32. **USB-C pad numbering** is a third-party transcription of the LCSC datasheet.
33. **USB-C CC Rd is 4k7, not the spec 5k1** (inside the ±20 % window).
34. *(closed)* The SP3077EEN and its disputed pin map are gone: the RS-422 ports are SP3485EN
    now, standard half-duplex order `1 RO, 2 /RE, 3 DE, 4 DI, 5 GND, 6 A, 7 B, 8 VCC` (MaxLinear
    SP3485 pin table), checked by `tests/test_industrial.py::test_two_full_duplex_rs422_ports`.

### Mechanical / assembly
35. *(resolved)* ~~Double-sided assembly is required~~ — the board is a single-sided load since
    commit 4608e31: every part, U1 included, is on F.Cu, so it is one Economic PCBA side, one reflow,
    no hand-placed BGA. What it cost is a longer decoupling loop (caps beside the package instead of
    opposite the balls), which has not been measured. (docs/stackup.md "Single-sided load",
    "Decoupling around the BGA"; docs/economy-bom.md)
36. **The board is 100 × 100 mm** for JLCPCB's cheapest 6-layer tier; the mechanical envelope of the
    target rack has not been checked. That size is not a standard Eurocard — a 3U card is
    100 × 160 mm — so this board needs its own carrier or an adapter. **With the 12-port block the
    size is the binding constraint**: the block alone is 29.4 % of F.Cu, and that is what decides
    how many ports are populated (docs/field-io.md "What fits in 100 × 100").
36b. **The two front M3 holes are no longer in the corners** — (4, 61.5) and (96, 61.5), behind the
    field block — so the connector end of the card overhangs 38 mm unsupported. In a rack the front
    panel carries it; on a bench it needs a prop. (docs/backplane.md "Board outline")
37. **Placement is generated, not reviewed.** `gen.board.place_all` is a pull-ordered first-fit
    followed by four refinement sweeps, scored by `tools/place_metric.py` (docs/stackup.md
    "Placement optimisation"); nothing in it knows about thermal spreading, EMC zoning or the
    clearances of a populated rack. Mating-face orientation is set only for the parts whose
    footprint courtyard is asymmetric enough to infer it (the DIN header, the field block, USB-C);
    the microSD and JST courtyards are symmetric, so those parts are placed but not aimed.
37b. **The double-sided board did not route to zero open connections.** Three routing layers
    (F.Cu, In2, B.Cu) for a full-grid 196-ball 0.65 mm BGA is below the usual
    one-layer-per-two-ball-rows guidance, which wants four. The two ways out recorded then were
    via-in-pad on the processor's power balls (a filled-and-capped fab option) or a second inner
    signal layer. The single-sided board takes neither: via-in-pad and filled/capped vias are now
    excluded (`tools/via_policy.py`), and instead the generated fan-out proves all 130 signal balls
    escape over the same three layers on plain through vias (docs/stackup.md "BGA fan-out"). Whether
    the whole board then routes to zero open connections is not yet known: the route is pending
    (docs/stackup.md "Routing").
38. **`U4` is intentionally unused** (it was the RTL8201F), so that `U5`..`U11` keep their numbers and
    the field-I/O merge stays clean.
