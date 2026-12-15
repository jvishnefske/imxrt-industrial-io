# i.MX RT1062 pin map (MIMXRT1062CVL5B, MAPBGA-196 10 x 10 mm, 0.65 mm pitch)

**Generated** by `tools/pinmap_doc.py` from `design/rt1062_core.py` + `data/rt1062_balls.csv` +
`data/rt1062_pinmux.csv`. Do not edit by hand; run `just pinmap`.
`tests/test_docs.py` fails when this file and the design disagree, and
`tests/test_rt1062.py::test_every_alt_function_in_the_pin_map_is_real` checks every ALT below
against NXP's own IOMUXC table.

Sources: NXP **IMXRT1060CEC** Rev.1 07/2020 (balls, default modes), **MIMXRT105060HDUG** Rev.3
07/2019 (the HDG: decoupling, clocks, JTAG, serial downloader, boot, ROM pinmux), the MCUXpresso
SDK `devices/MIMXRT1062/drivers/fsl_iomuxc.h` (ALT numbers and daisy registers), and
`~/src/middleware/firmware-imxrt` + `board-pins` for the pad choices the firmware already drives.

This is the **draft board pin profile** for `board-pins`: a port of
`board_pins::imxrt::evkb` with this board's logical pins. The RT1062 is pin-compatible with the
RT1052 the crate documents (HDG sec.1), so its pad/GPIO/ALT rules carry over unchanged.


## Debug, console and boot

| signal (net) | ball | pad | ALT / function | note |
|---|---|---|---|---|
| `BOOT_MODE0` | F11 | `GPIO_AD_B0_04` | ALT0 SRC_BOOT_MODE00 | boot mode bit 0 (HDG Fig.4) |
| `BOOT_MODE1` | G14 | `GPIO_AD_B0_05` | ALT0 SRC_BOOT_MODE01 | boot mode bit 1 (HDG Fig.4) |
| `CONSOLE_RXD` | L14 | `GPIO_AD_B0_13` | ALT2 LPUART1_RX | console + ROM serial downloader |
| `CONSOLE_TXD` | K14 | `GPIO_AD_B0_12` | ALT2 LPUART1_TX | console + ROM serial downloader (HDG Table 8) |
| `JTAG_MOD` | F13 | `GPIO_AD_B0_08` | ALT0 JTAG_MOD | 4k7 to GND for normal operation (HDG Table 6 #3) |
| `SWCLK` | F12 | `GPIO_AD_B0_07` | ALT0 JTAG_TCK | SWD clock |
| `SWDIO` | E14 | `GPIO_AD_B0_06` | ALT0 JTAG_TMS | SWD data; RT1060 defaults to SWD (HDG sec.5) |

## Boot flash (FlexSPI A, QSPI NOR)

| signal (net) | ball | pad | ALT / function | note |
|---|---|---|---|---|
| `FLASH_CS_B` | L3 | `GPIO_SD_B1_06` | ALT1 FLEXSPIA_SS0_B | W25Q128JV /CS |
| `FLASH_D0` | P3 | `GPIO_SD_B1_08` | ALT1 FLEXSPIA_DATA00 | IO0 / DI |
| `FLASH_D1` | N4 | `GPIO_SD_B1_09` | ALT1 FLEXSPIA_DATA01 | IO1 / DO |
| `FLASH_D2` | P4 | `GPIO_SD_B1_10` | ALT1 FLEXSPIA_DATA02 | IO2 / /WP |
| `FLASH_D3` | P5 | `GPIO_SD_B1_11` | ALT1 FLEXSPIA_DATA03 | IO3 / /HOLD |
| `FLASH_SCLK` | L4 | `GPIO_SD_B1_07` | ALT1 FLEXSPIA_SCLK | W25Q128JV CLK |

## microSD (USDHC1)

| signal (net) | ball | pad | ALT / function | note |
|---|---|---|---|---|
| `SD_CD_B` | H14 | `GPIO_AD_B0_14` | ALT5 GPIO1_IO14 | microSD card detect, polled GPIO |
| `SD_CLK` | J3 | `GPIO_SD_B0_01` | ALT0 USDHC1_CLK | microSD |
| `SD_CMD` | J4 | `GPIO_SD_B0_00` | ALT0 USDHC1_CMD | microSD |
| `SD_D0` | J1 | `GPIO_SD_B0_02` | ALT0 USDHC1_DATA0 | microSD |
| `SD_D1` | K1 | `GPIO_SD_B0_03` | ALT0 USDHC1_DATA1 | microSD |
| `SD_D2` | H2 | `GPIO_SD_B0_04` | ALT0 USDHC1_DATA2 | microSD |
| `SD_D3` | J2 | `GPIO_SD_B0_05` | ALT0 USDHC1_DATA3 | microSD |

## Ethernet (ENET1, RMII, KSZ8081RNB)

| signal (net) | ball | pad | ALT / function | note |
|---|---|---|---|---|
| `ENET_MDC` | A7 | `GPIO_EMC_40` | ALT4 ENET_MDC | MDIO clock (HDG/EVK pads) |
| `ENET_MDIO` | C7 | `GPIO_EMC_41` | ALT4 ENET_MDIO | MDIO data |
| `PHY_INT_B` | G13 | `GPIO_AD_B0_10` | ALT5 GPIO1_IO10 | KSZ8081 INTRP, GPIO1_IO10 as on the EVKB (FW) |
| `PHY_RST_B` | F14 | `GPIO_AD_B0_09` | ALT5 GPIO1_IO09 | KSZ8081 RST#, GPIO1_IO09 as on the EVKB (FW) |
| `RMII_CRS_DV` | C12 | `GPIO_B1_06` | ALT3 ENET_RX_EN | RMII carrier sense / data valid |
| `RMII_REFCLK` | B13 | `GPIO_B1_10` | ALT6 ENET_REF_CLK | 50 MHz out of the MAC into the PHY's XI (FW) |
| `RMII_RXD0` | E12 | `GPIO_B1_04` | ALT3 ENET_RX_DATA00 | RMII |
| `RMII_RXD1` | D12 | `GPIO_B1_05` | ALT3 ENET_RX_DATA01 | RMII |
| `RMII_RXER` | C13 | `GPIO_B1_11` | ALT3 ENET_RX_ER | RMII receive error |
| `RMII_TXD0` | B12 | `GPIO_B1_07` | ALT3 ENET_TX_DATA00 | RMII |
| `RMII_TXD1` | A12 | `GPIO_B1_08` | ALT3 ENET_TX_DATA01 | RMII |
| `RMII_TXEN` | A13 | `GPIO_B1_09` | ALT3 ENET_TX_EN | RMII |

## Field I/O and backplane

| signal (net) | ball | pad | ALT / function | note |
|---|---|---|---|---|
| `AI0_S` | K10 | `GPIO_AD_B1_07` | ALT5 GPIO1_IO23 | 4-20 mA input 0 shunt tap, ADC1_IN12 |
| `AI10_S` | H13 | `GPIO_AD_B1_08` | ALT5 GPIO1_IO24 | 4-20 mA input 10 shunt tap, ADC1_IN13 |
| `AI11_S` | L13 | `GPIO_AD_B1_10` | ALT5 GPIO1_IO26 | 4-20 mA input 11 shunt tap, ADC1_IN15 |
| `AI12_S` | L12 | `GPIO_AD_B1_04` | ALT5 GPIO1_IO20 | 4-20 mA input 12 shunt tap, ADC1_IN9 |
| `AI13_S` | L11 | `GPIO_AD_B1_02` | ALT5 GPIO1_IO18 | 4-20 mA input 13 shunt tap, ADC1_IN7 |
| `AI14_S` | K11 | `GPIO_AD_B1_01` | ALT5 GPIO1_IO17 | 4-20 mA input 14 shunt tap, ADC1_IN6 |
| `AI15_S` | J13 | `GPIO_AD_B1_11` | ALT5 GPIO1_IO27 | 4-20 mA input 15 shunt tap, ADC2_IN0 |
| `AI1_S` | J11 | `GPIO_AD_B1_00` | ALT5 GPIO1_IO16 | 4-20 mA input 1 shunt tap, ADC1_IN5 |
| `AI2_S` | M12 | `GPIO_AD_B1_03` | ALT5 GPIO1_IO19 | 4-20 mA input 2 shunt tap, ADC1_IN8 |
| `AI3_S` | G12 | `GPIO_AD_B1_14` | ALT5 GPIO1_IO30 | 4-20 mA input 3 shunt tap, ADC2_IN3 |
| `AI4_S` | J14 | `GPIO_AD_B1_15` | ALT5 GPIO1_IO31 | 4-20 mA input 4 shunt tap, ADC2_IN4 |
| `AI5_S` | H11 | `GPIO_AD_B1_13` | ALT5 GPIO1_IO29 | 4-20 mA input 5 shunt tap, ADC2_IN2 |
| `AI6_S` | H12 | `GPIO_AD_B1_12` | ALT5 GPIO1_IO28 | 4-20 mA input 6 shunt tap, ADC2_IN1 |
| `AI7_S` | J12 | `GPIO_AD_B1_06` | ALT5 GPIO1_IO22 | 4-20 mA input 7 shunt tap, ADC1_IN11 |
| `AI8_S` | M13 | `GPIO_AD_B1_09` | ALT5 GPIO1_IO25 | 4-20 mA input 8 shunt tap, ADC1_IN14 |
| `AI9_S` | K12 | `GPIO_AD_B1_05` | ALT5 GPIO1_IO21 | 4-20 mA input 9 shunt tap, ADC1_IN10 |
| `ANDON_G` | C11 | `GPIO_B1_02` | ALT5 GPIO2_IO18 | andon green |
| `ANDON_R` | D7 | `GPIO_B0_00` | ALT5 GPIO2_IO00 | andon red, active low |
| `ANDON_W` | D11 | `GPIO_B1_03` | ALT5 GPIO2_IO19 | andon white / user |
| `ANDON_Y` | E7 | `GPIO_B0_01` | ALT5 GPIO2_IO01 | andon yellow |
| `AO0_PWM` | M14 | `GPIO_AD_B0_00` | ALT0 FLEXPWM2_PWMA03 | 4-20 mA output 0 setpoint, 12-bit PWM |
| `AO1_PWM` | H10 | `GPIO_AD_B0_01` | ALT0 FLEXPWM2_PWMB03 | 4-20 mA output 1 setpoint, 12-bit PWM |
| `AO2_PWM` | D6 | `GPIO_EMC_38` | ALT1 FLEXPWM1_PWMA03 | 4-20 mA output 2 setpoint, 12-bit PWM |
| `AO3_PWM` | B7 | `GPIO_EMC_39` | ALT1 FLEXPWM1_PWMB03 | 4-20 mA output 3 setpoint, 12-bit PWM |
| `AO4_PWM` | C4 | `GPIO_EMC_33` | ALT1 FLEXPWM3_PWMA02 | 4-20 mA output 4 setpoint, 12-bit PWM |
| `AO5_PWM` | D4 | `GPIO_EMC_34` | ALT1 FLEXPWM3_PWMB02 | 4-20 mA output 5 setpoint, 12-bit PWM |
| `BID0` | L5 | `GPIO_SD_B1_00` | ALT5 GPIO3_IO00 | backplane slot ID bit 0 |
| `BID1` | M5 | `GPIO_SD_B1_01` | ALT5 GPIO3_IO01 | backplane slot ID bit 1 |
| `BID2` | M3 | `GPIO_SD_B1_02` | ALT5 GPIO3_IO02 | backplane slot ID bit 2 |
| `CAN1_RX` | D8 | `GPIO_B0_03` | ALT2 FLEXCAN1_RX | field CAN bus 1 receive |
| `CAN1_TX` | E8 | `GPIO_B0_02` | ALT2 FLEXCAN1_TX | field CAN bus 1 transmit (port 1) |
| `CAN2_RX` | G11 | `GPIO_AD_B0_03` | ALT0 FLEXCAN2_RX | field CAN bus 2 receive |
| `CAN2_TX` | M11 | `GPIO_AD_B0_02` | ALT0 FLEXCAN2_TX | field CAN bus 2 transmit (port 2) |
| `DI0_N` | B1 | `GPIO_EMC_15` | ALT5 GPIO4_IO15 | field digital in 0 |
| `DI10_N` | B6 | `GPIO_EMC_14` | ALT5 GPIO4_IO14 | field digital in 10 |
| `DI11_N` | A5 | `GPIO_EMC_16` | ALT5 GPIO4_IO16 | field digital in 11 |
| `DI12_N` | C6 | `GPIO_EMC_30` | ALT5 GPIO4_IO30 | field digital in 12 |
| `DI13_N` | A2 | `GPIO_EMC_27` | ALT5 GPIO4_IO27 | field digital in 13 |
| `DI14_N` | B2 | `GPIO_EMC_18` | ALT5 GPIO4_IO18 | field digital in 14 |
| `DI15_N` | D2 | `GPIO_EMC_25` | ALT5 GPIO4_IO25 | field digital in 15 |
| `DI16_N` | B3 | `GPIO_EMC_26` | ALT5 GPIO4_IO26 | field digital in 16 |
| `DI17_N` | C5 | `GPIO_EMC_31` | ALT5 GPIO4_IO31 | field digital in 17 |
| `DI1_N` | C1 | `GPIO_EMC_21` | ALT5 GPIO4_IO21 | field digital in 1 |
| `DI2_N` | D1 | `GPIO_EMC_28` | ALT5 GPIO4_IO28 | field digital in 2 |
| `DI3_N` | E1 | `GPIO_EMC_29` | ALT5 GPIO4_IO29 | field digital in 3 |
| `DI4_N` | F1 | `GPIO_EMC_22` | ALT5 GPIO4_IO22 | field digital in 4 |
| `DI5_N` | G2 | `GPIO_EMC_23` | ALT5 GPIO4_IO23 | field digital in 5 |
| `DI6_N` | D3 | `GPIO_EMC_24` | ALT5 GPIO4_IO24 | field digital in 6 |
| `DI7_N` | A3 | `GPIO_EMC_20` | ALT5 GPIO4_IO20 | field digital in 7 |
| `DI8_N` | A4 | `GPIO_EMC_17` | ALT5 GPIO4_IO17 | field digital in 8 |
| `DI9_N` | B4 | `GPIO_EMC_19` | ALT5 GPIO4_IO19 | field digital in 9 |
| `DO0_G` | H5 | `GPIO_EMC_06` | ALT5 GPIO4_IO06 | field digital out 0 gate |
| `DO10_G` | F4 | `GPIO_EMC_02` | ALT5 GPIO4_IO02 | field digital out 10 gate |
| `DO11_G` | E3 | `GPIO_EMC_00` | ALT5 GPIO4_IO00 | field digital out 11 gate |
| `DO1_G` | C2 | `GPIO_EMC_09` | ALT5 GPIO4_IO09 | field digital out 1 gate |
| `DO2_G` | G1 | `GPIO_EMC_10` | ALT5 GPIO4_IO10 | field digital out 2 gate |
| `DO3_G` | H4 | `GPIO_EMC_07` | ALT5 GPIO4_IO07 | field digital out 3 gate |
| `DO4_G` | H3 | `GPIO_EMC_08` | ALT5 GPIO4_IO08 | field digital out 4 gate |
| `DO5_G` | A6 | `GPIO_EMC_13` | ALT5 GPIO4_IO13 | field digital out 5 gate |
| `DO6_G` | G5 | `GPIO_EMC_05` | ALT5 GPIO4_IO05 | field digital out 6 gate |
| `DO7_G` | G4 | `GPIO_EMC_03` | ALT5 GPIO4_IO03 | field digital out 7 gate |
| `DO8_G` | F2 | `GPIO_EMC_04` | ALT5 GPIO4_IO04 | field digital out 8 gate |
| `DO9_G` | F3 | `GPIO_EMC_01` | ALT5 GPIO4_IO01 | field digital out 9 gate |
| `QWIIC_SCL` | P2 | `GPIO_SD_B1_04` | ALT2 LPI2C1_SCL | Qwiic I2C clock (J4 pin 4) |
| `QWIIC_SDA` | N3 | `GPIO_SD_B1_05` | ALT2 LPI2C1_SDA | Qwiic I2C data (J4 pin 3) |
| `RS422A_RXD` | B11 | `GPIO_B1_01` | ALT2 LPUART4_RX | RS-422 port A receiver output |
| `RS422A_TXD` | A11 | `GPIO_B1_00` | ALT2 LPUART4_TX | RS-422 port A driver input |
| `RS422B_RXD` | D14 | `GPIO_B1_13` | ALT1 LPUART5_RX | RS-422 port B receiver output |
| `RS422B_TXD` | D13 | `GPIO_B1_12` | ALT1 LPUART5_TX | RS-422 port B driver input |
| `SMBALERT_N` | M4 | `GPIO_SD_B1_03` | ALT5 GPIO3_IO03 | backplane SMBALERT# |
| `SMBCLK` | H1 | `GPIO_EMC_12` | ALT2 LPI2C4_SCL | backplane SMBus clock |
| `SMBDAT` | G3 | `GPIO_EMC_11` | ALT2 LPI2C4_SDA | backplane SMBus data |

## One 3.3 V I/O domain

Every pad bank is at 3.3 V: `NVCC_GPIO` (3.0-3.6 V, DS Table 10) covers AD_B0/AD_B1/B0/B1, and
`NVCC_EMC`, `NVCC_SD0` and `NVCC_SD1` are strapped to their 3.3 V mode. There is no 1.8 V rail on
this board, so nothing is level-translated. That is the single biggest simplification over the
i.MX 8M Nano variant, whose `NVCC_I2C` bank had to stay at 1.8 V for the PMIC and so forced the
3.3 V field bus and the backplane SMBus to be bit-banged on GPIO.

## Non-pad signals

| signal | ball | net | note |
|---|---|---|---|
| XTALI / XTALO | P11 / N11 | `XTAL24_I` / `XTAL24_O` | 24 MHz crystal, 2 x 15p, **2 M bias on XTALI** (HDG Table 4 #2) |
| RTC_XTALI / RTC_XTALO | N9 / P9 | `XTAL32_I` / `XTAL32_O` | 32.768 kHz crystal, 2 x 15p, no bias resistor (bias is on-chip) |
| POR_B | M7 | `POR_B` | 10k to VDD_SNVS_IN (= 3V3) + SWD header pin 4 |
| ONOFF | M6 | `ONOFF` | 10k pull-up + SWD header pin 5 |
| WAKEUP | L6 | `WAKEUP` | 10k pull-up + SWD header pin 6 (GPIO5_IO00 if used as a GPIO) |
| TEST_MODE | K6 | `TEST_MODE` | 4k7 to GND (HDG Table 10 #3 allows float or GND) |
| USB_OTG1_DP / DN | L8 / M8 | `USB_DP_SOC` / `USB_DN_SOC` | straight to USB-C; SRV05-4 ESD array shunts the pair at the receptacle |
| USB_OTG1_VBUS | N6 | `USB_VBUS` | feeds the on-chip LDO_USB directly, 1 uF 10 V (HDG Table 2) |
| USB_OTG1_CHD_B | N12 | NC | charger detect, unused |
| USB_OTG2_DP / DN / VBUS | P7 / N7 / P6 | NC | second USB port unused |
| CCM_CLK1_P / N | N13 / P13 | NC | "internal use only, leave unconnected" (HDG Table 4 #3) |
| GPANAIO | N10 | NC | "reserved for NXP manufacturing, must be a no-connect" (HDG Table 10 #4) |
| PMIC_ON_REQ, PMIC_STBY_REQ | K7, L7 | NC | no external PMIC on this board |
| JTAG_TRSTB (GPIO_AD_B0_11) | G10 | NC | on-chip 47k pull-up; SWD does not use it |

## Rails

| rail | balls | net | decoupling (HDG Table 2) |
|---|---|---|---|
| DCDC_IN, DCDC_IN_Q | L1, L2, K4 | `VDD_3V3` | 3 x 220n + 4u7 + 22u |
| DCDC_LP | M1, M2 | `DCDC_LP` | -> 10 uH -> VDD_SOC |
| DCDC_GND | N1, N2 | `GND` | |
| DCDC_SENSE | J5 | `VDD_SOC` | feedback: the regulated node, not the switch node |
| DCDC_PSWITCH | K3 | `DCDC_PSW` | 10k from VDD_3V3 + 100n to GND = 1.0 ms delay (DS sec. 4.2.1.1) |
| VDD_SOC_IN | F6-F9, G6, G9, H6, H9, J9 | `VDD_SOC` | 5 x 220n + 4u7 + 22u |
| VDD_HIGH_IN | P12 | `VDD_3V3` | 220n + 4u7 |
| VDD_SNVS_IN | M9 | `VDD_3V3` | 220n (shorted to VDD_HIGH_IN: no coin cell) |
| VDDA_ADC_3P3 | N14 | `VDD_3V3` | 220n + 1u next to the ball |
| NVCC_EMC | E6, F5 | `VDD_3V3` | 2 x 100n + 4u7 |
| NVCC_GPIO | E9, F10, J10 | `VDD_3V3` | 3 x 100n + 4u7 |
| NVCC_SD0 | J6 | `VDD_3V3` | 100n + 4u7 |
| NVCC_SD1 | K5 | `VDD_3V3` | 100n + 4u7 |
| VDD_HIGH_CAP | P8 | `VDD_HIGH_CAP` | 220n + 4u7; **LDO_2P5 output, never drive it** |
| VDD_SNVS_CAP | M10 | `VDD_SNVS_CAP` | 220n + 4u7, low ESR, no load |
| VDD_USB_CAP | K8 | `VDD_USB_CAP` | 220n + 4u7; LDO_USB 3.0 V output |
| NVCC_PLL | P10 | `NVCC_PLL` | 220n + 4u7; LDO_1P1 1.1 V output |
| VSS, NGND_KEL0 | 19 + K9 | `GND` | |

`VDD_USB_CAP` and `NVCC_PLL` are **not** in HDG Table 2; DS sec. 4.2.2 still requires an external
capacitor on every `*_CAP` pin, so they follow the other LDO outputs. Marked unverified in design.md.

## Boot configuration

`BOOT_MODE[1:0]` = `GPIO_AD_B0_04` / `GPIO_AD_B0_05`, strapped `0b10` = internal boot
(10k to GND / 4k7 to 3V3; HDG Table 9 #2 prefers 4k7 over 10k in high-noise environments). A DNP
0 R to GND on `BOOT_MODE1` turns it into `0b00` (boot from fuses) without a rework.

`BT_CFG[11:0]` = `GPIO_B0_04` .. `GPIO_B0_15`, all 10k to GND (HDG Figure 4), i.e.
`BOOT_CFG1 = BOOT_CFG2 = 0x00` -> FlexSPI serial NOR on the A port. These pads default to "Keeper"
at reset (DS Table 83), so they cannot be left floating. The ROM then reads the 512-byte Flash
Configuration Block from the device and reconfigures the FlexSPI controller from it (HDG Table 11
note), so the straps only name the boot device, not the flash's timing.

Serial download: `BOOT_MODE` = `0b01`, over USB OTG1 (HID) or LPUART1. LPUART1 TX/RX carry 10k
pull-ups so an open console port cannot trigger a false UART download (HDG Table 8 #1).

## What is reserved and why

| ball | pad | reserved for |
|---|---|---|
| E4 | `GPIO_EMC_37` | FLEXCAN3_RX (ALT9, CAN-FD) |
| C3 | `GPIO_EMC_36` | FLEXCAN3_TX (ALT9, CAN-FD) |

The field-I/O rework on the `industrial-io` branch adds an external SPI CAN
controller and an I2C ADC because the i.MX 8M Nano had neither. This part has three
FlexCANs (CAN3 is CAN-FD) and two 12-bit ADCs, so when that work merges those
externals can move onto these pads. `FLEXCAN1/2` and the eight `ADC1_IN*` pads are
left unconnected and no other function may claim them
(`tests/test_rt1062.py::test_reserved_pads_keep_flexcan_and_eight_adc_channels`).
The FlexCAN pads are all in the EMC bank, in the same corner of the package as the
field digital I/O, so they fan out towards the field-I/O area of the board.

## Spare pads

6 of the 124 IOMUXC pads are unused and unconnected:

| bank | spare pads |
|---|---|
| EMC | `GPIO_EMC_32` (D5), `GPIO_EMC_35` (E5) |
| AD_B0 | `GPIO_AD_B0_11` (G10), `GPIO_AD_B0_15` (L10) |
| B1 | `GPIO_B1_14` (C14), `GPIO_B1_15` (B14) |

## Known gaps

1. `USDHC1_CD_B` exists only on `GPIO_SD_B1_12`, which the 196-ball package does not have, so card
   detect is a **polled GPIO** (`GPIO_AD_B0_14` / GPIO1_IO14) rather than the USDHC's own input.
2. **No SWO.** Trace output would need `JTAG_TDO` = `GPIO_AD_B0_10`, which carries `PHY_INT_B` so
   that the firmware's EVKB pad choices port unchanged. SWD (SWDIO/SWCLK) is unaffected.
3. **No 1.8 V SD mode**, so no UHS-I: `NVCC_SD0` is fixed at 3.3 V and `USDHC1_VSELECT` is not
   wired. 3.3 V SD/SDHC speeds only.
4. ADC channel numbers in the reserved table follow the RT105x pad rule documented in
   `board-pins` (`GPIO_AD_B1_11` = ADC1_IN0, `GPIO_AD_B1_n` = ADC1_IN(5+n) for n <= 10, so
   `GPIO_AD_B1_12`..`15` = IN1..IN4). Only IN0, IN5, IN6, IN9, IN10 and IN15 are confirmed from
   MCUXpresso SDK examples; the rest are **rule-derived, not read from a primary NXP table**.
5. The ALT numbers here come from the SDK's `fsl_iomuxc.h`, not from the reference manual's IOMUXC
   chapter. They agree with the HDG's own ROM pinmux table (Table 11) wherever the two overlap.

