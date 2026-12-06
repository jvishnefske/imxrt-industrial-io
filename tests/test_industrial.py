"""Industrial I/O invariants: backplane pinout, field-I/O pinouts, andon stack, DI/DO/4-20 mA circuits.

These lock the numbers that docs/backplane.md and docs/field-io.md publish, so the tables and the
generated schematic cannot drift apart.
"""
import collections
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
VREF_ADC = 4.096        # ADS1115 PGA setting used for the 4-20 mA shunts
VREF_DAC = 2.048        # MCP4728 internal reference, gain 1
V24_MAX = 30.0          # IEC 61131-2 upper bound for a nominal 24 V rail
V5_MAX = 5.25           # buck output 5.04 V nominal, +4 % worst case
V3V3 = 3.3
# Per-channel continuous budget with every output driven, published in docs/field-io.md. It is set
# by the backplane's six 24 V contacts, not by the FET: a single channel may carry DO_PEAK_A.
DO_CHANNEL_A = 0.5
DO_PEAK_A = 1.0
LOOP_A = 0.020          # full-scale 4-20 mA loop current, in and out
NVCC_GPIO1 = "VDD_3V3"
# 74HC14 Schmitt thresholds at VCC = 3.3 V, linearly interpolated between the datasheet's 2.0 V and
# 4.5 V rows (Nexperia 74HC14 rev 10 Table 8; it specifies no 3.3 V column). Worst case over
# -40..+125 C. These two numbers are what make a plain divider unable to meet both IEC 61131-2
# Type 1 switching corners -- see docs/field-io.md "Digital inputs".
HC14_VTP_MAX = 1.5 + (3.3 - 2.0) / 2.5 * (3.15 - 1.5)     # 2.358 V
HC14_VTN_MIN = 0.3 + (3.3 - 2.0) / 2.5 * (0.9 - 0.3)      # 0.612 V
HC14_VTP_TYP = 1.18 + (3.3 - 2.0) / 2.5 * (2.38 - 1.18)
HC14_VTN_TYP = 0.52 + (3.3 - 2.0) / 2.5 * (1.4 - 0.52)
R_TOL = 0.01            # every resistor on this board is 1 %
DI_R_TOP, DI_R_BOT = 4700.0, 750.0      # 4k7 1206 over two 1k5 0402 in parallel
SCHOTTKY_VF = 0.30     # 1N5819WS at the ~1 mA the digital-input clamp ever sees

# Datasheet ratings of the parts the electrical claims depend on, keyed by LCSC, so the assertions below
# read the chosen part rather than a literal. Swap a part in bom/unique_parts.csv and either the rating
# check fails or the LCSC is missing here -- both are test failures, not silent passes.
PART_RATING = {
    "C14996": dict(mpn="SS210", vrrm=100.0, i_av=2.0, vf_at_2a=0.85),       # MDD, SMA Schottky
    "C191023": dict(mpn="1N5819WS", vrrm=40.0),                             # SOD-323 Schottky clamp
    "C83325": dict(mpn="SMBJ33CA", vwm=33.0, vbr_min=36.7, vclamp=53.3),    # Littelfuse, 600 W
    "C7420347": dict(mpn="HL2310A", vds=60.0, id_25=3.0, id_100=2.4,        # SOT-23 logic-level N-FET
                     vgs_max=20.0, vgs_th_max=2.0),
    "C9864": dict(mpn="TPS5430DDAR", vin_max=36.0, vin_abs=40.0, vref=1.221),
    "C32677": dict(mpn="PSM712-LF-T7", vwm_pos=12.0, vwm_neg=7.0),          # RS-422 / CAN pair array
    "C12084": dict(mpn="SN65HVD230", vcc_min=3.0, vcc_max=3.6,              # 3.3 V CAN transceiver
                   vbus_abs_min=-4.0, vbus_abs_max=16.0),
    "C626758": dict(mpn="MCP2518FD", vdd_min=2.7, vdd_max=5.5, fosc=(4e6, 20e6, 40e6)),
}

# 74HC14 SO-14: channel n is (nA, nY). Datasheet pinning, rev 10 sec 6.1.
DI_GATE_PINS = [(1, 2), (3, 4), (5, 6), (9, 8), (11, 10), (13, 12)]

_SUFFIX = {"R": 1.0, "k": 1e3, "M": 1e6}


def ohms(value):
    """'120R' -> 120.0, '4k7' -> 4700.0, '4k7 1206' -> 4700.0, '0R' -> 0.0."""
    value = value.split()[0]        # strip the package suffix of e.g. '4k7 1206'
    for s, mul in _SUFFIX.items():
        if value.endswith(s):
            return float(value[:-1]) * mul
        if s in value:
            a, b = value.split(s)
            return (float(a) + float(b) / 10 ** len(b)) * mul
    raise ValueError(value)


def resistors_between(m, a, b):
    """Resistances in ohms of every two-terminal R placed between nets a and b."""
    return [ohms(p.value) for p in m.parts
            if p.ref.startswith("R") and len(p.nets) == 2 and set(p.nets.values()) == {a, b}]


@pytest.fixture(scope="module")
def m():
    spec = importlib.util.spec_from_file_location("imx8nano_design", ROOT / "design/imx8nano.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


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
    di_a = m.N_DI * 24.0 / (DI_R_TOP + DI_R_BOT)     # the Type 1 wetting current is real load now
    return (5.0 / 0.85 / 24.0                        # SoC + LPDDR4 + PHY through the buck
            + m.N_DO * DO_CHANNEL_A                  # discrete outputs, all on
            + (m.N_AI + m.N_AO) * LOOP_A             # every 4-20 mA loop is fed from +24V_FIELD
            + di_a + 0.01)                           # digital inputs + the 3V3 indicators


def test_backplane_24v_contacts_cover_the_current_budget(m):
    """1.5 A per contact (Amphenol 86094327313745ELF), against the budget in docs/backplane.md."""
    budget_a = field_24v_budget(m)
    assert 3.4 < budget_a < 3.7, round(budget_a, 3)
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
    assert j6.lcsc == "C464658"
    assert j6.nets == m.BP_PINOUT, "J6 must carry BP_PINOUT verbatim"


def test_present_strap_and_pullups(m):
    nets = _nodes(m)
    assert {"PRESENT_N", "GND"} in _two_pin_nets(m, "0R")
    for sig, val in (("SMBCLK", "4k7"), ("SMBDAT", "4k7"), ("SMBALERT_N", "10k")):
        assert {sig, NVCC_GPIO1} in _two_pin_nets(m, val), sig
        assert len(nets[sig]) >= 2


def test_board_id_is_three_pulled_up_gpios(m):
    assert len(m.BID_BALLS) == 3
    assert all(b.startswith("GPIO1_IO") for b in m.BID_BALLS), m.BID_BALLS
    for net in m.BID_BALLS.values():
        assert {net, NVCC_GPIO1} in _two_pin_nets(m, "10k"), net


# --------------------------------------------------------------- 24 V input / buck
def test_buck_feedback_divider_gives_5v(m, by_ref):
    """Compute Vout from the placed divider and the datasheet reference."""
    vref = _rating([p for p in m.parts if p.lcsc == "C9864"][0])["vref"]
    top = sum(resistors_between(m, "VBUS_5V", "BUCK_FB_T") + resistors_between(m, "BUCK_FB_T", "BUCK_FB"))
    bot = sum(resistors_between(m, "BUCK_FB", "GND"))
    assert top and bot
    vout = vref * (1 + top / bot)
    assert 4.9 <= vout <= 5.15, round(vout, 3)
    assert vout < PART_RATING["C9864"]["vin_max"]


def test_buck_has_bootstrap_inductor_and_catch_diode(m, by_ref):
    assert {"BUCK_BOOT", "BUCK_PH"} in _two_pin_nets(m, "10n")
    assert any(set(p.nets.values()) == {"BUCK_PH", "VBUS_5V"} for p in m.parts if p.ref.startswith("L"))
    d7 = by_ref["D7"]
    assert d7.nets == {"1": "BUCK_PH", "2": "GND"}, "catch diode cathode on PH"
    assert d7.lcsc == "C14996", "100 V, same line as the flyback (see test_every_diode_on_a_24v_node)"


def test_buck_output_has_an_esr_cap(m):
    """The TPS5430 is internally compensated: an all-ceramic output is unstable."""
    assert any(p.value.startswith("220u") and set(p.nets.values()) == {"VBUS_5V", "GND"}
               for p in m.parts)


def test_24v_input_protection(m, by_ref):
    assert by_ref["D6"].nets == {"1": "P24V", "2": "BP_24V"}, "series blocking diode, cathode inboard"
    assert by_ref["D6"].lcsc == "C14996", "100 V: BP_24V is the surge-exposed node"
    assert by_ref["D8"].lcsc == "C83325", "SMBJ33CA TVS across the 24 V rail"
    assert set(by_ref["D8"].nets.values()) == {"P24V", "GND"}
    assert {"P24V", "P24V_FIELD"} in _two_pin_nets(m, "0R"), "F1 position"


def test_usb_c_no_longer_powers_the_board(m):
    """USB VBUS must reach VBUS_5V only through the DNP 0R bench-power link."""
    nets = _nodes(m)
    usb = [p for p in m.parts if p.lcsc == "C165948"][0]
    assert "VBUS_5V" not in usb.nets.values()
    assert "USB_VBUS" in usb.nets.values()
    link = [p for p in m.parts if p.value == "0R" and set(p.nets.values()) == {"USB_VBUS", "VBUS_5V"}]
    assert len(link) == 1 and "DNP" in link[0].fields.get("Note", "")
    assert nets["USB1_VBUS_R"], "SoC VBUS sense still present"


# --------------------------------------------------------------- andon stack
ANDON_LCSC = {"ANDON_R": "C84256", "ANDON_Y": "C2296", "ANDON_G": "C2297", "ANDON_W": "C34499"}


def test_andon_stack_colours_and_lcsc(m):
    assert set(m.ANDON_BALLS.values()) == set(ANDON_LCSC)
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
    vf = {"C84256": 2.1, "C2296": 2.2, "C2297": 2.8, "C34499": 2.9}   # datasheet typicals
    for net, lcsc in ANDON_LCSC.items():
        rs = resistors_between(m, NVCC_GPIO1, by_lcsc[lcsc].nets["2"])
        assert len(rs) == 1, (net, rs)
        i_ma = (V3V3 - vf[lcsc]) / rs[0] * 1000
        assert 2.0 <= i_ma <= 25.0, (net, rs[0], round(i_ma, 2))


def test_power_led_survives(m, by_ref):
    assert by_ref["D1"].lcsc == "C2286"


# --------------------------------------------------------------- discrete outputs
def test_low_side_outputs(m, by_ref):
    assert m.N_DO == 6, "one full six-contact port of discrete outputs (docs/field-io.md)"
    for i in range(m.N_DO):
        q = by_ref[f"Q{i + 1}"]
        assert q.lcsc == "C7420347", "HL2310A: 60 V, logic-level"
        assert q.nets == {"1": f"DO{i}_GR", "2": "GND", "3": f"DO{i}"}, "1=G 2=S 3=D, low side"
        assert {f"DO{i}_G", f"DO{i}_GR"} in _two_pin_nets(m, "120R"), "gate series resistor"
        assert {f"DO{i}_GR", "GND"} in _two_pin_nets(m, "100k"), "gate pulldown: off at reset"


def test_every_output_has_a_flyback_to_the_load_supply(m):
    for i in range(m.N_DO):
        fly = [p for p in m.parts
               if p.nets.get("1") == "P24V_FIELD" and p.nets.get("2") == f"DO{i}"]
        assert len(fly) == 1, f"DO{i}"
        assert fly[0].lcsc == "C14996", "SS210, 100 V"


def _rating(part):
    assert part.lcsc in PART_RATING, f"{part.ref} is {part.lcsc}: add its datasheet ratings to PART_RATING"
    return PART_RATING[part.lcsc]


def test_every_diode_on_a_24v_node_outranks_the_tvs_clamp(m, by_ref):
    """The TVS is the last thing standing between the 24 V rails and a surge, so anything that stays
    reverse-biased on one of those rails must survive the voltage the TVS lets through."""
    tvs = _rating(by_ref["D8"])
    clamp = tvs["vclamp"]
    assert tvs["vwm"] > V24_MAX, "the TVS must not conduct on a legal 30 V rail"
    on_24v = {"D6": "backplane input block", "D7": "buck catch diode"}
    for i in range(m.N_DO):      # locate the flybacks by connectivity, not by refdes
        fly = [p for p in m.parts if p.nets.get("1") == "P24V_FIELD" and p.nets.get("2") == f"DO{i}"]
        assert len(fly) == 1, f"DO{i} flyback"
        on_24v[fly[0].ref] = f"DO{i} flyback"
    assert len(on_24v) == 2 + m.N_DO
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
    """The analog-output op-amp drives a gate directly, so its rail must stay inside Vgs(max). This is
    the reason the loop driver is on 5 V and not on the 24 V field rail."""
    vgs_max = _rating(by_ref["Q1"])["vgs_max"]
    opa = [p for p in m.parts if p.lcsc == "C398360"][0]
    assert "VBUS_5V" in opa.nets.values()
    assert V5_MAX < vgs_max, (V5_MAX, vgs_max)
    assert V24_MAX > vgs_max, "sanity: the 24 V rail really would have exceeded it"


# --------------------------------------------------------------- discrete inputs
def _di_divider(m, i):
    """(R_top, R_bot) in ohms of digital input i, read off the placed resistors."""
    top = resistors_between(m, f"DI{i}_FLD", f"DI{i}")
    bot = resistors_between(m, f"DI{i}", "GND")
    assert len(top) == 1, (i, top)
    assert len(bot) == 2, (i, bot)        # two 1k5 in parallel
    return top[0], 1 / sum(1 / r for r in bot)


def test_digital_inputs_are_schmitt_gated(m, by_ref):
    """One 74HC14 per six-channel port, inverting, at 3.3 V -- the part the brief asked for."""
    assert m.N_DI == 12, "two full six-contact ports of discrete inputs (docs/field-io.md)"
    gates = [p for p in m.parts if p.lcsc == "C5605"]
    assert len(gates) == (m.N_DI + 5) // 6 == 2, "six channels per package, no package half-used"
    assert len({g.ref for g in gates}) == len(gates), "the second package must not reuse a refdes"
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
    # the SoC reads the inverted output, so the net that reaches a GPIO is the _N one
    assert set(m.DI_BALLS.values()) == {f"DI{i}_N" for i in range(m.N_DI)}


def test_digital_input_divider_and_clamp(m):
    for i in range(m.N_DI):
        top, bot = _di_divider(m, i)
        assert (top, round(bot, 1)) == (DI_R_TOP, DI_R_BOT)
        assert [p.value for p in m.parts
                if p.ref.startswith("R") and set(p.nets.values()) == {f"DI{i}_FLD", f"DI{i}"}] \
            == ["4k7 1206"], "the top resistor must be the 250 mW package"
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
        p_top = i_top ** 2 * top
        assert p_top < 0.6 * 0.250, (i, round(p_top * 1e3, 1))
        p_bot_each = ((V3V3 + SCHOTTKY_VF) ** 2) / 1500.0        # worst case: node held at the clamp
        assert p_bot_each < 0.5 * 0.0625, round(p_bot_each * 1e3, 1)   # 0402 is 62.5 mW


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
        v_off_guaranteed = HC14_VTN_MIN / k_hi     # below this every part reads 0
        v_on_guaranteed = HC14_VTP_MAX / k_lo      # above this every part reads 1
        assert 4.2 <= v_off_guaranteed <= 5.0, (i, round(v_off_guaranteed, 2))
        assert v_on_guaranteed <= 19.2, (i, round(v_on_guaranteed, 2))      # docs/backplane.md rail min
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
        assert 0 < i_clamp * m.N_DI < 0.010, round(i_clamp * m.N_DI * 1e3, 2)   # mA into the 3V3 rail


# --------------------------------------------------------------- 4-20 mA
def test_analog_input_shunt_fits_the_adc_range(m):
    assert m.N_AI == 8, "two ADS1115 at 0x48/0x49, four single-ended channels each, none spare"
    for i in range(m.N_AI):
        assert {f"AI{i}", "GND"} in _two_pin_nets(m, "120R"), "4-20 mA shunt"
        assert {f"AI{i}", f"AI{i}_S"} in _two_pin_nets(m, "4k7"), "series to the ADC input"
    v_full = 0.020 * 120
    assert v_full < VREF_ADC, "20 mA must stay inside the PGA full scale"
    assert v_full < 3.3, "and inside the ADC supply"
    assert 0.004 * 120 > 0.4, "4 mA still well above the noise floor"


def test_analog_output_sink_fits_the_dac_range(m):
    assert m.N_AO == 4, "one MCP4728 quad DAC, all four channels used"
    rs = 120.0 / 2        # two 120R in parallel
    assert 0.020 * rs <= VREF_DAC, "20 mA setpoint must be reachable from the DAC"
    for i in range(m.N_AO):
        q = [p for p in m.parts if p.nets == {"1": f"AO{i}_GR", "2": f"AO{i}_SNS", "3": f"AO{i}"}]
        assert len(q) == 1 and q[0].lcsc == "C7420347", f"AO{i} sink FET"
        assert _two_pin_nets(m, "120R").count({f"AO{i}_SNS", "GND"}) == 2, "2 x 120R = 60R sense"


def test_opamp_runs_off_5v_so_the_fet_gate_stays_in_spec(m):
    opa = [p for p in m.parts if p.lcsc == "C398360"]
    assert len(opa) == (m.N_AO + 1) // 2, "one dual op-amp per two current outputs"
    for o in opa:
        assert "VBUS_5V" in o.nets.values(), "not the 24 V rail: Vgs max is +/-20 V"
        assert "P24V_FIELD" not in o.nets.values()


def test_both_adcs_are_strapped_to_different_addresses(m):
    adcs = [p for p in m.parts if p.lcsc == "C37593"]
    assert len(adcs) == -(-m.N_AI // 4), "four single-ended inputs per ADS1115"
    addrs = {a.nets["1"] for a in adcs}       # pin 1 = ADDR
    assert addrs == {"GND", NVCC_GPIO1}, "0x48 and 0x49; never two devices on one address"
    reading = {n for a in adcs for k, n in a.nets.items() if k in "4567" and n.startswith("AI")}
    assert reading == {f"AI{i}_S" for i in range(m.N_AI)}


def test_adc_and_dac_addresses_are_strapped(m):
    adc = [p for p in m.parts if p.lcsc == "C37593"][0]
    assert "GND" in adc.nets.values(), "ADDR strapped (0x48), never floating"
    dac = [p for p in m.parts if p.lcsc == "C478093"][0]
    assert "DAC_LDAC" in dac.nets.values(), "LDAC must be GPIO-driven to program the I2C address"


# --------------------------------------------------------------- RS-422
def test_two_full_duplex_rs422_ports(m):
    tx = [p for p in m.parts if p.lcsc == "C916162"]
    assert len(tx) == 2
    for p, port, uart in zip(tx, "AB", ("UART1", "UART3")):
        n = p.nets
        assert n["3"] == f"{uart}_TXD" and n["2"] == f"{uart}_RXD"
        assert {n["5"], n["6"]} == {f"TX{port}_P", f"TX{port}_N"}
        assert {n["7"], n["8"]} == {f"RX{port}_P", f"RX{port}_N"}
        assert n["1"] == NVCC_GPIO1, "3.3 V part on the 3.3 V UART bank"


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
def test_two_can_fd_buses_exist_at_all(m, by_ref):
    """The i.MX 8M Nano has no CAN peripheral, so each bus is a controller plus a transceiver."""
    ctl = [p for p in m.parts if p.lcsc == "C626758"]
    trx = [p for p in m.parts if p.lcsc == "C12084"]
    assert len(ctl) == len(trx) == m.N_CAN == 2
    assert not [b for b in m.SIGNAL_NET if b.startswith("FLEXCAN")], "no CAN ball to use"


def test_can_controllers_share_one_spi_and_have_their_own_select_and_irq(m):
    ctl = sorted((p for p in m.parts if p.lcsc == "C626758"), key=lambda p: p.ref)
    shared = {"10": "CAN_SCLK", "11": "CAN_MOSI", "12": "CAN_MISO"}      # SCK / SDI / SDO
    cs, irq = set(), set()
    for i, c in enumerate(ctl, 1):
        for pin, net in shared.items():
            assert c.nets[pin] == net, (c.ref, pin)
        assert c.nets["14"] == NVCC_GPIO1 and c.nets["7"] == "GND"       # VDD / VSS at 3.3 V
        cs.add(c.nets["13"]); irq.add(c.nets["4"])
    assert len(cs) == len(irq) == m.N_CAN, "a shared bus needs one chip select per device"
    balls = {n: b for b, n in m.SIGNAL_NET.items()}
    for net in cs | irq | set(shared.values()):
        assert balls[net].startswith("ECSPI"), (net, balls.get(net))
    assert m.POWER_NET["NVCC_ECSPI"] == "VDD_3V3", "the MCP2518FD and the bank must agree"


def test_can_controllers_have_a_legal_clock(m, by_ref):
    """MCP2518FD takes 4, 20 or 40 MHz only; CAN FD wants 20 or 40 (datasheet sec 6.1)."""
    legal = PART_RATING["C626758"]["fosc"]
    xtals = [p for p in m.parts if p.ref.startswith("Y") and p.value.endswith("MHz")
             and any(n.startswith("CAN") for n in p.nets.values())]
    assert len(xtals) == m.N_CAN
    for x in xtals:
        hz = float(x.value[:-3]) * 1e6
        assert hz in legal and hz >= 20e6, x.value
        pins = {n for n in x.nets.values() if n != "GND"}
        load = [p for p in m.parts if p.value == "15p"
                and set(p.nets.values()) in [{n, "GND"} for n in pins]]
        assert len(load) == 2, ("two crystal load capacitors", x.ref, pins)


def test_can_transceiver_is_slope_controlled_and_terminated(m):
    trx = [p for p in m.parts if p.lcsc == "C12084"]
    for t in trx:
        assert t.nets["3"] == NVCC_GPIO1 and t.nets["2"] == "GND"       # VCC / GND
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
    assert -arr["vwm_neg"] < trx["vbus_abs_min"], \
        "negative side is not -- documented, and why the field GND must be common"


# --------------------------------------------------------------- the 12-port field block
PAIRS = [(1, 2), (3, 6), (4, 5), (7, 8)]   # T568 twisted pairs on an 8P8C
V_PIN, G_PIN = 7, 8                        # the common field supply pair, identical on all 12 ports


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
    assert sum(1 for v in j7.nets.values() if v == "NC") == 24 + 5 * 6, "LEDs + the five spare ports"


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
    """10/100BASE-TX signals on 1,2,3,6 only. Putting 24 V on 7/8 means a patch lead plugged into a
    field port by mistake puts nothing on the pairs an Ethernet port drives, and a 6P6C or 4P4C plug
    forced into an 8P8C jack (it bridges the middle contacts) never reaches both of them.

    This card has no Ethernet jack any more (J1 removed), but the PHY and its MDI pairs are still
    here on DNP pads, so the constraint has to hold for whatever terminates them next."""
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


def test_the_digital_ports_carry_whole_channel_groups(m):
    """Port 3 = the six outputs, ports 4 and 7 = the twelve inputs, six per port and in order, so a
    port maps to one contiguous GPIO field and a harness never splits a channel group."""
    assert set(_port(m, 3).values()) == {f"DO{i}" for i in range(m.N_DO)} | {"P24V_FIELD", "GND"}
    di = {}
    for port in (4, 7):
        pins = _port(m, port)
        assert set(pins) == set(range(1, 9))
        for n in range(1, 7):
            di[pins[n]] = (port, n)
    assert set(di) == {f"DI{i}_FLD" for i in range(m.N_DI)}
    assert [di[f"DI{i}_FLD"] for i in range(m.N_DI)] == \
        [(4, n) for n in range(1, 7)] + [(7, n) for n in range(1, 7)]


def test_the_analog_ports_use_every_contact(m):
    """Six 4-20 mA inputs on port 5; the remaining two inputs share port 6 with the four outputs,
    which is what makes both ADS1115 and the MCP4728 fully used."""
    got = set(_port(m, 5).values()) | set(_port(m, 6).values())
    assert got == ({f"AI{i}" for i in range(m.N_AI)} | {f"AO{i}" for i in range(m.N_AO)}
                   | {"P24V_FIELD", "GND"})
    for p in (5, 6):
        assert "NC" not in _port(m, p).values(), p


def test_the_spare_ports_are_spare_only_in_their_signal_contacts(m):
    """Ports 7..12 are unpopulated for area, not for want of connector: they still carry the same
    +24 V and GND, so a later build can fit channels without re-terminating the harness."""
    spare = [p for p in range(1, m.RJ_PORTS + 1) if "NC" in _port(m, p).values()]
    assert spare == [8, 9, 10, 11, 12]
    for p in spare:
        pins = _port(m, p)
        assert [pins[n] for n in range(1, 7)] == ["NC"] * 6, p
        assert pins[V_PIN] == "P24V_FIELD" and pins[G_PIN] == "GND", p


def test_the_shield_is_grounded_and_the_led_pins_are_not_connected(m, by_ref):
    j7 = by_ref["J7"]
    assert [j7.nets[str(121 + k)] for k in range(4)] == ["GND"] * 4, "four shield tabs to board GND"
    led = [j7.nets[str(96 + i)] for i in range(1, 25)]
    assert led == ["NC"] * 24, "2 green LEDs in each of the six upper jacks, all unconnected"


def test_populated_channel_counts_match_the_published_allocation(m):
    """The brief allows fewer channels than contacts if 100 x 100 mm will not hold them; this pins
    what was actually built so docs/field-io.md cannot drift from it."""
    assert (m.N_DO, m.N_DI, m.N_AI, m.N_AO, m.N_CAN) == (6, 12, 8, 4, 2)
    populated = sum(1 for p in range(1, m.RJ_PORTS + 1) if "NC" not in _port(m, p).values())
    assert populated == 7, "6 after the 12-port rebuild, + port 7 on the area J1 and J5 freed"
    signal_contacts = sum(1 for (p, n), v in m.RJ_PINOUT.items() if n <= 6 and v != "NC")
    assert signal_contacts == 42 == 7 * 6


# --------------------------------------------------------------- removed connectors, DNP pads
# The signal set the SM07B-SRSS-TB (J5) carried, plus the 3V3 service pad that replaced nothing:
# pad -> net. TMS/TCK double as SWD SWDIO/SWCLK on a Cortex-A53.
DEBUG_NETS = {"JTAG_TMS", "JTAG_TCK", "JTAG_TDI", "JTAG_TDO", "POR_B", "VDD_1P8", "VDD_3V3", "GND"}
# The four MDI contacts of the deleted HR911130A (J1) plus its two centre taps.
ETH_PAD_NETS = {"ETH_TXP", "ETH_TXN", "ETH_RXP", "ETH_RXN", "VDD_3V3", "GND"}


def _pads(m):
    return [p for p in m.parts if p.ref.startswith("TP")]


def test_the_magjack_and_the_jtag_header_are_gone(m, by_ref):
    """J1 (HR911130A, C54408) and J5 (SM07B-SRSS-TB, C160406) are off this card and off the BOM."""
    assert "J1" not in by_ref and "J5" not in by_ref, sorted({"J1", "J5"} & set(by_ref))
    for lcsc in ("C54408", "C160406"):
        assert not [p for p in m.parts if p.lcsc == lcsc], lcsc
    import csv
    rows = list(csv.DictReader(open(ROOT / "bom/unique_parts.csv", newline="")))
    assert not [r for r in rows if r["lcsc"] in ("C54408", "C160406")], \
        "and not left as a dead row in bom/unique_parts.csv either"
    # the remaining connectors: USB-C, microSD, the UART console header, the DIN header, the block
    conns = sorted(p.ref for p in m.parts if p.ref.startswith("J"))
    assert conns == ["J2", "J3", "J4", "J6", "J7"], conns


def test_the_phy_and_everything_that_serves_it_survived(m, by_ref):
    """Only the jack went. The RTL8201F, its 25 MHz crystal, its RSET bias, its mode and reset
    straps and the whole RMII/MDIO bus stay, so Ethernet can come back on a later revision without
    re-doing the processor side. If a future change really does delete Ethernet, delete this test
    deliberately -- do not let it rot into a pass."""
    phy = by_ref["U4"]
    assert phy.value == "RTL8201F-VB-CG"
    assert m.POWER_NET["NVCC_ENET"] == "VDD_3V3"
    rmii = {"RMII_TXD0", "RMII_TXD1", "RMII_TXEN", "RMII_RXD0", "RMII_RXD1", "RMII_CRS_DV",
            "RMII_REFCLK", "ENET_MDC", "ENET_MDIO"}
    nets = _nodes(m)
    for n in rmii:
        assert len(nets[n]) >= 2, n                       # SoC ball + PHY pin
        assert n in phy.nets.values(), n
    balls = {n: b for b, n in m.SIGNAL_NET.items()}
    for n in rmii:
        assert balls[n].startswith("ENET_"), (n, balls.get(n))
    # 25 MHz crystal with both load caps, RSET trim, MDIO pull-up, reset and RMII-mode straps
    xtal = [p for p in m.parts if p.value == "25MHz"]
    assert len(xtal) == 1 and set(xtal[0].nets.values()) == {"PHY_XI", "PHY_XO", "GND"}
    for n in ("PHY_XI", "PHY_XO"):
        assert {n, "GND"} in _two_pin_nets(m, "15p"), n
    assert resistors_between(m, "PHY_RBIAS", "PHY_RB_M") == [120.0]
    assert resistors_between(m, "PHY_RB_M", "GND") == [4700.0, 4700.0]       # 2.47k RSET
    for net, val in (("ENET_MDIO", "10k"), ("PHY_RST_B", "10k"), ("PHY_RMII_SEL", "4k7")):
        assert {net, NVCC_GPIO1} in _two_pin_nets(m, val), net
    assert m.SIGNAL_NET["GPIO1_IO05"] == "PHY_RST_B", "the SoC still drives PHY reset"


def test_every_dnp_pad_is_off_the_bom_and_off_the_cpl(m):
    """A test pad is copper, not a part. in_bom no AND dnp yes, so neither spelling of 'skip this'
    can be the only thing keeping it off the BOM, and no LCSC is needed or implied."""
    pads = _pads(m)
    assert len(pads) == 14, sorted(p.ref for p in pads)
    for p in pads:
        assert p.in_bom is False, p.ref
        assert p.dnp is True, p.ref
        assert not p.lcsc, (p.ref, p.lcsc)
        assert p.footprint == m.TP_FP, (p.ref, p.footprint)
        assert len(p.nets) == 1, p.ref
        assert "DNP" in p.fields.get("Note", ""), p.ref


def test_the_mdi_pairs_end_on_pads_so_erc_and_the_future_jack_both_work(m, by_ref):
    """Every MDI contact of the removed magjack now lands on a pad: the nets keep a second node
    (no single-pin net, no ERC error) and the pairs are reachable for whatever terminates them."""
    phy = by_ref["U4"]
    eth = {p.ref: next(iter(p.nets.values())) for p in _pads(m) if p.ref in {f"TP{i}" for i in range(1, 7)}}
    assert set(eth.values()) == ETH_PAD_NETS, sorted(eth.values())
    nets = _nodes(m)
    for n in ("ETH_TXP", "ETH_TXN", "ETH_RXP", "ETH_RXN"):
        assert n in phy.nets.values(), n
        assert len(nets[n]) == 2, (n, nets[n])            # exactly the PHY pin and its pad
        assert any(r.startswith("TP") for r, _ in nets[n]), n
    # the two centre taps a magjack needs are the only other pads, and they are the real rails
    assert {"VDD_3V3", "GND"} <= set(eth.values())


def test_the_debug_pads_carry_the_whole_old_header_plus_a_3v3_service_pad(m, by_ref):
    """Same seven signals the JST-SH had, so an existing fly-lead harness still fits."""
    dbg = {p.ref: next(iter(p.nets.values())) for p in _pads(m)
           if p.ref in {f"TP{i}" for i in range(7, 15)}}
    assert len(dbg) == 8
    assert set(dbg.values()) == DEBUG_NETS, sorted(dbg.values())
    nets = _nodes(m)
    # JTAG here is 1.8 V logic, so VREF is the NVCC_JTAG rail -- getting this wrong cooks a probe
    assert m.POWER_NET["NVCC_JTAG"] == "VDD_1P8"
    assert "VDD_1P8" in dbg.values(), "no VREF pad for the 1.8 V JTAG bank"
    # reset is the SoC POR_B the PMIC drives, not a net invented for the pads
    assert m.SIGNAL_NET["POR_B"] == "POR_B"
    assert len(nets["POR_B"]) >= 3                        # SoC + PMIC + pad
    for n in ("JTAG_TCK", "JTAG_TDI", "JTAG_TDO"):
        assert len(nets[n]) >= 2, n
    # TMS reaches the SoC through the HDG's series termination, not directly
    assert resistors_between(m, "JTAG_TMS_SOC", "JTAG_TMS") == [120.0, 120.0]
    assert m.SIGNAL_NET["JTAG_TMS"] == "JTAG_TMS_SOC"


def test_usb_serial_download_is_still_the_flashing_path(m):
    """Removing the JTAG connector must not have removed the way the card is actually programmed."""
    strap = [p for p in m.parts if p.value == "0R" and set(p.nets.values()) == {"BOOT_MODE0", "NVCC_SNVS_1P8"}]
    assert len(strap) == 1 and strap[0].dnp, "the Serial Download strap position"
    assert "Serial Download" in strap[0].fields.get("Note", "")
    assert [p for p in m.parts if p.lcsc == "C165948"], "USB-C receptacle"
    assert _nodes(m)["USB_DP_SOC"] and _nodes(m)["USB_DN_SOC"]


# --------------------------------------------------------------- bank levels
def test_field_digital_bank_is_at_3v3(m):
    assert m.POWER_NET["NVCC_NAND"] == "VDD_3V3"
    assert m.POWER_NET["NVCC_GPIO1"] == "VDD_3V3"
    assert m.POWER_NET["NVCC_UART"] == "VDD_3V3"


def test_bitbanged_buses_live_on_a_3v3_bank_not_the_1v8_i2c_bank(m):
    """The 3.3 V field bus and SMBus must not land on NVCC_I2C, which stays at 1.8 V for the PMIC."""
    assert m.POWER_NET["NVCC_I2C"] == "VDD_1P8"
    for net in ("FIO_SCL", "FIO_SDA", "SMBCLK", "SMBDAT", "SMBALERT_N"):
        balls = [b for b, n in m.SIGNAL_NET.items() if n == net]
        assert len(balls) == 1, net
        assert balls[0].startswith("GPIO1_IO"), (net, balls)
    for net in ("FIO_SCL", "FIO_SDA"):
        assert {net, NVCC_GPIO1} in _two_pin_nets(m, "4k7"), net


def test_the_field_digital_io_is_two_contiguous_gpio3_fields(m):
    """The claim DI_PADS makes: six outputs on GPIO3.IO[0..5] and twelve inputs on GPIO3.IO[6..17],
    each a contiguous run, so firmware reads all twelve inputs as one word out of one gpiochip
    instead of gathering bits from scattered banks. Checked against the ball table, not a comment."""
    import csv
    bits = {}
    for r in csv.DictReader(open(ROOT / "data/imx8mn_balls.csv", newline="")):
        fn = r["default_function"]
        if fn.startswith("GPIO3.IO["):
            bits[r["name"]] = int(fn[len("GPIO3.IO["):-1])
    assert len(m.DO_PADS) == m.N_DO and len(m.DI_PADS) >= m.N_DI
    do = [bits[b] for b in m.DO_PADS]
    di = [bits[b] for b in m.DI_PADS[:m.N_DI]]
    assert do == list(range(0, m.N_DO)), do
    assert di == list(range(m.N_DO, m.N_DO + m.N_DI)) == list(range(6, 18)), di
    assert set(do) & set(di) == set()
    # and the nets on those balls are the ones the front ends drive
    assert [m.DI_BALLS[b] for b in m.DI_PADS[:m.N_DI]] == [f"DI{i}_N" for i in range(m.N_DI)]
    assert [m.DO_BALLS[b] for b in m.DO_PADS] == [f"DO{i}_G" for i in range(m.N_DO)]
    # One NAND pad left over. GPIO3 extends past IO[18] onto the SAI5 pads, which are in a
    # different (1.8 V) bank -- the NAND bank is what the 3.3 V field front ends can drive.
    nand = {b for b in bits if b.startswith("NAND_")}
    assert nand - set(m.DO_PADS) - set(m.DI_PADS[:m.N_DI]) == {"NAND_WP_B"}
    assert max(bits[b] for b in nand) == 18 and len(nand) == 19
    assert m.POWER_NET["NVCC_NAND"] == "VDD_3V3"
    assert m.POWER_NET["NVCC_SAI5"] == "VDD_1P8", "the rest of GPIO3 is on a 1.8 V bank"


def test_gpio1_allocation_is_complete_and_unique(m):
    used = {b: n for b, n in m.SIGNAL_NET.items() if b.startswith("GPIO1_IO")}
    assert len(used) == 16, sorted(used)
    assert len(set(used.values())) == 16, "no net on two GPIOs"
