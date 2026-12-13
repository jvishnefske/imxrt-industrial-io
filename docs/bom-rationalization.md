# BOM rationalization

**Reference i.MX6 BOM: ~115 unique lines. This board: 47** (see ../bom/unique_parts.csv), of which
26 are the processor core and 21 are the industrial I/O features. By ref class: U 9, D 9 (5 LEDs +
4 diodes), C 10, R 7, J 7, L 2, Y 2, Q 1.

The i.MX 8M Nano variant of the same board was 46 lines. This fork is **+1 line and −53 placed
parts** (265 → 212 footprints); `bom/budget.txt` itemises the move line by line and says why.

## Rules and justification

- **Caps: one package family where it matters, 8 values.** `15p`, `100n`, `220n`, `1u`, `4u7`
  (all 0402), `22u/25V` 0805, plus the 24 V-rail parts (`100n/50V` 0402, `10u/50V` 1206, `10n`
  0402), which now also make the TPS5430's all-ceramic output filter and compensation, plus `1n`
  (docs/economy-bom.md; the `220u/10V` polymer is gone). The i.MX 8M Nano
  variant substituted `100n` for the HDG's 0.22 µF and `10u` 0603 for its 4.7 µF; this board does
  **not** — HDG Table 2's footnotes specify both values *in 0402*, and the 4.7 µF has to sit in
  0402 beside the package in the BGA's decoupling band (docs/stackup.md "Decoupling around the
  BGA"). That is worth two BOM lines.
  `10u` 0603 is gone: nothing uses it any more.
- **Resistors: all 0402 except one, 7 values.** `0R`, `120R`, `1k5`, `4k7`, `10k`, `100k`, and `2M`
  0603 for the XTALI bias HDG Table 4 #2 requires. Odd values are built from those:
  KSZ8081 REXT 6.49 k = 4k7 + 1k5 + 2 × 120R (−0.8 %); buck feedback for 3.3226 V = 2 × 10k over
  (120R + 1k5 + 10k) (+0.68 %); 4-20 mA sense 60 Ω = 2 × 120R in parallel. 1 % is not enforced on
  built values; the REXT and feedback strings want 1 % reels.
- **Power: one switching stage.** TPS5430 straight from the backplane 24 V to 3.3 V. The RT1062's
  core rail comes from its own on-chip DCDC with one 10 µH inductor. That replaces the i.MX 8M
  Nano's PCA9450 PMIC (6 bucks, 5 LDOs), its 5 × 2.2 µH inductors, its 5 × 22 µF buck-output caps
  and the whole 0.8 V/1.1 V/1.8 V rail set. The 5 V intermediate rail is gone with it.
- **Memory: none.** 1 MB of on-chip RAM replaces the LPDDR4 x32 and its 1.1 V/1.8 V rails, ZQ/ODT
  resistors and ~15 decoupling caps. No SEMC SDRAM (docs/requirements.md sec. 4).
- **Removed parts vs the i.MX 8M Nano variant:** PCA9450BHNY, the LPDDR4 x32, RTL8201F-VB-CG, the
  25 MHz PHY crystal (the KSZ8081 runs on the MAC's 50 MHz `ENET_REF_CLK`), 2.2 µH SWPA4020S and
  `10u` 0603.
- **Added:** MIMXRT1062CVL5B, KSZ8081RNBCA, W25Q128JVSIQ (the part has no internal flash), a
  32.768 kHz crystal, `220n`, `4u7`, `2M` and the 10 µH SWPA4030S.
- **Connectors, now 5:** USB-C, microSD, JST-SH 4-pin (LPUART1 console), DIN 41612 C/2 (backplane,
  now the …755ELF the owner's card carries — C464622) and the one 12-port field block. The RJ45
  magjack (C54408) and the JST-SH 7-pin SWD header (C160406) were **removed and replaced by
  unpopulated DNP test pads**, which are copper rather than BOM lines: TP1…TP8 for the PHY's MDI
  pairs, centre taps and LED outputs, TP9…TP15 for SWD/reset/ONOFF/WAKEUP/VREF/GND. See
  `bom/budget.txt` for the itemised 26 → 52 → 49 → 47 history.

## LCSC verification

**Every line on this BOM carries a real, looked-up LCSC number.** The i.MX 8M Nano variant had four
core ICs on `unverified` (SoC, PMIC, LPDDR4, PHY); this branch has none, and
`tests/test_parts_from_imx6.py::test_no_unverified_commodity_lcsc` plus
`tests/test_schematic.py::test_every_part_has_a_footprint_and_an_lcsc` keep it that way.

Looked up for this branch (all as of 2026-12-05, all volatile):

| part | LCSC | class / stock | source |
|---|---|---|---|
| MIMXRT1062CVL5B | **C2990557** | 817 in stock, USD 10.74 @1 | cached LCSC product record |
| KSZ8081RNBCA-TR | **C89763** | 633 in stock, USD 0.73 | LCSC product page |
| W25Q128JVSIQ | **C97521** | JLC **basic**, SOIC-8-208mil | JLCPCB part page |
| Q13FC1350000400 32.768 kHz | **C32346** | JLC basic, SMD3215-2P | LCSC / JLCPCB part page |
| SWPA4030S100MT 10 µH | **C38117** | 10 µH, 1.5 A, Isat 2.4 A, 130 mΩ | JLCPCB part page |

Remaining plausibility concerns, carried over: `C52923`'s voltage rating must be ≥ 10 V
(the `1u` on `USB_VBUS` sees 5 V and HDG Table 2 asks for a 10 V part); the 24 MHz crystal is now `C70590`, CL 12 pF against the 15p loads; `C34499` is an **assumption** for the requested
`c3499` (docs/field-io.md open item 15).
