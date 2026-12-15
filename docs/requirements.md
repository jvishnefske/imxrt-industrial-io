# i.MX RT1062 board requirements

Status legend: **[V]** verified from a primary document committed or cited in this repo,
**[E]** engineer estimate, must be confirmed before fabrication.

This is the `rt1062` branch: the same industrial rack I/O controller as the i.MX 8M Nano board
(tag `imx8mn-100x100-v1`), with the application processor replaced by a microcontroller. The
backplane and andon sections are unchanged in function; see docs/backplane.md and
docs/field-io.md. The field I/O is 12 DO, 18 DI, 16 4-20 mA inputs, 6 4-20 mA outputs, 2 CAN and 2 RS-422 — 52
channels plus the two buses, on 11 of the 12 ports. **The six 4-20 mA outputs** went when the
MCP4728 DAC and TLV9302 op-amp that made them were removed (JLC's basic and preferred libraries
hold no DAC and no op-amp that tolerates the 24 V rail's 36.7 V), and **came back** as a FlexPWM
setpoint, an LM2904 (JLC preferred) on an 8.6 V CJ431 (basic) rail and an HL2310A sink
(docs/field-io.md "4-20 mA outputs"). The old field I2C bus on LPI2C1 (`FIO_SCL`/`FIO_SDA`) and
the two `DAC_LDAC` GPIOs did not come back: LPI2C1 on `GPIO_SD_B1_04/05` is the Qwiic bus on J4, and
the six PWM pads are the setpoints. The processor-side decisions are below.

## 1. Processor

**NXP MIMXRT1062CVL5B** (LCSC **C2990557**) [V: LCSC product record, 2026-12-05]

| | |
|---|---|
| core | single Cortex-M7 at 528 MHz [V: LCSC attributes; DS Table 10 lists the 528 MHz VDD_SOC_IN point] |
| package | 196-ball MAPBGA, 10 x 10 mm, 0.65 mm pitch, full 14 x 14 grid [V: DS sec. 6.1] |
| memory | 1 MB on-chip RAM (OCRAM + TCM), **no internal flash** [V: LCSC description] |
| grade | `C..5B` = industrial, Tj -40..+105 C [V: LCSC; the ordering table lives in IMXRT1060IEC, not read] |
| supply | 3.0-3.6 V, with the core rail from the on-chip DCDC [V: DS Table 10] |
| I/O | 124 IOMUXC pads + WAKEUP, all in 3.3 V-capable banks [V: DS Tables 82/83] |
| price | USD 10.74 at 1 off, USD 6.71 on the flash-sale tier; stock 817 [V: LCSC, 2026-12-05] |

**Why a microcontroller at all.** The board's job is deterministic field I/O on a 24 V backplane:
RS-422, CAN, digital in/out, 4-20 mA inputs, SMBus, Ethernet. Nothing on it needs a Linux-class SoC. Replacing
the i.MX 8M Nano removes the PMIC, the LPDDR4 and every rail below 3.3 V, which is 53 fewer placed
parts (265 -> 212 footprints) and the whole DDR length-matching problem. It also lands on the
hardware the owner's firmware already targets: `~/src/middleware/firmware-imxrt` is an i.MX RT
image with `embassy-nxp`'s `mimxrt1062` feature.

**What is given up**: Linux, the GPU, MIPI-CSI, 32-bit DRAM, and the A53's throughput. None was
used by this board's function.

## 2. Power rails

One switching stage and the processor's own DCDC. There is **no 5 V rail** on this variant.

| rail | V | A | source | notes |
|---|---|---|---|---|
| `BP_24V` / `P24V` | 19.2-30 | 4.2-4.3 worst case (docs/backplane.md) | DIN 41612 backplane, 6 contacts | input Schottky + SMBJ33CA TVS (docs/backplane.md) |
| `VDD_3V3` | 3.324 nominal | 0.7 [E] | TPS5430 buck from P24V | DCDC_IN, VDD_HIGH_IN, VDD_SNVS_IN, VDDA_ADC_3P3, NVCC_EMC/GPIO/SD0/SD1, PHY, flash, field I/O |
| `VDD_SOC` | 1.15 at 528 MHz [V: DS Table 10] | 0.11 [V: DS Table 12, "DCDC_IN max power for chip at 95 C"] | on-chip DCDC + 10 uH (L1, FNR6045S100MT C168076, the same part as the buck's L2) | DCDC_LP -> L1 -> VDD_SOC_IN, DCDC_SENSE feeds back |
| `VDD_HIGH_CAP` 2.5, `VDD_SNVS_CAP` 1.1, `VDD_USB_CAP` 3.0, `NVCC_PLL` 1.1 | — | — | on-chip LDOs | **capacitors only, never driven** [V: DS sec. 4.2.2] |

3.3 V budget [E]: MCU 0.15 (DCDC_IN 0.11 + VDD_HIGH_IN), PHY 0.07, QSPI flash 0.02, microSD 0.10
peak, 4 andon LEDs + power LED 0.055, 2 magjack LEDs 0.022 (**not fitted — see sec. 8**), 2 x RS-422 0.03, ADC 0.01 (**not re-estimated**; the 4-20 mA output stage — PWM filter, LM2904s, CJ431 rail, sinks — runs from `P24V_FIELD`, not from 3.3 V, so the 3.3 V budget is unchanged by the outputs coming back),
pull-ups and straps 0.02, field-input dividers 0.01 => about 0.49 A typical, 0.7 A design point.
The TPS5430 is a 3 A part.

**Single-stage 24 V -> 3.3 V.** Duty cycle 13.75 %, i.e. a 275 ns on-time at 500 kHz against the
TPS5430's roughly 200 ns minimum — the tightest spec on the converter, pinned by
`tests/test_industrial.py::test_buck_minimum_on_time_has_margin`. The catch diode dissipates about
0.37 W instead of the 0.9 W it did on the 5 V rail, because the output current is lower.

The inductor is **L2 = 10 uH, cjiang FNR6045S100MT (LCSC C168076)**: 10 uH +/-20 %, DCR 48 mOhm
typ / 62 mOhm max, Isat 3.2 A guaranteed (3.5 A typ), Irms 2.45 A guaranteed (2.7 A typ, 40 K rise
from 20 C ambient), SRF 15 MHz min, 6.0 x 6.0 x 4.5 mm max, on the stock `L_Sunlord_SWPA6045S` land
(the datasheet's recommended land is identical) — the same part as L1 on the on-chip DCDC, so the
board has one inductor line. The design uses the guaranteed column, not the typical figures LCSC's
listing shows. It replaces the 15 uH SWPA6045S (C83374), which JLCPCB no longer lists, and the
DMBJ PNLS6045-100M (C2849537, 4.5 A, 57 mOhm). 10 uH is the bottom of the datasheet's 10-100 uH
range (SLVS632L eq. 4: L_MIN 9.74 uH for K_IND 0.2 at 28.8 V in, 3 A). Ripple is 0.57 A p-p at 24 V
in and 0.58 A at 28.8 V (0.38 A with the 15 uH); the compensation network and the eight output
capacitors are unchanged, since L is still 10 uH +/-20 %. At the 0.7 A design point the peak is
1.07 A; at the regulator's full 3 A it is 3.365 A, and 3.57 A at the worst corner (Vin 28.8 V,
L -20 % = 8 uH, 400 kHz), which **exceeds Isat by 11 %**, with 3.01 A RMS against 2.45 A. **This
part is not a 3 A inductor**: the 10 uH value is right and the current is not, so the 3.3 V load
is limited to `I_LOAD_LIMIT` = 2.0 A (`design/buck_comp.py`; docs/backplane.md). At 2 A the
worst-corner peak is 2.57 A (20 % margin to Isat is 2.67 A), RMS 2.01 A, copper loss 0.25 W at
62 mOhm; the card's own worst case is 0.93 A (0.7 A design point plus the 0.226 A Qwiic cable),
worst-corner peak 1.50 A, so Isat is 2.1x that. **Not met / not verified**: the TPS5430 current
limit is 4.0 / 5.0 / 6.0 A min/typ/max, so the inductor (3.2 A, 1.3 A lower than the PNLS6045)
saturates inside the current-limit window and a hard short can saturate it before the
cycle-by-cycle limit trips; and the datasheet has no L-versus-current curve for the 6045 and no
core-loss data, so inductance at load is only known to be ~30 % down at Isat.

The output filter is **8 x 10u/50V 1206, all ceramic** (77.6 uF derated; about 117.6 uF effective
with the rail's decoupling, F_LC = 4.64 kHz against the datasheet's 7 kHz limit). There is no
polymer can any more: the internally-compensated TPS5430 wants 20-60 mOhm of output ESR, and that
is replaced by the datasheet's ceramic-output compensation network around the feedback divider
(SLVS632L sec. 7.2.3; `design/buck_comp.py`): R1 = 1k5 || (10k + 10k) = 1395 R, R2 = (1k5 || 1k5) +
(120R || 120R) = 810 R, R3 = 120R || 120R = 60 R, C6 = 10n, C7 = 4 x 220n, C4 = 1n. Vout =
1.221 x (1 + 1395.3/810) = **3.324 V** (+0.7 %), 3.23-3.42 V at the reference limits with 1 %
resistors. The loop is **not simulated or measured**; a load-step check on the first board is
required. Detail in docs/backplane.md "Power".

**Consequence**: USB-C can no longer bench-power the board. On the i.MX 8M Nano variant a DNP 0 R
linked USB VBUS to the 5 V rail; 5 V cannot feed a buck whose minimum Vin is 5.5 V, so that option
is gone and `USB_VBUS` only feeds the on-chip `LDO_USB`. The board needs the backplane 24 V (or a
bench supply on the DIN header) to run.

## 3. Power sequencing [V: DS sec. 4.2.1, HDG Table 3]

With one rail there is almost nothing to sequence:

1. `VDD_3V3` rises. `VDD_SNVS_IN` is shorted to `VDD_HIGH_IN`, which satisfies *"VDD_SNVS_IN supply
   must be turned on before any other power supply or be connected (shorted) with VDD_HIGH_IN"*.
2. `DCDC_PSWITCH` follows 1.0 ms later through 10k + 100n, enabling the internal DCDC
   (*"external delay circuit is required to delay the DCDC_PSWITCH signal at least 1 ms after
   DCDC_IN is stable"*).
3. The internal DCDC brings up `VDD_SOC` through the 10 uH inductor.
4. `POR_B` is held low by the internal POR module until the rails are good (no external
   supervisor — see docs/hdg-verification.md open item 2).

Power-down is the reverse; `VDD_SNVS_IN` falls with `VDD_HIGH_IN` because they are the same net.

## 4. Memory

**No external memory except the boot flash.** 1 MB of on-chip RAM is the working memory. A SEMC
SDRAM was considered and rejected: the firmware's footprint fits OCRAM/TCM, and SDRAM would cost
roughly 30 EMC pads, a second DRAM rail's decoupling, length matching, and a BOM line —
all of which is what this fork set out to remove. The 42 EMC pads are therefore free, and the field
I/O lives on them (docs/rt1062-pinmap.md).

`tests/test_rt1062.py::test_no_sdram_and_no_second_dram_rail` fails if an SDRAM part or a `SEMC_*`
pad assignment appears.

## 5. Boot

**FlexSPI QSPI NOR: Winbond W25Q128JVSIQ** (LCSC **C97521**, JLC basic, SOIC-8 208 mil, 128 Mbit,
2.7-3.6 V, 133 MHz) on FlexSPI port A, pads `GPIO_SD_B1_06`..`11` ALT1 [V: HDG Table 11].

**Why QSPI NOR and not HyperFlash.** The MIMXRT1050-EVKB (what `firmware-imxrt` runs on today)
uses HyperFlash; the MIMXRT1060-EVKC and essentially every custom RT1062 board use QSPI NOR.
QSPI is cheaper, a JLC basic part, needs 6 pads instead of 12, and runs on 3.3 V instead of
needing the 1.8 V FlexSPI mode. **Firmware impact**: `firmware-imxrt/src/hyperflash.rs` is
HyperFlash-specific — the A/B bootloader's flash driver, the Flash Configuration Block it writes
(cf. `fixtures/rt1050-evkb-factory-fcb.bin`) and the LUT need a QSPI equivalent. The ROM reads the
FCB from the device and reconfigures the FlexSPI from it [V: HDG Table 11 note], so the straps do
not have to change for a different flash: the FCB does. `crate::layout`'s flash map also has to
move from the HyperFlash geometry to 16 MB of 4 kB-sector NOR.

Recovery: ROM serial downloader with `BOOT_MODE = 0b01`, over USB OTG1 (HID) or LPUART1
[V: HDG Table 8]. USB is on the USB-C connector; LPUART1 is on DNP pads TP16/TP17 (sec. 7).

microSD on USDHC1 stays as removable media, not as a boot device (`BOOT_CFG` selects FlexSPI).

## 6. Clocks

* 24 MHz crystal on XTALI/XTALO (C70590, YXC X322524MOB4SI, CL 12 pF), 2 x 15p, **2 M bias to GND on XTALI** [V: HDG Table 4 #2].
  The SDK requires 24 MHz [V: HDG Table 4, DS Table 3].
* 32.768 kHz crystal on RTC_XTALI/XTALO (C32346, Epson Q13FC1350000400, 70 kOhm ESR < the 100 kOhm
  maximum), 2 x 15p, no bias resistor [V: HDG Table 4 #1].
* Ethernet needs **no crystal**: the MAC drives 50 MHz out of `ENET_REF_CLK` into the PHY's XI.

## 7. Debug and USB

> **SUPERSEDED (the connector, not the signals).** The 7-pin JST-SH is no longer fitted. The same
> signals come out on **J5, a Tag-Connect TC2050-IDC-NL pogo footprint** (SWDIO, SWCLK, POR_B as
> nRESET, 3V3 as VTref, GND; copper and alignment holes, no BOM line), with ONOFF and WAKEUP on DNP
> test pads TP13/TP14. A footprint is copper, not a BOM line, so this removed a line (C160406)
> rather than replacing one. The requirement below stands as the signal set; only "on a 7-pin
> JST-SH" is out of date. Pin table and pad positions: docs/field-io.md "Debug and console access".
>
> The pad voltage domain, which this section used to leave as an open "[E]", is settled: **3.3 V**.
> The RT1062 has a single I/O domain and `NVCC_GPIO` = `VDD_3V3`, so SWD here is 3.3 V logic and
> J5 pin 1 (VTref) is the `VDD_3V3` net. (The i.MX 8M Nano's `NVCC_JTAG` was the 1.8 V bank, which
> is why that build needed a separate 1.8 V VREF pad.)
>
> Never probed — see design.md assumption 18f.
>
> **The 4-pin console JST-SH is no longer fitted either.** LPUART1 comes out on DNP test pads
> **TP16 (CONSOLE_TXD) and TP17 (CONSOLE_RXD)** in the debug cluster (TP9, TP13…TP17, six pads);
> the header's other two pins were GND and 3V3, which TP15 and TP9 already are. The 10k pull-ups
> stay, because LPUART1 is also the ROM serial-download UART. The board has 14 DNP pads in total
> (TP1…TP8, TP9, TP13…TP17). What is lost is the plug-in connector: the console is two pads.
> The header's reference, J4, is now the Qwiic / STEMMA QT connector (SM04B-SRSS-TB, C160404, I2C
> on LPI2C1, added at the owner's request).

* **SWD** originally on a 7-pin JST-SH (SM07B-SRSS-TB: 3V3, SWDIO, SWCLK, POR_B, ONOFF, WAKEUP, GND),
  now on the J5 pogo footprint (above).
  RT1050/RT1060 silicon defaults to SWD [V: HDG sec. 5]. No SWO — see docs/rt1062-pinmap.md gap 2.
* **LPUART1 console**, originally on a 4-pin JST-SH (SM04B-SRSS-TB: GND, 3V3, TXD, RXD), now on
  DNP test pads TP16/TP17 (above). The same port the ROM
  serial downloader polls, with the 10k pull-ups HDG Table 8 #1 asks for.
* **USB OTG1 device** on USB-C (TYPE-C-31-M-12), shunted by an SRV05-4 ESD array. `USB_OTG1_VBUS` feeds the
  on-chip `LDO_USB` directly with 1 uF [V: HDG Table 2] — not a sense divider, which is what the
  i.MX 8M Nano needed. CC1/CC2 Rd = 4k7 (the spec value is 5k1; kept from the previous BOM).

## 8. Ethernet

> **PARTLY SUPERSEDED.** The PHY and everything that serves it are on the card exactly as specified
> below. The **magjack is not**: the HR911130A (C54408) was removed and the two MDI pairs, its two
> centre taps and the PHY's two LED outputs end on unpopulated DNP pads TP1…TP8. So this build has
> an **Ethernet PHY and no Ethernet port** — no link, and no magnetics, Bob-Smith network or
> pair-stub impedance work fitted (design.md assumption 18e). Where Ethernet leaves the board is
> deliberately left open: a magjack on a later revision, or two pairs on a wider backplane
> connector. The 3.3 V budget below still counts 2 magjack LEDs; they are not fitted either, which
> makes the budget 22 mA conservative.

**Microchip KSZ8081RNBCA-TR** (LCSC **C89763**, QFN-32 5x5), RMII, 10/100, in **50 MHz
reference-clock mode**. The HR911130A magjack this section originally carried over is gone (above).

Chosen over the i.MX 8M Nano board's RTL8201F because it is the PHY
`~/src/middleware/firmware-imxrt` already drives: `src/enet.rs` has the KSZ8081 identity check,
reset poll, 50 MHz RMII mode write (register 1Fh bit 7) and link decode, all run on hardware on
the EVKB. Straps put it at **MDIO address 2**, which that code expects. Secondary benefits: no PHY
crystal (one fewer BOM line than the RTL8201F) and a single 3.3 V supply.

## 9. Decoupling

Exactly HDG Table 2; see the table in docs/hdg-verification.md and the per-rail list in
docs/rt1062-pinmap.md. `tests/test_rt1062.py::test_decoupling_meets_the_hdg_minimum` counts what
the design places against the guide's minimum quantities, so this is not a budget estimate any more
— it is a checked constraint.

## Sources

* NXP IMXRT1060CEC Rev.1 07/2020 (`cdn.sparkfun.com/assets/d/a/f/c/9/IMXRT1060CEC.pdf`,
  sha256 `0e68ee68…`) — ballout, rails, special signals, operating ranges
* NXP MIMXRT105060HDUG Rev.3 07/2019
  (`community.nxp.com/pwmxy87654/attachments/pwmxy87654/imxrt/3999/1/MIMXRT105060HDUG.pdf`,
  sha256 `94373d27…`) — decoupling, clocks, debug, boot, reset, ROM pinmux, layout
* NXP MCUXpresso SDK `devices/MIMXRT1062/drivers/fsl_iomuxc.h` — every pad's ALT functions
* Microchip KSZ8081MNX/KSZ8081RNB Rev.1.4 19-Aug-2015
  (`ww1.microchip.com/downloads/en/devicedoc/ksz8081mnx-rnb.pdf`) — PHY pins and straps
* LCSC product records for C2990557, C89763, C97521, C32346; JLCPCB / datasheet record for
  C168076 (cjiang FNR-series catalogue, 6045 row, 2026-12-14)
* `~/src/middleware/firmware-imxrt` and `~/src/middleware/board-pins` — the firmware this board
  must run, read-only
* **Not read**: IMXRT1060IEC (the industrial datasheet), IMXRT1060RM (the reference manual's IOMUXC
  and ADC chapters), the MIMXRT1060-EVK schematic, the NXP package drawing for the land pattern
