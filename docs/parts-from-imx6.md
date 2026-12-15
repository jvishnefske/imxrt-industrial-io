# Parts sourced from the imx6 reference design

The i.MX6Q reference design (`imx6-industrial-sbc/minimal`, an OpenRex-derived industrial SBC) was
converted to JLCPCB **basic** parts for every resistor, capacitor and diode — see its git log,
`6ab3454 "...all R/C/D basic"` and `2236089 "...resistors to basic"`. This board re-uses that part set
so the two boards share stock and so every commodity line is a known-good JLC basic/preferred part.

## How the table is produced and gated

* `tools/imx6_parts.py <imx6>/minimal` parses the reference `*.kicad_sch` and writes
  **`data/imx6_parts.csv`** (100 lines, 493 placements) — ref class, value, footprint, LCSC, qty.
  The reference tree lives outside this repo, so the extraction is checked in rather than re-run in CI.
* **`tests/test_parts_from_imx6.py`** fails if any line in `bom/unique_parts.csv` has an LCSC that is
  neither in `data/imx6_parts.csv` nor declared in its `NEW_PARTS` table with a reason, and fails if any
  `C`/`R`/`L`/`D`/`FB` line has an LCSC that is not an imx6 part. Exceptions are explicit, not implicit.

## Carried over unchanged (already imx6-sourced before this branch)

These lines were taken from the imx6 BOM when the board's BOM was first rationalised, and were
re-verified against `data/imx6_parts.csv` on the `rt1062` branch:

| value | footprint | LCSC | imx6 value / refs |
|---|---|---|---|
| 15p | C_0402 | C1548 | `15p` (crystal loads) |
| 100n | C_0402 | C1525 | `100n` ×40 + `100nF` ×4 |
| 1u | C_0402 | C52923 | `1u` ×6 |
| 22u/25V | C_0805 | C45783 | `22u/25V` ×7 + `22uF/25V` ×2 |
| 0R | R_0402 | C17168 | `0R` ×69 |
| 120R | R_0402 | C25079 | `120R` ×5 |
| 1k5 | R_0402 | C25867 | `1k5` / `1.5k` |
| 4k7 | R_0402 | C25900 | `4k7` ×4 + `4.7k` ×6 |
| 10k | R_0402 | C25744 | `10k` ×33 |
| 100k | R_0402 | C25741 | `100k` ×13 |
| LED KT-0603R | LED_0603 | C2286 | `KT-0603R` |
| USB-C TYPE-C-31-M-12 | USB_C_Receptacle_HRO | C165948 | `TYPE-C-31-M-12` ×2 |
| ~~HR911130A RJ45~~ | RJ45_Hanrun_HR911130A | C54408 | **no longer used** — J1 removed, MDI pairs on DNP pads |
| microSD 104031-0811 | microSD_HC_Molex | C585350 | `104031-0811` |
| SM04B-SRSS-TB | JST_SH_SM04B | C160404 | **reused for a different job** — it left as the LPUART1 console header (console now on test pads TP16/TP17) and came back at the owner's request as J4, the Qwiic / STEMMA QT connector (I2C on LPI2C1); extended |
| ~~SM07B-SRSS-TB~~ | JST_SH_SM07B | C160406 | **no longer used** — the 7-pin SWD header is gone; SWD is on J5, the Tag-Connect TC2050-IDC-NL pogo footprint (copper only, no BOM line) |

Dropped from that list on the `rt1062` branch: `10u` C_0603 (C19702, nothing uses it any more),
`2.2uH` SWPA4020S (C83423, the PMIC's buck inductor), and the `25MHz` crystal (C9006, the RTL8201F's
— the KSZ8081 runs on the MAC's 50 MHz `ENET_REF_CLK`). Added from the imx6 set: `220n` (C16772),
`4u7` (C23733) and `2M` (C22976); see below.

## Changed on the `rt1062` branch

| was | now | why |
|---|---|---|
| `510k` R_0402, LCSC **unverified**, built as 5 × 100k in series | **gone** | the 510 k across `24M_XTALI`/`24M_XTALO` was an i.MX 8M Nano requirement. The RT1062 wants a **2.2 M bias from XTALI to GND** instead (HDG Table 4 #2), which is one part |
| `100n` substituted for the HDG's 0.22 µF | **`220n` (C16772)**, 15 placements | HDG Table 2 names 0.22 µF *in 0402* on `VDD_SOC_IN`, `DCDC_IN` and every `*_CAP` rail. Substituting 100n halves the capacitance; the i.MX 8M Nano board did, this one does not |
| `10u` 0603 substituted for the HDG's 4.7 µF | **`4u7` (C23733)**, 12 placements | same table, same footnote: *"For the 4.7-µF capacitors, use the 0402 package"*. On this single-sided board these stand in the decoupling band beside the BGA (docs/stackup.md "Decoupling around the BGA"), where the HDG asks for 0402, and an 0402 is what stands radially (rail pad towards the package) in the 2.5 mm band |

## New lines for the processor core (`rt1062` branch)

### Taken from the imx6 reference design

| value | footprint | LCSC | JLC class | imx6 origin | use here |
|---|---|---|---|---|---|
| 220n | C_0402 | C16772 | **basic** | `220n` | HDG Table 2 0.22 µF on VDD_SOC_IN / DCDC_IN / `*_CAP` |
| 4u7 | C_0402 | C23733 | **basic** | `4u7` | HDG Table 2 4.7 µF, one per rail next to its balls |
| 2M | R_0603 | C22976 | **basic** | `2M` | XTALI bias to GND (HDG Table 4 #2 asks for 2.2 M; −9 %) |

### Not in the imx6 set, and why

| value | footprint | LCSC | JLC class | why not an imx6 part |
|---|---|---|---|---|
| MIMXRT1062CVL5B | *(generated BGA-196)* | C2990557 | extended | the processor of this variant; imx6 has an i.MX6Q in FCBGA-624 |
| KSZ8081RNBCA-TR | QFN-32-1EP 5x5 | C89763 | extended | imx6 uses an RTL8211E gigabit PHY. The KSZ8081 is the PHY `~/src/middleware/firmware-imxrt` already drives on the MIMXRT1050-EVKB, so the board needs no new PHY driver |
| W25Q128JVSIQ | SOIC-8 5.3x5.3 | C97521 | **basic** | the RT1062 has no internal flash and boots from FlexSPI; imx6 boots from SD and carries only a 2 Mbit SST25 for U-Boot |
| 32.768kHz Q13FC1350000400 | Crystal_SMD_3215-2Pin | C32346 | **basic** | imx6 has no 32 kHz crystal (its PMIC generates the RTC clock) |
| 10uH FNR6045S100MT (cjiang) | L_Sunlord_SWPA6045S | C168076 | extended | **the one inductor of both converters** (2 placed): L1 on the on-chip DCDC, which needs 4.7–10 µH, Isat > 1 A, ESR < 0.2 Ω (HDG sec. 3) and gets 10 µH, 3.2 A, 62 mΩ max; L2 on the TPS5430, which takes 10 µH at 3.3 V out but, at 3.2 A Isat, only to a 2.0 A load (`design/buck_comp.py`). It replaces the PNLS6045-100M (C2849537, 4.5 A), the 10 µH SWPA4030S (C38117) and the imx6 set's 15 µH SWPA6045S (C83374); **JLCPCB lists neither Sunlord part any more**. The imx6 set's two other 10 µH parts (C5189958, C136244) use local `rex:` footprints with no KiCad stock equivalent |

Note on the inductor footprint: the FNR6045S100MT is not a Sunlord part but is fitted on the stock
KiCad `Inductor_SMD:L_Sunlord_SWPA6045S` land (pads 1.7 × 5.7 mm at ±2.25 mm). The cjiang catalogue's
recommended land (gap 2.8 mm, pad 1.7 × 5.7 mm) is identical to it, so the stock footprint is the
part's own land. Body 6.0 × 6.0 ± 0.3 × 4.5 mm max. This is the one `L` line on the board and the one
commodity line that is not an imx6-set part; it is declared in `NEW_PARTS` for that reason.

## New lines added for the industrial features

The rows of the two tables below. **Those in the first come straight out of the imx6 set**;
those in the second are declared in `tests/test_parts_from_imx6.py::NEW_PARTS` with the reason, which
is the authoritative list. JLC class follows the `jlc_class` column of `bom/unique_parts.csv` and is
volatile — re-check at order time.

### Taken from the imx6 reference design

| value | footprint | LCSC | JLC class | imx6 origin | use here |
|---|---|---|---|---|---|
| TPS5430DDAR | TI_SO-PowerPAD-8_ThermalVias | C9864 | **basic** | 4 × TPS5430 power stage | 24 V → 3.3 V buck |
| SP3485EN-L/TR | SOIC-8 | C8963 | **basic** | `SP3485EN-L/TR` | RS-422: two per port, one strapped as driver, one as receiver |
| PSM712-LF-T7 | SOT-23 | C32677 | **basic** | USB/data-line protection | RS-422 pair protection |
| 1N5819WS | D_SOD-323 | C191023 | **basic** | `1N5819WS` ×2 | DI and AI clamps |
| 100n/50V | C_0402 | C307331 | **basic** | `100n/50V` ×2 | 24 V HF decoupling at the TPS5430 input (1 placed) |
| 10u/50V | C_1206 | C13585 | **basic** | `10u/50V` ×7 | 24 V bulk (2) and the TPS5430's all-ceramic output filter (8) |
| 10n | C_0402 | C15195 | **basic** | `10n` ×7 | TPS5430 bootstrap and the feed-forward C6 of its compensation |

Note `10u/50V`: imx6 stocks this value twice — C13585 (1206, **basic**) and C440198 (0805, extended).
C13585 is used because it is the basic one.

### Not in the imx6 set, and why

| value | footprint | LCSC | JLC class | why not an imx6 part |
|---|---|---|---|---|
| 86094327313755ELF | *(generated from the DigiKey EDA model, see backplane.md)* | C464622 | extended | imx6 has no backplane header |
| 45048-99M111 RJ45 2x6 | *(generated, see field-io.md)* | C2942265 | extended | imx6 has only magjacks, and nothing anywhere is a 12-port block |
| HL2310A | SOT-23 | C7420347 | **preferred** | 18 placed: the 12 discrete outputs and the 6 low-side sinks of the 4-20 mA outputs. imx6's 2N7002BKW is 310 mA; nothing there is ≥60 V *and* ≥1 A *and* logic-level. HL2310A is the only such part in JLC basic ∪ preferred |
| LM2904DR2G | SOIC-8 | C18229 | **preferred** | no counterpart in the imx6 set (it has no op-amp at all): the 4-20 mA loop driver, 3 packages for the six outputs. It runs on an 8.6 V rail, because its 32 V absolute maximum is too close to the 30 V field rail (docs/field-io.md "4-20 mA outputs") |
| CJ431 | SOT-23 | C3113 | **basic** | no counterpart in the imx6 set: the adjustable shunt reference that makes the LM2904s' 8.6 V supply |
| SS210 | D_SMA | C14996 | **basic** | imx6 tops out at 40 V (SS54), below the 53.3 V TVS clamp. One 100 V line covers the 24 V input block, the buck catch diode and the solenoid flyback; the cost is Vf 0.85 V vs 0.55 V, ≈0.3 W more in the catch diode |
| SMBJ33CA | D_SMB | C19077587 | **preferred** | JLC's basic library has exactly 3 TVS parts, none above 12 V standoff; imx6's PSM712 is a 12 V data-line array. hongjiacheng's SMBJ33CA is preferred, Littelfuse's (C83325) extended |
| SRV05-4 | SOT-23-6 | C7420376 | **preferred** | replaces imx6's USBLC6-2SC6 (C2827654), which is extended |
| 24MHz | Crystal_SMD_3225-4Pin | C70590 | extended | imx6's C179634 is a 6035-2P ABM7 on a local `rex:CRYSTAL` footprint and never fitted the 3225 footprint here |
| 1n | C_0402 | C1523 | **basic** | C4 of the TPS5430 ceramic-output compensation |
| 74HC14D,653 | SOIC-14 | C5605 | **basic** | imx6 has no logic at all; this is the digital-input Schmitt front end, six channels per package |
| SN65HVD230DR | SOIC-8 | C12084 | **preferred** | 3.3 V CAN transceiver; imx6 has no CAN PHY. On this part it is the *whole* CAN circuit: FlexCAN1/FlexCAN2 drive it directly, so the i.MX 8M Nano build's MCP2518FD (C626758) and 40 MHz crystal (C368753) are both gone |
| 4k7 1206 | R_1206_3216Metric | C17936 | **basic** | every imx6 resistor is 0402 (62.5 mW); an IEC 61131-2 Type 1 digital input burns ~150 mW at 30 V in its series resistor however it is divided up |
| LED NCD0805R1 red | LED_0805 | C84256 | **basic** | imx6 has only 0603 red/white |
| LED KT-0805Y yellow | LED_0805 | C2296 | **basic** | there is **no** basic yellow or green in 0603 anywhere at JLC |
| LED KT-0805G green | LED_0805 | C2297 | **basic** | same |
| LED KT-0805W white | LED_0805 | C34499 | **basic** | same; **LCSC number assumed** from the requested `c3499` |

Removed from these tables: the 15 µH SWPA6045S buck inductor (C83374, imx6's `15uH`; replaced by
the shared FNR6045S100MT in the processor-core table above), and the MCP4728T-E/UN DAC (C478093)
and TLV9302IDR op-amp (C882648), both extended, which went with the six 4-20 mA outputs and are
**not fitted** now that the outputs are back: the DAC is a FlexPWM pad and two RC stages, the op-amp
the LM2904DR2G above. None of the three is in `bom/unique_parts.csv`.

### Lines the new features deliberately did *not* add

Realised from values already on the BOM instead, to keep the line count down:

| needed | realised as | error |
|---|---|---|
| KSZ8081 REXT 6.49 kΩ 1 % | 4k7 + 1k5 + 2 × 120R = 6.44 k | −0.8 % |
| PHY MDIO / INTRP pull-up 1.0 kΩ | 1k5 | +50 %, MDC ≤ 2.5 MHz so the RC has margin |
| XTALI bias 2.2 MΩ | 2 M (C22976) | −9 %, start-up time only |
| buck feedback for 3.3 V | R1 = 1k5 ∥ (10k + 10k) = 1395 Ω over R2 = (1k5 ∥ 1k5) + (120R ∥ 120R) = 810 Ω → 3.324 V | +0.7 % |
| buck compensation R3 60 Ω, C7 880 nF | 120R ∥ 120R; 4 × 220n | Fz1 = 3.01 kHz = 0.65 × F_LC against a 0.7 target |
| ~~magjack LED series resistor~~ | 120R | **not fitted** — the LEDs lived in the jack; TP7/TP8 bring LED0/LED1 out instead |
| DI divider 68 k / 10 k (MS1) | 100k over (10k + 4k7) | 24 V → 3.08 V |
| 4-20 mA shunt 100 Ω / 150 Ω | single 120R into the on-chip ADC | 20 mA → 2.40 V |
| DO gate resistor 180 Ω (MS1) | 120R | faster slew, same function |
| 1 kΩ ADC series resistor | 120R | inside the on-chip ADC's RAS ≤ 1 kΩ limit (docs/hdg-verification.md) |
| two I²C level translators | **not needed**: one 3.3 V I/O domain; both buses are hardware peripherals: the backplane SMBus on LPI2C4 and the Qwiic connector J4 on LPI2C1 (docs/field-io.md "I²C — two hardware LPI2C buses"). There is no field I²C bus; the DACs it once served are not fitted | — |

## Open items

* **No line carries LCSC `unverified` any more.** The i.MX 8M Nano variant had four
  (`MIMX8MN1DVTJZAA`, `PCA9450BHNY`, the LPDDR4 x32, `RTL8201F-VB-CG`); all four parts are gone and
  their replacements were looked up (docs/bom-rationalization.md "LCSC verification").
* The RT1062's own footprint is **generated** from `data/rt1062_balls.csv`, not taken from a library,
  and its 0.31 mm NSMD land is sized from a conventional 0.30 mm ball rather than a datasheet number
  (docs/pin-data.md gap 1).
* The imx6 design uses local footprints (`rex:CRYSTAL`, `rex:HR911130A`, `rex:inductor`) for several of
  these LCSC parts; this repo uses the nearest KiCad stock footprint instead. Footprint equivalence is
  **unverified** for `Crystal_SMD_3225-4Pin` (24 MHz). The `RJ45_Hanrun_HR911130A` case is closed by
  deletion — the magjack is off the card, `gen.board.STUB_SIZE` is empty and `just pcb` no longer
  prints `WARNING placeholder footprints`.
* Two lines above are struck through: C54408 (magjack) and C160406 (7-pin JST). Neither is in
  `bom/unique_parts.csv` any more (C160404, the 4-pin JST-SH, is: as the Qwiic connector J4); the
  rows are kept here because this file is the imx6-reuse audit trail, and "we reused it, then
  stopped" is part of that record.
