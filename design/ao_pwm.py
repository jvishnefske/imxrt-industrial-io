#!/usr/bin/env python3
"""4-20 mA output arithmetic: PWM setpoint, two-pole RC filter, LM2904 loop driver, shunt-regulated
op-amp rail. The numbers docs/field-io.md "4-20 mA outputs" publishes come from here, and
tests/test_industrial.py runs these functions on the parts the design actually places.

The circuit (design/imx8nano.py "4-20 mA in"/"Out"):

    FlexPWM pad -- 1k5 -- A --+-- 1k5 -- SET --+-- LM2904 (+)        loop current I = V(SET) / 60 R
                 100k       1u |             1u |    |   (-) -- SNS --+-- 2 x 120R -- GND
                  |            |                |   OUT -- 1k5 -- gate of HL2310A, source on SNS
                 GND          GND              GND

The RT1062 has no DAC. No DAC is a JLC basic or preferred part, so the setpoint is the duty cycle of
a PWM pad (`FlexPWM`: A/B channels of three submodules) averaged by two RC stages.
"""

import math

F_IPG = 150e6  # Hz, FlexPWM clock (IPG_CLK_ROOT at the default 600 MHz core clock)
N_PWM = 4096  # counts per PWM period: 12 bits, f_pwm = 36.6 kHz
V_3V3 = 3.324  # V, the buck's nominal output (docs/backplane.md); +3 % worst case
V_3V3_TOL = 0.03
R_FILT = 1500.0  # each stage
C_FILT = 1e-6  # each stage, 1u X5R 25 V 0402 (C52923)
C_TOL = 0.20
C_BIAS = 0.90  # fraction of 1u left at 3.3 V DC bias (buck_comp.DC_BIAS_3V3["C52923"], an estimate)
R_SENSE = 120.0 / 2  # two 120R in parallel
R_TOL = 0.01
I_MIN, I_MAX = 0.004, 0.020
I_OVER = 0.022  # the over-range the loop driver must still reach
BITS_TARGET = 10  # the resolution target (the 12-bit MCP4728 it replaces was finer)

# LM2904DR2G (onsemi LM258/LM358/LM2904 datasheet, the PDF LCSC serves for C18229 and C7950)
OPA = dict(
    mpn="LM2904DR2G",
    vs_abs=32.0,
    vs_min=3.0,
    vos_max=0.007,
    vos_max_temp=0.010,
    vos_drift=7e-6,
    ib_max=250e-9,
    ib_typ=45e-9,
    icc_typ=1.0e-3,
    icc_max=1.4e-3,  # per package: 1.2 mA max at 5 V and 2.0 mA at 30 V (datasheet), 1.4 interpolated at 8.6 V
    voh_drop=1.7,  # VOH >= V+ - 1.7 V; the input common mode ends at the same V+ - 1.7 V
    vol=0.02,
    vcm_min=0.0,
)
FET_VGS_TH_MAX = 2.0  # HL2310A
FET_VGS_MAX = 20.0

# the op-amp rail: CJ431 shunt regulator (JCET datasheet for C3113)
CJ431 = dict(
    vref=2.5,
    vref_min=2.475,
    vref_max=2.525,
    iref_max=4e-6,
    ik_min=1.0e-3,
    vka_max=36.0,
    ik_max=0.100,
    # SOT-23: 300 mW at 25 C, R_thJA 417 C/W, Tj 150 C, operating -25..+85 C: the power it
    # can dissipate at the top of its own temperature range
    pd_25=0.300,
    rth_ja=417.0,
    tj_max=150.0,
    t_amb_max=85.0,
)
RAIL_R1 = 10e3 + 1.5e3  # AO_REG -> AO_FB
RAIL_R2 = 4.7e3  # AO_FB -> GND
RAIL_N = 4  # 4k7 1206 in parallel
RAIL_RS = 4.7e3 / RAIL_N  # P24V_FIELD -> AO_REG, 1.175 kOhm
RAIL_RD = 120.0  # AO_REG -> AO_VCC isolation
V24_MIN, V24_MAX = 19.2, 30.0  # IEC 61131-2
V24_SURGE = 53.3  # the SMBJ33CA clamp at 11.26 A
N_OPA = 3
SCHOTTKY_DROP = 0.5  # entry diode + F1 between the backplane and P24V_FIELD, worst case


# ------------------------------------------------------------------ the PWM and its code space
def f_pwm(n=N_PWM, f_ipg=F_IPG):
    return f_ipg / n


def lsb_volts(n=N_PWM, vdd=V_3V3):
    return vdd / n


def lsb_amps(n=N_PWM, vdd=V_3V3, rs=R_SENSE):
    return vdd / n / rs


def codes_across(i_lo=I_MIN, i_hi=I_MAX, n=N_PWM, vdd=V_3V3, rs=R_SENSE):
    """PWM codes between two loop currents: the span is (i_hi - i_lo) x R_SENSE of the 3.3 V swing."""
    return (i_hi - i_lo) * rs / vdd * n


def bits(codes):
    return math.log2(codes)


def duty(i, vdd=V_3V3, rs=R_SENSE):
    return i * rs / vdd


# ------------------------------------------------------------------ the two-pole filter
def poles(r1=R_FILT, c1=C_FILT, r2=R_FILT, c2=C_FILT):
    """The two real poles (rad/s) of the loaded RC-RC cascade: s^2 R1C1R2C2 + s(R1C1 + R1C2 + R2C2) + 1."""
    a, b = r1 * c1 * r2 * c2, r1 * c1 + r1 * c2 + r2 * c2
    d = math.sqrt(b * b - 4 * a)
    return (b - d) / (2 * a), (b + d) / (2 * a)


def gain(f, r1=R_FILT, c1=C_FILT, r2=R_FILT, c2=C_FILT):
    w = 2 * math.pi * f
    a, b = r1 * c1 * r2 * c2, r1 * c1 + r1 * c2 + r2 * c2
    return 1.0 / abs(complex(1 - w * w * a, w * b))


def ripple_pp(vdd=V_3V3, f=None, c_scale=C_BIAS * (1 - C_TOL)):
    """Worst-case peak-to-peak ripple at the setpoint, V: the fundamental of a 50 % duty square wave
    (amplitude 2 vdd / pi, which is the largest of any duty) through the cascade with both
    capacitors at their smallest (DC-bias derated and -20 %). Higher harmonics add < 1 %."""
    f = f_pwm() if f is None else f
    return 2 * (2 * vdd / math.pi) * gain(f, c1=C_FILT * c_scale, c2=C_FILT * c_scale)


def settle_time(tol, c_scale=1 + C_TOL):
    """Seconds for the step response of the cascade to be within `tol` (fraction of the step) of
    its final value, capacitors at their largest. Two real poles p1 < p2 (rad/s):
    y = 1 - (p2 e^(-p1 t) - p1 e^(-p2 t)) / (p2 - p1)."""
    p1, p2 = poles(c1=C_FILT * c_scale, c2=C_FILT * c_scale)
    lo, hi = 0.0, 1.0

    def err(t):
        return (p2 * math.exp(-p1 * t) - p1 * math.exp(-p2 * t)) / (p2 - p1)

    while err(hi) > tol:
        hi *= 2
    for _ in range(80):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if err(mid) > tol else (lo, mid)
    return hi


def settle_half_lsb(bits_=12, i_step=I_MAX, vdd=V_3V3, rs=R_SENSE):
    """Settling of a 0 -> 20 mA step to half a PWM LSB (of `bits_`), seconds."""
    step_v = i_step * rs
    return settle_time(0.5 * vdd / 2**bits_ / step_v)


# ------------------------------------------------------------------ errors, in amps and in % of span
def span():
    return I_MAX - I_MIN


def offset_error(vos=OPA["vos_max"], rs=R_SENSE):
    """Input offset through the sense resistor, A."""
    return vos / rs


def bias_error(ib=OPA["ib_max"], r=2 * R_FILT, rs=R_SENSE):
    """Input bias current through the two filter resistors, referred to the loop current, A."""
    return ib * r / rs


def gain_error(vdd_tol=V_3V3_TOL, r_tol=R_TOL):
    """Fraction of the commanded current: the PWM is referenced to the 3V3 rail, and the sense
    resistor is two 1 % parts."""
    return vdd_tol + r_tol


def worst_error(i_set, temp=True):
    """Worst-case |I_out - I_set| for an UNCALIBRATED output, A: gain x I + offset + bias."""
    vos = OPA["vos_max_temp" if temp else "vos_max"]
    return gain_error() * i_set + offset_error(vos) + bias_error()


# ------------------------------------------------------------------ loop driver headroom
def vgs_needed(i=I_OVER, rs=R_SENSE, vth=FET_VGS_TH_MAX):
    """The op-amp output the gate needs at current i: the source sits at i x R_SENSE."""
    return i * rs * (1 + R_TOL) + vth


# ------------------------------------------------------------------ the op-amp rail
def v_reg(vref=CJ431["vref"], r1=RAIL_R1, r2=RAIL_R2, iref=0.0):
    return vref * (1 + r1 / r2) + iref * r1


def rail_currents(v24):
    """(total from the field rail, into the CJ431) at field-rail voltage v24 with the op-amps drawing
    their worst-case supply current and the divider and the 120R carrying theirs, A."""
    vreg = v_reg()
    i_total = (v24 - vreg) / RAIL_RS
    i_load = N_OPA * OPA["icc_max"] + vreg / (RAIL_R1 + RAIL_R2)
    return i_total, i_total - i_load


def rail_ok_at_minimum(vref=CJ431["vref_max"], drop=SCHOTTKY_DROP):
    """True if the CJ431 still gets its 1 mA minimum at the lowest field rail, worst-case reference."""
    vreg = v_reg(vref=vref, iref=CJ431["iref_max"])
    i_total = (V24_MIN - drop - vreg) / RAIL_RS
    return i_total - N_OPA * OPA["icc_max"] - vreg / (RAIL_R1 + RAIL_R2) >= CJ431["ik_min"]


def vcc_at(i_load, v24=24.0):
    """The op-amp supply AO_VCC at a given load: the regulated node less the 120R drop, V."""
    return v_reg() - RAIL_RD * i_load


def dissipation(v24=V24_MAX):
    """(each of the four 4k7 1206, the CJ431, the 120R), W, at v24 with typical op-amp current."""
    vreg = v_reg()
    i_total = (v24 - vreg) / RAIL_RS
    i_load = N_OPA * OPA["icc_typ"]
    i_cj = i_total - i_load - vreg / (RAIL_R1 + RAIL_R2)
    return ((i_total / RAIL_N) ** 2 * 4700.0, i_cj * vreg, i_load**2 * RAIL_RD)


def cj431_power_limit(t_amb=CJ431["t_amb_max"]):
    """W the SOT-23 CJ431 may dissipate at ambient t_amb: (Tj max - T) / R_thJA."""
    return min(CJ431["pd_25"], (CJ431["tj_max"] - t_amb) / CJ431["rth_ja"])


def surge_current(v=V24_SURGE):
    """Current into the rail at the TVS clamp voltage, A (the CJ431 takes all but the load's)."""
    return (v - v_reg()) / RAIL_RS


if __name__ == "__main__":
    print(
        f"PWM {f_pwm() / 1e3:.2f} kHz, {N_PWM} counts; LSB {lsb_volts() * 1e3:.3f} mV = "
        f"{lsb_amps() * 1e6:.2f} uA"
    )
    c = codes_across()
    print(
        f"codes across 4-20 mA: {c:.0f} = {bits(c):.2f} bits; duty at 4/20/22 mA: "
        f"{duty(0.004):.3f} {duty(0.02):.3f} {duty(0.022):.3f}"
    )
    p1, p2 = poles()
    print(
        f"poles {p1 / 2 / math.pi:.1f} Hz, {p2 / 2 / math.pi:.1f} Hz (nominal C); ripple "
        f"{ripple_pp() * 1e6:.3f} uV pp; settle 0->20 mA to 0.5 LSB(12b) {settle_half_lsb() * 1e3:.0f} ms"
    )
    for i in (0.004, 0.012, 0.020):
        print(
            f"uncalibrated worst error at {i * 1e3:.0f} mA: {worst_error(i) * 1e6:.0f} uA "
            f"({worst_error(i) / i * 100:.1f} % of reading, {worst_error(i) / span() * 100:.2f} % of span)"
        )
    print(
        f"offset {offset_error() * 1e6:.0f} uA ({offset_error() / span() * 100:.2f} % span), bias "
        f"{bias_error() * 1e6:.1f} uA, gain +/-{gain_error() * 100:.0f} %"
    )
    print(
        f"gate needs {vgs_needed():.2f} V; AO_VCC {vcc_at(5e-3):.2f} V -> VOH {vcc_at(5e-3) - OPA['voh_drop']:.2f} V"
    )
    print(
        f"Vreg {v_reg(iref=2e-6):.3f} V ({v_reg(vref=CJ431['vref_min']):.2f}..{v_reg(vref=CJ431['vref_max']):.2f}); "
        f"rail ok at min {rail_ok_at_minimum()}; currents 19.2/30 V: {rail_currents(19.2)} {rail_currents(30.0)}"
    )
    print(
        "dissipation at 30 V (R each, CJ431, 120R):",
        [round(x, 3) for x in dissipation()],
        f"surge {surge_current() * 1e3:.0f} mA",
    )
