# i.MX RT1062 (MIMXRT1062CVL5B) pin data: provenance and gaps

## Sources

### `data/rt1062_balls.csv` — 196 balls

Parsed by `tools/gen/pinparse.py` from NXP **IMXRT1060CEC, "i.MX RT1060 Crossover Processors for
Consumer Products", Rev. 1, 07/2020**, section 6.1 ("10 x 10 mm package information"):

* **Table 82** "10 x 10 mm supplies contact assignment": supply rail name -> ball list
* **Table 83** "10 x 10 mm functional contact assignments": ball name, ball, power group, ball
  type, default mode, default function, input/output, reset value
* **Table 84** (the ball-map grid) was not parsed; `tests/test_rt1062.py` cross-checks the result
  against the full 14 x 14 grid instead (196 balls, no gaps, no duplicates).

Copy used: `https://cdn.sparkfun.com/assets/d/a/f/c/9/IMXRT1060CEC.pdf`,
sha256 `0e68ee6853dd5024a59504e44b190e55721622e81b282414eada583980864818`. NXP's own
`nxp.com/docs/en/nxp/data-sheets/IMXRT1060CEC.pdf` returned 404 from this host; the SparkFun CDN
copy is byte-for-byte an NXP document (same revision block and page furniture).

The PDF is not committed (NXP copyright). To regenerate:

```
pdftotext -layout IMXRT1060CEC.pdf data/IMXRT1060CEC.txt
python -m gen.pinparse data/IMXRT1060CEC.txt data/rt1062_balls.csv   # PYTHONPATH=tools
```

**Independent cross-check.** The same 196 (ball, name) pairs were extracted from the EasyEDA/LCSC
library symbol for this exact LCSC part (C2990557,
`image.easyeda.com/component_svgs/prod/2cd2291cc10c4f91876e757e0af7592d.svg`, whose metadata names
the package `BGA-196_L10.0-W10.0-R14-C14-P0.65-BL`). **All 196 names and balls agree with the
datasheet, with zero mismatches.** Two independent transcriptions of the same ballout agreeing on
every ball is the strongest evidence available without the NXP Altium/IBIS library.

Package geometry used for the generated footprint: 196-ball MAPBGA, 10 x 10 mm body, 0.65 mm pitch,
14 x 14 full grid, row letters A-P with **I and O skipped** (`gen.balls.ROW_LETTERS`). All four of
those numbers are in the datasheet text (sec. 6.1.1 and the ordering table).

The ballout is shared by every MIMXRT106x `*VL*` part (10 x 10 mm, 0.65 mm pitch), so the CSV is
package data, not specific to the "1062" or to the industrial `CVL5B` grade.

### `data/rt1062_pinmux.csv` — 984 mux options for 125 pads

Extracted by `tools/rt1062_pinmux.py` from NXP's MCUXpresso SDK,
`devices/MIMXRT1062/drivers/fsl_iomuxc.h` (BSD-3-Clause,
`raw.githubusercontent.com/nxp-mcuxpresso/mcux-sdk/main/...`). Each `IOMUXC_<pad>_<function>` macro
is a tuple of mux register, ALT mode, input (daisy-chain) register and value, and pad-control
register, which is exactly the CSV's columns. Pad names are matched against `rt1062_balls.csv`, so
a pad the ball map does not have is an error, not a silent row — the only skipped prefix is
`GPIO_SPI_B*`, which the shared header defines for the MIMXRT1064 (FlexSPI2 / internal flash) and
which the 196-ball RT1062 does not have.

125 pads = the 124 IOMUXC pads (EMC 42, AD_B0 16, AD_B1 16, B0 16, B1 16, SD_B0 6, SD_B1 12) plus
`SNVS_WAKEUP`.

`tests/test_rt1062.py::test_every_alt_function_in_the_pin_map_is_real` checks every ALT number the
design uses against this table, so a transposed ALT is a test failure rather than a dead peripheral
on the first board.

### `docs/rt1062-pinmap.md`

Generated (`just pinmap`) from `design/rt1062_core.py` + both CSVs; `tests/test_docs.py` fails if it
is stale. That file, not this one, is the per-signal table.

## Columns of `rt1062_balls.csv`

`ball,name,power_group,ball_type,default_mode,default_function,reset_state,kicad_type,group,source`

`power_group` .. `reset_state` are NXP's, verbatim from Table 83 (em-dashes normalised to empty).
`kicad_type` and `group` are **ours**:

* `group` splits the generated multi-unit symbol (EMC, AD_B0, AD_B1, B0, B1, SD_B0, SD_B1, USB,
  CLOCK, SYSTEM, POWER, GND, MISC) — a presentation choice, not NXP data.
* `kicad_type` is the electrical type ERC sees. The non-obvious ones:
  * `VDD_HIGH_CAP`, `VDD_SNVS_CAP`, `VDD_USB_CAP`, `NVCC_PLL` are **`power_out`**: they are
    on-chip LDO outputs that must be decoupled and never driven (datasheet sec. 4.2.2), so the
    chip is the driver of those nets.
  * `XTALI`, `XTALO`, `RTC_XTALI`, `RTC_XTALO` are **`passive`**: analog oscillator nodes whose
    crystal, load caps and bias resistor are all passive. Typing them input/output only makes ERC
    demand a driver that an oscillator does not have.
  * `DCDC_LP`, `DCDC_SENSE`, `DCDC_PSWITCH` are `passive` (inductor node, feedback tap, RC delay).
  * every `Digital` pad is `bidirectional` unless Table 83 says `Output`.

## Gaps (explicit)

1. **Ball diameter / land pattern.** The package drawing is Figure 53 of the datasheet, which
   `pdftotext` renders as an image, so the ball diameter and NXP's recommended land are not in the
   extracted text. The generated footprint uses a **0.25 mm NSMD land** (`footprint.PAD_DIA`):
   83 % of the 0.30 mm ball that is usual for a 0.65 mm-pitch MAPBGA (IPC-7351's NSMD band is
   75-85 %; JLCPCB's "0.2-0.25 mm BGA pad requires ENIG" row, and the board is ENIG). It was
   0.30 mm until the single-sided fan-out: a 0.45 mm via on the site between four balls clears a
   0.30 land by 0.085 mm, under JLCPCB's 0.09 mm BGA minimum, and a 0.25 land by 0.1096 mm
   (docs/stackup.md "BGA fan-out"). The 0.30 mm ball is still a convention, so this gap stays
   open. **Confirm against the NXP package drawing before fabrication**; `python -m gen mod --pad`
   or `--smd-mask` changes the footprint in one place, but the land also sets the fan-out
   geometry (`gen.fanout.LAND`), so a larger land has to be re-checked against the via clearance.
2. **ADC input numbers are rule-derived.** ADC1/ADC2 channel-to-pad mapping is in the reference
   manual's ADC chapter, which is not in this datasheet and was not fetched. The channels quoted in
   `docs/rt1062-pinmap.md` follow the rule documented in `~/src/middleware/board-pins`
   (`GPIO_AD_B1_11` = ADC1_IN0, `GPIO_AD_B1_n` = ADC1_IN(5+n) for n <= 10). Only IN0, IN5, IN6,
   IN9, IN10 and IN15 are confirmed from MCUXpresso SDK examples; IN1-IN4 and IN11-IN14 are the
   rule only. This affects documentation and firmware, not the netlist: the pads are reserved and
   unconnected either way.
3. **Datasheet typo carried through.** Table 83 gives `GPIO_SD_B1_10` the default function
   `GPIO3.IO[01]`; from the surrounding rows (`SD_B1_09` = IO[9], `SD_B1_11` = IO[11]) this is
   plainly `GPIO3.IO[10]`. The CSV reproduces NXP's string verbatim in `default_function`; nothing
   in the design uses that column.
4. **No BSDL / IBIS cross-check.** The i.MX 8M Nano board's ball map was cross-checked against
   NXP's BSDL file; no public BSDL was found for MIMXRT1062, so the EasyEDA/LCSC symbol is the
   second source instead.
5. **ALT numbers come from the SDK, not the reference manual.** `fsl_iomuxc.h` is NXP's own code
   and agrees with the HDG's ROM pinmux table (Table 11) everywhere the two overlap, but the
   IOMUXC chapter of IMXRT1060RM was not read.
6. **Industrial vs consumer datasheet.** The ballout is from IMXRT1060**C**EC (consumer). Our part
   is `MIMXRT1062CVL5B`, an industrial grade whose datasheet is IMXRT1060**I**EC. The two documents
   share section 6 (same package, same ballout; the consumer one lists the `DVL6`/`CVL5` siblings in
   its own ordering table) and differ in the temperature and lifetime tables. The electrical numbers
   quoted elsewhere in this repo that came from IMXRT1060CEC — operating ranges, DCDC_IN 3.0-3.6 V,
   VDD_SOC_IN 1.15 V at 528 MHz — should be re-read from IMXRT1060IEC before fabrication. The one
   known difference already noted by the consumer datasheet is VDD_SOC_IN maximum: 1.3 V consumer,
   **1.26 V industrial** (HDG Table 1 footnote).
