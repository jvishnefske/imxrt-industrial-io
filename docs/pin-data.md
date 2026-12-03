# i.MX 8M Nano (MIMX8MN1DVTJZAA) pin data: provenance and gaps

## Source
`data/imx8mn_balls.csv` is parsed by `tools/gen/pinparse.py` from NXP
**IMX8MNCEC, "i.MX 8M Nano Applications Processor Datasheet for Consumer Products", Rev. 5, 09/2022**
(`https://www.nxp.com/docs/en/data-sheet/IMX8MNCEC.pdf`, sha256 of the copy used:
`4527e5302b2c22c8cbd63aeddeee21e844cc0125dddfc1d5f1c0991d99244957`).

* Table 75 "14 x 14 mm supplies contact assignments": supply/ground rail -> ball list
* Table 76 "14 x 14 mm functional contact assignments": ball name, ball, power group,
  type, default mode/function, reset state
* Table 77 (ball map grid) was used only as a cross check: all 103 VSS balls and every signal
  name in the map appear in the CSV and vice versa.
* Package outline (Fig. 50, SOT1967-1, doc 98ASA01200D rev B): 14 x 14 x 1.15 mm, 0.5 mm pitch,
  ball diameter 0.3 +/- 0.05 mm, "486X". Used for footprint defaults.

The PDF is not committed (NXP copyright). To regenerate:
```
pdftotext -layout IMX8MNCEC.pdf data/IMX8MNCEC.txt
python -m gen.pinparse data/IMX8MNCEC.txt data/imx8mn_balls.csv   # PYTHONPATH=tools
```
The same package/pin tables apply to all MIMX8MN* 14x14 parts; the CSV is pin-compatible data, not
specific to the "1" (single A53, no GPU) variant (GPU/A53 supply pins exist but may be NC-able, see datasheet).

## Columns
`ball,name,power_group,ball_type,default_mode,default_function,reset_state,kicad_type,group`.
`kicad_type`/`group` are derived by us (group = function unit used for symbol splitting); they are
heuristics, not NXP data. Supply rows have `ball_type=POWER` and one row per ball.

## Update: the missing 66 balls (branch `balls`)
* `data/imx8mn_balls.csv` keeps the 420 datasheet balls and now has a `source` column
  (datasheet Tables 75/76; the 204 signal balls were also cross-checked against NXP's BSDL
  `IMX8MN` 14X14 v1.0, copy at github.com/swolix/ebyst tests/bsdl/IMX8MN.bsdl: 204/204 ball ids agree;
  BSDL lists no power/ground balls and names XTALI/XTALO 24M_XTALI/24M_XTALO differently).
* `data/imx8mn_balls_nc_unverified.csv` holds the **66 remaining balls, all named `NC`**
  (A19 A20 A21 A23 AA1 AA2 AB1 AB2 AB18 AB19 AC1 AC2 AC18 AD1 AD2 AE1 AF1 AF2 AF4 AF5 AF15-AF23 AG2-AG5
  AG15-AG23 B19 B20 B21 B23 D19 D23 E22 F23 G14 J16 J18 K12 K13 L11 L13 M13 M14 N11 V1 V2 W1 W2 W18 Y1).
  Source: third-party KiCad symbol `MIMX8MN6DVTJZAA` in github.com/zephray/Sharket
  `pcb/mainboard/ram.kicad_sch` (486 pins; the 420 others match our CSV ball ids exactly, ~10 rail names
  differ only by typo/alias e.g. VCC_GPU vs VDD_GPU). **UNVERIFIED against any NXP document**:
  the positions coincide with the blank cells of the datasheet map, which is consistent but not proof.
  Confirm with the NXP package drawing / hardware design guide before layout. The file is kept separate
  because `tests/test_gen.py` asserts exactly 420 rows/pads; to merge, concatenate the rows into
  `imx8mn_balls.csv` and change those three asserts to 486, then run `python -m gen mod`.
  Not found anywhere: NXP IBIS/Altium/Eagle (login-gated), Linux/U-Boot/Zephyr headers (no coordinates).
* `data/imx8mn_pinmux.csv`: 631 mux options for 120 pads from Linux `imx8mn-pinfunc.h` (master, NXP,
  GPL-2.0+). Columns `pad,alt,function,mux_reg,conf_reg,input_reg,input_val,source`; `pad` is matched by
  name to the CSV `name` (longest prefix); `alt` is the IOMUXC mux mode (0-7); `input_reg` 0x000 means
  no daisy-chain select. Pads absent from the header (DDR, MIPI, USB, analog) have no mux. Not
  cross-checked against the reference manual; names are the kernel's, not NXP's RM spelling.
* `pinparse.py` still emits the old 9 columns; regenerating from the PDF drops `source`.

## Gaps (explicit)
1. (see update above for the 66 NC balls) **420 balls, not 486.** Tables 75+76 and the Table 77 map list 420 populated balls with
   coordinates. The mechanical drawing says "486X" (and NXP's package name is FCBGA486). The 66
   remaining ball positions are **not named anywhere in the datasheet tables** (they render as blank
   cells in the map, likely no-connect/mechanical balls). I did not invent their positions.
   The generated footprint therefore has 420 pads; before layout, obtain the 486-ball land pattern
   (NXP package drawing/IBIS/BSDL, or NXP's Altium/Eagle library) and pass the extra ball ids to
   `emit_bga`.
2. Alternate pin functions (ALT0..ALT7 muxing) are **not** in the CSV; only the default function.
   Linux `arch/arm64/boot/dts/freescale/imx8mn-pinfunc.h` has the pad->function mux table
   (names only, no ball coordinates) and can be added as a second pass if needed.
3. `ball_type`/electrical types are coarse (GPIO/DDR -> bidirectional, PHY/ANALOG -> passive,
   rails -> power_in). Review before ERC-driven design.
4. Datasheet footnotes (e.g. JTAG_TMS needs 50 ohm series resistor) are not captured in the CSV.
5. Not found/blocked: NXP KiCad/Altium/Eagle libraries (login-gated), mouser PDF mirror (bot-blocked),
   no public GitHub KiCad symbol for MIMX8MN found via code search.
