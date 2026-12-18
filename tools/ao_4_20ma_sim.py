#!/usr/bin/env python3
"""4-20 mA output stage model: FlexPWM -> 2 x RC -> LM2904 -> 1k5 -> HL2310A, loop closed on the sense.

Component values are READ FROM THE GENERATED DESIGN (design/imx8nano.py, channel AO0), so a changed
resistor changes every number. Anything that is not a placed component or a datasheet figure the repo
already holds is an ASSUMPTION and is declared in `Opamp` / `Fet` below and swept where it matters.

    python3 tools/ao_4_20ma_sim.py            # every result table of docs/4-20ma.md
    python3 tools/ao_4_20ma_sim.py --netlist  # the ngspice AC netlist (loop gain, loop broken)
    python3 tools/ao_4_20ma_sim.py --ngspice  # run it and compare with the python loop gain

Needs numpy + scipy (the repo's `nix develop` shell has both). ngspice is optional (`nix shell
nixpkgs#ngspice`); nothing pinned by tests/test_4_20ma.py depends on it.

Circuit (loop broken at the inverting input for the stability analysis):

    PWM -R1- F -R2- SET --(+) A(s) --Ro-- OUT ==+== Rg(1k5) -- G         HL2310A: G, S = SNS
                  C1   C2   (-)<-- SNS          |                         gm, Cgs, Cgd
                                          Rc 120R + Ccomp 100n OUT -> SNS         Rs (60 R) SNS -> GND
"""

from __future__ import annotations

import dataclasses
import importlib.util
import math
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy.integrate import solve_ivp

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "design"), str(ROOT / "tools")]
import ao_pwm  # noqa: E402

# ------------------------------------------------------------------ the design, parsed not retyped
_SUFFIX = {"R": 1.0, "k": 1e3, "M": 1e6, "p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3}


def parse_value(text: str) -> float:
    """'1k5' -> 1500, '120R' -> 120, '100n' -> 1e-7, '4k7 1206' -> 4700 (BOM value strings)."""
    tok = text.split()[0]
    m = re.fullmatch(r"(\d+)([RkMpnum])(\d*)", tok)
    if not m:
        raise ValueError(f"unparseable value {text!r}")
    whole, suffix, frac = m.groups()
    return float(f"{whole}.{frac or 0}") * _SUFFIX[suffix]


_DESIGN = None


def load_design():
    """Execute design/imx8nano.py (generator; writes nothing without an argument) and return it."""
    global _DESIGN
    if _DESIGN is None:
        spec = importlib.util.spec_from_file_location(
            "imx8nano_design", ROOT / "design/imx8nano.py"
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _DESIGN = mod
    return _DESIGN


def _two_pin(parts, kind, a, b):
    out = [
        parse_value(p.value)
        for p in parts
        if p.ref.startswith(kind)
        and len(p.nets) == 2
        and set(p.nets.values()) == {a, b}
    ]
    return out


def channel_components(ch: int = 0, design=None) -> dict:
    """Passive values of AO<ch> as placed: lists of ohms / farads between the named nets."""
    parts = (design or load_design()).parts
    n = f"AO{ch}"
    return dict(
        r_pull=_two_pin(parts, "R", f"{n}_PWM", "GND"),
        r1=_two_pin(parts, "R", f"{n}_PWM", f"{n}_F"),
        c1=_two_pin(parts, "C", f"{n}_F", "GND"),
        r2=_two_pin(parts, "R", f"{n}_F", f"{n}_SET"),
        c2=_two_pin(parts, "C", f"{n}_SET", "GND"),
        r_stop=_two_pin(parts, "R", f"{n}_GATE", f"{n}_GR"),
        r_comp=_two_pin(parts, "R", f"{n}_GATE", f"{n}_CC"),
        c_comp=_two_pin(parts, "C", f"{n}_CC", f"{n}_SNS"),
        r_sense=_two_pin(parts, "R", f"{n}_SNS", "GND"),
        # the FET and op-amp wiring, so a re-wired design fails loudly instead of being modelled
        fet=[
            p.lcsc for p in parts if p.nets == {"1": f"{n}_GR", "2": f"{n}_SNS", "3": n}
        ],
        opamp=[
            p.lcsc
            for p in parts
            if p.value == "LM2904DR2G"
            and any(
                p.nets.get(a) == f"{n}_SET"
                and p.nets.get(b) == f"{n}_SNS"
                and p.nets.get(o) == f"{n}_GATE"
                for a, b, o in (("3", "2", "1"), ("5", "6", "7"))
            )
        ],
    )


def parallel(vals) -> float:
    return 1.0 / sum(1.0 / v for v in vals)


# ------------------------------------------------------------------ assumptions (not placed parts)
@dataclass(frozen=True)
class Opamp:
    """LM2904 (onsemi LM258/LM358/LM2904 datasheet figures where the repo already quotes them:
    design/ao_pwm.py OPA). ASSUMED (not tabulated in a datasheet the repo holds): gbw, ro, slew."""

    a0: float = (
        1e5  # open-loop DC gain, 100 dB typ (datasheet: 25 V/mV min, 100 V/mV typ)
    )
    a0_min: float = 25e3
    gbw: float = 1.0e6  # Hz, 1 MHz typ at 25 C (an onsemi plot, not a tabulated figure)
    ro: float = 100.0  # ohm, ASSUMED open-loop output resistance of the class-AB stage
    slew: float = 0.3e6  # V/s, 0.3 V/us typ
    isrc: float = 20e-3  # A, output source current (datasheet 20 mA min)
    isnk: float = 10e-3  # A, output sink current (datasheet 10 mA min)
    vos_max: float = ao_pwm.OPA["vos_max"]  # 7 mV, 10 mV over temperature
    vos_max_temp: float = ao_pwm.OPA["vos_max_temp"]
    ib_max: float = ao_pwm.OPA["ib_max"]  # 250 nA max
    cmrr_db: float = 65.0  # datasheet min 65 dB (70 typ)
    vcc: float = ao_pwm.vcc_at(5e-3)  # AO_VCC, V
    voh_drop: float = ao_pwm.OPA["voh_drop"]

    @property
    def vhi(self) -> float:
        return self.vcc - self.voh_drop

    @property
    def vlo(self) -> float:
        return 0.0  # a single-supply output sinks to a few mV only; modelled as 0

    @property
    def fp(self) -> float:
        return self.gbw / self.a0


@dataclass(frozen=True)
class Fet:
    """HL2310A. The repo holds Rds(on) 125 mOhm max at Vgs 4.5 V, Vgs(th) 2.0 V max, 3 A, 60 V
    (docs/field-io.md). Ciss / Crss come from the JLCPCB listing (247 pF / 19.5 pF, Qg 6 nC); the
    transfer curve (K, n, Vth typ) is ASSUMED. Ciss is swept 100 pF..2 nF."""

    ciss: float = (
        247e-12  # F, JLCPCB parameter table for C7420347 (not read from the PDF); swept
    )
    crss: float = 19.5e-12  # F, same source
    vth: float = 1.5  # V, typical (2.0 V max is the datasheet limit used for headroom)
    k: float = 1.0 / (0.125 * (4.5 - 1.5))  # A/V^2 from Rds(on) max at 4.5 V: 2.67
    n: float = 1.4  # subthreshold slope factor, ASSUMED
    vt: float = 0.02569  # kT/q at 25 C

    @property
    def cgs(self) -> float:
        return self.ciss - self.crss

    @property
    def cgd(self) -> float:
        return self.crss

    def _is(self) -> float:
        return 2 * self.n * (self.k * self.n) * self.vt**2

    def id_of_vgs(self, vgs):
        x = (np.asarray(vgs) - self.vth) / (2 * self.n * self.vt)
        return self._is() * np.log1p(np.exp(x)) ** 2

    def vgs_of_id(self, i):
        q = math.sqrt(i / self._is())
        return self.vth + 2 * self.n * self.vt * math.log(math.expm1(q))

    def gm(self, i):
        q = math.sqrt(i / self._is())
        return math.sqrt(i * self._is()) * (1 - math.exp(-q)) / (self.n * self.vt)


@dataclass(frozen=True)
class Stage:
    """One channel: placed values (from the design) + the op-amp and FET models."""

    r1: float
    r2: float
    c1: float
    c2: float
    r_stop: float
    c_comp: float
    r_sense: float
    r_comp: float = (
        0.0  # ohm in series with c_comp (120R in the design; 0 = the old as-built loop)
    )
    r_pull: float = 100e3
    r_drv: float = 50.0  # ohm, FlexPWM pad driver output resistance (docs/field-io.md "about 50 ohm")
    opa: Opamp = Opamp()
    fet: Fet = Fet()


def stage_from_design(ch: int = 0, design=None) -> Stage:
    c = channel_components(ch, design)
    if c["fet"] != ["C7420347"] or c["opamp"] != ["C18229"]:
        raise ValueError(
            f"AO{ch} is not the HL2310A + LM2904 loop this model describes: {c}"
        )
    for key in ("r_pull", "r1", "c1", "r2", "c2", "r_stop", "r_comp", "c_comp"):
        if len(c[key]) != 1:
            raise ValueError(f"AO{ch}: expected exactly one {key}, got {c[key]}")
    return Stage(
        r1=c["r1"][0],
        r2=c["r2"][0],
        c1=c["c1"][0],
        c2=c["c2"][0],
        r_stop=c["r_stop"][0],
        c_comp=c["c_comp"][0],
        r_comp=c["r_comp"][0],
        r_sense=parallel(c["r_sense"]),
        r_pull=c["r_pull"][0],
    )


# ------------------------------------------------------------------ linear loop analysis
def loop_gain(f, st: Stage, i_op: float):
    """Complex loop gain T(f) of the op-amp + gate network at the DC operating current i_op, and the
    closed-loop Vs/Vset transfer. Nodes Vo (op-amp pin), Vg (gate), Vs (sense/source):
    E = A(s) (Vp - Vs) behind Ro; Ccomp from Vo to Vs; Rg to the gate; Cgs gate-source; Cgd to a
    low-impedance drain; the channel is gm (Vg - Vs) from drain to source; Rs from Vs to ground."""
    f = np.atleast_1d(np.asarray(f, dtype=float))
    s = 2j * np.pi * f
    o, ft = st.opa, st.fet
    gm = ft.gm(i_op)
    a_s = o.a0 / (1 + s / (2 * np.pi * o.fp))
    h = np.empty(f.shape, dtype=complex)
    for k, sk in enumerate(s):
        yc = sk * st.c_comp / (1 + sk * st.c_comp * st.r_comp)
        mat = np.array(
            [
                [1 / o.ro + yc + 1 / st.r_stop, -1 / st.r_stop, -yc],
                [
                    -1 / st.r_stop,
                    1 / st.r_stop + sk * ft.cgd + sk * ft.cgs,
                    -sk * ft.cgs,
                ],
                [-yc, -(gm + sk * ft.cgs), yc + gm + sk * ft.cgs + 1 / st.r_sense],
            ]
        )
        h[k] = np.linalg.solve(mat, np.array([1 / o.ro, 0, 0], dtype=complex))[2]
    t = a_s * h
    return t, t / (1 + t)


@dataclass(frozen=True)
class Margins:
    pm_deg: float
    f_unity: float
    gm_db: float  # np.inf if the phase never reaches -180
    f_180: float
    dc_gain_db: float
    peaking_db: float  # max |closed loop| over frequency, dB


def margins(st: Stage, i_op: float, fmin=1.0, fmax=1e8, npts=4000) -> Margins:
    f = np.logspace(math.log10(fmin), math.log10(fmax), npts)
    t, cl = loop_gain(f, st, i_op)
    mag = np.abs(t)
    ph = np.degrees(np.unwrap(np.angle(t)))
    # unity-gain crossings: take the highest-frequency one, where the loop finally runs out of gain
    idx = np.where((mag[:-1] >= 1) & (mag[1:] < 1))[0]
    if len(idx) == 0:
        pm, fu = math.nan, math.nan
    else:
        k = idx[-1]
        w = (0 - math.log10(mag[k])) / (math.log10(mag[k + 1]) - math.log10(mag[k]))
        fu = float(f[k] * (f[k + 1] / f[k]) ** w)
        pm = float(180 + ph[k] + w * (ph[k + 1] - ph[k]))
    cross = np.where((ph[:-1] > -180) & (ph[1:] <= -180))[0]
    if len(cross) == 0:
        gmd, f180 = math.inf, math.nan
    else:
        k = cross[0]
        w = (-180 - ph[k]) / (ph[k + 1] - ph[k])
        f180 = float(f[k] * (f[k + 1] / f[k]) ** w)
        m180 = 10 ** (
            math.log10(mag[k]) + w * (math.log10(mag[k + 1]) - math.log10(mag[k]))
        )
        gmd = float(-20 * math.log10(m180))
    return Margins(
        pm,
        fu,
        gmd,
        f180,
        float(20 * math.log10(mag[0])),
        float(20 * np.log10(np.abs(cl).max())),
    )


# ------------------------------------------------------------------ time-domain (large signal)
def simulate(
    st: Stage,
    i_from,
    i_to,
    t_end,
    filtered=True,
    n_out=4000,
    c_scale=1.0,
    vdd=ao_pwm.V_3V3,
):
    """Step the commanded current i_from -> i_to (A). `filtered`: the step is applied to the PWM
    average at the pad and goes through both RC stages; else directly at SET (loop-only response).
    Returns (t, i_load): the sink current. Slew, output limits and the FET's exponential/square-law
    transfer are in. States: F, SET, Vi (op-amp internal), Vc = Vo - Vs, Vgs, Vg."""
    o, ft = st.opa, st.fet
    rs = st.r_sense
    wp = 2 * math.pi * o.fp
    vg0 = ft.vgs_of_id(i_from)
    vs0 = i_from * rs
    v_from, v_to = vs0, i_to * rs
    c1, c2 = st.c1 * c_scale, st.c2 * c_scale

    def f(t, x):
        vf, vset, vi, vc, vgs, vg = x
        vp = v_to if t > 0 else v_from
        if not filtered:
            vset = v_to if t > 0 else v_from
        vs = vg - vgs
        vd = vset - vs
        want = wp * (o.a0 * vd - vi)
        dvi = max(-o.slew, min(o.slew, want))
        if (vi >= o.vhi and dvi > 0) or (vi <= o.vlo and dvi < 0):
            dvi = 0.0
        vdrv = min(max(vi, o.vlo), o.vhi)
        rc = st.r_comp
        vo = (vs + vc + rc * (vdrv / o.ro + vg / st.r_stop)) / (
            1 + rc / o.ro + rc / st.r_stop
        )
        io = (vdrv - vo) / o.ro
        if io > o.isrc or io < -o.isnk:
            io = max(-o.isnk, min(o.isrc, io))
            vo = (vs + vc + rc * (io + vg / st.r_stop)) / (1 + rc / st.r_stop)
        ig = (vo - vg) / st.r_stop
        ic = io - ig
        idr = float(ft.id_of_vgs(vgs))
        dvgs = (vs / rs - ic - idr) / ft.cgs
        dvg = (ig - ft.cgs * dvgs) / ft.cgd
        if filtered:
            dvf = ((vp - vf) / st.r1 - (vf - vset) / st.r2) / c1
            dvset = ((vf - vset) / st.r2) / c2
        else:
            dvf = dvset = 0.0
        return [dvf, dvset, dvi, ic / st.c_comp, dvgs, dvg]

    x0 = [v_from, v_from, vg0 + vs0, vg0, vg0, vg0 + vs0]
    ts = np.concatenate(([0.0], np.geomspace(1e-9, t_end, n_out)))
    sol = solve_ivp(
        f,
        (0, t_end),
        x0,
        method="LSODA",
        t_eval=ts,
        rtol=1e-8,
        atol=1e-10,
        first_step=1e-10,
    )
    if not sol.success:
        raise RuntimeError(sol.message)
    idr = ft.id_of_vgs(sol.y[4])
    return sol.t, np.asarray(idr)


def settle_time_of(t, i, i_final, tol):
    """Last instant |i - i_final| > tol, seconds (0 if never outside)."""
    bad = np.where(np.abs(i - i_final) > tol)[0]
    if len(bad) == 0:
        return 0.0
    if bad[-1] + 1 >= len(t):
        return math.inf
    return float(t[bad[-1] + 1])


# ------------------------------------------------------------------ DC transfer, clamp, ripple
V_PWM = ao_pwm.V_3V3
N_PWM = ao_pwm.N_PWM
FIX_R_COMP = (
    120.0  # ohm, the fix now in the design: 120R (BOM line C25079) in series with Ccomp
)
FS_AMPS = 0.020  # "full scale" for the 0.1 % settling band
CLAMP_DUTY = 0.40  # firmware clamp, docs/field-io.md
CLAMP_CODE = int(CLAMP_DUTY * N_PWM)  # floor: 1638 of 4096


def dc_current(
    st,
    code,
    vdd=V_PWM,
    rs_scale=1.0,
    vos=0.0,
    ib=0.0,
    a0=None,
    cmrr_sign=0.0,
    gain_err=0.0,
):
    """Loop current for a PWM compare value `code` (0..N_PWM): the pad averages to code/N x Vdd, the
    100k pull-down and the pad driver divide it by Rp/(Rp+Rdrv), the op-amp's bias current drops
    across the two filter resistors, its offset, finite open-loop gain and CMRR add, and the
    inverting-input bias current adds to the sense current. Vectorised over numpy arrays."""
    o = st.opa
    rs = st.r_sense * rs_scale
    a0 = o.a0 if a0 is None else a0
    v_set = code / N_PWM * vdd * st.r_pull / (st.r_pull + st.r_drv) * (1 + gain_err)
    v_set = v_set + ib * (st.r1 + st.r2 + st.r_drv)
    # fixed-point on Vs: the open-loop gain error needs the gate voltage, itself a function of Vs
    vs = v_set
    for _ in range(4):
        i = np.maximum(vs / rs, 1e-9)
        vgs = np.array([st.fet.vgs_of_id(float(x)) for x in np.atleast_1d(i)]).reshape(
            np.shape(i)
        )
        vo_needed = vs + vgs
        cm = vs * cmrr_sign / 10 ** (o.cmrr_db / 20)
        vs = v_set - vos - cm - vo_needed / a0
    return vs / rs - ib


def ripple_pp_volts(
    st: Stage,
    duty: float,
    c_scale=ao_pwm.C_BIAS * (1 - ao_pwm.C_TOL),
    vdd=V_PWM,
    harmonics=8,
):
    """Peak-to-peak ripple at SET (V): sum of the PWM harmonics' amplitudes (a conservative bound,
    as if in phase) through the loaded RC-RC cascade with both capacitors at their smallest."""
    tot = 0.0
    for k in range(1, harmonics + 1):
        amp = 2 * vdd / (k * math.pi) * abs(math.sin(k * math.pi * duty))
        g = ao_pwm.gain(
            k * ao_pwm.f_pwm(), st.r1, st.c1 * c_scale, st.r2, st.c2 * c_scale
        )
        tot += 2 * amp * g
    return tot


def ripple_current_pp(st: Stage, i_op: float, duty: float | None = None):
    """Load-current ripple at the PWM fundamental and harmonics, A pp: ripple at SET times the
    closed-loop gain Vs/Vset at each harmonic, over the sense resistor (conservative sum)."""
    d = ao_pwm.duty(i_op, rs=st.r_sense) if duty is None else duty
    tot = 0.0
    c_scale = ao_pwm.C_BIAS * (1 - ao_pwm.C_TOL)
    for k in range(1, 9):
        amp = 2 * V_PWM / (k * math.pi) * abs(math.sin(k * math.pi * d))
        fk = k * ao_pwm.f_pwm()
        g = ao_pwm.gain(fk, st.r1, st.c1 * c_scale, st.r2, st.c2 * c_scale)
        _, cl = loop_gain(fk, st, i_op)
        tot += 2 * amp * g * abs(cl[0])
    return tot / st.r_sense


# ------------------------------------------------------------------ error spread
def monte_carlo(
    st: Stage, n=20000, seed=1, temp=False, cal_meter_ua=0.5, cal_meter_rel=2e-4
):
    """Uncalibrated and two-point-calibrated error over component spreads. Uniform distributions
    over the specified limits (conservative against a normal). Returns arrays of errors in A at the
    targets 4, 8, 12, 16, 20 mA: dict(targets, raw, cal). The calibration reads the load current
    with a meter of +/-(cal_meter_ua + cal_meter_rel x reading) at codes for 4 and 20 mA nominal."""
    rng = np.random.default_rng(seed)
    u = lambda lo, hi: rng.uniform(lo, hi, n)  # noqa: E731
    vdd = V_PWM * (1 + u(-ao_pwm.V_3V3_TOL, ao_pwm.V_3V3_TOL))
    r_a = 2 * st.r_sense * (1 + u(-ao_pwm.R_TOL, ao_pwm.R_TOL))
    r_b = 2 * st.r_sense * (1 + u(-ao_pwm.R_TOL, ao_pwm.R_TOL))
    rs_scale = parallel([r_a, r_b]) / st.r_sense
    vlim = st.opa.vos_max_temp if temp else st.opa.vos_max
    vos = u(-vlim, vlim)
    ib = u(0, st.opa.ib_max)
    a0 = u(st.opa.a0_min, st.opa.a0)
    cm = u(-1, 1)
    kw = dict(vdd=vdd, rs_scale=rs_scale, vos=vos, ib=ib, a0=a0, cmrr_sign=cm)
    targets = np.array([4, 8, 12, 16, 20]) * 1e-3
    nom_code = lambda i: np.round(i * st.r_sense / V_PWM * N_PWM)  # noqa: E731
    raw = np.empty((len(targets), n))
    for j, it in enumerate(targets):
        raw[j] = dc_current(st, nom_code(it), **kw) - it
    # calibration: measure at the codes for 4 and 20 mA, fit I = a + g code, invert for each target
    c_lo, c_hi = nom_code(0.004), nom_code(0.020)
    m_lo = dc_current(st, c_lo, **kw)
    m_hi = dc_current(st, c_hi, **kw)
    m_lo = m_lo + u(-1, 1) * (cal_meter_ua * 1e-6 + cal_meter_rel * m_lo)
    m_hi = m_hi + u(-1, 1) * (cal_meter_ua * 1e-6 + cal_meter_rel * m_hi)
    g = (m_hi - m_lo) / (c_hi - c_lo)
    a = m_lo - g * c_lo
    cal = np.empty_like(raw)
    for j, it in enumerate(targets):
        code = np.clip(np.round((it - a) / g), 0, CLAMP_CODE)
        cal[j] = dc_current(st, code, **kw) - it
    return dict(targets=targets, raw=raw, cal=cal)


def worst_case_corners(st: Stage, i_t: float, temp=True):
    """(min, max) load current for a nominal-code command of i_t, all tolerances at their limits."""
    o = st.opa
    vlim = o.vos_max_temp if temp else o.vos_max
    code = np.round(i_t * st.r_sense / V_PWM * N_PWM)
    hi = dc_current(
        st,
        code,
        vdd=V_PWM * (1 + ao_pwm.V_3V3_TOL),
        rs_scale=1 - ao_pwm.R_TOL,
        vos=-vlim,
        ib=o.ib_max,
        a0=o.a0_min,
        cmrr_sign=1,
    )
    lo = dc_current(
        st,
        code,
        vdd=V_PWM * (1 - ao_pwm.V_3V3_TOL),
        rs_scale=1 + ao_pwm.R_TOL,
        vos=vlim,
        ib=0.0,
        a0=o.a0_min,
        cmrr_sign=-1,
    )
    return float(lo), float(hi)


# ------------------------------------------------------------------ ngspice cross-check
def netlist(st: Stage, i_op: float = 0.020) -> str:
    """ngspice AC netlist of the loop gain: the op-amp is a behavioural gain A0 with one pole at
    GBW/A0 (E + RC + buffer + Ro), the FET its small-signal gm + Cgs + Cgd, the loop broken at the
    inverting input (driven by Vtest) with the real SNS node measured. T = -V(sns)/Vtest."""
    o, ft = st.opa, st.fet
    rp, cp = 1e3, 1.0 / (2 * math.pi * o.fp * 1e3)
    return f"""* 4-20 mA loop gain, generated by tools/ao_4_20ma_sim.py (channel AO0, I_op = {i_op * 1e3:g} mA)
* op-amp: A0 = {o.a0:g}, pole {o.fp:.4g} Hz (GBW {o.gbw:g} Hz), Ro = {o.ro:g}
Vtest tst 0 DC 0 AC 1
Bamp x 0 V = {o.a0:g} * (0 - V(tst))
Rp x y {rp:g}
Cp y 0 {cp:.6g}
Ebuf z 0 y 0 1
Ro z out {o.ro:g}
Ccomp out {"cc" if st.r_comp else "sns"} {st.c_comp:.6g}
{f"Rc cc sns {st.r_comp:g}" if st.r_comp else "* no series resistor on Ccomp"}
Rg out gate {st.r_stop:g}
Cgs gate sns {ft.cgs:.6g}
Cgd gate 0 {ft.cgd:.6g}
Gm 0 sns gate sns {ft.gm(i_op):.6g}
Rs sns 0 {st.r_sense:.6g}
.ac dec 100 1 100Meg
.control
run
set noaskquit
wrdata loop.out vdb(sns) vp(sns)
quit
.endc
.end
"""


def run_ngspice(st: Stage, i_op: float):
    """Margins from ngspice, or None if ngspice is not on PATH."""
    exe = shutil.which("ngspice")
    if exe is None:
        return None
    with tempfile.TemporaryDirectory() as td:
        cir = Path(td) / "loop.cir"
        cir.write_text(netlist(st, i_op))
        subprocess.run(
            [exe, "-b", "loop.cir"], cwd=td, capture_output=True, text=True, check=True
        )
        arr = np.loadtxt(Path(td) / "loop.out")
    f, db, ph = arr[:, 0], arr[:, 1], arr[:, 3]
    # T = -V(sns)/Vtest: add pi to the phase (ngspice vp() is in radians), then unwrap from 0 at DC
    ph = np.degrees(np.unwrap(np.angle(np.exp(1j * (ph + math.pi)))))
    idx = np.where((db[:-1] >= 0) & (db[1:] < 0))[0]
    k = idx[-1]
    w = (0 - db[k]) / (db[k + 1] - db[k])
    return dict(
        f_unity=float(f[k] * (f[k + 1] / f[k]) ** w),
        pm_deg=float(180 + ph[k] + w * (ph[k + 1] - ph[k])),
    )


# ------------------------------------------------------------------ report
def _fmt_margin(m: Margins) -> str:
    gm = "inf" if math.isinf(m.gm_db) else f"{m.gm_db:6.1f}"
    return f"PM {m.pm_deg:6.1f} deg @ {m.f_unity / 1e3:8.1f} kHz, GM {gm} dB, DC gain {m.dc_gain_db:5.1f} dB, peak {m.peaking_db:5.1f} dB"


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    st = stage_from_design()
    if "--netlist" in argv:
        print(netlist(st))
        return 0
    if "--ngspice" in argv:
        r = run_ngspice(st, 0.020)
        if r is None:
            print("ngspice not on PATH (nix shell nixpkgs#ngspice)")
            return 1
        m = margins(st, 0.020)
        print(f"ngspice PM {r['pm_deg']:.1f} deg @ {r['f_unity'] / 1e3:.1f} kHz")
        print(f"python  PM {m.pm_deg:.1f} deg @ {m.f_unity / 1e3:.1f} kHz")
        return 0

    rs = st.r_sense
    print("== design values (channel AO0, parsed from design/imx8nano.py)")
    print(
        f"R1 {st.r1:g}  C1 {st.c1:g}  R2 {st.r2:g}  C2 {st.c2:g}  Rpull {st.r_pull:g}  Rgate {st.r_stop:g}  "
        f"Ccomp {st.c_comp:g}  Rsense {rs:g} (2 x 120R)"
    )
    print(f"AO_VCC {st.opa.vcc:.2f} V, op-amp output high limit {st.opa.vhi:.2f} V")

    old = dataclasses.replace(st, r_comp=0.0)
    for label, s_ in (
        ("BEFORE THE FIX (Ccomp 100n straight on the op-amp output)", old),
        (f"AS BUILT: {st.r_comp:g} R in series with Ccomp", st),
    ):
        print(
            f"\n== (b) loop stability, {label}; GBW 1 MHz, Ro {st.opa.ro:g} R, Ciss {st.fet.ciss * 1e12:.0f} pF"
        )
        for i in (0.004, 0.020):
            print(
                f"I = {i * 1e3:4.0f} mA: gm {st.fet.gm(i):.3f} S  "
                + _fmt_margin(margins(s_, i))
            )
        for name, grid in (
            ("Ro (ohm) x GBW (MHz)", "ro"),
            ("Ciss (pF) x GBW (MHz)", "ciss"),
        ):
            gbw_list = (0.6e6, 1.0e6, 1.4e6)
            rows = (
                (30.0, 100.0, 200.0, 300.0)
                if grid == "ro"
                else (100e-12, 247e-12, 500e-12, 1e-9, 2e-9)
            )
            print(f"worst PM over 4 and 20 mA, {name}:")
            print("          " + "".join(f"{g / 1e6:>8.1f}" for g in gbw_list))
            for v in rows:
                out = []
                for gbw in gbw_list:
                    o2 = dataclasses.replace(
                        s_.opa, gbw=gbw, ro=v if grid == "ro" else s_.opa.ro
                    )
                    f2 = s_.fet if grid == "ro" else dataclasses.replace(s_.fet, ciss=v)
                    s2 = dataclasses.replace(s_, opa=o2, fet=f2)
                    out.append(min(margins(s2, i).pm_deg for i in (0.004, 0.020)))
                print(
                    f"{v if grid == 'ro' else v * 1e12:9.0f} "
                    + "".join(f"{x:8.1f}" for x in out)
                )

    print(
        "\n== (a) large-signal step, loop only (SET stepped), settle to 20 uA (0.1 % of 20 mA)"
    )
    for lab, s_ in (("no Rc", old), ("as built", st)):
        for a, b in ((0.004, 0.020), (0.020, 0.004)):
            t, i = simulate(s_, a, b, 200e-6, filtered=False)
            print(
                f"{lab:9s}{a * 1e3:.0f}->{b * 1e3:.0f} mA: loop settles {settle_time_of(t, i, i[-1], 0.001 * FS_AMPS) * 1e6:.2f} us, "
                f"overshoot {(max(i) - b if b > a else b - min(i)) * 1e6:.0f} uA (peak {max(i) * 1e3:.2f} / min {min(i) * 1e3:.2f} mA)"
            )
    print("\n== (a) full step incl. the RC filter (C nominal and +20 %)")
    for cs in (1.0, 1.2):
        for a, b in ((0.004, 0.020), (0.020, 0.004)):
            t, i = simulate(st, a, b, 0.35, c_scale=cs)
            print(
                f"C x{cs:.1f} {a * 1e3:.0f}->{b * 1e3:.0f} mA: settle to 20 uA {settle_time_of(t, i, i[-1], 20e-6) * 1e3:.1f} ms; "
                f"to 16 uA (0.1 % of span) {settle_time_of(t, i, i[-1], 16e-6) * 1e3:.1f} ms"
            )

    print("\n== (c) 40 % clamp")
    print(f"clamp code {CLAMP_CODE} of {N_PWM} = {CLAMP_CODE / N_PWM * 100:.3f} % duty")
    nominal = dc_current(st, CLAMP_CODE)
    lo_c = dc_current(
        st,
        CLAMP_CODE,
        vdd=V_PWM * 0.97,
        rs_scale=1.01,
        vos=st.opa.vos_max_temp,
        a0=st.opa.a0_min,
        cmrr_sign=-1,
    )
    hi_c = dc_current(
        st,
        CLAMP_CODE,
        vdd=V_PWM * 1.03,
        rs_scale=0.99,
        vos=-st.opa.vos_max_temp,
        ib=st.opa.ib_max,
        a0=st.opa.a0_min,
        cmrr_sign=1,
    )
    print(
        f"current at the clamp: nominal {nominal * 1e3:.2f} mA, worst-case {float(lo_c) * 1e3:.2f}..{float(hi_c) * 1e3:.2f} mA"
    )
    need = ao_pwm.duty(0.020, vdd=V_PWM * 0.97, rs=rs * 1.01)
    print(
        f"duty for 20 mA at the low corner (3V3 -3 %, Rs +1 %): {need * 100:.2f} % -> margin {(CLAMP_DUTY - need) * 100:.2f} points"
    )
    print(
        f"gate needs {st.fet.vgs_of_id(float(hi_c)) + float(hi_c) * rs:.2f} V at the high clamp current (typ Vth); "
        f"with Vth 2.0 V: {2.0 + float(hi_c) * rs * 1.01:.2f} V; op-amp can deliver {st.opa.vhi:.2f} V"
    )
    print(f"stuck 100 % duty: {V_PWM / rs * 1e3:.1f} mA")

    print("\n== (d) PWM ripple (smallest C: DC-bias derated, -20 %)")
    print(f"f_pwm {ao_pwm.f_pwm() / 1e3:.2f} kHz")
    worst_pp = 0.0
    for d in np.linspace(0.02, 0.5, 49):
        worst_pp = max(worst_pp, ripple_pp_volts(st, float(d)))
    print(f"ripple at SET, worst over duty (8 harmonics): {worst_pp * 1e6:.1f} uV pp")
    for i in (0.004, 0.012, 0.020):
        ip = ripple_current_pp(st, i)
        print(
            f"load ripple at {i * 1e3:.0f} mA: {ip * 1e6:.3f} uA pp = {ip / ao_pwm.span() * 100:.4f} % of the 16 mA span"
        )

    print("\n== (e) accuracy")
    lsb = ao_pwm.lsb_amps(rs=rs)
    print(
        f"PWM {N_PWM} counts: LSB {lsb * 1e6:.2f} uA, {ao_pwm.codes_across(rs=rs):.0f} codes across 4-20 mA = {ao_pwm.bits(ao_pwm.codes_across(rs=rs)):.2f} bits"
    )
    print(
        "worst-case corners, uncalibrated, nominal code (25 C Vos / over temperature Vos):"
    )
    for it in (0.004, 0.012, 0.020):
        l1, h1 = worst_case_corners(st, it, temp=False)
        l2, h2 = worst_case_corners(st, it, temp=True)
        print(
            f"  {it * 1e3:4.0f} mA: {(l1 - it) * 1e6:+8.0f}/{(h1 - it) * 1e6:+8.0f} uA   temp {(l2 - it) * 1e6:+8.0f}/{(h2 - it) * 1e6:+8.0f} uA"
        )
    for temp in (False, True):
        mc = monte_carlo(st, temp=temp)
        print(f"Monte Carlo n=20000, Vos {'10' if temp else '7'} mV:")
        for j, it in enumerate(mc["targets"]):
            r, c = mc["raw"][j], mc["cal"][j]
            print(
                f"  {it * 1e3:4.0f} mA  raw max|e| {np.abs(r).max() * 1e6:7.0f} uA ({np.abs(r).max() / lsb:6.1f} LSB) 99.9% {np.percentile(np.abs(r), 99.9) * 1e6:7.0f}   "
                f"cal max|e| {np.abs(c).max() * 1e6:6.2f} uA ({np.abs(c).max() / lsb:5.2f} LSB)"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
