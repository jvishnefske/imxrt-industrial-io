# JLC EasyEDA footprint alignment (CPL position + rotation)

JLCPCB places a part by **its own EasyEDA footprint**: Mid X / Mid Y are where *JLC's footprint
origin* goes and Rotation is relative to *JLC's footprint zero*. Our KiCad footprints are not
guaranteed to share either, so `tools/fab.py` corrects both per footprint, from a measurement:

1. `tools/jlc_measure.py` takes every unique (footprint, LCSC) pair of the JLC BOM (`fab.jlc_bom`,
   J6/J7 included), loads JLC's EasyEDA footprint (`easyeda2kicad --footprint --symbol`, committed
   snapshot in `data/easyeda/`) and our footprint from the generated `kicad/imx8nano.kicad_pcb`.
2. Pads are matched by number; polarised diodes/LEDs by pin **name** (K meets K, EasyEDA's own
   symbol says which pad is which); microSD and USB-C by an explicit pad map (numbering differs).
3. For rotations 0/90/180/270 (and a mirrored fit, reported only) it solves `p_ours = R(off) p_jlc + d`.
   `off` -> `offset_deg`, `d = (dx, dy)` = JLC's origin in OUR footprint frame -> `dx_mm, dy_mm`.
   The rms residual is stored in `tools/jlc_measurements.csv`.
4. `fab.py` writes `Rotation = (KiCad rot [180 - rot on the bottom] + off) % 360` and moves
   Mid X / Mid Y by `R(rot)(dx, dy)` (bottom: `R(rot)(dx, -dy)`, a bottom footprint is stored
   mirrored in y); `tests/test_jlc_alignment.py` checks end to end that JLC's pads rendered from the
   CPL row land exactly on ours, top and bottom, over 48 side/rotation/offset combinations.

Method sanity check: SOIC-8, MSOP-10, SOIC-14 come out 270, as both community databases (FT, JKT)
say; the entries where they disagreed (SOT-23, QFN) or had none (USB-C, PowerPAD, BGA, 3225 crystal)
are now measured instead.

```
python3 tools/jlc_measure.py --check            # offline, committed snapshot; fails on drift
python3 tools/jlc_measure.py --fetch --check    # refetch from EasyEDA (network); fails if JLC changed a footprint
python3 tools/jlc_measure.py --fetch --write --vendor   # accept new data
```
`--fetch --check` was run on 2026-12-23 against live EasyEDA: 47/47 pairs, no drift.

## Per-footprint result (measured 2026-12-23)

Offsets under 0.1 mm are land-pattern differences (JLC pads sit further out or are longer), not an
origin shift; they are stored as 0 (raw numbers in `tools/jlc_measurements.csv`). Residuals up to
0.44 mm are the same effect (SMB, SWPA6045S: JLC's pads are that much further apart); none is a
BOM defect. The residual limit in the tool is 0.5 mm.

| Footprint | LCSC | Refs | Rot | dx mm | dy mm | max rms mm | Pads | Source (tools/jlc_rotations.csv) |
|---|---|---|---|---|---|---|---|---|
| BGA-196_10x10mm_P0.65mm | C2990557 | 1 | 270 | 0 | 0 | 0.007 | 196 | measured vs EasyEDA C2990557 rms 0.007 over 196 balls by ball name (names also agree with the NXP table); was 0 ("same A1 corner": wrong - JLC's A1 sits in another corner of the frame). U1 is on the BOTTOM - verify in 3D preview |
| C_0402_1005Metric | C15195, C1523, C1525, C1548, C16772, C23733, C307331, C52923 | 111 | 0 | 0 | 0 | 0.060 | 2 | measured vs EasyEDA C1525 C15195 C1523 C1548 C16772 C23733 C307331 C52923 rms 0.060 2 pads symmetric; was 0 |
| C_0805_2012Metric | C45783 | 2 | 0 | 0 | 0 | 0.050 | 2 | measured vs EasyEDA C45783 rms 0.050 2 pads symmetric; was 0 |
| C_1206_3216Metric | C13585 | 8 | 0 | 0 | 0 | 0.115 | 2 | measured vs EasyEDA C13585 rms 0.115 2 pads symmetric; was 0 |
| Crystal_SMD_3215-2Pin_3.2x1.5mm | C32346 | 1 | 0 | 0 | 0 | 0.000 | 2 | measured vs EasyEDA C32346 rms 0.000 2 pads nonpolar; was 0 |
| Crystal_SMD_3225-4Pin_3.2x2.5mm | C70590 | 1 | 0 | 0 | 0 | 0.000 | 4 | measured vs EasyEDA C70590 rms 0.000 4 pads (pad 1 bottom-left on both); had no rule - verify in 3D preview |
| DIN41612_C2_8609_Horizontal | C464622 | 1 | 180 | 19.05 | 2.54 | 0.000 | 32 | measured vs EasyEDA C464622 rms 0.000 over its 32 pads (a/c rows; ours also has a 16-hole b row JLC's part lacks). J6 is hand-assembled and NOT in the CPL: recorded only |
| D_SMA | C14996 | 14 | 0 | 0 | 0 | 0.200 | 2 | measured vs EasyEDA C14996 rms 0.200 K=pad1 on both; was 0 - verify in 3D preview |
| D_SMB | C19077587 | 1 | 0 | 0 | 0 | 0.440 | 2 | measured vs EasyEDA C19077587 rms 0.440 (JLC pads 0.44 mm further out) bidirectional TVS nonpolar; was 0 |
| D_SOD-323 | C191023 | 50 | 0 | 0 | 0 | 0.120 | 2 | measured vs EasyEDA C191023 rms 0.120 K=pad1 on both; was 0 - verify in 3D preview |
| JST_SH_SM04B-SRSS-TB_1x04-1MP_P1.00mm_Horizontal | C160404 | 1 | 0 | 0 | 0 | 0.000 | 4 | measured vs EasyEDA C160404 rms 0.000 4 pads; dy -0.06 stored as 0; was 0 |
| LED_0603_1608Metric | C2286 | 1 | 0 | 0 | 0 | 0.037 | 2 | measured vs EasyEDA C2286 rms 0.037: JLC pad1=A but ours pad1=K so K meets K at 0 by pin name; was 0 - verify in 3D preview |
| LED_0805_2012Metric | C2296, C2297, C34499, C84256 | 4 | 0 | 0 | 0 | 0.163 | 2 | measured vs EasyEDA C2296 C2297 C34499 C84256 rms 0.113-0.163 by pin name (+/- or A/K naming: all give 0); was 0 - verify in 3D preview |
| L_Sunlord_SWPA4030S | C38117 | 1 | 0 | 0 | 0 | 0.100 | 2 | measured vs EasyEDA C38117 rms 0.100 2 pads nonpolar; was 0 |
| L_Sunlord_SWPA6045S | C83374 | 1 | 0 | 0 | 0 | 0.350 | 2 | measured vs EasyEDA C83374 rms 0.350 (JLC pads 0.35 mm further out) 2 pads nonpolar; was 0 |
| MSOP-10_3x3mm_P0.5mm | C478093 | 2 | 270 | 0 | 0 | 0.070 | 10 | measured vs EasyEDA C478093 rms 0.070 10 pads; was 270 (FT) |
| QFN-32-1EP_5x5mm_P0.5mm_EP3.1x3.1mm | C89763 | 1 | 270 | 0 | 0 | 0.037 | 33 | measured vs EasyEDA C89763 rms 0.037 33 pads; was 90 (FT; JKT said 270 - CONFLICT resolved: 270) - verify in 3D preview |
| RJ45_Glgnet_45048-99M111_2x6_Shielded_THT | C2942265 | J7 (manual) | - | - | - | - | - | not fitted: EasyEDA numbers its 124 pads sequentially (1-48 front rows) where ours are grouped per port, so numbers cannot pair them |
| R_0402_1005Metric | C17168, C25079, C25741, C25744, C25867, C25900 | 195 | 0 | 0 | 0 | 0.080 | 2 | measured vs EasyEDA C17168 C25079 C25741 C25744 C25867 C25900 rms 0.080 2 pads symmetric; was 0 |
| R_0603_1608Metric | C22976 | 1 | 0 | 0 | 0 | 0.075 | 2 | measured vs EasyEDA C22976 rms 0.075 2 pads symmetric; was 0 |
| R_1206_3216Metric | C17936 | 18 | 0 | 0 | 0 | 0.018 | 2 | measured vs EasyEDA C17936 rms 0.018 2 pads symmetric; was 0 |
| SOIC-14_3.9x8.7mm_P1.27mm | C5605 | 3 | 270 | 0 | 0 | 0.145 | 14 | measured vs EasyEDA C5605 rms 0.145 14 pads; was 270 (FT and JKT) |
| SOIC-8_3.9x4.9mm_P1.27mm | C12084, C882648, C8963 | 9 | 270 | 0 | 0 | 0.235 | 8 | measured vs EasyEDA C12084 C8963 C882648 rms 0.125-0.235 (JLC land pattern is longer) 8 pads; was 270 (FT and JKT) |
| SOIC-8_5.3x5.3mm_P1.27mm | C97521 | 1 | 270 | 0 | 0 | 0.058 | 8 | measured vs EasyEDA C97521 rms 0.058 8 pads; was 270 (FT and JKT) |
| SOT-23 | C32677, C7420347 | 24 | 180 | 0 | 0 | 0.153 | 3 | measured vs EasyEDA C7420347 and C32677 (3 pads; dx 0.02-0.05 is land pattern); was 180 (FT; JKT said -90 - CONFLICT resolved: 180) - verify in 3D preview |
| SOT-23-6 | C7420376 | 1 | 270 | 0 | 0 | 0.062 | 6 | measured vs EasyEDA C7420376 rms 0.062 6 pads; was 180 (the old ^SOT-23 prefix rule caught it: wrong) - verify in 3D preview |
| TI_SO-PowerPAD-8_ThermalVias | C9864 | 1 | 0 | 0 | 0 | 0.007 | 9 | measured vs EasyEDA C9864 rms 0.007 9 pads incl. the exposed pad; was 270 (assumed from SOIC-8: wrong - JLC's TPS5430 footprint has pin 1 where KiCad's PowerPAD one does) - verify in 3D preview |
| USB_C_Receptacle_HRO_TYPE-C-31-M-12 | C165948 | 1 | 0 | 0 | -1.544 | 0.070 | 20 | measured vs EasyEDA C165948 rms 0.070 over 20 pads (A/B twins onto JLC's merged A1B12 pads and SH onto its shell tabs 4/3/1/2): JLC origin is 1.54 mm from ours along our -y (signal row says 1.575 and tabs 1.42: +-0.08 mm); was 180 (JKT). verify in 3D preview |
| microSD_HC_Molex_104031-0811 | C585350 | 1 | 180 | 0 | 0 | 0.062 | 10 | measured vs EasyEDA C585350 rms 0.062 over pads 1-8 and the switch (JLC 11/12 are our 9/10; its 9/10/13/14 are shell tabs); fit dx 0.03 dy -0.08 stored as 0; was 180 - verify in 3D preview |

## What changed against the previous table

| Footprint (BOM refs) | Rotation before | Rotation now | Position shift now | Why |
|---|---|---|---|---|
| BGA-196 (U1, bottom) | 0 ("same A1 corner") | **270** | none | By ball name the grids fit at 270 (rms 0.007, mirror 5.2 mm). The old note said the names were transposed; they are not: all 196 EasyEDA symbol names equal the NXP names in `data/rt1062_balls.csv`. |
| QFN-32-1EP (U2) | 90 (FT; JKT 270) | **270** | none | CONFLICT resolved by measurement. |
| SOT-23-6 (U5) | 180 (caught by the `^SOT-23` prefix) | **270** | none | The prefix rule was wrong for the 6-pin part. |
| TI_SO-PowerPAD-8 (U6) | 270 (assumed) | **0** | none | rms 0.007, pin 1 already where JLC has it. |
| USB-C HRO TYPE-C-31-M-12 (J2) | 180 (JKT) | **0** | **dy -1.544** (J2 moves 1.544 mm in board x at its 270 deg) | JLC's origin is 1.54 mm from ours along our -y. |
| Crystal 3225-4 (Y1) | no rule (unmatched) | 0 | none | measured, rms 0. |
| SOT-23 (Q*, D39-42, D75-76) | 180 (FT; JKT -90) | 180 | none | CONFLICT resolved: 180. |
| microSD, JST SH, SOIC, MSOP, passives, inductors, diodes, LEDs, 3215 crystal | as before | as before | none | confirmed by measurement. |

Effect on the CPL of the current board: 5 of 455 rows differ from the previous table (J2, U1, U2, U5, U6).

## BOM check (LCSC numbers still exist with a footprint)

All 47 distinct LCSC numbers of the BOM, J6/J7 included, resolve in EasyEDA with both a footprint
and a symbol, and the part names agree with the BOM comments (MPN checked by eye against the symbol
Value). Pin names of our schematic symbols agree with EasyEDA's wherever EasyEDA names the pins (ICs, Q1,
PSM712, diodes, LEDs; compared once by hand, not part of the tool). **No LCSC/footprint
disagreement (BOM defect) was found**; things worth a human look:

- **J6 (C464622, DIN41612 C/2, hand-assembled):** our footprint has 48 holes (a, b, c rows) but JLC's
  part has 32 (a and c). The b-row holes carry no pin of this part. Check against the connector drawing.
- **J7 (C2942265, 12-port RJ45, hand-assembled):** EasyEDA numbers its 124 pads sequentially, ours are
  grouped per port, so numbers cannot pair them; not fitted (status `unfitted`). Hand-assembled and
  outside the CPL, so nothing depends on it.
- **U2 QFN-32 (C89763):** EasyEDA's exposed pad is 3.4 x 3.4 mm, ours 3.1 x 3.1 mm ("EP size assumed"
  in `bom/unique_parts.csv`). Placement is not affected, paste coverage is.
- **D5 (C34499):** LCSC number "assumed from 'c3499' typo" per the BOM; EasyEDA calls it
  `whiteLEDSMD` (0805, KENTO). The footprint fits; whether it is the intended white LED was not checked.
- **D3 (C2296, "KT-0805Y yellow"):** EasyEDA's symbol value is `17-21SUYC/TR8` with an 0805 footprint;
  the footprint fits, the part number was not checked against a datasheet.
- JLC stock, basic/extended class and price were **not** re-checked (no JLC parts API access here);
  only existence of the EasyEDA footprint was.

## Still to confirm by the human in JLC's web 3D preview, and why

Upload the package from `tools/fab.py --preview` (below). Check each listed part: body outline and
pin-1 mark against the placed footprint.

| Part | Why it needs eyes |
|---|---|
| J2 USB-C (C165948) | Only part with a real position shift (1.544 mm); signal row says 1.575, shell tabs say 1.42 (+-0.08 mm). Rotation changed 180 -> 0. Connector must sit flush with the board edge. |
| U1 BGA-196 (C2990557), bottom | Rotation changed 0 -> 270; bottom-side rotation uses `180 - rot` (Fabrication-Toolkit convention, JLC never documents it). Check the A1 corner dot. |
| U2 QFN-32 (C89763) | Old sources conflicted (90 vs 270); the measurement says 270. Check the pin-1 dot. |
| U5 SOT-23-6, U6 TPS5430 PowerPAD | Both changed (180 -> 270, 270 -> 0). |
| Q1-Q18, D39-D42, D75-D76 SOT-23 | The old sources conflicted (180 vs -90); pad-number fit says 180 (G/S/D, PSM712 1/2/3). |
| J3 microSD | 180 with a hand-made pad map (numbering differs for the card-detect switch and shell). |
| Y1 crystal (4-pin) | Was unmatched; pad 1 (bottom-left in both) is the marked corner. |
| D1-D5 LEDs, D_SOD-323 and D_SMA diodes | Fit is by pin name, but polarity is the classic failure: check cathode marking in the preview (EasyEDA pad 1 is the anode on most of the LEDs, ours is the cathode). |

Everything else in the table is a symmetric or unambiguous package and is also listed in
`MANIFEST.txt` only if its rule asks for a look.

## Preview package (NOT for ordering)

The routed board was removed ahead of the economy BOM rework, so `just fab` (default board
`kicad/imx8nano.routed.kicad_pcb`) refuses. A preview-only package is built from the **unrouted
generated board**:

```
python3 tools/fab.py --preview --board kicad/imx8nano.kicad_pcb --out <dir>
```
It has the same files (gerber zip, BOM, manual BOM, CPL, MANIFEST) and says `PREVIEW ONLY --
UNROUTED BOARD ... NOT for ordering` at the top of `MANIFEST.txt`; the manifest also lists the
499 unconnected items and the packages to confirm in the 3D preview. It is good for JLC's web
placement / 3D preview only. The `just fab` recipe and its default board are unchanged.
