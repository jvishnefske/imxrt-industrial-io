# JLCPCB economy BOM

What it takes to build this card on JLCPCB's **Economic PCBA** tier, what was changed to get
there, and what still stands in the way. Every part class below was read from JLCPCB's own parts
library on 2026-12-11 (`tools/jlc_class.py`, the endpoint the jlcpcb.com/parts page calls); the
class is now a column of `bom/unique_parts.csv`, and `tests/test_economy.py` holds this document,
that column and the design to each other.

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
number of lines of any kind. This rework lowers the first and holds the second at 47.

## Result

| | before (f956d88) | after |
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
| placed footprints / F.Cu occupancy | 453 / 79.2 % | 477 / 81.9 % ⁽¹⁾ |

⁽¹⁾ U1 now counted on F.Cu: since the single-sided load (docs/stackup.md "Single-sided load") all
477 footprints are on the top side. With U1 on B.Cu it was 476 on F.Cu at 80.6 %.

The "before" classes are the live ones, not the old BOM's flags: that file's Y/N column was the
*reused-from-the-imx6-board* flag, and its "(JLC basic)" remarks were wrong in both directions —
W25Q128JVSIQ, the 32.768 kHz crystal, SS210, the four 0805 LEDs, 74HC14D and the 4k7 1206 are
basic; USBLC6-2SC6 (TECH PUBLIC), the 24 MHz crystal, USB-C, microSD, the JST header and the
15 µH inductor are extended.

**Every resistor and every capacitor on the card is now a basic part.** Of the other passives
and discretes, four are not, each because the basic library has nothing that does the job:
the two power inductors and the 24 MHz crystal (extended), and the 33 V TVS (preferred, so free).

## Does the board qualify for Economic PCBA?

**On placement side, yes: it is single-sided.** U1 (MAPBGA-196) moved from B.Cu to F.Cu, so all
477 footprints are on the top side (docs/stackup.md "Single-sided load"), and Economic places one
side. What is still unverified is listed below the table.

| check | this board | |
|---|---|---|
| one placement side | all 477 footprints on F.Cu, nothing on B.Cu | ok |
| layers, thickness | 6, 1.6 mm | ok |
| stack-up | JLC06161H-3313, a JLC catalogue stack-up | ok (assumed "standard"; confirm on the order page) |
| outline | 100 × 100 mm; J6 and J7 housings overhang two edges | ok for size; the overhang is not something the page speaks to |
| smallest package / pitch | 0402; 0.5 mm (QFN-32, MSOP-10, USB-C) | ok |
| BGA pitch | 0.65 mm | ok (≥ 0.5) |
| vias | plain through 0.40 / 0.20 mm, no via-in-pad, no filled/capped vias | ok, **with a surcharge**: JLC lists "0.2mm or 0.25mm hole size with via diameter less than 0.45mm" as "will cost more"; the owner accepts it (docs/stackup.md "Vias"). Amount not read |
| through-hole | J6 DIN 41612 and J7 12-port block, both inserted from the top side | ok |
| gold fingers, castellations, edge plating | none | ok |
| quantity | — | 2–50 |
| surface finish / colour for Economic | not read: the page's "PCB Specs for Economic PCBA" table did not load | open |

Fees on that path, from the table above: setup $8.18 + stencil $1.53, $3.07 for each of the 10
unique extended SMT lines = $30.70, preferred and basic lines free; through-hole $3.58 per order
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
   on through vias, and the board still fits: 81.9 % of the outline (docs/stackup.md "Decoupling
   around the BGA", "BGA fan-out").

Routing status (docs/stackup.md "The single-sided route"): routed with `tools/route.sh`,
**90 open connections** (97 with the earlier 0.45 mm via), 0 DRC errors, every via a plain through 0.40 / 0.20 mm via outside every
pad, nothing on the bottom. It is not orderable until those 90 are closed; no routed board is committed.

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
| USB-C TYPE-C-31-M-12 | C165948 | extended | kept | JLC has no basic or preferred connector of any kind |
| microSD 104031-0811 | C585350 | extended | kept | no basic or preferred connector |
| SM04B-SRSS-TB | C160404 | extended | kept | no basic or preferred connector |
| 10uH SWPA4030S | C38117 | extended | kept | exception: the basic/preferred inductors are multilayer chips rated 3–50 mA; HDG needs 4.7–10 µH, Isat > 1 A, < 0.2 Ω |
| LED KT-0603R | C2286 | basic | kept | basic |
| 15p | C1548 | basic | kept | basic |
| 100n | C1525 | basic | kept | basic |
| 220n | C16772 | basic | kept, +3 placed | also C7 of the buck compensation (3 × 220n = 660n) |
| 1u | C52923 | basic | kept | basic |
| 4u7 | C23733 | basic | kept | basic |
| 22u/25V | C45783 | basic | kept | basic |
| 0R | C17168 | basic | kept | basic |
| 120R | C25079 | basic | kept | R2/R3 of the buck network use it too |
| 1k5 | C25867 | basic | kept | R1/R2 of the buck divider and the RS-422 fail-safe bias use it too |
| 4k7 | C25900 | basic | kept | basic |
| 10k | C25744 | basic | kept | basic |
| 100k | C25741 | basic | kept | basic |
| 2M | C22976 | basic | kept | basic |
| TPS5430DDAR | C9864 | basic | kept | basic |
| SP3485EN-L/TR | C8963 | basic | replaced | was SP3077EEN C916162 (extended), 2 placed. Now 4 placed: one SP3485 per direction per port, plus 4 × 1k5 fail-safe bias per receive pair (see below) |
| MCP4728T-E/UN | C478093 | extended | kept | no DAC is basic or preferred; the RT1062 has none on chip |
| TLV9302IDR | C882648 | extended | kept | exception: LM358 (basic, 0–70 °C) and LM2904 (preferred) are 32 V abs max; the field rail runs to 30 V and its TVS does not conduct below 36.7 V (see below) |
| 86094327313755ELF DIN41612 C/2 | C464622 | extended | kept | THT, hand-soldered: no feeder fee. JLC stock 64 |
| 45048-99M111 RJ45 2x6 | C2942265 | extended | kept | THT, hand-soldered: no feeder fee. JLC stock 64 |
| 15uH SWPA6045S | C83374 | extended | kept | exception: same — no power inductor is basic or preferred; a 24 V → 3.3 V buck cannot do without one |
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
| 10u/50V | C13585 | basic | kept, +6 placed | also the TPS5430 output filter now, 6 × on VDD_3V3, in place of the 220 µF polymer can |
| 10n | C15195 | basic | kept, +1 placed | also C6 of the buck compensation |
| 1n | C1523 | basic | added | C4 of the buck compensation network; the one value the network needs that the BOM did not have |
| 74HC14D 653 | C5605 | basic | kept | basic |
| SN65HVD230DR | C12084 | preferred | kept | preferred = free. No CAN transceiver is basic |
| 4k7 1206 | C17936 | basic | kept | basic; 250 mW for the 136 mW it burns at 28.8 V |

Removed: **220u/10V polymer, C2939793, extended** — the TPS5430 output capacitor, replaced by
6 × 10u/50V (an existing basic line) and a compensation network of existing values plus `1n`.

## Remaining non-basic lines

Preferred (no fee on Economic): HL2310A C7420347, SN65HVD230DR C12084, SMBJ33CA C19077587,
SRV05-4 C7420376.

Extended, SMT, $3.07 each on Economic — 10 lines, $30.70:

| LCSC | part | why it stays |
|---|---|---|
| C2990557 | MIMXRT1062CVL5B | the processor |
| C89763 | KSZ8081RNBCA | no Ethernet PHY is basic or preferred; the firmware's PHY driver is for this one |
| C70590 | 24 MHz crystal | basic crystals are 8, 12, 16, 25 MHz and 32.768 kHz; the RT1062 ROM and SDK need 24 MHz |
| C165948 | USB-C receptacle | JLC has no basic or preferred connector of any kind |
| C585350 | microSD socket | same |
| C160404 | JST-SH console header | same |
| C38117 | 10 µH SWPA4030S | the only basic/preferred inductors are multilayer chips of 3–50 mA |
| C83374 | 15 µH SWPA6045S | same |
| C478093 | MCP4728 | no DAC is basic or preferred, and the RT1062 has none |
| C882648 | TLV9302IDR | see "The op-amp" below |

Extended, through-hole: C464622 (DIN 41612), C2942265 (12-port RJ45 block). `tools/fab.py` already
keeps both out of the JLC BOM and CPL (`imx8nano-bom-manual.csv`): they overhang the board edge
and are fitted by hand, so they cost no JLC fee either way.

## What changed in the circuit

### Buck output filter: polymer can → ceramics + TI's compensation network

The TPS5430 is internally compensated for an output capacitor with 20–60 mΩ of ESR. JLC's basic
library has no such capacitor: its only non-ceramic capacitors are two tantalums at 1.7 Ω and
3 Ω, which would put 0.6 V of ripple on the rail. A resistor in series with ceramics was
considered and dropped: it needs 220 µF of MLCC, and the 40 mΩ has to be built from 100 mΩ
parts, the smallest value the basic library has.

TI's datasheet has the answer for exactly this operating point (SLVS632 sec. 7.2.3, Figure 7-11:
3.3 V, 15 µH, 100 µF ceramic): a pole and two zeros around the feedback divider.
`design/buck_comp.py` holds equations (16)–(23); `tests/test_economy.py` reproduces the
datasheet's own example with them and then runs them on the placed parts.

| | TI example | this board (TI ÷ 6.67) | made from |
|---|---|---|---|
| R1 | 10k | 1k5 | 1k5 |
| R2 | 5k9 | 870R | 1k5 ‖ 1k5 + 120R |
| R3 | 549R | 80R | 120R ‖ (120R + 120R) |
| C6 (across R1) | 1500 pF | 10n | 10n (X7R 50 V) |
| C7 (in series with R3) | 0.1 µF | 660n | 3 × 220n (X7R) |
| C4 (VSENSE to GND) | 150 pF | 1n | 1n — the one new line |
| Co | 100 µF | ≈ 100 µF effective | 6 × 10u/50V 1206 + the rail's own decoupling |

Scaling every impedance by the same factor leaves the pole and zeros where they were and lets
every value but one come from lines the BOM already had. Numbers, from the placed parts:

* Co: 6 × 10 µF × 0.97 = 58.2 µF at the inductor, plus 42.0 µF of decoupling already on
  `VDD_3V3` (22 µF, 6 × 4u7, 5 × 1u, 22 × 100n, 6 × 220n, each derated for 3.3 V bias) = 100.2 µF.
* F_LC = 1 / (2π √(15 µH × 100 µF)) ≈ 4.1 kHz. The datasheet limit is 7 kHz, i.e. ≥ 34 µF; the
  six bulk caps alone give 5.4 kHz.
* Fz2 = 1 / (2π · 1k5 · 10n) = 10.6 kHz = 2.6 × F_LC (datasheet: 2.5, "2.3 to 2.7 work well").
* Fz1 = 1 / (2π · 80 · 660n) = 3.0 kHz = 0.73 × F_LC (datasheet: 0.7; TI's own values give 0.705).
* Fp1 = 1 / (2π · 660n · 551) = 438 Hz against 500 000 · 3.3 / F_LC = 402 Hz, +9 % (TI's own: +7 %).
* Vout = 1.221 × (1 + 1500 / 870) = 3.326 V (+0.8 %); 3.23–3.42 V with the reference at its
  limits and both divider arms 1 % the wrong way. Divider current 1.39 mA.
* Ripple: ΔI = 0.39 A, capacitive ripple under 3 mV; the polymer's 30 mΩ made 11 mV.

**Assumptions, stated because they carry the result.** The DC-bias factors in
`buck_comp.DC_BIAS_3V3` are estimates from case size and voltage rating, not read off Samsung's
curves. The 7 kHz limit holds with 40 % of the estimated capacitance removed (5.3 kHz, tested). The zero
placement is less forgiving: F_LC moves as √C, so a 20 % error in Co moves the ratios by 10 %,
about the width of TI's 2.3–2.7 band. **The loop has not been simulated or measured; a
load-step on the first board is required before this is trusted.** If it rings, C6 is the part to
change (its value sets Fz2 alone).

Placement: the six caps cannot all stand as close to the inductor as one can did. Three are
within 5.5 mm of its output pad; the farthest is 13.4 mm (`gen.board.COUT_VOUT_MM` = 14, was 9).
They are in parallel on a pour. With the can gone the entry Schottky also had to be aimed at the
backplane header explicitly (`toward=` in `gen.board.CLUSTERS`); it now sits 6.1 mm from its
contact (6.6 before).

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

### The op-amp: not swapped

LM358DR2G (basic, 0–70 °C) and LM2904DR2G (preferred, −40…+105 °C) are pin-compatible and
either would close the 4–20 mA loop; the LM2904 would also be free on Economic. Neither is fitted,
because neither is an equivalent *on this rail*: onsemi specifies both at VCC = 30 V with an
absolute maximum of 32 V. `P24V_FIELD` runs to 30 V in normal service (IEC 61131-2) and its TVS
does not start to conduct until 36.7 V, so there is a 32–36.7 V band in which nothing protects
them, and no TVS fits between a 30 V working rail and a 32 V limit. The TLV9302 is rated 40 V
(42 V abs), above the point where the TVS takes over. Fitting an LM2904 properly means giving the
three op-amps their own ~12 V shunt-regulated rail (CJ431 is basic) — a new circuit, not a
substitution — and its 7 mV offset is 0.7 % of span through the 60 Ω sense against the TLV9302's
0.29 %.

## Options not taken (each is a decision for the owner)

| option | saves | costs |
|---|---|---|
| 12 V CJ431 rail + LM2904 (preferred) for the 4–20 mA drivers | 1 extended line, $2.30/board | ~6 parts, 7 mV offset instead of 2.75 mV, a new rail to verify |
| DNP the KSZ8081 PHY (this card has no Ethernet jack) | 1 extended line, $1.33/board | Ethernet cannot be added by fitting a jack alone |
| console header J4 → DNP pads, like the debug header | 1 extended line | no plug-in console |
| one 10 µH 6045 inductor for both converters | 1 extended line | 10 µH is the bottom of the TPS5430's range; L1 grows from 4 × 4 to 6 × 6 mm |
| `100n` and `100n/50V` on one 50 V line | 1 line (Standard only) | $0.30/board |

## Routing status

**No routed board is committed.** `kicad/imx8nano.kicad_pcb` was regenerated twice: by the JLC-basic
rework (477 footprints, 360 nets, the placement moved wherever the 24 added parts pushed it) and then
by the single-sided load (commit 4608e31: U1 on F.Cu with its dog-bone fan-out emitted as copper).
The routed board that was committed before (`kicad/imx8nano.routed.kicad_pcb`, 453 footprints, the
old nets, U1 on B.Cu) no longer matches the netlist or the placement and was removed from this branch
rather than left looking valid; it is at `git show f956d88:kicad/imx8nano.routed.kicad_pcb`.
`tools/route.sh` has to be run again (about two hours) before `just fab` has a board to package;
`kicad/kopt.toml` now carries the single-sided gate (`bottom_allow = []`), the `U1-fanout` region and
the `[place]` / `[spread]` movable and frozen refs.

Refdes moved: the RS-422 block is now U10–U13, so the DACs are U14/U15, the op-amps U16–U18 and
the CAN transceivers U19/U20; C and R numbers after the buck section shifted too. Refdes quoted
in docs/field-io.md and docs/backplane.md outside the sections edited here predate this.

## Keeping it true

```
nix develop -c python3 tools/jlc_class.py          # live check of every line's class and stock
nix develop -c python3 tools/jlc_class.py --write  # accept JLC's current classes into the CSV
```

A part that changes class then fails `tests/test_economy.py` until `NOT_BASIC` there and the
tables here have been looked at again.
