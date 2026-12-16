# JLCPCB Economy Rework & Second DDR3 (`imx6/minimal`)

This document records the measured state of `imx6/minimal/rex.kicad_pcb` (i.MX6Q board) after bringing it into compliance with JLCPCB's economy PCB and Economic PCBA rules and adding a second DDR3 SDRAM (`U3`, doubling the memory bus from 16-bit / 512 MB to 32-bit / 1 GB). Every board figure below is measured from the checked-in design files and enforced by [`tests/test_economy.py`](../tests/test_economy.py) (`just economy`).

---

## 1. JLCPCB Economy Rules & Board Pass/Fail

Capabilities read from JLCPCB's published pages:
- PCB capabilities: <https://jlcpcb.com/capabilities/pcb-capabilities> (read 2026-12-16)
- Impedance / 6-layer stackup (`JLC06161H-3313`): <https://jlcpcb.com/impedance>
- PCBA capabilities & Economic tier: <https://jlcpcb.com/capabilities/pcb-assembly-capabilities>, <https://jlcpcb.com/help/article/pcb-assembly-faqs>, <https://jlcpcb.com/blog/reduce-pcb-assembly-cost-prototype>

| Requirement / JLCPCB Rule | JLCPCB Economy Limit | This Board (`imx6/minimal`) | Verdict |
|---|---|---|---|
| Smallest drill (owner + JLC no-surcharge) | ≥ 0.30 mm drill (0.1/0.15 mm holes and 0.2/0.25 mm holes with pad < 0.45 mm incur a surcharge) | Min via drill **0.30 mm**; min pad drill **0.30 mm** (PTH + NPTH) | **PASS** |
| Via annular ring | Pad ≥ hole + 0.10 mm (0.15 mm preferred) | BGA dog-bones **0.30 / 0.40 mm** (+0.10); general/stitch **0.30 / 0.45 mm** (+0.15); power **0.30 / 0.60 mm** (+0.30) | **PASS** |
| Via type & solder mask | Plain through vias, **tented** (covered with mask), no capping / plugging / resin fill / VIPPO | **881 / 881** plain through vias, explicitly `(tenting (front yes) (back yes))`, `(capping no)`, `(plugging no)`, `(filling no)`, **0** via-in-pad | **PASS** |
| Layer count & stackup | 6 layers, 1.6 mm nominal, standard catalogue stackup (`JLC06161H-3313`) | 6 layers, 1.6 mm nominal, `JLC06161H-3313` (outer 1 oz / 35 µm, inner 0.5 oz / 15.2 µm): `L1 SIG / L2 GND / L3 SIG / L4 PWR / L5 GND / L6 SIG` | **PASS** |
| Min track / space | 0.09 mm multilayer (0.075 mm / 3 mil acceptable in BGA fan-outs only) | 0.09 mm outside BGAs (`rex.kicad_dru`); 0.076 mm allowed inside `U1`/`U2`/`U3` fan-outs | **PASS** |
| Via hole-to-hole / hole-to-copper | ≥ 0.20 mm hole-to-hole; ≥ 0.20 mm hole-to-track | `min_hole_to_hole = 0.20 mm`, `min_hole_clearance = 0.20 mm`, DRC 0 errors | **PASS** |
| BGA pitch | ≥ 0.50 mm (Economic PCBA) | **0.80 mm** on `U1`, `U2`, `U3` (and BGAs are hand-soldered on bottom, not JLC-placed) | **PASS** |
| Economic PCBA placement side | **One side only** (top) | **528** footprints on `F.Cu` (**454** JLC-assembled parts, `Top: 454`, `Bottom: 0` in CPL). Bottom side (`B.Cu`) holds **only** hand-soldered BGAs `U1`, `U2`, `U3` (`rex-bom-hand-assembled.csv`). | **PASS** |
| Bottom paste / stencil | Single-sided top stencil only | No JLC bottom paste/stencil ordered; `check_bottom.py` and `test_economy.py` fail if any non-`U1`/`U2`/`U3` footprint or `B.Paste`/`B.Mask` (SMD)/`B.Silk` item lands on the bottom. Bottom BGA fan-out vias are tented like all others; BGA land mask openings remain open for hand reflow. | **PASS** |
| Board outline | 10 × 10 to 470 × 500 mm (≤ 100 × 100 mm lowest 6-layer promo tier) | `100.10 × 100.10 mm` (`x 49.95..150.05`, `y 49.95..150.05`, pre-existing outline; 0.1 mm over 100 × 100 mm promo cutoff — confirm quote tier before fab) | **NOTE** |
| Gold fingers / castellations / edge plating | None allowed on Economic PCBA | None | **PASS** |
| Extended parts (feeder loading fee) | $3.07 / unique extended SMT line; basic & preferred free | **96** unique JLC BOM lines (454 parts): **63** R/C/D verified `basic` (`tests/checklist/jlc_classes.csv`), **7** verified `basic` ICs/crystals/beads/switch (incl. `C9864` TPS5430), **21** `extended` (2026-11-29 snapshot `tests/checklist/bom_check.md`), **5** post-snapshot lines (`C5189958`, `C83423`, `C2835942`, `C5148689`, `C13482`) not re-queried live. Adding `U3` added **0** unique BOM lines and **$0** feeder fees. | **INFO** |
| Reserved south-edge strip | Owner addendum: keep `y > 128`, `x 60..126` clear of new items (later 8-port RJ45 job) | `U3`, `C321..C334`, `R290`, `R291`, `PWR_1V5_DDR_U3`, and all new stitching vias are strictly outside `y > 128, x 60..126` | **PASS** |

---

## 2. Before / After Cost-Relevant Diff

Measured against the pre-rework baseline (`bfc669d` / PR #7 snapshot):

| Metric | Before (`bfc669d`) | After (`imx6-economy`) | Delta / Cost Impact |
|---|---:|---:|---|
| Smallest via drill | 0.15 mm (POFV) | **0.30 mm** | Eliminates micro-drill & POFV surcharge |
| Smallest pad drill | 0.20 mm | **0.30 mm** | Meets 0.30 mm floor everywhere |
| Vias `0.15 / 0.35 mm` (POFV) | 846 | **0** | −846 |
| Vias `0.20 / 0.40 mm` (surcharged) | 260 | **0** | −260 |
| Vias `0.20 / 0.45 mm` | 129 | **0** | −129 |
| Vias `0.25 / 0.50 mm` | 2 | **0** | −2 |
| Vias `0.30 / 0.40 mm` (BGA dog-bone) | 0 | **303** | +303 (no surcharge: 0.30 mm drill + 0.10 mm pad) |
| Vias `0.30 / 0.45 mm` (general / stitch) | 0 | **381** | +381 |
| Vias `0.30 / 0.60 mm` (power via) | 161 | **197** | +36 |
| Vias `0.635 / 0.889 mm` (legacy) | 130 | **0** | −130 (unified to 0.30/0.45 & 0.30/0.60) |
| **Total vias** | **1,528** | **881** | −647 |
| Via-in-pad (VIP) count | **495** | **0** | Eliminates resin fill & copper cap (VIPPO) |
| Explicitly tented vias (front + back) | 0 (board default) | **881 / 881** | 100% tented, uncapped |
| Bottom footprints (hand-soldered) | 2 (`U1`, `U2`) | **3 (`U1`, `U2`, `U3`)** | +1 hand-soldered DDR3 (not on JLC BOM/CPL) |
| Top footprints (JLC BOM lines / qty) | 512 (96 lines / 438 qty) | **528 (96 lines / 454 qty)** | +16 basic passives; **+0** unique BOM lines, **$0** extra feeder fee |
| DRC errors (refilled zones) | 0 | **0** | Clean |
| DRC warnings | 234 | 335 | +60 `via_dangling` (new unrouted U3/U1 dog-bones), +28 `isolated_copper`, +11 `track_dangling`, +1 `copper_sliver`, +1 `lib_footprint_issues` |
| Unconnected connections (`kopt check`) | 0 | **610** | 499 from stripping In1/In4 GND planes & rule cleanup + 111 from U3 signals/VREF/ZQ (awaiting `kopt route`) |
| ERC errors (schematic) | 3 (pre-existing, 0 on sheet `[04]`) | **3** (identical pre-existing; **0** on sheet `[04]`) | Sheet `[04]` ERC clean (0 errors, 0 warnings) |

---

## 3. BGA Dog-Bone Geometry & Deliberate Clearance Relaxation

Both `U1` (`BGA-624`, 0.80 mm pitch) and `U2`/`U3` (`JEDEC_DDR3_96BGA`, 0.80 mm pitch) use **0.35 mm** NSMD circular ball pads (`rex.kicad_pcb`).

With a **0.30 mm drill / 0.40 mm pad** plain through via centred in the diagonal pocket of four balls:
- Pocket centre to each ball centre: $0.80 / \sqrt{2} = \mathbf{0.5657\text{ mm}}$.
- Via copper (0.40 mm) to ball pad copper (0.35 mm): $0.5657 - 0.20 - 0.175 = \mathbf{0.1907\text{ mm}}$ (well above JLC's 0.10 mm preferred / 0.09 mm minimum BGA pad-to-copper clearance).
- Via hole (0.30 mm) to ball pad copper (0.35 mm): $0.5657 - 0.15 - 0.175 = \mathbf{0.2407\text{ mm}}$ (≥ 0.20 mm JLC hole-to-copper).
- Adjacent pocket vias (0.80 mm orthogonal): $0.80 - 0.40 = \mathbf{0.40\text{ mm}}$ copper gap ($0.50\text{ mm}$ hole-to-hole, ≥ 0.20 mm); leaves $0.50 - 2\times 0.20 = 0.10\text{ mm}$ clearance window for one 0.09 mm track between vias.
- Solder mask dam: vias are tented (no solder mask opening on either side), so the solder mask web between adjacent BGA ball openings is $0.80 - 0.35 = \mathbf{0.45\text{ mm}}$ (vs JLC's 0.10 mm minimum mask bridge).

**Deliberate rule relaxation #1 (`rex.kicad_dru`, rule `bga: ball-field clearance 0.09 mm`):**
Outside the BGA courtyards, the `Power` netclass requires **0.20 mm** clearance. Inside the `U1`/`U2`/`U3` courtyards, a 0.40 mm dog-bone via sits **0.191 mm** from the four adjacent balls — 0.009 mm less than 0.20 mm — which would forbid placing a plane via beside any power ball. The last rule in `rex.kicad_dru` scopes clearance inside `U1`/`U2`/`U3` courtyards to **0.09 mm** (JLCPCB's published multilayer BGA minimum). Outside those three courtyards, the full 0.20 mm `Power` clearance holds everywhere.

---

## 4. Six-Layer Stackup (`JLC06161H-3313`), Power Areas & DDR3 Impedance

| # | KiCad Layer | Board Name | Role | Copper / Dielectric Thickness | $\varepsilon_r$ |
|---:|---|---|---|---|---|
| 1 | `F.Cu` | `L1_TOP_SIG` | Signal (top components, DDR3 outer routing) | 0.035 mm (1 oz) | — |
| | Prepreg 3313 | — | Dielectric | 0.0994 mm | 4.10 |
| 2 | `In1.Cu` | `L2_GND` | **Unbroken GND plane** (no tracks) | 0.0152 mm (0.5 oz finished) | — |
| | Core | — | Dielectric | 0.550 mm | 4.60 |
| 3 | `In2.Cu` | `L3_SIG` | Signal (inner signal layer; non-critical overflow) | 0.0152 mm (0.5 oz finished) | — |
| | Prepreg 2116 | — | Dielectric | 0.1088 mm | 4.16 |
| 4 | `In3.Cu` | `L4_PWR` | **Dedicated power areas** (split zones, no signal tracks) | 0.0152 mm (0.5 oz finished) | — |
| | Core | — | Dielectric | 0.550 mm | 4.60 |
| 5 | `In4.Cu` | `L5_GND` | **Unbroken GND plane** (no tracks) | 0.0152 mm (0.5 oz finished) | — |
| | Prepreg 3313 | — | Dielectric | 0.0994 mm | 4.10 |
| 6 | `B.Cu` | `L6_BOT_SIG` | Signal (bottom hand-soldered BGAs, DDR3 outer routing) | 0.035 mm (1 oz) | — |

**Controlled-impedance & DDR3 layer strategy:**
- `F.Cu` and `B.Cu` are symmetric microstrips sitting **0.0994 mm** (`3313`, $\varepsilon_r = 4.1$, 1 oz Cu) over the solid GND planes (`In1` / `In4`). From JLCPCB's `JLC06161H-3313` geometry (Hammerstad microstrip approximation, verify against JLC's online impedance calculator before ordering):
  - 50 Ω single-ended: ~**0.16 mm** width (DRAM netclass 0.10 mm gives ~62 Ω; widen outside BGAs or confirm JLC's impedance-adjusted width).
  - 100 Ω differential (Ethernet / DDR CLK & DQS): ~**0.16 mm** width / **0.27 mm** gap ($Z_0 \approx 55\,\Omega$, $Z_{\text{diff}} \approx 100\,\Omega$).
  - 90 Ω differential (USB): ~**0.18 mm** width / **0.19 mm** gap.
- `In2.Cu` sits **0.1088 mm** from `In3.Cu` (split power areas) and **0.55 mm** from `In1.Cu` (`GND`), forming an asymmetric stripline (~44 Ω at 0.10 mm width) whose primary return path is the split power plane. Therefore `kopt.toml` `[bus.ddr]` keeps DDR3 data lanes (`D0..D31`, `DQS0..3`, `DQM0..3`) and `CLK1` on **`B.Cu` and `F.Cu`** (referenced to unbroken GND planes `In4` / `In1`), reserving `In2` only for non-critical address/command overflow where it stays over a single decoupled power island.

**`In3.Cu` (`L4_PWR`) power areas & stitching:**
- Whole-board base: `+3V3` (`PWR_PLANE_L4`, priority 0).
- Dedicated rail areas: `+1V5_DDR` (`PWR_1V5_DDR_L4` prio 1 + `PWR_1V5_DDR_U3` prio 50 bridging directly under `U3` and its caps without severing `PWR_2V5_In3_N`), `+1V375` (`PWR_1V375_In3`), `+2V5` (`PWR_2V5_In3_N`/`S`), `+VIN` trunks, `+5V_USB_VBUS`, `+3V3_ETH_AVDDH`.
- Core-rail Voronoi islands (`tools/economy/power_zones.py`, priority 200–203): `+1V2_VDD_ARM_CAP` (2.5 A), `+1V1_VDDSOC_CAP` (2.0 A), `+VDDPU` (1.0 A), `+1V375_VDDSOC_IN` (2.5 A) — replacing legacy 0.075–0.10 mm core tracks under `U1`.
- GND stitching (`tools/economy/stitch.py`): **42** tented 0.30/0.45 mm `GND` stitching vias linking `In1` and `In4` along the board perimeter and around `U1`/`U2`/`U3` (strictly clear of `y > 128, x 60..126`).

---

## 5. Power Netclass ("DLC") & Custom DRC Rules

Single source of truth: [`tools/economy/power_table.py`](../tools/economy/power_table.py) (drives `rex.kicad_pro`, `rex.kicad_dru`, `kopt.toml`, and `tests/test_economy.py`).

- **Netclasses (`rex.kicad_pro`):**
  - `Power`: track width **0.30 mm** minimum, clearance **0.20 mm**, via **0.30 / 0.60 mm** (`power via`). Wildcard patterns (`+*`, `*/+*`, `*PHASE*`, `*/SW_3V0_SNVS`, `*/BUCK5_SW`, `*/USB_HOST_VBUS`, `*/SWR_LX`) plus every explicit power net from the schematic — `test_economy.py::test_power_netclass_and_dru_complete` fails if any power net falls into `Default`.
  - `GND`: own class (`0.20 mm` track, `0.09 mm` clearance for short pad stubs, `0.30 / 0.45 mm` via), carried primarily by `In1` and `In4`.
  - `DRAM_*` (`DRAM_ADDR_CTRL`, `DRAM_BANK0..7`, `DRAM_SDCLK`, `DRAM_OTHERS` incl. `DRAM1_ZQ`): `0.30 / 0.40 mm` vias.
- **IPC-2221 sizing basis:** $\Delta T = 10\,^\circ\text{C}$, outer copper $1\text{ oz} = 0.035\text{ mm}$ ($k = 0.048$), inner copper $0.5\text{ oz finished} = 0.0152\text{ mm}$ ($k = 0.024$).
- **Via current rating (assumption):** 0.30 mm drill with JLC average 18 µm barrel plating gives barrel cross-section $\pi(0.30 + 0.018)\times 0.018 = 0.018\text{ mm}^2 = 27.9\text{ mil}^2 \Rightarrow 1.48\text{ A}$ at $10\,^\circ\text{C}$ external IPC-2221, derated to **1.0 A per 0.30 mm via** (minimum 2 vias per rail transition).

| Rail | Nets (regex) | Design I (A) | Basis (*assumptions marked*) | IPC-2221 F/B 1 oz (mm) | Inner 0.5 oz (mm) | DRU min width F/B (mm) | Vias @ 1 A |
|---|---|---:|---|---:|---:|---:|---:|
| `VIN` | `\+VIN` | 5.0 | USB-PD 5 A max contract (`J4` + `U14`); converters worst case 3.8 A | 2.77 | 16.57 | 2.77 | 5 |
| `3V3` | `\+3V3\|.../PHASE1_3V3` | 3.0 | TPS5430 3 A rating; *assumed load ~1.5 A* | 1.37 | 8.19 | 1.37 | 3 |
| `1V375` | `\+1V375\|.../PHASE2_1V375` | 3.0 | TPS5430 3 A; feeds i.MX6 internal LDOs *~2–3 A (assumed)* | 1.37 | 8.19 | 1.37 | 3 |
| `2V5` | `\+2V5\|.../PHASE1_2V5` | 3.0 | TPS5430 3 A; *assumed load ~0.5 A* | 1.37 | 8.19 | 1.37 | 3 |
| `1V5_DDR` | `\+1V5_DDR\|.../PHASE2_1V5` | 3.0 | TPS5430 3 A; 2 × x16 DDR3 *~0.6–1.2 A each (assumed)* | 1.37 | 8.19 | 1.37 | 3 |
| `1V375_VDDSOC_IN` | `/CPU-POWER/\+1V375_VDDSOC_IN` | 2.5 | `FB2` 2.5 A rating; *VDDSOC ~2 A (assumed)* | 1.06 | 6.37 | 1.07 | 3 |
| `1V2_VDD_ARM_CAP` | `/CPU-POWER/\+1V2_VDD_ARM_CAP` | 2.5 | ARM core 1.1–1.4 V, *~2–3 A quad (assumed)* | 1.06 | 6.37 | 1.07 | 3 |
| `1V1_VDDSOC_CAP` | `\+1V1_VDDSOC_CAP` | 2.0 | SoC core *~1–2 A (assumed)* | 0.78 | 4.68 | 0.79 | 2 |
| `VDDPU` | `/CPU-POWER/\+VDDPU` | 1.0 | GPU/VPU core *~1 A (assumed)* | 0.30 | 1.80 | 0.31 | 2 |
| `5V_USB` | `\+5V_USB_VBUS\|/IO/BUCK5_SW` | 2.0 | `U16` TPS54202 2 A | 0.78 | 4.68 | 0.79 | 2 |
| `USB_HOST_VBUS` | `/IO/USB_HOST_VBUS` | 1.0 | `U17` AP2171W 1 A | 0.30 | 1.80 | 0.31 | 2 |
| `1V1_ETH` | `\+1V1_ETH\|.../SWR_LX\|\+3V3_ETH_AVDDH` | 0.5 | RTL8363NB DS Table 36: 234 + 128 mA, ~2× | 0.12 | 0.69 | 0.30 | 2 |
| `2V5_ETH_IO` | `\+2V5_ETH_IO` | 0.3 | `U22` XC6206 300 mA | 0.06 | 0.34 | 0.30 | 2 |
| `3V0_ALWAYS` | `\+3V0_ALWAYS\|.../SW_3V0_SNVS` | 0.5 | `U12` TPS62175 500 mA | 0.12 | 0.69 | 0.30 | 2 |
| `DDR_VREF` | `\+DDR_VREF` | 0.05 | High-Z reference; 0.30 mm class floor | 0.00 | 0.03 | 0.30 | 2 |
| `IMX6_SUPPLY_GROUPS` | U1 filtered supply branches | 0.3 | 3–6 balls behind 0R/ferrite *(assumed ≤ 0.3 A)* | 0.06 | 0.34 | 0.30 | 2 |
| `GND` | `GND` | — | Solid `In1`/`In4` planes | — | — | 0.30 | — |

**Custom rules enforced in `rex.kicad_dru` (generated by `tools/economy/gen_dru.py`):**
1. Through-hole vias only (no blind/buried/microvias).
2. Via floor: `hole_size >= 0.30 mm`, `via_diameter >= 0.40 mm`.
3. Stackup roles: disallow tracks on `In1.Cu` and `In4.Cu`; disallow non-power tracks on `In3.Cu`.
4. Outside BGA courtyards: `track_width >= 0.09 mm` (3 mil allowed only inside `U1`/`U2`/`U3`).
5. Power hard floor: any `Power`-class track outside a footprint courtyard must be `>= 0.25 mm` (DRC error below 0.25 mm; necks touching a courtyard are limited to `NECK_MAX_MM = 1.0 mm` by design).
6. Power-to-signal clearance: `>= 0.20 mm` outside BGA courtyards.
7. Per-rail outer-layer minimum widths matching the table above (`2.77`, `1.37`, `1.07`, `0.79`, `0.31`, `0.30 mm`).
8. BGA ball-field clearance `0.09 mm` inside `U1`/`U2`/`U3` courtyards (relaxation #1 above).

---

## 6. Second DDR3 Chip (`U3`)

- **Part & configuration:** `U3` is identical to `U2`: SK hynix `H5TC4G63AFR` (4 Gb, 256M × 16, 512 MB, `rex:JEDEC_DDR3_96BGA`, hand-soldered on `B.Cu`, not on the JLC BOM/CPL). The i.MX6Q MMDC supports 16-, 32-, or 64-bit DDR3; pairing `U2` (lanes 0–1, `D0..D15`) with `U3` (lanes 2–3, `D16..D31`) on shared `CS0` forms a **32-bit, 1 GB** interface using the MMDC's native 2 × x16 configuration (doubling both bandwidth and capacity).
- **Topology:** Fly-by address/command/control/clock (`U1 → U2 → U3`, terminated at far end `R3`/`R6`/`R7` after `U3`), point-to-point data byte lanes (`U1 ↔ U2` for lanes 0–1; `U1 ↔ U3` for lanes 2–3).
- **Schematic changes (`[04] - CPU - DDR3, DDR3 MEM-SchDoc.kicad_sch`):** Added `U3`, ZQ calibration `R290` + `R291` (two JLC-basic `120R` `C25079` in series = 240 Ω 1% to `GND`), `C321`/`C322` (`220n` `C16772` on `+DDR_VREF`), `C323..C332` (10 × `220n` `C16772` on `+1V5_DDR`), and `C333`/`C334` (2 × `22u/25V` `C45783` bulk on `+1V5_DDR`). Wired `U1` balls `DRAM_D16..D31`, `DQS2/3_P/N`, `DQM2/3` (removing their 22 no-connect flags). Sheet `[04]` ERC: **0 errors, 0 warnings**.
- **PCB placement & fan-out (`tools/economy/place_u3.py`):**
  - `U3` placed on `B.Cu` at **`(120.5, 103.0)`**, `rot = 180°` (courtyard `x=[114.05, 126.95]`, `y=[92.20, 113.80]`): **2.50 mm** rework clearance from `U1`, **5.15 mm** from `U2`, **14.20 mm** clear of the reserved south strip (`y > 128, x 60..126`), zero switching inductors underneath (`L4` starts at `y = 117.5`).
  - All 16 new passives (`C321..C334`, `R290`, `R291`) sit on `F.Cu` directly above `U3`'s shadow (`x=[115.0, 126.2], y=[94.2, 110.3]`) in the north/west/east aprons and centre gap so no `U3` dog-bone via column passes through a passive pad.
  - Fan-out placed (0.30/0.40 tented dog-bones, 0 VIP): **82 / 84** `U3` balls (remaining: `P1:GND`, `R1:+1V5_DDR`), **8 / 11** newly-active `U1` inner-row `D16..D31` balls, **26 / 27** new passive plane vias (remaining: `C329.1:+1V5_DDR`), plus `Net-(R290-Pad1)` routed on `F.Cu` and `PWR_1V5_DDR_U3` on `In3`.
- **What remains unrouted:** All 4 DDR3 byte lanes (`D0..D31`, `DQS0..3`, `DQM0..3`), fly-by address/command/clock (`U1 → U2 → U3`), `DRAM1_ZQ` to `U3.L8`, `U3` `+DDR_VREF` ties, plus the non-DDR signals stripped from `In1`/`In4` (`610` total unrouted connections via `kopt check rex.kicad_pcb unrouted`). See [`DDR_ROUTING_GUIDE.md`](../DDR_ROUTING_GUIDE.md) for the updated length groups and skew budgets.

---

## 7. Deviations, Open Items & Next Steps

1. **Deviation — BGA courtyard clearance (`0.09 mm` vs `0.20 mm` Power class):** Documented in §3 above and enforced strictly inside `U1`/`U2`/`U3` courtyards by `rex.kicad_dru`.
2. **Open item — `+DDR_VREF` divider resistance (`R11`/`R12`):** Currently `1k` 1% (`C11702`). With 4 VREF pins across 2 DDR3 chips (`U2` + `U3`), NXP `IMX6DQ6SDLHDG` Table 2-15 specifies ≤ 768 Ω at 1% tolerance (1 kΩ requires 0.5% tolerance). Consider changing `R11`/`R12` to 510 Ω or 680 Ω 1% basic (or 1 kΩ 0.5%) before production.
3. **Open item — Board outline (`100.10 × 100.10 mm`):** Pre-existing outline is 0.10 mm above JLCPCB's 100 × 100 mm 6-layer promotional tier; not changed here to avoid disturbing edge-mounted connectors.
4. **Open item — Live JLC class check for 5 post-snapshot BOM lines:** `C5189958`, `C83423`, `C2835942`, `C5148689`, `C13482` were added after the 2026-11-29 snapshot and were not queried against the live JLCPCB API in this offline session.
5. **Not verified in this job:** Full routing (`610` unrouted connections remain, so `test_ddr_length.py`, `test_rgmii_length.py`, and `test_power_copper.py` fail on open nets until routed); JLCPCB online DFM upload and impedance calculator confirmation; live stock/pricing quote.

**Next steps (routing & fab check):**
```sh
# 1. Route the board (run in nix develop; multi-hour run, not executed in this job):
cd imx6/minimal
kopt route rex.kicad_pcb --config kopt.toml --preset best --out rex.routed.kicad_pcb

# 2. Verify economy gates and DRC/length tests on the routed board:
just economy
just drc
just test
just fab
```
