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
from gen.board import project_json, dru_text  # noqa: E402
from gen.schematic import Design, Part, emit_schematic  # noqa: E402
import buck_comp  # noqa: E402
import fieldmap  # noqa: E402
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
         esd=bom_key("SRV05-4"), x24="24MHz", x32="32.768kHz", usbc=bom_key("USB-C"),
         sd=bom_key("microSD"), j4=bom_key("SM04B"),
         lsoc=bom_key("10uH"), led=bom_key("LED KT-0603R"),
         # industrial I/O (docs/backplane.md, docs/field-io.md)
         buck=bom_key("TPS5430"), din=bom_key("86094327313755ELF"), rjf=bom_key("45048-99M111"),
         ind15=bom_key("15uH"), fet=bom_key("HL2310A"), fly=bom_key("SS210"),
         tvs=bom_key("SMBJ33CA"), clamp=bom_key("1N5819WS"),
         rs422=bom_key("SP3485EN"), pairtvs=bom_key("PSM712"),
         dac=bom_key("MCP4728"), opa=bom_key("TLV9302"),
         ledr=bom_key("LED NCD0805R1"), ledy=bom_key("LED KT-0805Y"),
         ledg=bom_key("LED KT-0805G"), ledw=bom_key("LED KT-0805W"),
         # 12-port field block (docs/field-io.md): Schmitt digital in, native-FlexCAN transceiver
         hc14=bom_key("74HC14D"), cantrx=bom_key("SN65HVD230"), rdi=bom_key("4k7 1206"))

parts = []
symbols = {}


def add(key, ref, sym, nets, pos, **fields):
    v, fp, lcsc = BOM[key]
    assert lcsc, ref
    parts.append(Part(ref, sym, v, fp, lcsc, nets=nets, pos=pos, fields=fields))
    return parts[-1]


# passives -------------------------------------------------------------
_cnt = {"C": 0, "R": 0, "L": 0}
# U and D refdes for everything outside the processor core. The core takes U1..U3 + U5 (U4 is
# intentionally unused, it was the i.MX 8M Nano's RTL8201F) and D1; the andon stack keeps D2..D5
# because gen.board.REF_ANCHOR pins those four to fixed positions. Everything else is allocated in
# source order, so adding a channel cannot collide with a hard-coded number.
# tests/test_schematic.py::test_structural_invariants is the backstop.
_seq = {"U": 5, "D": 5}


def uref():
    _seq["U"] += 1
    return f"U{_seq['U']}"


def dref():
    _seq["D"] += 1
    return f"D{_seq['D']}"


def cap(net, val, pos, net2="GND"):
    _cnt["C"] += 1
    add(val, f"C{_cnt['C']}", "C", {"1": net, "2": net2}, pos)


def res(val, n1, n2, pos, dnp=False, **f):
    _cnt["R"] += 1
    add(val, f"R{_cnt['R']}", "R", {"1": n1, "2": n2}, pos, **f).dnp = dnp


def inductor(key, n1, n2, pos):
    _cnt["L"] += 1
    add(key, f"L{_cnt['L']}", "L", {"1": n1, "2": n2}, pos)


# ---------------- sheet layout ----------------
# Positions carry no connectivity -- every net is a local label on a pin end -- but two parts at the
# same coordinate put two different nets' labels on the same point, and KiCad then merges those
# nets. That is not a cosmetic failure: it silently shorted GND to a 4-20 mA shunt tap the first
# time the channel counts grew past what the hand-placed section origins had room for.
# `band()` hands each section a y range sized from its own channel count, and `cell()` wraps a
# per-channel group into rows, so the layout grows with the counts instead of colliding with the
# next section. The guards are tests/test_schematic.py::test_no_two_parts_share_a_position and
# ::test_no_two_labels_land_on_the_same_point -- the second is the one that matters, because a big
# multi-unit symbol reaches across a whole band from a single origin.
# The stack runs past the bottom of the A0 sheet; it always has. Nothing reads the frame.
BAND = {"y": 900}
CELL_W, ROW_H, PER_ROW = 72, 30, 6


def band(rows=1):
    """Reserve `rows` rows of sheet for the next section and return its top y."""
    y = BAND["y"]
    BAND["y"] += rows * ROW_H + ROW_H
    return y


def cell(i, y, per_row=PER_ROW):
    """(x, y) of channel `i` in a wrapped grid whose first row is at `y`."""
    return CELL_W * (i % per_row), y + ROW_H * (i // per_row)


def rows_for(n, per_row=PER_ROW):
    return -(-n // per_row)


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
# MDI pairs, which no longer end in a magjack, and the SWD/reset signals, which no longer end in a
# connector. Both are off the BOM and off the CPL three times over: the symbol is `in_bom no` +
# `dnp yes` (tools/gen/bom.py skips either), and the stock TestPoint footprint itself carries
# (attr exclude_from_pos_files exclude_from_bom), so KiCad's position file drops it too.
TP_FP = "TestPoint:TestPoint_Pad_1.5x1.5mm"
symbols["TestPad"] = SymbolDef("TestPad", "TP", {1: Unit([Pin("1", "~", "passive", 0, -3.81, 90)],
                               (-1.016, 2.54, 1.016, -2.54))}, value="TestPad", in_bom=False)


def testpad(ref, net, pos, note):
    """Unpopulated 1.5 mm F.Cu pad on `net`. Refdes is explicit: tools/gen/board.py anchors these
    by refdes, because a probe pad the placer scatters over the board is not a probe pad."""
    parts.append(Part(ref, "TestPad", "TestPad", TP_FP, nets={"1": net}, pos=pos,
                      in_bom=False, dnp=True, fields={"Note": note}))
    return parts[-1]


# =============================================================== processor core
mcu_rows = B.load_balls()
mcu_sym = symbol.build_symbol(mcu_rows)
symbols[mcu_sym.name] = mcu_sym
ctx = types.SimpleNamespace(add=add, cap=cap, res=res, row=row, ic=ic, place=place,
                            inductor=inductor, testpad=testpad, TP_FP=TP_FP,
                            K=K, parts=parts, symbols=symbols,
                            mcu_rows=mcu_rows, mcu_sym=mcu_sym)
PINMAP = rt1062_core.build(ctx)

# ---------------- industrial I/O counts (docs/backplane.md, docs/field-io.md) ----------------
# Six per port, because the 12-port block gives every port the same six signal contacts (1..6) plus
# the common +24 V / GND pair (7/8). What limits the count is board area and -- for the discrete
# outputs -- the backplane's six 24 V contacts; never the connector. The counts live in
# design/rt1062_core.py because they size the pad allocation, and docs/field-io.md
# "What fits in 100 x 100" has the measured area that sets them.
N_DO, N_DI, N_CAN = rt1062_core.N_DO, rt1062_core.N_DI, rt1062_core.N_CAN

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
    # SMBus (3.3 V, native LPI2C4 on this variant -- no level shift, no bit-banging)
    "a5": "SMBCLK", "a6": "SMBDAT", "a7": "SMBALERT_N",
    # 3-bit slot ID: pulled up here, strapped low by the backplane
    "a8": "BID0", "a9": "BID1", "a10": "BID2",
    "a11": "PRESENT_N",                     # shorted to GND on this card so the backplane sees it
    "a12": "NC", "a13": "NC", "a14": "NC",  # reserved for the backplane spec, not used by this card
}
assert set(BP_PINOUT) == set(BP_ROWS), set(BP_ROWS) ^ set(BP_PINOUT)
bpn = ic("DIN41612_C2_2x16", "J", [f"{p}|{p}:passive" for p in BP_ROWS])
DX, DY = 60, band(1)
# The footprint is generated from the part's own DigiKey EDA model (vendored in data/, see
# tools/gen/footprint.py::emit_din41612_c2): every pad is checked against the model in
# tests/test_gen.py and against FCI drawing C-8609-2003 rev G in
# tests/test_pcb.py::test_din41612_footprint_matches_the_amphenol_drawing. The model drills row b
# too (48 holes); only the 32 a/c contacts below exist as pins, so row b carries no net.
place(K["din"], "J6", "DIN41612_C2_2x16", bpn, BP_PINOUT, (DX, DY))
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
PWX, PWY = 60, band(2)
add(K["fly"], dref(), "D", {"1": "P24V", "2": "BP_24V"}, (PWX, PWY))   # 100 V: sees the field surge
add(K["tvs"], dref(), "D", {"1": "P24V", "2": "GND"}, (PWX + 8, PWY))  # bidirectional: no polarity
cap("P24V", "10u/50V", (PWX + 20, PWY))
cap("P24V", "10u/50V", (PWX + 32, PWY))
cap("P24V", "100n/50V", (PWX + 44, PWY))
bkn = ic("TPS5430DDAR", "U", ["1|BOOT:passive", "2|NC1:no_connect", "3|NC2:no_connect",
                              "4|VSENSE:input", "5|EN:input", "6|GND:power_in",
                              "7|VIN:power_in", "8|PH:output", "9|GNDPAD:power_in"])
place(K["buck"], uref(), "TPS5430DDAR", bkn,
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
add(K["fly"], dref(), "D", {"1": "BUCK_PH", "2": "GND"}, (PWX + 164, PWY))
# Output filter and loop compensation: ALL CERAMIC, all JLC basic (docs/economy-bom.md).
# The TPS5430 is internally compensated for an output capacitor with 20-60 mOhm of ESR, which is
# why this board used to carry a 220 uF polymer can -- an extended part, and JLC's basic library
# has no capacitor in that ESR window (its two tantalums are 1.7 and 3 Ohm). TI's datasheet has a
# second, documented way to close the loop: SLVS632 sec. 7.2.3 "Circuit Using Ceramic Output Filter
# Capacitors" (Figure 7-11), at exactly this operating point -- 3.3 V out, 15 uH, 100 uF -- with a
# pole/zero network around the feedback divider. design/buck_comp.py holds the equations (17)-(23)
# and tests/test_economy.py runs them against the parts placed here.
#
#   Co    6 x 10u/50V 1206 at the inductor (a 50 V part at 3.3 V has lost ~3 % to DC bias) plus
#         the ~40 uF of decoupling that is on VDD_3V3 anyway: ~100 uF effective, F_LC ~ 4.1 kHz
#         (the datasheet wants <= 7 kHz, i.e. >= 34 uF with 15 uH)
#   R1    1k5            VDD_3V3 - VSENSE       TI's 10k network scaled by 1/6.67 so that every
#   C6    10n            across R1              value is one this BOM already carries:
#   R2    1k5 || 1k5 + 120R = 870R  to GND      Fz2 = 1/(2 pi R1 C6)        = 10.6 kHz (2.6 F_LC)
#   C7    3 x 220n = 660n  VSENSE - FB_Z        Fp1 = 1/(2 pi C7 (R1||R2))  = 438 Hz
#   R3    120R || 240R = 80R  FB_Z - GND        Fz1 = 1/(2 pi R3 C7)        = 3.0 kHz (0.73 F_LC)
#   C4    1n             VSENSE - GND           C6 / 10, as the datasheet asks
# VSENSE = 1.221 V -> 1.221 * (1 + 1500/870) = 3.326 V (+0.8 %); divider current 1.39 mA.
for _i in range(buck_comp.N_COUT):
    cap("VDD_3V3", "10u/50V", (PWX + 176 + 10 * _i, PWY + 14))
cap("VDD_3V3", "100n", (PWX + 188, PWY))
res("1k5", "VDD_3V3", "BUCK_FB", (PWX + 200, PWY))                     # R1
cap("VDD_3V3", "10n", (PWX + 200, PWY + 28), net2="BUCK_FB")           # C6
res("1k5", "BUCK_FB", "BUCK_FB_B", (PWX + 212, PWY))                   # R2 = 1k5 || 1k5 ...
res("1k5", "BUCK_FB", "BUCK_FB_B", (PWX + 224, PWY))
res("120R", "BUCK_FB_B", "GND", (PWX + 236, PWY))                      # ... + 120R
for _i in range(3):                                                    # C7 = 3 x 220n
    cap("BUCK_FB", "220n", (PWX + 212 + 12 * _i, PWY + 28), net2="BUCK_FB_Z")
res("120R", "BUCK_FB_Z", "GND", (PWX + 248, PWY + 28))                 # R3 = 120R || (120R + 120R)
res("120R", "BUCK_FB_Z", "BUCK_FB_Y", (PWX + 260, PWY + 28))
res("120R", "BUCK_FB_Y", "GND", (PWX + 272, PWY + 28))
cap("BUCK_FB", "1n", (PWX + 248, PWY))                                 # C4
# field 24 V for the discrete outputs and the 4-20 mA loops; F1 position (fit a fuse in place of the 0R)
res("0R", "P24V", "P24V_FIELD", (PWX + 290, PWY), Note="F1 position: fit a fuse for field wiring")

# =============================================================== andon stack (top side, front corner)
# Active low: GPIO sinks the LED. 120R from 3V3 gives ~11 mA red / ~2.5 mA green-white (Vf ~3.0 V).
ANX, ANY = 60, band(1)
for _i, (_ref, _k, _net) in enumerate((("D2", "ledr", "ANDON_R"), ("D3", "ledy", "ANDON_Y"),
                                       ("D4", "ledg", "ANDON_G"), ("D5", "ledw", "ANDON_W"))):
    res("120R", "VDD_3V3", f"{_net}_A", (ANX + 30 * _i, ANY))
    add(K[_k], _ref, "LED", {"1": _net, "2": f"{_net}_A"}, (ANX + 30 * _i + 12, ANY))

# =============================================================== field digital I/O
# Outputs: low-side HL2310A (60 V), 120R gate series + 100k pulldown (off at reset), flyback from the
# drain to the port's own +24 V contact. Inputs: 4k7/750R divider into a 74HC14 Schmitt inverter.
FIX = 60
DO_Y = band(rows_for(N_DO))          # one row per six discrete outputs
fetn = ic("HL2310A", "Q", ["1|G:input", "2|S:passive", "3|D:passive"])
for _i in range(N_DO):
    _x, _y = cell(_i, DO_Y)
    place(K["fet"], f"Q{_i + 1}", "HL2310A", fetn,
          {"G": f"DO{_i}_GR", "S": "GND", "D": f"DO{_i}"}, (FIX + _x, _y),
          TODO="SOT-23 1=G 2=S 3=D; Rds(on) at Vgs=3.3 V not published (docs/field-io.md)")
    res("120R", f"DO{_i}_G", f"DO{_i}_GR", (FIX + _x + 16, _y + 10))
    res("100k", f"DO{_i}_GR", "GND", (FIX + _x + 28, _y + 10))
    add(K["fly"], dref(), "D", {"1": "P24V_FIELD", "2": f"DO{_i}"}, (FIX + _x + 40, _y + 10))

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
N_HC14 = rows_for(N_DI)
HC_Y = band(N_HC14)
for _p in range(N_HC14):
    _n = min(6, N_DI - 6 * _p)
    place(K["hc14"], uref(), "74HC14", hcn,
          {"VCC": "VDD_3V3", "GND": "GND",
           **{f"{_g + 1}A": f"DI{6 * _p + _g}" for _g in range(_n)},
           **{f"{_g + 1}Y": f"DI{6 * _p + _g}_N" for _g in range(_n)}},
          (FIX + CELL_W * _p, HC_Y),
          TODO="inverting: a closed field contact reads 0. 3.3 V thresholds are interpolated "
               "between the datasheet's 2.0 V and 4.5 V rows (docs/field-io.md)")
    cap("VDD_3V3", "100n", (FIX + CELL_W * _p + 40, HC_Y + 14))
DI_Y = band(rows_for(N_DI))
for _i in range(N_DI):
    _x, _y = cell(_i, DI_Y)
    res("4k7 1206", f"DI{_i}_FLD", f"DI{_i}", (FIX + _x, _y))
    res("1k5", f"DI{_i}", "GND", (FIX + _x + 12, _y))             # two in parallel = 750R
    res("1k5", f"DI{_i}", "GND", (FIX + _x + 24, _y))
    cap(f"DI{_i}", "100n", (FIX + _x + 36, _y))
    add(K["clamp"], dref(), "D", {"1": "VDD_3V3", "2": f"DI{_i}"}, (FIX + _x + 48, _y))

# =============================================================== field I/O: RS-422 A and B
# Two SP3485EN-L/TR per port -- the 3.3 V half-duplex RS-485 transceiver of JLC's basic library --
# instead of one full-duplex SP3077EEN, which is an extended part with no basic or preferred
# equivalent. RS-422 is two simplex pairs, so a half-duplex part does each direction on its own:
#
#   driver    DE = /RE = 3V3   driver always on, receiver output off (RO floats, unconnected)
#   receiver  DE = /RE = GND   receiver always on, driver off (DI tied to GND, not left floating)
#
# SP3485 pin 6 "A" is the non-inverting driver output AND receiver input, pin 7 "B" the inverting
# one (MaxLinear SP3485 truth tables), so A carries the _P line and B the _N line in both roles.
# What the SP3077 had and the SP3485 does not is a receiver that reads idle on a terminated or
# shorted pair: the SP3485's threshold is +/-200 mV and it is fail-safe on OPEN inputs only, and a
# disconnected cable leaves the 120 R termination holding the pair at 0 V. So each receive pair
# gets a bias network: RX_P - 750R - 3V3 and RX_N - 750R - GND, each 2 x 1k5 in parallel. Idle
# differential = 3.3 * 120 / (750 + 120 + 750) = 244 mV (228 mV at 3.135 V and 1 % resistors),
# above the 200 mV threshold, so an unplugged port reads mark instead of noise.
# Still point-to-point only (the driver is strapped on). 10 Mbps against the SP3077's 16.
# Port A is LPUART4, port B is LPUART5 on this variant; the net names say what the pair does rather
# than which peripheral drives it, so re-mapping a pad never reaches this section.
RSX, RSY = 60, band(4)
rsn = ic("SP3485EN", "U", ["1|RO:output", "2|RE_N:input", "3|DE:input", "4|DI:input",
                           "5|GND:power_in", "6|A:bidirectional", "7|B:bidirectional",
                           "8|VCC:power_in"])
ptv = ic("PSM712", "D", ["1|IO1:passive", "2|IO2:passive", "3|COM:power_in"])
for _i, (_p, _uart) in enumerate((("A", "RS422A"), ("B", "RS422B"))):
    _y = RSY + 2 * ROW_H * _i
    place(K["rs422"], uref(), "SP3485EN", rsn,                         # driver
          {"VCC": "VDD_3V3", "GND": "GND", "DI": f"{_uart}_TXD", "DE": "VDD_3V3", "RE_N": "VDD_3V3",
           "A": f"TX{_p}_P", "B": f"TX{_p}_N"}, (RSX, _y),
          TODO="driver half: DE = /RE = 3V3. SOIC-8 1 RO 2 /RE 3 DE 4 DI 5 GND 6 A 7 B 8 VCC "
               "(MaxLinear SP3485 pin table)")
    place(K["rs422"], uref(), "SP3485EN", rsn,                         # receiver
          {"VCC": "VDD_3V3", "GND": "GND", "RO": f"{_uart}_RXD", "DE": "GND", "RE_N": "GND",
           "DI": "GND", "A": f"RX{_p}_P", "B": f"RX{_p}_N"}, (RSX, _y + ROW_H),
          TODO="receiver half: DE = /RE = DI = GND. Fail-safe on open inputs only; the 4 x 1k5 "
               "bias network makes the terminated idle pair read mark")
    cap("VDD_3V3", "100n", (RSX + 160, _y))
    cap("VDD_3V3", "100n", (RSX + 160, _y + ROW_H))
    res("120R", f"RX{_p}_P", f"RX{_p}_N", (RSX + 172, _y))  # receive-pair termination
    for _k in range(2):                                     # fail-safe bias, 750R each side
        res("1k5", "VDD_3V3", f"RX{_p}_P", (RSX + 172 + 12 * _k, _y + ROW_H))
        res("1k5", f"RX{_p}_N", "GND", (RSX + 196 + 12 * _k, _y + ROW_H))
    # PSM712: pin 3 = common, pins 1/2 = the two protected lines. One array per differential pair.
    place(K["pairtvs"], dref(), "PSM712", ptv,
          {"IO1": f"TX{_p}_P", "IO2": f"TX{_p}_N", "COM": "GND"}, (RSX + 184, _y))
    place(K["pairtvs"], dref(), "PSM712", ptv,
          {"IO1": f"RX{_p}_P", "IO2": f"RX{_p}_N", "COM": "GND"}, (RSX + 200, _y))

# =============================================================== field I/O: 4-20 mA in and out
# In:  field current -> AIn pin -> 120 R shunt -> GND, tapped through 120 R + 4u7 into an on-chip
#      12-bit ADC pad (rt1062_core.ADC_PADS). 4-20 mA reads 0.48-2.40 V against VREFH =
#      VDDA_ADC_3P3 = 3.3 V -- 73 % of full scale, with room to read a 27.5 mA over-range.
#      805.7 uV/LSB = 6.71 uA/code, but the honest figure is the ENOB, not the code width:
#      10.1 bits min / 10.7 typ with 32x hardware averaging (DS Table 55) = 25.1 uA / 16.5 uA,
#      i.e. 0.157 % / 0.103 % of the 16 mA span. The ADS1115 it replaces was 1.04 uA.
#      The series R is 120 R, not the 4k7 the ADS1115 had, because DS Table 54 caps the analog
#      source resistance at RAS = 1 kOhm for 12-bit mode at the fastest sample setting (Tsamp
#      150 ns). 120 R + the 120 R shunt is 240 R at worst, so sample time stays firmware's choice
#      rather than a board constraint. 120 R x 4u7 puts the anti-alias corner at 282 Hz, where
#      4k7 x 100n had it at 339 Hz (docs/field-io.md).
# Out: the board sources the loop from P24V_FIELD and regulates it with a ground-referenced low-side
#      sink: MCP4728 (0-2.048 V) -> TLV9302 -> 2 x 10k divider -> HL2310A gate, 2 x 120 R = 60 R
#      sense in the source. 20 mA needs 1.20 V of setpoint, inside the DAC's internal 2.048 V
#      reference at gain 1.
#      The op-amp runs from the 24 V FIELD rail, not from 3.3 V. The loop has always had plenty of
#      compliance at the drain -- 20 mA into 500 R leaves 8.0 V of Vds even at the IEC 61131-2
#      minimum 19.2 V rail -- but the *gate* does not fit under 3.3 V: the source sits at 1.20 V at
#      full scale and the HL2310A's Vgs(th) is up to 2.0 V, so the op-amp output has to reach
#      >= 3.2 V against an RRIO swing that stops 0.1 V short of the rail. That was the shortfall the
#      merge inherited. A 40 V part on the field rail has 11 V of margin instead of none.
#      Cost of moving the supply: the open-loop output would slam the gate to the rail, so the gate
#      is driven through a 2 x 10k divider to GND -- Vgs = Vout/2 - Vsns, which caps Vgs at 15.0 V
#      on a 30 V rail against the HL2310A's +/-20 V limit. The divider returns to GND and not to
#      the sense node, so its current never passes through the 60 R and adds no measurement error.
# There is no native DAC on this part, which is why the MCP4728 stays where the ADC went away.
N_AI, N_AO = rt1062_core.N_AI, rt1062_core.N_AO
N_DAC = rt1062_core.N_DAC            # four channels per MCP4728, one LDAC pad each
N_OPA = rows_for(N_AO, 2)            # two channels per TLV9302
AX = 60
AY = band(max(N_DAC, N_OPA))
dacn = ic("MCP4728", "U", ["1|VDD:power_in", "2|SCL:input", "3|SDA:bidirectional", "4|LDAC:input",
                           "5|RDY:open_collector", "6|VOUTA:output", "7|VOUTB:output",
                           "8|VOUTC:output", "9|VOUTD:output", "10|VSS:power_in"])
# One quad DAC per four current outputs. Every MCP4728 leaves the factory at 0x60, and the only way
# to re-address one is the I2C general-call address-write, which uses LDAC as the device-select
# qualifier -- so each device needs its OWN LDAC GPIO (DAC_LDAC0, DAC_LDAC1, ...) and the devices
# have to be re-addressed one at a time at commissioning. That is the whole cost of going past four
# outputs, and it is firmware work, not board work (docs/field-io.md "Outputs").
for _k in range(N_DAC):
    _n = min(4, N_AO - 4 * _k)
    place(K["dac"], uref(), "MCP4728", dacn,
          {"VDD": "VDD_3V3", "VSS": "GND", "SCL": "FIO_SCL", "SDA": "FIO_SDA",
           "LDAC": f"DAC_LDAC{_k}",
           **{f"VOUT{'ABCD'[_c]}": f"AO{4 * _k + _c}_SET" for _c in range(_n)}},
          (AX, AY + ROW_H * _k),
          TODO="ships at I2C address 0x60 (EEPROM, reprogrammable); LDAC must be GPIO-driven, and "
               "is per-device so that two of them can be told apart at commissioning")
    cap("VDD_3V3", "100n", (AX + 60, AY + ROW_H * _k))
    cap("VDD_3V3", "1u", (AX + 72, AY + ROW_H * _k))
# Same SOIC-8 pinout as the TLV9002 it replaces (TI SBOS941D Table 5-2), so the symbol is unchanged.
opn = ic("TLV9302", "U", ["1|OUTA:output", "2|INA_N:input", "3|INA_P:input", "4|VM:power_in",
                          "5|INB_P:input", "6|INB_N:input", "7|OUTB:output", "8|VP:power_in"])
for _k in range(N_OPA):
    _a, _b = 2 * _k, 2 * _k + 1
    place(K["opa"], uref(), "TLV9302", opn,
          {"VP": "P24V_FIELD", "VM": "GND",
           "INA_P": f"AO{_a}_SET", "INA_N": f"AO{_a}_SNS", "OUTA": f"AO{_a}_GATE",
           **({"INB_P": f"AO{_b}_SET", "INB_N": f"AO{_b}_SNS", "OUTB": f"AO{_b}_GATE"}
              if _b < N_AO else {})},
          (AX + 120, AY + ROW_H * _k),
          TODO="4.5-40 V, abs max 42 V. Both inputs sit within 1.2 V of GND, which is inside the "
               "(V-) - 0.2 V end of the common-mode range; the (V+) - 2 V end is never approached. "
               "Vos +/-2.75 V/1000 over temperature is 0.29 % of span through the 60 R sense -- "
               "worse than the TLV9002's 0.16 %, and calibratable at the DAC (docs/field-io.md)")
    cap("P24V_FIELD", "100n/50V", (AX + 180, AY + ROW_H * _k))
res("4k7", "FIO_SCL", "VDD_3V3", (AX + 240, AY))     # field I2C pull-ups: the DACs are alone on it
res("4k7", "FIO_SDA", "VDD_3V3", (AX + 252, AY))
AI_Y = band(rows_for(N_AI))
for _i in range(N_AI):
    _x, _y = cell(_i, AI_Y)
    res("120R", f"AI{_i}", "GND", (AX + _x, _y))                      # 4-20 mA shunt
    # 120 R, not 4k7: RAS <= 1 kOhm at the fastest 12-bit sample setting (DS Table 54). With the
    # 4u7 as the local charge reservoir the ADC's 2 pF sampling capacitor sees 240 R at worst.
    res("120R", f"AI{_i}", f"AI{_i}_S", (AX + _x + 12, _y))
    cap(f"AI{_i}_S", "4u7", (AX + _x + 24, _y))
    add(K["clamp"], dref(), "D", {"1": "VDD_3V3", "2": f"AI{_i}_S"}, (AX + _x + 36, _y))
    add(K["clamp"], dref(), "D", {"1": f"AI{_i}_S", "2": "GND"}, (AX + _x + 48, _y))
AO_Y = band(rows_for(N_AO, 3))
for _i in range(N_AO):
    _x, _y = cell(_i, AO_Y, per_row=3)
    place(K["fet"], f"Q{N_DO + 1 + _i}", "HL2310A", fetn,
          {"G": f"AO{_i}_GR", "S": f"AO{_i}_SNS", "D": f"AO{_i}"}, (AX + 2 * _x, _y))
    # 2 x 10k from the op-amp output to GND, gate on the midpoint: halves the gate drive so an
    # open loop cannot take Vgs past the HL2310A's +/-20 V. To GND, not to the source, so the
    # divider current bypasses the 60 R sense and costs no accuracy.
    res("10k", f"AO{_i}_GATE", f"AO{_i}_GR", (AX + 2 * _x + 24, _y))
    res("10k", f"AO{_i}_GR", "GND", (AX + 2 * _x + 36, _y))
    cap(f"AO{_i}_GATE", "100n", (AX + 2 * _x + 48, _y), net2=f"AO{_i}_SNS")   # loop compensation
    res("120R", f"AO{_i}_SNS", "GND", (AX + 2 * _x + 60, _y))                 # 2 x 120R = 60R
    res("120R", f"AO{_i}_SNS", "GND", (AX + 2 * _x + 72, _y))

# =============================================================== field I/O: CAN x 2
# Native FlexCAN. The RT1062 has three FlexCAN instances, so each bus is a transceiver and nothing
# else: no SPI controller, no 40 MHz crystal, no load capacitors, no chip select and no interrupt
# line. The i.MX 8M Nano variant needed an MCP2518FD per bus because that SoC has no CAN peripheral
# at all; FlexCAN1 and FlexCAN2 are on four EMC pads reserved through the merge for this
# (docs/rt1062-pinmap.md). CAN{n}_TX/RX are the MCU pads, named as the transceiver sees them.
CX, CY = 60, band(N_CAN)
trxn = ic("SN65HVD230", "U", ["1|D:input", "2|GND:power_in", "3|VCC:power_in", "4|R:output",
                              "5|VREF:output", "6|CANL:bidirectional", "7|CANH:bidirectional",
                              "8|RS:input"])
for _i in range(N_CAN):
    _b = _i + 1
    place(K["cantrx"], uref(), "SN65HVD230", trxn,
          {"VCC": "VDD_3V3", "GND": "GND", "D": f"CAN{_b}_TX", "R": f"CAN{_b}_RX",
           "CANH": f"CAN{_b}_H", "CANL": f"CAN{_b}_L", "RS": f"CAN{_b}_RS"},
          (CX, CY + ROW_H * _i),
          TODO="SOIC-8 1 D 2 GND 3 VCC 4 R 5 Vref 6 CANL 7 CANH 8 RS (SLOS346O sec 7). "
               "Vref (VCC/2) left open: no split termination fitted")
    cap("VDD_3V3", "100n", (CX + 160, CY + ROW_H * _i))
    # RS to GND through 10k = slope-control mode, ~15 V/us: the field cable is unscreened twisted pair
    res("10k", f"CAN{_b}_RS", "GND", (CX + 172, CY + ROW_H * _i))
    # bus termination: 120 R in series with a fitted 0 R. Depopulate the 0 R on a middle node.
    res("120R", f"CAN{_b}_H", f"CAN{_b}_TERM", (CX + 184, CY + ROW_H * _i))
    res("0R", f"CAN{_b}_TERM", f"CAN{_b}_L", (CX + 196, CY + ROW_H * _i),
        Note="CAN bus termination link: depopulate on a node that is not at the end of the bus")
    # same PSM712 array as the RS-422 pairs. 12 V / 7 V standoff sits above the CAN common mode and
    # below the SN65HVD230's -4..+16 V bus absolute maximum, so it protects the transceiver as well.
    place(K["pairtvs"], dref(), "PSM712", ptv,
          {"IO1": f"CAN{_b}_H", "IO2": f"CAN{_b}_L", "COM": "GND"}, (CX + 208, CY + ROW_H * _i))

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
# Port allocation. Six signal contacts per port, so every channel group is a whole number of ports
# and a port only ever does one thing -- the harness is labelled per port. Which ports each group
# takes is design/fieldmap.GROUP_PORTS, searched over the contiguous layouts for the shortest total
# ball-to-contact distance; the per-channel contact inside those ports is fieldmap.slots, and the
# MCU pad that goes with it is fieldmap.assign (see design/fieldmap.py and docs/field-io.md).
# Ports 1 and 2 stay the two bus ports and port 7 is the spare.
PORT_FN = {
    # pairs 1-2 TX, 3-6 RX, 4-5 CAN: each bus on its own twisted pair
    1: {1: "TXA_P", 2: "TXA_N", 3: "RXA_P", 4: "CAN1_H", 5: "CAN1_L", 6: "RXA_N"},
    2: {1: "TXB_P", 2: "TXB_N", 3: "RXB_P", 4: "CAN2_H", 5: "CAN2_L", 6: "RXB_N"},
}
for _g, _n, _fmt in (("DO", N_DO, "DO{}"), ("DI", N_DI, "DI{}_FLD"),
                     ("AI", N_AI, "AI{}"), ("AO", N_AO, "AO{}")):
    for _ch, (_p, _c) in enumerate(fieldmap.slots(_g, _n)):
        PORT_FN.setdefault(_p, {})[_c] = _fmt.format(_ch)
assert set(PORT_FN) <= set(range(1, RJ_PORTS + 1))
assert set(PORT_FN).isdisjoint(fieldmap.SPARE_PORTS), fieldmap.SPARE_PORTS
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
      # Its own column: a 124-pin symbol is ~160 mm of pin stack, centred on the origin, which is
      # taller than any band and would reach back into the CAN section if it shared the x column.
      (700, 1000),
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
FLAGS = ["GND", "VDD_3V3", "VDD_SOC", "BP_24V", "P24V", "P24V_FIELD", "USB_VBUS"]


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
    (outdir / f"{name}.kicad_dru").write_text(dru_text())
    return sch


if __name__ == "__main__":
    print(write(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "kicad"))
