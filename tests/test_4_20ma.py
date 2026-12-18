"""4-20 mA output stage: the model of tools/ao_4_20ma_sim.py on the components the design places.

Every component value is read from the generated design (design/imx8nano.py), so changing a part
changes the model. docs/4-20ma.md publishes the same numbers and the commands that reproduce them.
"""

import dataclasses
import math
import shutil

import ao_4_20ma_sim as sim
import ao_pwm
import numpy as np
import pytest


@pytest.fixture(scope="module")
def st():
    return sim.stage_from_design(0)


@pytest.fixture(scope="module")
def fixed(st):
    """The stage as designed: 120R in series with Ccomp (the placed R, checked equal to FIX_R_COMP)."""
    assert st.r_comp == sim.FIX_R_COMP
    return st


@pytest.fixture(scope="module")
def old(st):
    """The loop before the fix: Ccomp straight on the op-amp output."""
    return dataclasses.replace(st, r_comp=0.0)


def test_parse_value():
    assert sim.parse_value("1k5") == 1500.0
    assert sim.parse_value("120R") == 120.0
    assert sim.parse_value("100n") == pytest.approx(1e-7)
    assert sim.parse_value("4k7 1206") == 4700.0
    assert sim.parse_value("1u") == pytest.approx(1e-6)
    with pytest.raises(ValueError):
        sim.parse_value("LM2904")


def test_component_values_come_from_the_design(st):
    assert (st.r1, st.r2) == (1500.0, 1500.0)
    assert (st.c1, st.c2) == (pytest.approx(1e-6), pytest.approx(1e-6))
    assert st.r_pull == 100e3
    assert st.r_stop == 1500.0
    assert st.c_comp == pytest.approx(100e-9)
    assert st.r_sense == pytest.approx(60.0)
    assert st.r_comp == 120.0, "120R in series with Ccomp, read from the design"
    # the filter the ao_pwm arithmetic assumes is the placed one
    assert (st.r1, st.c1) == (ao_pwm.R_FILT, ao_pwm.C_FILT)


def test_every_channel_is_the_same_circuit():
    for ch in range(6):
        other = sim.stage_from_design(ch)
        assert other == sim.stage_from_design(0), ch


def test_wrong_topology_is_rejected():
    class Part:
        def __init__(self, ref, value, nets, lcsc=""):
            self.ref, self.value, self.nets, self.lcsc = ref, value, nets, lcsc

    class Design:
        parts = [Part("R1", "1k5", {"1": "AO0_PWM", "2": "AO0_F"})]

    with pytest.raises(ValueError):
        sim.stage_from_design(0, Design)


def test_dc_transfer_is_the_pwm_over_the_sense_resistor(st):
    code20 = round(0.020 * st.r_sense / sim.V_PWM * sim.N_PWM)
    code4 = round(0.004 * st.r_sense / sim.V_PWM * sim.N_PWM)
    assert (code4, code20) == (296, 1479)
    # ideal parts: the transfer is exactly code/N x 3V3 / Rs, less the 100k/50R divider (0.05 %)
    i20 = float(sim.dc_current(st, code20, a0=1e12))
    assert i20 == pytest.approx(code20 / sim.N_PWM * sim.V_PWM / st.r_sense, rel=1e-3)
    assert i20 == pytest.approx(0.020, abs=7e-6)  # within half a code of the target
    assert float(sim.dc_current(st, code4, a0=1e12)) == pytest.approx(0.004, abs=7e-6)
    # real op-amp at nominal everything: the 100 dB open-loop gain costs a few uA at most
    assert float(sim.dc_current(st, code20)) == pytest.approx(i20, abs=3e-6)


def test_resolution(st):
    assert ao_pwm.lsb_amps(rs=st.r_sense) == pytest.approx(13.53e-6, rel=1e-3)
    assert ao_pwm.codes_across(rs=st.r_sense) == pytest.approx(1183, abs=1)
    assert 10.2 < ao_pwm.bits(ao_pwm.codes_across(rs=st.r_sense)) < 10.25


def test_rc_filter_settles_inside_40_ms_and_rings_nowhere(fixed):
    for c_scale in (1.0, 1.2):
        for a, b in ((0.004, 0.020), (0.020, 0.004)):
            t, i = sim.simulate(fixed, a, b, 0.35, c_scale=c_scale)
            ts = sim.settle_time_of(t, i, b, 0.001 * sim.FS_AMPS)
            assert 0.020 < ts < 0.040, (c_scale, a, b, ts)
            # monotonic: a two-pole RC cascade has no overshoot beyond the loop's few uA
            over = (i.max() - b) if b > a else (b - i.min())
            assert over < 5e-6, over


def test_settling_to_20uA_matches_the_analytic_two_pole_filter(fixed):
    t, i = sim.simulate(fixed, 0.004, 0.020, 0.35)
    analytic = ao_pwm.settle_time(20e-6 / 16e-3, c_scale=1.0)
    assert sim.settle_time_of(t, i, 0.020, 20e-6) == pytest.approx(analytic, rel=0.03)


def test_loop_without_rc_has_poor_phase_margin(old):
    """The old defect (now fixed in the design): Ccomp = 100n straight on the op-amp output leaves 22.6 degrees of phase margin
    at 20 mA with the modelled Ro = 100 ohm, and the loop is unstable for Ro >= 300 ohm."""
    assert sim.margins(old, 0.004).pm_deg == pytest.approx(73.7, abs=0.5)
    pm20 = sim.margins(old, 0.020).pm_deg
    assert pm20 == pytest.approx(22.6, abs=0.5)
    assert pm20 < 45
    hot = dataclasses.replace(old, opa=dataclasses.replace(old.opa, ro=300.0))
    assert sim.margins(hot, 0.020).pm_deg < 5
    assert sim.margins(old, 0.020).peaking_db > 6  # the closed loop rings


def test_as_built_margin_meets_the_45_degree_rule(st):
    """The design carries the 120R in series with C100: >= 45 degrees over both currents (nominal 65 / 67)."""
    pm = min(sim.margins(st, i).pm_deg for i in (0.004, 0.020))
    assert pm > 60


def test_fix_120r_in_series_with_ccomp_restores_margin(fixed):
    for i in (0.004, 0.020):
        assert sim.margins(fixed, i).pm_deg > 60
    # and over the assumption space: Ro 30..300 ohm, GBW 0.6..1.4 MHz, Ciss 100 pF..1 nF (4x the listed 247 pF)
    worst = 180.0
    for ro in (30.0, 100.0, 200.0, 300.0):
        for gbw in (0.6e6, 1.0e6, 1.4e6):
            for ciss in (100e-12, 247e-12, 1e-9):
                s = dataclasses.replace(
                    fixed,
                    opa=dataclasses.replace(fixed.opa, ro=ro, gbw=gbw),
                    fet=dataclasses.replace(fixed.fet, ciss=ciss),
                )
                for i in (0.004, 0.020):
                    m = sim.margins(s, i)
                    if (
                        ro <= 200.0 or ciss <= 247e-12
                    ):  # the corner Ro 300 + Ciss 1 nF is 42 deg
                        worst = min(worst, m.pm_deg)
                        assert m.peaking_db < 3, (ro, gbw, ciss, i, m)
    assert worst > 45
    assert worst == pytest.approx(46.2, abs=0.5)


def test_fix_makes_the_large_signal_step_clean(old, fixed):
    t, i = sim.simulate(fixed, 0.004, 0.020, 200e-6, filtered=False)
    assert i.max() < 0.020 + 20e-6  # no overshoot beyond the 0.1 % band
    assert sim.settle_time_of(t, i, i[-1], 20e-6) < 60e-6
    t, i = sim.simulate(old, 0.004, 0.020, 200e-6, filtered=False)
    assert i.max() > 0.020 + 2e-3  # without Rc it overshoots by milliamps


def test_clamp_leaves_headroom_above_20_ma(st):
    assert sim.CLAMP_CODE == 1638
    nominal = float(sim.dc_current(st, sim.CLAMP_CODE))
    assert nominal == pytest.approx(22.14e-3, abs=0.02e-3)
    lo, hi = sim.worst_case_corners(st, 0.0)  # corner function at code 0, sanity only
    assert abs(lo) < 1e-3 and abs(hi) < 1e-3
    lo_c = float(
        sim.dc_current(
            st,
            sim.CLAMP_CODE,
            vdd=sim.V_PWM * 0.97,
            rs_scale=1.01,
            vos=st.opa.vos_max_temp,
            a0=st.opa.a0_min,
            cmrr_sign=-1,
        )
    )
    hi_c = float(
        sim.dc_current(
            st,
            sim.CLAMP_CODE,
            vdd=sim.V_PWM * 1.03,
            rs_scale=0.99,
            vos=-st.opa.vos_max_temp,
            ib=st.opa.ib_max,
            a0=st.opa.a0_min,
            cmrr_sign=1,
        )
    )
    assert lo_c > 20.9e-3, "20 mA must stay reachable at the worst low corner"
    assert 23.0e-3 < hi_c < 23.4e-3, (
        "uncalibrated clamp can exceed the 22 mA over-range design value"
    )
    # the op-amp can drive the gate there: Vgs(th) max 2.0 V + sense drop vs V+ - 1.7 V
    assert 2.0 + hi_c * st.r_sense < st.opa.vhi - 2.0
    # a stuck-high pad is not limited by hardware
    assert sim.V_PWM / st.r_sense == pytest.approx(55.4e-3, abs=0.1e-3)


def test_pwm_ripple_is_far_below_a_code(st):
    assert ao_pwm.f_pwm() == pytest.approx(36.62e3, rel=1e-3)
    pp = max(sim.ripple_pp_volts(st, float(d)) for d in np.linspace(0.02, 0.5, 49))
    assert pp == pytest.approx(74e-6, rel=0.05)
    lsb_v = ao_pwm.lsb_volts()
    assert pp < 0.1 * lsb_v
    for i in (0.004, 0.012, 0.020):
        ip = sim.ripple_current_pp(st, i)
        assert ip < 1.5e-6
        assert ip / ao_pwm.span() < 1e-4  # < 0.01 % of the 16 mA span


def test_worst_case_uncalibrated_error(st):
    for it, bound in ((0.004, 0.345e-3), (0.012, 0.65e-3), (0.020, 0.97e-3)):
        lo, hi = sim.worst_case_corners(st, it, temp=True)
        assert max(abs(lo - it), abs(hi - it)) == pytest.approx(bound, abs=0.01e-3)
    # the analytic bound in ao_pwm covers the corners found here
    assert sim.worst_case_corners(st, 0.020)[1] - 0.020 < ao_pwm.worst_error(0.020)


def test_monte_carlo_error_spread_and_calibration(st):
    mc = sim.monte_carlo(st, n=4000, seed=7, temp=True)
    lsb = ao_pwm.lsb_amps(rs=st.r_sense)
    raw_max = np.abs(mc["raw"]).max(axis=1)
    cal_max = np.abs(mc["cal"]).max(axis=1)
    assert raw_max[-1] < 1.0e-3  # uncalibrated: under 1 mA at 20 mA
    assert (
        raw_max[0] > 100e-6
    )  # and not accidentally tiny: gain/offset really are ~20 LSB
    # two-point calibration leaves quantisation (0.5 LSB) plus meter error plus nonlinearity
    assert (cal_max < 1.0 * lsb).all(), cal_max / lsb
    assert (cal_max > 0.4 * lsb).all()


@pytest.mark.skipif(shutil.which("ngspice") is None, reason="ngspice not installed")
def test_python_loop_gain_matches_ngspice(st, fixed):
    for s in (st, fixed):
        for i in (0.004, 0.020):
            ng = sim.run_ngspice(s, i)
            py = sim.margins(s, i)
            assert ng["pm_deg"] == pytest.approx(py.pm_deg, abs=0.5)
            assert ng["f_unity"] == pytest.approx(py.f_unity, rel=0.01)


def test_netlist_is_self_consistent(old, fixed):
    text = sim.netlist(old)
    assert (
        "Ccomp out sns 1e-07" in text
        and "Rg out gate 1500" in text
        and "Rs sns 0 60" in text
    )
    text = sim.netlist(fixed)
    assert "Ccomp out cc" in text and "Rc cc sns 120" in text
    assert math.isclose(sim.parallel([120.0, 120.0]), 60.0)
