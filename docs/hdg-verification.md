# IMX8MNHDG verification of [E] items

Source: NXP **IMX8MNHDG Rev. 7, 15 Feb 2023** (i.MX 8M Nano Hardware Developer's Guide), read in full (71 pp).
Page numbers are the PDF footer "n / 71". "Table n" are HDG table numbers.
Items checked: every [E] tag in `docs/requirements.md` and the "[E]-sourced values: TODO-verify" list in `docs/schematic-todo.md`
(the todo file lives on branch `balls`/`pinouts`; its bullets are quoted here as T-1..T-n by order).
Design facts about the generator ("design:") are from `design/imx8nano.py` at commit 913c726.

Verdicts: **CONFIRMED** / **CORRECTED** (HDG value + page) / **NOT IN HDG** (needs IMX8MNCEC datasheet, PCA9450 datasheet, RM, or a third-party part datasheet).

The HDG is a checklist document. It has **no** power-up sequence, **no** PMIC inductor value, **no** crystal load caps, **no** RMII/ENET, UART, SD or boot-mode tables. Those stay open.

## 0. Corrections that matter most (design impact)
1. LPDDR4 ZQ0/ZQ1 resistors (240R 1%) go to **LPDDR4 VDD2**, not GND (Table 3 #2, p5). Design: both to GND. Wrong.
2. LPDDR4 ODT_CA balls tie **directly to VDD2** (Table 3 #4, p5; sec 3.4.2 #10, p22). Design: net `DDR_ODT_CA_A`, unconnected to VDD2.
3. DRAM_RESET_N needs a **10k 5% pull-down to GND** (Table 3 #3, p5). Design: missing.
4. **TSENSOR_RES_EXT must have 100k 1% to GND** (Table 11, p9). Design/todo: left NC. New BOM value.
5. 24 MHz crystal needs a **510k resistor across XTALI/XTALO** (Table 10 #1, p8). New BOM value. Crystal ESR <= 60 ohm, drive level >= 10.02 uW.
6. **32.768 kHz comes from the PMIC** into RTC_XTALI; RTC_XTALO goes to VDD_SNVS_0P8 (Table 10 #2, p8). Design: separate RTC crystal + 2x15p on RTC_XTALI/O. Wrong.
7. **VDD_ANA/USB/MIPI/PLL 0P8 rails are on BUCK1** with VDD_SOC (Tables 13, 35, pp9, 53). Design: fed from VDD_SNVS_0P8 (LDO2, <10 mA) via ferrite. Wrong, will brown out USB PHY/PLLs.
8. **USB1_VBUS needs 30k 1% series to 5 V VBUS** (Table 8 #2, p7). **USB1_TXRTUNE = 200 ohm 1%** (Table 8 #1). Design: VBUS direct, TXRTUNE ~207 ohm (+3.5%).
9. **Unused BUCK sense pins (FB3 / R_SNSP3_CFG) must be tied to VSYS**, else PMIC fault shutdown (Table 12 #3, p9). Design: FB3 unconnected.
10. **JTAG terminations (Table 17, p13; Table 6, p7)**: TCK 10k pull-down, TMS 50 ohm series, TDO no pull, JTAG_MOD to GND through a resistor. Design has only JTAG_MOD 10k. BOOT_MODE logic level is **1.8 V** (sec 5.6, p63) while design puts NVCC_JTAG (the BOOT_MODE bank) at 3V3 with straps to 1V8: VIH problem.
11. Current budgets are higher than [E]: VDD_ARM **2.2 A**, VDD_SOC+GPU+DRAM **2.6 A** (Tables 34, 36, pp52-54). VDD_ARM default/OD values differ (see 2.1).
12. Decoupling mix differs: HDG wants mostly **1 uF** (VDD_SOC group 11x1uF, DRAM 6x1uF, ARM 5x1uF), not 100n-dominated (Table 13, p9-10).
13. DDR differential pairs (CK, DQS) are **85 ohm**, not 100 (Table 33, p52). USB 90, Ethernet/MIPI 100.

## 1. SoC (requirements sec 1)
| Item | Verdict | HDG |
|---|---|---|
| 14x14 mm, 0.5 mm pitch BGA | CONFIRMED | sec 1.1 p2; sec 3.3.2 p17 (0.5 mm pitch). |
| FCBGA486 ball count; Solo = 1x A53 + M7, 1.5 GHz; D/J temp grade; "DV" feature letters; GPU GC7000UL+GC320, no VPU | NOT IN HDG | HDG covers the family generically. VDD_ARM 1.5 GHz operating point exists (Table 41 fn[3], p57). |
| Solo => lower core current, so smaller bucks | CORRECTED | HDG PDN design levels are family-wide: VDD_ARM 2200 mA, VDD_SOC 1000, VDD_GPU 800, VDD_DRAM 800 mA (Table 34, p52-53). Use them; no Solo-specific number. |
| BGA pad design | NEW | NSMD pads, 0.250 mm round pad, 0.330 mm mask opening, 0.420 mm hole in plane; stencil 0.250 mm (0.230 in corner 3x3 zones) (sec 3.2.1-3.2.2, pp14-16). Check footprint `imx8nano:BGA-486_14x14mm_P0.5mm`. |

## 2. Power rails (requirements sec 2, "all [E]")
### 2.1 Voltage and current
| Rail | [E] claim | Verdict | HDG value / page |
|---|---|---|---|
| VDD_SOC | 0.85 nom / 0.95 OD, BUCK1 | CONFIRMED | BUCK1 = 0.8/0.85/0.95 V (Table 35, p53). PCA9450B default 0.85 V; SW sets 0.85 nom, 0.95 OD in SPL (Table 41 fn[2], p57). |
| VDD_SOC current 1.5-2 A | | CORRECTED | VDD_SOC 1.0 A + VDD_GPU 0.8 + VDD_DRAM 0.8; consolidated design level **2.6 A**, path resistance < 6.5 mohm, IR drop < 2 % (Tables 34, 36, pp52-54). PDN target 12 mohm (<20 MHz), 58 mohm (20-100 MHz) (Table 37, p54). |
| VDD_GPU, VDD_DRAM on BUCK1 | CONFIRMED | Can share one buck; same voltage scope (sec 3.6.1, p53). |
| VDD_ARM 0.90 nom / 1.0 OD, BUCK2 | | CORRECTED | BUCK2 = 0.85/0.95 V (Table 35) and 0.85/0.95/1.0 V; **default 0.85 V**, SW sets 0.85 @1.2 GHz, 0.95 @1.4 GHz, 1.0 @1.5 GHz (Table 41, fn[3], p57). Needs I2C DVS in SPL. |
| VDD_ARM current 1.5 A | | CORRECTED | **2.2 A**, <2 %, < 7.7 mohm (Tables 34, 36). PDN target 33/154 mohm. |
| NVCC_DRAM 1.1 V, 1 A, BUCK6 | | CONFIRMED | 1.1 V LPDDR4 (1.2 DDR4, 1.35 DDR3L), default 1.1 V, 1000 mA, <22 mohm (Tables 34-36, 41). PDN 17/78 mohm. |
| LPDDR4 VDD1 1.8 V, 0.1 A | | NOT IN HDG | JEDEC/memory datasheet. HDG says only VDD2. |
| VDD_1P8 / PVCCx / NVCC_1V8, BUCK5, 0.5 A | | CONFIRMED (V), NOT IN HDG (A) | BUCK5 = 1.8 V -> NVCC_1V8, PVCCx_1V8 (Table 35). Current not given. |
| VDD_xxx_1P8 analog (ANA, PLL, XTAL, USB, MIPI) "BUCK5 + ferrite taps" | | CORRECTED | EVK feeds these from **LDO3 (VDDA_1V8, 1.8 V)** (Tables 35, 41, pp53, 57). Ferrite tap from BUCK5 is not an HDG recommendation. Not forbidden; deviation, see BOM impact. |
| NVCC_SNVS_1P8, LDO1, <10 mA | | CONFIRMED (V) | LDO1 1.8 V (Table 35). Current NOT IN HDG. |
| VDD_SNVS_0P8, LDO2, <10 mA | | CONFIRMED (V) | LDO2 0.8 V. |
| VDD_PHY_0P8 / VDD_ANA_0P8 / VDD_USB_0P8 / PLL_0P8 "LDO3/4 or from LDO2" | | CORRECTED | All on **BUCK1** with VDD_SOC (VDD_DRAM_PLL_0P8, VDD_MIPI_0P8, VDD_ARM_PLL_0P8, VDD_ANA_0P8, VDD_USB_0P8) (Tables 13, 35). Design: `VDD_0P8_A` fed from VDD_SNVS_0P8, wrong. |
| VDD_MIPI_1P2, 1.2 V, "LDO4 or leave" | | CONFIRMED/CORRECTED | LDO4 = 1.2 V VDD_PHY_1V2 (Table 35). If MIPI-CSI and DSI both unused: VDD_MIPI_1P8/1P2/0P8 **leave unconnected** (Table 38 p55), not tied. Design wires LDO4 to VDD_MIPI_1P2: can be dropped. |
| VDD_USB_3P3 / NVCC_3V3, BUCK4, 3.3 V, 1-1.5 A | | CONFIRMED (V) | BUCK4 3.3 V -> VDD_3V3, NVCC_3V3 (Table 35). Current NOT IN HDG. |
| NVCC_SD2 LDO5 3.3/1.8, 0.2 A | | CONFIRMED (V) | LDO5 3.3/1.8 V SW controlled (Tables 35, 41). Fixed 3.3 V acceptable: NOT IN HDG. |
| Board input 5 V, PMIC VSYS 2.7-5.5 V | | CONFIRMED (5 V) / NOT IN HDG (range) | EVK main supply 5.0 V (Table 41). VSYS range is in the PCA9450 datasheet. |
| BUCK3 unused, LDO3 unused | | CORRECTED | BUCK3 N/A; but any unused BUCK sense pin (R_SNSP3_CFG, R_SNSPx, BUCKxFB) **must be tied to VSYS** or the PMIC enters fault shutdown (Table 12 #3, p9). Design leaves FB3 NC. LDO3 on EVK = VDDA_1V8. |
| Ripple | (not stated) | NEW | Peak-peak < 5 % of nominal (Table 12 #2, p9). |
| Digital I/O banks | T "unused banks parked at 1V8", NVCC_I2C 1V8, JTAG/UART/ENET/GPIO1/CLK 3V3 | CONFIRMED (parking) / NOT IN HDG (per-bank level) | All digital I/O supplies (NVCC_CLK, ECSPI, ENET, GPIO1, I2C, JTAG, NAND, SAI2/3/5, SD1, SD2, UART, SNVS_1P8, PVCC0-2_1P8) **must be powered in normal operation even if unused**, and unused pads must enable pull in SW (Table 38, p55). I2C rule: SoC bank, pull-ups and slaves must share one voltage; one pull-up set only (Table 5 #3-4, p6). **Exception: BOOT_MODE level is 1.8 V (sec 5.6 p63), and those balls are in the NVCC_JTAG bank (data CSV). Put NVCC_JTAG on 1.8 V, or pull straps to 3V3. Re-check VIH in datasheet.** |
| VDD_DRAM retention | (not stated) | NEW | VDD_DRAM must stay on in DDR retention (Table 3 #9, errata e50381, p5). |
| Layout current/IR | | NEW | IR drop < 2 % (pref 1 %); min 6 layers (sec 3.3.1, p17). |

### 2.2 Power-up sequencing (requirements sec 3)
| Item | Verdict | HDG |
|---|---|---|
| 5-step order SNVS -> SOC/ARM -> 1V8/DRAM/USB -> 3V3/SD -> POR_B | NOT IN HDG | Sec says "comply with data sheet sequence" (Table 12 #1, p9; sec 4.5 p58). Deviation can cause excess current, no boot, or damage. Verify against IMX8MNCEC. |
| POR_B released after all rails good, driven by PMIC | CONFIRMED | POR_B asserted at power-up and held until last boot rail is at voltage; driven by PMIC (Table 7 #1, p7; sec 4.5; sec 3.4.8). |
| 24 MHz and 32.768 kHz active before POR_B release | NEW | sec 4.5 p58. |
| "PCA9450 OTP defaults implement ordering, no sequencer" | CONFIRMED (in kind) | EVK uses PMIC for it (Table 7 #1). Exact OTP order NOT IN HDG. |
| LPDDR4 VDD1 before VDD2 | NOT IN HDG | JEDEC. |

## 3. PMIC (requirements sec 4)
| Item | Verdict | HDG |
|---|---|---|
| PCA9450B is the Nano companion PMIC | CONFIRMED | Used on Nano LPDDR4 EVK and UltraLite DDR3L EVK (sec 3.6.1, p53). PCA9450C not mentioned: NOT IN HDG. |
| BUCK/LDO map: B1 SOC/DRAM/GPU+0P8, B2 ARM, B4 3V3, B5 1V8, B6 NVCC_DRAM, L1 SNVS 1V8, L2 SNVS 0V8, L5 SD2 | CONFIRMED | Table 35 p53-54. L3 = VDDA_1V8 (1.8 V), L4 = VDD_PHY_1V2 (1.2 V). BUCK3 and LoadSW unused. |
| 6 bucks 3 A class, 5 LDOs, I2C DVS | NOT IN HDG | datasheet (remote sense on BUCK1/2 is in HDG, p53). |
| Inductor 2.2 uH (SWPA4020S) | NOT IN HDG | HDG gives no inductor value. Open; read PCA9450 datasheet Table "recommended L". |
| Buck output caps 22u/25V | CONFIRMED (value class) | One 22 uF per BUCK1/2/4/5/6 (EVK part C1608X5R1A226M080AC, 0603) (Table 15, p11-12). 22u 25V 0805 acceptable. |
| LDO output caps | CORRECTED | LDO1, LDO2, LDO4, LDO5: 1 uF; **LDO3: 2.2 uF** (Table 15). Build 2.2 uF as 2x1 uF. |
| PMIC input caps | NOT IN HDG | datasheet. |
| RESET_B -> POR_B | CONFIRMED | Table 7 #1. |
| PWRON pull-up; reset button on PWRON | CONFIRMED | Button goes to PMIC PWRON_B, not to POR_B (Table 7 #1, p7). Sec 3.4.8 p52 calls the same function PMIC_RST_B; HDG is inconsistent, follow PCA9450 datasheet pin names. SoC ONOFF pin needs external pull-up if a button is used (Table 7 #2). |
| WDOG_B to PMIC (GPIO1_IO02, ball AG13) | CONFIRMED | Connect directly to PMIC with PCA9450B (Table 7 #3-4; sec 5.5 p60-63). PCA9450B disables WDOG_B reset by default, so no buffer needed. |
| PMIC_ON_REQ | NEW | SoC PMIC_ON_REQ stays asserted when POR_B is low (Table 7 #1). Design connects it: keep. |
| Compare to ROHM BD71850 fallback | CONFIRMED | Used on the Nano DDR4 EVK; WDOG_B needs a buffer circuit there for boundary scan (Table 7 #4, p62). |
| LCSC stock of PCA9450BHNY | NOT IN HDG | |
| Discrete-regulator rejection reasons | NOT IN HDG | Not a HDG claim. HDG does support the one-PMIC strategy (sec 3.6.1). |

## 4. LPDDR4 (requirements sec 5; todo "LPDDR4" bullets)
| Item | Verdict | HDG |
|---|---|---|
| One x32 LPDDR4, 2x x16 | CONFIRMED / CAVEAT | "Architecture of each chip inside the DRAM package must be x16", no byte mode (Table 3 #5, p5). Processor DRAM_DQ00-15, DQS0/1, DM0/1 only (Tables 24, 32): the **data path is 16-bit**. Todo question "Nano is 16-bit?": **yes for DQ**. Table 21 still lists channel-B CA/CK/CKE/CS balls; see below. |
| Up to 3200 MT/s | CONFIRMED | LPDDR4-3200 (sec 3.4.2, p21). "Nano typ. 3000/1600" NOT IN HDG. |
| VDD1 1.8 / VDD2+VDDQ 1.1 | CONFIRMED (VDD2) | NVCC_DRAM 1.1 V default for LPDDR4 (sec 3.6.1). |
| No external VREF | CONFIRMED | VREF (ball P1) can be left unconnected (Table 3 #7, p5). |
| DRAM_ZN 240R 1% to GND | CONFIRMED | Ball P2 to 240 ohm 1% to GND (Table 3 #1). |
| Chip ZQ 240R | **CORRECTED** | ZQ0 **and** ZQ1: 240 ohm 1% to **LPDDR4 VDD2** (Table 3 #2). Design: to GND. Each is still 2x120R series; only the net changes (no BOM change). |
| ODT_CA | **CORRECTED** (new) | ODT_CA balls (A and B) directly to VDD2; SoC does not drive ODT_CA (Table 3 #4; sec 3.4.2 #10). |
| DRAM reset | **CORRECTED** (new) | 10k 5% to GND on DRAM_RESET_N (Table 3 #3). |
| MTEST (N2 = DRAM_AC19) | NEW | Leave unconnected (Table 3 #6). Do not map to DRAM_AC19. |
| DRAM_ALERT_N | NOT IN HDG for LPDDR4 | DDR4-only function. Leave NC. |
| CK/CA mapping (todo: "needs DRAM_ACxx map") | **RESOLVED** | Table 21 p20-21, 14x14 ball #: |

LPDDR4 14x14 map (HDG Table 21). Ball names match `data/imx8mn_balls.csv` (F4, L2, L1, K4 etc. verified there).

| SoC ball name | Ball | LPDDR4 function | | SoC ball name | Ball | LPDDR4 function |
|---|---|---|---|---|---|---|
| DRAM_AC00 | F4 | CKE0_A | | DRAM_AC20 | AB4 | CKE0_B |
| DRAM_AC01 | F5 | CKE1_A | | DRAM_AC21 | AB5 | CKE1_B |
| DRAM_AC02 | K4 | CS0_A | | DRAM_AC22 | W4 | CS1_B |
| DRAM_AC03 | J4 | CS1_A | | DRAM_AC23 | V4 | CS0_B |
| DRAM_AC04 | L2 | CK_t_A | | DRAM_AC24 | U2 | CK_t_B |
| DRAM_AC05 | L1 | CK_c_A | | DRAM_AC25 | U1 | CK_c_B |
| DRAM_AC08 | J6 | CA0_A | | DRAM_AC28 | W6 | CA0_B |
| DRAM_AC09 | K6 | CA1_A | | DRAM_AC29 | V6 | CA1_B |
| DRAM_AC10 | E4 | CA2_A | | DRAM_AC30 | AC4 | CA2_B |
| DRAM_AC11 | D5 | CA3_A | | DRAM_AC31 | AD5 | CA3_B |
| DRAM_AC12 | N4 | CA4_A | | DRAM_AC32 | R4 | CA4_B |
| DRAM_AC13 | N5 | CA5_A | | DRAM_AC33 | R5 | CA5_B |
| DRAM_AC19 | N2 | MTEST (NC) | | all other DRAM_ACxx | | not used for LPDDR4 |

(11x11 UltraLite balls differ; not relevant.) Rules: CA/CKE/CS **bit swapping not allowed**; DQ bit swap within a byte lane and byte swap within a 16-bit channel allowed (sec 3.4.2 #8-9, p21-22). Channel B: HDG does not say how to terminate DRAM channel-B pins when only a 16-bit bus is used: **NOT IN HDG**; safest is to wire B CK/CKE/CS/CA to the B balls above and leave DQ_B/DQS_B/DM_B on the DRAM unconnected, confirm with the NXP LPDDR4 EVK schematic and the Micron datasheet. Design currently labels A nets only.

Layout/other LPDDR4 items from HDG (new, not in requirements):
- Delay budget (PCB + package ps), Table 22 p23: CK_t/c <= 200 ps, match pair to 1 ps; CA/CKE/CS within +-50 ps of CK_t (CA5/CA4 within 10 ps, CA3-0 within 10 ps, CKE/CS within 10 ps); DQS within +-75 ps of CK_t; DQ/DM within +-50 ps of DQS_t. Package delays in Table 32 p50-51.
- 85 ohm differential for CK/DQS (Table 33 p52). **Requirements sec 5 says 100 ohm: CORRECTED.** 50 ohm SE; USB 90; Ethernet 100.
- GND reference only for DRAM (Table 16 #1, p12); no more than 2 vias per net; GND stitching via within 50 mil; edge spacing >= 2x trace width (>= 5x for CK/DQS on other layers); DRAM within about 200 mil of SoC (sec 3.4.2, pp21-22).
- Enable DBI and Command Bus Training in SW (sec 3.4.2 #12-14).
- Minimum 6-layer stackup, EVK CPU board 6L 1.2 mm TU768 (sec 3.3, p17-19). Fanout with PTH: 3.2 mil track/space, 8 mil hole/16 mil pad (sec 3.3.2). SI sim or copy EVK layout and stack-up (Table 16 #6).
- DLL-off not supported: use LPDDR4 for low power (Table 3 #8).
- DDR decoupling (Table 13): NVCC_DRAM 6x1uF + 2x10uF. Memory-side decoupling NOT IN HDG.
- LCSC LPDDR4 stock: NOT IN HDG.

## 5. Clocks, boot, reset (requirements sec 6; todo)
| Item | Verdict | HDG |
|---|---|---|
| 24 MHz crystal, 2x15p, CL ~9-10 pF | **CORRECTED** (partial) | Crystal ESR <= 60 ohm, drive >= 10.02 uW, **plus 510k between XTALI (B27) and XTALO (C26)**; load caps per crystal vendor (no value in HDG) (Table 10 #1, p8). Short traces, GND plane under it (sec 3.4.7). Load-cap value: NOT IN HDG. Sec 5.5 note puts XTALO at B25 in the BSDL; data CSV has XTALO C26 and RTC_XTALO B25, matching Table 10. |
| 32.768 kHz RTC crystal on RTC_XTALI/O, C32346, 2x15p | **CORRECTED** | Use the 32.768 kHz output of the **PMIC** to drive RTC_XTALI; tie **RTC_XTALO to VDD_SNVS_0P8**; clock level must not exceed NVCC_SNVS and must not be driven while NVCC_SNVS is off (Table 10 #2, p8). Whether PCA9450B needs its own crystal: NOT IN HDG, read datasheet (BOM impact below). |
| 25 MHz Ethernet crystal C9006 | NOT IN HDG | PHY datasheet. |
| CLKO | NEW | GPIO1_IO14/15 CLKO1/2 are observe-only; do not drive devices (Table 10 #3). A 50 MHz RMII reference from CLKO is therefore **discouraged**; prefer the PHY/25 MHz crystal route. |
| Boot: microSD only; Serial Download via USB | NOT IN HDG | Boot chapter of RM. HDG: JTAG cannot attach while in ROM; only after successful boot (Table 42 #5, p59). |
| BOOT_MODE[1:0] straps with solder jumpers | **CORRECTED** | There are **four** pins BOOT_MODE[3:0]: G26, G27, C27, D26 (sec 5.5 p61). Design handles all four. Values 0001/0010: NOT IN HDG. Level is 1.8 V (sec 5.6 p63). For boundary scan all four must be high with pull-ups; POR_B pull-up; RTC_RESET_B pull-up (Table 18, p13). |
| RTC_RESET_B 10k pull-up | **CORRECTED** | With PCA9450B it is internally pulled up (Table 18). External 10k not needed. |
| POR_B / PWRON pull-ups to NVCC_SNVS_1P8 | CONFIRMED/CAVEAT | POR_B is PMIC-driven (Table 7). Pull-up OK; ONOFF pull-up needed if button used (Table 7 #2). |
| WDOG_B via GPIO1_IO02; SD_VSEL via GPIO1_IO04; PHY_RST_B via GPIO1_IO05 | CONFIRMED (WDOG_B) / NOT IN HDG (others) | AG13 = GPIO1_IO02 (sec 5.5). |
| I2C pull-ups 4k7 to 1V8, PMIC VIO 1V8 | CONFIRMED (rule) | Matching rule Table 5 #4, p6. Pull-up value NOT IN HDG. PCA9450 I2C level: datasheet. |

## 6. JTAG and UART (requirements sec 7)
| Item | Verdict | HDG |
|---|---|---|
| JTAG 7-pin header VREF,TMS,TCK,TDI,TDO,nRST,GND | NOT IN HDG (pinout) | Terminations CORRECTED: **TCK 10k pull-down; TMS 50 ohm series resistor near the part; TDI none; TDO none, no external pull (on-chip keeper); JTAG_MOD to GND via resistor** (Tables 6-7, 17; pp7, 13). Design: only JTAG_MOD 10k. `JTAG_TCK`/`TMS` pull-down and series R missing. nRST on POR_B: PMIC-driven output, do not drive hard (NOT IN HDG, use open-drain/series R). |
| JTAG pad domain NVCC_JTAG | CONFIRMED (name) | Pull-ups on TMS/TDI to NVCC_JTAG (Table 17); header VREF must follow NVCC_JTAG (1.8 V recommended, see 2.1). |
| UART2 console 3.3 V, 4-pin JST-SH | NOT IN HDG | Only NVCC_UART decoupling (Table 13). |

## 7. USB (requirements sec 7)
| Item | Verdict | HDG |
|---|---|---|
| USB1 OTG on USB-C | CONFIRMED (feasible) | One full USB 2.0 interface; Type-C needs external hardware for CC1/CC2 and orientation (sec 3.7, p55). Resistor-only Rd UFP/sink: NOT IN HDG (EVK uses a CC controller). USB 2.0 needs no orientation mux, but check against USB-C spec. |
| CC Rd 4k7 vs 5k1 | NOT IN HDG | USB-C spec. |
| USB1_VBUS direct / divider | **CORRECTED** | Must go through **30k 1% series** to 5 V VBUS; never direct (Table 8 #2, p7-8). Build as 3x10k 1%. |
| USB1_TXRTUNE ~207R | **CORRECTED** | **200 ohm 1% to GND** (Table 8 #1, p7). 2x120R series || 1k5 = 206.9 ohm (+3.4 %): out of tolerance. 2x120R || 1k5 || 4k7 = 198.2 ohm (-0.9 %) without a new value; with 1% parts that is borderline, a true 200R 1% is cleaner. |
| USBLC6-2SC6 on D+/D- | CONFIRMED (type) | Low-capacitance ESD at connector required (Table 8 #4). |
| 90 ohm diff routing | CONFIRMED | Table 8 #3; Table 33. |
| Unused USB | NEW | If unused, VDD_USB rails and USB1 pins can be left unconnected (Tables 38-39, p55). |

## 8. Ethernet / RMII / FEC (requirements sec 8)
| Item | Verdict | HDG |
|---|---|---|
| One FEC, RGMII/RMII | NOT IN HDG | Only mentions ENET 10/100/1000 in glossary (Table 2). |
| RTL8201F, magjack, 25 MHz crystal, RBIAS 6k2, strap pins, CT 100n | NOT IN HDG | PHY datasheet. |
| RMII 50 MHz ref pad ENET_TD2 | NOT IN HDG | IMX8MNCEC/RM. See CLKO caution in sec 5. |
| NVCC_ENET decoupling | CONFIRMED | 1x0.22 uF (Table 13). |
| Differential pairs | NEW | 100 ohm differential for Ethernet (Table 33). |
| PHY_RST via GPIO1_IO05, repower during reset | NOT IN HDG | Table 7 #3 says some peripherals (SD3.0, QSPI) need repower on reset. |

## 9. Decoupling (requirements sec 9; todo)
HDG gives per-rail counts for the 14x14 Nano (Table 13, pp9-10). Cap classes used by NXP: 2.2 nF, 0.22 uF, 1 uF, 4.7 uF, 10 uF (EVK: 02016D105MAT2A 0201 1 uF, ZRB15XR60J106ME12D 0402 10 uF 6.3 V, CL05A475KP5NRNC 4.7 uF, LMK063BJ224MP-F 0.22 uF). Place on the **bottom side** within 50 mil of power vias (sec 3.2.3, p16); 0201/0402 small, 0603+ bulk.

| Rail group | HDG count (Table 13) | [E] table (100n/1u/10u/22u) | Verdict |
|---|---|---|---|
| VDD_SOC + DRAM + GPU + DRAM_PLL_0P8 + MIPI_0P8 + ARM_PLL_0P8 + ANA_0P8 + USB_0P8 | 2x0.22, **11x1**, 1x4.7, 3x10 | 12 / 4 / 2 / 1 | CORRECTED. Need ~11x1 uF, not 12x100n. |
| NVCC_DRAM | **6x1, 2x10** | 10 / 4 / 1 / 1 | CORRECTED. |
| VDD_ARM | **5x1, 1x10** | 8 / 3 / 2 / 1 | CORRECTED. |
| VDD_SNVS_0P8 | 1x0.22 | within "0P8 domains" 4/2/1 | CONFIRMED (roughly). |
| NVCC_SNVS_1P8 | 1x1 | in 1P8 row | CONFIRMED. |
| VDD_24M_XTAL_1P8 | 1x0.22 | | |
| VDD_DRAM_PLL_1P8 | 1x1 | | |
| PVCC_1P8 | 2x0.22 | | |
| VDD_ARM_PLL_1P8, ANA0/1_1P8, USB_1P8, MIPI_1P8 | 4x0.22, 1x10 | 1P8 total 8 / 3 / 1 | HDG 1P8 total (SNVS+XTAL+DRAM_PLL+PVCC+analog): 7x0.22, 2x1, 1x10. Roughly CONFIRMED. |
| NVCC_SAI3/SAI5/ECSPI + VDD_USB_3P3 | 4x0.22, 1x4.7 | | |
| NVCC_JTAG/NAND/SAI2/GPIO1/I2C/UART/SD1/CLK | 3x0.22, 1x10 | | |
| NVCC_SD2 | 1x0.22 | | |
| NVCC_ENET | 1x0.22 | | |
| Subtotal IO supplies | 9x0.22, 1x4.7, 1x10 | 6 / 2 / 1 | CORRECTED (more small caps). |
| VDD_MIPI_1P2 | 1x0.22 | 1 / 0 / 1 | Not needed if MIPI unused (leave unconnected, Table 38). |
| MIPI_VREG_CAP (D15) | 2.2 nF | not listed | Only needed when DSI is used; unused => leave unconnected (Table 39). No 2.2 nF needed. |
| LPDDR4 chip decoupling | | 8 / 3 / 1 | NOT IN HDG (memory datasheet / EVK). |
| PMIC outputs | 1x22 per buck (5), 1x1 per LDO (1,2,4,5), 1x2.2 LDO3 | "8x22u" | CONFIRMED class; BUCK input caps NOT IN HDG. |
| 1u/10u voltage rating >= 10 V | | | NOT IN HDG (EVK uses 6.3-10 V parts). Keep >= 10 V for 3V3 rails (derating). |

Value mapping to keep the BOM small: treat **0.22 uF as 100n** (same 0402 line, a deviation; HDG does not allow stating equivalence) and **4.7 uF as 10u 0603**. Strict adherence would add a 220n line (+1) and a 4u7 line (+1). Counts will rise for 1 uF (about 24 on SoC rails plus 6 PLL/SNVS) and fall for 100n.

## 10. Unused-pin termination and NC balls (todo "NC" items)
| Item | Verdict | HDG |
|---|---|---|
| Unused signal balls NC (todo: "Unmapped signal balls are no-connect") | NOT IN HDG | HDG says only MIPI/USB handling and pull enables (below). Remaining unused GPIO: leave NC and enable pull in pad control (Table 38 note). |
| MIPI-CSI unused | **CORRECTED** | MIPI_CSI_CLK_P/N and MIPI_CSI_Dx_P/N: **tie to ground** (Table 39, p55). Design/todo: NC. |
| MIPI-DSI unused | CONFIRMED | DSI clock/data and MIPI_VREG_CAP: leave unconnected. |
| MIPI supplies unused | **CORRECTED** | VDD_MIPI_1P8/1P2/0P8: leave unconnected (Table 38 [1]; they supply both CSI and DSI). Design ties them to rails (0P8_A, 1P8_A, LDO4). |
| USB unused | n/a | USB1 pins and USB rails leave unconnected if unused (Table 39 / 38 [2]). We use USB. |
| GPU unused | CONFIRMED | VDD_GPU may be left unconnected (Table 38); design ties it to VDD_SOC, valid. |
| DRAM_VREF, TSENSOR | **CORRECTED** | DRAM_VREF NC OK (Table 3 #7). **TSENSOR_RES_EXT needs 100k 1% to GND** (Table 11, p9); NC is wrong. |
| USB1_ID NC | NOT IN HDG | HDG only lists USB1_ID among pins to leave NC when USB is entirely unused. Device-only use: check datasheet. |
| 66 NC / unverified balls | NOT IN HDG | HDG has no ball table. Ball names for the BSDL "linkage" classes do not tell us NC vs power. Keep `data/imx8mn_balls_nc_unverified.csv` open until checked against IMX8MNCEC Table 75/76. |
| BSDL | NEW | BSDL is tested at 1.8 V only; 8M Nano is not fully IEEE 1149.1 compliant, needs a special entry sequence (sec 5.5, p60-63). |

## 11. Other [E] items checked
| Item | Verdict | HDG |
|---|---|---|
| 6+ layer stackup required (req sec 5) | CONFIRMED | Minimum 6 layers (sec 3.3.1, p17). |
| 50 ohm SE / 100 ohm diff (req sec 5) | CORRECTED | 50 SE; **85 ohm** DDR CK/DQS; 90 ohm USB; 100 ohm Ethernet/MIPI (Table 33, p52). |
| SD: 10k pull-ups on CMD/DAT, VDD from LDO5 | NOT IN HDG | LDO5 3.3/1.8 SW-controlled (Table 35). |
| LED, power LED current | NOT IN HDG | |
| PWR_FLAG usage | n/a | ERC only. |
| RJ45 CT 100n, Bob-Smith | NOT IN HDG | PHY datasheet. |

## BOM impact
Current: 26 unique lines (bom/budget.txt). Changes triggered by HDG:

| Change | Lines | Notes |
|---|---|---|
| **+510k 0402** across 24 MHz crystal (Table 10 #1) | **+1** | Mandatory per HDG. Cannot be built from existing values. |
| **+100k 1% 0402** TSENSOR_RES_EXT (Table 11) | **+1** | Mandatory per HDG. 10 series 10k is not sensible. |
| TXRTUNE true 200R 1% | +1 (optional) | Alternative: 2x120R || 1k5 || 4k7 = 198.2 ohm, no new line, +1 qty 4k7. Choose by tolerance policy. |
| USB1_VBUS 30k 1% | 0 | 3x10k series. Needs the 10k part to be 1% (confirm C25744 tolerance) or use the 5% as a deviation. |
| JTAG_TMS 50R series | 0 or +1 | 120R || 120R = 60 ohm (+20 %, probably acceptable for a damping resistor, verify with datasheet); exact 49R9 would be +1. |
| JTAG_TCK 10k pull-down | 0 | qty +1 10k. |
| DRAM_RESET_N 10k pull-down | 0 | qty +1 10k. |
| ZQ0/ZQ1/ODT_CA to VDD2 | 0 | Re-net only. ODT_CA direct wire. |
| FB3 to VSYS | 0 | Net only. |
| RTC_RESET_B 10k pull-up removed | 0 | qty -1 10k. |
| 32.768 kHz crystal (C32346) and 2x15p | 0 or **-1** | If PCA9450B needs an external 32k crystal (to be confirmed in datasheet), crystal and 15p caps move to PMIC pins: **no change**. If the PMIC has an internal oscillator: **-1 line** (crystal), 15p qty -2 (6 -> 4). |
| Analog 1P8 from LDO3 instead of BUCK5+ferrite; 0P8 analog from BUCK1 without ferrite | **-1** (ferrite BLM18KG101TN1D, qty -3) | HDG/EVK practice; LDO3 2.2 uF built as 2x1 uF, so no new cap line. Optional: keeping the ferrites is BOM-neutral but deviates. |
| 220n or 4u7 strict decoupling | +2 (not recommended) | Use 100n for 0.22 uF, 10u for 4.7 uF (deviation). |
| MIPI 2.2 nF | 0 | Not needed, MIPI unused. |
| LDO4 cap (1u) and VDD_MIPI_1P2 decoupling | 0 | qty -2 (1 x 100n, 1 x 10u) when MIPI rails left unconnected. |
| Re-balanced decoupling counts | 0 | 100n qty down, 1u qty up (about +12 to +15), 10u qty +3 to +4 (SoC 3, DRAM 2, ARM 1, analog 1, IO 1+1) vs [E]. |

Net result: **26 -> 28 unique lines minimum** (+510k, +100k). With the optional ferrite removal: **27**. With optional 200R and 49R9: up to **30**. Budget 26 is no longer attainable if HDG compliance (510k, 100k) is required, unless a budget exception is made for those two mandatory resistors.

## Open items still needing other documents
IMX8MNCEC datasheet: power-up sequence, 3.3 V/1.8 V capability per bank (NVCC_JTAG incl. BOOT_MODE VIH), NC balls, USB1_ID, RMII ref clock pad, RTC clock VIL/VIH.
PCA9450 datasheet: inductor value, input caps, 32 kHz clock source, OTP defaults, I2C level, pin names (PWRON vs RESET_B).
Part datasheets: LPDDR4 channel-B handling and decoupling, RTL8201F RBIAS/straps, 24 MHz crystal CL/ESR/drive (C179634), USB-C Rd.
