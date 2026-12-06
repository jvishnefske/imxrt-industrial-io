# BOM rationalization

**Before: ~115 unique lines (reference i.MX6 BOM). After: 26 unique lines** (see ../bom/unique_parts.csv).
Breakdown: ICs 5, crystals 3, connectors 5, inductor 1, ferrite 1, LED 1, caps 5, resistors 5.

## Rules and justification
- **Caps: 1 package family, 5 values** (HDG counts: mostly 1u; 0.22u treated as 100n, 4.7u as 10u). 100n/1u 0402 (BGA decoupling, 16V X7R/X5R, covers <=5V rails with derating care on 3V3); 10u 0603 and 22u/25V 0805 as bulk (one 25V 22u serves 5V and 3V3 inputs and buck outputs); 15p 0402 for all three crystals (pick crystals with CL ~9-10 pF; 2*(CL-Cstray)=~14p). Eliminated: 220n(91 pcs -> 100n/1u), 10n, 4u7, 1n, 4.7n, 47p, 100p, 220p, 18p, 100u, all 50V/1206 parts (no 12-24V input; USB-C 5V only).
- **Resistors: all 0402, 7 values.** 0R, 10k, 4k7, 1k5, 120R, plus 100k (TSENSOR_RES_EXT 1%) and 510k (24 MHz xtal), both HDG-mandated. Odd values built as series/parallel: RSET 2.49k = 120R + 4k7||4k7 = 2.47k; 240R = 2x120R; TXRTUNE 200R = (2x120R)||1k5||4k7 = 198.2R; USB1_VBUS 30k = 3x10k; JTAG TMS 50R = 2x120R || = 60R. 1% is not enforced on built values (parts are 5%); HDG wants 1% on VBUS 30k, TXRTUNE, ZQ 240R, 100k: use 1% reels for those or accept as deviation. All 0603 resistors (2M,10M,4k99,...) removed with their ICs.
- **Power:** PCA9450B replaces TPS5430x4, TPS62175, TPS54202, XC6206, AP2171, CH224A, TPS3808, 74AHC1G09, diodes SS54/1N5819, 4 inductor values -> 1 inductor value. Discrete bucks cannot make 0.85 V DVS rails.
- **Removed ICs/parts:** 32.768k RTC crystal + its 2 caps (PMIC CLK_32K_OUT drives RTC_XTALI, HDG Table 10), ferrite BLM18KG, RTL8363NB switch (-> RTL8201F), SST25VF016B (SD boot), SP3485/SP3232/74HC14 (3.3 V UART header only), PSM712, 2N7002, KF350 terminal, 2 ferrite types.
- **Kept connectors (5):** USB-C, RJ45, microSD, JST-SH 4-pin (UART), JST-SH 7-pin (JTAG), all reused.
  **Now 3** on the industrial-io branch: the RJ45 magjack (C54408) and the JST-SH 7-pin JTAG header
  (C160406) were removed and replaced by unpopulated DNP test pads, which are copper rather than BOM
  lines. The 12-port field block (C2942265) and the DIN 41612 header (C464622, the ...755ELF the owner's
  production card carries; it replaced the ...745ELF C464658 at no change to the line count) were
  added. See
  `bom/budget.txt` for the itemised 25 -> 51 -> 49 history.

## LCSC verification
All reused LCSC numbers come from the reference BOM (not independently re-checked online; format C#### plausible). Flags:
- **LCSC unverified (new):** MIMX8MN1DVTJZAA, PCA9450BHNY, LPDDR4 chip (stock poor on LCSC, likely consigned), RTL8201F-VB-CG.
- Plausibility concerns: C19702 (10u 0603) voltage rating must be >=10V; C179634 24MHz package/CL vs 3225 footprint; C45783 listed twice in reference (22u/25V 0805) consistent; C52923 1u 0402 voltage must be >=10V; C83423 inductor value/current vs PCA9450 recommendation; C2286 LED red.
- Open: RJ45 termination network (RTL8201F datasheet) — now deferred with the jack itself, since the MDI
  pairs stop at pads and whatever terminates them brings its own magnetics; USB-C Rd 4k7 vs 5k1, PHY
  RBIAS value, PCA9450 inductor value.
