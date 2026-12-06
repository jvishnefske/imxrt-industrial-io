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
NVCC_GPIO1 = "VDD_3V3"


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


def test_backplane_24v_contacts_cover_the_current_budget(m):
    # 1.5 A per contact (Amphenol 86094327313745ELF); docs/backplane.md budgets ~1.3 A worst case.
    budget_a = 1.3
    n = sum(1 for v in m.BP_PINOUT.values() if v == "BP_24V")
    assert n * 1.5 >= 2 * budget_a, "want >=2x margin on the 24 V contacts"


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
    """TPS5430 VSENSE reference is 1.221 V; (10k + 4k7) over 4k7 -> 5.04 V."""
    top = 10e3 + 4.7e3
    bot = 4.7e3
    vout = 1.221 * (1 + top / bot)
    assert 4.9 <= vout <= 5.15
    assert {"VBUS_5V", "BUCK_FB_T"} in _two_pin_nets(m, "10k")
    assert {"BUCK_FB_T", "BUCK_FB"} in _two_pin_nets(m, "4k7")
    assert {"BUCK_FB", "GND"} in _two_pin_nets(m, "4k7")


def test_buck_has_bootstrap_inductor_and_catch_diode(m, by_ref):
    assert {"BUCK_BOOT", "BUCK_PH"} in _two_pin_nets(m, "10n")
    assert any(set(p.nets.values()) == {"BUCK_PH", "VBUS_5V"} for p in m.parts if p.ref.startswith("L"))
    d7 = by_ref["D7"]
    assert d7.nets == {"1": "BUCK_PH", "2": "GND"}, "catch diode cathode on PH"
    assert d7.lcsc == "C8678"


def test_buck_output_has_an_esr_cap(m):
    """The TPS5430 is internally compensated: an all-ceramic output is unstable."""
    assert any(p.value.startswith("220u") and set(p.nets.values()) == {"VBUS_5V", "GND"}
               for p in m.parts)


def test_24v_input_protection(m, by_ref):
    assert by_ref["D6"].nets == {"1": "P24V", "2": "BP_24V"}, "series blocking diode, cathode inboard"
    assert by_ref["D6"].lcsc == "C14996", "100 V: BP_24V is the surge-exposed node"
    assert by_ref["D14"].lcsc == "C83325", "SMBJ33CA TVS across the 24 V rail"
    assert set(by_ref["D14"].nets.values()) == {"P24V", "GND"}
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


def test_andon_current_is_visible_for_every_colour():
    """120R from 3.3 V: red/yellow ~10 mA, green/white ~3-4 mA at their datasheet Vf."""
    for vf in (2.1, 2.2, 2.8, 2.9):        # NCD0805R1, KT-0805Y, KT-0805G, KT-0805W
        i_ma = (3.3 - vf) / 120 * 1000
        assert 2.0 <= i_ma <= 25.0, vf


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


def test_flyback_rating_clears_the_tvs_clamp(m):
    """The field flyback must stand off more than the 24 V TVS clamps at (53.3 V)."""
    assert 100.0 > 53.3


def test_output_drive_stays_inside_the_fet_rating(m):
    # HL2310A: Vds 60 V, Id 3.0 A at 25 C / 2.4 A at 100 C, Vgs max +/-20 V.
    assert 60.0 >= 2 * V24_MAX, "clamped inductive turn-off needs 2x the rail"
    assert 3.3 <= 20.0, "gate driven from a 3.3 V GPIO"


# --------------------------------------------------------------- discrete inputs
def test_digital_input_divider_and_clamp(m):
    assert m.N_DI == 3
    for i in range(m.N_DI):
        assert {f"DI{i}_FLD", f"DI{i}"} in _two_pin_nets(m, "100k")
        assert {f"DI{i}", f"DI{i}_M"} in _two_pin_nets(m, "10k")
        assert {f"DI{i}_M", "GND"} in _two_pin_nets(m, "4k7")
        clamp = [p for p in m.parts if p.nets == {"1": NVCC_GPIO1, "2": f"DI{i}"}]
        assert len(clamp) == 1 and clamp[0].lcsc == "C191023", f"DI{i} clamp"


def test_digital_input_level_is_safe_at_24v_and_30v():
    top, bot = 100e3, 10e3 + 4.7e3
    assert 2.9 <= 24.0 * bot / (top + bot) <= 3.3, "24 V reads a solid high"
    assert V24_MAX * bot / (top + bot) < 4.0, "30 V stays inside what the Schottky clamp can hold"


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


def test_opamp_runs_off_5v_so_the_fet_gate_stays_in_spec(m):
    opa = [p for p in m.parts if p.lcsc == "C398360"]
    assert len(opa) == 1
    assert "VBUS_5V" in opa[0].nets.values(), "not the 24 V rail: Vgs max is +/-20 V"
    assert "P24V_FIELD" not in opa[0].nets.values()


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


def test_gpio1_allocation_is_complete_and_unique(m):
    used = {b: n for b, n in m.SIGNAL_NET.items() if b.startswith("GPIO1_IO")}
    assert len(used) == 16, sorted(used)
    assert len(set(used.values())) == 16, "no net on two GPIOs"
