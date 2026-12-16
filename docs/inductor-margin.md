# Inductor margin: cjiang FNR6045S100MT (C168076)

One 10 uH inductor line serves both converters (L1 on the RT1062 on-chip DCDC, L2 on the
TPS5430). This note puts numbers on how much current it really carries and what a bigger part
would buy. Reproduce everything with

    python3 tools/inductor_margin.py --jlc      # --jlc needs the network (live JLC library)
    python3 -m pytest -q tests/test_inductor_margin.py

The arithmetic is `design/buck_comp.py` (SLVS632 eq. 4-6); `tools/inductor_margin.py` only picks
the operating points. Ratings are the **guaranteed** column of the cjiang FNR catalogue row:
Isat 3.2 A, Irms 2.45 A, DCR 62 mOhm max (JLC's listing shows the typical 3.5 / 2.7 A).
Corners: *nominal* = 24 V in, 10 uH, 500 kHz; *worst* = 28.8 V in (24 V +20 %), L -20 % = 8 uH,
oscillator at its 400 kHz minimum. Rule (the card's own): worst-corner peak <= Isat / 1.2 and
Irms <= rating.

## Numbers

| load | corner | A | peak A | Irms A | Isat margin | Irms margin | Cu loss W | rule |
|---|---|---|---|---|---|---|---|---|
| TPS5430 rating | nominal | 3.00 | 3.36 | 3.01 | 0.95x | 0.81x | 0.56 | FAIL |
| TPS5430 rating | worst | 3.00 | 3.57 | 3.01 | 0.90x | 0.81x | 0.56 | FAIL |
| firmware limit | nominal | 2.00 | 2.36 | 2.01 | 1.36x | 1.22x | 0.25 | ok |
| firmware limit | worst | 2.00 | 2.57 | 2.02 | 1.24x | 1.21x | 0.25 | ok |
| card worst case | nominal | 0.93 | 1.29 | 0.95 | 2.49x | 2.57x | 0.06 | ok |
| card worst case | worst | 0.93 | 1.50 | 0.97 | 2.13x | 2.53x | 0.06 | ok |

* At the regulator's 3 A the part saturates (3.57 A > 3.2 A) and runs 23 % over its Irms. The
  10 uH *value* is right; no inductance fixes a 3.2 A Isat at 3 A with the 20 % margin
  (3.2 / 1.2 = 2.67 A < 3 A), and with no margin it would need 28.5 uH.
* `buck_comp.i_load_limit()` gives 2.096 A; the firmware constant `I_LOAD_LIMIT` = 2.0 A is the
  round figure below it. At 2.0 A both rules hold (1.24x Isat, 1.21x Irms).
* The card's own worst case is 0.93 A (0.7 A design point + 0.226 A Qwiic cable): 2.1x Isat. The
  limit costs the card nothing.
* The TPS5430 high-side limit is 4 / 5 / 6 A min/typ/max, so on a hard short the inductor still
  saturates before the cycle-by-cycle limit trips; true of any 10 uH 6x6 part under ~6 A. The
  2.0 A limit does not protect against a short; it is not a margin against one.

## Live JLC library (queried 2026-12-16)

`tools/inductor_margin.py --jlc` swept the endpoint of `tools/jlc_class.py`: **658 distinct
10 uH power inductors, 0 basic, 0 preferred, 658 extended** (a wider ad-hoc sweep found 865, also
0 free-loading). So there is no free-loading 10 uH part of any current rating, and the card's
"basic/preferred with Isat >= 4.5 A" condition cannot be met. C168076 is itself extended
($0.0745 at 1 pc, 33 997 in stock). The best extended alternatives, 6x6 / 7x6.6 mm, Isat >= 4.5 A:

| LCSC | MPN | size | Isat | Irms | DCR | $ (1 pc) | stock | vs C168076 | clears 3 A? |
|---|---|---|---|---|---|---|---|---|---|
| C2849537 | PNLS6045-100M | 6x6 | 4.5 A | 4.5 A | 57 mOhm | 0.0678 | 9 835 | -$0.0067 | yes: 1.26x, Irms ok |
| C7588775 | CR6045H-100M | 6x6 | 4.5 A | 2.7 A | 57 mOhm | 0.0551 | 367 | -$0.0194 | peak yes, Irms 2.7 < 3.01 no |
| C2838203 | BWVS00606045100M00 | 6x6 | 4.5 A | 2.7 A | 57 mOhm | 0.087 | 582 | +$0.0125 | as above |
| C2046332 | SRN6045TA-100M | 6x6 | 4.6 A | 3.2 A | 52 mOhm | 0.2374 | 2 760 | +$0.163 | yes |
| C357225 | TMPC0624H-100MG-D | 7x6.6 | 5.0 A | 3.2 A | 92 mOhm | 0.1858 | 547 | +$0.111 | yes, new land |

Two per board (L1, L2) so the delta is twice the column. These are JLC's listing values, not
read from each maker's datasheet.

## Recommendation

**Keep C168076 with the 2.0 A limit.** The limit is already in the design
(`buck_comp.I_LOAD_LIMIT`, docs/requirements.md sec. 2, docs/backplane.md); the card needs 0.93 A.
Firmware must treat 2.0 A on the 3.3 V rail as a hard budget (no loads that can pull it past
that; the regulator will not warn).

If the owner wants the TPS5430's full 3 A, the drop-in is **C2849537 PNLS6045-100M**: same 6x6
land (it is the part C168076 replaced), still extended so the extended-line count is unchanged,
$0.0067 *cheaper* each, Isat 4.5 A (1.26x the 3 A worst-corner peak) and Irms 4.5 A. Its Irms
column should be confirmed against the maker datasheet before relying on it. No part was swapped.
