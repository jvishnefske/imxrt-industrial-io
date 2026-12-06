# i.MX 8M Nano board requirements (research draft)

Status legend: **[V]** verified from a fetched/searched source, **[E]** engineer estimate / recall, must be checked against IMX8MNCEC / IMX8MNHDG before layout.
Note: the HDG, datasheet and EVK schematics are login-gated or PDF-only; they could not be fetched here, so most numbers are [E]. First task of schematic work: confirm every [E] line against the PDFs.

## 1. SoC
- **MIMX8MN1DVTJZAA**: i.MX 8M Nano **Solo**, 1x Cortex-A53 up to 1.5 GHz + Cortex-M7, FCBGA486 14x14 mm 0.5 mm pitch, orderable/active [V: DigiKey, Future listings; NXP part page].
- Temp grade: "D...J" suffix = commercial (Tj 0..95 C), the "C...I" siblings are industrial (-40..105 C) [E]. "DV" feature letters (GPU/security/crypto fuses) [E] - confirm in IMX8MNCEC "Ordering information" table. Nano has GC7000UL 3D + GC320 2D GPU, no VPU [E].
- PCN 202210006F01: NXP will NOT move the 14x14 part to the replacement package; original package stays [V].
- Solo => low core current (VDD_ARM ~1 A class) which lets us use fewer/lower current bucks than Quad.

## 2. Power rails (all [E] unless noted; "approx. max A" is design budget for Solo)
| Rail | V | A (approx) | Source | Notes |
|---|---|---|---|---|
| VDD_SOC (incl. GPU, DRAM controller/PU) | 0.85 nom / 0.95 OD [V: NXP power note] | 2.6 (SOC+GPU+DRAM, HDG Tables 34/36) | PCA9450 BUCK1 | EVK maps BD71850 BUCK1 to VDD_SOC_DRAM_PU [V] |
| VDD_ARM | 0.85 default, SW 0.95/1.0 | 2.2 (HDG) | BUCK2 | Solo, can run 0.85 V at reduced speed |
| NVCC_DRAM + LPDDR4 VDD2/VDDQ | 1.1 | 1 | BUCK6 | LPDDR4: [V: TI Nano ref design lists NVCC_DRAM 1.1 V] |
| LPDDR4 VDD1 | 1.8 | 0.1 | 1.8 V rail | |
| VDD_1P8 / VDD_PHY_1P8 / VDD_ANA_1P8 / PLL | 1.8 | 0.5 | BUCK5; analog 1P8 from LDO3 (VDDA_1V8) | |
| NVCC_SNVS_1P8 | 1.8 | <10 mA | LDO1 (always-on) | |
| VDD_SNVS_0P8 | 0.8 | <10 mA | LDO2 (always-on) | |
| VDD_PHY_0P8 / VDD_ANA_0P8 (USB, MIPI) | 0.8 | 0.1 | BUCK1 with VDD_SOC (HDG, hdg-fixes) | |
| VDD_MIPI_1P2 (unused MIPI) | 1.2 | tie | leave unconnected (HDG Table 38), LDO4 unused | |
| VDD_USB_3P3 / NVCC_3V3 IO (UART, I2C, ENET, GPIO) | 3.3 | 1-1.5 | BUCK4 | also PHY, SD card, LED |
| NVCC_SD2 | 3.3 (1.8 for UHS) | 0.2 | LDO5 w/ SD_VSEL; simplest: fixed 3.3 | |
| Board input | 5 V | 2.5 | USB-C VBUS (default 5 V/1.5-3 A, no PD) | PMIC VSYS 2.7-5.5 V |

## 3. Power-up sequencing [E, from i.MX8M family HDG]
1. NVCC_SNVS_1P8 and VDD_SNVS_0P8 (always-on, PMIC LDO1/LDO2)
2. VDD_SOC, VDD_ARM (0.85/0.9), VDD_*_0P8
3. VDD_1P8 domain, NVCC_DRAM 1.1 V (LPDDR4 VDD1 1.8 before VDD2 1.1), VDD_USB_3P3
4. NVCC_3V3 IO / NVCC_SD2
5. POR_B released after all rails good (PMIC RESET_B / PGOOD).
PCA9450 OTP defaults implement this ordering with no discrete sequencers.

## 4. PMIC decision: **PCA9450B** (NXP companion PMIC for 8M Nano) [V: NXP says PCA9450B is the Nano companion; PCA9450C is for 8M Plus]
- 6 bucks (3A class BUCK1/2/4; 6 independent), 5 LDOs, I2C DVS, built-in sequencing, RESET_B/WDOG_B/PWRON.
- Compare discrete reference-BOM parts: TPS5430 min Vout 1.221 V, TPS62175 min ~0.9 V and only 0.5 A, TPS54202 0.596 V ref/2 A. None gives 0.85 V DVS + sequencing without 5+ ICs, 5+ inductor/FB networks, a sequencer (TPS3808) and OD-mode support. PCA9450 = 1 IC + 1 inductor value + shared caps; cuts net line items and layout risk.
- Fallback: ROHM BD71850MWV (used on NXP Nano DDR4 EVK; BUCK1 0.85/0.95 V SOC, BUCK8 NVCC_DRAM) [V: ROHM platform design guide].
- Inductors: assume one value (2.2 uH, reuse SWPA4020S C83423) for all bucks - **confirm PCA9450 datasheet recommended L (may be 0.47-1 uH for BUCK1-3)** [E].
- LCSC availability of PCA9450BHNY (HVQFN56) unverified; check stock, else BD71850MWV.
- Drop: TPS5430x4, TPS62175, TPS54202, TPS3808, SN74AHC1G09, XC6206, AP2171, CH224A (no PD needed at 5 V), SS54/1N5819.

## 5. LPDDR4
- Nano supports LPDDR4/DDR4/DDR3L, 32-bit bus. **One x32 LPDDR4 chip** (2 channel x16 die, 200-ball FBGA) e.g. Micron MT53D512M32D2DS-053 WT:D (16 Gb, used on NXP Nano LPDDR4 EVK [E]) or MT53E256M32D2DS-053 (8 Gb) or ISSI IS43LQ32256A. Up to 3200 MT/s (Nano typ. 3000/1600 MHz).
- Supplies: VDD1 1.8 V, VDD2 and VDDQ 1.1 V -> yes both rails needed. No external VREF (internal). ZQ 240 ohm 1% at SoC DRAM_ZN and 240 ohm at chip ZQ (build as 2x120R series = no new value).
- Layout: byte-lane/CA length matching, 50 ohm SE / 100 ohm diff - 6+ layer stackup required; see design.md.
- LCSC stock for LPDDR4 is poor/unverified (likely needs JLC consigned or alternate sourcing).

## 6. Boot, reset, clocks
- Boot: **microSD only** (USDHC2). Drops SST25VF016B. eMMC omitted (extra BGA). Recovery: Serial Downloader via USB OTG.
- BOOT_MODE[1:0] via 10k pull-up/down with solder-jumper pads (no extra part). BOOT_MODE=0001 serial download, 0010 internal boot using fuses/BOOT_CFG [E].
- Reset: PMIC RESET_B -> POR_B; PWRON pull-up 10k; WDOG_B to PMIC. Optional tactile reset omitted (use PWRON pad).
- Clocks: 24 MHz crystal (EXTAL/XTAL, 2x15p, pick CL ~9-10 pF part) ; 32.768 kHz RTC crystal (RTC_XTALI/O, 2x15p, CL ~9 pF; reuse C32346 3215) .
- Ethernet 25 MHz crystal (see 8).

## 7. Debug and USB
- UART2 console 3.3 V on 4-pin JST-SH (SM04B-SRSS-TB, reuse Qwiic part): GND,3V3,TX,RX. No SP3232/RS485.
- JTAG on 7-pin JST-SH (SM07B-SRSS-TB reuse): VREF,TMS,TCK,TDI,TDO,nRST,GND. JTAG pad voltage domain [E].
  - **SUPERSEDED (industrial-io).** The connector (J5, C160406) is **not fitted** and is off the BOM.
    The same seven signals plus a 3V3 service pad come out on eight unpopulated DNP pads, TP7-TP14
    (`DEBUG_PADS` in `design/imx8nano.py`), on F.Cu beside the SoC. VREF is **`VDD_1P8`**, which
    settles the "[E]" above: `NVCC_JTAG` is the 1.8 V bank (the BOOT_MODE balls share it and are
    1.8 V logic, HDG sec 5.6), so JTAG on this card is 1.8 V and a probe must reference the 1V8 pad,
    not the 3V3 one. TMS/TCK double as SWDIO/SWCLK. Flashing does not need any of this: USB serial
    download (BOOT_MODE 0001) is the path. docs/field-io.md *Open items* 17.
- USB1 OTG on USB-C (TYPE-C-31-M-12, reuse). CC1/CC2 Rd: 4k7 to GND (within 5.1k +/-20%; marginal [E] - preferred 5k1 would be a new line). USBLC6-2SC6 ESD on D+/D-. VBUS sense on USB1_VBUS (verify 5 V tolerance, else divider).

## 8. Ethernet decision
- Reference RTL8363NB-VB-CG is a 2-port switch (QFN76, many rails): over-specified. **Drop it.** Nano has one FEC (RGMII/RMII).
- Choose **Realtek RTL8201F-VB-CG** (QFN32, single 3.3 V, RMII 10/100) + reuse HR911130A magjack (10/100) + reuse 25 MHz crystal C9006 [E]. Alternative with zero crystal: SoC supplies 50 MHz RMII ref clock; saves a crystal line but needs verification.
  - **PARTLY SUPERSEDED (industrial-io): the PHY stays, the magjack goes.** The RTL8201F, the 25 MHz
    crystal, the 2.47 kOhm RSET bias, the RMII-mode / reset / MDIO straps and the whole RMII + MDIO
    bus to the SoC are built and unchanged. **HR911130A (J1, C54408) is removed** and off the BOM;
    the four MDI contacts and the two magjack centre taps end on unpopulated DNP pads TP1-TP6
    (`ETH_PADS`), 14 mm from the QFN. So this card has an Ethernet **PHY** and **no Ethernet port**:
    MDIO will answer and the MAC will probe, but no link is possible until something terminates the
    pairs, and **no magnetics, Bob-Smith network or common-mode choke is fitted**. The open decision
    is where Ethernet leaves the board - a magjack on a later revision, or two pairs on a wider
    backplane connector. docs/field-io.md *Open items* 16.
- LCSC number for RTL8201F: unverified.
- Gigabit option (RTL8211F + GbE magjack) rejected: more rails, bigger BOM.

## 9. Decoupling budget [E - verify against IMX8MNHDG tables; NXP EVK-class guidance]
| Rail | 100n 0402 | 1u 0402 | 10u 0603 | 22u 0805 |
|---|---|---|---|---|
| VDD_SOC | 12 | 4 | 2 | 1 |
| VDD_ARM | 8 | 3 | 2 | 1 |
| NVCC_DRAM | 10 | 4 | 1 | 1 |
| 1P8 domains (VDD_1P8, PHY, PLL, SNVS) | 8 | 3 | 1 | - |
| 0P8 domains | 4 | 2 | 1 | - |
| NVCC_3V3/SD/USB3P3 | 6 | 2 | 1 | - |
| LPDDR4 chip (VDD1/VDD2/VDDQ) | 8 | 3 | 1 | - |
| PMIC in/out (VSYS, 6 buck outs, LDOs) | 4 | 2 | 3 | 8 |
| Misc (PHY, USB, SD, xtals) | 6 | 2 | 2 | 1 |

## Sources
- NXP part: https://www.nxp.com/part/MIMX8MN1DVTJZAA
- DigiKey listing: https://www.digikey.com/en/products/detail/nxp-usa-inc/MIMX8MN1DVTJZAA/10669040
- Package PCN: https://www.nxp.com/pcn/202210006F01
- PCA9450 datasheet: https://www.nxp.com/docs/en/data-sheet/PCA9450.pdf ; fact sheet https://www.nxp.com/docs/en/fact-sheet/PCA9450FS.pdf ; PMIC page https://www.nxp.com/products/power-management/pmics-and-sbcs/pmics/power-management-ic-pmic-for-i-mx-8m-mini-nano-plus:PCA9450
- ROHM BD71850MWV design guide: https://fscdn.rohm.com/en/products/databook/applinote/ic/power/switching_regulator_system/bd71850mwv-platform_design_guide-e.pdf
- Nano EVK HW guide: https://manuals.plus/m/c671092009fb899d6f9d757c5c7d71a455f407dcebc6836a8904971e3d9648b7
- TI Nano reference design: https://ti.com/lit/tiduev8
- NXP AN (PMIC/power): https://www.nxp.com/docs/en/application-note/AN12840.pdf
- To fetch (login/PDF): IMX8MNCEC datasheet, IMX8MNHDG hardware developer guide (nxp.com).
