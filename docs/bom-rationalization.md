# BOM rationalization

**Reference i.MX6 BOM: ~115 unique lines. This board: 43** (see ../bom/unique_parts.csv). By ref
class: U 8, D 9 (5 LEDs + 4 diodes), C 10, R 8, J 4, L 1, Y 2, Q 1. By JLC class: 31 basic,
4 preferred, 6 extended SMT (MIMXRT1062CVL5B C2990557, KSZ8081RNBCA C89763, 24 MHz crystal C70590,
USB-C C165948, microSD C585350, PNLS6045-100M inductor C2849537) and 2 extended through-hole,
hand-fitted (DIN header C464622, RJ45 block C2942265).

It was 47 until four lines came off: the console header SM04B-SRSS-TB (C160404), the MCP4728 DAC
(C478093), the TLV9302 op-amp (C882648), and one of the two inductors (10 µH SWPA4030S C38117 and
15 µH SWPA6045S C83374 became the single 10 µH PNLS6045-100M C2849537). That took the extended SMT
lines from 10 to 6. **It cost the six 4-20 mA outputs** — no DAC and no op-amp tolerant of the
24 V rail exists in JLC's basic or preferred library — and the plug-in console connector.

The i.MX 8M Nano variant of the same board was 46 lines. At the fork this board was **+1 line and
−53 placed parts** (265 → 212 footprints); it places 433 footprints today (412 with an LCSC number,
17 DNP pads, 4 mounting holes). `bom/budget.txt` itemises the moves line by line and says why.

## Rules and justification

- **Caps: one package family where it matters, 10 lines.** `15p`, `100n`, `220n`, `1u`, `4u7`
  (all 0402), `22u/25V` 0805, plus the 24 V-rail parts (`100n/50V` 0402, `10u/50V` 1206, `10n`
  0402), which now also make the TPS5430's all-ceramic output filter and compensation, plus `1n`
  (docs/economy-bom.md; the `220u/10V` polymer is gone). The i.MX 8M Nano
  variant substituted `100n` for the HDG's 0.22 µF and `10u` 0603 for its 4.7 µF; this board does
  **not** — HDG Table 2's footnotes specify both values *in 0402*. That is worth two BOM lines.
  (The original argument added that on a double-sided load the 4.7 µF sits directly opposite the
  BGA's power balls; the load is single-sided now, U1 is on F.Cu and its decoupling stands in a
  ring beside the package, so only the footnote remains as the reason.)
  `10u` 0603 is gone: nothing uses it any more.
- **Resistors: all 0402 except two, 8 lines.** `0R`, `120R`, `1k5`, `4k7`, `10k`, `100k`, `2M`
  0603 for the XTALI bias HDG Table 4 #2 requires, and `4k7` 1206 for the digital-input series
  resistor. Odd values are built from those:
  KSZ8081 REXT 6.49 k = 4k7 + 1k5 + 2 × 120R (−0.8 %); buck feedback for 3.324 V = R1 1k5 ∥
  (10k + 10k) = 1395 Ω over R2 (1k5 ∥ 1k5) + (120R ∥ 120R) = 810 Ω (+0.7 %), with R3 = 120R ∥ 120R
  = 60 Ω in the compensation branch. 1 % is not enforced on
  built values; the REXT and feedback strings want 1 % reels.
- **Power: one switching stage.** TPS5430 straight from the backplane 24 V to 3.3 V. The RT1062's
  core rail comes from its own on-chip DCDC with one 10 µH inductor — **the same part as the
  TPS5430's**, DMBJ PNLS6045-100M (C2849537, 10 µH, Isat 4.5 A, DCR 57 mΩ ±30 %), so both
  converters share one inductor line. That replaces the i.MX 8M
  Nano's PCA9450 PMIC (6 bucks, 5 LDOs), its 5 × 2.2 µH inductors, its 5 × 22 µF buck-output caps
  and the whole 0.8 V/1.1 V/1.8 V rail set. The 5 V intermediate rail is gone with it.
- **Memory: none.** 1 MB of on-chip RAM replaces the LPDDR4 x32 and its 1.1 V/1.8 V rails, ZQ/ODT
  resistors and ~15 decoupling caps. No SEMC SDRAM (docs/requirements.md sec. 4).
- **Removed parts vs the i.MX 8M Nano variant:** PCA9450BHNY, the LPDDR4 x32, RTL8201F-VB-CG, the
  25 MHz PHY crystal (the KSZ8081 runs on the MAC's 50 MHz `ENET_REF_CLK`), 2.2 µH SWPA4020S and
  `10u` 0603.
- **Added:** MIMXRT1062CVL5B, KSZ8081RNBCA, W25Q128JVSIQ (the part has no internal flash), a
  32.768 kHz crystal, `220n`, `4u7`, `2M` and a 10 µH inductor (first the SWPA4030S C38117, which
  JLCPCB no longer lists; now the PNLS6045-100M shared with the buck).
- **Connectors, now 4:** USB-C, microSD, DIN 41612 C/2 (backplane, now the …755ELF the owner's
  card carries — C464622) and the one 12-port field block. The RJ45 magjack (C54408), the JST-SH
  7-pin SWD header (C160406) and the JST-SH 4-pin LPUART1 console header (C160404) were **removed
  and replaced by unpopulated DNP test pads**, which are copper rather than BOM lines: TP1…TP8 for
  the PHY's MDI pairs, centre taps and LED outputs, TP9…TP15 for SWD/reset/ONOFF/WAKEUP/VREF/GND,
  TP16/TP17 for the console TXD/RXD — 17 pads in all. See `bom/budget.txt` for the itemised
  history (26 → 52 → 49 → 47, then 43).
- **Field analog outputs: none.** The MCP4728 DAC and the TLV9302 op-amp were both extended lines
  with no basic or preferred substitute, and the six 4-20 mA outputs they made were removed with
  them, along with the field I²C bus and six HL2310A sink FETs (18 → 12 placed, all discrete
  outputs). The sixteen 4-20 mA inputs use the on-chip ADC and are unchanged.

## LCSC verification

**Every line on this BOM carries a real, looked-up LCSC number.** The i.MX 8M Nano variant had four
core ICs on `unverified` (SoC, PMIC, LPDDR4, PHY); this branch has none, and
`tests/test_parts_from_imx6.py::test_no_unverified_commodity_lcsc` plus
`tests/test_schematic.py::test_every_part_has_a_footprint_and_an_lcsc` keep it that way.

Looked up for this branch (as of 2026-12-05 unless the row says otherwise, all volatile):

| part | LCSC | class / stock | source |
|---|---|---|---|
| MIMXRT1062CVL5B | **C2990557** | 817 in stock, USD 10.74 @1 | cached LCSC product record |
| KSZ8081RNBCA-TR | **C89763** | 633 in stock, USD 0.73 | LCSC product page |
| W25Q128JVSIQ | **C97521** | JLC **basic**, SOIC-8-208mil | JLCPCB part page |
| Q13FC1350000400 32.768 kHz | **C32346** | JLC basic, SMD3215-2P | LCSC / JLCPCB part page |
| DMBJ PNLS6045-100M 10 µH | **C2849537** | JLC **extended**, 9 905 in stock on 2026-12-12; 10 µH ±20 %, Isat 4.5 A, DCR 57 mΩ ±30 %, 6.0 × 6.0 × 4.5 mm. Replaces C38117 and C83374, both "NOT LISTED" by `tools/jlc_class.py` on 2026-12-12 | JLCPCB part page / part datasheet |

Remaining plausibility concerns, carried over: `C52923`'s voltage rating must be ≥ 10 V
(the `1u` on `USB_VBUS` sees 5 V and HDG Table 2 asks for a 10 V part); the 24 MHz crystal is now `C70590`, CL 12 pF against the 15p loads; `C34499` is an **assumption** for the requested
`c3499` (docs/field-io.md open item 15).
