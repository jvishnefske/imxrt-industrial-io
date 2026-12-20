#!/usr/bin/env python3
"""Processor core of the RT1062 variant: the MCU, its rails, clocks, boot straps, debug, boot
flash, microSD, USB device and Ethernet PHY.

This module is deliberately separate from `design/imx8nano.py`, which keeps the backplane,
power-input, andon and field-I/O sections. The field-I/O branch (`industrial-io`) edits those
sections; keeping everything processor-specific here means the two sets of changes do not touch
the same lines. `build(ctx)` is handed the helpers of the board script (`add`, `cap`, `res`,
`ic`, `place`, the BOM key map `K`) and adds parts to the shared list.

The pin map lives in `PINMAP` below and is published as docs/rt1062-pinmap.md. Net names that
the field-I/O section consumes (`DO0_G`, `DI0`, `ANDON_R`, `BID0`, `SMBCLK`,
`RS422A_TXD`, ...) are fixed strings, so re-mapping a pad never reaches that code.

Sources, all primary unless marked:
  DS   NXP IMXRT1060CEC Rev.1 07/2020 (ball map, rails, special signals)
  HDG  NXP MIMXRT105060HDUG Rev.3 07/2019 (decoupling Table 2, clocks Table 4, JTAG Tables 5/6,
       serial downloader Table 8, boot Table 9, reset Table 10, ROM pinmux Table 11)
  MUX  NXP MCUXpresso SDK devices/MIMXRT1062/drivers/fsl_iomuxc.h -> data/rt1062_pinmux.csv
  PHY  Micrel/Microchip KSZ8081MNX/KSZ8081RNB Rev.1.4 19-Aug-2015 (pin + strapping tables)
  FW   ~/src/middleware/firmware-imxrt + board-pins (the firmware this board must run)
"""

import fieldmap

# ------------------------------------------------------- field I/O channel counts
# These live here, with the pad allocation, because PINMAP below has to size itself from them and
# because one of the three limits is a pin limit. Measured limits, not aspirations:
#   * area  -- 11 of the 12 ports populate at 83.5 % of F.Cu; every allocation that reaches the
#              12th port makes the placer fail (docs/field-io.md "What fits in 100 x 100").
#   * pads  -- N_AI is capped at 16 by the silicon: GPIO_AD_B1_00..15 are the only ADC-capable
#              pads this board can spare (ADC1_IN1..IN4 live on GPIO_AD_B0_12..15, which carry the
#              LPUART1 console and the microSD card detect).
#   * 24 V  -- N_DO x DO_CHANNEL_A has to fit the backplane's six 24 V contacts
#              (docs/backplane.md "Current budget at 24 V"), which is what sets the published
#              0.3 A per channel rather than any FET limit.
# The six 4-20 mA OUTPUTS are filtered PWM into an LM2904 loop driver (docs/field-io.md "4-20 mA
# outputs"): the MCP4728 DAC and the TLV9302 they had were two JLC extended lines, and the DAC has no
# basic or preferred equivalent at all, so the setpoint comes straight from six FlexPWM pads.
N_DO, N_DI, N_AI, N_AO, N_CAN = 12, 18, 16, 6, 2

# ------------------------------------------------------- field digital I/O pads
# Both directions live entirely in the EMC bank, i.e. entirely in GPIO4, so each direction is one
# masked access to one 32-bit GPIO4 register no matter how the bits fall. GPIO_EMC_11/12 sit in the
# middle of the bank carrying the backplane SMBus -- LPI2C4 has no other pads on this package
# except GPIO_AD_B0_12/13, which the boot ROM owns for the serial downloader -- so a single
# contiguous 12-bit field and a single contiguous 18-bit field cannot both be had. The 18 inputs
# get the contiguous one:
#   DO0..11  = GPIO4_IO[10:0] + IO13   (mask 0x000027FF)
#   DI0..17  = GPIO4_IO[31:14]         (mask 0xFFFFC000, contiguous)
#
# Which pad of each set carries which channel is then `fieldmap.assign`'s answer, not the index
# order: a channel's copper runs from its ball to its J7 port contact, so the two are matched by
# the distance between them (design/fieldmap.py). The MASKS above are unchanged by that -- it is a
# permutation inside each set -- but the bit position of a given channel is no longer its index,
# so firmware reads the channel order out of docs/rt1062-pinmap.md rather than assuming it.
DO_PADS = fieldmap.assign("DO", [f"GPIO_EMC_{i:02d}" for i in range(11)] + ["GPIO_EMC_13"])
DI_PADS = fieldmap.assign("DI", [f"GPIO_EMC_{i}" for i in range(14, 32)])

# ------------------------------------------------------- 4-20 mA output setpoints: FlexPWM pads
# One PWM pad per output, 12-bit at 36.6 kHz (150 MHz IPG clock / 4096), then a two-pole RC filter
# (design/ao_pwm.py). Each A/B pair is one FlexPWM submodule, so the two channels of a pair share a
# counter and the three pairs are independent timebases: FLEXPWM3 module 2 (A2/B2), FLEXPWM1
# module 3 and FLEXPWM2 module 3. These are the only six PWM-capable pads the pin map leaves free
# (GPIO_AD_B0_11 is JTAG_TRSTB and shares FLEXPWM1_PWMB03 with GPIO_EMC_39; GPIO_B1_14/15 are
# FLEXPWM4 A2/A3 but are neither a pair nor free of the XBAR inputs the BGA's escape needs, and
# LPI2C1's SD_B1 pair went to the Qwiic bus). Which pad drives which port contact is
# `fieldmap.assign`'s answer, like the other groups.
AO_PWM = {  # pad -> (ALT number, function)
    "GPIO_EMC_33": (1, "FLEXPWM3_PWMA02"),
    "GPIO_EMC_34": (1, "FLEXPWM3_PWMB02"),
    "GPIO_EMC_38": (1, "FLEXPWM1_PWMA03"),
    "GPIO_EMC_39": (1, "FLEXPWM1_PWMB03"),
    "GPIO_AD_B0_00": (0, "FLEXPWM2_PWMA03"),
    "GPIO_AD_B0_01": (0, "FLEXPWM2_PWMB03"),
}
AO_PADS = fieldmap.assign("AO", list(AO_PWM))

# ------------------------------------------------------- on-chip ADC inputs
# (pad, ALT5 GPIO name, which ADC channel it is). An ADC input on this part is NOT an IOMUXC ALT
# function: the pad is muxed to its plain GPIO (ALT5) and the analog path is always present, which
# is what NXP's own SDK `driver_examples/adc/polling/pin_mux.c` does and what the ALT column below
# records. The channel number in the third field is documentation for firmware.
#
# Channel assignment, from NuttX `arch/arm/src/imxrt/hardware/rt106x/imxrt106x_pinmux.h` (the RT106x
# header, i.e. this exact family) cross-checked against the six channels the MCUXpresso SDK examples
# pin down and against `~/src/middleware/board-pins/src/imxrt/evkb.rs`:
#
#   ADC1: IN0 = GPIO_AD_B1_11,  IN1..IN4  = GPIO_AD_B0_12..15,  IN5..IN15 = GPIO_AD_B1_00..10
#   ADC2: IN0..IN4 = GPIO_AD_B1_11..15,                         IN5..IN15 = GPIO_AD_B1_00..10
#
# This CORRECTS what docs/rt1062-pinmap.md used to assert. The old entry extrapolated the
# "GPIO_AD_B1_n = ADC1_IN(5+n)" rule past n = 11 and called GPIO_AD_B1_12..15 "ADC1_IN1..IN4"; they
# are ADC2_IN1..IN4.
#
# All sixteen GPIO_AD_B1 pads are used, which is every ADC input this board can spare: ADC1's
# IN1..IN4 are on GPIO_AD_B0_12..15, and the board spends three of those on the LPUART1 console
# (the boot ROM owns it) and the microSD card detect. A channel number exists on both instances,
# so what has to be unique is the (instance, channel) pair, and the only split that gets sixteen
# distinct pairs out of these sixteen pads is ADC1 on the low eleven (IN5..IN15) and ADC2 on the
# high five (IN0..IN4). Both instances are the same converter on the one VDDA_ADC_3P3 ball, so
# using two costs nothing and buys two sequencers that can run concurrently.
#
# The ORDER of the list is `fieldmap.assign`'s, i.e. each channel sits on the ADC pad nearest the
# J7 contact it reads, not on the pad with the matching index. The three fields travel together, so
# the (instance, channel) a given AIn reads changes with the permutation and stays unique.
ADC_PADS = fieldmap.assign(
    "AI",
    (
        [(f"GPIO_AD_B1_{i:02d}", f"GPIO1_IO{16 + i}", f"ADC1_IN{5 + i}") for i in range(11)]
        + [(f"GPIO_AD_B1_{11 + i}", f"GPIO1_IO{27 + i}", f"ADC2_IN{i}") for i in range(5)]
    ),
    key=lambda t: t[0],
)

# ---------------------------------------------------------------- pin map
# pad -> (net, "ALTn function", why). ALT numbers are checked against data/rt1062_pinmux.csv by
# tests/test_rt1062.py, so a wrong ALT here is a test failure, not a fabrication surprise.
PINMAP = {
    # --- debug and boot (HDG Tables 5/6/9/11) ---
    "GPIO_AD_B0_04": ("BOOT_MODE0", "ALT0 SRC_BOOT_MODE00", "boot mode bit 0 (HDG Fig.4)"),
    "GPIO_AD_B0_05": ("BOOT_MODE1", "ALT0 SRC_BOOT_MODE01", "boot mode bit 1 (HDG Fig.4)"),
    "GPIO_AD_B0_06": ("SWDIO", "ALT0 JTAG_TMS", "SWD data; RT1060 defaults to SWD (HDG sec.5)"),
    "GPIO_AD_B0_07": ("SWCLK", "ALT0 JTAG_TCK", "SWD clock"),
    "GPIO_AD_B0_08": ("JTAG_MOD", "ALT0 JTAG_MOD", "4k7 to GND for normal operation (HDG Table 6 #3)"),
    "GPIO_AD_B0_12": ("CONSOLE_TXD", "ALT2 LPUART1_TX", "console + ROM serial downloader (HDG Table 8)"),
    "GPIO_AD_B0_13": ("CONSOLE_RXD", "ALT2 LPUART1_RX", "console + ROM serial downloader"),
    # --- Ethernet: pads chosen to match the MIMXRT1050-EVKB so the firmware's board profile ports ---
    "GPIO_AD_B0_09": ("PHY_RST_B", "ALT5 GPIO1_IO09", "KSZ8081 RST#, GPIO1_IO09 as on the EVKB (FW)"),
    "GPIO_AD_B0_10": ("PHY_INT_B", "ALT5 GPIO1_IO10", "KSZ8081 INTRP, GPIO1_IO10 as on the EVKB (FW)"),
    "GPIO_EMC_40": ("ENET_MDC", "ALT4 ENET_MDC", "MDIO clock (HDG/EVK pads)"),
    "GPIO_EMC_41": ("ENET_MDIO", "ALT4 ENET_MDIO", "MDIO data"),
    "GPIO_B1_04": ("RMII_RXD0", "ALT3 ENET_RX_DATA00", "RMII"),
    "GPIO_B1_05": ("RMII_RXD1", "ALT3 ENET_RX_DATA01", "RMII"),
    "GPIO_B1_06": ("RMII_CRS_DV", "ALT3 ENET_RX_EN", "RMII carrier sense / data valid"),
    "GPIO_B1_07": ("RMII_TXD0", "ALT3 ENET_TX_DATA00", "RMII"),
    "GPIO_B1_08": ("RMII_TXD1", "ALT3 ENET_TX_DATA01", "RMII"),
    "GPIO_B1_09": ("RMII_TXEN", "ALT3 ENET_TX_EN", "RMII"),
    "GPIO_B1_10": ("RMII_REFCLK", "ALT6 ENET_REF_CLK", "50 MHz out of the MAC into the PHY's XI (FW)"),
    "GPIO_B1_11": ("RMII_RXER", "ALT3 ENET_RX_ER", "RMII receive error"),
    # --- FlexSPI A: QSPI NOR boot flash (HDG Table 11, primary FlexSPI NOR pinout) ---
    "GPIO_SD_B1_06": ("FLASH_CS_B", "ALT1 FLEXSPIA_SS0_B", "W25Q128JV /CS"),
    "GPIO_SD_B1_07": ("FLASH_SCLK", "ALT1 FLEXSPIA_SCLK", "W25Q128JV CLK"),
    "GPIO_SD_B1_08": ("FLASH_D0", "ALT1 FLEXSPIA_DATA00", "IO0 / DI"),
    "GPIO_SD_B1_09": ("FLASH_D1", "ALT1 FLEXSPIA_DATA01", "IO1 / DO"),
    "GPIO_SD_B1_10": ("FLASH_D2", "ALT1 FLEXSPIA_DATA02", "IO2 / /WP"),
    "GPIO_SD_B1_11": ("FLASH_D3", "ALT1 FLEXSPIA_DATA03", "IO3 / /HOLD"),
    # --- microSD on USDHC1 (HDG Table 11) ---
    "GPIO_SD_B0_00": ("SD_CMD", "ALT0 USDHC1_CMD", "microSD"),
    "GPIO_SD_B0_01": ("SD_CLK", "ALT0 USDHC1_CLK", "microSD"),
    "GPIO_SD_B0_02": ("SD_D0", "ALT0 USDHC1_DATA0", "microSD"),
    "GPIO_SD_B0_03": ("SD_D1", "ALT0 USDHC1_DATA1", "microSD"),
    "GPIO_SD_B0_04": ("SD_D2", "ALT0 USDHC1_DATA2", "microSD"),
    "GPIO_SD_B0_05": ("SD_D3", "ALT0 USDHC1_DATA3", "microSD"),
    # USDHC1_CD_B has only one pad on this package (GPIO_SD_B1_12), which the 196-ball part does
    # not have, so card detect is a polled GPIO (docs/rt1062-pinmap.md).
    "GPIO_AD_B0_14": ("SD_CD_B", "ALT5 GPIO1_IO14", "microSD card detect, polled GPIO"),
    # --- field digital I/O: the whole EMC bank except the SMBus pair, the spare tail and MDIO ---
    **{
        pad: (f"DO{i}_G", f"ALT5 GPIO4_IO{pad[9:]}", f"field digital out {i} gate")
        for i, pad in enumerate(DO_PADS)
    },
    # _N: the 74HC14 Schmitt front end inverts, so a closed field contact reads 0 (docs/field-io.md)
    **{
        pad: (f"DI{i}_N", f"ALT5 GPIO4_IO{pad[9:]}", f"field digital in {i}") for i, pad in enumerate(DI_PADS)
    },
    # Backplane SMBus on native LPI2C4. These are the only LPI2C4 pads this board can use -- the
    # alternates are GPIO_AD_B0_12/13, which the boot ROM owns -- so they are also the reason the
    # digital-output field is split (see DO_PADS above).
    "GPIO_EMC_12": ("SMBCLK", "ALT2 LPI2C4_SCL", "backplane SMBus clock"),
    "GPIO_EMC_11": ("SMBDAT", "ALT2 LPI2C4_SDA", "backplane SMBus data"),
    # --- everything the digital channels pushed out of the EMC bank ---
    # Qwiic / STEMMA QT connector J4 on LPI2C1, on the GPIO_SD_B1 alternates (GPIO_AD_B1_00/01, the
    # other LPI2C1 pads, are ADC inputs). The 4-20 mA outputs are filtered PWM, so no I2C bus runs
    # to the field: this one is the user-facing bus and the backplane SMBus (LPI2C4) is separate.
    "GPIO_SD_B1_04": ("QWIIC_SCL", "ALT2 LPI2C1_SCL", "Qwiic I2C clock (J4 pin 4)"),
    "GPIO_SD_B1_05": ("QWIIC_SDA", "ALT2 LPI2C1_SDA", "Qwiic I2C data (J4 pin 3)"),
    # RS-422 moves from LPUART3/LPUART2 (both on GPIO_AD_B1) to LPUART4/LPUART5 on GPIO_B1 spares.
    # LPUART2's only alternates are GPIO_SD_B1_10/11, which are FlexSPI data lines, so it could not
    # have stayed; the net names say what the pair does, so this does not reach the field-I/O code.
    "GPIO_B1_00": ("RS422A_TXD", "ALT2 LPUART4_TX", "RS-422 port A driver input"),
    "GPIO_B1_01": ("RS422A_RXD", "ALT2 LPUART4_RX", "RS-422 port A receiver output"),
    "GPIO_B1_12": ("RS422B_TXD", "ALT1 LPUART5_TX", "RS-422 port B driver input"),
    "GPIO_B1_13": ("RS422B_RXD", "ALT1 LPUART5_RX", "RS-422 port B receiver output"),
    # andon stack and the slot ID, active low, on GPIO2 and GPIO3 spares
    "GPIO_B0_00": ("ANDON_R", "ALT5 GPIO2_IO00", "andon red, active low"),
    "GPIO_B0_01": ("ANDON_Y", "ALT5 GPIO2_IO01", "andon yellow"),
    "GPIO_B1_02": ("ANDON_G", "ALT5 GPIO2_IO18", "andon green"),
    "GPIO_B1_03": ("ANDON_W", "ALT5 GPIO2_IO19", "andon white / user"),
    "GPIO_SD_B1_00": ("BID0", "ALT5 GPIO3_IO00", "backplane slot ID bit 0"),
    "GPIO_SD_B1_01": ("BID1", "ALT5 GPIO3_IO01", "backplane slot ID bit 1"),
    "GPIO_SD_B1_02": ("BID2", "ALT5 GPIO3_IO02", "backplane slot ID bit 2"),
    "GPIO_SD_B1_03": ("SMBALERT_N", "ALT5 GPIO3_IO03", "backplane SMBALERT#"),
    # --- CAN: the two field buses are native FlexCAN, straight into the transceivers ---
    # FlexCAN1/2 were reserved on GPIO_EMC_17/18 and 09/10 through the field-I/O merge and wired
    # there first; the digital-channel expansion took the whole EMC bank, so both buses moved to
    # their GPIO_B0 / GPIO_AD_B0 alternates. FlexCAN3 (GPIO_EMC_36/37, ALT9) is the CAN-FD-capable
    # instance and stays reserved: nothing on the card needs a third bus, and a CAN-FD build would
    # move a bus to it rather than add one.
    "GPIO_B0_02": ("CAN1_TX", "ALT2 FLEXCAN1_TX", "field CAN bus 1 transmit (port 1)"),
    "GPIO_B0_03": ("CAN1_RX", "ALT2 FLEXCAN1_RX", "field CAN bus 1 receive"),
    "GPIO_AD_B0_02": ("CAN2_TX", "ALT0 FLEXCAN2_TX", "field CAN bus 2 transmit (port 2)"),
    "GPIO_AD_B0_03": ("CAN2_RX", "ALT0 FLEXCAN2_RX", "field CAN bus 2 receive"),
    # --- 4-20 mA outputs: one FlexPWM pad each, filtered to the loop driver's setpoint ---
    **{
        pad: (
            f"AO{i}_PWM",
            f"ALT{AO_PWM[pad][0]} {AO_PWM[pad][1]}",
            f"4-20 mA output {i} setpoint, 12-bit PWM",
        )
        for i, pad in enumerate(AO_PADS)
    },
    # --- 4-20 mA inputs on the on-chip 12-bit ADCs (ADC_PADS above) ---
    **{
        pad: (f"AI{i}_S", f"ALT5 {gpio}", f"4-20 mA input {i} shunt tap, {ch}")
        for i, (pad, gpio, ch) in enumerate(ADC_PADS[:N_AI])
    },
}

# Boot configuration straps BT_CFG[11:0] = GPIO_B0_04..15 (HDG Figure 4). All pulled low, i.e.
# BOOT_CFG1 = BOOT_CFG2 = 0x00 -> FlexSPI serial NOR. The ROM then reads the 512-byte Flash
# Configuration Block from the FlexSPI A port and reconfigures itself from it (HDG Table 11 note),
# so the straps only have to name the boot device, not the flash's timing.
BT_CFG_PADS = [f"GPIO_B0_{4 + i:02d}" for i in range(12)]

# Pads deliberately left unconnected. Both sets of pads the fork reserved through the field-I/O
# merge have now been spent on the peripherals they were held for -- FlexCAN1/2 on the CAN
# transceivers, GPIO_AD_B1_08..15 on the 4-20 mA inputs -- so what is left is genuine spare
# capacity. Nothing else may use any of it.
RESERVED = {
    # the one CAN-FD-capable FlexCAN instance; FlexCAN1/2 are classic CAN only
    "GPIO_EMC_36": "FLEXCAN3_TX (ALT9, CAN-FD)",
    "GPIO_EMC_37": "FLEXCAN3_RX (ALT9, CAN-FD)",
}

# Supply balls -> board net. Everything the board drives is 3.3 V: this part has one GPIO voltage
# domain (NVCC_GPIO 3.0-3.6 V, DS Table 10) and the EMC/SD banks are set to their 3.3 V mode, so
# there is no 1.8 V rail anywhere and no level translation (contrast the i.MX 8M Nano's
# NVCC_I2C = 1.8 V, which forced bit-banged 3.3 V buses).
POWER_NET = {
    "DCDC_IN": "VDD_3V3",
    "DCDC_IN_Q": "VDD_3V3",
    "VDD_HIGH_IN": "VDD_3V3",
    "VDD_SNVS_IN": "VDD_3V3",
    "VDDA_ADC_3P3": "VDD_3V3",
    "NVCC_EMC": "VDD_3V3",
    "NVCC_GPIO": "VDD_3V3",
    "NVCC_SD0": "VDD_3V3",
    "NVCC_SD1": "VDD_3V3",
    "VDD_SOC_IN": "VDD_SOC",
    "DCDC_LP": "DCDC_LP",
    "DCDC_SENSE": "VDD_SOC",
    "DCDC_PSWITCH": "DCDC_PSW",
    # on-chip LDO outputs: decoupling only, never driven (DS sec. 4.2.2)
    "VDD_HIGH_CAP": "VDD_HIGH_CAP",
    "VDD_SNVS_CAP": "VDD_SNVS_CAP",
    "VDD_USB_CAP": "VDD_USB_CAP",
    "NVCC_PLL": "NVCC_PLL",
    # grounds
    "VSS": "GND",
    "DCDC_GND": "GND",
    "NGND_KEL0": "GND",
}

# Non-pad signals.
SIGNAL_NET = {
    "XTALI": "XTAL24_I",
    "XTALO": "XTAL24_O",
    "RTC_XTALI": "XTAL32_I",
    "RTC_XTALO": "XTAL32_O",
    "POR_B": "POR_B",
    "ONOFF": "ONOFF",
    "WAKEUP": "WAKEUP",
    "TEST_MODE": "TEST_MODE",
    "USB_OTG1_DP": "USB_DP_SOC",
    "USB_OTG1_DN": "USB_DN_SOC",
    "USB_OTG1_VBUS": "USB_VBUS",
}
# Must stay unconnected: DS Table 3 / HDG Table 10 #3-#5.
NC_SIGNALS = (
    "GPANAIO",
    "CCM_CLK1_P",
    "CCM_CLK1_N",
    "USB_OTG1_CHD_B",
    "USB_OTG2_DP",
    "USB_OTG2_DN",
    "USB_OTG2_VBUS",
    "PMIC_ON_REQ",
    "PMIC_STBY_REQ",
    "JTAG_TRSTB",
)

# HDG Table 2 "Power supply decoupling recommendations" (min qty). 0.22 uF and 4.7 uF in 0402 as
# the table's footnotes require; 22 uF in 0805 (the table allows 0603/0805/1206).
DECOUPLE = [
    ("VDD_SOC", [("220n", 5), ("4u7", 1), ("22u/25V", 1)], "VDD_SOC_IN, balls F6-F9/G6/G9/H6/H9/J9"),
    ("VDD_3V3", [("220n", 3), ("4u7", 1), ("22u/25V", 1)], "DCDC_IN, balls L1/L2 and K4"),
    ("VDD_3V3", [("220n", 1), ("4u7", 1)], "VDD_HIGH_IN, ball P12"),
    ("VDD_3V3", [("220n", 1)], "VDD_SNVS_IN, ball M9"),
    ("VDD_3V3", [("220n", 1), ("1u", 1)], "VDDA_ADC_3P3, ball N14"),
    ("VDD_3V3", [("100n", 1), ("4u7", 1)], "NVCC_SD0, ball J6"),
    ("VDD_3V3", [("100n", 1), ("4u7", 1)], "NVCC_SD1, ball K5"),
    ("VDD_3V3", [("100n", 2), ("4u7", 1)], "NVCC_EMC, balls F5 and E6"),
    ("VDD_3V3", [("100n", 3), ("4u7", 1)], "NVCC_GPIO, balls E9/F10/J10"),
    ("VDD_HIGH_CAP", [("220n", 1), ("4u7", 1)], "LDO_2P5 output, ball P8"),
    ("VDD_SNVS_CAP", [("220n", 1), ("4u7", 1)], "SNVS LDO output, ball M10 (low ESR, no load)"),
    # Not in HDG Table 2: the two remaining *_CAP/internal rails. DS sec. 4.2.2 still requires an
    # external capacitor on every *_CAP pin; values follow the other LDO outputs. [UNVERIFIED]
    ("VDD_USB_CAP", [("220n", 1), ("4u7", 1)], "LDO_USB 3.0 V output, ball K8 [not in HDG Table 2]"),
    ("NVCC_PLL", [("220n", 1), ("4u7", 1)], "LDO_1P1 1.1 V output, ball P10 [not in HDG Table 2]"),
]


def build(ctx):
    """Add the processor core to the design. `ctx` is the board script's helper namespace."""
    add, cap, res, ic, place, K = ctx.add, ctx.cap, ctx.res, ctx.ic, ctx.place, ctx.K
    testpad = ctx.testpad
    rows = ctx.mcu_rows

    # =============================================================== MCU
    nets, unmapped = {}, []
    for r in rows:
        name = r["name"]
        if name in POWER_NET:
            nets[r["ball"]] = POWER_NET[name]
        elif name in SIGNAL_NET:
            nets[r["ball"]] = SIGNAL_NET[name]
        elif name in NC_SIGNALS:
            nets[r["ball"]] = "NC"
        elif name in PINMAP:
            nets[r["ball"]] = PINMAP[name][0]
        elif name in BT_CFG_PADS:
            nets[r["ball"]] = f"BT_CFG{BT_CFG_PADS.index(name)}"
        elif name in RESERVED or name.startswith("GPIO_"):
            nets[r["ball"]] = "NC"  # spare pad, or reserved for the field-I/O merge
        else:
            unmapped.append(name)
            nets[r["ball"]] = "NC"
    assert not unmapped, unmapped

    mcu = add(K["mcu"], "U1", ctx.mcu_sym.name, nets, (0, 0), MPN="MIMXRT1062CVL5B")
    mcu.unit_pos = {i + 1: (60 + 70 * (i % 4), 80 + 150 * (i // 4)) for i in range(len(ctx.mcu_sym.units))}

    # =============================================================== decoupling (HDG Table 2)
    y = 40
    for net, caps, _why in DECOUPLE:
        ctx.row(net, caps, 400, y)
        y += 16

    # =============================================================== internal DCDC (HDG sec.3)
    # DCDC_IN 3.3 V -> DCDC_LP -> 10 uH -> VDD_SOC (~1.15 V at 528 MHz, DS Table 10).
    # HDG: external inductor 4.7-10 uH, Isat > 1 A, ESR < 0.2 ohm; total external buck capacitance
    # about 33 uF across DCDC_LP and VDD_SOC_IN (we have 22u + 4u7 + 5 x 220n = 27.8 uF on VDD_SOC
    # plus the DCDC_IN group -- see docs/hdg-verification.md).
    DX, DY = 400, y + 10
    ctx.inductor(K["ind"], "DCDC_LP", "VDD_SOC", (DX, DY))
    # DCDC_PSWITCH must rise at least 1 ms after DCDC_IN is stable, and DCDC_IN must reach 3.0 V
    # within 0.2 x RC (DS sec. 4.2.1.1). 10k x 100n = 1.0 ms, so DCDC_IN has 200 us to come up --
    # the TPS5430 start-up is far faster than that (docs/hdg-verification.md).
    res("10k", "VDD_3V3", "DCDC_PSW", (DX + 20, DY))
    cap("DCDC_PSW", "100n", (DX + 32, DY))

    # =============================================================== clocks (HDG Table 4)
    CX, CY = 400, DY + 24
    x4 = ic("Crystal_4P", "Y", ["1|1:passive", "2|2:passive", "3|3:passive", "4|4:passive"])
    place(
        K["x24"], "Y1", "Crystal_4P", x4, {"1": "XTAL24_I", "2": "GND", "3": "XTAL24_O", "4": "GND"}, (CX, CY)
    )
    cap("XTAL24_I", "15p", (CX + 20, CY))
    cap("XTAL24_O", "15p", (CX + 32, CY))
    # HDG Table 4 #2: bias XTALI with 2.2 M to GND, mounted close to the ball. 2 M is the nearest
    # value in the imx6 basic set; this sets start-up time, not frequency.
    res("2M", "XTAL24_I", "GND", (CX + 44, CY))
    x2 = ic("Crystal_2P", "Y", ["1|1:passive", "2|2:passive"])
    place(K["x32"], "Y2", "Crystal_2P", x2, {"1": "XTAL32_I", "2": "XTAL32_O"}, (CX + 70, CY))
    cap("XTAL32_I", "15p", (CX + 90, CY))
    cap("XTAL32_O", "15p", (CX + 102, CY))

    # =============================================================== reset, ONOFF, WAKEUP
    RX, RY = 400, CY + 24
    # POR_B has an on-chip 100 k pull-up into the SNVS domain; HDG Table 10 #1 says an external
    # pull-up must go to VDD_SNVS_IN, which is VDD_3V3 here, or it leaks in SNVS mode.
    res("10k", "POR_B", "VDD_3V3", (RX, RY))
    res("10k", "ONOFF", "VDD_3V3", (RX + 12, RY))  # on-chip pull-up too; series R per HDG #2
    res("10k", "WAKEUP", "VDD_3V3", (RX + 24, RY))
    # TEST_MODE: HDG Table 10 #3 allows float or a tie to GND. It has an on-chip pull-down; the
    # external 4k7 reinforces it for a board that lives in a 24 V cabinet, and keeps the pad off
    # the ground net so ERC does not see a bidirectional pin on a power-output node.
    res("4k7", "TEST_MODE", "GND", (RX + 36, RY))

    # =============================================================== boot straps (HDG Table 9/Fig.4)
    BX, BY = 400, RY + 16
    res("10k", "BOOT_MODE0", "GND", (BX, BY))
    # logic 1 through 4k7, which HDG Table 9 #2 prefers over 10k in high-noise environments:
    # BOOT_MODE[1:0] = 0b10 = internal boot.
    res("4k7", "BOOT_MODE1", "VDD_3V3", (BX + 12, BY))
    res(
        "0R",
        "BOOT_MODE1",
        "GND",
        (BX + 24, BY),
        dnp=True,
        Note="DNP: fit and lift the 4k7 for BOOT_MODE=0b00 (boot from fuses)",
    )
    for i in range(12):
        res("10k", f"BT_CFG{i}", "GND", (BX + 40 + 12 * (i % 6), BY + 14 * (i // 6)))
    res("4k7", "JTAG_MOD", "GND", (BX, BY + 32))  # HDG Table 6 #3
    # HDG Table 8 #1: 10k pull-ups on LPUART1 so the ROM's serial downloader does not see a false
    # start while the port is open-circuit.
    res("10k", "CONSOLE_TXD", "VDD_3V3", (BX + 12, BY + 32))
    res("10k", "CONSOLE_RXD", "VDD_3V3", (BX + 24, BY + 32))

    # =============================================================== FlexSPI boot flash
    # W25Q128JVSIQ, SOIC-8 208 mil, 3.0-3.6 V, 133 MHz, quad SPI. Standard serial-NOR pinout.
    FX, FY = 700, 40
    fl = ic(
        "W25Q128JV",
        "U",
        [
            "1|CS_B:input",
            "2|IO1:bidirectional",
            "3|IO2:bidirectional",
            "4|GND:power_in",
            "5|IO0:bidirectional",
            "6|CLK:input",
            "7|IO3:bidirectional",
            "8|VCC:power_in",
        ],
    )
    place(
        K["flash"],
        "U3",
        "W25Q128JV",
        fl,
        {
            "CS_B": "FLASH_CS_B",
            "CLK": "FLASH_SCLK",
            "IO0": "FLASH_D0",
            "IO1": "FLASH_D1",
            "IO2": "FLASH_D2",
            "IO3": "FLASH_D3",
            "VCC": "VDD_3V3",
            "GND": "GND",
        },
        (FX, FY),
    )
    cap("VDD_3V3", "100n", (FX + 60, FY))
    cap("VDD_3V3", "1u", (FX + 72, FY))
    res("10k", "FLASH_CS_B", "VDD_3V3", (FX + 84, FY))  # keep /CS high while the MCU is in reset

    # =============================================================== Ethernet PHY (no jack)
    # The HR911130A magjack (J1) is NOT on this card: the four MDI contacts, the two centre taps and
    # the PHY's two LED outputs end on unpopulated DNP pads a few millimetres away (ETH_PADS below).
    # Everything on the processor side stays, so Ethernet can come back on a later revision without
    # touching the MAC: the KSZ8081, its REXT bias, its CONFIG/PHYAD straps, its reset and MDIO
    # pull-ups and the whole RMII + MDIO bus are untouched. Until a jack is chosen this card has an
    # Ethernet PHY and no Ethernet port -- no link, no magnetics, no Bob-Smith network fitted
    # (docs/requirements.md, design.md).
    #
    # KSZ8081RNBCA, RMII, 50 MHz mode: XI is fed from the MAC's ENET_REF_CLK, XO and REF_CLK are
    # no-connects, and the firmware sets register 1Fh bit 7 (PHY control 2) for 50 MHz RMII --
    # exactly what ~/src/middleware/firmware-imxrt/src/enet.rs does on the EVKB, verified on
    # hardware there. That removes the PHY's own 25 MHz crystal from the BOM.
    QX, QY = 700, 200
    phy = ic(
        "KSZ8081RNBCA",
        "U",
        [
            "1|GND:power_in",
            "2|VDD_1V2:power_out",
            "3|VDDA_3V3:power_in",
            "4|RXM:bidirectional",
            "5|RXP:bidirectional",
            "6|TXM:bidirectional",
            "7|TXP:bidirectional",
            "8|XO:output",
            "9|XI:input",
            "10|REXT:passive",
            "11|MDIO:bidirectional",
            "12|MDC:input",
            "13|PHYAD0:bidirectional",
            "14|PHYAD1:bidirectional",
            "15|RXD1:output",
            "16|RXD0:output",
            "17|VDDIO:power_in",
            "18|CRS_DV:output",
            "19|REF_CLK:output",
            "20|RXER:output",
            "21|INTRP:open_collector",
            "22|NC1:no_connect",
            "23|TXEN:input",
            "24|TXD0:input",
            "25|TXD1:input",
            "26|NC2:no_connect",
            "27|NC3:no_connect",
            "28|CONFIG0:bidirectional",
            "29|CONFIG1:bidirectional",
            "30|LED0:output",
            "31|LED1:output",
            "32|RST_B:input",
            "EP|EP:power_in",
        ],
    )
    place(
        K["phy"],
        "U2",
        "KSZ8081RNBCA",
        phy,
        {
            "GND": "GND",
            "EP": "GND",
            "VDD_1V2": "PHY_VDD1V2",
            "VDDA_3V3": "VDD_3V3",
            "VDDIO": "VDD_3V3",
            "TXP": "ETH_TXP",
            "TXM": "ETH_TXN",
            "RXP": "ETH_RXP",
            "RXM": "ETH_RXN",
            "XI": "RMII_REFCLK",
            "REXT": "PHY_REXT",
            "MDC": "ENET_MDC",
            "MDIO": "ENET_MDIO",
            "RST_B": "PHY_RST_B",
            "INTRP": "PHY_INT_B",
            "TXD0": "RMII_TXD0",
            "TXD1": "RMII_TXD1",
            "TXEN": "RMII_TXEN",
            "RXD0": "RMII_RXD0",
            "RXD1": "RMII_RXD1",
            "CRS_DV": "RMII_CRS_DV",
            "RXER": "RMII_RXER",
            "PHYAD0": "PHY_AD0",
            "PHYAD1": "PHY_AD1",
            "CONFIG0": "PHY_CONFIG0",
            "LED0": "ETH_LED_G",
            "LED1": "ETH_LED_Y",
        },
        (QX, QY),
        TODO="XO (8) and REF_CLK (19) are no-connects in 50 MHz RMII mode (KSZ8081 datasheet "
        "pins 8/9/19); QFN-32 exposed-pad size 3.1x3.1 mm assumed from the stock footprint",
    )
    cap("PHY_VDD1V2", "4u7", (QX + 60, QY))  # datasheet: 2.2 uF + 0.1 uF on the 1.2 V output
    cap("PHY_VDD1V2", "100n", (QX + 72, QY))
    cap("VDD_3V3", "1u", (QX + 84, QY))  # VDDA_3.3
    cap("VDD_3V3", "100n", (QX + 96, QY))
    cap("VDD_3V3", "100n", (QX + 108, QY))  # VDDIO
    # REXT = 6.49k (datasheet pin 10). 4k7 + 1k5 + 2 x 120R = 6.44k, -0.8 %.
    res("4k7", "PHY_REXT", "PHY_REXT_A", (QX + 60, QY + 14))
    res("1k5", "PHY_REXT_A", "PHY_REXT_B", (QX + 72, QY + 14))
    res("120R", "PHY_REXT_B", "PHY_REXT_C", (QX + 84, QY + 14))
    res("120R", "PHY_REXT_C", "GND", (QX + 96, QY + 14))
    # CONFIG[2:0] = 001 selects RMII (datasheet strapping table; 000 is "reserved - not used", and
    # all three strap pins have on-chip pull-downs, so CONFIG0 must be pulled up).
    res("4k7", "PHY_CONFIG0", "VDD_3V3", (QX + 60, QY + 28))
    # PHYAD[2:0] = 010 = MDIO address 2, which the firmware's PHY probe expects. PHYAD0 has an
    # on-chip pull-up (force 0 with a 1k5 pull-down), PHYAD1 an on-chip pull-down (force 1).
    res("1k5", "PHY_AD0", "GND", (QX + 72, QY + 28))
    res("4k7", "PHY_AD1", "VDD_3V3", (QX + 84, QY + 28))
    # MDIO and INTRP are open-drain with weak on-chip pull-ups; the datasheet asks for 1.0k. 1k5 is
    # the nearest value in the BOM and MDC runs at or below 2.5 MHz (docs/schematic-todo.md).
    res("1k5", "ENET_MDIO", "VDD_3V3", (QX + 96, QY + 28))
    res("1k5", "PHY_INT_B", "VDD_3V3", (QX + 108, QY + 28))
    res("10k", "PHY_RST_B", "VDD_3V3", (QX + 120, QY + 28))
    # The pads that replace the magjack. Eight nets, which is every net an HR911130A needed: the two
    # MDI pairs on its contacts 2/3 and 4/7, the chip-side centre tap (its contact 1, the 3V3 the
    # transformer is biased from), the line-side tap and shield (contacts 10 and SH, the chassis
    # return), and the PHY's two LED outputs.
    #
    # The two 120R LED anode resistors went with the jack rather than staying as resistors feeding
    # nothing: LED0/LED1 are open-drain sinks and the indicator LEDs lived inside the magjack
    # housing. The nets come out on pads so a later jack -- or two discretes -- picks them up with a
    # series resistor of its own; 120R is a shared BOM line (REXT trim, andon stack), so dropping
    # two of them changes no line count.
    #
    # Nothing is terminated here. There is no Bob-Smith network and no magnetics on this card: the
    # MDI pairs are PHY-side only, which is the whole point of leaving the decision open.
    ETH_PADS = [
        ("TP1", "ETH_TXP", "MDI0+ : TX pair, pin 1/2 of a future 8P8C"),
        ("TP2", "ETH_TXN", "MDI0- : TX pair, pin 1/2 of a future 8P8C"),
        ("TP3", "ETH_RXP", "MDI1+ : RX pair, pin 3/6 of a future 8P8C"),
        ("TP4", "ETH_RXN", "MDI1- : RX pair, pin 3/6 of a future 8P8C"),
        ("TP5", "VDD_3V3", "magjack chip-side centre tap (HR911130A pin 1)"),
        ("TP6", "GND", "magjack line-side centre tap / shield (HR911130A pins 10, SH)"),
        ("TP7", "ETH_LED_G", "KSZ8081 LED0 sink: link/act green, needs its own series R"),
        ("TP8", "ETH_LED_Y", "KSZ8081 LED1 sink: speed yellow, needs its own series R"),
    ]
    for i, (ref, net, why) in enumerate(ETH_PADS):
        testpad(ref, net, (QX + 160 + 14 * (i % 4), QY + 20 * (i // 4)), f"DNP Ethernet breakout, {why}")

    # =============================================================== USB OTG1 device + ESD
    # The board is powered from the backplane (docs/backplane.md); USB-C is data/OTG only, and with
    # no 5 V rail on this variant it cannot bench-power the board (docs/schematic-todo.md).
    # USB_OTG1_VBUS feeds the on-chip LDO_USB directly (DS sec. 4.2.2.3) -- not a sense divider as
    # on the i.MX 8M Nano -- with 1 uF of 10 V-rated bypass (HDG Table 2).
    UX, UY = 400, 760
    usb_spec = [
        "1|GND_A1:power_in",
        "2|GND_B12:power_in",
        "15|GND_B1:power_in",
        "16|GND_A12:power_in",
        "3|VBUS_A4:power_in",
        "4|VBUS_B9:power_in",
        "13|VBUS_B4:power_in",
        "14|VBUS_A9:power_in",
        "6|CC1:passive",
        "12|CC2:passive",
        "8|DP_A6:passive",
        "9|DN_A7:passive",
        "10|DP_B6:passive",
        "7|DN_B7:passive",
        "11|SBU1:passive",
        "5|SBU2:passive",
        "17|SHIELD_1:passive",
        "18|SHIELD_2:passive",
        "19|SHIELD_3:passive",
        "20|SHIELD_4:passive",
    ]
    us = ic("USB_C_TYPE-C-31-M-12", "J", usb_spec)
    place(
        K["usbc"],
        "J2",
        "USB_C_TYPE-C-31-M-12",
        us,
        {
            "GND_A1": "GND",
            "GND_A12": "GND",
            "GND_B1": "GND",
            "GND_B12": "GND",
            "SHIELD_1": "GND",
            "SHIELD_2": "GND",
            "SHIELD_3": "GND",
            "SHIELD_4": "GND",
            "VBUS_A4": "USB_VBUS",
            "VBUS_A9": "USB_VBUS",
            "VBUS_B4": "USB_VBUS",
            "VBUS_B9": "USB_VBUS",
            "CC1": "USB_CC1",
            "CC2": "USB_CC2",
            "DP_A6": "USB_DP_SOC",
            "DP_B6": "USB_DP_SOC",
            "DN_A7": "USB_DN_SOC",
            "DN_B7": "USB_DN_SOC",
        },
        (UX, UY),
        TODO="pad numbering from third-party transcription of LCSC datasheet; verify",
    )
    res("4k7", "USB_CC1", "GND", (UX + 60, UY))  # Rd: UFP. 5k1 is the spec value (field-io.md)
    res("4k7", "USB_CC2", "GND", (UX + 72, UY))
    cap("USB_VBUS", "1u", (UX + 84, UY))
    # ESD array: SRV05-4 (JLC preferred, so no loading fee on Economic PCBA) in place of the
    # extended USBLC6-2SC6. Same SOT-23-6 and the same pin roles -- 2 = GND, 5 = the clamp rail on
    # VBUS, 1/3/4/6 = I/O -- with one difference that changes the nets: a USBLC6-2 joins pin 1 to
    # pin 6 and pin 3 to pin 4 INSIDE the package, which is what let the old schematic run the pair
    # "through" the part as USB_DP -> USB_DP_SOC. An SRV05-4's four I/O pins are four separate
    # clamp channels (hongjiacheng SRV05-4 function diagram), so the connector side and the
    # processor side are one net here -- it keeps the processor-side name, USB_DP_SOC / USB_DN_SOC,
    # because kicad/kopt.toml's `usb` length group and its P_SOC/N_SOC pair suffix are written
    # against that name -- and each data line lands on BOTH of its pads: the track
    # still runs pad 1 -> pad 6 and pad 3 -> pad 4, in copper instead of in silicon, and the line
    # gets two 1 pF channels in parallel rather than one.
    esd = ic(
        "SRV05-4",
        "U",
        [
            "1|IO1:passive",
            "2|GND:power_in",
            "3|IO2:passive",
            "4|IO3:passive",
            "5|VCC:power_in",
            "6|IO4:passive",
        ],
    )
    place(
        K["esd"],
        "U5",
        "SRV05-4",
        esd,
        {
            "IO1": "USB_DP_SOC",
            "IO4": "USB_DP_SOC",
            "IO2": "USB_DN_SOC",
            "IO3": "USB_DN_SOC",
            "GND": "GND",
            "VCC": "USB_VBUS",
        },
        (UX + 120, UY),
    )

    # =============================================================== microSD (USDHC1)
    sd_spec = [
        "1|DAT2:bidirectional",
        "2|DAT3:bidirectional",
        "3|CMD:bidirectional",
        "4|VDD:power_in",
        "5|CLK:input",
        "6|VSS:power_in",
        "7|DAT0:bidirectional",
        "8|DAT1:bidirectional",
        "9|CD:passive",
        "10|CD_COM:passive",
        "11|SHIELD:passive",
    ]
    sdn = ic("microSD_104031-0811", "J", sd_spec)
    SX, SY = 600, 760
    place(
        K["sd"],
        "J3",
        "microSD_104031-0811",
        sdn,
        {
            "DAT2": "SD_D2",
            "DAT3": "SD_D3",
            "CMD": "SD_CMD",
            "VDD": "VDD_3V3",
            "CLK": "SD_CLK",
            "VSS": "GND",
            "DAT0": "SD_D0",
            "DAT1": "SD_D1",
            "CD": "SD_CD_B",
            "CD_COM": "GND",
            "SHIELD": "GND",
        },
        (SX, SY),
        TODO="pins 1-8 per SD standard; CD/CD_COM/SHIELD pads 9-11 placeholder (Molex PDF has "
        "no pin map). 3.3 V only: no NVCC_SD0 voltage switch, so no UHS-I",
    )
    for i, n in enumerate(["SD_CMD", "SD_D0", "SD_D1", "SD_D2", "SD_D3"]):
        res("10k", n, "VDD_3V3", (SX + 50 + 12 * i, SY))
    res("10k", "SD_CD_B", "VDD_3V3", (SX + 110, SY))

    # =============================================================== debug + console access
    # No connector, no BOM line. Three things come out of the card:
    #
    #   J5  Tag-Connect TC2050-IDC-NL, the 10-pin pogo footprint: SWD + nRESET + VTref, in the ARM
    #       Cortex Debug 10-pin order. Copper and three alignment holes only; the cable is a tool.
    #       Pins 3, 5 and 9 are GND (9 is GNDDetect), 7 is the key position (a pad, unwired). SWO (pin 6) and TDI
    #       (pin 8) have pads and no net: the RT1062's JTAG_TDO / JTAG_TDI pads are GPIO_AD_B0_10
    #       and _09, which this board gives to PHY_INT_B / PHY_RST_B so that the MIMXRT1050-EVKB
    #       firmware profile ports unchanged. SWD is the RT1060's default debug port (HDG sec. 5),
    #       so nothing is lost but SWO trace.
    #   TP13/TP14  ONOFF and WAKEUP (SNVS board control, not debug; both carry their 10k pull-up).
    #   TP9 / TP15 / TP16 / TP17  3V3, GND and the LPUART1 console: CONSOLE_TXD / CONSOLE_RXD.
    #       LPUART1 is also the boot ROM's UART serial-download port (HDG Table 8), which is why both
    #       lines keep their 10k pull-ups. The console is on test pads and not on a spare RJ45 port
    #       (docs/field-io.md "Debug and console access" says why).
    #
    # VREF is 3V3 on this part (the one difference from the i.MX 8M Nano build, whose NVCC_JTAG was a
    # 1.8 V bank): the RT1062 has a single I/O domain and NVCC_GPIO = VDD_3V3, so SWD is 3.3 V logic
    # and J5 pin 1 (VTref) is the VDD_3V3 net. None of this is needed to program the card: the USB
    # serial-download path is unchanged (BOOT strap + USB-C J2 into the ROM loader).
    TC2050_PINS = {
        "1": "VDD_3V3",
        "2": "SWDIO",
        "3": "GND",
        "4": "SWCLK",
        "5": "GND",
        "6": "NC",
        "8": "NC",
        "9": "GND",
        "10": "POR_B",
    }
    ctx.pogo(
        "J5",
        TC2050_PINS,
        (860, 800),
        "Tag-Connect TC2050-IDC-NL: ARM Cortex Debug 10-pin SWD (pad 7 is the key position, unwired)",
    )
    DEBUG_PADS = [
        ("TP9", "VDD_3V3", "3V3 service (and the console's 3V3 pin)"),
        ("TP13", "ONOFF", "ONOFF: SNVS on/off button input"),
        ("TP14", "WAKEUP", "WAKEUP: SNVS wake input"),
        ("TP15", "GND", "GND"),
        ("TP16", "CONSOLE_TXD", "console TX: LPUART1_TX (GPIO_AD_B0_12), 3.3 V logic"),
        ("TP17", "CONSOLE_RXD", "console RX: LPUART1_RX (GPIO_AD_B0_13), 3.3 V logic"),
    ]
    for i, (ref, net, why) in enumerate(DEBUG_PADS):
        testpad(ref, net, (860 + 14 * (i % 4), 840 + 20 * (i // 4)), f"DNP debug pad, {why}")

    # =============================================================== 3V3 power-on indicator
    res("1k5", "VDD_3V3", "LED_A", (960, 760))
    add(K["led"], "D1", "LED", {"1": "GND", "2": "LED_A"}, (972, 760))
    return PINMAP
