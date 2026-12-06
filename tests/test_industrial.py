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
V3V3 = 3.3
V3V3_MAX = 3.42         # buck output 3.3226 V nominal, +3 % worst case (reference + divider)
DO_CHANNEL_A = 1.0      # per-channel continuous budget published in docs/field-io.md
BOARD_3V3_A = 0.7       # worst-case board draw on the 3.3 V rail (docs/backplane.md)
BUCK_EFF = 0.85
NVCC_GPIO1 = "VDD_3V3"   # this variant has a single 3.3 V I/O domain (docs/rt1062-pinmap.md)

# Datasheet ratings of the parts the electrical claims depend on, keyed by LCSC, so the assertions below
# read the chosen part rather than a literal. Swap a part in bom/unique_parts.csv and either the rating
# check fails or the LCSC is missing here -- both are test failures, not silent passes.
PART_RATING = {
    "C14996": dict(mpn="SS210", vrrm=100.0, i_av=2.0, vf_at_2a=0.85),       # MDD, SMA Schottky
    "C191023": dict(mpn="1N5819WS", vrrm=40.0),                             # SOD-323 Schottky clamp
    "C83325": dict(mpn="SMBJ33CA", vwm=33.0, vbr_min=36.7, vclamp=53.3),    # Littelfuse, 600 W
    "C7420347": dict(mpn="HL2310A", vds=60.0, id_25=3.0, id_100=2.4,        # SOT-23 logic-level N-FET
                     vgs_max=20.0, vgs_th_max=2.0),
    "C9864": dict(mpn="TPS5430DDAR", vin_max=36.0, vin_abs=40.0, vref=1.221, ton_min_ns=200.0),
    "C32677": dict(mpn="PSM712-LF-T7", vwm_pos=12.0, vwm_neg=7.0),          # RS-422 pair array
}

_SUFFIX = {"R": 1.0, "k": 1e3, "M": 1e6}


def ohms(value):
    """'120R' -> 120.0, '4k7' -> 4700.0, '10k' -> 10000.0, '0R' -> 0.0."""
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


def test_backplane_24v_contacts_cover_the_current_budget(m):
    """1.5 A per contact (Amphenol 86094327313745ELF), against the budget in docs/backplane.md.

    The logic side is smaller than on the i.MX 8M Nano board: one 3.3 V rail at ~0.7 A instead of a
    5 V rail feeding a PMIC and LPDDR4."""
    budget_a = (V3V3 * BOARD_3V3_A / BUCK_EFF / 24.0
                + m.N_DO * DO_CHANNEL_A + m.N_AO * 0.020 + 0.01)
    assert 3.1 < budget_a < 3.3, round(budget_a, 3)
    n = sum(1 for v in m.BP_PINOUT.values() if v == "BP_24V")
    assert n * 1.5 >= 2 * budget_a, (n, round(budget_a, 3))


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
    top = sum(resistors_between(m, "VDD_3V3", "BUCK_FB_T")
              + resistors_between(m, "BUCK_FB_T", "BUCK_FB"))
    bot = sum(resistors_between(m, "BUCK_FB", "BUCK_FB_B1")
              + resistors_between(m, "BUCK_FB_B1", "BUCK_FB_B2")
              + resistors_between(m, "BUCK_FB_B2", "GND"))
    assert top and bot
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


def test_buck_has_bootstrap_inductor_and_catch_diode(m, by_ref):
    assert {"BUCK_BOOT", "BUCK_PH"} in _two_pin_nets(m, "10n")
    assert any(set(p.nets.values()) == {"BUCK_PH", "VDD_3V3"} for p in m.parts if p.ref.startswith("L"))
    d7 = by_ref["D7"]
    assert d7.nets == {"1": "BUCK_PH", "2": "GND"}, "catch diode cathode on PH"
    assert d7.lcsc == "C14996", "100 V, same line as the flyback (see test_every_diode_on_a_24v_node)"


def test_buck_output_has_an_esr_cap(m):
    """The TPS5430 is internally compensated: an all-ceramic output is unstable."""
    assert any(p.value.startswith("220u") and set(p.nets.values()) == {"VDD_3V3", "GND"}
               for p in m.parts)


def test_24v_input_protection(m, by_ref):
    assert by_ref["D6"].nets == {"1": "P24V", "2": "BP_24V"}, "series blocking diode, cathode inboard"
    assert by_ref["D6"].lcsc == "C14996", "100 V: BP_24V is the surge-exposed node"
    assert by_ref["D14"].lcsc == "C83325", "SMBJ33CA TVS across the 24 V rail"
    assert set(by_ref["D14"].nets.values()) == {"P24V", "GND"}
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
    assert not [p for p in m.parts
                if p.value == "0R" and "USB_VBUS" in p.nets.values()], "no bench-power link"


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
    assert m.N_DO == 3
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
    tvs = _rating(by_ref["D14"])
    clamp = tvs["vclamp"]
    assert tvs["vwm"] > V24_MAX, "the TVS must not conduct on a legal 30 V rail"
    on_24v = {"D6": "backplane input block", "D7": "buck catch diode"}
    on_24v.update({f"D{8 + i}": f"DO{i} flyback" for i in range(m.N_DO)})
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
    the reason the loop driver is on a logic rail and not on the 24 V field rail."""
    vgs_max = _rating(by_ref["Q1"])["vgs_max"]
    opa = [p for p in m.parts if p.lcsc == "C398360"][0]
    assert "VDD_3V3" in opa.nets.values()
    assert V3V3_MAX < vgs_max, (V3V3_MAX, vgs_max)
    assert V24_MAX > vgs_max, "sanity: the 24 V rail really would have exceeded it"


# --------------------------------------------------------------- discrete inputs
def test_digital_input_divider_and_clamp(m):
    assert m.N_DI == 3
    for i in range(m.N_DI):
        assert {f"DI{i}_FLD", f"DI{i}"} in _two_pin_nets(m, "100k")
        assert {f"DI{i}", f"DI{i}_M"} in _two_pin_nets(m, "10k")
        assert {f"DI{i}_M", "GND"} in _two_pin_nets(m, "4k7")
        clamp = [p for p in m.parts if p.nets == {"1": NVCC_GPIO1, "2": f"DI{i}"}]
        assert len(clamp) == 1 and clamp[0].lcsc == "C191023", f"DI{i} clamp"


def test_digital_input_level_is_safe_at_24v_and_30v(m):
    """Compute the divider from the resistors the design places, so changing one fails this."""
    for i in range(m.N_DI):
        top = resistors_between(m, f"DI{i}_FLD", f"DI{i}")
        mid = resistors_between(m, f"DI{i}", f"DI{i}_M")
        low = resistors_between(m, f"DI{i}_M", "GND")
        assert len(top) == len(mid) == len(low) == 1, (i, top, mid, low)
        bot = mid[0] + low[0]
        ratio = bot / (top[0] + bot)
        assert 2.9 <= 24.0 * ratio <= V3V3, (i, round(24.0 * ratio, 3))
        assert V24_MAX * ratio < 4.0, "30 V stays inside what the Schottky clamp can hold"
        assert 24.0 / (top[0] + bot) < 2e-3, "documented IEC 61131-2 Type 1 deviation still holds"


# --------------------------------------------------------------- 4-20 mA
def test_analog_input_shunt_fits_the_adc_range(m):
    assert m.N_AI == 2
    for i in range(m.N_AI):
        assert {f"AI{i}", "GND"} in _two_pin_nets(m, "120R"), "4-20 mA shunt"
        assert {f"AI{i}", f"AI{i}_S"} in _two_pin_nets(m, "4k7"), "series to the ADC input"
    v_full = 0.020 * 120
    assert v_full < VREF_ADC, "20 mA must stay inside the PGA full scale"
    assert v_full < 3.3, "and inside the ADC supply"
    assert 0.004 * 120 > 0.4, "4 mA still well above the noise floor"


def test_analog_output_sink_fits_the_dac_range(m):
    assert m.N_AO == 2
    rs = 120.0 / 2        # two 120R in parallel
    assert 0.020 * rs <= VREF_DAC, "20 mA setpoint must be reachable from the DAC"
    for i in range(m.N_AO):
        q = [p for p in m.parts if p.nets == {"1": f"AO{i}_GR", "2": f"AO{i}_SNS", "3": f"AO{i}"}]
        assert len(q) == 1 and q[0].lcsc == "C7420347", f"AO{i} sink FET"
        assert _two_pin_nets(m, "120R").count({f"AO{i}_SNS", "GND"}) == 2, "2 x 120R = 60R sense"


def test_opamp_runs_off_3v3_and_still_reaches_the_20ma_setpoint(m):
    """With the 5 V rail gone the TLV9002 runs on 3.3 V. It has to pull the HL2310A gate to the
    sense voltage plus Vgs(th) to pass 20 mA through the 60 R sense, and that has to be inside its
    rail-to-rail output swing (docs/field-io.md)."""
    opa = [p for p in m.parts if p.lcsc == "C398360"]
    assert len(opa) == 1
    assert "VDD_3V3" in opa[0].nets.values(), "not the 24 V rail: Vgs max is +/-20 V"
    assert "P24V_FIELD" not in opa[0].nets.values()
    needed = 0.020 * (120.0 / 2) + PART_RATING["C7420347"]["vgs_th_max"]
    assert needed < V3V3 * 0.97, (round(needed, 3), "gate drive must fit in the 3.3 V swing")


def test_adc_and_dac_addresses_are_strapped(m):
    adc = [p for p in m.parts if p.lcsc == "C37593"][0]
    assert "GND" in adc.nets.values(), "ADDR strapped (0x48), never floating"
    dac = [p for p in m.parts if p.lcsc == "C478093"][0]
    assert "DAC_LDAC" in dac.nets.values(), "LDAC must be GPIO-driven to program the I2C address"


# --------------------------------------------------------------- RS-422
def test_two_full_duplex_rs422_ports(m):
    tx = [p for p in m.parts if p.lcsc == "C916162"]
    assert len(tx) == 2
    for p, port, uart in zip(tx, "AB", ("RS422A", "RS422B")):
        n = p.nets
        assert n["3"] == f"{uart}_TXD" and n["2"] == f"{uart}_RXD"
        assert {n["5"], n["6"]} == {f"TX{port}_P", f"TX{port}_N"}
        assert {n["7"], n["8"]} == {f"RX{port}_P", f"RX{port}_N"}
        assert n["1"] == NVCC_GPIO1, "3.3 V part on the 3.3 V UART bank"


def test_rs422_receive_pairs_are_terminated_and_protected(m):
    for port in "AB":
        assert {f"RX{port}_P", f"RX{port}_N"} in _two_pin_nets(m, "120R"), port
    arrays = [p for p in m.parts if p.lcsc == "C32677"]
    assert len(arrays) == 4, "one PSM712 per differential pair"
    protected = {frozenset(v for k, v in p.nets.items() if k != "3") for p in arrays}
    assert protected == {frozenset({f"{d}{p}_P", f"{d}{p}_N"}) for d in ("TX", "RX") for p in "AB"}
    assert all(p.nets["3"] == "GND" for p in arrays), "PSM712 pin 3 is the common"


# --------------------------------------------------------------- field RJ45s
PAIRS = [("P1", "P2"), ("P3", "P6"), ("P4", "P5"), ("P7", "P8")]   # T568 twisted pairs on an 8P8C


def test_four_field_rj45s_fully_assigned(m, by_ref):
    assert set(m.RJ_PINOUT) == {"J7", "J8", "J9", "J10"}
    for ref, pinout in m.RJ_PINOUT.items():
        assert set(pinout) == {f"P{i}" for i in range(1, 9)}, ref
        assert by_ref[ref].lcsc == "C77853"
        assert by_ref[ref].nets == {str(i): pinout[f"P{i}"] for i in range(1, 9)}


def test_differential_pairs_sit_on_cable_twisted_pairs(m):
    for ref in ("J7", "J8"):
        pinout = m.RJ_PINOUT[ref]
        got = {frozenset((pinout[a], pinout[b])) for a, b in PAIRS}
        port = "A" if ref == "J7" else "B"
        assert frozenset((f"TX{port}_P", f"TX{port}_N")) in got, ref
        assert frozenset((f"RX{port}_P", f"RX{port}_N")) in got, ref


def test_every_current_loop_sits_on_its_own_twisted_pair(m):
    pinout = m.RJ_PINOUT["J10"]
    pairs = [{pinout[a], pinout[b]} for a, b in PAIRS]
    for i in range(m.N_AI):
        assert {f"AI{i}", "GND"} in pairs, f"AI{i} loop"
    for i in range(m.N_AO):
        assert {f"AO{i}", "P24V_FIELD"} in pairs, f"AO{i} loop"


def test_digital_rj45_carries_the_field_supply_and_its_return(m):
    pinout = m.RJ_PINOUT["J9"]
    vals = set(pinout.values())
    assert {f"DO{i}" for i in range(m.N_DO)} <= vals
    assert {f"DI{i}_FLD" for i in range(m.N_DI)} <= vals
    assert "P24V_FIELD" in vals and "GND" in vals
    assert {pinout["P4"], pinout["P5"]} == {"P24V_FIELD", "GND"}, "supply and return on one pair"


# --------------------------------------------------------------- bank levels
def test_every_io_bank_is_at_3v3(m, core):
    """One I/O voltage domain, so no level translation anywhere on this board."""
    for rail in ("NVCC_GPIO", "NVCC_EMC", "NVCC_SD0", "NVCC_SD1"):
        assert core.POWER_NET[rail] == "VDD_3V3", rail
    assert "VDD_1P8" not in set(core.POWER_NET.values()), "no 1.8 V rail exists on this variant"


def test_field_and_backplane_buses_are_native_i2c(m, core):
    """The i.MX 8M Nano had to bit-bang both 3.3 V buses because its single NVCC_I2C bank stayed at
    1.8 V for the PMIC. The RT1062 has four LPI2Cs on the 3.3 V banks, so both are hardware buses."""
    for net, want in (("FIO_SCL", "LPI2C1_SCL"), ("FIO_SDA", "LPI2C1_SDA"),
                      ("SMBCLK", "LPI2C4_SCL"), ("SMBDAT", "LPI2C4_SDA")):
        pads = pads_for(core, net)
        assert len(pads) == 1, (net, pads)
        assert want in core.PINMAP[pads[0]][1], (net, core.PINMAP[pads[0]][1])
    for net in ("FIO_SCL", "FIO_SDA"):
        assert {net, NVCC_GPIO1} in _two_pin_nets(m, "4k7"), net


def test_field_io_pin_allocation_is_complete_and_unique(m, core):
    """Every field-I/O net has exactly one pad, and no pad carries two nets."""
    want = ({f"DO{i}_G" for i in range(m.N_DO)} | {f"DI{i}" for i in range(m.N_DI)}
            | {"ANDON_R", "ANDON_Y", "ANDON_G", "ANDON_W"} | {"BID0", "BID1", "BID2"}
            | {"SMBCLK", "SMBDAT", "SMBALERT_N", "FIO_SCL", "FIO_SDA", "DAC_LDAC"}
            | {"RS422A_TXD", "RS422A_RXD", "RS422B_TXD", "RS422B_RXD"})
    got = {n for _pad, (n, _a, _w) in core.PINMAP.items()}
    assert want <= got, sorted(want - got)
    for net in want:
        assert len(pads_for(core, net)) == 1, net
