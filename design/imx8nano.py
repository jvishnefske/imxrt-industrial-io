#!/usr/bin/env python3
"""Generate kicad/imx8nano.kicad_sch (+ .kicad_pro) with the gen package.

Parts/values come ONLY from bom/unique_parts.csv. Connectivity = local labels on pin ends;
unused pins get no-connect flags. Items that could not be verified (no datasheet access) are
marked TODO in docs/schematic-todo.md; custom IC symbols (PMIC, LPDDR4, PHY, RJ45, microSD,
USB-C) use PLACEHOLDER pin numbering - verify against datasheets before layout.
"""
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from gen import balls as B, symbol  # noqa: E402
from gen.model import Pin, Unit, SymbolDef, layout_two_sided, two_pin  # noqa: E402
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
         esd=bom_key("USBLC6"), x24="24MHz", x32="32.768kHz", x25="25MHz", usbc=bom_key("USB-C"),
         rj45=bom_key("HR911130A"), sd=bom_key("microSD"), j4=bom_key("SM04B"), j7=bom_key("SM07B"),
         ind=bom_key("2.2uH"), fb=bom_key("BLM18KG"), led=bom_key("LED"))

parts = []
_pos = {"x": 0, "y": 0}
symbols = {}


def add(key, ref, sym, nets, pos, **fields):
    v, fp, lcsc = BOM[key]
    assert lcsc, ref
    parts.append(Part(ref, sym, v, fp, lcsc, nets=nets, pos=pos, fields=fields))
    return parts[-1]


# passives -------------------------------------------------------------
_cnt = {"C": 0, "R": 0, "L": 0, "FB": 0}


def cap(net, val, pos, net2="GND"):
    _cnt["C"] += 1
    add(val, f"C{_cnt['C']}", "C", {"1": net, "2": net2}, pos)


def res(val, n1, n2, pos, **f):
    _cnt["R"] += 1
    add(val, f"R{_cnt['R']}", "R", {"1": n1, "2": n2}, pos, **f)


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
symbols["FB"] = two_pin("FB", "FB", "FB")
led = two_pin("LED", "D", "LED")
led.units[1].pins[0].name, led.units[1].pins[1].name = "K", "A"
symbols["LED"] = led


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


# =============================================================== SoC
rows = B.load_balls()
soc_sym = symbol.build_symbol(rows)
symbols[soc_sym.name] = soc_sym

POWER_NET = {
    "VDD_SOC": "VDD_SOC", "VDD_GPU": "VDD_SOC", "VDD_DRAM": "VDD_SOC", "VDD_ARM": "VDD_ARM",
    "NVCC_DRAM": "NVCC_DRAM",
    "VDD_ANA_0P8": "VDD_0P8_A", "VDD_USB_0P8": "VDD_0P8_A", "VDD_MIPI_0P8": "VDD_0P8_A",
    "VDD_DRAM_PLL_0P8": "VDD_0P8_A", "VDD_ARM_PLL_0P8": "VDD_0P8_A",
    "VDD_ANA0_1P8": "VDD_1P8_A", "VDD_ANA1_1P8": "VDD_1P8_A", "VDD_MIPI_1P8": "VDD_1P8_A",
    "VDD_USB_1P8": "VDD_1P8_A", "VDD_24M_XTAL_1P8": "VDD_1P8_A", "VDD_DRAM_PLL_1P8": "VDD_1P8_A",
    "VDD_ARM_PLL_1P8": "VDD_1P8_A",
    "PVCC0_1P8": "VDD_1P8", "PVCC1_1P8": "VDD_1P8", "PVCC2_1P8": "VDD_1P8",
    "VDD_MIPI_1P2": "VDD_MIPI_1P2",
    "VDD_SNVS_0P8": "VDD_SNVS_0P8", "NVCC_SNVS_1P8": "NVCC_SNVS_1P8",
    "VDD_USB_3P3": "VDD_USB_3P3",
    # IO banks in use at 3V3
    "NVCC_UART": "VDD_3V3", "NVCC_ENET": "VDD_3V3", "NVCC_JTAG": "VDD_3V3", "NVCC_GPIO1": "VDD_3V3",
    "NVCC_CLK": "VDD_3V3", "NVCC_SD2": "NVCC_SD2",
    # NVCC_I2C at 1V8: PMIC I2C bus (TODO-verify PCA9450 I2C level)
    "NVCC_I2C": "VDD_1P8",
    # unused banks parked on 1V8 (TODO-verify against HDG unused-bank rules)
    "NVCC_ECSPI": "VDD_1P8", "NVCC_SAI2": "VDD_1P8", "NVCC_SAI3": "VDD_1P8", "NVCC_SAI5": "VDD_1P8",
    "NVCC_SD1": "VDD_1P8", "NVCC_NAND": "VDD_1P8",
}
SIGNAL_NET = {  # SoC ball name -> net
    "24M_XTALI": "XTAL24_I", "24M_XTALO": "XTAL24_O", "RTC_XTALI": "XTAL32_I", "RTC_XTALO": "XTAL32_O",
    "POR_B": "POR_B", "ONOFF": "PWRON", "PMIC_ON_REQ": "PMIC_ON_REQ", "PMIC_STBY_REQ": "PMIC_STBY_REQ",
    "RTC_RESET_B": "RTC_RESET_B",
    "BOOT_MODE0": "BOOT_MODE0", "BOOT_MODE1": "BOOT_MODE1", "BOOT_MODE2": "BOOT_MODE2", "BOOT_MODE3": "BOOT_MODE3",
    "JTAG_MOD": "JTAG_MOD", "JTAG_TCK": "JTAG_TCK", "JTAG_TMS": "JTAG_TMS", "JTAG_TDI": "JTAG_TDI",
    "JTAG_TDO": "JTAG_TDO",
    "I2C1_SCL": "I2C1_SCL", "I2C1_SDA": "I2C1_SDA",
    "UART2_RXD": "UART2_RXD", "UART2_TXD": "UART2_TXD",
    "GPIO1_IO02": "WDOG_B", "GPIO1_IO04": "SD_VSEL", "GPIO1_IO05": "PHY_RST_B",
    "SD2_CLK": "SD_CLK", "SD2_CMD": "SD_CMD", "SD2_DATA0": "SD_D0", "SD2_DATA1": "SD_D1",
    "SD2_DATA2": "SD_D2", "SD2_DATA3": "SD_D3", "SD2_CD_B": "SD_CD_B",
    "USB1_DP": "USB_DP_SOC", "USB1_DN": "USB_DN_SOC", "USB1_VBUS": "VBUS_5V", "USB1_TXRTUNE": "USB_TXRTUNE",
    "ENET_MDC": "ENET_MDC", "ENET_MDIO": "ENET_MDIO", "ENET_TD0": "RMII_TXD0", "ENET_TD1": "RMII_TXD1",
    "ENET_TX_CTL": "RMII_TXEN", "ENET_RD0": "RMII_RXD0", "ENET_RD1": "RMII_RXD1",
    "ENET_RX_CTL": "RMII_CRS_DV", "ENET_TD2": "RMII_REFCLK",
    "DRAM_ZN": "DRAM_ZN", "DRAM_RESET_N": "DDR_RESET_N",
}
for i in range(16):
    SIGNAL_NET[f"DRAM_DQ{i:02d}"] = f"DDR_DQ{i}"
for i in range(2):
    SIGNAL_NET[f"DRAM_DM{i}"] = f"DDR_DM{i}"
    SIGNAL_NET[f"DRAM_DQS{i}_P"] = f"DDR_DQS{i}_P"
    SIGNAL_NET[f"DRAM_DQS{i}_N"] = f"DDR_DQS{i}_N"

soc_nets, unmapped_pwr, nc_names = {}, [], []
for r in rows:
    n = r["name"]
    if r["group"] == "GND":
        soc_nets[r["ball"]] = "GND"
    elif r["group"] == "POWER":
        if n in POWER_NET:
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


rail("VDD_SOC", 12, 4, 2, 1)
rail("VDD_ARM", 8, 3, 2, 1)
rail("NVCC_DRAM", 10 - 5, 4, 1, 1)           # SoC side; LPDDR4 chip side below
rail("VDD_1P8", 8, 3, 1, 0)
rail("VDD_0P8_A", 4, 2, 1, 0)
rail("VDD_3V3", 6, 2, 1, 0)
rail("NVCC_SD2", 2, 0, 0, 0)
rail("VDD_1P8_A", 2, 0, 0, 0)
rail("VDD_USB_3P3", 1, 0, 0, 0)
# LPDDR4 chip (8 x 100n, 3 x 1u, 1 x 10u): VDD1 1.8 / VDD2+VDDQ 1.1
row("VDD_1P8", [(C[0], 3), (C[1], 1)], X0, y)
y += 22
row("NVCC_DRAM", [(C[0], 5), (C[1], 2), (C[2], 1)], X0, y)
y += 22
# misc (PHY 3V3, USB, SD, xtals): 6 x 100n, 2 x 1u, 2 x 10u, 1 x 22u  (some placed with their blocks)
row("VDD_3V3", [(C[0], 3), (C[1], 2), (C[2], 2), (C[3], 1)], X0, y)
y += 22
row("NVCC_SNVS_1P8", [(C[1], 1), (C[2], 1)], X0, y)
row("VDD_SNVS_0P8", [(C[1], 1), (C[2], 1)], X0 + 40, y)
row("VDD_MIPI_1P2", [(C[0], 1), (C[2], 1)], X0 + 80, y)
y += 22

# =============================================================== PMIC PCA9450B  (pin numbers PLACEHOLDER)
pm_spec = ["VSYS:power_in", "VIN1:power_in", "VIN2:power_in", "VIN3:power_in", "VIN4:power_in",
           "VIN5:power_in", "VIN6:power_in", "VINL1:power_in", "VINL2:power_in", "VINL5:power_in",
           "VIO:power_in", "PWRON:input", "WDOG_B:input", "PMIC_ON_REQ:input", "PMIC_STBY_REQ:input",
           "SCL:input", "SDA:bidirectional", "SD_VSEL:input", "RESET_B:open_collector", "IRQ_B:open_collector",
           "AGND:power_in", "PGND:power_in", "EP:power_in",
           "LX1:passive", "LX2:passive", "LX3:passive", "LX4:passive", "LX5:passive", "LX6:passive",
           "FB1:power_out", "FB2:power_out", "FB3:power_out", "FB4:power_out", "FB5:power_out", "FB6:power_out",
           "LDO1:power_out", "LDO2:power_out", "LDO3:power_out", "LDO4:power_out", "LDO5:power_out"]
pm = ic("PCA9450BHNY", "U", pm_spec)
PX, PY = 400, 330
place(K["pmic"], "U2", "PCA9450BHNY", pm, {
    "VSYS": "VBUS_5V", "VIN1": "VBUS_5V", "VIN2": "VBUS_5V", "VIN3": "VBUS_5V", "VIN4": "VBUS_5V",
    "VIN5": "VBUS_5V", "VIN6": "VBUS_5V", "VINL1": "VBUS_5V", "VINL2": "VBUS_5V", "VINL5": "VBUS_5V",
    "VIO": "VDD_1P8", "PWRON": "PWRON", "WDOG_B": "WDOG_B", "PMIC_ON_REQ": "PMIC_ON_REQ",
    "PMIC_STBY_REQ": "PMIC_STBY_REQ", "SCL": "I2C1_SCL", "SDA": "I2C1_SDA", "SD_VSEL": "SD_VSEL",
    "RESET_B": "POR_B", "AGND": "GND", "PGND": "GND", "EP": "GND",
    "LX1": "LX1", "LX2": "LX2", "LX4": "LX4", "LX5": "LX5", "LX6": "LX6",   # BUCK3 unused (see todo)
    "FB1": "VDD_SOC", "FB2": "VDD_ARM", "FB4": "VDD_3V3", "FB5": "VDD_1P8", "FB6": "NVCC_DRAM",
    "LDO1": "NVCC_SNVS_1P8", "LDO2": "VDD_SNVS_0P8", "LDO4": "VDD_MIPI_1P2", "LDO5": "NVCC_SD2",
}, (PX, PY), TODO="pin numbers placeholder; verify vs PCA9450 datasheet")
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
res("10k", "RTC_RESET_B", "NVCC_SNVS_1P8", (PX + 120, PY + 70))
res("4k7", "I2C1_SCL", "VDD_1P8", (PX + 84, PY + 70))
res("4k7", "I2C1_SDA", "VDD_1P8", (PX + 96, PY + 70))
res("10k", "WDOG_B", "VDD_1P8", (PX + 108, PY + 70))

# analog filter ferrites
for i, (a, b) in enumerate([("VDD_1P8", "VDD_1P8_A"), ("VDD_SNVS_0P8", "VDD_0P8_A"), ("VDD_3V3", "VDD_USB_3P3")]):
    _cnt["FB"] += 1
    add(K["fb"], f"FB{_cnt['FB']}", "FB", {"1": a, "2": b}, (PX + 160 + 12 * i, PY + 10))

# =============================================================== clocks
CX, CY = 400, 560
xs = {}
x4 = ic("Crystal_4P", "Y", ["1|1:passive", "2|2:passive", "3|3:passive", "4|4:passive"])
x2 = ic("Crystal_2P", "Y", ["1|1:passive", "2|2:passive"])
place(K["x24"], "Y1", "Crystal_4P", x4, {"1": "XTAL24_I", "2": "GND", "3": "XTAL24_O", "4": "GND"}, (CX, CY))
cap("XTAL24_I", "15p", (CX + 20, CY))
cap("XTAL24_O", "15p", (CX + 30, CY))
place(K["x32"], "Y2", "Crystal_2P", x2, {"1": "XTAL32_I", "2": "XTAL32_O"}, (CX + 60, CY))
cap("XTAL32_I", "15p", (CX + 80, CY))
cap("XTAL32_O", "15p", (CX + 90, CY))
place(K["x25"], "Y3", "Crystal_4P", x4, {"1": "PHY_XI", "2": "GND", "3": "PHY_XO", "4": "GND"}, (CX + 130, CY))
cap("PHY_XI", "15p", (CX + 150, CY))
cap("PHY_XO", "15p", (CX + 160, CY))

# =============================================================== LPDDR4 x32 (channel A wired; B stubbed) PLACEHOLDER pins
dq = [f"DQ{i}_A:bidirectional" for i in range(16)]
dd = ["DQS0_t_A:bidirectional", "DQS0_c_A:bidirectional", "DQS1_t_A:bidirectional", "DQS1_c_A:bidirectional",
      "DMI0_A:bidirectional", "DMI1_A:bidirectional", "CK_t_A:passive", "CK_c_A:passive", "CKE0_A:passive",
      "CS0_A:passive", "ODT_CA_A:passive"] + [f"CA{i}_A:passive" for i in range(6)] + \
     ["RESET_n:input", "ZQ0:passive", "ZQ1:passive", "CHB_UNUSED:no_connect"] + \
     ["VDD1_1:power_in", "VDD1_2:power_in", "VDD2_1:power_in", "VDD2_2:power_in", "VDDQ_1:power_in",
      "VDDQ_2:power_in", "VSS_1:power_in", "VSS_2:power_in", "VSSQ_1:power_in", "VSSQ_2:power_in"]
ddn = ic("LPDDR4_x32", "U", dq + dd)
dnet = {f"DQ{i}_A": f"DDR_DQ{i}" for i in range(16)}
dnet.update({"DQS0_t_A": "DDR_DQS0_P", "DQS0_c_A": "DDR_DQS0_N", "DQS1_t_A": "DDR_DQS1_P",
             "DQS1_c_A": "DDR_DQS1_N", "DMI0_A": "DDR_DM0", "DMI1_A": "DDR_DM1", "RESET_n": "DDR_RESET_N",
             "ZQ0": "DDR_ZQ0", "ZQ1": "DDR_ZQ1", "VDD1_1": "VDD_1P8", "VDD1_2": "VDD_1P8",
             "VDD2_1": "NVCC_DRAM", "VDD2_2": "NVCC_DRAM", "VDDQ_1": "NVCC_DRAM", "VDDQ_2": "NVCC_DRAM",
             "VSS_1": "GND", "VSS_2": "GND", "VSSQ_1": "GND", "VSSQ_2": "GND"})
# CK/CKE/CS/CA nets: TODO map to DRAM_ACxx (unknown). Labelled so they are not NC; SoC side stays NC.
for n_ in ["CK_t_A", "CK_c_A", "CKE0_A", "CS0_A", "ODT_CA_A"] + [f"CA{i}_A" for i in range(6)]:
    dnet[n_] = "DDR_" + n_
place(K["ddr"], "U3", "LPDDR4_x32", ddn, dnet, (700, 330), TODO="pin numbers placeholder; CA/CK map to DRAM_ACxx TODO")
for i, a in enumerate(["DRAM_ZN", "DDR_ZQ0", "DDR_ZQ1"]):
    mid = f"{a}_M"
    res("120R", a, mid, (780 + 12 * i, 400))
    res("120R", mid, "GND", (780 + 12 * i, 420))

# =============================================================== Ethernet PHY RTL8201F + RJ45  (PLACEHOLDER pins)
phy_spec = ["AVDD33:power_in", "DVDD33:power_in", "DVDD10:power_out", "AGND:power_in", "EP:power_in",
            "TXP:output", "TXN:output", "RXP:input", "RXN:input", "RBIAS:passive", "XTAL1:input", "XTAL2:output",
            "TXD0:input", "TXD1:input", "TXEN:input", "RXD0:output", "RXD1:output", "CRS_DV:output",
            "REFCLKO:output", "MDC:input", "MDIO:bidirectional", "RSTB:input", "INTB:output",
            "LED0:output", "LED1:output", "PHYAD0:input"]
ph = ic("RTL8201F-VB-CG", "U", phy_spec)
QX, QY = 900, 330
place(K["phy"], "U4", "RTL8201F-VB-CG", ph, {
    "AVDD33": "VDD_3V3", "DVDD33": "VDD_3V3", "DVDD10": "PHY_DVDD10", "AGND": "GND", "EP": "GND",
    "TXP": "ETH_TXP", "TXN": "ETH_TXN", "RXP": "ETH_RXP", "RXN": "ETH_RXN", "RBIAS": "PHY_RBIAS",
    "XTAL1": "PHY_XI", "XTAL2": "PHY_XO", "TXD0": "RMII_TXD0", "TXD1": "RMII_TXD1", "TXEN": "RMII_TXEN",
    "RXD0": "RMII_RXD0", "RXD1": "RMII_RXD1", "CRS_DV": "RMII_CRS_DV", "REFCLKO": "RMII_REFCLK",
    "MDC": "ENET_MDC", "MDIO": "ENET_MDIO", "RSTB": "PHY_RST_B", "PHYAD0": "GND",
}, (QX, QY), TODO="pin numbers/straps placeholder; verify vs RTL8201F datasheet")
cap("PHY_DVDD10", "1u", (QX + 40, QY + 60))
cap("VDD_3V3", "100n", (QX + 52, QY + 60))
res("4k7", "PHY_RBIAS", "PHY_RB_M", (QX + 64, QY + 60))
res("1k5", "PHY_RB_M", "GND", (QX + 76, QY + 60))
res("10k", "ENET_MDIO", "VDD_3V3", (QX + 88, QY + 60))
res("10k", "PHY_RST_B", "VDD_3V3", (QX + 100, QY + 60))
rj_spec = ["1|TD+:passive", "2|TDCT:passive", "3|TD-:passive", "4|RD+:passive", "5|RDCT:passive", "6|RD-:passive",
           "7|NC7:passive", "8|NC8:passive", "9|LED1_A:passive", "10|LED1_K:passive", "11|LED2_A:passive",
           "12|LED2_K:passive", "SH|SHIELD:passive"]
rj = ic("RJ45_HR911130A", "J", rj_spec)
place(K["rj45"], "J1", "RJ45_HR911130A", rj, {"TD+": "ETH_TXP", "TD-": "ETH_TXN", "RD+": "ETH_RXP",
      "RD-": "ETH_RXN", "TDCT": "ETH_CT_TX", "RDCT": "ETH_CT_RX", "SHIELD": "GND"}, (QX + 160, QY),
      TODO="pinout placeholder; verify vs HR911130A")
cap("ETH_CT_TX", "100n", (QX + 160, QY + 60), "VDD_3V3")
cap("ETH_CT_RX", "100n", (QX + 172, QY + 60))

# =============================================================== USB-C (5V in, UFP/SDP) + ESD
usb_spec = ["A1|GND_A1:power_in", "A4|VBUS_A4:power_out", "A5|CC1:passive", "A6|DP_A6:passive", "A7|DN_A7:passive",
            "A8|SBU1:passive", "A9|VBUS_A9:passive", "A12|GND_A12:power_in", "B1|GND_B1:power_in",
            "B4|VBUS_B4:passive", "B5|CC2:passive", "B6|DP_B6:passive", "B7|DN_B7:passive", "B8|SBU2:passive",
            "B9|VBUS_B9:passive", "B12|GND_B12:power_in", "S1|SHIELD:passive"]
us = ic("USB_C_TYPE-C-31-M-12", "J", usb_spec)
UX, UY = 400, 760
place(K["usbc"], "J2", "USB_C_TYPE-C-31-M-12", us, {
    "GND_A1": "GND", "GND_A12": "GND", "GND_B1": "GND", "GND_B12": "GND", "SHIELD": "GND",
    "VBUS_A4": "VBUS_5V", "VBUS_A9": "VBUS_5V", "VBUS_B4": "VBUS_5V", "VBUS_B9": "VBUS_5V",
    "CC1": "USB_CC1", "CC2": "USB_CC2", "DP_A6": "USB_DP", "DP_B6": "USB_DP", "DN_A7": "USB_DN", "DN_B7": "USB_DN",
}, (UX, UY), TODO="footprint pad names; verify")
res("4k7", "USB_CC1", "GND", (UX + 60, UY))
res("4k7", "USB_CC2", "GND", (UX + 72, UY))
cap("VBUS_5V", "1u", (UX + 84, UY))
esd = ic("USBLC6-2SC6", "U", ["1|IO1_A:passive", "2|GND:power_in", "3|IO2_A:passive", "4|IO2_B:passive",
                              "5|VBUS:power_in", "6|IO1_B:passive"])
place(K["esd"], "U5", "USBLC6-2SC6", esd, {"IO1_A": "USB_DP", "IO1_B": "USB_DP_SOC", "IO2_A": "USB_DN",
      "IO2_B": "USB_DN_SOC", "GND": "GND", "VBUS": "VBUS_5V"}, (UX + 120, UY))
# TXRTUNE: 2x120R series (240R) // 1k5 ~ 207R. TODO-verify required value
res("120R", "USB_TXRTUNE", "USB_TXR_M", (UX + 160, UY))
res("120R", "USB_TXR_M", "GND", (UX + 172, UY))
res("1k5", "USB_TXRTUNE", "GND", (UX + 184, UY))

# =============================================================== microSD (USDHC2)
sd_spec = ["1|DAT2:bidirectional", "2|DAT3:bidirectional", "3|CMD:bidirectional", "4|VDD:power_in",
           "5|CLK:input", "6|VSS:power_in", "7|DAT0:bidirectional", "8|DAT1:bidirectional",
           "9|CD:passive", "10|CD_COM:passive", "11|SHIELD:passive"]
sdn = ic("microSD_104031-0811", "J", sd_spec)
SX, SY = 600, 760
place(K["sd"], "J3", "microSD_104031-0811", sdn, {"DAT2": "SD_D2", "DAT3": "SD_D3", "CMD": "SD_CMD",
      "VDD": "NVCC_SD2", "CLK": "SD_CLK", "VSS": "GND", "DAT0": "SD_D0", "DAT1": "SD_D1", "CD": "SD_CD_B",
      "CD_COM": "GND", "SHIELD": "GND"}, (SX, SY), TODO="pinout placeholder; verify vs Molex 104031-0811")
for i, n_ in enumerate(["SD_CMD", "SD_D0", "SD_D1", "SD_D2", "SD_D3"]):
    res("10k", n_, "NVCC_SD2", (SX + 50 + 12 * i, SY))
res("10k", "SD_CD_B", "VDD_3V3", (SX + 50 + 60, SY))

# =============================================================== UART / JTAG (JST-SH)
j4 = {"1": "GND", "2": "VDD_3V3", "3": "UART2_TXD", "4": "UART2_RXD"}
add(K["j4"], "J4", "Conn_4", j4, (800, 760), TODO="verify JST-SH pin order vs Qwiic/console convention")
j7 = {"1": "VDD_3V3", "2": "JTAG_TMS", "3": "JTAG_TCK", "4": "JTAG_TDI", "5": "JTAG_TDO", "6": "POR_B", "7": "GND"}
add(K["j7"], "J5", "Conn_7", j7, (860, 760))
res("10k", "JTAG_MOD", "GND", (920, 760))

# =============================================================== boot mode straps + LED
BX, BY = 400, 640
res("10k", "BOOT_MODE0", "GND", (BX, BY))
res("0R", "BOOT_MODE0", "NVCC_SNVS_1P8", (BX + 12, BY), Note="DNP unless Serial Download (BOOT_MODE=0001) wanted")
res("10k", "BOOT_MODE1", "NVCC_SNVS_1P8", (BX + 24, BY))
res("10k", "BOOT_MODE2", "GND", (BX + 36, BY))
res("10k", "BOOT_MODE3", "GND", (BX + 48, BY))
res("1k5", "VDD_3V3", "LED_A", (BX + 70, BY))
add(K["led"], "D1", "LED", {"1": "GND", "2": "LED_A"}, (BX + 82, BY))
# 0R option: PHY 25 MHz crystal-less / spare option jumper not used; one 0R shorts AGND/PGND star

# power flags (ERC drivers for nets without a power_out pin)
symbols["PWR_FLAG"] = SymbolDef("PWR_FLAG", "#FLG", {1: Unit([Pin("1", "pwr", "power_out", 0, 0, 90, 0)],
                                                           (-0.5, 0.5, 0.5, -0.5))}, value="PWR_FLAG")
FLAGS = ["GND", "VDD_1P8_A", "VDD_0P8_A", "VDD_USB_3P3"]  # extend per ERC


def write(outdir=ROOT / "kicad", name="imx8nano"):
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    flags = [Part(f"#FLG{i + 1}", "PWR_FLAG", "PWR_FLAG", nets={"1": n}, pos=(20 + 10 * i, 20))
             for i, n in enumerate(FLAGS)]
    d = Design(name, parts + flags, symbols, paper="A0")
    d.symbols[soc_sym.name] = soc_sym
    sch = outdir / f"{name}.kicad_sch"
    sch.write_text(emit_schematic(d))
    (outdir / f"{name}.kicad_pro").write_text(json.dumps(
        {"meta": {"filename": f"{name}.kicad_pro", "version": 1}, "sheets": [], "text_variables": {}}, indent=2) + "\n")
    return sch


if __name__ == "__main__":
    print(write(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "kicad"))
