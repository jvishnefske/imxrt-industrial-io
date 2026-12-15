#!/usr/bin/env python3
"""TPS5430 output filter and loop compensation with ceramic (JLC basic) output capacitors.

The TPS5430's on-chip type-3 compensation assumes an output capacitor whose ESR zero sits below
crossover -- 20-60 mOhm, i.e. a polymer or tantalum part. JLC's basic library has none (its two
tantalums are 1.7 Ohm and 3 Ohm), which is why this board carried an extended 220 uF polymer can.
TI documents the alternative in the datasheet itself: SLVS632 sec. 7.2.3 "Circuit Using Ceramic
Output Filter Capacitors", Figure 7-11 and equations (16)-(23). The network is

    VOUT --+-- R1 --+-- VSENSE          R1 || C6 : zero  Fz2 = 1 / (2 pi R1 C6)
           +-- C6 --+                   C7 + R3  : pole  Fp1 = 1 / (2 pi C7 (R1 || R2))
                    +-- R2 -- GND                  zero  Fz1 = 1 / (2 pi R3 C7)
                    +-- C7 -- R3 -- GND  C4      : noise filter, < C6 / 10
                    +-- C4 -- GND

and the targets hang off the LC resonance of the output filter:

    F_LC = 1 / (2 pi sqrt(L Co))        must be <= 7 kHz            (16), (17)
    Fp1  = 500000 * Vo / F_LC                                         (18)
    Fz1  = 0.7 * F_LC                                                 (19)
    Fz2  = 2.5 * F_LC                   "2.3 to 2.7 work well"        (20)

TI's example is 3.3 V, 15 uH, 100 uF with R1 = 10k, R2 = 5.9k, R3 = 549R, C6 = 1500 pF,
C7 = 0.1 uF, C4 = 150 pF. This board has the same output and the same ~100 uF, but a 10 uH
inductor -- the one part number it shares with the RT1062's on-chip DCDC -- so F_LC is 5.0 kHz
instead of 4.1 and the three targets move with it. The network is the datasheet procedure run for
that LC, with every value built from a line the BOM already has:
R1 = 1k5 || (10k + 10k) = 1395R, R2 = 1k5 || 1k5 + 120R || 120R = 810R, R3 = 120R || 120R = 60R,
C6 = 10n, C7 = 4 x 220n = 880n, C4 = 1n. Eight output capacitors instead of six: with 10 uH the
7 kHz limit needs 51.7 uF, 64.6 uF with the inductor at -20 %, and six derated 10 uF are 58 uF.

The inductor itself is sized by sec. 7.2.1.2.4.1, equations (4)-(6), which are here too:

    L_MIN  = Vout (Vin_max - Vout) / (Vin_max K_IND Iout Fsw)         (4)   K_IND 0.2 to 0.3
    I_RMS  = sqrt(Iout^2 + (Vout (Vin_max - Vout) / (Vin_max L Fsw 0.8))^2 / 12)   (5)
    I_PK   = Iout + Vout (Vin_max - Vout) / (1.6 Vin_max L Fsw)       (6)

("In general, inductor values for use with the TPS5430 are in the range of 10 uH to 100 uH.")

This module is the arithmetic only. design/imx8nano.py places the parts and
tests/test_economy.py reads them back out of the design and runs these functions on them.
"""
import math

# The inductor, by LCSC number: tests/test_economy.py reads the PLACED parts and looks each one up
# here, so a different part number on the board fails until its ratings are entered.
INDUCTORS = {
    "C168076": dict(mpn="FNR6045S100MT", maker="cjiang", l=10e-6, tol=0.20,   # at 100 kHz, 1 V
                    isat=3.2, isat_typ=3.5, irms=2.45, irms_typ=2.7, dcr_max=0.062, dcr_typ=0.048),
}
L_OUT = INDUCTORS["C168076"]["l"]
L_TOL = INDUCTORS["C168076"]["tol"]
# Ratings from the cjiang FNR-series catalogue, 6045 row, which gives a typical and a guaranteed
# column: Isat 3.5 / 3.2 A (inductance down ~30 %), Irms 2.7 / 2.45 A (40 K rise), DCR 48 / 62 mOhm.
# LCSC's parametric listing mixes the typical currents with the maximum DCR. The design uses the
# guaranteed column, so every margin below is against 3.2 A and 2.45 A, not 3.5 and 2.7.
L_ISAT = INDUCTORS["C168076"]["isat"]        # A, saturation current, guaranteed column (3.5 typical)
L_ISAT_TYP = INDUCTORS["C168076"]["isat_typ"]
L_IRMS = INDUCTORS["C168076"]["irms"]        # A, rated RMS for a 40 K rise (2.7 typical)
L_DCR_MAX = INDUCTORS["C168076"]["dcr_max"]  # Ohm (48 mOhm typical)
SAT_MARGIN = 1.2        # the card keeps 20 % between the worst-corner peak and Isat
F_SW = 500e3            # TPS5430 oscillator, 400 / 500 / 600 kHz
I_OUT_MAX = 3.0         # A: the regulator's rating. The board's own load is ~0.7 A.
I_LOAD_LIMIT = 2.0      # A: what the 3.2 A inductor allows (i_load_limit below); 0.93 A is the card's worst
I_LIMIT = (4.0, 5.0, 6.0)   # A: high-side peak current limit, min / typ / max
VREF = 1.221            # TPS5430 VSENSE reference, V
F_LC_MAX = 7000.0       # SLVS632 sec. 7.2.3.2.1
N_COUT = 8              # 10u/50V 1206 at the inductor (six were enough behind 15 uH)

# Fraction of the nominal capacitance left at 3.3 V DC bias, per LCSC part. These are ESTIMATES
# from the usual class-II bias behaviour for the case size and voltage rating (a 50 V 1206 at 7 %
# of its rating barely moves; a 10 V 0402 at a third of its rating has lost about half) -- the
# manufacturer curves were not read. tests/test_economy.py therefore also checks the result at
# 0.6x and 1.2x of this table (docs/economy-bom.md "Buck output filter").
DC_BIAS_3V3 = {
    "C13585": 0.97,     # 10u/50V 1206 X5R, CL31A106KBHNNNE
    "C45783": 0.85,     # 22u/25V 0805 X5R, CL21A226MAQNNNE
    "C23733": 0.55,     # 4u7/10V 0402 X5R, CL05A475MP5NRNC
    "C52923": 0.90,     # 1u/25V 0402 X5R, CL05A105KA5NQNC
    "C16772": 0.90,     # 220n/16V 0402 X7R, CL05B224KO5NNNC
    "C1525": 0.95,      # 100n/16V 0402 X7R, CL05B104KO5NNNC
}


def farads(value):
    """'10u/50V' -> 1e-5, '220n' -> 2.2e-7, '4u7' -> 4.7e-6, '15p' -> 1.5e-11."""
    v = value.split("/")[0].split()[0]
    for s, mul in (("p", 1e-12), ("n", 1e-9), ("u", 1e-6)):
        if s in v:
            a, b = v.split(s)
            return (float(a) + (float(b) / 10 ** len(b) if b else 0.0)) * mul
    raise ValueError(value)


def parallel(*rs):
    return 1.0 / sum(1.0 / r for r in rs)


def co_min(l_out=L_OUT):
    """Equation (16): the smallest output capacitance that keeps F_LC <= 7 kHz."""
    return 1.0 / ((2 * math.pi * F_LC_MAX) ** 2 * l_out)


def f_lc(c_out, l_out=L_OUT):
    """Equation (17)."""
    return 1.0 / (2 * math.pi * math.sqrt(l_out * c_out))


def targets(v_out, flc):
    """Equations (18)-(20): where the datasheet wants the pole and the two zeros."""
    return dict(fp1=500000.0 * v_out / flc, fz1=0.7 * flc, fz2=2.5 * flc)


def network(r1, r2, r3, c6, c7):
    """Equations (21)-(23) solved the other way: what a given set of parts makes."""
    return dict(fp1=1.0 / (2 * math.pi * c7 * parallel(r1, r2)),
                fz1=1.0 / (2 * math.pi * r3 * c7),
                fz2=1.0 / (2 * math.pi * r1 * c6),
                v_out=VREF * (1.0 + r1 / r2))


def effective_c(caps, scale=1.0):
    """Sum of [(value, lcsc)] at 3.3 V bias. A part missing from DC_BIAS_3V3 is a KeyError on
    purpose: a capacitor nobody has a bias figure for must not count towards the loop."""
    return sum(farads(v) * min(1.0, DC_BIAS_3V3[lcsc] * scale) for v, lcsc in caps)


def l_min(v_in_max, v_out, k_ind, i_out=I_OUT_MAX, f_sw=F_SW):
    """Equation (4): the smallest inductor for a ripple of k_ind x i_out."""
    return v_out * (v_in_max - v_out) / (v_in_max * k_ind * i_out * f_sw)


def i_rms(v_in_max, v_out, i_out=I_OUT_MAX, l_out=L_OUT, f_sw=F_SW):
    """Equation (5), with the datasheet's own 0.8 derating of the inductance."""
    ripple = v_out * (v_in_max - v_out) / (v_in_max * l_out * f_sw * 0.8)
    return math.sqrt(i_out ** 2 + ripple ** 2 / 12.0)


def i_peak(v_in_max, v_out, i_out=I_OUT_MAX, l_out=L_OUT, f_sw=F_SW):
    """Equation (6): the 1.6 is 2 x the same 0.8 derating."""
    return i_out + v_out * (v_in_max - v_out) / (1.6 * v_in_max * l_out * f_sw)


def i_load_limit(isat=None, margin=SAT_MARGIN, v_in_max=28.8, v_out=3.3, l_tol=L_TOL):
    """The largest DC load for which the worst-corner peak current stays `margin` below Isat.

    Worst corner as the datasheet's equation (6) allows it: the highest input (24 V + 20 %), the
    inductance at its tolerance floor and the oscillator at its 400 kHz minimum. The ripple term
    does not depend on the load, so the limit is Isat / margin less that ripple half-swing."""
    isat = L_ISAT if isat is None else isat
    ripple_half = i_peak(v_in_max, v_out, i_out=0.0, l_out=L_OUT * (1 - l_tol), f_sw=400e3)
    return isat / margin - ripple_half

