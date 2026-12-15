# HDG / datasheet verification: i.MX RT1062

Everything the processor core does is checked here against a primary NXP document. Sources:

| tag | document |
|---|---|
| **DS** | IMXRT1060CEC, *i.MX RT1060 Crossover Processors for Consumer Products*, Rev. 1, 07/2020 |
| **HDG** | MIMXRT105060HDUG, *Hardware Development Guide for the MIMXRT1050/MIMXRT1060 Processor*, Rev. 3, 07/2019 (sha256 `94373d27d8caab2fc0c15427ea1db9337237761f6774fac3b98a91bff0a966a1`) |
| **MUX** | MCUXpresso SDK `devices/MIMXRT1062/drivers/fsl_iomuxc.h` -> `data/rt1062_pinmux.csv` |
| **PHY** | Micrel/Microchip KSZ8081MNX/KSZ8081RNB, Rev. 1.4, 19-Aug-2015 |

The HDG covers RT1050 and RT1060 together: *"MIMXRT1060 is pin-to-pin compatible with MIMXRT1050 …
all the following hardware design guide for MIMXRT1050 is applicable to MIMXRT1060 too"* (HDG sec. 1).

## Applied: power

| HDG / DS item | what the design does |
|---|---|
| **HDG Table 1**: DCDC_IN 3.0-3.6 V, VDD_HIGH_IN 2.8-3.6 V, VDD_SNVS_IN 2.4-3.6 V, NVCC_GPIO 3.0-3.6 V, NVCC_EMC/SD0/SD1 3.0-3.6 V in 3.3 V mode | one 3.3 V rail feeds all of them. The buck is set to **3.324 V** = 1.221 x (1 + 1395.3/810), 3.23-3.42 V at the reference limits with 1 % resistors (`tests/test_industrial.py::test_buck_feedback_divider_gives_3v3` computes it from the placed divider and asserts -3 % stays above 3.0 V and +3 % below 3.6 V) |
| **HDG Table 2** decoupling, min qty | implemented verbatim, 0.22 uF as `220n` and 4.7 uF as `4u7`, both 0402 as the table's footnotes require, 22 uF in 0805 (the footnote allows 0603/0805/1206). `tests/test_rt1062.py::test_decoupling_meets_the_hdg_minimum` counts the placed caps per net against the table |
| **HDG Table 2** placement: the capacitors go "next to" the balls they serve | **met less well than before.** U1 is on the top side (F.Cu) now, so every assembled part is on one side and no capacitor can sit opposite the balls through the board. The decoupling stands in a 2.5 mm band beyond a 0.5 mm fan-out apron round the package courtyard (`gen.board.FANOUT_APRON` / `BGA_CHANNEL`, docs/stackup.md "Decoupling around the BGA"); the LDO-output caps (C29..C36) are placed FIRST in the band, then the plane decouplers (`gen.board` `band_rank`: the rails that are nothing but their capacitors, where no plane stands behind them). Measured on the generated board (U1 at `BGA_ROT` = 0), cap-pad to the nearest ball of the same rail: **LDO rails** (VDD_HIGH_CAP 2.6 / 2.9 mm, VDD_SNVS_CAP 4.5 / 3.9, VDD_USB_CAP 5.9 / 7.3, NVCC_PLL 5.9 / 5.1; 3.7-7.9 mm on the double-sided board, 2.3-6.4 on main's ring layout, and 11.5-19.5 before the LDO caps were ranked first); **VDD_SOC (C1..C7) 5.2-7.3 mm, median 5.7** (0.5-2.4 on the double-sided board); the **21 HDG 3V3 decouplers C8..C28 2.7-14.2 mm, median 6.1** (0.2-4.2 on the double-sided board; the worst ones are the ones the LDO caps displaced). What mitigates it: the In1 GND plane is 0.0994 mm under F.Cu and the In3 3V3 plane serves the balls directly. **[DEVIATION]** from "next to the balls", accepted as the cost of a single-sided load; not simulated or measured, and the LDO-cap distances are a placement to improve, not a design choice |
| **DS sec. 4.2.1.1** VDD_SNVS_IN must be on before every other supply **or shorted to VDD_HIGH_IN** | shorted: both on `VDD_3V3`. No coin cell, so no RTC across a power cycle and no charge-limiting resistor (HDG Table 3 #4, DS sec. 4.2.4.2) |
| **DS sec. 4.2.1.1 / HDG sec. 3** DCDC_PSWITCH must rise >= 1 ms after DCDC_IN, and DCDC_IN must reach 3.0 V within 0.2 x RC | 10k from `VDD_3V3` + 100n to GND = **1.0 ms**, so DCDC_IN has 200 us to come up. The TPS5430 soft-starts far faster than that |
| **HDG sec. 3** DCDC external inductor 4.7-10 uH, Isat > 1 A, ESR < 0.2 Ohm | **L1 = cjiang FNR6045S100MT 10 uH** (C168076): 10 uH +/-20 %, Isat 3.2 A guaranteed (3.5 A typical), DCR 62 mOhm max (48 typical) -- all three met. It is the same part as the TPS5430's L2 (one inductor line on the board); the SWPA4030S (C38117) and the PNLS6045-100M (C2849537, 4.5 A) it replaces are gone from the BOM, the first because JLCPCB no longer lists it. The datasheet also publishes an Irms (2.45 A guaranteed, 2.7 A typical, 40 K rise); the DCDC's current is nowhere near it (DCDC_IN max power 0.11 A, DS Table 12). The 3.2 A Isat limits the *TPS5430's* 3.3 V load to 2.0 A (docs/backplane.md); it does not matter here. L1 is seated right after the BGA, just outside the decoupling band on the left, level with the DCDC_LP balls (M1/M2): its courtyard is 3.15 mm from U1's, centre 12 mm from U1's centre, and its DCDC_LP pad **10.0 mm** from the DCDC_LP balls (15.1 mm on the double-sided board, about 25 mm on an earlier single-sided placement). The i.MX 8M Nano board's 2.2 uH PMIC inductor would have been below the range |
| **HDG sec. 3** total external buck capacitance about 33 uF across DCDC_LP and VDD_SOC_IN | 22u + 4u7 + 5 x 220n = **27.8 uF** on VDD_SOC_IN, plus the DCDC_IN group. **[DEVIATION]** about 5 uF under the guide's "about 33 uF"; see *Open items* |
| **DS sec. 4.2.2** "all the supply pins named `*_CAP` must be connected to external capacitors … should not be powered externally" | `VDD_HIGH_CAP`, `VDD_SNVS_CAP`, `VDD_USB_CAP` and `NVCC_PLL` are typed `power_out` in the ball CSV, carry caps only, and `tests/test_rt1062.py::test_internal_ldo_outputs_are_never_driven` fails if anything but a capacitor touches them |
| **DS sec. 4.2.1.1** POR_B low through the whole power-up; **HDG Table 10 #1** an external POR_B pull-up must go to VDD_SNVS_IN | 10k to `VDD_3V3`, which *is* VDD_SNVS_IN here, so no SNVS leakage path. No external reset IC — see *Open items* |
| **DS Table 10** VDDA_ADC_3P3 must be powered even when the ADC is unused, and may not be powered when the other supplies are off | on the single 3.3 V rail, so it can never be the only live supply |
| **DS Table 54** 12-bit ADC analog source resistance **RAS <= 1 kOhm** at the fastest sample setting (Tsamp 150 ns, ADLSMP=0 ADSTS=10 ADHSC=1); higher RAS needs a longer sample time, off a chart in the reference manual | each 4-20 mA input taps its 120 Ohm shunt through **120 Ohm**, so the worst case with the loop open is 240 Ohm -- legal at *every* sample setting, which keeps sample time out of the board's constraints. The ADS1115 this replaced used 4k7 and would not have been. `tests/test_industrial.py::test_the_adc_source_resistance_meets_the_datasheet_limit` |
| **DS Table 54** ADC input capacitance CADIN 2 pF max, input resistance RADIN 5-7 kOhm (ADHSC=1) -- a switched-capacitor input, so no DC load | 4.7 uF of local filter against a 2 pF sampling cap is 2 350 000:1, so charge sharing is not an error term; the series resistor sees only pad leakage, hence no divider error from it |
| **DS Table 55** 12-bit ENOB **10.1 bits min / 10.7 typ** with AVGE=1 AVGS=11 (32-sample hardware average); accuracy specified only with calibration enabled | the published 4-20 mA resolution is the ENOB figure, not the code width: **25.1 uA worst case** (0.157 % of span), not the 6.71 uA an LSB would suggest. VREFH = VDDA = the buck output, so gain error tracks the rail and the channels need per-board calibration (docs/field-io.md "Resolution, honestly, in mA") |
| **HDG Table 10 #4 / DS Table 3** GPANAIO must be a no-connect | NC, enforced by `test_signals_that_must_float_are_not_connected` |
| **HDG Table 10 #3** TEST_MODE: float or tie to GND | 4k7 to GND, reinforcing the on-chip pull-down |
| **HDG Table 10 #2** ONOFF may be a no-connect; a 4.7k-10k series resistor if quiescent current matters | 10k pull-up and DNP pad TP13 in the debug pad cluster |

## Applied: clocks

| HDG item | what the design does |
|---|---|
| **HDG Table 4 #2 / DS Table 3** 24 MHz fundamental crystal between XTALI and XTALO, typical 80 Ohm ESR, max drive 250 uW | C70590 24 MHz 3225-4P (YXC X322524MOB4SI, 50 Ohm ESR max, CL 12 pF, 200 uW max drive), 2 x 15p loads |
| **HDG Table 4 #2** "Bias XTALI with a 2.2 M resistor to GND. Mount the resistor close to the XTALI ball" | **2 M** (C22976, the nearest value in the imx6 basic set) on `XTAL24_I`. This sets start-up time, not frequency; `gen.board.PULL_WEIGHT` weights the `XTAL*` nets x8 to pull the crystal next to the package, but with U1 on the top side (`BGA_ROT` = 0) the 24 MHz crystal's pads are **10.4 / 12.8 mm** from the XTALI / XTALO balls (11.0 / 13.9 on the double-sided board, 6.9 / 8.6 on main's ring layout, 23.0 / 23.9 before the crystal's nets were placed in the hottest tier ahead of the big parts), and the bias resistor R2 is 13.3 mm from XTALI. Measured on the generated board; not simulated. **[DEVIATION]** from "close to the ball" in distance, and 2 M vs 2.2 M, -9 % |
| **HDG Table 4 #1 / DS Table 3** 32.768 kHz between RTC_XTALI and RTC_XTALO, max ESR 100 kOhm, "follow the manufacturer's recommendation for the loading capacitance", **no external biasing resistor** (the bias is on-chip) | C32346 (Epson Q13FC1350000400, 12.5 pF load, 70 kOhm ESR), 2 x 15p, no bias resistor. Its pads are 11.9 / 14.4 mm from the RTC_XTALI / RTC_XTALO balls, further than the 7.1 / 5.2 mm of the double-sided board. **[DEVIATION]** 15p gives an effective load of about 10.5 pF against the crystal's 12.5 pF, so the RTC runs roughly +15 ppm (about 1.3 s/day) fast. 18p (C1549, also in the imx6 set) is the drop-in if that matters; the firmware syncs time over the network |
| **HDG Table 4 #3 / DS Table 3** CCM_CLK1_P/N "for internal use only, please make CLK1_N/P pairs remain unconnected" | NC |
| **DS sec. 4.2.4.2** if a precision RTC is not needed, tie RTC_XTALI to GND and float RTC_XTALO to use the on-chip ~40 kHz ring oscillator | not taken: the crystal is fitted, because the board timestamps field I/O |

## Applied: debug, boot and the serial downloader

| HDG item | what the design does |
|---|---|
| **HDG sec. 5** "For RT1050/RT1060 silicon, it defaults to be in SWD mode instead of JTAG" | SWD only: SWDIO on `GPIO_AD_B0_06` (JTAG_TMS), SWCLK on `GPIO_AD_B0_07` (JTAG_TCK), both ALT0 |
| **HDG Table 5/6 #1** JTAG_TDO has an on-chip keeper; "an external pull resistor on JTAG_TDO is detrimental" | no pull on `GPIO_AD_B0_10` — that pad carries `PHY_INT_B`, driven by the PHY's open-drain interrupt through a 1k5 pull-up on the *PHY* side of the net |
| **HDG Table 5** TCK/TMS/TDI/TRSTB have on-chip 47k pull-ups; external not required | none fitted |
| **HDG Table 6 #3** JTAG_MOD "shall be externally connected to GND … use a 4.7-k resistor" | 4k7 to GND on `GPIO_AD_B0_08` |
| **HDG Table 9 #2** BOOT_MODE logic 1 through 10k, "a value of 4.7 k is preferred for high-noise environments" | 4k7 to 3V3 on BOOT_MODE1, 10k to GND on BOOT_MODE0 -> `0b10`, internal boot. This board lives in a 24 V cabinet, so 4k7 |
| **HDG Table 9 #1 / Figure 4** BT_CFG[] must not float before the fuses are set | all 12 pads (`GPIO_B0_04`..`15`) pulled to GND through 10k, i.e. `BOOT_CFG1 = BOOT_CFG2 = 0x00` -> FlexSPI serial NOR. DS Table 83 confirms these pads reset to "Keeper", not to a pull-down, so the straps are mandatory |
| **HDG Table 8 #1** "Add a 10-k pull up resistor to the TXD1/RXD1 pins to avoid an invalid trigger of the UART port in the serial download mode" | 10k to 3V3 on both LPUART1 pads |
| **HDG Table 8** at least one serial-downloader port must be reachable | both: LPUART1 on DNP pads TP16 (TXD) / TP17 (RXD) -- the JST-SH console header is no longer fitted (J4 is now the Qwiic connector), so the UART path needs fly leads or pogo pins; docs/field-io.md "Debug and console access" -- and USB OTG1 on the USB-C |
| **HDG Table 11** FlexSPI NOR primary pinout `GPIO_SD_B1_06`..`11` (SS0_B, SCLK, DATA0-3) ALT1 | exactly those six pads; checked against **MUX** by `test_every_alt_function_in_the_pin_map_is_real` |
| **HDG Table 11** note: "ROM always seeks a valid Flash Configuration Block from the FLEXSPI_A port and then re-configures the FLEXSPI controller using the valid parameters in the block" | the straps only have to name the device; the FCB in the flash carries the timing. That is why `BOOT_CFG = 0x00` is enough and why the firmware's A/B bootloader can own the FCB |
| **HDG Table 11** USDHC1 `GPIO_SD_B0_00`..`05` (CMD, CLK, DATA0-3) ALT0 | exactly those six pads |

## Applied: Ethernet PHY (KSZ8081RNBCA)

| PHY datasheet item | what the design does |
|---|---|
| strapping table: `CONFIG[2:0]` = `001` is RMII; `000` is "Reserved - not used" and all three strap pins have on-chip pull-downs | **4k7 pull-up on CONFIG0** (pin 28). Without it the PHY latches a reserved mode |
| `PHYAD[2:0]` default 1; PHYAD0 (13) `Ipu`, PHYAD1 (14) `Ipd`, PHYAD2 (15) `Ipd` | 1k5 pull-down on PHYAD0 + 4k7 pull-up on PHYAD1 -> **address 2**, which is what `firmware-imxrt`'s PHY probe expects |
| pin 10 REXT: "Connect a 6.49 kOhm resistor to ground" | 4k7 + 1k5 + 2 x 120R = **6.44 kOhm**, -0.8 % |
| pin 11 MDIO and pin 21 INTRP are open-drain with weak on-chip pull-ups and "require an external 1.0 kOhm pull-up" | 1k5 each. **[DEVIATION]** 1.5 k vs 1.0 k; MDC runs at <= 2.5 MHz so the pull-up RC has about two orders of margin |
| pin 2 VDD_1.2: "1.2V core VDD (power supplied by KSZ8081RNB). Decouple with 2.2 uF and 0.1 uF capacitors to ground" | 4u7 + 100n |
| pins 8/9/19: in 50 MHz mode XI takes a 50 MHz clock, XO is a no-connect, REF_CLK is a no-connect | XI from the MAC's `ENET_REF_CLK` (`GPIO_B1_10`, ALT6), XO and REF_CLK NC. **No PHY crystal**, which is one fewer BOM line than the i.MX 8M Nano board's RTL8201F |
| pin 32 RST# | driven from `GPIO_AD_B0_09` (GPIO1_IO09) with a 10k pull-up — the same GPIO line the firmware already uses on the EVKB |

The 50 MHz arrangement is the one `~/src/middleware/firmware-imxrt/src/enet.rs` documents and ran on
hardware on 2026-11-13 (PHY found, link up at 100BASE-TX full duplex, DHCP OFFER received): the MAC
drives `ENET_REF_CLK` out (`IOMUXC_GPR1`) and the firmware sets PHY control 2 (register 1Fh) bit 7
for 50 MHz RMII mode.

## Open items

1. **Industrial datasheet not read.** Every DS number above is from IMXRT1060**C**EC; the part is
   `MIMXRT1062CVL5B` and its datasheet is IMXRT1060**I**EC. Section 6 (the ballout) is shared; the
   electrical tables may differ (the one known difference: VDD_SOC_IN max 1.26 V industrial vs
   1.3 V consumer, HDG Table 1 footnote). **Re-read before fabrication.**
2. **No external reset supervisor.** HDG Table 10 #1: *"It's recommended to add the external reset
   IC to the circuit to guarantee POR_B is properly processed during power up/down … the reset IC's
   reset threshold must be higher than 2.6 V, then the whole chip is reset before the internal DCDC
   module reset to guarantee the chip safety during power down."* This board relies on the internal
   POR module instead (DS sec. 4.2.1.1 allows it: *"In the absence of an external reset feeding the
   POR_B input, the internal POR module takes control"*) and brings POR_B out to pad 10 (nRESET) of the Tag-Connect footprint J5.
   A 2.93 V-class SOT-23-3 supervisor is the right part for a board that can brown out on a 24 V
   backplane; it was not added because no JLC basic/preferred candidate was verified. **Fit one
   before production.**
3. **DCDC_PSWITCH below 0.5 V before power-up.** HDG Table 10 #1 note 2 requires it. The 100n
   discharges back through the 10k into DCDC_IN as the rail falls, which is the EVK's own topology,
   but the discharge has not been analysed against a fast 24 V removal. No bleed resistor is fitted.
4. **About 5 uF short of the DCDC's "about 33 uF"** of external capacitance (27.8 uF on
   VDD_SOC_IN). HDG Table 2's per-rail minimum (5 x 0.22 + 4.7 + 22) *is* met; the 33 uF figure is
   in the prose of sec. 3 and includes "all the capacitors used on DCDC_OUT and VDD_SOC_IN". Adding
   one more 22u 0805 beside the package with the other VDD_SOC caps (left side of the decoupling
   band, docs/stackup.md "Decoupling around the BGA") closes it at no new BOM line.
5. **Crystal load capacitance.** 15p is used on both crystals because it is already a BOM line.
   The 24 MHz part is now C70590 (YXC X322524MOB4SI): CL 12 pF, ESR 50 Ohm max, drive 200 uW max
   (YSX321SL datasheet). 2 x 15p plus ~4 pF of stray is 11.5 pF, on target. The
   32.768 kHz part wants about 19p for exactly 32.768 kHz. See the table above.
6. **KSZ8081RNBCA exposed-pad size** is taken from the stock KiCad footprint
   (`QFN-32-1EP_5x5mm_P0.5mm_EP3.1x3.1mm`); the PHY datasheet's package drawing was not checked.
7. **NVCC_PLL and VDD_USB_CAP decoupling values** are not in HDG Table 2. DS sec. 4.2.2 requires an
   external capacitor on every `*_CAP` pin; 220n + 4u7 follows the other LDO outputs in the table.
8. **ALT numbers** come from the SDK's `fsl_iomuxc.h`, not from IMXRT1060RM's IOMUXC chapter
   (docs/pin-data.md gap 5).
9. **BGA land pattern** (0.31 mm NSMD, sized from a conventional 0.30 mm ball; the largest that keeps
   0.10 mm to the 0.40 mm site via, 0.1046 mm) is not a datasheet number (docs/pin-data.md gap 1).
10. **ADC channel numbers** are from NuttX's RT106x pad header, not from an NXP table. Three
    independent sources agree (NuttX, six channels the MCUXpresso SDK examples pin down, and the
    owner's `board-pins` crate) and it affects firmware rather than the netlist -- any
    `GPIO_AD_B1_*` pad is an ADC input on this part -- but the channel *number* per pad has not
    been read out of IMXRT1060RM (docs/field-io.md open item 12).
11. **The ADC is not calibrated and the sample-time setting is not chosen.** DS Table 55's note
    says the accuracy spec is met only with calibration enabled, and the ENOB figures assume
    AVGE=1/AVGS=11. Both are firmware settings this board has never run. The 282 Hz anti-alias
    corner also assumes the 4u7 0402's nominal capacitance; a high-density X5R at 0.5-2.4 V of DC
    bias may be ~30 % low, moving the corner to ~400 Hz. Affects settling time, not accuracy.
