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

These lines were taken from the imx6 BOM when the imx8nano BOM was first rationalised, and were
re-verified against `data/imx6_parts.csv` on this branch:

| value | footprint | LCSC | imx6 value / refs |
|---|---|---|---|
| 15p | C_0402 | C1548 | `15p` (crystal loads) |
| 100n | C_0402 | C1525 | `100n` ×40 + `100nF` ×4 |
| 1u | C_0402 | C52923 | `1u` ×6 |
| 10u | C_0603 | C19702 | `10u` ×10 + `10uF` |
| 22u/25V | C_0805 | C45783 | `22u/25V` ×7 + `22uF/25V` ×2 |
| 0R | R_0402 | C17168 | `0R` ×69 |
| 120R | R_0402 | C25079 | `120R` ×5 |
| 1k5 | R_0402 | C25867 | `1k5` / `1.5k` |
| 4k7 | R_0402 | C25900 | `4k7` ×4 + `4.7k` ×6 |
| 10k | R_0402 | C25744 | `10k` ×33 |
| 100k | R_0402 | C25741 | `100k` ×13 |
| 2.2uH SWPA4020S | L_Sunlord_SWPA4020S | C83423 | `2.2uH` |
| LED KT-0603R | LED_0603 | C2286 | `KT-0603R` |
| USBLC6-2SC6 | SOT-23-6 | C2827654 | `USBLC6-2SC6` ×2 |
| 24MHz | Crystal_SMD_3225-4Pin | C179634 | `24MHz` (imx6 uses a local `rex:CRYSTAL` footprint) |
| 25MHz | Crystal_SMD_3225-4Pin | C9006 | `25MHz 12pF` |
| USB-C TYPE-C-31-M-12 | USB_C_Receptacle_HRO | C165948 | `TYPE-C-31-M-12` ×2 |
| HR911130A RJ45 | RJ45_Hanrun_HR911130A | C54408 | `HR911130A` ×2 (imx6 uses `rex:HR911130A`) |
| microSD 104031-0811 | microSD_HC_Molex | C585350 | `104031-0811` |
| SM04B-SRSS-TB | JST_SH_SM04B | C160404 | `Qwiic SM04B-SRSS-TB` |
| SM07B-SRSS-TB | JST_SH_SM07B | C160406 | `SM07B-SRSS-TB` |

## Changed on this branch

| was | now | why |
|---|---|---|
| `510k` R_0402, LCSC **unverified** | **5 × 100k (C25741) in series = 500k** | The imx6 set has no 510k and no combination of its values hits it in one part. The HDG Table 10 #1 resistor across `24M_XTALI`/`24M_XTALO` biases the crystal inverter; −2 % is irrelevant. Removes the last unverified passive and drops one BOM line (26 → 25 before the new features). |

## New lines added for the industrial features

Sourced from the imx6 set wherever it has the part; otherwise from the MS1 backplane reference or newly
chosen, with the reason recorded. See `docs/backplane.md` and `docs/field-io.md` for the circuits.

(Filled in as each feature lands; `tests/test_parts_from_imx6.py::NEW_PARTS` is the authoritative list.)

## Open items

* `MIMX8MN1DVTJZAA`, `PCA9450BHNY`, `LPDDR4 x32`, `RTL8201F-VB-CG` still carry LCSC `unverified`
  (design.md task 5). They have no imx6 counterpart — the i.MX6 design uses DDR3, an RTL8363NB switch
  and a discrete power stage — so they are declared exceptions rather than mapped.
* The imx6 design uses local footprints (`rex:CRYSTAL`, `rex:HR911130A`, `rex:inductor`) for several of
  these LCSC parts; this repo uses the nearest KiCad stock footprint instead. Footprint equivalence is
  **unverified** for `Crystal_SMD_3225-4Pin` (24 MHz) and `RJ45_Hanrun_HR911130A` (not in stock at all —
  `gen.board` emits a placeholder; see the `WARNING placeholder footprints` line from `just pcb`).
