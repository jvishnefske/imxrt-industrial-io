# JLCPCB economy BOM

What it takes to build this card on JLCPCB's **Economic PCBA** tier, what was changed to get
there, and what still stands in the way. Every part class below was read from JLCPCB's own parts
library (`tools/jlc_class.py`, the endpoint the jlcpcb.com/parts page calls), first on 2026-12-11
and again on 2026-12-12; the class is a column of `bom/unique_parts.csv`, and
`tests/test_economy.py` holds this document, that column and the design to each other.

Two passes got here. The first (commit 46232b0) put every resistor and capacitor on a basic part
and took the extended SMT lines from 14 to 10. The second took them from 10 to **6** and moved the
processor to the top side, so that **every assembled part is on F.Cu**. Three owner requests since
then changed the count: the Qwiic connector (+1 extended SMT line, **7**), the one inductor
(C168076, no change in count) and the 4-20 mA outputs back on a preferred op-amp and a basic shunt
regulator (+2 lines, neither of them charged a fee).

## The rules being designed to

From JLCPCB's [PCBA capabilities](https://jlcpcb.com/capabilities/pcb-assembly-capabilities) page,
its [assembly FAQ](https://jlcpcb.com/help/article/pcb-assembly-faqs) and its
[cost guide](https://jlcpcb.com/blog/reduce-pcb-assembly-cost-prototype) (fees as published there,
October 2026):

| | Economic PCBA | Standard PCBA |
|---|---|---|
| placement | **one side only** (SMT + through-hole) | one or two sides |
| layers / thickness | 2, 4, 6 / 0.8–1.6 mm, standard stack-up only | 1–32 / any |
| size, quantity | 10 × 10 to 470 × 500 mm, 2–50 pcs | 70 × 70 to 460 × 500 mm, 2–80 000 |
| smallest part, pitch | 0402; IC pitch ≥ 0.4 mm; BGA pitch ≥ 0.5 mm | 01005; 0.35 mm; 0.3 mm |
| not allowed | gold fingers, castellations, edge plating, V-cut panels | — |
| setup + stencil | $8.18 + $1.53 | $25.56 + $8.21 one side, **$51.12 + $16.42 two sides** |
| feeder loading | **$3.07 per unique extended part; basic and preferred-extended parts free** | $1.53 per unique part, any class |
| through-hole | $3.58 per order + $0.0164 per joint, no feeder fee | same |

So on Economic the money is in the number of *extended* lines, and on Standard it is in the
number of lines of any kind.

## Result

| | before (f956d88) | first pass (46232b0) | now |
|---|---|---|---|
| unique BOM lines | 47 | 47 | **46** |
| basic | 29 | 31 | 32 |
| preferred extended (free on Economic) | 2 | 4 | 5 |
| extended, SMT (fee each) | 14 | 10 | **7** (6 between the passes, before the Qwiic connector) |
| extended, through-hole (hand-fitted, not on the JLC BOM) | 2 | 2 | 2 |
| Economic feeder fees, SMT lines × $3.07 | $42.98 | $30.70 | **$21.49** |
| ... if the two THT connectors were put on the JLC order and charged | $49.12 | $36.84 | $27.63 |
| Standard feeder fees, SMT lines × $1.53 | $68.85 (45) | $68.85 (45) | $67.32 (44) |
| assembly sides | 2 (U1 on B.Cu) | 2 (U1 on B.Cu) | **1** |
| placed footprints / F.Cu occupancy | 453 / 79.2 % | 477 / 80.6 % | 513 / **84.3 %** |

(The "now" column is the generated board: 513 footprints, 372 nets, 8 433 of 10 000 mm² of F.Cu,
`tools/area_budget.py`. It carries 56 channels where the earlier columns carried 52 or 46; the
extra footprints are the 4-20 mA outputs and the Qwiic connector.)

**The target was half of ten, i.e. five, and it is not reached: seven is the floor under the
owner's keep list.** Four lines have no substitute at all (processor, Ethernet PHY, 24 MHz
crystal, a power inductor); the owner decided to keep USB-C and microSD as they are, and asked
for the Qwiic connector, which is extended too. Seven lines is what that leaves (six before the
Qwiic connector). Getting to five means giving up two of those last three — see "Options not
taken".

**Every resistor and every capacitor on the card is a basic part.** The owner's passive keep rule
(basic, or required to boot) and its per-line evidence are in `docs/passive-keep-rule.md`. Of the other passives
and discretes, three are not, each because the basic library has nothing that does the job:
the one power inductor and the 24 MHz crystal (extended), and the 33 V TVS (preferred, so free).

What the first pass did, before and after, in one place (U1 was still on B.Cu, so the occupancy
is the double-sided figure; the "now" column above is the current board):

| | before (f956d88) | after (46232b0) |
|---|---|---|
| unique BOM lines | 47 | 47 |
| basic | 29 | **31** |
| preferred extended (free on Economic) | 2 | **4** |
| extended, SMT (fee each) | 14 | **10** |
| extended, through-hole (hand-fitted, not on the JLC BOM) | 2 | 2 |
| Economic feeder fees, SMT lines × $3.07 | $42.98 | **$30.70** |
| ... if the two THT connectors were put on the JLC order and charged | $49.12 | $36.84 |
| Standard feeder fees, 45 SMT lines × $1.53 | $68.85 | $68.85 |
| parts changed, per board at 1-off prices | $2.88 | $1.60 |
| placed footprints / F.Cu occupancy | 453 / 79.2 % | 477 / 80.6 % |

The "before" classes are the live ones, not the old BOM's flags: that file's Y/N column was the
*reused-from-the-imx6-board* flag, and its "(JLC basic)" remarks were wrong in both directions —
W25Q128JVSIQ, the 32.768 kHz crystal, SS210, the four 0805 LEDs, 74HC14D and the 4k7 1206 are
basic; USBLC6-2SC6 (TECH PUBLIC), the 24 MHz crystal, USB-C, microSD, the JST header and the
15 µH inductor are extended.

## Does the board qualify for Economic PCBA?

**On placement side, yes: it is single-sided.** U1 (MAPBGA-196) moved from B.Cu to F.Cu, so all
513 footprints are on the top side (docs/stackup.md "Single-sided load"), and Economic places one
side. What is still unverified is listed below the table.

| check | this board | |
|---|---|---|
| one placement side | all 513 footprints on F.Cu, nothing on B.Cu | ok |
| layers, thickness | 6, 1.6 mm | ok |
| stack-up | JLC06161H-3313, a JLC catalogue stack-up | ok (assumed "standard"; confirm on the order page) |
| outline | 100 × 100 mm; J6 and J7 housings overhang two edges | ok for size; the overhang is not something the page speaks to |
| smallest package / pitch | 0402; 0.5 mm (QFN-32, USB-C) | ok |
| BGA pitch | 0.65 mm | ok (≥ 0.5) |
| vias | plain through 0.40 / 0.20 mm, no via-in-pad, no filled/capped vias | ok, **with a surcharge**: JLC lists "0.2mm or 0.25mm hole size with via diameter less than 0.45mm" as "will cost more"; the owner accepts it (docs/stackup.md "Vias"). Amount not read |
| through-hole | J6 DIN 41612 and J7 12-port block, both inserted from the top side | ok |
| gold fingers, castellations, edge plating | none | ok |
| quantity | — | 2–50 |
| surface finish / colour for Economic | not read: the page's "PCB Specs for Economic PCBA" table did not load | open |

Fees on that path, from the table above: setup $8.18 + stencil $1.53, $3.07 for each of the 7
unique extended SMT lines = $21.49, preferred and basic lines free; through-hole $3.58 per order
+ $0.0164 per joint only if J6 and J7 go on the JLC order (today they are hand-fitted after delivery,
`fab/imx8nano-bom-manual.csv`). The Standard two-sided path ($51.12 + $16.42
setup and stencil, $1.53 per line) is no longer needed.

How it got here -- the three ways forward this section used to list, cheapest first:

1. *Economic, top side only; fit U1 separately* (a second reflow of one bottom-side part) --
   no longer needed.
2. *Standard PCBA, both sides at JLC* ($51.12 + $16.42, $1.53 × 45 SMT lines = $68.85) -- no longer
   needed.
3. ***Move U1 to the top side*** -- **done** (commit 4608e31). Its decoupling moved from directly
   opposite the power balls into a band round the package, the BGA got a generated dog-bone fan-out
   on through vias, and the board still fits: 84.3 % of the outline with every channel and the Qwiic
   connector on it (docs/stackup.md "Decoupling around the BGA", "BGA fan-out").

Routing status: **unrouted** (see "Routing status" below). An earlier single-sided board was routed with
`tools/route.sh` (docs/stackup.md "The single-sided routes": 90 open connections, 0 DRC errors, every via a
plain through 0.40 / 0.20 mm via outside every pad, nothing on the bottom), but the schematic has changed under
it since and it was deleted. The generated board has 0 DRC errors (476 warnings: silk, dangling vias) and ERC
is clean; it is not orderable until `just kopt` has routed it.

Still not verified:
* the Economic "PCB Specs" table: surface finish and colour, and whether ENIG and the
  JLC06161H-3313 6-layer stack-up are offered on Economic at all;
* that every extended part is offered on the Economic tier (JLC marks some parts Standard-only);
* stock -- on 2026-12-11 **C464622 (DIN header) and C2942265 (12-port block) each showed 64 in
  stock**, C2990557 (the MCU) 553;
* whether J6's and J7's edge overhang is acceptable under Economic's rules;
* the via surcharge: the order page's option name for a 0.20 mm hole / 0.40 mm via and its fee were
  not read (no account session), so the PCB price above it is not known. Source of the surcharge:
  jlcpcb.com/capabilities/pcb-capabilities, "0.1mm or 0.15mm hole size with any size via diameter, and
  0.2mm or 0.25mm hole size with via diameter less than 0.45mm, will cost more" (read 2026-12-13).

## Every BOM line

Class as read from JLCPCB on 2026-12-11.

| line | LCSC | class | action | note |
|---|---|---|---|---|
| MIMXRT1062CVL5B | C2990557 | extended | kept | the processor; no equivalent |
| KSZ8081RNBCA-TR | C89763 | extended | kept | no Ethernet PHY is basic or preferred; the firmware drives this one |
| W25Q128JVSIQ | C97521 | basic | kept | basic (the old BOM flag said otherwise) |
| SRV05-4 | C7420376 | preferred | replaced | was USBLC6-2SC6 C2827654 (extended). Same SOT-23-6, same GND/VBUS pins; the four I/O are separate clamps, so each data line lands on two pads and the connector-side and SoC-side nets became one (see below) |
| 24MHz | C70590 | extended | replaced | was C179634 (extended), an Abracon ABM7 in a 6.0 x 3.5 mm 2-pad package that never fitted the 3225-4P footprint. YXC X322524MOB4SI: 3225-4P, pads 1/3 crystal, 2/4 GND, CL 12 pF, ESR 50 Ω max. Still extended: no 24 MHz crystal is basic or preferred |
| 32.768kHz | C32346 | basic | kept | basic |
| USB-C TYPE-C-31-M-12 | C165948 | extended | kept | owner's decision. JLC has no basic or preferred connector of any kind |
| microSD 104031-0811 | C585350 | extended | kept | owner's decision. No basic or preferred connector |
| SM04B-SRSS-TB | C160404 | extended | added | the Qwiic / STEMMA QT connector J4 (I2C, LPI2C1), at the owner's request. It had been removed as the console header; there is no basic or preferred 4-pin 1.0 mm connector at JLC |
| LM2904DR2G | C18229 | preferred | added | the 4-20 mA loop driver, 3 packages for six outputs; the LM358 die in the -40…+105 °C grade. Replaces the TLV9302 (C882648, extended). Runs on an 8.6 V rail, not the field rail (see "4-20 mA outputs") |
| CJ431 | C3113 | basic | added | shunt regulator for that 8.6 V rail. SOT-23 pin 1 REF, 2 cathode, 3 anode |
| 10uH FNR6045S100MT | C168076 | extended | replaced | was two lines (10uH SWPA4030S C38117, 15uH SWPA6045S C83374; neither is listed by JLC now) and then PNLS6045-100M C2849537. One part on both converters, at the owner's part number (see "One inductor"). Exception: the basic/preferred inductors are multilayer chips rated 3–50 mA |
| LED KT-0603R | C2286 | basic | kept | basic |
| 15p | C1548 | basic | kept | basic |
| 100n | C1525 | basic | kept | basic |
| 220n | C16772 | basic | kept | also C7 of the buck compensation (4 × 220n = 880n) |
| 1u | C52923 | basic | kept | basic |
| 4u7 | C23733 | basic | kept | basic |
| 22u/25V | C45783 | basic | kept | basic |
| 0R | C17168 | basic | kept | basic |
| 120R | C25079 | basic | kept | R2/R3 of the buck network use it too |
| 1k5 | C25867 | basic | kept | R1/R2 of the buck divider and the RS-422 fail-safe bias use it too |
| 4k7 | C25900 | basic | kept | basic |
| 10k | C25744 | basic | kept | R1 of the buck divider uses two |
| 100k | C25741 | basic | kept | basic |
| 2M | C22976 | basic | kept | basic |
| TPS5430DDAR | C9864 | basic | kept | basic |
| SP3485EN-L/TR | C8963 | basic | replaced | was SP3077EEN C916162 (extended), 2 placed. Now 4 placed: one SP3485 per direction per port, plus 4 × 1k5 fail-safe bias per receive pair (see below) |
| 86094327313755ELF DIN41612 C/2 | C464622 | extended | kept | THT, hand-soldered: no feeder fee. JLC stock 64 |
| 45048-99M111 RJ45 2x6 | C2942265 | extended | kept | THT, hand-soldered: no feeder fee. JLC stock 64 |
| HL2310A | C7420347 | preferred | kept | preferred = free. Basic N-FETs: 2N7002 (115 mA), AO3400A (30 V Vds, under the 53.3 V clamp) |
| SS210 | C14996 | basic | kept | basic; 100 V on every 24 V node |
| SMBJ33CA | C19077587 | preferred | replaced | was Littelfuse SMBJ33CA C83325 (extended). Same part number from hongjiacheng, same SMB, same table row: VRWM 33 V, VBR 36.7–40.6 V, VC 53.3 V at 11.26 A, 600 W. No basic TVS above 6.5 V standoff exists |
| PSM712-LF-T7 | C32677 | basic | kept | basic |
| 1N5819WS | C191023 | basic | kept | basic |
| LED NCD0805R1 red | C84256 | basic | kept | basic |
| LED KT-0805Y yellow | C2296 | basic | kept | basic |
| LED KT-0805G green | C2297 | basic | kept | basic |
| LED KT-0805W white | C34499 | basic | kept | basic |
| 100n/50V | C307331 | basic | kept | basic |
| 10u/50V | C13585 | basic | kept | also the TPS5430 output filter, 8 × on VDD_3V3, in place of the 220 µF polymer can |
| 10n | C15195 | basic | kept, +1 placed | also C6 of the buck compensation |
| 1n | C1523 | basic | added | C4 of the buck compensation network; the one value the network needs that the BOM did not have |
| 74HC14D 653 | C5605 | basic | kept | basic |
| SN65HVD230DR | C12084 | preferred | kept | preferred = free. No CAN transceiver is basic |
| 4k7 1206 | C17936 | basic | kept | basic; 250 mW for the 136 mW it burns at 28.8 V |

Removed in the first pass: **220u/10V polymer, C2939793, extended** — the TPS5430 output
capacitor, replaced by 10u/50V (an existing basic line) and a compensation network of existing
values plus `1n`.

Removed in the second pass: **SM04B-SRSS-TB C160404** (the console header; the same part came back
later as the Qwiic connector J4, the row above), **MCP4728T-E/UN C478093**, **TLV9302IDR C882648**
(neither came back with the 4-20 mA outputs), and the two Sunlord inductors **C38117** and **C83374**,
which became the one C2849537 and then the one C168076. The PNLS6045-100M C2849537 is off the BOM
too. `tests/test_economy.py::REMOVED` keeps C478093, C882648, C38117, C83374 and C2849537 off it.

## Remaining non-basic lines

Preferred (no fee on Economic): HL2310A C7420347, SN65HVD230DR C12084, SMBJ33CA C19077587,
SRV05-4 C7420376, LM2904DR2G C18229.

Extended, SMT, $3.07 each on Economic — 7 lines, $21.49:

| LCSC | part | why it stays |
|---|---|---|
| C2990557 | MIMXRT1062CVL5B | the processor |
| C89763 | KSZ8081RNBCA | no Ethernet PHY is basic or preferred; the firmware's PHY driver is for this one |
| C70590 | 24 MHz crystal | basic crystals are 8, 12, 16, 25 MHz and 32.768 kHz; the RT1062 ROM and SDK need 24 MHz |
| C165948 | USB-C receptacle | kept by the owner's decision; JLC has no basic or preferred connector of any kind |
| C585350 | microSD socket | kept by the owner's decision; same |
| C160404 | SM04B-SRSS-TB | the Qwiic / STEMMA QT connector J4, asked for by the owner. Every 4-pin 1.0 mm SH-style connector at JLC is extended (a live sweep of about 1 100 hits found no basic or preferred one; the clones also have a different land) |
| C168076 | 10 µH FNR6045S100MT | the only basic/preferred inductors are multilayer chips of 3–50 mA; both converters need a power inductor |

Extended, through-hole: C464622 (DIN 41612), C2942265 (12-port RJ45 block). `tools/fab.py` already
keeps both out of the JLC BOM and CPL (`imx8nano-bom-manual.csv`): they overhang the board edge
and are fitted by hand, so they cost no JLC fee either way.

## What changed in the circuit

### One inductor: FNR6045S100MT (C168076) on both converters

The owner's instruction was "use the same inductor part for all switching", and then "use one
inductor part number C168076". The card has two switching converters: the RT1062's on-chip DCDC
(L1, `DCDC_LP` → `VDD_SOC`) and the TPS5430 (L2, `BUCK_PH` → `VDD_3V3`). They had a 10 µH
SWPA4030S (C38117) and a 15 µH SWPA6045S (C83374), neither of which JLC lists any more, and then
the DMBJ PNLS6045-100M (C2849537, 4.5 A). That is the same 6 × 6 mm 10 µH extended line with a lower
saturation current, so **the swap saves nothing in fees** (one extended line before and after) and
costs 1.3 A of saturation current; it is done because it is the owner's part number.

The part: **cjiang FNR6045S100MT, LCSC C168076.** JLC class *extended* (read live 2026-12-14; package
"SMD,6x6mm"; 35 176 in stock, against 9 840 for the PNLS6045). The datasheet is the cjiang FNR-series
catalogue, 6045 row, which gives two columns:

| | typical | guaranteed (used here) |
|---|---|---|
| L at 100 kHz, 1 V | 10 µH ± 20 % | |
| DCR | 48 mΩ | **62 mΩ max** |
| Isat, L down ~30 % | 3.5 A | **3.2 A** |
| Irms, 40 K rise from 20 °C | 2.7 A | **2.45 A** |
| SRF | | 15 MHz min |

LCSC's parametric listing (2.7 A, 3.5 A, 62 mΩ) mixes the typical currents with the maximum DCR.
−40…+125 °C including self-heating; 6.0 × 6.0 ± 0.3 × 4.5 max mm. The catalogue has no L-versus-
current curve for the 6045 (curves exist only for the 2520 parts) and no core-loss data, so
inductance at 3 A or 3.5 A is not known — only that it has fallen ~30 % at the saturation current.

| requirement | source | needs | this part |
|---|---|---|---|
| on-chip DCDC inductance | HDG sec. 3 | 4.7–10 µH | 10 µH (8–12 with tolerance) |
| on-chip DCDC saturation | HDG sec. 3 | > 1 A | 3.2 A |
| on-chip DCDC ESR | HDG sec. 3 | < 0.2 Ω | 0.062 Ω max |
| TPS5430 minimum inductance | SLVS632 eq. (4), 28.8 V in, 3.3 V, 500 kHz | at 3 A: 9.74 µH (K_IND 0.2), 6.49 µH (0.3); at the 2 A load limit: 14.6 / 9.74 µH | 10 µH nominal clears 0.3 at 2 A, 8 µH at −20 % does not (ripple 46 % of the load at that corner) |
| TPS5430 inductor range | SLVS632 sec. 7.2.1.2.4.1 | "10 µH to 100 µH" | 10 µH — the bottom of it |
| TPS5430 peak current | SLVS632 eq. (6), worst corner: 28.8 V, L −20 %, 400 kHz | 3.57 A at 3 A out; **2.57 A at 2 A out; 1.50 A at the card's 0.93 A** | **3.2 A: 11 % BELOW the 3 A peak, 20 % above the 2 A peak**, 2.1 × the card's own |
| TPS5430 RMS current | SLVS632 eq. (5) | 3.01 A at 3 A; 2.01 A at 2 A | **2.45 A: fails at 3 A, holds at 2 A** |

**The finding, as numbers.** Re-deriving the TPS5430's inductor selection with this part: the 10 µH
*value* is unchanged, so the loop compensation below and the eight output capacitors are unchanged
(F_LC, the zeros and the pole depend on L and Co only). What fails is the *current*. At the
regulator's full 3 A the worst-corner peak is 3.57 A against 3.2 A, and the RMS current 3.01 A
against 2.45 A: this is not a 3 A inductor. It was one before (4.5 A, a 26 % margin). It was
applied as asked, and the compensating change is a load limit: **the 3.3 V rail is limited to 2.0 A**
(`buck_comp.I_LOAD_LIMIT`, derived by `buck_comp.i_load_limit()` as Isat / 1.2 less the worst-corner
ripple half-swing = 2.10 A, rounded down), where the peak is 2.57 A (20 % under Isat), the RMS is
2.01 A and the copper loss 0.25 W. The card's own worst case is 0.93 A — the 0.7 A design point
plus the Qwiic cable's 226 mA — so the limit costs nothing the card uses; it only removes the
regulator's headroom above 2 A. Other changes that would restore a 3 A rating, none made: a
12 × 12 mm part (SXN SMDRI127-100MT, C9904, 9 A, 150 mm² instead of 44), or a larger value (with
a 3.2 A part the 3 A worst-corner peak only gets under Isat when L at −20 % is 22.8 µH or more,
about 29 µH nominal, which is not a 6 × 6 mm part either). The TPS5430's switching frequency is
fixed by the part and cannot be raised.

`design/buck_comp.py` holds equations (4)–(6), the inductor's ratings (`INDUCTORS`, keyed by LCSC
number) and `i_load_limit`; `tests/test_economy.py::test_the_placed_inductors_hold_the_tps5430_selection_rules_at_the_load_limit`
reads the PLACED parts, takes each one's value from its BOM string and its ratings from that
table, and asserts the numbers in this section — including that the part fails at 3 A.

**What this part does not do, stated because the margins above could be read as more than they are.**

* The TPS5430's cycle-by-cycle current limit is 4.0 / 5.0 / 6.0 A (min / typ / max). The
  inductor saturates at 3.2 A, below even the minimum, so into a dead short it saturates before
  the limit trips and the current rises faster than the limit assumes (its inductance has fallen
  by a third or more). The 4.5 A part this replaces saturated inside that window; this one is
  outside it, 1.3 A lower. The datasheet's own example is a 3.4 A inductor on the same 3 A design.
  Nothing was simulated or short-circuit tested.
* The on-chip DCDC wants 4.7–10 µH: this part is 10 µH ± 20 %, so up to 12 µH, as the PNLS6045 was.
* The datasheet publishes an Irms (2.45 A), which the PNLS6045 did not, so the thermal question has
  a number now; it is the *rise* rating (40 K), not a derating at the card's ambient.
* No L-versus-I data, so the inductance in the saturation region is not known.
* −40…+125 °C including self-heating, a wider range than the PNLS6045's −40…+85 °C.

The footprint is the stock `Inductor_SMD:L_Sunlord_SWPA6045S` (pads 1.7 × 5.7 mm at ± 2.25, a
2.8 mm gap). The datasheet's recommended land is the same: gap 2.8, pad 1.7 × 5.7. The body
(6.0 ± 0.3) fits the stock courtyard (± 3.35 × ± 3.25). L1 uses the same footprint, so the on-chip
DCDC's inductor is 6 × 6 mm as it was. The CPL rotation offset in `tools/jlc_rotations.csv` was
checked against EasyEDA's C2849537; for C168076 it is the same footprint and it was not checked
against JLC's own orientation (two nonpolar pads: electrically irrelevant, 3D preview only).

### Buck output filter: ceramics + TI's compensation network, re-derived for 10 µH

The TPS5430 is internally compensated for an output capacitor with 20–60 mΩ of ESR. JLC's basic
library has no such capacitor: its only non-ceramic capacitors are two tantalums at 1.7 Ω and
3 Ω, which would put 0.6 V of ripple on the rail. A resistor in series with ceramics was
considered and dropped: it needs 220 µF of MLCC, and the 40 mΩ has to be built from 100 mΩ
parts, the smallest value the basic library has.

TI's datasheet has the answer (SLVS632 sec. 7.2.3, Figure 7-11): a pole and two zeros around
the feedback divider, placed from the LC resonance of the output filter. TI's example is 3.3 V,
**15 µH**, 100 µF, and the first pass used it scaled in impedance. With the shared 10 µH
inductor the resonance moves, so the network is now the datasheet's *procedure* run for this
board rather than its example scaled. `design/buck_comp.py` holds equations (16)–(23);
`tests/test_economy.py` reproduces the datasheet's own example with them and then runs them on
the placed parts.

| | TI example (15 µH) | first pass (15 µH) | now (10 µH) | made from |
|---|---|---|---|---|
| R1 | 10k | 1k5 | 1395R | 1k5 ‖ (10k + 10k) |
| R2 | 5k9 | 870R | 810R | 1k5 ‖ 1k5 + 120R ‖ 120R |
| R3 | 549R | 80R | 60R | 120R ‖ 120R |
| C6 (across R1) | 1500 pF | 10n | 10n | 10n (X7R 50 V) |
| C7 (in series with R3) | 0.1 µF | 660n | 880n | 4 × 220n (X7R) |
| C4 (VSENSE to GND) | 150 pF | 1n | 1n | 1n |
| Co | 100 µF | ≈ 100 µF | ≈ 118 µF effective | 8 × 10u/50V 1206 + the rail's own decoupling |

Every value comes from a line the BOM already had. Numbers, from the placed parts:

* Co: 8 × 10 µF × 0.97 = 77.6 µF at the inductor, plus 40.0 µF of decoupling already on
  `VDD_3V3` (22 µF, 6 × 4u7, 3 × 1u, 20 × 100n, 6 × 220n, each derated for 3.3 V bias) = 117.6 µF.
* **Eight output capacitors, not six.** The datasheet limit is F_LC ≤ 7 kHz. With 10 µH that
  needs ≥ 51.7 µF, and ≥ 64.6 µF with the inductor at −20 %. Six derated 10 µF are 58.2 µF:
  enough behind 15 µH (≥ 34 µF), not enough behind a 10 µH part at the bottom of its tolerance.
* F_LC = 1 / (2π √(10 µH × 117.6 µF)) = 4.64 kHz; 5.7 kHz on the eight bulk caps alone; 6.7 kHz
  with 40 % of the estimated capacitance removed *and* the inductor at −20 % (tested).
* Fz2 = 1 / (2π · 1395 · 10n) = 11.4 kHz = 2.46 × F_LC (datasheet: 2.5, "2.3 to 2.7 work well").
* Fz1 = 1 / (2π · 60 · 880n) = 3.0 kHz = 0.65 × F_LC (datasheet: 0.7; TI's own values give 0.705).
* Fp1 = 1 / (2π · 880n · 512.5) = 353 Hz against 500 000 · 3.3 / F_LC = 356 Hz, −0.7 % (TI's own: +7 %).
* Vout = 1.221 × (1 + 1395.3 / 810) = 3.324 V (+0.7 %); 3.23–3.42 V with the reference at its
  limits and both divider arms 1 % the wrong way. Divider current 1.5 mA.
* Ripple: ΔI = 0.57 A at 24 V in, 0.58 A at 28.8 V (0.39 A with 15 µH); capacitive ripple under
  5 mV. Continuous conduction above about 0.29 A of load; the board draws 0.49 A typical.
* Minimum on-time is unchanged — it depends on Vin and Vout only: 275 ns against 200 ns.

**Assumptions, stated because they carry the result.** The DC-bias factors in
`buck_comp.DC_BIAS_3V3` are estimates from case size and voltage rating, not read off Samsung's
curves. The zero placement is less forgiving than the 7 kHz limit: F_LC moves as √(LC), so a
20 % error in Co or in L moves the ratios by 10 %, about the width of TI's 2.3–2.7 band — and
the inductor alone is a ± 20 % part. **The loop has not been simulated or measured; a load-step
on the first board is required before this is trusted.** If it rings, C6 is the part to change
(its value sets Fz2 alone). And 10 µH is the smallest inductor the datasheet says the part is
used with; the first pass sat at TI's own example and this one does not.

Placement: the eight caps cannot all stand as close to the inductor as one can did. At least
three are within 5.5 mm of its output pad (tested); the limit for the rest is
`gen.board.COUT_VOUT_MM` = 14. They are in parallel on a pour. The fifteen 0402s of the network
stand within 6 mm of the VSENSE pin.

### RS-422: one SP3077EEN → two SP3485EN per port

SP3485EN-L/TR is the basic library's 3.3 V RS-485 transceiver, half duplex. RS-422 is two simplex
pairs, so one chip is strapped as the driver (DE = /RE = 3V3) and one as the receiver
(DE = /RE = DI = GND). Same SOIC-8 footprint; pin 6 "A" is the non-inverting line in both roles.

| | SP3077EEN (was) | 2 × SP3485EN (now) |
|---|---|---|
| supply | 3.0–3.6 V | 3.3 V ± 5 % |
| data rate | 16 Mbps | 10 Mbps |
| receiver fail-safe | open, shorted, idle-terminated | **open only** |
| ESD on bus pins | ±15 kV HBM | not claimed by the part; the PSM712 on each pair is unchanged |
| quiescent | 0.8 mA | 2 × ≤ 2 mA |

The fail-safe difference is closed with basic parts: RX+ to 3V3 and RX− to GND through 750 Ω
each (2 × 1k5 in parallel), so the 120 Ω termination carries 244 mV when nothing drives the pair
(228 mV at 3.135 V with 1 % resistors, against a 200 mV threshold). Cost: 2 mA per port, and a
far-end driver now sees 120 Ω ‖ 1.5 kΩ = 111 Ω. A *shorted* pair still reads undefined, which
the SP3077 handled and this does not.

### USB ESD: USBLC6-2SC6 → SRV05-4

Same SOT-23-6, same GND (2) and clamp-rail (5) pins, and preferred instead of extended. The
difference: a USBLC6-2 links pin 1 to 6 and pin 3 to 4 inside the package, and the old schematic
ran the pair *through* it as `USB_DP` → `USB_DP_SOC`. An SRV05-4 is four separate clamps. So the
connector-side and processor-side nets are now one net per line — kept under the name
`USB_DP_SOC` / `USB_DN_SOC`, because `kicad/kopt.toml`'s `usb` length group is written against
it and that file was left alone — and each line lands on two pads (1 + 6, 3 + 4): the track runs
across the part in copper, and each line gets 2 × 1 pF. The whole pair is in the 90 Ω `USB` net
class now; before, only the connector half was.

VBUS on pin 5: VRWM is 5.0 V and VBR ≥ 6.0 V, the same figures as the TECH PUBLIC USBLC6 it
replaces. A 5.25–5.5 V VBUS is above standoff and below breakdown — leakage, not clamping.

### TVS and crystal

* **SMBJ33CA**: Littelfuse C83325 (extended) → hongjiacheng C19077587 (preferred). Identical
  table row in both datasheets; the rating table in `tests/test_industrial.py` is keyed by the new
  number. The pre-existing open item stands: 53.3 V clamp against the TPS5430's 40 V VIN.
* **24 MHz**: C179634 turned out to be an Abracon ABM7, 6.0 × 3.5 mm with two pads, on this
  board's 3225 four-pad footprint. It would not have assembled. C70590 (YXC X322524MOB4SI) is a
  3225-4P with the crystal on pads 1/3 and ground on 2/4, as the schematic has it; CL 12 pF
  against 2 × 15p + stray ≈ 11.5 pF; ESR 50 Ω max; **drive level 200 µW max**, where NXP's table
  allows the oscillator up to 250 µW — not checked further.

### What was removed, and came back: the 4-20 mA outputs

The six current outputs were an MCP4728 (quad 12-bit I²C DAC) setting a TLV9302 (40 V op-amp on the
24 V field rail) that drove an HL2310A as a current sink: two extended lines. They were removed in
the half-extended rework, because JLC has no free DAC and no free op-amp rated for the 30 V field
rail, and they are **back** at the owner's request ("replace DAC and op amp with basic or
promotional") as a new circuit: a FlexPWM setpoint with two RC stages instead of the DAC, and an
LM2904DR2G (C18229, preferred) on an 8.6 V rail made by a CJ431 (C3113, basic) instead of the
TLV9302. The two extended lines stay gone, the extended SMT count stays at 7, and the BOM goes from
44 to 46 lines. The circuit, its accuracy arithmetic and the reason for the 8.6 V rail are in
docs/field-io.md "4-20 mA outputs"; it has not been built, simulated or measured. The MCP4728 and
the TLV9302 stay off the BOM (`tests/test_economy.py::REMOVED`).

### The console header is gone, and the connector slot is the Qwiic connector

(Superseding the paragraph below: the SM04B-SRSS-TB came back as J4, but as the Qwiic / STEMMA QT
I2C connector on LPI2C1, with no UART on it. The console is still TP16/TP17; docs/field-io.md
"Debug and console access" has the access table and says why it is not on a spare RJ45 port. This
is the seventh extended SMT line, C160404.)

### What was removed: the console header

J4 (SM04B-SRSS-TB) carried GND, 3V3 and the LPUART1 console. It went the way the debug header
(J5) and the magjack (J1) went: the two signals come out on unpopulated pads, TP16 (TX) and TP17
(RX), in the debug cluster next to TP9 (3V3) and TP15 (GND) — `in_bom no` + `dnp yes`, no BOM
line and no CPL row. The 10k pull-ups stay, because LPUART1 is also the ROM's serial-download
UART. Cost: a console needs two soldered wires or pogo pins instead of a plug.

### U1 on the top side

Economic PCBA places one side. The processor was the one part on B.Cu; it is on F.Cu now, unrotated
(`gen.board.BGA_ROT` = 0), with a 0.5 mm fan-out apron kept clear of every part and a 2.5 mm band
beyond it reserved for its decoupling (`FANOUT_APRON`, `BGA_CHANNEL`), instead of its decoupling
standing opposite the balls. docs/stackup.md "Single-sided load" and "Decoupling around the BGA"
have the method. In short (the "single-sided" column is read off the generated board, pad to
nearest ball of the same net, `tools/area_budget.py` and `tools/place_metric.py`; the other column
is the old double-sided board):

| | double-sided (46232b0) | single-sided (now) |
|---|---|---|
| F.Cu occupancy | 80.6 % (477 parts on two sides) | 84.3 % (513 parts, one side) |
| LDO-output caps, pad to ball | 3.7–7.9 mm | 11.5–19.5 mm |
| VDD_SOC caps, pad to ball | 0.5–2.4 mm | 5.2–7.4 mm |
| HDG 3V3 decoupling (21 parts), pad to ball | 0.2–4.2 mm | 2.6–8.8 mm, median 4.9 |
| DCDC inductor L1, pad to nearest `DCDC_LP` ball | 15.1 mm | 10.0 mm (12 mm centre to centre) |
| 24 MHz crystal, pad to ball | 11.0 / 13.9 mm | 23.0 / 23.9 mm |
| placement wirelength (HPWL) | 10 180 mm | 10 794 mm |

The wirelength is not a like-for-like figure: the single-sided board carries 56 channels and the
double-sided one 52. The rows that got worse are the price: the decoupling is further from the
balls than it was through the board (the four LDO-output rails worst of all), and the crystal sits
well away from the processor. The In1 ground plane is 0.1 mm under those parts and the In3 3V3
plane feeds the balls directly, but HDG Table 2's "next to the balls" is met less well than it was,
and nobody has measured the rails. **There was room**: the area budget did not force any feature
out (`tools/area_budget.py`: 8 433 mm² of 10 000, with the 4-20 mA outputs and the Qwiic connector
on the card).

## Options not taken (each is a decision for the owner)

The card is at 7 extended SMT lines; each of the first four options takes one off, and **5 needs two of them**.

| option | saves | costs |
|---|---|---|
| Qwiic connector J4 → DNP pads | 1 extended line (7 → 6) | no plug-in I²C sensor port; the owner asked for it |
| microSD socket → DNP pads | 1 extended line | no removable media; USDHC1 on eight pads. The owner said keep it |
| USB-C → DNP pads | 1 extended line | **no USB serial download** — the only way to program a blank card without a debug probe. Not recommended |
| DNP the KSZ8081 PHY (this card has no Ethernet jack) | 1 extended line, $1.33/board | Ethernet cannot be added by fitting a jack alone. |
| a larger inductor (SXN SMDRI127-100MT, 12 × 12 mm, 9 A) | saturation above the TPS5430's 6 A limit | 150 mm² instead of 44, on both converters |
| ~~4-20 mA outputs back on PWM + LM2904 + a CJ431 rail~~ | **done**, at 0 extended lines (46 lines) | a new, unverified circuit (docs/field-io.md "4-20 mA outputs") |
| `100n` and `100n/50V` on one 50 V line | 1 line (Standard only) | $0.30/board |

## Routing status

**The board is unrouted, and no routed board is committed.** `kicad/imx8nano.kicad_pcb` was regenerated
by the JLC-basic rework, then by the single-sided load (commit 4608e31: U1 on F.Cu with its dog-bone
fan-out emitted as copper), then by the Qwiic connector, the one inductor and the 4-20 mA outputs
(now 513 footprints, 372 nets, all on F.Cu). Each routed board that was committed before it
(`kicad/imx8nano.routed.kicad_pcb`: first the 453-footprint double-sided one, then a single-sided one
with 90 open connections) no longer matched the netlist or the placement and was deleted rather than
left looking valid; the first is at `git show f956d88:kicad/imx8nano.routed.kicad_pcb`.
On the generated board DRC reports 0 errors (476 warnings: silk, dangling vias) and ERC 0.
**The next job is `nix develop -c just kopt`** (`tools/route.sh`, about two hours) before `just fab`
has a board to package; `kicad/kopt.toml` carries the single-sided gate (`bottom_allow = []`), the
`U1-fanout` region and the `[place]` / `[spread]` movable and frozen refs.

The port map of the field block changed with the processor's orientation and again with the outputs
(docs/field-io.md): ports 1–2 are the buses, 3–5 the digital inputs, **6 the six 4-20 mA outputs**,
7 spare (contacts 1–6 not connected, +24 V and GND as on every port), 8–9 the discrete outputs and
10–12 the 4-20 mA inputs (port 12 contacts 5–6 unused).

Refdes moved: L1 is the on-chip DCDC's inductor and L2 the buck's; Q1–Q12 are the discrete-output
FETs and Q13–Q18 the 4-20 mA sinks; the ICs and the C and R numbers after the buck section
shifted.

## Keeping it true

```
nix develop -c python3 tools/jlc_class.py          # live check of every line's class and stock
nix develop -c python3 tools/jlc_class.py --write  # accept JLC's current classes into the CSV
```

A part that changes class then fails `tests/test_economy.py` until `NOT_BASIC` there and the
tables here have been looked at again.
