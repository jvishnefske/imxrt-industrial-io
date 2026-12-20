"""Industrial I/O invariants: backplane pinout, field-I/O pinouts, andon stack, DI/DO/4-20 mA circuits.

These lock the numbers that docs/backplane.md and docs/field-io.md publish, so the tables and the
generated schematic cannot drift apart.
"""

import collections
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
import sys  # noqa: E402

sys.path.insert(0, str(ROOT / "design"))
import ao_pwm  # noqa: E402

# On-chip 12-bit ADC, IMXRT1060CEC Rev.1 Tables 54 and 55. VREFH = VDDA = VDDA_ADC_3P3 = 3.3 V.
VREF_ADC = 3.3
ADC_BITS = 12
ADC_ENOB_MIN, ADC_ENOB_TYP = 10.1, 10.7  # Table 55, 12-bit mode, AVGE=1 AVGS=11 (32 samples)
ADC_RAS_MAX = 1000.0  # Table 54: analog source resistance, 12-bit, Tsamp = 150 ns (fastest)
ADC_CADIN = 2e-12  # Table 54 input capacitance, max
V24_MAX = 30.0  # IEC 61131-2 upper bound for a nominal 24 V rail
V3V3 = 3.3
V3V3_MAX = 3.42  # buck output 3.3226 V nominal, +3 % worst case (reference + divider)
# Per-channel continuous budget with every output driven, published in docs/field-io.md. It is set
# by the backplane's six 24 V contacts, not by the FET: a single channel may carry DO_PEAK_A.
DO_CHANNEL_A = 0.3
DO_PEAK_A = 1.0
LOOP_A = 0.020  # full-scale 4-20 mA loop current
BOARD_3V3_A = 0.7  # worst-case board draw on the 3.3 V rail (docs/backplane.md)
BUCK_EFF = 0.85
NVCC_GPIO1 = "VDD_3V3"  # this variant has a single 3.3 V I/O domain (docs/rt1062-pinmap.md)
# 74HC14 Schmitt thresholds at VCC = 3.3 V, linearly interpolated between the datasheet's 2.0 V and
# 4.5 V rows (Nexperia 74HC14 rev 10 Table 8; it specifies no 3.3 V column). Worst case over
# -40..+125 C. These two numbers are what make a plain divider unable to meet both IEC 61131-2
# Type 1 switching corners -- see docs/field-io.md "Digital inputs".
HC14_VTP_MAX = 1.5 + (3.3 - 2.0) / 2.5 * (3.15 - 1.5)  # 2.358 V
HC14_VTN_MIN = 0.3 + (3.3 - 2.0) / 2.5 * (0.9 - 0.3)  # 0.612 V
HC14_VTP_TYP = 1.18 + (3.3 - 2.0) / 2.5 * (2.38 - 1.18)
HC14_VTN_TYP = 0.52 + (3.3 - 2.0) / 2.5 * (1.4 - 0.52)
R_TOL = 0.01  # every resistor on this board is 1 %
V24_MIN = 19.2  # IEC 61131-2 lower bound for a nominal 24 V rail
DI_R_TOP, DI_R_BOT = 4700.0, 750.0  # 4k7 1206 over two 1k5 0402 in parallel
SCHOTTKY_VF = 0.30  # 1N5819WS at the ~1 mA the digital-input clamp ever sees

# Datasheet ratings of the parts the electrical claims depend on, keyed by LCSC, so the assertions below
# read the chosen part rather than a literal. Swap a part in bom/unique_parts.csv and either the rating
# check fails or the LCSC is missing here -- both are test failures, not silent passes.
PART_RATING = {
    "C14996": dict(mpn="SS210", vrrm=100.0, i_av=2.0, vf_at_2a=0.85),  # MDD, SMA Schottky
    "C191023": dict(mpn="1N5819WS", vrrm=40.0),  # SOD-323 Schottky clamp
    "C19077587": dict(mpn="SMBJ33CA", vwm=33.0, vbr_min=36.7, vclamp=53.3),  # hongjiacheng, 600 W
    "C7420347": dict(
        mpn="HL2310A",
        vds=60.0,
        id_25=3.0,
        id_100=2.4,  # SOT-23 logic-level N-FET
        vgs_max=20.0,
        vgs_th_max=2.0,
    ),
    "C9864": dict(mpn="TPS5430DDAR", vin_max=36.0, vin_abs=40.0, vref=1.221, ton_min_ns=200.0),
    # onsemi LM258/LM358/LM2904 datasheet, the PDF LCSC serves for C18229: 3-32 V single supply,
    # abs max 32 V. design/ao_pwm.py OPA carries the rest of the numbers.
    "C18229": dict(mpn="LM2904DR2G", vs_min=3.0, vs_abs=32.0),
    # JCET CJ431: Vka max 36 V, Ik 1-100 mA, Vref 2.5 V +/-1 %
    "C3113": dict(mpn="CJ431", vka_max=36.0, vref=2.5),
    "C32677": dict(mpn="PSM712-LF-T7", vwm_pos=12.0, vwm_neg=7.0),  # RS-422 / CAN pair array
    "C12084": dict(
        mpn="SN65HVD230",
        vcc_min=3.0,
        vcc_max=3.6,  # 3.3 V CAN transceiver
        vbus_abs_min=-4.0,
        vbus_abs_max=16.0,
    ),
}

# 74HC14 SO-14: channel n is (nA, nY). Datasheet pinning, rev 10 sec 6.1.
DI_GATE_PINS = [(1, 2), (3, 4), (5, 6), (9, 8), (11, 10), (13, 12)]

_SUFFIX = {"R": 1.0, "k": 1e3, "M": 1e6}


def ohms(value):
    """'120R' -> 120.0, '4k7' -> 4700.0, '4k7 1206' -> 4700.0, '0R' -> 0.0."""
    value = value.split()[0]  # strip the package suffix of e.g. '4k7 1206'
    for s, mul in _SUFFIX.items():
        if value.endswith(s):
            return float(value[:-1]) * mul
        if s in value:
            a, b = value.split(s)
            return (float(a) + float(b) / 10 ** len(b)) * mul
    raise ValueError(value)


def resistors_between(m, a, b):
    """Resistances in ohms of every two-terminal R placed between nets a and b."""
    return [
        ohms(p.value)
        for p in m.parts
        if p.ref.startswith("R") and len(p.nets) == 2 and set(p.nets.values()) == {a, b}
    ]


@pytest.fixture(scope="module")
def m():
    import sys

    sys.path.insert(0, str(ROOT / "tools"))
    sys.path.insert(0, str(ROOT / "design"))
    spec = importlib.util.spec_from_file_location("imx8nano_design", ROOT / "design/imx8nano.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def core():
    import sys

    sys.path.insert(0, str(ROOT / "tools"))
    sys.path.insert(0, str(ROOT / "design"))
    import rt1062_core

    return rt1062_core


def pads_for(core, net):
    """Pads of the MCU carrying `net`, from the published pin map."""
    return [pad for pad, (n, _alt, _why) in core.PINMAP.items() if n == net]


@pytest.fixture(scope="module")
def by_ref(m):
    return {p.ref: p for p in m.parts}


def _nodes(m):
    """net -> [(ref, pin), ...] over every placed part."""
    out = collections.defaultdict(list)
    for p in m.parts:
        for pin, net in p.nets.items():
            if net not in ("NC", None):
                out[net].append((p.ref, pin))
    return out


def _value(by_ref, ref):
    return by_ref[ref].value


def _two_pin_nets(m, value):
    """All {netA, netB} pairs of two-terminal parts with this value."""
    return [set(p.nets.values()) for p in m.parts if p.value == value and len(p.nets) == 2]


# --------------------------------------------------------------- backplane
def test_backplane_is_a_full_32_way_c2(m):
    assert len(m.BP_PINOUT) == 32
    assert set(m.BP_PINOUT) == {f"{r}{i}" for r in ("a", "c") for i in range(1, 17)}


def test_backplane_power_and_return_counts(m):
    c = collections.Counter(m.BP_PINOUT.values())
    assert c["BP_24V"] == 6
    assert c["GND"] == 16
    assert c["GND"] >= c["BP_24V"], "at least as many returns as 24 V contacts"
    assert c["NC"] == 3, "a12..a14 reserved for the backplane spec, unused by this card"
    assert sum(c.values()) == 32


def field_24v_budget(m):
    """Worst-case 24 V draw of the whole card, A. Every term is recomputed from the channel counts
    the design actually builds, so adding a channel either stays inside the contacts or fails here.
    Published in docs/backplane.md "Current budget at 24 V"."""
    di_a = m.N_DI * 24.0 / (DI_R_TOP + DI_R_BOT)  # the Type 1 wetting current is real load now
    return (
        V3V3 * BOARD_3V3_A / BUCK_EFF / 24.0  # MCU + PHY + logic through the buck
        + m.N_DO * DO_CHANNEL_A  # discrete outputs, all on
        + (m.N_AI + m.N_AO) * LOOP_A  # every 4-20 mA loop is fed from +24V_FIELD
        + ao_pwm.rail_currents(V24_MAX)[0]  # the LM2904 supply: shunt rail, worst case
        + di_a
        + 0.01
    )  # digital inputs + the 3V3 indicators


def test_backplane_24v_contacts_cover_the_current_budget(m):
    """1.5 A per contact (Amphenol 86094327313755ELF), against the budget in docs/backplane.md.

    The logic side is smaller than on the i.MX 8M Nano board: one 3.3 V rail at ~0.7 A instead of a
    5 V rail feeding a PMIC and LPDDR4, which is what buys the extra field channels."""
    budget_a = field_24v_budget(m)
    assert 4.2 < budget_a < 4.3, round(budget_a, 3)
    n = sum(1 for v in m.BP_PINOUT.values() if v == "BP_24V")
    assert n * 1.5 >= 2 * budget_a, (n, round(budget_a, 3))


def test_the_do_channel_budget_is_what_the_contacts_allow(m):
    """DO_CHANNEL_A is not a FET limit, it is the share of the backplane each output may take. The
    FET could do DO_PEAK_A, and one channel still may -- as long as the card total holds."""
    n = sum(1 for v in m.BP_PINOUT.values() if v == "BP_24V")
    headroom = n * 1.5 / 2 - (field_24v_budget(m) - m.N_DO * DO_CHANNEL_A)
    assert m.N_DO * DO_CHANNEL_A <= headroom, (m.N_DO, DO_CHANNEL_A, round(headroom, 3))
    assert DO_CHANNEL_A + (DO_PEAK_A - DO_CHANNEL_A) <= headroom, "one channel may still peak"
    assert PART_RATING["C7420347"]["id_100"] > DO_PEAK_A


def test_every_backplane_signal_faces_a_ground(m):
    """Each row-a signal must have GND on the facing row-c contact."""
    for i in range(1, 17):
        sig = m.BP_PINOUT[f"a{i}"]
        if sig in ("BP_24V", "GND", "NC"):
            continue
        assert m.BP_PINOUT[f"c{i}"] == "GND", (f"a{i}", sig)


def test_backplane_signal_set(m):
    sigs = {v for v in m.BP_PINOUT.values()} - {"BP_24V", "GND", "NC"}
    assert sigs == {"SMBCLK", "SMBDAT", "SMBALERT_N", "BID0", "BID1", "BID2", "PRESENT_N"}


def test_backplane_connector_is_wired_to_that_pinout(m, by_ref):
    j6 = by_ref["J6"]
    assert j6.lcsc == "C464622"
    assert j6.nets == m.BP_PINOUT, "J6 must carry BP_PINOUT verbatim"


def test_present_strap_and_pullups(m):
    nets = _nodes(m)
    assert {"PRESENT_N", "GND"} in _two_pin_nets(m, "0R")
    for sig, val in (("SMBCLK", "4k7"), ("SMBDAT", "4k7"), ("SMBALERT_N", "10k")):
        assert {sig, NVCC_GPIO1} in _two_pin_nets(m, val), sig
        assert len(nets[sig]) >= 2


def test_board_id_is_three_pulled_up_gpios(m, core):
    for net in ("BID0", "BID1", "BID2"):
        pads = pads_for(core, net)
        assert len(pads) == 1, (net, pads)
        assert pads[0].startswith("GPIO_"), (net, pads)
        assert {net, NVCC_GPIO1} in _two_pin_nets(m, "10k"), net


# --------------------------------------------------------------- 24 V input / buck
def test_buck_feedback_divider_gives_3v3(m, by_ref):
    """Compute Vout from the placed divider and the datasheet reference.

    This variant makes 3.3 V in one stage from the backplane 24 V: the RT1062 needs no other rail
    (its core comes from the on-chip DCDC) and nothing else on the board wants 5 V."""
    vref = _rating([p for p in m.parts if p.lcsc == "C9864"][0])["vref"]
    # R1 = 1k5 || (10k + 10k); R2 = 1k5 || 1k5 + 120R || 120R. The divider of the ceramic-output
    # network, solved for the 10 uH inductor (design/buck_comp.py); R3 + C7 hang on the same node
    # but carry no DC.
    r1 = resistors_between(m, "VDD_3V3", "BUCK_FB")
    r1s = resistors_between(m, "VDD_3V3", "BUCK_FB_A") + resistors_between(m, "BUCK_FB_A", "BUCK_FB")
    par = resistors_between(m, "BUCK_FB", "BUCK_FB_B")
    ser = resistors_between(m, "BUCK_FB_B", "GND")
    assert len(r1) == 1 and len(r1s) == 2 and len(par) == 2 and len(ser) == 2
    assert not resistors_between(m, "BUCK_FB", "GND")
    top = 1 / (1 / r1[0] + 1 / sum(r1s))
    bot = 1 / sum(1 / r for r in par) + 1 / sum(1 / r for r in ser)
    vout = vref * (1 + top / bot)
    assert 3.25 <= vout <= 3.36, round(vout, 3)
    # must stay above the 3.0 V minimum of DCDC_IN / NVCC_GPIO even at -3 % (DS Table 10)
    assert vout * 0.97 > 3.0, round(vout * 0.97, 3)
    assert vout * 1.03 < 3.6, round(vout * 1.03, 3)
    assert vout < PART_RATING["C9864"]["vin_max"]


def test_buck_minimum_on_time_has_margin(m):
    """3.3 V from 24 V is a 13.75 % duty cycle, the tightest spec on this converter."""
    on_ns = 3.3226 / 24.0 / 500e3 * 1e9
    assert 250 < on_ns < 300, round(on_ns, 1)
    assert on_ns > PART_RATING["C9864"]["ton_min_ns"], round(on_ns, 1)


def _diode(m, nets):
    """The one diode wired exactly like this. Refdes in the power and field sections are allocated
    in source order (design/imx8nano.uref/dref), so a test may not name one."""
    got = [p for p in m.parts if p.ref.startswith("D") and p.nets == nets]
    assert len(got) == 1, (nets, [p.ref for p in got])
    return got[0]


def test_buck_has_bootstrap_inductor_and_catch_diode(m):
    assert {"BUCK_BOOT", "BUCK_PH"} in _two_pin_nets(m, "10n")
    assert any(set(p.nets.values()) == {"BUCK_PH", "VDD_3V3"} for p in m.parts if p.ref.startswith("L"))
    catch = _diode(m, {"1": "BUCK_PH", "2": "GND"})  # cathode on PH
    assert catch.lcsc == "C14996", "100 V, same line as the flyback (see the TVS-clamp test)"


def test_buck_output_is_ceramic_with_the_datasheet_compensation(m):
    """The TPS5430 is internally compensated for an ESR capacitor: an all-ceramic output is
    unstable UNLESS the feedback divider carries TI's pole/zero network (SLVS632 Fig. 7-11). All
    three parts of it must be there -- C6 across the top resistor, C7 + R3 in series to ground,
    C4 on VSENSE; tests/test_economy.py checks where they put the pole and the zeros."""
    assert not [p for p in m.parts if p.value.startswith("220u")], "the polymer can is gone"
    assert {"VDD_3V3", "BUCK_FB"} in _two_pin_nets(m, "10n"), "C6 across R1"
    assert {"BUCK_FB", "BUCK_FB_Z"} in _two_pin_nets(m, "220n"), "C7"
    assert {"BUCK_FB_Z", "GND"} in _two_pin_nets(m, "120R"), "R3"
    assert {"BUCK_FB", "GND"} in _two_pin_nets(m, "1n"), "C4"


def test_24v_input_protection(m):
    block = _diode(m, {"1": "P24V", "2": "BP_24V"})  # series blocking, cathode inboard
    assert block.lcsc == "C14996", "100 V: BP_24V is the surge-exposed node"
    tvs = _diode(m, {"1": "P24V", "2": "GND"})
    assert tvs.lcsc == "C19077587", "SMBJ33CA TVS across the 24 V rail"
    assert {"P24V", "P24V_FIELD"} in _two_pin_nets(m, "0R"), "F1 position"


def test_usb_c_cannot_power_the_board(m):
    """USB VBUS reaches the on-chip USB LDO and nothing else.

    On the i.MX 8M Nano board a DNP 0R could bench-power the 5 V rail from USB-C. There is no 5 V
    rail on this variant, so that option is gone: USB_VBUS only feeds USB_OTG1_VBUS and its 1 uF
    (docs/schematic-todo.md)."""
    nets = _nodes(m)
    usb = [p for p in m.parts if p.lcsc == "C165948"][0]
    assert "USB_VBUS" in usb.nets.values()
    assert not {"VBUS_5V", "VDD_3V3", "P24V"} & set(usb.nets.values())
    assert "U1" in {ref for ref, _pin in nets["USB_VBUS"]}, "feeds the on-chip LDO_USB"
    assert not [p for p in m.parts if p.value == "0R" and "USB_VBUS" in p.nets.values()], (
        "no bench-power link"
    )


# --------------------------------------------------------------- andon stack
ANDON_LCSC = {"ANDON_R": "C84256", "ANDON_Y": "C2296", "ANDON_G": "C2297", "ANDON_W": "C34499"}


def test_andon_stack_colours_and_lcsc(m, core):
    assert {n for _p, (n, _a, _w) in core.PINMAP.items() if n.startswith("ANDON_")} == set(ANDON_LCSC)
    leds = {p.lcsc: p for p in m.parts if p.lcsc in ANDON_LCSC.values()}
    assert len(leds) == 4, "one LED per colour"
    for p in leds.values():
        assert "0805" in p.footprint, p.footprint


def test_andon_leds_are_gpio_sunk_through_a_series_resistor(m):
    by_lcsc = {p.lcsc: p for p in m.parts if p.lcsc in ANDON_LCSC.values()}
    for net, lcsc in ANDON_LCSC.items():
        led = by_lcsc[lcsc]
        assert led.nets["1"] == net, "cathode on the GPIO (active low)"
        anode = led.nets["2"]
        assert {NVCC_GPIO1, anode} in _two_pin_nets(m, "120R"), net


def test_andon_current_is_visible_for_every_colour(m):
    """Read the series resistor the design actually places, not a literal."""
    by_lcsc = {p.lcsc: p for p in m.parts if p.lcsc in ANDON_LCSC.values()}
    vf = {"C84256": 2.1, "C2296": 2.2, "C2297": 2.8, "C34499": 2.9}  # datasheet typicals
    for net, lcsc in ANDON_LCSC.items():
        rs = resistors_between(m, NVCC_GPIO1, by_lcsc[lcsc].nets["2"])
        assert len(rs) == 1, (net, rs)
        i_ma = (V3V3 - vf[lcsc]) / rs[0] * 1000
        assert 2.0 <= i_ma <= 25.0, (net, rs[0], round(i_ma, 2))


def test_power_led_survives(m, by_ref):
    assert by_ref["D1"].lcsc == "C2286"


# --------------------------------------------------------------- discrete outputs
def test_low_side_outputs(m, by_ref):
    assert m.N_DO == 12 and m.N_DO % 6 == 0, "whole six-contact ports (docs/field-io.md)"
    for i in range(m.N_DO):
        q = by_ref[f"Q{i + 1}"]
        assert q.lcsc == "C7420347", "HL2310A: 60 V, logic-level"
        assert q.nets == {"1": f"DO{i}_GR", "2": "GND", "3": f"DO{i}"}, "1=G 2=S 3=D, low side"
        assert {f"DO{i}_G", f"DO{i}_GR"} in _two_pin_nets(m, "120R"), "gate series resistor"
        assert {f"DO{i}_GR", "GND"} in _two_pin_nets(m, "100k"), "gate pulldown: off at reset"


def test_every_output_has_a_flyback_to_the_load_supply(m):
    for i in range(m.N_DO):
        fly = [p for p in m.parts if p.nets.get("1") == "P24V_FIELD" and p.nets.get("2") == f"DO{i}"]
        assert len(fly) == 1, f"DO{i}"
        assert fly[0].lcsc == "C14996", "SS210, 100 V"


def _rating(part):
    assert part.lcsc in PART_RATING, f"{part.ref} is {part.lcsc}: add its datasheet ratings to PART_RATING"
    return PART_RATING[part.lcsc]


def test_every_diode_on_a_24v_node_outranks_the_tvs_clamp(m):
    """The TVS is the last thing standing between the 24 V rails and a surge, so anything that stays
    reverse-biased on one of those rails must survive the voltage the TVS lets through."""
    tvs = _rating(_diode(m, {"1": "P24V", "2": "GND"}))
    clamp = tvs["vclamp"]
    assert tvs["vwm"] > V24_MAX, "the TVS must not conduct on a legal 30 V rail"
    on_24v = {
        _diode(m, {"1": "P24V", "2": "BP_24V"}).ref: "backplane input block",
        _diode(m, {"1": "BUCK_PH", "2": "GND"}).ref: "buck catch diode",
    }
    for i in range(m.N_DO):  # locate the flybacks by connectivity, not by refdes
        fly = [p for p in m.parts if p.nets.get("1") == "P24V_FIELD" and p.nets.get("2") == f"DO{i}"]
        assert len(fly) == 1, f"DO{i} flyback"
        on_24v[fly[0].ref] = f"DO{i} flyback"
    assert len(on_24v) == 2 + m.N_DO
    by_ref = {q.ref: q for q in m.parts}
    for ref, what in on_24v.items():
        r = _rating(by_ref[ref])
        assert r["vrrm"] > clamp, (ref, what, r["mpn"], r["vrrm"], clamp)


def test_output_fet_rating_covers_a_clamped_solenoid(m, by_ref):
    """With the flyback fitted the FET sees rail + Vf, not 2x rail; require 1.5x derating on that."""
    r = _rating(by_ref["Q1"])
    stress = V24_MAX + PART_RATING["C14996"]["vf_at_2a"]
    assert r["vds"] >= 1.5 * stress, (r["mpn"], r["vds"], stress)
    assert r["id_100"] >= DO_CHANNEL_A, "hot current rating must cover the published per-channel budget"
    assert r["vgs_th_max"] < V3V3 - 1.0, "a 3.3 V GPIO must enhance it with margin"


def test_nothing_can_overdrive_the_fet_gates(m, by_ref):
    """Two different gate drives, two different reasons they are safe.

    The discrete outputs are driven by a 3.3 V GPIO, which cannot reach Vgs(max) at all. The
    4-20 mA loop driver is an LM2904 on AO_VCC, an 8.6 V shunt rail: its output can reach at most
    V+ with nothing on it, so an open loop (the routine 4-20 mA fault) puts at most 8.7 V on the
    gate against Vgs(max) = 20 V. On the 30 V field rail that would have needed the 2 x 10k divider
    the TLV9302 version had; the low rail is what removed it."""
    vgs_max = _rating(by_ref["Q1"])["vgs_max"]
    assert V3V3_MAX < vgs_max, (V3V3_MAX, vgs_max)
    for i in range(m.N_DO):
        assert resistors_between(m, f"DO{i}_G", f"DO{i}_GR") == [120.0], i
    gates = {p.nets["1"] for p in m.parts if p.lcsc == "C7420347"}
    assert gates == ({f"DO{i}_GR" for i in range(m.N_DO)} | {f"AO{i}_GR" for i in range(m.N_AO)}), sorted(
        gates
    )
    vreg_max = ao_pwm.v_reg(vref=ao_pwm.CJ431["vref_max"], iref=ao_pwm.CJ431["iref_max"]) * (
        1 + 2 * ao_pwm.R_TOL
    )
    assert vreg_max < vgs_max - 5.0, ("an open loop drives the gate to the rail", vreg_max)
    assert V24_MAX > vgs_max, "which is why the op-amp is NOT on the field rail"


# --------------------------------------------------------------- discrete inputs
def _di_divider(m, i):
    """(R_top, R_bot) in ohms of digital input i, read off the placed resistors."""
    top = resistors_between(m, f"DI{i}_FLD", f"DI{i}")
    bot = resistors_between(m, f"DI{i}", "GND")
    assert len(top) == 1, (i, top)
    assert len(bot) == 2, (i, bot)  # two 1k5 in parallel
    return top[0], 1 / sum(1 / r for r in bot)


def test_digital_inputs_are_schmitt_gated(m, by_ref, core):
    """One 74HC14 per six-channel port, inverting, at 3.3 V -- the part the brief asked for."""
    assert m.N_DI == 18 and m.N_DI % 6 == 0
    gates = [p for p in m.parts if p.lcsc == "C5605"]
    assert len(gates) == (m.N_DI + 5) // 6, "six channels per package, no package half-used"
    used = set()
    for g in gates:
        assert g.nets["14"] == NVCC_GPIO1 and g.nets["7"] == "GND", "VCC 14 / GND 7"
        for ch in range(6):
            a, y = g.nets[str(DI_GATE_PINS[ch][0])], g.nets[str(DI_GATE_PINS[ch][1])]
            if a == "NC":
                continue
            assert a.startswith("DI") and y == a + "_N", (a, y)
            used.add(a)
    assert used == {f"DI{i}" for i in range(m.N_DI)}
    # the MCU reads the inverted output, so the net that reaches a GPIO is the _N one
    assert {n for n, _a, _w in core.PINMAP.values() if n.startswith("DI")} == {
        f"DI{i}_N" for i in range(m.N_DI)
    }


def test_digital_input_divider_and_clamp(m):
    for i in range(m.N_DI):
        top, bot = _di_divider(m, i)
        assert (top, round(bot, 1)) == (DI_R_TOP, DI_R_BOT)
        assert [
            p.value
            for p in m.parts
            if p.ref.startswith("R") and set(p.nets.values()) == {f"DI{i}_FLD", f"DI{i}"}
        ] == ["4k7 1206"], "the top resistor must be the 250 mW package"
        assert {f"DI{i}", "GND"} in _two_pin_nets(m, "100n"), "RC filter on the gate input"
        clamp = [p for p in m.parts if p.nets == {"1": NVCC_GPIO1, "2": f"DI{i}"}]
        assert len(clamp) == 1 and clamp[0].lcsc == "C191023", f"DI{i} clamp"


def test_digital_input_is_an_iec_type_1_load(m):
    """IEC 61131-2 Type 1 wants >= 2 mA at 15 V. The old 100k/14.7k divider drew 209 uA."""
    for i in range(m.N_DI):
        top, bot = _di_divider(m, i)
        assert 15.0 / (top + bot) >= 2.0e-3, (i, round(15.0 / (top + bot) * 1e3, 3))


def test_digital_input_series_resistor_is_within_its_power_rating(m):
    """A >= 2 mA Type 1 load at 30 V is ~150 mW however it is divided up -- that is the price of
    Type 1 and the reason the top resistor is a 1206 (250 mW) and not the 0402 (62.5 mW) the rest
    of the board uses. 60 % of rating is the usual thick-film derating at 70 C ambient."""
    for i in range(m.N_DI):
        top, bot = _di_divider(m, i)
        # above the Schottky knee the clamp holds the node, so the top resistor sees (V - Vclamp)
        i_top = max(V24_MAX / (top + bot), (V24_MAX - (V3V3 + SCHOTTKY_VF)) / top)
        p_top = i_top**2 * top
        assert p_top < 0.6 * 0.250, (i, round(p_top * 1e3, 1))
        p_bot_each = ((V3V3 + SCHOTTKY_VF) ** 2) / 1500.0  # worst case: node held at the clamp
        assert p_bot_each < 0.5 * 0.0625, round(p_bot_each * 1e3, 1)  # 0402 is 62.5 mW


def test_digital_input_switching_points_land_in_the_iec_undefined_band(m):
    """What the hardware actually does. IEC 61131-2 leaves 5..15 V undefined for Type 1, so the
    typical ON and OFF thresholds both belong inside that band."""
    for i in range(m.N_DI):
        top, bot = _di_divider(m, i)
        k = bot / (top + bot)
        v_on, v_off = HC14_VTP_TYP / k, HC14_VTN_TYP / k
        assert 5.0 < v_off < v_on < 15.0 + 0.3, (i, round(v_off, 2), round(v_on, 2))
        assert v_on > 12.0, "and the ON point should sit near the top of the band, not the middle"


def test_digital_input_worst_case_window_is_the_documented_deviation(m):
    """The 74HC14's worst-case threshold spread at 3.3 V (VT+max / VT-min = 3.85) is wider than the
    IEC Type 1 window (15 / 5 = 3.0), so no linear divider can guarantee both corners. Pin what the
    design does guarantee, and that a legal 19.2-30 V field supply always reads ON."""
    assert HC14_VTP_MAX / HC14_VTN_MIN > 15.0 / 5.0, "if this ever stops holding, tighten the divider"
    for i in range(m.N_DI):
        top, bot = _di_divider(m, i)
        k_hi = bot * (1 + R_TOL) / (top * (1 - R_TOL) + bot * (1 + R_TOL))
        k_lo = bot * (1 - R_TOL) / (top * (1 + R_TOL) + bot * (1 - R_TOL))
        v_off_guaranteed = HC14_VTN_MIN / k_hi  # below this every part reads 0
        v_on_guaranteed = HC14_VTP_MAX / k_lo  # above this every part reads 1
        assert 4.2 <= v_off_guaranteed <= 5.0, (i, round(v_off_guaranteed, 2))
        assert v_on_guaranteed <= 19.2, (i, round(v_on_guaranteed, 2))  # docs/backplane.md rail min
        # the miss against IEC's 5 V / 15 V is small and symmetric -- that is the design choice
        assert 0.80 < (v_off_guaranteed / 5.0) / (15.0 / v_on_guaranteed) < 1.25


def test_digital_input_clamp_idles_at_the_nominal_rail(m):
    """At 24 V the divider output must stay below the Schottky's conduction knee, so no channel
    pumps current into 3V3 in normal service; the clamp exists for the 28.8-30 V corner and for
    transients. Above the knee the clamp, not the divider, sets the node."""
    for i in range(m.N_DI):
        top, bot = _di_divider(m, i)
        k = bot / (top + bot)
        assert 24.0 * k < V3V3 + SCHOTTKY_VF, (i, round(24.0 * k, 3))
        assert V24_MAX * k > V3V3, "at 30 V the clamp should actually be doing something"
        i_clamp = (V24_MAX - (V3V3 + SCHOTTKY_VF)) / top - (V3V3 + SCHOTTKY_VF) / bot
        assert 0 < i_clamp < 1e-3, round(i_clamp * 1e3, 3)
    # Every input at the 30 V corner at once pushes this much back into the 3.3 V rail. The rail
    # draws ~0.7 A, so its other loads absorb it with two orders of magnitude to spare -- the buck
    # cannot sink current, so this is the number that has to stay small, not merely finite.
    worst = i_clamp * m.N_DI
    assert worst < 0.05 * BOARD_3V3_A, (round(worst * 1e3, 2), "mA injected into the 3V3 rail")


# --------------------------------------------------------------- 4-20 mA
def test_analog_input_shunt_fits_the_adc_range(m):
    """Every 4-20 mA input is a 120 R shunt read by an on-chip ADC pad, and 20 mA has to land
    inside VREFH = VDDA_ADC_3P3 with over-range left over."""
    assert m.N_AI == 16
    for i in range(m.N_AI):
        assert {f"AI{i}", "GND"} in _two_pin_nets(m, "120R"), "4-20 mA shunt"
    v_full, v_zero = LOOP_A * 120, 0.004 * 120
    assert (round(v_zero, 4), round(v_full, 4)) == (0.48, 2.4)
    assert v_full < VREF_ADC, "20 mA must stay inside the ADC full scale"
    assert v_full / VREF_ADC > 0.70, "and must use most of it, or the resolution is thrown away"
    # NAMUR NE 43 wants an over-range reading up to 23 mA; the headroom to VREFH gives 27.5 mA
    assert VREF_ADC / 120 > 0.023, round(VREF_ADC / 120 * 1e3, 1)


def test_the_four_to_twenty_milliamp_inputs_are_on_real_adc_pads(m, core):
    """No external ADC: each shunt taps a pad the silicon can actually convert, and no pad is
    reused. Sixteen channels do not fit on ADC1 alone -- ADC1's IN1..IN4 are on GPIO_AD_B0_12..15,
    which this board spends on the LPUART1 console and the microSD card detect -- so the split is
    eleven on ADC1 and five on ADC2 (design/rt1062_core.ADC_PADS)."""
    assert not [p for p in m.parts if p.lcsc == "C37593"], "no ADS1115"
    assert not [p for p in m.parts if "ADS11" in p.value]
    pads = core.ADC_PADS
    assert len(pads) == m.N_AI == 16, (len(pads), m.N_AI)
    # every pad is in the one bank this board can spare for analog, and none is used twice
    assert len({pad for pad, _g, _c in pads}) == m.N_AI
    # the SET of pads is the whole GPIO_AD_B1 bank; the ORDER is fieldmap.assign's, i.e. each
    # channel reads on the ADC pad nearest the J7 contact it serves, so this is a set comparison
    assert {p for p, _g, _c in pads} == {f"GPIO_AD_B1_{i:02d}" for i in range(16)}
    # 16 distinct channels: a channel number may exist on both instances, so what must be unique
    # is (instance, channel)
    chans = [c for _p, _g, c in pads]
    assert len(set(chans)) == m.N_AI, chans
    assert sum(c.startswith("ADC1_") for c in chans) == 11
    assert sum(c.startswith("ADC2_") for c in chans) == 5
    # the channel assignment must agree with the family's pad table: pad n of GPIO_AD_B1 is
    # ADC1_IN(5+n) for n <= 10 and ADC2_IN(n-11) above it, whichever channel index carries it
    for pad, _g, ch in pads:
        n = int(pad[-2:])
        assert ch == (f"ADC1_IN{5 + n}" if n <= 10 else f"ADC2_IN{n - 11}"), (pad, ch)
    # each pad carries exactly its own channel's filtered shunt node, with nothing doubled up
    nets = {core.PINMAP[pad][0] for pad, _g, _c in pads}
    assert nets == {f"AI{i}_S" for i in range(m.N_AI)}, nets
    assert len([1 for _p, (n, _a, _w) in core.PINMAP.items() if n in nets]) == m.N_AI
    # VDDA_ADC_3P3 is the reference as well as the supply, so it has to be the 3.3 V rail
    assert core.POWER_NET["VDDA_ADC_3P3"] == "VDD_3V3"
    # and that is the ceiling: there are no other ADC pads left to take a 17th channel
    free = {f"GPIO_AD_B0_{i}" for i in (12, 13, 14, 15)} - set(core.PINMAP)
    assert free == {"GPIO_AD_B0_15"}, free


def test_the_adc_source_resistance_meets_the_datasheet_limit(m, core):
    """IMXRT1060CEC Table 54 caps the analog source resistance at 1 kOhm for 12-bit mode at the
    fastest sample setting. The ADS1115's 4k7 series resistor would have broken that, so the
    series resistor is 120 R and the filter capacitor is 4u7 instead of 100n."""
    for i in range(m.N_AI):
        series = resistors_between(m, f"AI{i}", f"AI{i}_S")
        assert series == [120.0], (i, series)
        shunt = resistors_between(m, f"AI{i}", "GND")
        assert shunt == [120.0], (i, shunt)
        filt = [p for p in m.parts if set(p.nets.values()) == {f"AI{i}_S", "GND"} and p.ref.startswith("C")]
        assert len(filt) == 1 and filt[0].value == "4u7", (i, filt)
    # worst case the sampling capacitor sees the series R plus the shunt, with the loop open
    r_source = 120.0 + 120.0
    assert r_source <= ADC_RAS_MAX, r_source
    # 1000x margin between the filter capacitor and the ADC's own sampling capacitor, so charge
    # sharing is not a source of error either
    assert 4.7e-6 / ADC_CADIN > 1000
    # anti-alias corner: 120 R x 4u7 = 282 Hz, where the ADS1115's 4k7 x 100n gave 339 Hz
    fc = 1 / (2 * 3.141592653589793 * 120.0 * 4.7e-6)
    assert 250 < fc < 300, round(fc, 1)


def test_the_twelve_bit_resolution_is_stated_in_milliamps(m):
    """12-bit on the rail, not 16-bit with its own reference. The claim this board may make is the
    ENOB, not the code width -- and in mA, because that is what the field cares about."""
    lsb_v = VREF_ADC / 2**ADC_BITS
    lsb_ua = lsb_v / 120 * 1e6
    assert round(lsb_v * 1e6, 1) == 805.7 and round(lsb_ua, 2) == 6.71, (lsb_v, lsb_ua)
    span_ua = 16e3
    for enob, want_ua in ((ADC_ENOB_MIN, 25.1), (ADC_ENOB_TYP, 16.5)):
        eff_ua = VREF_ADC / 2**enob / 120 * 1e6
        assert round(eff_ua, 1) == want_ua, (enob, round(eff_ua, 2))
        assert eff_ua / span_ua < 0.002, "better than 0.2 % of span"
    # and it is honestly worse than the part it replaced: ADS1115, 16-bit, +/-4.096 V PGA
    ads_ua = 4.096 / 2**15 / 120 * 1e6
    assert round(ads_ua, 2) == 1.04
    assert VREF_ADC / 2**ADC_ENOB_MIN / 120 * 1e6 / ads_ua > 20, "~24x coarser, stated as such"


def test_the_4_20ma_outputs_use_only_jlc_free_parts(m, core):
    """The outputs are back on parts JLC does not charge a feeder for. The MCP4728 DAC (extended;
    no DAC of any kind is basic or preferred) and the TLV9302 (extended) stay gone: the setpoint is
    a FlexPWM pad and two RC stages, the loop driver an LM2904 (PREFERRED) on a CJ431 (BASIC) rail.
    Every part of the chain is read off the placed design."""
    import csv

    cls = {r["lcsc"]: r["jlc_class"] for r in csv.DictReader(open(ROOT / "bom/unique_parts.csv"))}
    assert m.N_AO == 6, "one full six-contact port of current outputs"
    for lcsc in ("C478093", "C882648"):
        assert not [p.ref for p in m.parts if p.lcsc == lcsc], lcsc
    assert cls["C18229"] == "preferred" and cls["C3113"] == "basic"
    opa = [p for p in m.parts if p.lcsc == "C18229"]
    assert len(opa) == (m.N_AO + 1) // 2 == ao_pwm.N_OPA, "one dual op-amp per two current outputs"
    assert [p for p in m.parts if p.lcsc == "C3113"] and len([p for p in m.parts if p.lcsc == "C3113"]) == 1
    nets = {n for p in m.parts for n in p.nets.values()}
    assert not [n for n in nets if n.startswith(("DAC_", "FIO_"))], "no DAC and no field I2C bus"
    # each output: PWM pad -> 100k pull-down, 1k5 + 1u, 1k5 + 1u -> SET -> op-amp (+)
    for i in range(m.N_AO):
        (pad,) = pads_for(core, f"AO{i}_PWM")
        alt, fn = core.PINMAP[pad][1].split()
        assert "FLEXPWM" in fn, (i, fn)
        assert resistors_between(m, f"AO{i}_PWM", "GND") == [100e3], i
        assert resistors_between(m, f"AO{i}_PWM", f"AO{i}_F") == [ao_pwm.R_FILT], i
        assert resistors_between(m, f"AO{i}_F", f"AO{i}_SET") == [ao_pwm.R_FILT], i
        for node in (f"AO{i}_F", f"AO{i}_SET"):
            caps = [p for p in m.parts if p.ref.startswith("C") and set(p.nets.values()) == {node, "GND"}]
            assert len(caps) == 1 and caps[0].value == "1u", (node, [c.value for c in caps])
        q = [p for p in m.parts if p.nets == {"1": f"AO{i}_GR", "2": f"AO{i}_SNS", "3": f"AO{i}"}]
        assert len(q) == 1 and q[0].lcsc == "C7420347", f"AO{i} sink FET"
        assert resistors_between(m, f"AO{i}_SNS", "GND") == [120.0, 120.0], "2 x 120R = 60R sense"
        assert resistors_between(m, f"AO{i}_GATE", f"AO{i}_GR") == [1500.0], "gate stopper"
        assert resistors_between(m, f"AO{i}_GATE", f"AO{i}_CC") == [120.0], "Rc in series with Ccomp"
        cc = [
            p
            for p in m.parts
            if p.ref.startswith("C") and set(p.nets.values()) == {f"AO{i}_CC", f"AO{i}_SNS"}
        ]
        assert len(cc) == 1 and cc[0].value == "100n", "Ccomp from the Rc node to the sense node"
        amps = [o for o in opa if o.nets["3"] == f"AO{i}_SET" or o.nets["5"] == f"AO{i}_SET"]
        assert len(amps) == 1, i
        o = amps[0]
        pin = "3" if o.nets["3"] == f"AO{i}_SET" else "5"
        assert o.nets["2" if pin == "3" else "6"] == f"AO{i}_SNS", "feedback from the sense node"
        assert o.nets["1" if pin == "3" else "7"] == f"AO{i}_GATE"
    # six distinct PWM pads, A/B pairs sharing a submodule: three timebases for six channels
    fns = sorted(core.PINMAP[p][1].split()[1] for p in core.AO_PADS)
    assert fns == [
        "FLEXPWM1_PWMA03",
        "FLEXPWM1_PWMB03",
        "FLEXPWM2_PWMA03",
        "FLEXPWM2_PWMB03",
        "FLEXPWM3_PWMA02",
        "FLEXPWM3_PWMB02",
    ], fns
    assert ao_pwm.bits(ao_pwm.codes_across()) >= ao_pwm.BITS_TARGET, "10 bits across 4-20 mA"
    # the two pads the DAC's LDACs used are back to spare only if nothing else took them: the PWM
    # pads are GPIO_AD_B0_00/01 and the pin map's PWM pads are all free pads
    for pad in core.AO_PWM:
        assert pad not in core.RESERVED


def test_the_pwm_setpoint_meets_the_10_bit_target_and_the_filter_holds_it(m):
    """design/ao_pwm.py on the placed filter: 12-bit PWM at 36.6 kHz is 1183 codes across 4-20 mA
    (10.2 bits, 13.5 uA a code); the two-pole 1k5 + 1u filter leaves 0.07 mV of ripple at the
    smallest capacitance and settles a 0-20 mA step to half a 12-bit LSB in 38 ms."""
    assert ao_pwm.f_pwm() == pytest.approx(36.62e3, rel=1e-3)
    assert ao_pwm.lsb_amps() == pytest.approx(13.5e-6, rel=0.01)
    assert ao_pwm.codes_across() == pytest.approx(1183, abs=1)
    assert 10.0 < ao_pwm.bits(ao_pwm.codes_across()) < 10.3
    # the filter values ao_pwm assumes are the ones placed
    r = resistors_between(m, "AO0_PWM", "AO0_F")[0]
    assert r == ao_pwm.R_FILT
    c = [p for p in m.parts if p.ref.startswith("C") and set(p.nets.values()) == {"AO0_F", "GND"}][0]
    assert c.value == "1u" and ao_pwm.C_FILT == 1e-6
    # ripple: well under half a 12-bit LSB (0.81 mV), so the PWM does not eat the resolution
    assert ao_pwm.ripple_pp() < 0.5 * ao_pwm.lsb_volts() / 4, ao_pwm.ripple_pp()
    assert ao_pwm.ripple_pp() == pytest.approx(68.5e-6, rel=0.02)
    # settling: 38 ms to half a 12-bit LSB; to half a 10-bit LSB (the target) much less
    assert ao_pwm.settle_half_lsb() == pytest.approx(0.038, rel=0.05)
    assert ao_pwm.settle_half_lsb(bits_=10) < ao_pwm.settle_half_lsb()
    # 20 mA must be reachable at the 3V3 low corner, and so must the 22 mA over-range
    assert ao_pwm.duty(ao_pwm.I_OVER) < 0.45 and ao_pwm.duty(ao_pwm.I_OVER, vdd=3.3 * 0.97) < 0.45


def test_the_loop_driver_is_on_a_shunt_rail_not_on_the_field_rail(m):
    """LM358/LM2904 are rated 32 V absolute maximum and the field rail runs to 30 V with a TVS that
    starts to conduct at 36.7 V, so a 32-36.7 V band exists in which nothing protects them: they run
    from AO_VCC, an 8.6 V CJ431 rail fed from P24V_FIELD through four 4k7 1206."""
    opa = [p for p in m.parts if p.lcsc == "C18229"]
    o = PART_RATING["C18229"]
    for part in opa:
        assert part.nets["8"] == "AO_VCC" and part.nets["4"] == "GND", "pin 8 V+, pin 4 V-"
        assert "P24V_FIELD" not in part.nets.values()
    # the rail: CJ431 K = AO_REG, A = GND, REF on the 11.5k / 4k7 divider
    (cj,) = [p for p in m.parts if p.lcsc == "C3113"]
    assert cj.nets == {"1": "AO_FB", "2": "AO_REG", "3": "GND"}, "pin 1 REF, 2 CATHODE, 3 ANODE"
    top = resistors_between(m, "AO_REG", "AO_FA") + resistors_between(m, "AO_FA", "AO_FB")
    assert sorted(top) == [1500.0, 10000.0] and resistors_between(m, "AO_FB", "GND") == [4700.0]
    assert sum(top) == ao_pwm.RAIL_R1 and ao_pwm.RAIL_R2 == 4700.0
    feed = resistors_between(m, "P24V_FIELD", "AO_REG")
    assert feed == [4700.0] * ao_pwm.RAIL_N
    assert resistors_between(m, "AO_REG", "AO_VCC") == [ao_pwm.RAIL_RD]
    # the numbers: Vreg, its corners, the supply inside the op-amp and the shunt's ratings
    assert ao_pwm.v_reg(iref=2e-6) == pytest.approx(8.64, abs=0.02)
    hi = ao_pwm.v_reg(vref=ao_pwm.CJ431["vref_max"], iref=ao_pwm.CJ431["iref_max"]) * 1.02
    lo = ao_pwm.v_reg(vref=ao_pwm.CJ431["vref_min"]) * 0.98
    assert o["vs_min"] < lo and hi < o["vs_abs"] / 3, (lo, hi)
    assert hi < PART_RATING["C3113"]["vka_max"]
    # CJ431 keeps its 1 mA minimum at the lowest field rail with the op-amps at their worst
    assert ao_pwm.rail_ok_at_minimum()
    # ... and at the other end nothing is over its rating: 30 V in service, 53.3 V at the TVS clamp
    r_each, cj_w, rd_w = ao_pwm.dissipation(V24_MAX)
    assert r_each < 0.25 * 0.5, "1206 at 250 mW, derated by half"
    # the CJ431's power limit at the top of ITS OWN range (+85 C): (150 - 85) / 417 = 0.156 W
    assert ao_pwm.cj431_power_limit() == pytest.approx(0.156, abs=0.001)
    assert cj_w < ao_pwm.cj431_power_limit(), (cj_w, ao_pwm.cj431_power_limit())
    assert ao_pwm.surge_current() < 0.5 * ao_pwm.CJ431["ik_max"]
    # headroom: the gate needs 3.3 V at 22 mA, the output reaches V+ - 1.7 V
    # (the gate needs vgs_needed() = sense voltage + Vgs(th) max = 3.33 V; require 2 V on top of that)
    i_load = ao_pwm.rail_currents(24.0)[0] - ao_pwm.rail_currents(24.0)[1]
    assert ao_pwm.vcc_at(i_load) - ao_pwm.OPA["voh_drop"] > ao_pwm.vgs_needed() + 2.0


def test_analog_output_sink_fits_the_pwm_range(m):
    """20 mA through the 60 R sense is 1.20 V of setpoint, 36 % duty of the 3V3 swing; the 22 mA
    over-range (1.32 V) is 40 %. Both are inside the 0 to V+ - 1.7 V common mode of the op-amp."""
    rs = ao_pwm.R_SENSE
    assert rs == 60.0 and LOOP_A * rs == pytest.approx(1.2)
    assert LOOP_A * rs < ao_pwm.vcc_at(0.005) - ao_pwm.OPA["voh_drop"]
    assert ao_pwm.duty(LOOP_A) == pytest.approx(0.361, abs=0.001)


def test_the_loop_reaches_20ma_into_500_ohms_with_margin(m):
    """The compliance question. It was never the drain: at 20 mA into 500 R the FET still has volts
    of Vds even at the IEC 61131-2 minimum rail."""
    v_sense_fs = LOOP_A * ao_pwm.R_SENSE
    v_load = LOOP_A * 500.0
    fet = PART_RATING["C7420347"]
    for rail, want_min_margin in ((V24_MIN, 7.0), (24.0, 12.0)):
        vds = rail - v_load - v_sense_fs
        assert vds >= want_min_margin and vds < fet["vds"], (rail, vds)
    r_max_min_rail = (V24_MIN - v_sense_fs - 0.5) / LOOP_A
    assert round(r_max_min_rail) == 875, "1.75x the 500 R requirement at the worst-case rail"
    assert round((V24_MAX - v_sense_fs) * LOOP_A, 3) == 0.576, "0.58 W in a SOT-23 into a shorted loop"


def test_the_uncalibrated_accuracy_is_what_the_doc_says(m):
    """The honest accuracy figures docs/field-io.md publishes. Uncalibrated, the output is a
    3V3-referenced PWM through a 1 % sense resistor and an op-amp with 7 mV (10 mV hot) of offset:
    gain +/-4 %, offset 0.73 % of span, bias 12 uA. After a two-point calibration the offset and
    gain are trimmed at the PWM duty (13.5 uA a code), which leaves the drift."""
    assert ao_pwm.offset_error() * 1e6 == pytest.approx(117, abs=1)
    assert ao_pwm.offset_error() / ao_pwm.span() == pytest.approx(0.0073, abs=1e-4)
    assert ao_pwm.bias_error() * 1e6 == pytest.approx(12.5, abs=0.1)
    assert ao_pwm.gain_error() == pytest.approx(0.04)
    assert ao_pwm.worst_error(0.012) / ao_pwm.span() == pytest.approx(0.0412, abs=0.001)
    # the offset trim fits inside the PWM range: 10 mV is 12 codes
    assert ao_pwm.OPA["vos_max_temp"] / ao_pwm.lsb_volts() < 13


# --------------------------------------------------------------- RS-422
def test_two_full_duplex_rs422_ports(m):
    """Each port is two SP3485EN (JLC basic, half duplex): one strapped as the driver, one as the
    receiver. SOIC-8: 1 RO, 2 /RE, 3 DE, 4 DI, 5 GND, 6 A (non-inverting), 7 B, 8 VCC."""
    chips = [p for p in m.parts if p.lcsc == "C8963"]
    assert len(chips) == 4
    assert not [p for p in m.parts if p.lcsc == "C916162"], "the extended SP3077EEN is gone"
    for port, uart in zip("AB", ("RS422A", "RS422B")):
        drv = [p for p in chips if p.nets["6"] == f"TX{port}_P"]
        rcv = [p for p in chips if p.nets["6"] == f"RX{port}_P"]
        assert len(drv) == 1 and len(rcv) == 1, port
        d, r = drv[0].nets, rcv[0].nets
        # driver: always enabled, its receiver switched off so RO is high-Z and left open
        assert d["4"] == f"{uart}_TXD" and d["7"] == f"TX{port}_N"
        assert d["3"] == NVCC_GPIO1 and d["2"] == NVCC_GPIO1, "DE high, /RE high"
        assert d["1"] == "NC"
        # receiver: always enabled, its driver switched off, DI tied off rather than floating
        assert r["1"] == f"{uart}_RXD" and r["7"] == f"RX{port}_N"
        assert r["3"] == "GND" and r["2"] == "GND" and r["4"] == "GND", "DE low, /RE low, DI low"
        for n in (d, r):
            assert n["8"] == NVCC_GPIO1 and n["5"] == "GND", "3.3 V part on the 3.3 V UART bank"


def test_rs422_receive_pairs_are_terminated_and_protected(m):
    for port in "AB":
        assert {f"RX{port}_P", f"RX{port}_N"} in _two_pin_nets(m, "120R"), port
    arrays = [p for p in m.parts if p.lcsc == "C32677"]
    assert len(arrays) == 4 + m.N_CAN, "one PSM712 per differential pair, CAN pairs included"
    protected = {frozenset(v for k, v in p.nets.items() if k != "3") for p in arrays}
    want = {frozenset({f"{d}{p}_P", f"{d}{p}_N"}) for d in ("TX", "RX") for p in "AB"}
    want |= {frozenset({f"CAN{b}_H", f"CAN{b}_L"}) for b in range(1, m.N_CAN + 1)}
    assert protected == want
    assert all(p.nets["3"] == "GND" for p in arrays), "PSM712 pin 3 is the common"


# --------------------------------------------------------------- CAN
def test_the_two_can_buses_are_native_flexcan(m, by_ref, core):
    """Nothing between the MCU and the transceiver. The i.MX 8M Nano needed an MCP2518FD per bus
    because it has no CAN peripheral; the RT1062 has three FlexCANs, so each bus is a transceiver
    and its passives. No SPI controller, no crystal, no chip select, no interrupt line."""
    trx = [p for p in m.parts if p.lcsc == "C12084"]
    assert len(trx) == m.N_CAN == 2
    assert not [p for p in m.parts if p.lcsc == "C626758"], "no SPI CAN controller"
    assert not [p for p in m.parts if p.value == "40MHz"], "no CAN controller crystal"
    assert not [p for p in m.parts if "MCP2518" in p.value]
    # every CAN net on the MCU side is a FlexCAN ALT function on a real pad, one net per pad
    alt = {n: a for _p, (n, a, _w) in core.PINMAP.items()}
    for b in range(1, m.N_CAN + 1):
        assert alt[f"CAN{b}_TX"].endswith(f"FLEXCAN{b}_TX"), (b, alt.get(f"CAN{b}_TX"))
        assert alt[f"CAN{b}_RX"].endswith(f"FLEXCAN{b}_RX"), (b, alt.get(f"CAN{b}_RX"))
    # and the transceiver's D/R pins are on those nets, not on anything else
    for t in trx:
        assert t.nets["1"].endswith("_TX") and t.nets["4"].endswith("_RX"), t.nets


def test_flexcan_pads_came_out_of_the_reserved_set(core):
    """The merge held GPIO_EMC_17/18/09/10 unconnected for exactly this, so they must now be in
    PINMAP and out of RESERVED -- and FlexCAN3, which nothing needs, must still be reserved."""
    for pad in ("GPIO_EMC_17", "GPIO_EMC_18", "GPIO_EMC_09", "GPIO_EMC_10"):
        assert pad in core.PINMAP, pad
        assert pad not in core.RESERVED, pad
    assert core.RESERVED["GPIO_EMC_36"].startswith("FLEXCAN3_TX")
    assert core.RESERVED["GPIO_EMC_37"].startswith("FLEXCAN3_RX")


def test_can_transceiver_is_slope_controlled_and_terminated(m):
    trx = [p for p in m.parts if p.lcsc == "C12084"]
    for t in trx:
        assert t.nets["3"] == NVCC_GPIO1 and t.nets["2"] == "GND"  # VCC / GND
        rs = t.nets["8"]
        slope = resistors_between(m, rs, "GND")
        assert slope == [10000.0], "10k..100k on RS is slope-control mode (SLOS346O sec 10)"
    for b in range(1, m.N_CAN + 1):
        term = resistors_between(m, f"CAN{b}_H", f"CAN{b}_TERM")
        link = [p for p in m.parts if set(p.nets.values()) == {f"CAN{b}_TERM", f"CAN{b}_L"}]
        assert term == [120.0], (b, term)
        assert len(link) == 1 and link[0].value == "0R", "depopulate the link on a middle node"
        assert "depopulate" in link[0].fields.get("Note", "")


# ISO 11898-2 bus common-mode range a CAN node must tolerate without errors
CAN_VCM_MIN, CAN_VCM_MAX = -2.0, 7.0


def test_can_pair_protection_passes_the_legal_common_mode(m):
    """A TVS on a CAN pair must stand off the whole ISO 11898-2 common-mode range, or it loads the
    bus in normal service. The PSM712's 12 V / 7 V asymmetry brackets -2..+7 V exactly.

    It does NOT bring the pair inside the SN65HVD230's -4 V DC bus absolute maximum -- no TVS does;
    the usual CAN arrays stand off +/-24 V. That rating is a steady-state limit and this card has no
    galvanic isolation, so it is an installation constraint, recorded in docs/field-io.md."""
    arr = PART_RATING["C32677"]
    trx = PART_RATING["C12084"]
    assert arr["vwm_pos"] >= CAN_VCM_MAX, "must not conduct at the top of the common-mode range"
    assert -arr["vwm_neg"] <= CAN_VCM_MIN, "nor at the bottom"
    assert arr["vwm_pos"] < trx["vbus_abs_max"], "positive side is inside the transceiver rating"
    assert -arr["vwm_neg"] < trx["vbus_abs_min"], (
        "negative side is not -- documented, and why the field GND must be common"
    )


# --------------------------------------------------------------- the 12-port field block
PAIRS = [(1, 2), (3, 6), (4, 5), (7, 8)]  # T568 twisted pairs on an 8P8C
V_PIN, G_PIN = 7, 8  # the common field supply pair, identical on all 12 ports


def _port(m, p):
    return {n: m.RJ_PINOUT[(p, n)] for n in range(1, 9)}


def test_one_twelve_port_block_replaces_the_four_single_jacks(m, by_ref):
    assert m.RJ_PORTS == 12
    assert set(m.RJ_PINOUT) == {(p, n) for p in range(1, 13) for n in range(1, 9)}
    j7 = by_ref["J7"]
    assert j7.lcsc == "C2942265"
    assert "45048-99M111" in j7.value
    assert not [r for r in (f"J{i}" for i in (8, 9, 10)) if r in by_ref], "J8..J10 are gone"
    # 96 signal pads + 24 LED pads + 4 shield tabs
    assert len(j7.nets) == 96 + 24 + 4
    # 24 LED pins + every signal contact no channel landed on
    spare = 12 * 6 - (m.N_DO + m.N_DI + m.N_AI + m.N_AO + 2 * 6)
    assert sum(1 for v in j7.nets.values() if v == "NC") == 24 + spare, "LEDs + unused contacts"


def test_every_port_has_the_same_24v_and_gnd_contacts(m, by_ref):
    """The brief's 'common placement for 24 V and GND': one pinout family on all twelve ports, so a
    harness can be moved from port to port and the field supply never lands on a signal."""
    for p in range(1, m.RJ_PORTS + 1):
        pins = _port(m, p)
        assert pins[V_PIN] == "P24V_FIELD", p
        assert pins[G_PIN] == "GND", p
        assert {V_PIN, G_PIN} in [set(q) for q in PAIRS], "supply and return on one twisted pair"
    j7 = by_ref["J7"]
    for p in range(1, m.RJ_PORTS + 1):
        assert j7.nets[str((p - 1) * 8 + V_PIN)] == "P24V_FIELD", p
        assert j7.nets[str((p - 1) * 8 + G_PIN)] == "GND", p


def test_the_supply_pair_is_the_one_ethernet_never_uses(m):
    """10/100BASE-TX signals on 1,2,3,6 only. Putting 24 V on 7/8 means a cable mis-plugged between
    a field port and the Ethernet jack puts nothing on the PHY pairs, and a 6P6C or 4P4C plug
    forced into an 8P8C jack (it bridges the middle contacts) never reaches both of them."""
    assert {V_PIN, G_PIN} & {1, 2, 3, 6} == set()
    assert {V_PIN, G_PIN} & set(range(2, 8)) != {V_PIN, G_PIN}, "a 6P6C plug cannot bridge both"


def test_every_port_leaves_six_signal_contacts_on_three_twisted_pairs(m):
    signal_pairs = [q for q in PAIRS if set(q) != {V_PIN, G_PIN}]
    assert len(signal_pairs) == 3
    assert sorted(n for q in signal_pairs for n in q) == [1, 2, 3, 4, 5, 6]


def test_the_two_bus_ports_put_each_bus_on_its_own_twisted_pair(m):
    """Ports 1 and 2 are RS-422 full duplex + CAN: TX pair, RX pair, CAN pair, one per twist."""
    for p, port, bus in ((1, "A", 1), (2, "B", 2)):
        pins = _port(m, p)
        got = {frozenset((pins[a], pins[b])) for a, b in PAIRS}
        assert frozenset((f"TX{port}_P", f"TX{port}_N")) in got, p
        assert frozenset((f"RX{port}_P", f"RX{port}_N")) in got, p
        assert frozenset((f"CAN{bus}_H", f"CAN{bus}_L")) in got, p


# The published allocation: function -> the ports it occupies. One port does one thing, so the
# harness is labelled per port and a group is always a whole number of ports. WHICH ports each
# group takes is design/fieldmap.GROUP_PORTS -- searched for the shortest total ball-to-contact
# distance (tools/channel_map.py), not assigned in brief order -- so this test reads it from there
# rather than repeating it, and pins down the properties that must hold whatever the search says.
PORT_GROUPS = [("DO", 12), ("DI", 18), ("AI", 16), ("AO", 6)]


def test_the_channel_ports_carry_whole_channel_groups(m):
    """Each group owns whole ports and fills contacts 1..6 of them in reading order, so port n
    contact c is always one known channel. No port mixes two functions, and no group is split
    across non-consecutive ports (a scattered group is a field-wiring error waiting to happen)."""
    counts = {"DO": m.N_DO, "DI": m.N_DI, "AI": m.N_AI, "AO": m.N_AO}
    seen = {}
    for fn, n in PORT_GROUPS:
        assert counts[fn] == n, (fn, counts[fn], n)
        ports = m.fieldmap.GROUP_PORTS[fn]
        assert list(ports) == list(range(ports[0], ports[0] + len(ports))), (fn, ports)
        assert len(ports) == -(-n // 6), (fn, ports, n)
        for ch, (p, c) in enumerate(m.fieldmap.slots(fn, n)):
            want = f"DI{ch}_FLD" if fn == "DI" else f"{fn}{ch}"
            assert _port(m, p)[c] == want, (fn, ch, p, c, _port(m, p)[c])
            assert seen.setdefault(p, fn) == fn, (p, fn, seen[p])
    # the two bus ports are not in any channel group, and neither is the spare
    assert set(seen).isdisjoint(m.fieldmap.GROUP_PORTS["bus"] + m.fieldmap.SPARE_PORTS)


def test_every_populated_port_is_full_except_where_the_silicon_runs_out(m):
    """A half-used port is waste. Only one is: the 16 analog inputs are the 16 GPIO_AD_B1 pads,
    which is every ADC pad this board can spare, so the last AI port carries four channels and
    two dead contacts -- and they are the LAST two contacts of that port, not a hole in the
    middle of it (design/fieldmap.slots)."""
    half = {}
    for p in range(1, m.RJ_PORTS + 1):
        used = sum(1 for n in range(1, 7) if _port(m, p)[n] != "NC")
        if 0 < used < 6:
            half[p] = used
    assert half == {m.fieldmap.GROUP_PORTS["AI"][-1]: m.N_AI % 6}, half
    assert m.N_AI % 6 == 4, "which is exactly the 16-channel ADC pad ceiling"
    last = _port(m, m.fieldmap.GROUP_PORTS["AI"][-1])
    assert [n for n in range(1, 7) if last[n] == "NC"] == [5, 6], last


def test_the_spare_port_is_spare_only_in_its_signal_contacts(m):
    """The spare port is unpopulated for area, not for want of connector: it still carries the same
    +24 V and GND, so a 100 x 160 mm build can fit channels without re-terminating the harness."""
    spare = [p for p in range(1, m.RJ_PORTS + 1) if all(_port(m, p)[n] == "NC" for n in range(1, 7))]
    assert spare == list(m.fieldmap.SPARE_PORTS)
    for p in spare:
        pins = _port(m, p)
        assert pins[V_PIN] == "P24V_FIELD" and pins[G_PIN] == "GND", p


def test_the_shield_is_grounded_and_the_led_pins_are_not_connected(m, by_ref):
    j7 = by_ref["J7"]
    assert [j7.nets[str(121 + k)] for k in range(4)] == ["GND"] * 4, "four shield tabs to board GND"
    led = [j7.nets[str(96 + i)] for i in range(1, 25)]
    assert led == ["NC"] * 24, "2 green LEDs in each of the six upper jacks, all unconnected"


def test_populated_channel_counts_match_the_published_allocation(m):
    """The brief allows fewer channels than contacts if 100 x 100 mm will not hold them; this pins
    what was actually built so docs/field-io.md cannot drift from it."""
    assert (m.N_DO, m.N_DI, m.N_AI, m.N_AO, m.N_CAN) == (12, 18, 16, 6, 2)
    populated = sum(1 for p in range(1, m.RJ_PORTS + 1) if any(_port(m, p)[n] != "NC" for n in range(1, 7)))
    assert populated == 11, "11 of 12: port 7 is the spare (docs/field-io.md)"
    signal_contacts = sum(1 for (p, n), v in m.RJ_PINOUT.items() if n <= 6 and v != "NC")
    assert signal_contacts == 64 == 2 * 6 + 12 + 18 + 16 + 6


# --------------------------------------------------------------- removed connectors, DNP pads
# The signal set the SM07B-SRSS-TB (J5) carried, pad for pad. VREF and the 3V3 service rail are the
# same net on this part -- NVCC_GPIO is 3.3 V -- so the seven pins are six distinct nets.
DEBUG_NETS = {"VDD_3V3", "ONOFF", "WAKEUP", "GND", "CONSOLE_TXD", "CONSOLE_RXD"}  # the TP pads
# The four MDI contacts of the deleted HR911130A (J1), its two centre taps, the PHY's two LEDs.
ETH_PAD_NETS = {"ETH_TXP", "ETH_TXN", "ETH_RXP", "ETH_RXN", "VDD_3V3", "GND", "ETH_LED_G", "ETH_LED_Y"}


def _pads(m):
    return [p for p in m.parts if p.ref.startswith("TP")]


def test_the_magjack_and_the_old_headers_are_gone(m, by_ref):
    """J1 (HR911130A, C54408) and the SM07B SWD header (C160406) are off this card and off the BOM;
    the SM04B (C160404) is back, but as the Qwiic connector J4, not as the console header."""
    assert "J1" not in by_ref
    for lcsc in ("C54408", "C160406"):
        assert not [p for p in m.parts if p.lcsc == lcsc], lcsc
    import csv

    rows = list(csv.DictReader(open(ROOT / "bom/unique_parts.csv", newline="")))
    assert not [r for r in rows if r["lcsc"] in ("C54408", "C160406")], (
        "and not left as a dead row in bom/unique_parts.csv either"
    )
    # the connectors: USB-C, microSD, Qwiic, the pogo footprint, the DIN header, the block
    conns = sorted(p.ref for p in m.parts if p.ref.startswith("J"))
    assert conns == ["J2", "J3", "J4", "J5", "J6", "J7"], conns


def test_the_console_is_on_test_pads_not_a_header(m, by_ref, core):
    """The JST-SH console header is gone: LPUART1 comes out on TP16 / TP17, next to the 3V3 and
    GND pads (TP9 / TP15) that were its other two pins. The pads keep the 10k pull-ups, because
    LPUART1 is also the ROM's serial-download UART (HDG Table 8) and a floating RX reads as a start
    bit. It is NOT on an RJ45 port (docs/field-io.md "Debug and console access" says why)."""
    assert by_ref["J4"].lcsc == "C160404" and by_ref["J4"].value == "SM04B-SRSS-TB"
    assert set(by_ref["J4"].nets.values()) == {"GND", "QWIIC_3V3", "QWIIC_SDA", "QWIIC_SCL"}, (
        "J4 is the Qwiic connector now, with no UART on it"
    )
    pads = {p.ref: p.nets["1"] for p in _pads(m)}
    assert pads["TP16"] == "CONSOLE_TXD" and pads["TP17"] == "CONSOLE_RXD"
    assert pads["TP9"] == "VDD_3V3" and pads["TP15"] == "GND", "the header's other two pins"
    for net, fn in (("CONSOLE_TXD", "LPUART1_TX"), ("CONSOLE_RXD", "LPUART1_RX")):
        assert fn in core.PINMAP[pads_for(core, net)[0]][1], net
        assert {net, NVCC_GPIO1} in _two_pin_nets(m, "10k"), net
    # not on the field block: no J7 contact carries a console net
    assert not {n for n in by_ref["J7"].nets.values() if n.startswith("CONSOLE")}


def test_the_qwiic_connector_is_i2c_on_lpi2c1_with_protection(m, by_ref, core):
    """J4: JST SH 4-pin, SparkFun Qwiic pin order 1 GND, 2 3V3, 3 SDA, 4 SCL. LPI2C1 on
    GPIO_SD_B1_04/05 (the pads the field analog bus used; LPI2C4 is the backplane SMBus, a
    different bus). 4k7 pull-ups from the line the board already has, the USB array's twin as ESD
    protection, and the 3V3 through the F2 0R position with the cable's 226 mA as its budget."""
    j4 = by_ref["J4"]
    assert j4.nets == {"1": "GND", "2": "QWIIC_3V3", "3": "QWIIC_SDA", "4": "QWIIC_SCL"}
    assert j4.footprint.endswith("JST_SH_SM04B-SRSS-TB_1x04-1MP_P1.00mm_Horizontal")
    for net, fn in (("QWIIC_SCL", "LPI2C1_SCL"), ("QWIIC_SDA", "LPI2C1_SDA")):
        (pad,) = pads_for(core, net)
        assert fn in core.PINMAP[pad][1], (net, core.PINMAP[pad])
        assert {net, "VDD_3V3"} in _two_pin_nets(m, "4k7"), net
    # not the backplane bus, not the (removed) field analog bus
    assert not {"SMBCLK", "SMBDAT"} & set(j4.nets.values())
    # ESD: the second SRV05-4, one channel on each line, rail pin on 3V3
    esd = [p for p in m.parts if p.lcsc == "C7420376"]
    assert len(esd) == 2
    q = next(p for p in esd if "QWIIC_SDA" in p.nets.values())
    assert q.nets["1"] == "QWIIC_SCL" and q.nets["3"] == "QWIIC_SDA"
    assert q.nets["2"] == "GND" and q.nets["5"] == "VDD_3V3"
    # 3V3: only through the F2 position, a 0R, so a fuse or PTC can replace it
    assert resistors_between(m, "VDD_3V3", "QWIIC_3V3") == [0.0]
    assert all(
        "QWIIC_3V3" not in p.nets.values() or p.ref in ("J4",) or p.value in ("0R", "1u") for p in m.parts
    )
    # budget: the cable's conservative limit, on top of the 0.7 A design point, inside the buck
    qwiic_a, board_a = 0.226, BOARD_3V3_A
    assert board_a + qwiic_a < 3.0 * 0.5, "under half the TPS5430's rating, as the Qwiic FAQ asks"
    # 4k7 pull-up current: under the 3 mA I2C sink limit
    assert V3V3 / 4700.0 < 3e-3


def test_the_pogo_footprint_wires_the_arm_10_pin_swd_pinout(m, by_ref, core):
    """J5 is the Tag-Connect TC2050-IDC-NL footprint, 10 pads in the ARM Cortex Debug order the
    cable wires 1:1. It is copper: no BOM line, no CPL row, no LCSC. SWO and TDI have no net
    because their pads (JTAG_TDO / JTAG_TDI = GPIO_AD_B0_10 / _09) are PHY_INT_B / PHY_RST_B."""
    j5 = by_ref["J5"]
    assert j5.footprint == "imx8nano:TC2050-IDC-NL_2x05_P1.27mm"
    assert j5.in_bom is False and j5.dnp is True and not j5.lcsc
    assert j5.nets == {
        "1": "VDD_3V3",
        "2": "SWDIO",
        "3": "GND",
        "4": "SWCLK",
        "5": "GND",
        "6": "NC",
        "7": "NC",
        "8": "NC",
        "9": "GND",
        "10": "POR_B",
    }
    assert (
        core.PINMAP["GPIO_AD_B0_06"][1] == "ALT0 JTAG_TMS"
        and core.PINMAP["GPIO_AD_B0_07"][1] == "ALT0 JTAG_TCK"
    )
    assert core.PINMAP["GPIO_AD_B0_10"][0] == "PHY_INT_B" and core.PINMAP["GPIO_AD_B0_09"][0] == "PHY_RST_B"
    # VTref is the card's one I/O rail, and nRESET is the MCU's own power-on-reset input
    assert core.POWER_NET["NVCC_GPIO"] == "VDD_3V3" and core.SIGNAL_NET["POR_B"] == "POR_B"
    nets = _nodes(m)
    for n in ("SWDIO", "SWCLK", "POR_B"):
        assert ("J5", {"SWDIO": "2", "SWCLK": "4", "POR_B": "10"}[n]) in nets[n]
        assert len(nets[n]) >= 2, n


def test_the_phy_and_everything_that_serves_it_survived(m, by_ref, core):
    """Only the jack went. The KSZ8081, its REXT bias, its CONFIG/PHYAD straps, its reset and MDIO
    pull-ups and the whole RMII/MDIO bus stay, so Ethernet can come back on a later revision
    without re-doing the processor side. If a future change really does delete Ethernet, delete
    this test deliberately -- do not let it rot into a pass."""
    phy = by_ref["U2"]
    assert phy.value == "KSZ8081RNBCA-TR" and phy.lcsc == "C89763"
    rmii = {
        "RMII_TXD0",
        "RMII_TXD1",
        "RMII_TXEN",
        "RMII_RXD0",
        "RMII_RXD1",
        "RMII_CRS_DV",
        "RMII_RXER",
        "RMII_REFCLK",
        "ENET_MDC",
        "ENET_MDIO",
    }
    nets = _nodes(m)
    for n in rmii:
        assert len(nets[n]) >= 2, n  # MCU ball + PHY pin
        assert n in phy.nets.values(), n
    for n in rmii:
        assert pads_for(core, n), (n, "no MCU pad carries it any more")
    # REXT trim chain (6.44k), CONFIG0 / PHYAD straps, MDIO + INTRP pull-ups, reset pull-up
    assert resistors_between(m, "PHY_REXT", "PHY_REXT_A") == [4700.0]
    assert resistors_between(m, "PHY_REXT_C", "GND") == [120.0]
    for net, val in (
        ("PHY_CONFIG0", "4k7"),
        ("PHY_AD1", "4k7"),
        ("ENET_MDIO", "1k5"),
        ("PHY_INT_B", "1k5"),
        ("PHY_RST_B", "10k"),
    ):
        assert {net, NVCC_GPIO1} in _two_pin_nets(m, val), net
    assert {"PHY_AD0", "GND"} in _two_pin_nets(m, "1k5"), "PHYAD0 forced low for MDIO address 2"
    assert core.PINMAP["GPIO_AD_B0_09"][0] == "PHY_RST_B", "the MCU still drives PHY reset"
    # and no PHY crystal was ever fitted: XI comes from the MAC's 50 MHz ENET_REF_CLK
    assert phy.nets["9"] == "RMII_REFCLK", "XI (pin 9) is fed by the MAC"
    assert not [p for p in m.parts if p.value == "25MHz"]


def test_every_dnp_pad_is_off_the_bom_and_off_the_cpl(m):
    """A test pad is copper, not a part. in_bom no AND dnp yes, so neither spelling of 'skip this'
    can be the only thing keeping it off the BOM, and no LCSC is needed or implied."""
    pads = _pads(m)
    assert len(pads) == 14, sorted(p.ref for p in pads)  # TP1..TP17 less TP10..TP12 (SWD is on J5)
    for p in pads:
        assert p.in_bom is False, p.ref
        assert p.dnp is True, p.ref
        assert not p.lcsc, (p.ref, p.lcsc)
        assert p.footprint == m.TP_FP, (p.ref, p.footprint)
        assert len(p.nets) == 1, p.ref
        assert "DNP" in p.fields.get("Note", ""), p.ref


def test_the_mdi_pairs_end_on_pads_so_erc_and_the_future_jack_both_work(m, by_ref):
    """Every MDI contact of the removed magjack now lands on a pad: the nets keep a second node
    (no single-pin net, no ERC error) and the pairs are reachable for whatever terminates them.

    Nothing is terminated here: no magnetics, no Bob-Smith network, so the pairs are PHY-side only
    and the card has an Ethernet PHY with no Ethernet port."""
    phy = by_ref["U2"]
    eth = {p.ref: next(iter(p.nets.values())) for p in _pads(m) if p.ref in {f"TP{i}" for i in range(1, 9)}}
    assert len(eth) == 8
    assert set(eth.values()) == ETH_PAD_NETS, sorted(eth.values())
    nets = _nodes(m)
    for n in ("ETH_TXP", "ETH_TXN", "ETH_RXP", "ETH_RXN"):
        assert n in phy.nets.values(), n
        assert len(nets[n]) == 2, (n, nets[n])  # exactly the PHY pin and its pad
        assert any(r.startswith("TP") for r, _ in nets[n]), n
    # the two centre taps a magjack needs are real rails, not invented nets
    assert {"VDD_3V3", "GND"} <= set(eth.values())
    # the LED anode resistors went with the jack rather than feeding nothing
    for n in ("ETH_LED_G_A", "ETH_LED_Y_A"):
        assert not nets[n], (n, "dead anode net left behind")
    for n in ("ETH_LED_G", "ETH_LED_Y"):
        assert len(nets[n]) == 2, (n, nets[n])  # PHY sink pin and its pad


def test_the_debug_pads_are_what_the_pogo_footprint_does_not_carry(m, by_ref, core):
    """The old JST-SH header's seven signals: SWDIO, SWCLK and nRESET moved to the pogo footprint
    J5, VREF is J5 pin 1 and TP9, GND is TP15 and J5's three grounds, ONOFF / WAKEUP stay as pads."""
    dbg = {p.ref: next(iter(p.nets.values())) for p in _pads(m) if p.ref in {f"TP{i}" for i in range(9, 18)}}
    assert set(dbg) == {"TP9", "TP13", "TP14", "TP15", "TP16", "TP17"}, sorted(dbg)
    assert set(dbg.values()) == DEBUG_NETS, sorted(dbg.values())
    # VREF is 3V3 here, and that is the one thing that differs from the i.MX 8M Nano build, where
    # NVCC_JTAG was the 1.8 V bank and VREF needed a pad of its own. Getting it wrong cooks a probe.
    assert core.POWER_NET["NVCC_GPIO"] == "VDD_3V3"
    assert "VDD_1P8" not in set(core.POWER_NET.values())
    assert dbg["TP9"] == "VDD_3V3" and by_ref["J5"].nets["1"] == "VDD_3V3"
    # no SWO pad net: JTAG_TDO's pad carries PHY_INT_B on this board
    assert "SWO" not in dbg.values()
    assert core.PINMAP["GPIO_AD_B0_10"][0] == "PHY_INT_B"


def test_usb_serial_download_is_still_the_flashing_path(m):
    """Removing the debug connector must not have removed the way the card is actually programmed."""
    assert [p for p in m.parts if p.lcsc == "C165948"], "USB-C receptacle"
    nets = _nodes(m)
    assert nets["USB_DP_SOC"] and nets["USB_DN_SOC"]


# --------------------------------------------------------------- bank levels
def test_every_io_bank_is_at_3v3(m, core):
    """One I/O voltage domain, so no level translation anywhere on this board."""
    for rail in ("NVCC_GPIO", "NVCC_EMC", "NVCC_SD0", "NVCC_SD1"):
        assert core.POWER_NET[rail] == "VDD_3V3", rail
    assert "VDD_1P8" not in set(core.POWER_NET.values()), "no 1.8 V rail exists on this variant"


def test_the_backplane_bus_is_native_i2c(m, core):
    """The i.MX 8M Nano had to bit-bang its 3.3 V buses because its single NVCC_I2C bank stayed at
    1.8 V for the PMIC. The RT1062 has four LPI2Cs on the 3.3 V banks, so the backplane SMBus is a
    hardware bus. (The field analog bus, LPI2C1 to the MCP4728 DACs, went with the 4-20 mA
    outputs.)"""
    for net, want in (("SMBCLK", "LPI2C4_SCL"), ("SMBDAT", "LPI2C4_SDA")):
        pads = pads_for(core, net)
        assert len(pads) == 1, (net, pads)
        assert want in core.PINMAP[pads[0]][1], (net, core.PINMAP[pads[0]][1])
        assert {net, NVCC_GPIO1} in _two_pin_nets(m, "4k7"), net


def test_field_io_pin_allocation_is_complete_and_unique(m, core):
    """Every field-I/O net has exactly one pad, and no pad carries two nets."""
    want = (
        {f"DO{i}_G" for i in range(m.N_DO)}
        | {f"DI{i}_N" for i in range(m.N_DI)}
        | {"BID0", "BID1", "BID2"}
        | {f"AI{i}_S" for i in range(m.N_AI)}
        | {"ANDON_R", "ANDON_Y", "ANDON_G", "ANDON_W"}
        | {"SMBCLK", "SMBDAT", "SMBALERT_N"}
        | {f"CAN{b}_TX" for b in (1, 2)}
        | {f"CAN{b}_RX" for b in (1, 2)}
        | {"RS422A_TXD", "RS422A_RXD", "RS422B_TXD", "RS422B_RXD"}
    )
    got = {n for _pad, (n, _a, _w) in core.PINMAP.items()}
    assert want <= got, sorted(want - got)
    for net in want:
        assert len(pads_for(core, net)) == 1, net
