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

TI's example is this board's operating point (3.3 V, 15 uH, 100 uF) with R1 = 10k, R2 = 5.9k,
R3 = 549R, C6 = 1500 pF, C7 = 0.1 uF, C4 = 150 pF. This board uses the same network with every
impedance divided by 6.67, because that lands each value on a part the BOM already has:
R1 = 1k5, R2 = 870R, R3 = 80R, C6 = 10n, C7 = 660n, C4 = 1n.

This module is the arithmetic only. design/imx8nano.py places the parts and
tests/test_economy.py reads them back out of the design and runs these functions on them.
"""
import math

L_OUT = 15e-6           # SWPA6045S150MT
VREF = 1.221            # TPS5430 VSENSE reference, V
F_LC_MAX = 7000.0       # SLVS632 sec. 7.2.3.2.1
N_COUT = 6              # 10u/50V 1206 at the inductor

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
