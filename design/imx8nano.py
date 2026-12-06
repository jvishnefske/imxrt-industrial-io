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
         rj45=bom_key("HR911130A"), sd=bom_key("microSD"), j4=bom_key("SM04B"), j7=bom_key("SM07B"),
         ind=bom_key("2.2uH"), led=bom_key("LED"))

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
    # unused banks parked on 1V8 (TODO-verify against HDG unused-bank rules)
    "NVCC_ECSPI": "VDD_1P8", "NVCC_SAI2": "VDD_1P8", "NVCC_SAI3": "VDD_1P8", "NVCC_SAI5": "VDD_1P8",
    "NVCC_SD1": "VDD_1P8", "NVCC_NAND": "VDD_1P8",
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

# =============================================================== Ethernet PHY RTL8201F + RJ45 (pins: Realtek RTL8201F Rev 1.4 sec 6, QFN-32; HR911130A schematic)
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
# HR911130A (Hanrun datasheet schematic): P1 chip-side CT, P2/P3 MDI0 +/-, P4/P7 MDI1 +/-, P5/P6 MDI2, P8/P9 MDI3,
# P10 line-side CT cap (to chassis), 11/12 green LED A/K, 14/13 yellow LED A/K.
rj_spec = ["2|MDI0_P:passive", "3|MDI0_N:passive", "4|MDI1_P:passive", "7|MDI1_N:passive", "5|MDI2_P:passive",
           "6|MDI2_N:passive", "8|MDI3_P:passive", "9|MDI3_N:passive", "1|CT_CHIP:passive", "10|CT_LINE:passive",
           "11|LED_G_A:passive", "12|LED_G_K:passive", "14|LED_Y_A:passive", "13|LED_Y_K:passive",
           "SH|SHIELD:passive"]
rj = ic("RJ45_HR911130A", "J", rj_spec)
place(K["rj45"], "J1", "RJ45_HR911130A", rj, {"MDI0_P": "ETH_TXP", "MDI0_N": "ETH_TXN", "MDI1_P": "ETH_RXP",
      "MDI1_N": "ETH_RXN", "CT_CHIP": "VDD_3V3", "CT_LINE": "GND", "SHIELD": "GND"}, (QX + 160, QY),
      TODO="shield pad numbering unverified; MDI2/3 unused (10/100)")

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
    "VBUS_A4": "VBUS_5V", "VBUS_A9": "VBUS_5V", "VBUS_B4": "VBUS_5V", "VBUS_B9": "VBUS_5V",
    "CC1": "USB_CC1", "CC2": "USB_CC2", "DP_A6": "USB_DP", "DP_B6": "USB_DP", "DN_A7": "USB_DN", "DN_B7": "USB_DN",
}, (UX, UY), TODO="pad numbering from third-party transcription of LCSC datasheet; verify")
for _i in range(3):   # USB1_VBUS: 30k series to VBUS (HDG Table 8 #2) = 3x10k
    res("10k", "VBUS_5V" if _i == 0 else f"VBUS_R{_i}", "USB1_VBUS_R" if _i == 2 else f"VBUS_R{_i + 1}", (UX + 200 + 12 * _i, UY))
res("4k7", "USB_CC1", "GND", (UX + 60, UY))
res("4k7", "USB_CC2", "GND", (UX + 72, UY))
cap("VBUS_5V", "1u", (UX + 84, UY))
esd = ic("USBLC6-2SC6", "U", ["1|IO1_A:passive", "2|GND:power_in", "3|IO2_A:passive", "4|IO2_B:passive",
                              "5|VBUS:power_in", "6|IO1_B:passive"])
place(K["esd"], "U5", "USBLC6-2SC6", esd, {"IO1_A": "USB_DP", "IO1_B": "USB_DP_SOC", "IO2_A": "USB_DN",
      "IO2_B": "USB_DN_SOC", "GND": "GND", "VBUS": "VBUS_5V"}, (UX + 120, UY))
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

# =============================================================== UART / JTAG (JST-SH)
j4 = {"1": "GND", "2": "VDD_3V3", "3": "UART2_TXD", "4": "UART2_RXD"}
add(K["j4"], "J4", "Conn_4", j4, (800, 760), TODO="verify JST-SH pin order vs Qwiic/console convention")
j7 = {"1": "VDD_1P8", "2": "JTAG_TMS", "3": "JTAG_TCK", "4": "JTAG_TDI", "5": "JTAG_TDO", "6": "POR_B", "7": "GND"}
add(K["j7"], "J5", "Conn_7", j7, (860, 760))
res("10k", "JTAG_MOD", "GND", (920, 760))
res("10k", "JTAG_TCK", "GND", (932, 760))                 # HDG Table 17
res("120R", "JTAG_TMS_SOC", "JTAG_TMS", (944, 760))       # TMS 50R series (HDG Table 6): 2x120R parallel = 60R
res("120R", "JTAG_TMS_SOC", "JTAG_TMS", (944, 772))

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
# =============================================================== mounting holes (4x M3, pad tied to GND; not in BOM)
symbols["MountingHole_Pad"] = SymbolDef("MountingHole_Pad", "H", {1: Unit([Pin("1", "1", "passive", 0, -5.08, 90)],
                                        (-2.54, 2.54, 2.54, -2.54))}, value="MountingHole_Pad", in_bom=False)
for i in range(4):   # footprint positions at the board corners are set in gen/board.py
    parts.append(Part(f"H{i + 1}", "MountingHole_Pad", "MountingHole_Pad",
                      "MountingHole:MountingHole_3.2mm_M3_Pad_Via", "", nets={"1": "GND"},
                      pos=(800 + 25.4 * i, 800), in_bom=False))

FLAGS = ["GND", "VDD_SOC", "VDD_ARM", "VDD_3V3", "VDD_1P8", "NVCC_DRAM", "VBUS_5V"]  # buck outputs are sensed (FB) not driven: flag them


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
