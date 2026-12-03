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

## Gaps (explicit)
1. **420 balls, not 486.** Tables 75+76 and the Table 77 map list 420 populated balls with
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
