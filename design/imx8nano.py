#!/usr/bin/env python3
"""Generate kicad/imx8nano.kicad_sch (+ .kicad_pro) with the gen package.

Parts/values come ONLY from bom/unique_parts.csv. Connectivity = local labels on pin ends;
unused pins get no-connect flags. Items that could not be verified (no datasheet access) are
marked TODO in docs/schematic-todo.md; custom IC symbols (PMIC, LPDDR4, PHY, RJ45, microSD,
USB-C) use real pin numbers where public datasheets were available; see docs/schematic-todo.md for the rest.
"""
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from gen import balls as B, symbol  # noqa: E402
from gen.model import Pin, Unit, SymbolDef, layout_two_sided, two_pin  # noqa: E402
from gen.board import project_json  # noqa: E402
from gen.schematic import Design, Part, emit_schematic  # noqa: E402

# ---------------------------------------------------------------- BOM
BOM = {}
for r in csv.DictReader(open(ROOT / "bom/unique_parts.csv", newline="")):
    BOM[r["value"]] = (r["value"], r["footprint"], r["lcsc"])


def bom_key(prefix):
    ks = [k for k in BOM if k.startswith(prefix)]
    assert len(ks) == 1, (prefix, ks)
    return ks[0]


K = dict(soc=bom_key("MIMX8MN1"), pmic=bom_key("PCA9450"), ddr=bom_key("LPDDR4"), phy=bom_key("RTL8201F"),
         esd=bom_key("USBLC6"), x24="24MHz", x25="25MHz", usbc=bom_key("USB-C"),
         sd=bom_key("microSD"), j4=bom_key("SM04B"),
         ind=bom_key("2.2uH"), led=bom_key("LED KT-0603R"),
         # industrial I/O (docs/backplane.md, docs/field-io.md)
         buck=bom_key("TPS5430"), din=bom_key("86094327313755ELF"), rjf=bom_key("45048-99M111"),
         ind15=bom_key("15uH"), fet=bom_key("HL2310A"), fly=bom_key("SS210"),
         tvs=bom_key("SMBJ33CA"), clamp=bom_key("1N5819WS"), cout=bom_key("220u/10V"),
         rs422=bom_key("SP3077EEN"), pairtvs=bom_key("PSM712"), adc=bom_key("ADS1115"),
         dac=bom_key("MCP4728"), opa=bom_key("TLV9002"),
         ledr=bom_key("LED NCD0805R1"), ledy=bom_key("LED KT-0805Y"),
         ledg=bom_key("LED KT-0805G"), ledw=bom_key("LED KT-0805W"),
         # 12-port field block (docs/field-io.md): Schmitt digital in, SPI CAN FD, CAN PHY
         hc14=bom_key("74HC14D"), canctl=bom_key("MCP2518FD"), cantrx=bom_key("SN65HVD230"),
         x40="40MHz", rdi=bom_key("4k7 1206"))

parts = []
_pos = {"x": 0, "y": 0}
symbols = {}


def add(key, ref, sym, nets, pos, **fields):
    v, fp, lcsc = BOM[key]
    assert lcsc, ref
    parts.append(Part(ref, sym, v, fp, lcsc, nets=nets, pos=pos, fields=fields))
    return parts[-1]


# passives -------------------------------------------------------------
_cnt = {"C": 0, "R": 0, "L": 0}


def cap(net, val, pos, net2="GND"):
    _cnt["C"] += 1
    add(val, f"C{_cnt['C']}", "C", {"1": net, "2": net2}, pos)


def res(val, n1, n2, pos, dnp=False, **f):
    _cnt["R"] += 1
    add(val, f"R{_cnt['R']}", "R", {"1": n1, "2": n2}, pos, **f).dnp = dnp


def row(net, caps, x0, y, step=7.62):
    """caps: list of (value, count). Lay out caps net->GND in a row."""
    x = x0
    for val, n in caps:
        for _ in range(n):
            cap(net, val, (x, y))
            x += step
    return x


# symbols ----------------------------------------------------------------
symbols["L"] = two_pin("L", "L", "L")
for _s, _pfx in (("LED", "D"), ("D", "D")):          # pin 1 = cathode, pin 2 = anode (KiCad D_* pad 1 = K)
    _d = two_pin(_s, _pfx, _s)
    _d.units[1].pins[0].name, _d.units[1].pins[1].name = "K", "A"
    symbols[_s] = _d


def ic(name, prefix, spec, extra_nc=()):
    """spec: list of 'NAME:type' (auto number 1..n) or 'NUM|NAME:type'. Returns number-by-name map."""
    pins, nm = [], {}
    for i, s in enumerate(spec, 1):
        num_, rest = (s.split("|", 1) if "|" in s else (str(i), s))
        n, t = rest.rsplit(":", 1)
        nm[n] = num_
        pins.append(Pin(num_, n, t))
    placed, rect = layout_two_sided(pins)
    symbols[name] = SymbolDef(name, prefix, {1: Unit(placed, rect)}, value=name)
    return nm


def place(key, ref, sym, nm, nets, pos, **fields):
    """nets by pin NAME; unlisted pins -> NC."""
    d = {nm[k]: v for k, v in nets.items()}
    for k, n in nm.items():
        d.setdefault(n, "NC")
    return add(key, ref, sym, d, pos, **fields)


# ---------------------------------------------------------------- DNP test pads (no BOM line)
# A net brought out to bare copper with nothing fitted on it. Two uses on this card: the Ethernet
# MDI pairs, which no longer end in a magjack, and the JTAG/SWD debug signals, which no longer end
# in a connector. Both are off the BOM and off the CPL three times over: the symbol is
# `in_bom no` + `dnp yes` (tools/gen/bom.py skips either), and the stock TestPoint footprint itself
# carries (attr exclude_from_pos_files exclude_from_bom), so KiCad's position file drops it too.
TP_FP = "TestPoint:TestPoint_Pad_1.5x1.5mm"
symbols["TestPad"] = SymbolDef("TestPad", "TP", {1: Unit([Pin("1", "~", "passive", 0, -3.81, 90)],
                               (-1.016, 2.54, 1.016, -2.54))}, value="TestPad", in_bom=False)


def testpad(ref, net, pos, note):
    """Unpopulated 1.5 mm F.Cu pad on `net`. Refdes is explicit: tools/gen/board.py anchors these
    by refdes, because a probe pad the placer scatters over the board is not a probe pad."""
    parts.append(Part(ref, "TestPad", "TestPad", TP_FP, nets={"1": net}, pos=pos,
                      in_bom=False, dnp=True, fields={"Note": note}))
    return parts[-1]


# =============================================================== SoC
rows = B.load_balls()
soc_sym = symbol.build_symbol(rows)
symbols[soc_sym.name] = soc_sym

POWER_NET = {
    "VDD_SOC": "VDD_SOC", "VDD_GPU": "VDD_SOC", "VDD_DRAM": "VDD_SOC", "VDD_ARM": "VDD_ARM",
    "NVCC_DRAM": "NVCC_DRAM",
    # HDG Tables 13/35: all 0P8 analog/PHY/PLL rails are on BUCK1 with VDD_SOC (no LDO2 feed, no ferrite)
    "VDD_ANA_0P8": "VDD_SOC", "VDD_USB_0P8": "VDD_SOC",
    "VDD_DRAM_PLL_0P8": "VDD_SOC", "VDD_ARM_PLL_0P8": "VDD_SOC",
    # MIPI unused: VDD_MIPI_1P8/1P2/0P8 left unconnected (HDG Table 38); see MIPI_NC below
    # analog 1P8 from PMIC LDO3 (VDDA_1V8), as on the EVK (HDG Table 35)
    "VDD_ANA0_1P8": "VDD_1P8_A", "VDD_ANA1_1P8": "VDD_1P8_A",
    "VDD_USB_1P8": "VDD_1P8_A", "VDD_24M_XTAL_1P8": "VDD_1P8_A", "VDD_DRAM_PLL_1P8": "VDD_1P8_A",
    "VDD_ARM_PLL_1P8": "VDD_1P8_A",
    "PVCC0_1P8": "VDD_1P8", "PVCC1_1P8": "VDD_1P8", "PVCC2_1P8": "VDD_1P8",
    "VDD_SNVS_0P8": "VDD_SNVS_0P8", "NVCC_SNVS_1P8": "NVCC_SNVS_1P8",
    "VDD_USB_3P3": "VDD_3V3",   # HDG: from NVCC_3V3 (BUCK4), no ferrite
    # IO banks in use at 3V3 (NVCC_JTAG at 1V8: BOOT_MODE[3:0] share that bank and are 1.8 V logic, HDG sec 5.6)
    "NVCC_UART": "VDD_3V3", "NVCC_ENET": "VDD_3V3", "NVCC_JTAG": "VDD_1P8", "NVCC_GPIO1": "VDD_3V3",
    "NVCC_CLK": "VDD_3V3", "NVCC_SD2": "NVCC_SD2",
    # NVCC_I2C at 1V8: PMIC I2C bus (TODO-verify PCA9450 I2C level)
    "NVCC_I2C": "VDD_1P8",
    # NAND bank re-purposed as the 3.3 V field digital I/O bank (DI/DO, docs/field-io.md)
    "NVCC_NAND": "VDD_3V3",
    # ECSPI bank at 3V3: it carries the SPI link to the two MCP2518FD CAN controllers, which are
    # supplied from 3V3 (docs/field-io.md "CAN"). The bank was previously an unused 1V8 park.
    "NVCC_ECSPI": "VDD_3V3",
    # unused banks parked on 1V8 (TODO-verify against HDG unused-bank rules)
    "NVCC_SAI2": "VDD_1P8", "NVCC_SAI3": "VDD_1P8", "NVCC_SAI5": "VDD_1P8",
    "NVCC_SD1": "VDD_1P8",
}
SIGNAL_NET = {  # SoC ball name -> net
    "24M_XTALI": "XTAL24_I", "24M_XTALO": "XTAL24_O", "RTC_XTALI": "XTAL32_I", "RTC_XTALO": "VDD_SNVS_0P8",
    "POR_B": "POR_B", "ONOFF": "PWRON", "PMIC_ON_REQ": "PMIC_ON_REQ", "PMIC_STBY_REQ": "PMIC_STBY_REQ",
    "RTC_RESET_B": "RTC_RESET_B",
    "BOOT_MODE0": "BOOT_MODE0", "BOOT_MODE1": "BOOT_MODE1", "BOOT_MODE2": "BOOT_MODE2", "BOOT_MODE3": "BOOT_MODE3",
    "JTAG_MOD": "JTAG_MOD", "JTAG_TCK": "JTAG_TCK", "JTAG_TMS": "JTAG_TMS_SOC", "JTAG_TDI": "JTAG_TDI",
    "JTAG_TDO": "JTAG_TDO",
    "I2C1_SCL": "I2C1_SCL", "I2C1_SDA": "I2C1_SDA",
    "UART2_RXD": "UART2_RXD", "UART2_TXD": "UART2_TXD",
    "GPIO1_IO02": "WDOG_B", "GPIO1_IO04": "SD_VSEL", "GPIO1_IO05": "PHY_RST_B",
    "SD2_CLK": "SD_CLK", "SD2_CMD": "SD_CMD", "SD2_DATA0": "SD_D0", "SD2_DATA1": "SD_D1",
    "SD2_DATA2": "SD_D2", "SD2_DATA3": "SD_D3", "SD2_CD_B": "SD_CD_B",
    "USB1_DP": "USB_DP_SOC", "USB1_DN": "USB_DN_SOC", "USB1_VBUS": "USB1_VBUS_R", "USB1_TXRTUNE": "USB_TXRTUNE",
    "ENET_MDC": "ENET_MDC", "ENET_MDIO": "ENET_MDIO", "ENET_TD0": "RMII_TXD0", "ENET_TD1": "RMII_TXD1",
    "ENET_TX_CTL": "RMII_TXEN", "ENET_RD0": "RMII_RXD0", "ENET_RD1": "RMII_RXD1",
    "ENET_RX_CTL": "RMII_CRS_DV", "ENET_TD2": "RMII_REFCLK",
    "TSENSOR_RES_EXT": "TSENSOR_RES",
    "DRAM_ZN": "DRAM_ZN", "DRAM_RESET_N": "DDR_RESET_N",
}
for i in range(16):
    SIGNAL_NET[f"DRAM_DQ{i:02d}"] = f"DDR_DQ{i}"
for i in range(2):
    SIGNAL_NET[f"DRAM_DM{i}"] = f"DDR_DM{i}"
    SIGNAL_NET[f"DRAM_DQS{i}_P"] = f"DDR_DQS{i}_P"
    SIGNAL_NET[f"DRAM_DQS{i}_N"] = f"DDR_DQS{i}_N"

# LPDDR4 CK/CKE/CS/CA on the SoC side (DRAM_ACxx, names from data/imx8mn_balls.csv); chip side below in LPDDR4 section
SIGNAL_NET.update({"DRAM_AC00": "DDR_CKE0", "DRAM_AC02": "DDR_CS0", "DRAM_AC04": "DDR_CK_P", "DRAM_AC05": "DDR_CK_N",
                   **{f"DRAM_AC{8 + i:02d}": f"DDR_CA{i}" for i in range(6)}})
# ---------------- industrial I/O pin map (docs/backplane.md, docs/field-io.md) ----------------
# Channel counts. Six per port, because the 12-port block gives every port the same six signal
# contacts (1..6) plus the common +24 V / GND pair (7/8). What limits the count is board area and
# the backplane's 24 V contacts, not the connector: docs/field-io.md "What fits in 100 x 100" has
# the measured numbers, and 12 inputs vs 6 outputs is explained at DI_PADS below.
N_DO, N_DI = 6, 12
N_CAN = 2
# 3-bit backplane slot ID: pulled up on this card, strapped to GND by the backplane (NVCC_GPIO1 = 3V3)
BID_BALLS = {"GPIO1_IO00": "BID0", "GPIO1_IO01": "BID1", "GPIO1_IO03": "BID2"}
# andon stack, active low: LED anode to 3V3 through its resistor, cathode to the GPIO
ANDON_BALLS = {"GPIO1_IO06": "ANDON_R", "GPIO1_IO07": "ANDON_Y",
               "GPIO1_IO08": "ANDON_G", "GPIO1_IO09": "ANDON_W"}
# NAND bank (NVCC_NAND moved to 3V3 above) carries the field digital I/O. The six outputs take
# GPIO3.IO[0..5] (six of the NAND control pins) and the twelve inputs GPIO3.IO[6..17] -- the eight
# NAND_DATA pads plus DQS/RE_B/READY_B/WE_B -- so each direction is one contiguous field in one
# GPIO bank and a Linux gpio-mockup/gpiochip read picks up all twelve inputs in a single word.
# NAND_WP_B (GPIO3.IO[18]) is the one NAND pad left over. Ball->bit map: data/imx8mn_balls.csv.
#
# Twelve inputs and only six outputs is not an oversight: six more low-side outputs would be
# 3 A more on the backplane's six 24 V contacts, which the current budget cannot carry
# (tests/test_industrial.py field_24v_budget). Twelve inputs cost 26 mA. docs/field-io.md.
DO_PADS = ("NAND_ALE", "NAND_CE0_B", "NAND_CE1_B", "NAND_CE2_B", "NAND_CE3_B", "NAND_CLE")
DI_PADS = tuple(f"NAND_DATA{i:02d}" for i in range(8)) + ("NAND_DQS", "NAND_RE_B", "NAND_READY_B",
                                                          "NAND_WE_B")
DO_BALLS = {DO_PADS[i]: f"DO{i}_G" for i in range(N_DO)}
DI_BALLS = {DI_PADS[i]: f"DI{i}_N" for i in range(N_DI)}   # _N: the 74HC14 inverts
# All four hardware I2C pads share NVCC_I2C, which stays at 1.8 V for the PCA9450 (I2C1). The 3.3 V
# field bus and the 3.3 V backplane SMBus are therefore bit-banged on NVCC_GPIO1 pads (Linux i2c-gpio),
# which costs no level translators and no extra BOM lines -- see docs/field-io.md "I2C".
SIGNAL_NET.update({**BID_BALLS, **ANDON_BALLS, **DO_BALLS, **DI_BALLS,
                   "GPIO1_IO10": "SMBALERT_N", "GPIO1_IO11": "DAC_LDAC",
                   "GPIO1_IO12": "FIO_SCL", "GPIO1_IO13": "FIO_SDA",
                   "GPIO1_IO14": "SMBCLK", "GPIO1_IO15": "SMBDAT",
                   # RS-422 port A on UART1, port B on UART3 (UART2 stays the console, UART4 unused)
                   "UART1_TXD": "UART1_TXD", "UART1_RXD": "UART1_RXD",
                   "UART3_TXD": "UART3_TXD", "UART3_RXD": "UART3_RXD",
                   # The two MCP2518FD CAN FD controllers share ECSPI1. Both chip selects are GPIOs
                   # (Linux spi-imx cs-gpios), which is also how the second one gets a select at all:
                   # ECSPI1 has a single hardware SS0. The two interrupt lines are the spare ECSPI2
                   # pads; ECSPI2_MISO is left over. Whole bank at 3V3 (POWER_NET above).
                   "ECSPI1_SCLK": "CAN_SCLK", "ECSPI1_MOSI": "CAN_MOSI", "ECSPI1_MISO": "CAN_MISO",
                   "ECSPI1_SS0": "CAN1_CS_N", "ECSPI2_SS0": "CAN2_CS_N",
                   "ECSPI2_SCLK": "CAN1_INT_N", "ECSPI2_MOSI": "CAN2_INT_N"})

for _n in ("CLK", "D0", "D1", "D2", "D3"):   # unused MIPI-CSI inputs tied to ground (HDG Table 39)
    SIGNAL_NET[f"MIPI_CSI_{_n}_P"] = "GND"
    SIGNAL_NET[f"MIPI_CSI_{_n}_N"] = "GND"
MIPI_NC = ("VDD_MIPI_1P8", "VDD_MIPI_1P2", "VDD_MIPI_0P8")
soc_nets, unmapped_pwr, nc_names = {}, [], []
for r in rows:
    n = r["name"]
    if r["group"] == "GND":
        soc_nets[r["ball"]] = "GND"
    elif r["group"] == "POWER":
        if n in MIPI_NC:
            soc_nets[r["ball"]] = "NC"
        elif n in POWER_NET:
            soc_nets[r["ball"]] = POWER_NET[n]
        else:
            unmapped_pwr.append(n)
            soc_nets[r["ball"]] = "NC"
    elif n in SIGNAL_NET:
        soc_nets[r["ball"]] = SIGNAL_NET[n]
    else:
        soc_nets[r["ball"]] = "NC"
        nc_names.append(n)
assert not unmapped_pwr, unmapped_pwr
n_units = len(soc_sym.units)
add(K["soc"], "U1", soc_sym.name, soc_nets, (0, 0), MPN="MIMX8MN1DVTJZAA",
    TODO=f"{486 - len(rows)} of 486 balls missing from data/imx8mn_balls.csv; see docs/schematic-todo.md")
parts[-1].pos = (0, 0)
parts[-1].unit_pos = {i + 1: (60 + 70 * (i % 4), 80 + 150 * (i // 4)) for i in range(n_units)}

# =============================================================== decoupling (requirements.md sec 9)
X0 = 400
y = 40
C = ("100n", "1u", "10u", "22u/25V")


def rail(net, n100, n1u, n10u, n22u, dy=22):
    global y
    row(net, [(C[0], n100), (C[1], n1u), (C[2], n10u), (C[3], n22u)], X0, y)
    y += dy


# HDG Table 13 counts (0.22u -> 100n, 4.7u -> 10u). VDD_SOC group (SOC+GPU+DRAM+all 0P8): 2x0.22, 11x1, 1x4.7, 3x10
rail("VDD_SOC", 2, 11, 4, 1)
rail("VDD_ARM", 0, 5, 1, 1)                   # 5x1, 1x10
rail("NVCC_DRAM", 0, 6, 2, 1)                 # SoC side 6x1, 2x10; LPDDR4 chip side below (memory datasheet, NOT IN HDG)
rail("VDD_1P8", 5, 0, 1, 0)                   # PVCC0-2 2x0.22 + parked/1V8 banks (NVCC_I2C, JTAG, ...) 3x0.22, 1x10
rail("VDD_1P8_A", 5, 3, 1, 0)                 # 24M xtal 0.22, ARM_PLL/ANA0/ANA1/USB 4x0.22, DRAM_PLL 1u, 1x10; LDO3 out 2.2u = 2x1u
rail("VDD_3V3", 6, 0, 2, 0)                   # ENET/UART/GPIO1/CLK/USB_3P3 etc: 7x0.22, 1x4.7, 1x10
rail("NVCC_SD2", 1, 1, 0, 0)                  # 1x0.22 + LDO5 out 1u
# LPDDR4 chip (8 x 100n, 3 x 1u, 1 x 10u): VDD1 1.8 / VDD2+VDDQ 1.1
row("VDD_1P8", [(C[0], 3), (C[1], 1)], X0, y)
y += 22
row("NVCC_DRAM", [(C[0], 5), (C[1], 2), (C[2], 1)], X0, y)
y += 22
# misc (PHY 3V3, USB, SD, xtals)
row("VDD_3V3", [(C[0], 3), (C[1], 2), (C[2], 1)], X0, y)
y += 22
row("NVCC_SNVS_1P8", [(C[1], 1)], X0, y)      # HDG 1x1; LDO1 out 1u same part
row("VDD_SNVS_0P8", [(C[0], 1), (C[1], 1)], X0 + 40, y)   # HDG 1x0.22; LDO2 out 1u
y += 22

# =============================================================== PMIC PCA9450B  (HVQFN56 pin numbers: NXP PCA9450 Rev 2.3, Table 3)
pm_spec = ["56|INL1:power_in", "53|VSYS:power_in", "33|INB13_1:power_in", "34|INB13_2:power_in", "35|INB13_3:power_in",
           "47|INB26_1:power_in", "48|INB26_2:power_in", "49|INB26_3:power_in",
           "16|INB45_1:power_in", "17|INB45_2:power_in", "18|INB45_3:power_in",
           "30|R_SNSP3_CFG:input", "39|PMIC_ON_REQ:input", "40|PMIC_STBY_REQ:input", "28|WDOG_B:input",
           "41|SCL:input", "42|SDA:bidirectional", "29|SD_VSEL:input", "8|PMIC_RST_B:input",
           "9|POR_B:open_collector", "6|RTC_RESET_B:output", "13|IRQ_B:open_collector",
           "7|CLK_32K_OUT:output", "10|XTAL_IN:input", "11|XTAL_OUT:output", "12|SW_EN:input",
           "22|SWIN:power_in", "23|SWOUT:power_out", "24|SDAH:bidirectional", "25|SCLH:output",
           "26|SDAL:bidirectional", "27|SCLL:output", "4|VINT:power_out",
           "5|AGND:power_in", "43|BUCK_AGND:power_in", "EP|EP:power_in",
           "36|LX1_1:passive", "37|LX1_2:passive", "45|LX2_1:passive", "46|LX2_2:passive",
           "31|LX3_1:passive", "32|LX3_2:passive", "19|LX4_1:passive", "20|LX4_2:passive",
           "15|LX5:passive", "50|LX6_1:passive", "51|LX6_2:passive",
           "38|R_SNSP1:input", "44|R_SNSP2:input", "21|BUCK4FB:input", "14|BUCK5FB:input", "52|BUCK6FB:input",
           "3|LDO1:power_out", "2|LDO2:power_out", "54|LDO3:power_out", "1|LDO4:power_out", "55|LDO5:power_out"]
pm = ic("PCA9450BHNY", "U", pm_spec)
PX, PY = 400, 330
place(K["pmic"], "U2", "PCA9450BHNY", pm, {
    "INL1": "VBUS_5V", "VSYS": "VBUS_5V",
    "INB13_1": "VBUS_5V", "INB13_2": "VBUS_5V", "INB13_3": "VBUS_5V",
    "INB26_1": "VBUS_5V", "INB26_2": "VBUS_5V", "INB26_3": "VBUS_5V",
    "INB45_1": "VBUS_5V", "INB45_2": "VBUS_5V", "INB45_3": "VBUS_5V",
    "R_SNSP3_CFG": "VBUS_5V",   # tie to VSYS on PCA9450B: BUCK3 disabled
    "WDOG_B": "WDOG_B", "PMIC_ON_REQ": "PMIC_ON_REQ",
    "PMIC_STBY_REQ": "PMIC_STBY_REQ", "SCL": "I2C1_SCL", "SDA": "I2C1_SDA", "SD_VSEL": "SD_VSEL",
    "POR_B": "POR_B", "RTC_RESET_B": "RTC_RESET_B", "XTAL_IN": "GND",   # no PMIC xtal: tie XTAL_IN to GND
    "AGND": "GND", "BUCK_AGND": "GND", "EP": "GND",
    "LX1_1": "LX1", "LX1_2": "LX1", "LX2_1": "LX2", "LX2_2": "LX2", "LX4_1": "LX4", "LX4_2": "LX4",
    "LX5": "LX5", "LX6_1": "LX6", "LX6_2": "LX6",   # BUCK3 unused (LX3 floating)
    "R_SNSP1": "VDD_SOC", "R_SNSP2": "VDD_ARM", "BUCK4FB": "VDD_3V3", "BUCK5FB": "VDD_1P8",
    "BUCK6FB": "NVCC_DRAM", "VINT": "PMIC_VINT",
    "LDO1": "NVCC_SNVS_1P8", "LDO2": "VDD_SNVS_0P8", "LDO3": "VDD_1P8_A", "LDO5": "NVCC_SD2",   # LDO4 unused (MIPI unconnected)
    "CLK_32K_OUT": "XTAL32_I",   # 32.768 kHz from PMIC into RTC_XTALI (HDG Table 10 #2)
}, (PX, PY), TODO="pin numbers per PCA9450 Rev 2.3 Table 3; SW_EN/SWIN/SWOUT/LDO4/BUCK3 unused (NC); LDO3 = VDDA_1V8")
cap("PMIC_VINT", "1u", (PX + 150, PY + 50))   # VINT bypass 1 uF (datasheet)
# inductors LX -> rail; 22u output caps
for i, (lx, rl) in enumerate([("LX1", "VDD_SOC"), ("LX2", "VDD_ARM"), ("LX4", "VDD_3V3"),
                              ("LX5", "VDD_1P8"), ("LX6", "NVCC_DRAM")]):
    _cnt["L"] += 1
    add(K["ind"], f"L{_cnt['L']}", "L", {"1": lx, "2": rl}, (PX + 60 + 12 * i, PY + 10))
    cap(rl, C[3], (PX + 60 + 12 * i, PY + 30))
cap("VBUS_5V", C[3], (PX + 60, PY + 50))
cap("VBUS_5V", C[3], (PX + 72, PY + 50))
cap("VBUS_5V", C[3], (PX + 84, PY + 50))
# PMIC pull-ups / straps
res("10k", "PWRON", "NVCC_SNVS_1P8", (PX + 60, PY + 70))
res("10k", "POR_B", "NVCC_SNVS_1P8", (PX + 72, PY + 70))
# RTC_RESET_B: PCA9450B drives/pulls it internally (HDG Table 18): no external pull-up
res("4k7", "I2C1_SCL", "VDD_1P8", (PX + 84, PY + 70))
res("4k7", "I2C1_SDA", "VDD_1P8", (PX + 96, PY + 70))
res("10k", "WDOG_B", "VDD_1P8", (PX + 108, PY + 70))

# =============================================================== clocks
CX, CY = 400, 560
xs = {}
x4 = ic("Crystal_4P", "Y", ["1|1:passive", "2|2:passive", "3|3:passive", "4|4:passive"])
place(K["x24"], "Y1", "Crystal_4P", x4, {"1": "XTAL24_I", "2": "GND", "3": "XTAL24_O", "4": "GND"}, (CX, CY))
cap("XTAL24_I", "15p", (CX + 20, CY))
cap("XTAL24_O", "15p", (CX + 30, CY))
# HDG Table 10 #1: 510k across 24M_XTALI/XTALO. Built from 5 x 100k in series (500k, -2 %) because the
# imx6 reference design has no 510k line and this is an inverter bias resistor, not a precision part.
_fb = "XTAL24_I"
for _i in range(5):
    _nxt = "XTAL24_O" if _i == 4 else f"XTAL24_FB{_i}"
    res("100k", _fb, _nxt, (CX + 40 + 12 * _i, CY))
    _fb = _nxt
# 32.768 kHz: from PMIC CLK_32K_OUT into RTC_XTALI, RTC_XTALO to VDD_SNVS_0P8 (HDG Table 10 #2): no RTC crystal
place(K["x25"], "Y3", "Crystal_4P", x4, {"1": "PHY_XI", "2": "GND", "3": "PHY_XO", "4": "GND"}, (CX + 130, CY))
cap("PHY_XI", "15p", (CX + 150, CY))
cap("PHY_XO", "15p", (CX + 160, CY))

# =============================================================== LPDDR4 x32 (JEDEC 200-ball; i.MX 8M Nano drives channel A only, 16-bit)
# Ball numbers/names: KiCad stock symbol Memory_RAM:IS43LQ32256A-062BLI (ISSI 200-ball, JEDEC ballout), cross-checked
# against zephray/Sharket ram.kicad_sch netlist (MT53D512M16D1DS, same balls). SoC DRAM_ACxx mapping from the same
# working netlist (AC00=CKE0 AC02=CS0 AC04/05=CK_t/c AC08..13=CA0..5); see docs/schematic-todo.md for provenance.
LP = json.load(open(ROOT / "data" / "lpddr4_200ball.json"))   # [[ball, name, kicad_type], ...]
_t = {"bidirectional": "bidirectional", "input": "input", "passive": "passive", "power": "power_in", "nc": "no_connect"}
lp_spec, _seen = [], {}
for ball, nm_, ty in LP:
    _seen[nm_] = _seen.get(nm_, 0) + 1
    uniq = nm_ if nm_ not in ("VSS", "VDD1", "VDD2", "VDDQ", "NC", "DNU") else f"{nm_}_{ball}"
    lp_spec.append(f"{ball}|{uniq}:{_t[ty]}")
ddn = ic("LPDDR4_x32", "U", lp_spec)
dnet = {f"DQ{i}_A": f"DDR_DQ{i}" for i in range(16)}
dnet.update({"DQS0_T_A": "DDR_DQS0_P", "DQS0_C_A": "DDR_DQS0_N", "DQS1_T_A": "DDR_DQS1_P",
             "DQS1_C_A": "DDR_DQS1_N", "DMI0_A": "DDR_DM0", "DMI1_A": "DDR_DM1", "RESET_N": "DDR_RESET_N",
             "ZQ0": "DDR_ZQ0", "CK_T_A": "DDR_CK_P", "CK_C_A": "DDR_CK_N", "CKE0_A": "DDR_CKE0",
             "CS0_A": "DDR_CS0", "ODT_CA_A": "NVCC_DRAM", "ODT_CA_B": "NVCC_DRAM",  # Nano does not drive ODT_CA: tie to VDD2
             "CKE0_B": "DDR_CHB_OFF", "CS0_B": "DDR_CHB_OFF"})   # unused channel B: CKE/CS held low
dnet.update({f"CA{i}_A": f"DDR_CA{i}" for i in range(6)})
for ball, nm_, ty in LP:
    if nm_ in ("VSS", "VDD1", "VDD2", "VDDQ"):
        dnet[f"{nm_}_{ball}"] = {"VSS": "GND", "VDD1": "VDD_1P8", "VDD2": "NVCC_DRAM", "VDDQ": "NVCC_DRAM"}[nm_]
place(K["ddr"], "U3", "LPDDR4_x32", ddn, dnet, (700, 330),
      TODO="channel B unused (Nano is 16-bit); ZQ1 (A8) is NC on single-rank parts, present only on dual-rank (Micron 200b datasheet Fig 4/5); see docs/schematic-todo.md")
res("10k", "DDR_CHB_OFF", "GND", (700, 480))
for i, a in enumerate(["DRAM_ZN", "DDR_ZQ0"]):
    mid = f"{a}_M"
    res("120R", a, mid, (780 + 12 * i, 400))
    res("120R", mid, "GND" if a == "DRAM_ZN" else "NVCC_DRAM", (780 + 12 * i, 420))   # ZQ0 to VDD2 (HDG Table 3 #2)
res("10k", "DDR_RESET_N", "GND", (780, 440))   # HDG Table 3 #3

# =============================================================== Ethernet PHY RTL8201F
# (pins: Realtek RTL8201F Rev 1.4 sec 6, QFN-32). No magjack on this card: the MDI pairs end on
# unpopulated DNP pads (ETH_PADS, below).
phy_spec = ["7|AVDD33_7:power_in", "30|AVDD33_30:power_in", "14|DVDD33:power_in", "2|AVDD10OUT:power_out",
            "29|DVDD10OUT:passive", "EP|EP:power_in",
            "3|MDI0_P:output", "4|MDI0_N:output", "5|MDI1_P:input", "6|MDI1_N:input", "1|RSET:passive",
            "31|CKXTAL1:input", "32|CKXTAL2:output",
            "16|TXD0:input", "17|TXD1:input", "18|TXD2:input", "19|TXD3:input", "20|TXEN:input",
            "9|RXD0:output", "10|RXD1:output", "11|RXD2_INTB:output", "12|RXD3_CLK_CTL:output", "8|RXDV:output",
            "26|CRS_DV:output", "28|RXER:output", "27|COL:output", "13|RXC:output",
            "15|TXC_REFCLK:bidirectional", "22|MDC:input", "23|MDIO:bidirectional", "21|PHYRSTB:input",
            "24|LED0_PHYAD0:passive", "25|LED1_PHYAD1:bidirectional"]
ph = ic("RTL8201F-VB-CG", "U", phy_spec)
QX, QY = 900, 330
place(K["phy"], "U4", "RTL8201F-VB-CG", ph, {
    "AVDD33_7": "VDD_3V3", "AVDD33_30": "VDD_3V3", "DVDD33": "VDD_3V3", "AVDD10OUT": "PHY_DVDD10",
    "DVDD10OUT": "PHY_DVDD10", "EP": "GND",
    "MDI0_P": "ETH_TXP", "MDI0_N": "ETH_TXN", "MDI1_P": "ETH_RXP", "MDI1_N": "ETH_RXN", "RSET": "PHY_RBIAS",
    "CKXTAL1": "PHY_XI", "CKXTAL2": "PHY_XO", "TXD0": "RMII_TXD0", "TXD1": "RMII_TXD1", "TXEN": "RMII_TXEN",
    "RXD0": "RMII_RXD0", "RXD1": "RMII_RXD1", "CRS_DV": "RMII_CRS_DV", "TXC_REFCLK": "RMII_REFCLK",
    "RXDV": "PHY_RMII_SEL",   # RXDV/RMII strap: 4k7 pull-up = RMII mode
    "MDC": "ENET_MDC", "MDIO": "ENET_MDIO", "PHYRSTB": "PHY_RST_B", "LED0_PHYAD0": "GND",
}, (QX, QY), TODO="REF_CLK direction; see docs/schematic-todo.md")
cap("PHY_DVDD10", "1u", (QX + 40, QY + 60))
cap("VDD_3V3", "100n", (QX + 52, QY + 60))
# RSET = 2.49k 1% (RTL8201F ref designs): 120R + (4k7 || 4k7) = 2.47k
res("120R", "PHY_RBIAS", "PHY_RB_M", (QX + 64, QY + 60))
res("4k7", "PHY_RB_M", "GND", (QX + 76, QY + 60))
res("4k7", "PHY_RB_M", "GND", (QX + 76, QY + 72))
res("10k", "ENET_MDIO", "VDD_3V3", (QX + 88, QY + 60))
res("10k", "PHY_RST_B", "VDD_3V3", (QX + 100, QY + 60))
res("4k7", "PHY_RMII_SEL", "VDD_3V3", (QX + 112, QY + 60))
# The HR911130A magjack (J1) is gone from this card. The PHY and everything that serves it stay:
# the four MDI contacts end on unpopulated DNP pads a few millimetres from the QFN, which keeps the
# RMII/MDIO side complete and leaves the decision about where Ethernet physically leaves the board
# open -- a magjack on a later revision, or two pairs on a wider backplane connector. Until that is
# decided the card has no Ethernet port, only an Ethernet PHY (docs/requirements.md, design.md).
#
# No LED pads: the magjack's LED pins were never wired either (10/100 link/activity would have to
# come off LED0_PHYAD0 / LED1_PHYAD1, and LED0 is held at GND as the PHY-address strap).
# The two centre taps are the only other nets a magjack needs, so they get a pad each: the
# chip-side tap is the 3V3 the transformer is biased from, the line-side tap the chassis return.
ETH_PADS = [("TP1", "ETH_TXP", "MDI0+ : TX pair, pin 1/2 of a future 8P8C"),
            ("TP2", "ETH_TXN", "MDI0- : TX pair, pin 1/2 of a future 8P8C"),
            ("TP3", "ETH_RXP", "MDI1+ : RX pair, pin 3/6 of a future 8P8C"),
            ("TP4", "ETH_RXN", "MDI1- : RX pair, pin 3/6 of a future 8P8C"),
            ("TP5", "VDD_3V3", "magjack chip-side centre tap (HR911130A pin 1)"),
            ("TP6", "GND", "magjack line-side centre tap / shield (HR911130A pins 10, SH)")]
for _i, (_ref, _net, _why) in enumerate(ETH_PADS):
    testpad(_ref, _net, (QX + 160 + 14 * (_i % 3), QY + 20 * (_i // 3)),
            f"DNP Ethernet breakout, {_why}")

# =============================================================== USB-C (5V in, UFP/SDP) + ESD
# HRO TYPE-C-31-M-12 (C165948), 16 signal pins + 4 shield; numbering per kingkevin/qeda_library transcription of the
# LCSC datasheet (NOT checked against the PDF directly).
usb_spec = ["1|GND_A1:power_in", "2|GND_B12:power_in", "15|GND_B1:power_in", "16|GND_A12:power_in",
            "3|VBUS_A4:power_in", "4|VBUS_B9:power_in", "13|VBUS_B4:power_in", "14|VBUS_A9:power_in",
            "6|CC1:passive", "12|CC2:passive", "8|DP_A6:passive", "9|DN_A7:passive", "10|DP_B6:passive",
            "7|DN_B7:passive", "11|SBU1:passive", "5|SBU2:passive",
            "17|SHIELD_1:passive", "18|SHIELD_2:passive", "19|SHIELD_3:passive", "20|SHIELD_4:passive"]
us = ic("USB_C_TYPE-C-31-M-12", "J", usb_spec)
UX, UY = 400, 760
place(K["usbc"], "J2", "USB_C_TYPE-C-31-M-12", us, {
    "GND_A1": "GND", "GND_A12": "GND", "GND_B1": "GND", "GND_B12": "GND",
    "SHIELD_1": "GND", "SHIELD_2": "GND", "SHIELD_3": "GND", "SHIELD_4": "GND",
    "VBUS_A4": "USB_VBUS", "VBUS_A9": "USB_VBUS", "VBUS_B4": "USB_VBUS", "VBUS_B9": "USB_VBUS",
    "CC1": "USB_CC1", "CC2": "USB_CC2", "DP_A6": "USB_DP", "DP_B6": "USB_DP", "DN_A7": "USB_DN", "DN_B7": "USB_DN",
}, (UX, UY), TODO="pad numbering from third-party transcription of LCSC datasheet; verify")
for _i in range(3):   # USB1_VBUS: 30k series to VBUS (HDG Table 8 #2) = 3x10k
    res("10k", "USB_VBUS" if _i == 0 else f"VBUS_R{_i}", "USB1_VBUS_R" if _i == 2 else f"VBUS_R{_i + 1}", (UX + 200 + 12 * _i, UY))
res("4k7", "USB_CC1", "GND", (UX + 60, UY))
res("4k7", "USB_CC2", "GND", (UX + 72, UY))
cap("USB_VBUS", "1u", (UX + 84, UY))
# The board is powered from the backplane 24 V (docs/backplane.md); USB-C is data/OTG only. Fit R0R
# (DNP by default) to bench-power the board from USB-C instead, with the backplane unplugged.
res("0R", "USB_VBUS", "VBUS_5V", (UX + 96, UY), dnp=True,
    Note="DNP: fit only to bench-power the board from USB-C with the backplane unplugged")
esd = ic("USBLC6-2SC6", "U", ["1|IO1_A:passive", "2|GND:power_in", "3|IO2_A:passive", "4|IO2_B:passive",
                              "5|VBUS:power_in", "6|IO1_B:passive"])
place(K["esd"], "U5", "USBLC6-2SC6", esd, {"IO1_A": "USB_DP", "IO1_B": "USB_DP_SOC", "IO2_A": "USB_DN",
      "IO2_B": "USB_DN_SOC", "GND": "GND", "VBUS": "USB_VBUS"}, (UX + 120, UY))
# TXRTUNE 200R (HDG Table 8 #1): (2x120R) || 1k5 || 4k7 = 198.2R (-0.9 %)
res("120R", "USB_TXRTUNE", "USB_TXR_M", (UX + 160, UY))
res("120R", "USB_TXR_M", "GND", (UX + 172, UY))
res("1k5", "USB_TXRTUNE", "GND", (UX + 184, UY))
res("4k7", "USB_TXRTUNE", "GND", (UX + 196, UY + 12))
# TSENSOR_RES_EXT: 100k 1% to GND (HDG Table 11)
res("100k", "TSENSOR_RES", "GND", (UX + 210, UY + 12))

# =============================================================== microSD (USDHC2)
sd_spec = ["1|DAT2:bidirectional", "2|DAT3:bidirectional", "3|CMD:bidirectional", "4|VDD:power_in",
           "5|CLK:input", "6|VSS:power_in", "7|DAT0:bidirectional", "8|DAT1:bidirectional",
           "9|CD:passive", "10|CD_COM:passive", "11|SHIELD:passive"]
sdn = ic("microSD_104031-0811", "J", sd_spec)
SX, SY = 600, 760
place(K["sd"], "J3", "microSD_104031-0811", sdn, {"DAT2": "SD_D2", "DAT3": "SD_D3", "CMD": "SD_CMD",
      "VDD": "NVCC_SD2", "CLK": "SD_CLK", "VSS": "GND", "DAT0": "SD_D0", "DAT1": "SD_D1", "CD": "SD_CD_B",
      "CD_COM": "GND", "SHIELD": "GND"}, (SX, SY), TODO="pins 1-8 per SD standard; CD/CD_COM/SHIELD pads 9-11 placeholder (Molex PDF has no pin map)")
for i, n_ in enumerate(["SD_CMD", "SD_D0", "SD_D1", "SD_D2", "SD_D3"]):
    res("10k", n_, "NVCC_SD2", (SX + 50 + 12 * i, SY))
res("10k", "SD_CD_B", "VDD_3V3", (SX + 50 + 60, SY))

# =============================================================== UART console (JST-SH) + debug pads
j4 = {"1": "GND", "2": "VDD_3V3", "3": "UART2_TXD", "4": "UART2_RXD"}
add(K["j4"], "J4", "Conn_4", j4, (800, 760), TODO="verify JST-SH pin order vs Qwiic/console convention")
# Debug access with no BOM line: the 7-pin JST-SH (J5, SM07B-SRSS-TB C160406) is gone and the same
# seven signals -- plus a 3V3 service pad -- come out on unpopulated DNP pads near the SoC instead.
# Same signal set as the old header, so an existing fly-lead harness still fits if someone tacks a
# connector on: TMS, TCK, TDI, TDO, nRST, VREF, GND.
#
# TP12 is VDD_1P8, not 3V3, and that is the pad a probe must take its VREF from: NVCC_JTAG is the
# 1.8 V bank (POWER_NET above), so JTAG here is 1.8 V logic. TP13 is 3V3 for the probe's
# target-power sense only -- it is NOT the JTAG reference. TMS/TCK double as SWDIO/SWCLK, so the
# same eight pads serve SWD.
#
# None of this is needed to program the card: the USB serial-download path is unchanged (BOOT_MODE
# 0001 via the DNP 0R strap at BOOT_MODE0, then USB-C J2 into the SoC's SDP ROM loader).
DEBUG_PADS = [("TP7", "JTAG_TMS", "JTAG TMS / SWD SWDIO (1.8 V)"),
              ("TP8", "JTAG_TCK", "JTAG TCK / SWD SWCLK (1.8 V)"),
              ("TP9", "JTAG_TDI", "JTAG TDI (1.8 V)"),
              ("TP10", "JTAG_TDO", "JTAG TDO (1.8 V)"),
              ("TP11", "POR_B", "nRST: SoC POR_B, open-drain from the PMIC"),
              ("TP12", "VDD_1P8", "VREF: the NVCC_JTAG bank rail -- probe level reference"),
              ("TP13", "VDD_3V3", "3V3 service rail (target-power sense), not the JTAG reference"),
              ("TP14", "GND", "GND")]
for _i, (_ref, _net, _why) in enumerate(DEBUG_PADS):
    testpad(_ref, _net, (860 + 14 * (_i % 4), 760 + 20 * (_i // 4)), f"DNP debug pad, {_why}")
res("10k", "JTAG_MOD", "GND", (920, 800))
res("10k", "JTAG_TCK", "GND", (932, 760))                 # HDG Table 17
res("120R", "JTAG_TMS_SOC", "JTAG_TMS", (944, 760))       # TMS 50R series (HDG Table 6): 2x120R parallel = 60R
res("120R", "JTAG_TMS_SOC", "JTAG_TMS", (944, 772))

# =============================================================== boot mode straps + LED
BX, BY = 400, 640
res("10k", "BOOT_MODE0", "GND", (BX, BY))
res("0R", "BOOT_MODE0", "NVCC_SNVS_1P8", (BX + 12, BY), dnp=True,
    Note="DNP unless Serial Download (BOOT_MODE=0001) wanted")
res("10k", "BOOT_MODE1", "NVCC_SNVS_1P8", (BX + 24, BY))
res("10k", "BOOT_MODE2", "GND", (BX + 36, BY))
res("10k", "BOOT_MODE3", "GND", (BX + 48, BY))
res("1k5", "VDD_3V3", "LED_A", (BX + 70, BY))
add(K["led"], "D1", "LED", {"1": "GND", "2": "LED_A"}, (BX + 82, BY))   # 3V3 power-on indicator

# =============================================================== backplane: DIN 41612 C/2, 32-way
# Amphenol 86094327313755ELF: style C/2, rows a + c loaded, 16 positions each, 2.54 mm, 1.5 A/contact.
# This is the variant on the owner's production card (MS1.5 ADL 5500, marked "AFCI 8609 432 73 13 755
# ELF"). It differs from the ...745ELF this board used to carry in one field of the 8609 ordering key
# -- PERFORMANCE CLASS, 5 = DIN 41612 class 2 against 4 = class 3 -- and in nothing else: same body,
# same 3 mm angled spill, same footprint. docs/backplane.md "Connector variant" has the comparison.
#
# The header is a CARD-EDGE part: its housing overhangs the rear board edge by 7.44 mm and only the
# flanges and the tail field land on the laminate (tools/gen/footprint.py DIN41612_C2_8609).
# Pin assignment is defined by this board (the MS1 reference has no DIN header); see docs/backplane.md.
BP_ROWS = [f"{r}{i}" for r in ("a", "c") for i in range(1, 17)]
BP_PINOUT = {
    # six 24 V contacts (9 A at 1.5 A each; worst-case draw is ~1.4 A) at both ends of the connector
    "a1": "BP_24V", "c1": "BP_24V", "a2": "BP_24V", "c2": "BP_24V", "a16": "BP_24V", "c16": "BP_24V",
    # sixteen GND returns: four bulk, then one per signal in the facing row
    "a3": "GND", "c3": "GND", "a4": "GND", "c4": "GND", "a15": "GND",
    **{f"c{i}": "GND" for i in range(5, 16)},
    # SMBus (3.3 V, level-shifted from the SoC NVCC_I2C 1.8 V bank)
    "a5": "SMBCLK", "a6": "SMBDAT", "a7": "SMBALERT_N",
    # 3-bit slot ID: pulled up here, strapped low by the backplane
    "a8": "BID0", "a9": "BID1", "a10": "BID2",
    "a11": "PRESENT_N",                     # shorted to GND on this card so the backplane sees it
    "a12": "NC", "a13": "NC", "a14": "NC",  # reserved for the backplane spec, not used by this card
}
assert set(BP_PINOUT) == set(BP_ROWS), set(BP_ROWS) ^ set(BP_PINOUT)
bpn = ic("DIN41612_C2_2x16", "J", [f"{p}|{p}:passive" for p in BP_ROWS])
DX, DY = 60, 900
# The stock footprint's equivalence to the Amphenol part is no longer an assumption: every pad, both
# flange holes and the body outline are checked against FCI drawing C-8609-2003 rev G in
# tests/test_pcb.py::test_stock_din41612_footprint_matches_the_amphenol_drawing, so the TODO is gone.
place(K["din"], "J6", "DIN41612_C2_2x16", bpn, BP_PINOUT, (DX, DY))
res("0R", "PRESENT_N", "GND", (DX + 60, DY))          # card-present strap (DNP to disable)
res("4k7", "SMBCLK", "VDD_3V3", (DX + 72, DY))        # SMBus pull-ups; DNP if the backplane master
res("4k7", "SMBDAT", "VDD_3V3", (DX + 84, DY))        # provides them
res("10k", "SMBALERT_N", "VDD_3V3", (DX + 96, DY))
for _i, _b in enumerate(("BID0", "BID1", "BID2")):    # slot ID pull-ups
    res("10k", _b, "VDD_3V3", (DX + 108 + 12 * _i, DY))

# =============================================================== 24 V input + 24 V -> 5 V buck
# BP_24V -> series Schottky (reverse polarity / backfeed block) -> P24V (board 24 V) -> TPS5430 -> 5 V.
PWX, PWY = 60, 980
add(K["fly"], "D6", "D", {"1": "P24V", "2": "BP_24V"}, (PWX, PWY))   # 100 V: sees the field surge
add(K["tvs"], "D8", "D", {"1": "P24V", "2": "GND"}, (PWX + 8, PWY))  # bidirectional: no polarity
cap("P24V", "10u/50V", (PWX + 20, PWY))
cap("P24V", "10u/50V", (PWX + 32, PWY))
cap("P24V", "100n/50V", (PWX + 44, PWY))
bkn = ic("TPS5430DDAR", "U", ["1|BOOT:passive", "2|NC1:no_connect", "3|NC2:no_connect",
                              "4|VSENSE:input", "5|EN:input", "6|GND:power_in",
                              "7|VIN:power_in", "8|PH:output", "9|GNDPAD:power_in"])
place(K["buck"], "U6", "TPS5430DDAR", bkn,
      {"BOOT": "BUCK_BOOT", "VSENSE": "BUCK_FB", "GND": "GND", "VIN": "P24V",
       "PH": "BUCK_PH", "GNDPAD": "GND"}, (PWX + 70, PWY),
      TODO="EN left floating = always on (internal pull-up current source); do not tie to the 24 V rail")
cap("BUCK_BOOT", "10n", (PWX + 140, PWY), net2="BUCK_PH")
_cnt["L"] += 1
add(K["ind15"], f"L{_cnt['L']}", "L", {"1": "BUCK_PH", "2": "VBUS_5V"}, (PWX + 152, PWY))
# Catch diode. TI's reference uses a 40 V part (B340A), but the 24 V entry TVS clamps at 53.3 V, so a
# 40 V diode would avalanche inside its own protection envelope. Same 100 V SS210 as the field flyback:
# one BOM line, no 40 V part anywhere, at the cost of ~0.3 W more (Vf 0.85 V at 2 A vs 0.55 V) -- give
# this SMA real copper, it is the dominant loss in the converter (docs/backplane.md).
add(K["fly"], "D7", "D", {"1": "BUCK_PH", "2": "GND"}, (PWX + 164, PWY))
# The TPS5430 is internally compensated: the output needs 20-60 mOhm of ESR, which ceramics do not
# provide. 220 uF / 30 mOhm polymer (ESRmax = 1/(2*pi*Cout*fco) = 59 mOhm), plus a ceramic bypass.
_cnt["C"] += 1
add(K["cout"], f"C{_cnt['C']}", "C", {"1": "VBUS_5V", "2": "GND"}, (PWX + 176, PWY))
cap("VBUS_5V", "100n", (PWX + 188, PWY))
# VSENSE = 1.221 V: (10k + 4k7) / 4k7 -> 1.221 * (1 + 14.7/4.7) = 5.04 V
res("10k", "VBUS_5V", "BUCK_FB_T", (PWX + 200, PWY))
res("4k7", "BUCK_FB_T", "BUCK_FB", (PWX + 212, PWY))
res("4k7", "BUCK_FB", "GND", (PWX + 224, PWY))
# field 24 V for the discrete outputs and the 4-20 mA loops; F1 position (fit a fuse in place of the 0R)
res("0R", "P24V", "P24V_FIELD", (PWX + 236, PWY), Note="F1 position: fit a fuse for field wiring")

# =============================================================== andon stack (top side, front corner)
# Active low: GPIO sinks the LED. 120R from 3V3 gives ~11 mA red / ~2.5 mA green-white (Vf ~3.0 V).
ANX, ANY = 60, 1060
for _i, (_ref, _k, _net) in enumerate((("D2", "ledr", "ANDON_R"), ("D3", "ledy", "ANDON_Y"),
                                       ("D4", "ledg", "ANDON_G"), ("D5", "ledw", "ANDON_W"))):
    res("120R", "VDD_3V3", f"{_net}_A", (ANX + 30 * _i, ANY))
    add(K[_k], _ref, "LED", {"1": _net, "2": f"{_net}_A"}, (ANX + 30 * _i + 12, ANY))

# =============================================================== field digital I/O
# Outputs: low-side HL2310A (60 V), 120R gate series + 100k pulldown (off at reset), flyback from the
# drain to the port's own +24 V contact. Inputs: 4k7/750R divider into a 74HC14 Schmitt inverter.
FIX, FIY = 60, 1120
D_FLYBACK = 15                       # D15 .. D15+N_DO-1
D_DI_CLAMP = D_FLYBACK + N_DO        # one Schottky clamp per digital input
D_AI_CLAMP = D_DI_CLAMP + N_DI       # two clamps per 4-20 mA input
fetn = ic("HL2310A", "Q", ["1|G:input", "2|S:passive", "3|D:passive"])
for _i in range(N_DO):
    place(K["fet"], f"Q{_i + 1}", "HL2310A", fetn,
          {"G": f"DO{_i}_GR", "S": "GND", "D": f"DO{_i}"}, (FIX + 60 * _i, FIY),
          TODO="SOT-23 1=G 2=S 3=D; Rds(on) at Vgs=3.3 V not published (docs/field-io.md)")
    res("120R", f"DO{_i}_G", f"DO{_i}_GR", (FIX + 60 * _i + 20, FIY + 20))
    res("100k", f"DO{_i}_GR", "GND", (FIX + 60 * _i + 32, FIY + 20))
    add(K["fly"], f"D{D_FLYBACK + _i}", "D", {"1": "P24V_FIELD", "2": f"DO{_i}"}, (FIX + 60 * _i + 44, FIY + 20))

# Digital inputs: 74HC14 hex Schmitt inverter, one package per six-channel port, run at 3.3 V off
# NVCC_NAND so its output swing matches the GPIO bank it drives. Firmware inverts (DIn_N).
#
#   DIn_FLD --[R 4k7 1206]--+--[1k5 || 1k5 = 750R]-- GND
#                           +-- 100n -- GND          (anti-aliasing / EMI, tau = 65 us)
#                           +-- 1N5819WS -- +3V3     (clamp: the node reaches 4.1 V at 30 V in)
#                           +-- 74HC14 nA  ->  nY = DIn_N
#
# Divider ratio k = 750 / 5450 = 0.1376. 24 V -> 3.30 V, 30 V -> 4.13 V (clamped). The chain is
# 5.45 kOhm, i.e. 2.75 mA at 15 V, which is what makes this an IEC 61131-2 *Type 1* load
# (>= 2 mA) rather than the 209 uA of the previous 100k/14.7k divider. That current is also why the
# top resistor is a 1206: 136 mW at 28.8 V is 2x what an 0402 may dissipate.
# Thresholds: see docs/field-io.md for the full worst-case table and the documented deviation.
hcn = ic("74HC14", "U", ["1|1A:input", "2|1Y:output", "3|2A:input", "4|2Y:output", "5|3A:input",
                         "6|3Y:output", "7|GND:power_in", "8|4Y:output", "9|4A:input",
                         "10|5Y:output", "11|5A:input", "12|6Y:output", "13|6A:input",
                         "14|VCC:power_in"])
# Refdes are explicit, not U(12 + p): U13 is the second ADS1115 and U14 the second op-amp, so a
# second Schmitt package counted off 12 would collide with one of them (tests/test_schematic.py
# test_structural_invariants catches that, but only after it has silently merged two parts).
HC14_REFS = ("U12", "U19")
for _p in range((N_DI + 5) // 6):
    _n = min(6, N_DI - 6 * _p)
    place(K["hc14"], HC14_REFS[_p], "74HC14", hcn,
          {"VCC": "VDD_3V3", "GND": "GND",
           **{f"{_g + 1}A": f"DI{6 * _p + _g}" for _g in range(_n)},
           **{f"{_g + 1}Y": f"DI{6 * _p + _g}_N" for _g in range(_n)}},
          (FIX, FIY + 60 + 90 * _p),
          TODO="inverting: a closed field contact reads 0. 3.3 V thresholds are interpolated "
               "between the datasheet's 2.0 V and 4.5 V rows (docs/field-io.md)")
    cap("VDD_3V3", "100n", (FIX + 60, FIY + 60 + 90 * _p))
for _i in range(N_DI):
    res("4k7 1206", f"DI{_i}_FLD", f"DI{_i}", (FIX + 60 * _i, FIY + 240))
    res("1k5", f"DI{_i}", "GND", (FIX + 60 * _i + 12, FIY + 240))     # two in parallel = 750R
    res("1k5", f"DI{_i}", "GND", (FIX + 60 * _i + 24, FIY + 240))
    cap(f"DI{_i}", "100n", (FIX + 60 * _i + 36, FIY + 240))
    add(K["clamp"], f"D{D_DI_CLAMP + _i}", "D", {"1": "VDD_3V3", "2": f"DI{_i}"}, (FIX + 60 * _i + 48, FIY + 240))

# =============================================================== field I/O: RS-422 A and B
# SP3077EEN-L/TR, SOIC-8, 3.3 V, full duplex, driver and receiver permanently enabled (the 8-pin
# package has no DE//RE pins). True fail-safe on open, shorted and idle-terminated inputs, so no bias
# network is needed -- only the 120 R termination across each receive pair.
RSX, RSY = 60, 1220
rsn = ic("SP3077EEN", "U", ["1|VCC:power_in", "2|RO:output", "3|DI:input", "4|GND:power_in",
                            "5|Y:output", "6|Z:output", "7|B:input", "8|A:input"])
ptv = ic("PSM712", "D", ["1|IO1:passive", "2|IO2:passive", "3|COM:power_in"])
for _i, (_ref, _p, _uart) in enumerate((("U7", "A", "UART1"), ("U8", "B", "UART3"))):
    place(K["rs422"], _ref, "SP3077EEN", rsn,
          {"VCC": "VDD_3V3", "GND": "GND", "DI": f"{_uart}_TXD", "RO": f"{_uart}_RXD",
           "Y": f"TX{_p}_P", "Z": f"TX{_p}_N", "A": f"RX{_p}_P", "B": f"RX{_p}_N"},
          (RSX, RSY + 90 * _i),
          TODO="pinout 1 VCC 2 RO 3 DI 4 GND 5 Y 6 Z 7 B 8 A is the 75179 full-duplex assignment "
               "(MaxLinear 265DSR00 Table 16, matching the Exar SP3490 SOIC-8 table). It is NOT the "
               "half-duplex MAX485 order (VCC on 8, GND on 5) - confirm against the primary PDF")
    cap("VDD_3V3", "100n", (RSX + 60, RSY + 90 * _i))
    res("120R", f"RX{_p}_P", f"RX{_p}_N", (RSX + 72, RSY + 90 * _i))   # receive-pair termination
    # PSM712: pin 3 = common, pins 1/2 = the two protected lines. One array per differential pair.
    place(K["pairtvs"], f"D{9 + 2 * _i}", "PSM712", ptv,
          {"IO1": f"TX{_p}_P", "IO2": f"TX{_p}_N", "COM": "GND"}, (RSX + 84, RSY + 90 * _i))
    place(K["pairtvs"], f"D{10 + 2 * _i}", "PSM712", ptv,
          {"IO1": f"RX{_p}_P", "IO2": f"RX{_p}_N", "COM": "GND"}, (RSX + 100, RSY + 90 * _i))

# =============================================================== field I/O: 4-20 mA in and out
# In:  field current -> AIn pin -> 120 R shunt -> GND; the ADS1115 taps the shunt through 4k7 + 100n
#      (anti-alias; the ADC input is high impedance so the series R adds no error). PGA = +/-4.096 V,
#      so 4-20 mA reads 0.48-2.40 V, 125 uV/LSB = 1.04 uA.
# Out: the board sources the loop from P24V_FIELD and regulates it with a ground-referenced low-side
#      sink: MCP4728 (0-2.048 V) -> TLV9002 -> HL2310A gate, 2 x 120 R = 60 R sense in the source.
#      20 mA needs 1.20 V of setpoint, inside the DAC's internal 2.048 V reference at gain 1.
N_AI, N_AO = 8, 4
AX, AY = 60, 1400
adcn = ic("ADS1115", "U", ["1|ADDR:input", "2|ALERT:open_collector", "3|GND:power_in",
                           "4|AIN0:input", "5|AIN1:input", "6|AIN2:input", "7|AIN3:input",
                           "8|VDD:power_in", "9|SDA:bidirectional", "10|SCL:input"])
# Two ADS1115: ADDR to GND = 0x48 and ADDR to VDD = 0x49, so the eight 4-20 mA inputs are four
# single-ended channels each with nothing left over.
for _k, (_ref, _addr) in enumerate((("U9", "GND"), ("U13", "VDD_3V3"))):
    place(K["adc"], _ref, "ADS1115", adcn,
          {"ADDR": _addr, "GND": "GND", "VDD": "VDD_3V3", "SDA": "FIO_SDA", "SCL": "FIO_SCL",
           **{f"AIN{_c}": (f"AI{4 * _k + _c}_S" if 4 * _k + _c < N_AI else "GND") for _c in range(4)}},
          (AX + 300 * _k, AY),
          TODO="ADDR GND = 0x48, ADDR VDD = 0x49; ALERT/RDY unused; re-quote C37593 "
               "(LCSC pricing/authenticity warnings)")
    cap("VDD_3V3", "100n", (AX + 60 + 300 * _k, AY))
dacn = ic("MCP4728", "U", ["1|VDD:power_in", "2|SCL:input", "3|SDA:bidirectional", "4|LDAC:input",
                           "5|RDY:open_collector", "6|VOUTA:output", "7|VOUTB:output",
                           "8|VOUTC:output", "9|VOUTD:output", "10|VSS:power_in"])
place(K["dac"], "U10", "MCP4728", dacn,
      {"VDD": "VDD_3V3", "VSS": "GND", "SCL": "FIO_SCL", "SDA": "FIO_SDA", "LDAC": "DAC_LDAC",
       **{f"VOUT{'ABCD'[_c]}": f"AO{_c}_SET" for _c in range(N_AO)}}, (AX + 120, AY),
      TODO="I2C address 0x60 (EEPROM, reprogrammable); LDAC must be GPIO-driven for address writes")
cap("VDD_3V3", "100n", (AX + 180, AY))
cap("VDD_3V3", "1u", (AX + 192, AY))
opn = ic("TLV9002", "U", ["1|OUTA:output", "2|INA_N:input", "3|INA_P:input", "4|VM:power_in",
                          "5|INB_P:input", "6|INB_N:input", "7|OUTB:output", "8|VP:power_in"])
for _k, _ref in enumerate(("U11", "U14")[:(N_AO + 1) // 2]):
    _a, _b = 2 * _k, 2 * _k + 1
    place(K["opa"], _ref, "TLV9002", opn,
          {"VP": "VBUS_5V", "VM": "GND",
           "INA_P": f"AO{_a}_SET", "INA_N": f"AO{_a}_SNS", "OUTA": f"AO{_a}_GATE",
           "INB_P": f"AO{_b}_SET", "INB_N": f"AO{_b}_SNS", "OUTB": f"AO{_b}_GATE"},
          (AX + 240 + 120 * _k, AY),
          TODO="on 5 V, not the 24 V field rail: caps the FET gate at 5 V (Vgs max +/-20 V)")
    cap("VBUS_5V", "100n", (AX + 300 + 120 * _k, AY))
res("4k7", "FIO_SCL", "VDD_3V3", (AX + 312, AY))     # bit-banged field I2C pull-ups
res("4k7", "FIO_SDA", "VDD_3V3", (AX + 324, AY))
for _i in range(N_AI):
    res("120R", f"AI{_i}", "GND", (AX + 60 * _i, AY + 60))            # 4-20 mA shunt
    res("4k7", f"AI{_i}", f"AI{_i}_S", (AX + 60 * _i + 12, AY + 60))
    cap(f"AI{_i}_S", "100n", (AX + 60 * _i + 24, AY + 60))
    add(K["clamp"], f"D{D_AI_CLAMP + 2 * _i}", "D", {"1": "VDD_3V3", "2": f"AI{_i}_S"},
        (AX + 60 * _i + 36, AY + 60))
    add(K["clamp"], f"D{D_AI_CLAMP + 1 + 2 * _i}", "D", {"1": f"AI{_i}_S", "2": "GND"},
        (AX + 60 * _i + 48, AY + 60))
for _i in range(N_AO):
    place(K["fet"], f"Q{N_DO + 1 + _i}", "HL2310A", fetn,
          {"G": f"AO{_i}_GR", "S": f"AO{_i}_SNS", "D": f"AO{_i}"}, (AX + 120 * _i, AY + 120))
    res("120R", f"AO{_i}_GATE", f"AO{_i}_GR", (AX + 120 * _i + 24, AY + 120))
    cap(f"AO{_i}_GATE", "100n", (AX + 120 * _i + 36, AY + 120), net2=f"AO{_i}_SNS")   # loop compensation
    res("120R", f"AO{_i}_SNS", "GND", (AX + 120 * _i + 48, AY + 120))                 # 2 x 120R = 60R
    res("120R", f"AO{_i}_SNS", "GND", (AX + 120 * _i + 60, AY + 120))

# =============================================================== field I/O: CAN FD x 2
# The i.MX 8M Nano has no CAN controller of any kind, so each bus is an MCP2518FD (SPI, CAN FD,
# 2.7-5.5 V) on ECSPI1 plus an SN65HVD230 3.3 V transceiver. Both controllers share SCLK/MOSI/MISO
# and have their own GPIO chip select and interrupt (SIGNAL_NET above).
CX, CY = 60, 1560
cann = ic("MCP2518FD", "U", ["1|TXCAN:output", "2|RXCAN:input", "3|CLKO:output", "4|INT_N:open_collector",
                             "5|OSC2:output", "6|OSC1:input", "7|VSS:power_in", "8|INT1_N:open_collector",
                             "9|INT0_N:open_collector", "10|SCK:input", "11|SDI:input",
                             "12|SDO:tri_state", "13|CS_N:input", "14|VDD:power_in"])
trxn = ic("SN65HVD230", "U", ["1|D:input", "2|GND:power_in", "3|VCC:power_in", "4|R:output",
                              "5|VREF:output", "6|CANL:bidirectional", "7|CANH:bidirectional",
                              "8|RS:input"])
for _i in range(N_CAN):
    _b = _i + 1
    place(K["canctl"], f"U{15 + _i}", "MCP2518FD", cann,
          {"VDD": "VDD_3V3", "VSS": "GND", "SCK": "CAN_SCLK", "SDI": "CAN_MOSI", "SDO": "CAN_MISO",
           "CS_N": f"CAN{_b}_CS_N", "INT_N": f"CAN{_b}_INT_N",
           "TXCAN": f"CAN{_b}_TX", "RXCAN": f"CAN{_b}_RX",
           "OSC1": f"CAN{_b}_XI", "OSC2": f"CAN{_b}_XO"}, (CX, CY + 120 * _i),
          TODO="SOIC-14 1 TXCAN 2 RXCAN 3 CLKO 4 INT 5 OSC2 6 OSC1 7 VSS 8 INT1 9 INT0 10 SCK "
               "11 SDI 12 SDO 13 nCS 14 VDD (datasheet DS20006027 Table 1-1). CLKO/INT0/INT1 unused")
    cap("VDD_3V3", "100n", (CX + 60, CY + 120 * _i))
    cap("VDD_3V3", "1u", (CX + 72, CY + 120 * _i))
    # 40 MHz: the MCP2518FD takes 4, 20 or 40 MHz and the CAN FD community wants 20 or 40 (sec 6.1)
    place(K["x40"], ("Y2", "Y4")[_i], "Crystal_4P", x4,
          {"1": f"CAN{_b}_XI", "2": "GND", "3": f"CAN{_b}_XO", "4": "GND"},
          (CX + 90, CY + 120 * _i))
    cap(f"CAN{_b}_XI", "15p", (CX + 150, CY + 120 * _i))
    cap(f"CAN{_b}_XO", "15p", (CX + 162, CY + 120 * _i))
    place(K["cantrx"], f"U{17 + _i}", "SN65HVD230", trxn,
          {"VCC": "VDD_3V3", "GND": "GND", "D": f"CAN{_b}_TX", "R": f"CAN{_b}_RX",
           "CANH": f"CAN{_b}_H", "CANL": f"CAN{_b}_L", "RS": f"CAN{_b}_RS"},
          (CX + 180, CY + 120 * _i),
          TODO="SOIC-8 1 D 2 GND 3 VCC 4 R 5 Vref 6 CANL 7 CANH 8 RS (SLOS346O sec 7). "
               "Vref (VCC/2) left open: no split termination fitted")
    cap("VDD_3V3", "100n", (CX + 240, CY + 120 * _i))
    # RS to GND through 10k = slope-control mode, ~15 V/us: the field cable is unscreened twisted pair
    res("10k", f"CAN{_b}_RS", "GND", (CX + 252, CY + 120 * _i))
    # bus termination: 120 R in series with a fitted 0 R. Depopulate the 0 R on a middle node.
    res("120R", f"CAN{_b}_H", f"CAN{_b}_TERM", (CX + 264, CY + 120 * _i))
    res("0R", f"CAN{_b}_TERM", f"CAN{_b}_L", (CX + 276, CY + 120 * _i),
        Note="CAN bus termination link: depopulate on a node that is not at the end of the bus")
    # same PSM712 array as the RS-422 pairs. 12 V / 7 V standoff sits above the CAN common mode and
    # below the SN65HVD230's -4..+16 V bus absolute maximum, so it protects the transceiver as well.
    place(K["pairtvs"], f"D{13 + _i}", "PSM712", ptv,
          {"IO1": f"CAN{_b}_H", "IO2": f"CAN{_b}_L", "COM": "GND"}, (CX + 288, CY + 120 * _i))

# =============================================================== field jack (docs/field-io.md)
# ONE Glgnet 45048-99M111: 12 ports in a 2 x 6 block, 96 contacts + 24 LED pins + 4 shield tabs.
# Pad numbering is the generated footprint's: port p contact n = pad (p-1)*8 + n, upper-row ports
# 1..6 (the ones with LEDs), lower-row ports 7..12. See tools/gen/footprint.py.
#
# EVERY port has the same supply pair: contact 7 = +24 V field, contact 8 = GND. That leaves six
# signal contacts on three T568 twisted pairs (1-2, 3-6, 4-5). 10/100BASE-TX uses only 1,2,3,6, so
# a patch lead plugged into a field port by mistake puts nothing on the pairs an Ethernet port would
# drive -- which still matters now the magjack is gone, because the PHY's MDI pairs are on pads and
# some later revision will terminate them in an 8P8C. And a 6P6C/4P4C plug jammed into an 8P8C jack
# bridges the middle contacts, never 7 and 8.
RJ_PORTS = 12
RJ_LED_PORTS = 6            # only the six upper jacks have LED pins (4 each)
RJ_V, RJ_G = "P24V_FIELD", "GND"
PORT_FN = {
    # port: {contact: net}. Contacts 7/8 are added below for every port.
    1: {1: "TXA_P", 2: "TXA_N", 3: "RXA_P", 4: "CAN1_H", 5: "CAN1_L", 6: "RXA_N"},
    2: {1: "TXB_P", 2: "TXB_N", 3: "RXB_P", 4: "CAN2_H", 5: "CAN2_L", 6: "RXB_N"},
    3: {n: f"DO{n - 1}" for n in range(1, 7)},
    4: {n: f"DI{n - 1}_FLD" for n in range(1, 7)},
    5: {n: f"AI{n - 1}" for n in range(1, 7)},
    # pairs 1-2 and 3-6 carry the four current outputs, pair 4-5 the last two current inputs
    6: {1: "AO0", 2: "AO1", 3: "AO2", 6: "AO3", 4: "AI6", 5: "AI7"},
    # Port 7 (first of the lower row) is the second six digital inputs. It exists because removing
    # the Ethernet magjack and the JTAG header freed ~380 mm2 of F.Cu, which is more than the
    # ~130 mm2 a second 74HC14 front end costs. Inputs, not outputs: see N_DI above.
    7: {n: f"DI{n + 5}_FLD" for n in range(1, 7)},
}
assert set(PORT_FN) <= set(range(1, RJ_PORTS + 1))
RJ_PINOUT = {}
for _p in range(1, RJ_PORTS + 1):
    fn = PORT_FN.get(_p, {})
    for _n in range(1, 9):
        RJ_PINOUT[(_p, _n)] = {7: RJ_V, 8: RJ_G}.get(_n) or fn.get(_n, "NC")
rjf = ic("RJ45_2x6_12port", "J",
         [f"{(p - 1) * 8 + n}|P{p}_{n}:passive" for p in range(1, RJ_PORTS + 1) for n in range(1, 9)]
         + [f"{96 + (p - 1) * 4 + k}|P{p}_LED{k}:passive"
            for p in range(1, RJ_LED_PORTS + 1) for k in range(1, 5)]
         + [f"{121 + k}|SHIELD{k + 1}:passive" for k in range(4)])
place(K["rjf"], "J7", "RJ45_2x6_12port", rjf,
      {**{f"P{p}_{n}": net for (p, n), net in RJ_PINOUT.items() if net != "NC"},
       # the metal shell: four tabs, all to board GND (this card has no separate chassis net)
       **{f"SHIELD{k + 1}": "GND" for k in range(4)}},
      (FIX + 200, FIY + 320),
      TODO="24 LED pins (2 green LEDs in each upper jack) left unconnected: no GPIOs remain and a "
           "permanently-on indicator would cost 12 resistors for no diagnostic value "
           "(docs/field-io.md 'Port LEDs')")

# power flags (ERC drivers for nets without a power_out pin)
symbols["PWR_FLAG"] = SymbolDef("PWR_FLAG", "#FLG", {1: Unit([Pin("1", "pwr", "power_out", 0, 0, 90, 0)],
                                                           (-0.5, 0.5, 0.5, -0.5))}, value="PWR_FLAG")
# =============================================================== mounting holes (4x M3, pad tied to GND; not in BOM)
symbols["MountingHole_Pad"] = SymbolDef("MountingHole_Pad", "H", {1: Unit([Pin("1", "1", "passive", 0, -5.08, 90)],
                                        (-2.54, 2.54, 2.54, -2.54))}, value="MountingHole_Pad", in_bom=False)
for i in range(4):   # footprint positions at the board corners are set in gen/board.py
    parts.append(Part(f"H{i + 1}", "MountingHole_Pad", "MountingHole_Pad",
                      "MountingHole:MountingHole_3.2mm_M3_Pad_Via", "", nets={"1": "GND"},
                      pos=(800 + 25.4 * i, 800), in_bom=False))

# buck outputs are sensed (FB) not driven, and the backplane/USB inputs have no power_out pin: flag them
FLAGS = ["GND", "VDD_SOC", "VDD_ARM", "VDD_3V3", "VDD_1P8", "NVCC_DRAM", "VBUS_5V",
         "BP_24V", "P24V", "USB_VBUS"]


def write(outdir=ROOT / "kicad", name="imx8nano"):
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    flags = [Part(f"#FLG{i + 1}", "PWR_FLAG", "PWR_FLAG", nets={"1": n}, pos=(20 + 10 * i, 20))
             for i, n in enumerate(FLAGS)]
    d = Design(name, parts + flags, symbols, paper="A0")
    d.symbols[soc_sym.name] = soc_sym
    sch = outdir / f"{name}.kicad_sch"
    sch.write_text(emit_schematic(d))
    (outdir / f"{name}.kicad_pro").write_text(json.dumps(project_json(name), indent=2) + "\n")
    return sch


if __name__ == "__main__":
    print(write(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "kicad"))
