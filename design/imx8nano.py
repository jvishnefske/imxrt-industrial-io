#!/usr/bin/env python3
"""Generate kicad/imx8nano.kicad_sch (+ .kicad_pro): the industrial rack I/O controller.

**This branch builds the i.MX RT1062 variant** (NXP MIMXRT1062CVL5B, LCSC C2990557) in place of
the i.MX 8M Nano the file name still carries. The paths `design/imx8nano.py`, `kicad/imx8nano.*`
and the `imx8nano:` footprint library are kept so that the field-I/O rework on the
`industrial-io` branch merges without a rename conflict; see design.md "Naming".

Layout of this file:
  * BOM table, part helpers (`add`, `cap`, `res`, `row`, `ic`, `place`, `inductor`)
  * the processor core -- MCU, rails, clocks, boot, debug, flash, microSD, USB, Ethernet --
    lives in `design/rt1062_core.py`, which this script calls through `ctx`
  * the backplane, 24 V input, andon stack and field I/O sections below, which the
    `industrial-io` branch edits

Parts/values come ONLY from bom/unique_parts.csv. Connectivity = local labels on pin ends;
unused pins get no-connect flags. Unverified items are listed in docs/schematic-todo.md.
"""
import csv
import json
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "design"))
from gen import balls as B, symbol  # noqa: E402
from gen.model import Pin, Unit, SymbolDef, layout_two_sided, two_pin  # noqa: E402
from gen.board import project_json  # noqa: E402
from gen.schematic import Design, Part, emit_schematic  # noqa: E402
import rt1062_core  # noqa: E402

# ---------------------------------------------------------------- BOM
BOM = {}
for r in csv.DictReader(open(ROOT / "bom/unique_parts.csv", newline="")):
    BOM[r["value"]] = (r["value"], r["footprint"], r["lcsc"])


def bom_key(prefix):
    ks = [k for k in BOM if k.startswith(prefix)]
    assert len(ks) == 1, (prefix, ks)
    return ks[0]


K = dict(mcu=bom_key("MIMXRT1062"), phy=bom_key("KSZ8081"), flash=bom_key("W25Q128"),
         esd=bom_key("USBLC6"), x24="24MHz", x32="32.768kHz", usbc=bom_key("USB-C"),
         rj45=bom_key("HR911130A"), sd=bom_key("microSD"), j4=bom_key("SM04B"), j7=bom_key("SM07B"),
         lsoc=bom_key("10uH"), led=bom_key("LED KT-0603R"),
         # industrial I/O (docs/backplane.md, docs/field-io.md)
         buck=bom_key("TPS5430"), din=bom_key("86094327313745ELF"), rjf=bom_key("45048-99M111"),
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


def inductor(key, n1, n2, pos):
    _cnt["L"] += 1
    add(key, f"L{_cnt['L']}", "L", {"1": n1, "2": n2}, pos)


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


# =============================================================== processor core
mcu_rows = B.load_balls()
mcu_sym = symbol.build_symbol(mcu_rows)
symbols[mcu_sym.name] = mcu_sym
ctx = types.SimpleNamespace(add=add, cap=cap, res=res, row=row, ic=ic, place=place,
                            inductor=inductor, K=K, parts=parts, symbols=symbols,
                            mcu_rows=mcu_rows, mcu_sym=mcu_sym)
PINMAP = rt1062_core.build(ctx)

# ---------------- industrial I/O counts (docs/backplane.md, docs/field-io.md) ----------------
# Six per port, because the 12-port block gives every port the same six signal contacts (1..6)
# plus the common +24 V / GND pair (7/8). What limits the count is board area, not the connector:
# docs/field-io.md "What fits in 100 x 100" has the measured numbers.
N_DO, N_DI = 6, 6
N_CAN = 2

# =============================================================== backplane: DIN 41612 C/2, 32-way
# Amphenol 86094327313745ELF: style C/2, rows a + c loaded, 16 positions each, 2.54 mm, 1.5 A/contact.
# Pin assignment is defined by this board (the MS1 reference has no DIN header); see docs/backplane.md.
BP_ROWS = [f"{r}{i}" for r in ("a", "c") for i in range(1, 17)]
BP_PINOUT = {
    # six 24 V contacts (9 A at 1.5 A each; worst-case draw is ~1.4 A) at both ends of the connector
    "a1": "BP_24V", "c1": "BP_24V", "a2": "BP_24V", "c2": "BP_24V", "a16": "BP_24V", "c16": "BP_24V",
    # sixteen GND returns: four bulk, then one per signal in the facing row
    "a3": "GND", "c3": "GND", "a4": "GND", "c4": "GND", "a15": "GND",
    **{f"c{i}": "GND" for i in range(5, 16)},
    # SMBus (3.3 V, native LPI2C4 on this variant -- no level shift, no bit-banging)
    "a5": "SMBCLK", "a6": "SMBDAT", "a7": "SMBALERT_N",
    # 3-bit slot ID: pulled up here, strapped low by the backplane
    "a8": "BID0", "a9": "BID1", "a10": "BID2",
    "a11": "PRESENT_N",                     # shorted to GND on this card so the backplane sees it
    "a12": "NC", "a13": "NC", "a14": "NC",  # reserved for the backplane spec, not used by this card
}
assert set(BP_PINOUT) == set(BP_ROWS), set(BP_ROWS) ^ set(BP_PINOUT)
bpn = ic("DIN41612_C2_2x16", "J", [f"{p}|{p}:passive" for p in BP_ROWS])
DX, DY = 60, 900
place(K["din"], "J6", "DIN41612_C2_2x16", bpn, BP_PINOUT, (DX, DY),
      TODO="stock footprint DIN41612_C2_2x16_Male_Horizontal_THT assumed equivalent to 86094327313745ELF")
res("0R", "PRESENT_N", "GND", (DX + 60, DY))          # card-present strap (DNP to disable)
res("4k7", "SMBCLK", "VDD_3V3", (DX + 72, DY))        # SMBus pull-ups; DNP if the backplane master
res("4k7", "SMBDAT", "VDD_3V3", (DX + 84, DY))        # provides them
res("10k", "SMBALERT_N", "VDD_3V3", (DX + 96, DY))
for _i, _b in enumerate(("BID0", "BID1", "BID2")):    # slot ID pull-ups
    res("10k", _b, "VDD_3V3", (DX + 108 + 12 * _i, DY))

# =============================================================== 24 V input + 24 V -> 3.3 V buck
# BP_24V -> series Schottky (reverse polarity / backfeed block) -> P24V (board 24 V) -> TPS5430 ->
# 3.3 V. The i.MX 8M Nano board made 5 V here and let the PCA9450 PMIC derive everything else; the
# RT1062 needs only 3.3 V (its core rail comes from the on-chip DCDC), and nothing else on the board
# wants 5 V now that USB-C is device-only, so this is a single stage. See docs/backplane.md.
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
      TODO="EN left floating = always on (internal pull-up current source); do not tie to the 24 V "
           "rail. At 3.3 V out from 24 V in the duty cycle is 13.75 %, i.e. 275 ns on-time at "
           "500 kHz against a ~200 ns minimum -- the tightest spec on this converter")
cap("BUCK_BOOT", "10n", (PWX + 140, PWY), net2="BUCK_PH")
inductor(K["ind15"], "BUCK_PH", "VDD_3V3", (PWX + 152, PWY))
# Catch diode. TI's reference uses a 40 V part (B340A), but the 24 V entry TVS clamps at 53.3 V, so a
# 40 V diode would avalanche inside its own protection envelope. Same 100 V SS210 as the field flyback:
# one BOM line, no 40 V part anywhere. At 3.3 V out it dissipates ~0.37 W at the 0.5 A design point,
# a third of what it did on the 5 V rail, because the output current is lower (docs/backplane.md).
add(K["fly"], "D7", "D", {"1": "BUCK_PH", "2": "GND"}, (PWX + 164, PWY))
# The TPS5430 is internally compensated: the output needs 20-60 mOhm of ESR, which ceramics do not
# provide. 220 uF / 30 mOhm polymer, plus a ceramic bypass.
_cnt["C"] += 1
add(K["cout"], f"C{_cnt['C']}", "C", {"1": "VDD_3V3", "2": "GND"}, (PWX + 176, PWY))
cap("VDD_3V3", "100n", (PWX + 188, PWY))
# VSENSE = 1.221 V: R1 = 2 x 10k = 20k, R2 = 120R + 1k5 + 10k = 11.62k
# -> 1.221 * (1 + 20/11.62) = 3.3226 V (+0.68 %); divider current 105 uA.
res("10k", "VDD_3V3", "BUCK_FB_T", (PWX + 200, PWY))
res("10k", "BUCK_FB_T", "BUCK_FB", (PWX + 212, PWY))
res("120R", "BUCK_FB", "BUCK_FB_B1", (PWX + 224, PWY))
res("1k5", "BUCK_FB_B1", "BUCK_FB_B2", (PWX + 236, PWY))
res("10k", "BUCK_FB_B2", "GND", (PWX + 248, PWY))
# field 24 V for the discrete outputs and the 4-20 mA loops; F1 position (fit a fuse in place of the 0R)
res("0R", "P24V", "P24V_FIELD", (PWX + 260, PWY), Note="F1 position: fit a fuse for field wiring")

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
for _p in range((N_DI + 5) // 6):
    _n = min(6, N_DI - 6 * _p)
    place(K["hc14"], f"U{12 + _p}", "74HC14", hcn,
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
# Port A is LPUART3, port B is LPUART2 on this variant; the net names say what the pair does rather
# than which peripheral drives it, so re-mapping a pad never reaches this section.
RSX, RSY = 60, 1220
rsn = ic("SP3077EEN", "U", ["1|VCC:power_in", "2|RO:output", "3|DI:input", "4|GND:power_in",
                            "5|Y:output", "6|Z:output", "7|B:input", "8|A:input"])
ptv = ic("PSM712", "D", ["1|IO1:passive", "2|IO2:passive", "3|COM:power_in"])
for _i, (_ref, _p, _uart) in enumerate((("U7", "A", "RS422A"), ("U8", "B", "RS422B"))):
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
# The RT1062 has two 12-bit ADCs of its own; AD_B1_08..15 are reserved for them
# (rt1062_core.RESERVED), so the ADS1115 pair below is droppable (docs/field-io.md).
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
          {"VP": "VDD_3V3", "VM": "GND",
           "INA_P": f"AO{_a}_SET", "INA_N": f"AO{_a}_SNS", "OUTA": f"AO{_a}_GATE",
           "INB_P": f"AO{_b}_SET", "INB_N": f"AO{_b}_SNS", "OUTB": f"AO{_b}_GATE"},
          (AX + 240 + 120 * _k, AY),
          TODO="on 3.3 V now that the i.MX 8M Nano's 5 V rail is gone: the RRIO output has to "
               "reach Vgs + 1.20 V to pass 20 mA through the 60 R sense, which does not fit under "
               "3.3 V worst case -- re-worked in the next commit (docs/field-io.md)")
    cap("VDD_3V3", "100n", (AX + 300 + 120 * _k, AY))
res("4k7", "FIO_SCL", "VDD_3V3", (AX + 312, AY))     # LPI2C1 bus pull-ups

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
# Same 4-pad crystal symbol the MCU's own crystals use; `ic` is idempotent for an identical spec.
x4 = ic("Crystal_4P", "Y", ["1|1:passive", "2|2:passive", "3|3:passive", "4|4:passive"])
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
    # 40 MHz: the MCP2518FD takes 4, 20 or 40 MHz and the CAN FD community wants 20 or 40 (sec 6.1).
    # Y1 and Y2 are the MCU's own crystals (design/rt1062_core.py), hence Y3/Y4 here.
    place(K["x40"], ("Y3", "Y4")[_i], "Crystal_4P", x4,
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
# signal contacts on three T568 twisted pairs (1-2, 3-6, 4-5). 10/100BASE-TX uses only 1,2,3,6, so a
# cable mis-plugged between a field port and the Ethernet jack carries no field power onto the PHY
# pairs; and a 6P6C/4P4C plug jammed into an 8P8C jack bridges the middle contacts, never 7 and 8.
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

# The buck output is sensed (FB) not driven, the on-chip DCDC output arrives through an inductor, and
# the backplane/USB inputs have no power_out pin: flag them.
FLAGS = ["GND", "VDD_3V3", "VDD_SOC", "BP_24V", "P24V", "USB_VBUS"]


def write(outdir=ROOT / "kicad", name="imx8nano"):
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    flags = [Part(f"#FLG{i + 1}", "PWR_FLAG", "PWR_FLAG", nets={"1": n}, pos=(20 + 10 * i, 20))
             for i, n in enumerate(FLAGS)]
    d = Design(name, parts + flags, symbols, paper="A0")
    d.symbols[mcu_sym.name] = mcu_sym
    sch = outdir / f"{name}.kicad_sch"
    sch.write_text(emit_schematic(d))
    (outdir / f"{name}.kicad_pro").write_text(json.dumps(project_json(name), indent=2) + "\n")
    return sch


if __name__ == "__main__":
    print(write(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "kicad"))
