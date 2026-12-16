# CPL rotation: our footprints against JLC's

Reproduce with

    nix develop -c python3 tools/jlc_footprint_rot.py --all      # network: LCSC product page + EasyEDA SVG
    nix develop -c python3 -m pytest -q tests/test_cpl_rotation.py

## Semantics

`tools/fab.py` writes the CPL rotation as `(KiCad rotation + offset) mod 360`, where `offset` is the
first matching row of `tools/jlc_rotations.csv`. JLC applies that rotation to **its** footprint of
the LCSC part, which is not always ours turned the same way, so the offset is the turn that brings
our pads onto JLC's, negated. `tools/jlc_footprint_rot.py` measures it: the LCSC product page links
the part's rendered EasyEDA footprint (`edaSvgInfo.pcbSvg`), whose pad groups carry pad number and
centre; ours come from `kicad/imx8nano.kicad_pcb`; pad centroids are aligned and the best of
0/90/180/270 (by pad *number*) wins. The method reproduces what the databases say where they agree:
SOIC-8 / SOIC-14 / SOIC-8 5.3 mm all measure 270 (= FT and JKT), SOT-23 measures 180 (= FT), and the
microSD, measured on pads 1-8, gives the 180 the CSV already carries. That check also fixes the sign
(a 90 and a 270 differ only by it).

What it cannot say: polarity of a two-pad part (numbers can be swapped on a nonpolar footprint, e.g.
the 3215 crystal and the 0603/0805 LEDs measure 180 by number and 0 by polarity, as the CSV records),
the BGA (ball names are transposed between libraries; only the A1 corner counts), and the 3D body of
a connector. Those stay with JLC's pre-order 3D preview. **`tools/jlc_preview.csv` is that list; the
fab manifest prints the assembled ones.** `tests/test_cpl_rotation.py` fails if an assembled package
has neither a rule nor a preview entry, or a preview entry matches nothing.

## The new parts

| part | LCSC | footprint | rule | measured | status |
|---|---|---|---|---|---|
| inductor C168076 (L1, L2) | C168076 | `L_Sunlord_SWPA6045S` | 0 | 0 (resid 0.10 mm) | nonpolar, rule and measurement agree; the CSV said "unverified", now measured |
| LM2904 (3 packages) | C18229 | `SOIC-8_3.9x4.9mm_P1.27mm` | 270 (FT = JKT) | 270 (0.13 mm) | agrees three ways; no preview entry |
| CJ431 (1) | C3113 | `SOT-23` | 180 (FT; JKT says -90) | 180 (0.40 mm) | FT and the measurement agree, JKT disagrees: **preview** |
| Qwiic J4 | C160404 | `JST_SH_SM04B-SRSS-TB_1x04-1MP_...Horizontal` | none -> **0 added** | 0 (0.00 mm) | pads agree; side-entry body direction is not pads: **preview** |
| J5 TC2050 pogo | none | `TC2050-IDC-NL_2x05_P1.27mm` | n/a | n/a | not assembled: copper only, `in_bom` false, never in the CPL |

(0.40 mm residual on the SOT-23 is pad-size/position difference; the next-best turn is 2.07 mm.)
The 3225 4-pin crystal (C70590) also had no rule; it measures 0 (0.00 mm) and now has one.

## Every assembled package

| footprint | parts | rule | measured (LCSC) | status |
|---|---|---|---|---|
| `BGA-196_10x10mm_P0.65mm` | 1 | 0 | not measurable by number | **preview**: A1 corner only |
| `C_0402_1005Metric`, `C_0805_2012Metric`, `C_1206_3216Metric`, `R_0402_1005Metric`, `R_0603_1608Metric`, `R_1206_3216Metric` | 371 | 0 | 0 | symmetric two-terminal |
| `Crystal_SMD_3215-2Pin_3.2x1.5mm` | 1 | 0 | 180 by number | nonpolar |
| `Crystal_SMD_3225-4Pin_3.2x2.5mm` | 1 | 0 (new) | 0 | measured |
| `D_SMA`, `D_SMB`, `D_SOD-323` | 65 | 0 | 0 | agree |
| `JST_SH_SM04B-SRSS-TB_1x04-1MP_P1.00mm_Horizontal` | 1 | 0 (new) | 0 | **preview** |
| `LED_0603_1608Metric`, `LED_0805_2012Metric` | 5 | 0 | 180 by number, 0 on C84256 | polarity rule, as the CSV records |
| `L_Sunlord_SWPA6045S` | 2 | 0 | 0 | agree |
| `QFN-32-1EP_5x5mm_P0.5mm_EP3.1x3.1mm` | 1 | 90 (FT) | **270** (0.04 mm; next 4.24) | **preview: disagrees** (KSZ8081RNB); JKT has no QFN-32 row |
| `SOIC-8_3.9x4.9mm_P1.27mm`, `SOIC-8_5.3x5.3mm_P1.27mm`, `SOIC-14_3.9x8.7mm_P1.27mm` | 13 | 270 | 270 | agree |
| `SOT-23` | 25 | 180 (FT; JKT -90) | 180 | **preview** (databases disagree) |
| `SOT-23-6` | 2 | 180 (FT, via `^SOT-23`) | **270** (0.06 mm; next 2.16) | **preview: disagrees** (SRV05-4; JKT -90 agrees with the measurement) |
| `TI_SO-PowerPAD-8_ThermalVias` | 1 | 270 (assumed) | **0** (0.02 mm; next 4.68) | **preview: disagrees** (TPS5430) |
| `USB_C_Receptacle_HRO_TYPE-C-31-M-12` | 1 | 180 (JKT only) | **0** (0.00 mm) | **preview: disagrees** (J2) |
| `microSD_HC_Molex_104031-0811` | 1 | 180 | 180 on pads 1-8 | agree |

The five **disagrees** rows are the finding: if JLC's footprint is what EasyEDA draws, the CPL
rotates the KSZ8081 by 180 degrees, the SRV05-4 by 90, the TPS5430 by 270 and the USB-C by 180.
JLC's engineers confirm placement against the preview and the DFM check usually catches a swapped
pin 1, but this has not been looked at in the preview. The rules were **not** changed here: a
database value (FT/JKT) and a measurement of a vendor footprint picture are both indirect, and only
JLC's preview shows what they will place. Whoever opens the preview should settle each of the five
and write the winner into `tools/jlc_rotations.csv` (with `source` = "preview <date>"), then drop it
from `tools/jlc_preview.csv`.

## Not verified

No JLC preview or order has been looked at. EasyEDA SVG units (10 mil) were checked on the SOT-23
pitch and by the 0.00-0.20 mm residuals, but the SVG is the library picture of the footprint, not a
statement of how JLC's placer orients it; the SOIC / SOT-23-3 / microSD agreement with the databases is
the only evidence that the two coincide.
