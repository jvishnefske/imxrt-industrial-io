# design.md: the industrial rack I/O controller — **i.MX RT1062 variant**

Goal: a KiCad project, generated from Python, with a minimum unique BOM and every commodity part
taken from the imx6 reference design's JLCPCB-basic set. Reference BOM ~115 lines → **46**
(`bom/unique_parts.csv`).

Tooling: `nix develop --extra-experimental-features 'nix-command flakes' -c just check`
(pytest + BOM budget + ERC + PCB regeneration + DRC summary). Budget: `bom/budget.txt` (46, itemised).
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
inductor, 1.15 V out). **Both converters use one inductor line**: cjiang FNR6045S100MT (C168076),
10 µH ±20 %, Isat 3.2 A and Irms 2.45 A guaranteed (3.5 / 2.7 A typical), DCR 62 mΩ max (48 typical),
shielded, 6.0 × 6.0 × 4.5 mm — L1 on the on-chip DCDC, L2 on the TPS5430. It replaces the 10 µH
SWPA4030S (C38117), the 15 µH SWPA6045S (C83374) and then the DMBJ PNLS6045-100M (C2849537, 4.5 A).
**It is not a 3 A inductor**, so the 3.3 V load is limited to 2.0 A (`I_LOAD_LIMIT` in
`design/buck_comp.py`, docs/backplane.md), not the regulator's 3 A. The TPS5430 output network is
re-derived for 10 µH, the bottom of the datasheet's 10–100 µH range (eight 10 µF output capacitors;
ripple 0.58 A p-p at 28.8 V against 0.38 A with 15 µH; open items 10b and 10c). There is **no 5 V rail**: the PMIC is gone and USB-C is device-only, so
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

**Debug — a Tag-Connect footprint and DNP pads, not a connector** (docs/field-io.md "Debug and
console access" is the canonical description; this is the summary). SWD (the RT1060 defaults to
SWD) is on **J5**, a Tag-Connect TC2050-IDC-NL pogo footprint: copper and three alignment holes, no
BOM line, ARM Cortex Debug 10-pin order. **VREF is 3.3 V** — the RT1062 has one I/O domain and
`NVCC_GPIO` = `VDD_3V3`, so J5 pin 1 is the `VDD_3V3` net. (On the i.MX 8M Nano `NVCC_JTAG` was the
1.8 V bank, so there VREF had to be a separate 1.8 V pad; this is the one place the two builds' debug
pins differ.) No SWO: it needs `JTAG_TDO` on `GPIO_AD_B0_10`, which carries `PHY_INT_B`. **The
LPUART1 console is on test pads TP16 (`CONSOLE_TXD`) and TP17 (`CONSOLE_RXD`)**, with GND on TP15
and 3V3 on TP9, ONOFF and WAKEUP on TP13/TP14; the original 4-pin JST-SH console header is gone. The
10k pull-ups on both lines stay, because LPUART1 is also the ROM serial-download UART. The board has
14 DNP pads in all (TP1…TP8, TP9, TP13…TP17). Flashing is unaffected — ROM serial downloader over
USB-C. **Qwiic / STEMMA QT connector J4** (SM04B-SRSS-TB, C160404, I2C on LPI2C1) took the console
header's slot at the owner's request, so the line the console header left is back: 7 JLC extended SMT lines.

**One 3.3 V I/O domain**: every pad bank (`NVCC_GPIO`, `NVCC_EMC`, `NVCC_SD0`, `NVCC_SD1`) is at
3.3 V, so there is no level translation anywhere and the backplane SMBus (LPI2C4) is a **hardware
peripheral**. On the i.MX 8M Nano it had to be bit-banged because its single `NVCC_I2C` bank stayed
at 1.8 V for the PMIC. The old field analog I²C bus (LPI2C1 on `GPIO_SD_B1_04/05`) went with the DACs it
served; those two pads now carry the Qwiic bus on J4 (docs/field-io.md "I²C — two hardware LPI2C buses").

**CAN is native FlexCAN** (docs/field-io.md "Ports 1 / 2"): FlexCAN1 on `GPIO_B0_02/03` and
FlexCAN2 on `GPIO_AD_B0_02/03` (docs/rt1062-pinmap.md) drive the two SN65HVD230 transceivers
(U18, U19) directly. The `industrial-io`
build needed an MCP2518FD SPI controller and a 40 MHz crystal per bus because the i.MX 8M Nano has
no CAN peripheral at all; that is 2 BOM lines, 8 placed parts and 3 MCU pads saved. The cost is that
FlexCAN1/2 are classic CAN, not CAN FD — FlexCAN3 (`GPIO_EMC_36/37`, ALT9) is the FD instance and
stays reserved. The 16 `GPIO_AD_B1_*` pads are the 4-20 mA inputs.

**Industrial I/O** (docs/backplane.md, docs/field-io.md): DIN 41612 C/2 32-way backplane at 24 V;
**one 12-port (2 × 6) RJ45 block** (Glgnet 45048-99M111, C2942265) owning the front edge, every port
with the same **+24 V on contact 7 and GND on contact 8** and six signal contacts on three twisted
pairs. **11 of the 12 ports populated: 52 channels plus the two buses, on 64 signal contacts**:

| ports | channels | how |
|---|---|---|
| 1–2 | 2 × RS-422 full duplex + 2 × CAN | 2 × SP3485EN per port (driver + receiver, JLC basic) on LPUART4/LPUART5; SN65HVD230 on **native FlexCAN1/2** |
| 3–5 | **18** digital in | **74HC14** Schmitt, IEC 61131-2 Type 1 load |
| 6 | **6** 4-20 mA out | FlexPWM setpoint, LM2904 (JLC preferred) on an 8.6 V CJ431 rail, HL2310A sink; AO0…AO5 |
| 7 | spare | +24 V and GND only, contacts 1–6 not connected |
| 8–9 | **12** digital out | low-side 60 V FET + 100 V flyback, 0.3 A per channel all-on |
| 10–12 | **16** 4-20 mA in | **on-chip ADC1 (11 ch) + ADC2 (5 ch)**, no external ADC; port 12 carries four (contacts 5–6 unused) |

Ports 1–6 are the upper row and 7–12 the lower. The map is the one the first double-sided board
had (`design/fieldmap.py`; DI 3–5, AO 6, spare 7, DO 8–9, AI 10–12): with the outputs back in the
objective, and U1 at `gen.board.BGA_ROT` = 0, the layout search returns it again. A harness made for
the intermediate map of this branch (DI 3–5, AI 7–9, DO 10–11, ports 6 and 12 spare) does not fit.
The ball-to-contact Manhattan total of the chosen layout is 2 756 mm, the best contiguous layout
(`tools/channel_map.py --ports`, docs/field-io.md "Port allocation").

**The six 4-20 mA outputs are back**, on JLC free parts only. The MCP4728 DAC (C478093) and the
TLV9302 op-amp (C882648) stay off the card — no DAC and no op-amp rated for 36.7 V or more exists
in JLC's basic or preferred library, and each was an extended line. The setpoint is a **FlexPWM
pad** (`GPIO_EMC_33/34/38/39`, `GPIO_AD_B0_00/01`) through two RC stages, an **LM2904DR2G** (C18229,
JLC preferred) drives an HL2310A sink (the six sinks are Q13–Q18, the discrete outputs Q1–Q12), and
the op-amps run from an 8.6 V **CJ431** (C3113, basic) shunt rail because their 32 V absolute
maximum is too close to the 30 V field rail. The circuit has not been built, simulated or measured;
docs/field-io.md "4-20 mA outputs" is the canonical description.

Plus an **andon LED stack** and a 3-bit backplane slot ID. The field-I/O rebuild arrived with 24
channels on 6 ports; dropping the PMIC, the LPDDR4, the two SPI CAN controllers and the two I²C ADCs
paid for the rest.

Port 7 is spare, and not for lack of area: it is an allocation decision (open item 18d). The FlexPWM
and ADC pad pools are what bound the 4-20 mA groups (docs/field-io.md "Why this allocation and not
another"). See docs/field-io.md "What fits in 100 × 100".

**Layout** (docs/stackup.md): 6-layer JLC06161H-3313, **100 × 100 mm** (JLCPCB's lowest 6-layer price
tier), **single-sided load — every part on F.Cu, the processor included**, its decoupling in a
2.5 mm band round the package and its balls on a generated dog-bone fan-out of 0.40 / 0.20 mm through
vias (docs/stackup.md "Single-sided load", "BGA fan-out"). The field block is 29.7 % of F.Cu on its
own and the connectors with their keep-outs 45.9 %; the board finishes **84.3 % full at 513
footprints** (8 433 of 10 000 mm²; 81.9 % / 477 before the Qwiic connector, the pogo footprint and
the outputs came back; 79.2 % / 453 before the JLC-basic rework, docs/economy-bom.md)
(docs/field-io.md "What fits in 100 × 100"). The DCDC inductor L1 sits right after the BGA, 12 mm
(centre to centre) from U1. The backplane header is placed on its **card-edge datum**, so 7.44 mm of its housing
overhangs the rear edge — the one documented exception to "every courtyard stays on the board"
(docs/backplane.md "Placement datum").

## Firmware

The board is designed to be easy for `~/src/middleware/firmware-imxrt` (read-only reference) to
support. What ports unchanged:

* LPUART1 console on `GPIO_AD_B0_12`/`13` (on test pads TP16/TP17 now, not a header; docs/field-io.md "Debug and console access").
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
  `0x000027FF`, 18 discrete inputs are `GPIO4` mask `0xFFFFC000` — one masked access per direction,
  and the inputs are inverted by the 74HC14. 16 analog inputs are `ADC1` channels IN5–IN15 and
  `ADC2` channels IN0–IN4, which can be sequenced concurrently. Which pad carries which channel
  changed when the processor moved to F.Cu; docs/rt1062-pinmap.md is the generated pad table and
  the only authority. The six analog outputs are `FLEXPWM` duty cycles (docs/field-io.md "4-20 mA outputs"); there is no DAC to address.
* **RS-422 is LPUART4 / LPUART5**, not LPUART3 / LPUART2: the analog inputs took the whole
  `GPIO_AD_B1` bank. There is no field I²C bus; LPI2C1 on `GPIO_SD_B1_04/05` is the Qwiic bus on J4.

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
| 7 | ERC clean + BOM within budget | done: 46 lines, 0 ERC errors, **no LCSC `unverified` anywhere** |
| 8 | PCB: 6-layer, placement, netlist import | partly done: `just pcb` → 100 × 100 mm, **513 footprints, 372 nets, 84.3 % of F.Cu**, single-sided load (nothing on B.Cu), 0 courtyard overlaps, 0.5 mm fan-out apron + 2.5 mm decoupling band round U1, U1's dog-bone fan-out generated (134/134 signal balls proved to escape, seed 2), plane zones generated; DRC **0 errors** (476 warnings: silk, dangling vias) and ERC 0 on the generated board. Open: routing the single-sided board (pending, docs/stackup.md "Routing"), RMII length matching, JLC DFM check |
| 9 | footprints | **field RJ45 done** — C2942265 generated from drawing GLG-WL-209 (`tools/gen/footprint.py`), every dimension pinned by `tests/test_gen.py`, not yet offered to a physical part. **DIN 41612 done** — generated from the part’s DigiKey EDA model (digikey.com/en/models/1525750, vendored in `data/`), checked pad for pad against both the model and FCI C-8609-2003 rev G; all three rows drilled, rows a + c loaded. **No placeholder footprints left** (`gen.board.STUB_SIZE` is empty; the HR911130A was the last one and the part is gone). Open: microSD shield pad 11, KSZ8081 exposed-pad size assumed, the RT1062 BGA land is a convention |
| 10 | backplane: DIN 41612 C/2 pinout, 24 V input, buck | done (docs/backplane.md); re-targeted to 3.3 V on this branch |
| 11 | field I/O: 12-port block, RS-422 + CAN, DI/DO, 4-20 mA | done (docs/field-io.md): **52 channels and two buses on 11 of 12 ports** (12 DO, 18 DI, 16 AI, 6 AO, 2 CAN, 2 RS-422), CAN on native FlexCAN, 4-20 mA in on the native ADCs, 4-20 mA out as FlexPWM + LM2904 (new, unbuilt). Board area is not what leaves port 7 spare (open item 18d). The ADC pad count is still what stops a 17th analog input |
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
   0.31 mm NSMD, the largest that keeps 0.10 mm to the 0.40 mm site via (0.1046 mm; docs/stackup.md
   "BGA fan-out"). The ball diameter is in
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
   module, which the datasheet permits, and brings POR_B to pad 10 (nRESET) of the Tag-Connect footprint J5. For a card that can
   brown out on a 24 V backplane this should be fitted before production.
   (docs/hdg-verification.md open item 2)
8. **DCDC_PSWITCH discharge is not analysed.** HDG Table 10 #1 note 2 requires it below 0.5 V before
   power-up. The 100 nF discharges back through the 10 k into DCDC_IN, which is the EVK's topology,
   but no bleed resistor is fitted and a fast 24 V removal was not modelled.
9. **About 5 µF short of the DCDC's "about 33 µF"** of external capacitance (27.8 µF on VDD_SOC_IN).
   HDG Table 2's per-rail minimum is met; the 33 µF figure is in the prose of HDG sec. 3. One more
   22 µF 0805 closes it at no new BOM line.
10. **TPS5430 minimum on-time** is the tightest spec on the converter: 275 ns at a 13.75 % duty cycle
    against roughly 200 ns. Pinned by a test, not measured on hardware. It depends on Vin and Vout
    only, so the change to a 10 µH inductor did not move it.
10b. **The buck inductor is not a 3 A inductor, and it saturates inside the TPS5430's current-limit
    window.** The FNR6045S100MT's Isat is 3.2 A guaranteed (3.5 A typical; inductance down ~30 %).
    At the regulator's full 3 A the peak is 3.365 A, and 3.57 A at the worst corner (Vin 28.8 V,
    L −20 % = 8 µH, 400 kHz), which **exceeds Isat by 11 %**; Irms is 3.01 A against 2.45 A. The
    10 µH *value* is right, the *current* is not, so the 3.3 V load is limited to
    `I_LOAD_LIMIT` = 2.0 A (docs/backplane.md): worst-corner peak 2.57 A against the 2.67 A
    (= 3.2 / 1.2) that keeps a 20 % saturation margin, Irms 2.01 A, copper loss 0.25 W. The card's
    own worst case is 0.93 A (0.7 A design point + 0.226 A Qwiic cable), worst-corner peak 1.50 A,
    so Isat is 2.1× that. The regulator's high-side limit is 4.0 / 5.0 / 6.0 A min/typ/max, so on a
    dead short the inductor still saturates before the cycle-by-cycle limit trips — as the 15 µH it
    replaced also did (2.5–2.7 A Isat) and as the PNLS6045-100M did at 4.5 A; this part's Isat is
    1.3 A lower. No 6 × 6 mm 10 µH part at JLC clears 6 A; the ones that do are 12 × 12 mm
    (e.g. SXN SMDRI127-100MT, C9904, 9 A).
10c. **The loop is not simulated, and the inductor's thermal and L-versus-current behaviour are
    taken from a catalogue row.** The datasheet does publish an Irms (2.7 A typical, 2.45 A
    guaranteed, 40 K rise from 20 °C ambient), which holds at the 2 A limit (2.01 A) and not at
    3 A. DCR is 48 mΩ typical / 62 mΩ max, so the part dissipates 0.19–0.25 W at 2 A (0.43–0.56 W
    at 3 A, over the rating) and 26–33 mW at the 0.7 A design point. The catalogue has **no
    L-versus-current curve for the 6045 and no core-loss data**: inductance at 2 A or 3 A is not
    known, only that it has fallen ~30 % at 3.2 A. The compensation network was re-derived for
    10 µH by the datasheet procedure (design/buck_comp.py: F_LC 4.64 kHz, Vout 3.324 V nominal) and
    is unchanged by the part swap, since L is still 10 µH ±20 %; it has been neither simulated nor
    measured: a load-step test on the first board is required. TI's exact Figure 7-11 operating
    point (15 µH) is no longer what is built.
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
16. **The 4-20 mA output stage is a new, unbuilt circuit.** The MCP4728 / TLV9302 version (and its
    loop-compliance and Vos items, old 16 and 16b) is gone; its replacement is a FlexPWM setpoint, an
    LM2904 on an 8.6 V CJ431 rail and an HL2310A sink (docs/field-io.md "4-20 mA outputs"). Every
    figure there is arithmetic from datasheet limits (`design/ao_pwm.py`, `tests/test_industrial.py`):
    nothing has been simulated or measured, the filter ripple and the accuracy are not verified on
    hardware, and the sink FET's dissipation is arithmetic only.
17. **Digital inputs are Type 1 on current but not on worst-case thresholds.** The 74HC14 front end
    draws 2.75 mA at 15 V (Type 1 wants ≥ 2 mA; the divider it replaced drew 209 µA) and its typical
    switching points — ON 13.1 V, OFF 7.1 V — sit inside IEC's undefined 5–15 V band. But the
    74HC14's worst-case threshold ratio at 3.3 V (3.85) is wider than the Type 1 window (3.0), so no
    divider can meet both corners; this one guarantees OFF ≤ 4.37 V and ON ≥ 17.43 V. A compliant
    worst case needs a comparator or a dedicated DI front end. (docs/field-io.md)
18. **No fuse fitted.** The F1 position between `P24V` and `P24V_FIELD` carries a 0 Ω link, and it
    now feeds twelve field contacts rather than four, at a 4.2-4.3 A worst case
    (`tests/test_industrial.py::test_backplane_24v_contacts_cover_the_current_budget`; it includes the
    six 20 mA output loops and the 18 mA op-amp rail). A 5 A PTC or
    6.3 A slow-blow is the right part
    (docs/backplane.md "Field 24 V distribution").
18b. **The CAN pair TVS does not cover the SN65HVD230's −4 V DC bus rating.** The PSM712 stands off
    −7 V; no TVS covers −4 V (the usual CAN arrays are ±24 V). With no isolation on this card the
    field GND must be common. (docs/field-io.md)
18c. **CAN has not been clocked, enumerated or driven.** The wiring is from datasheets only; nothing
    has been built or probed.
18d. **One field port is spare, and not for lack of area.** Port 7 carries +24 V and GND
    only. The published "the 12th port does not place" result was measured with the Ethernet
    magjack and the debug header fitted; dropping both for DNP pads freed 393 mm² (3.9 % of the
    board, measured), and on the double-sided board 12 DO / 24 DI / 16 AI / 6 AO — 58 channels
    filling all twelve ports — placed at 82.0 % (figure from the double-sided board, not
    re-measured). The built allocation is 52 channels and two buses on 11 ports at 84.3 % with
    U1 on F.Cu: filling port 7 is an allocation decision, and no allocation that fills it has been
    placed on the single-sided board. (docs/field-io.md "Where the ceiling is, measured")
18e. **No Ethernet magnetics, no Bob-Smith network, no pair-stub impedance work.** The MDI pairs end
    on DNP pads, so this build has an Ethernet PHY and **no working Ethernet port**. A magjack (or
    whatever terminates them) brings its own transformer, common-mode choke and terminations; none of
    that is on this card and the `Eth` netclass's 100 Ω geometry is not carried through to the pads.
18f. **The debug and console pads have never been probed.** TP9, TP13…TP17 and the Tag-Connect
    footprint J5 are the right nets at the right voltage on paper. No probe has been clipped to the
    pads, no Tag-Connect cable has been seated on J5, and no clearance check was done for a probe
    body, a pogo fixture or a tack-on connector around them — the pads were placed on an anchor
    grid, not to a fixture drawing. Same for TP1…TP8.
19. **No series protection on the 4-20 mA input shunts**: 24 V applied to an `AIn` pin puts 4.8 W into a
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
    size is the binding constraint**: the block alone is 29.7 % of F.Cu and the board is 84.3 % full
    (docs/field-io.md "What fits in 100 × 100").
36b. **The two front M3 holes are no longer in the corners** — (4, 67.5) and (96, 67.5), behind the
    field block (`gen.board.HOLE_FRONT_Y`) — so the last 32.5 mm of board, and the block's 6.1 mm
    beyond it, is unsupported. In a rack the front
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
    excluded (`tools/via_policy.py`), and instead the generated fan-out proves all 134 signal balls
    escape over the same three layers on plain through vias (docs/stackup.md "BGA fan-out"). Whether
    the whole board then routes to zero open connections is not yet known: the route is pending
    (docs/stackup.md "Routing").
38. **`U4` is intentionally unused** (it was the RTL8201F), so that `U5`..`U11` keep their numbers and
    the field-I/O merge stays clean.
