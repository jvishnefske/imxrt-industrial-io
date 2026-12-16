# imx8nano — the **i.MX RT1062** industrial rack I/O controller

## Repository layout

* `imx6/` is the i.MX6Q board (the "Rex" port: reduced i.MX6, DDR3, KSZ9893 switch). It lives here since the
  RT1062 board and it share the JLCPCB-economy rules. Source: `jvishnefske/imx6-industrial-sbc`, branch
  `minimal-board`; its history stays in that repository (this tree is a snapshot, so the history stays linear).
* the rest of this repository is the i.MX RT1062 board (`design/`, `tools/`, `kicad/`, `docs/`).


Reproducible KiCad 8/9 project tooling and a generated schematic/PCB for an industrial rack I/O
controller built on the NXP **MIMXRT1062CVL5B** (i.MX RT1062, Cortex-M7 528 MHz, MAPBGA-196,
10 x 10 mm, 0.65 mm pitch, LCSC **C2990557**).

> **The i.MX 8M Nano variant is deprecated.** The RT1062 board on `main` is the product. The Nano
> work is kept for reference only, archived on branches **`industrial-io`** (the 12-port field-I/O
> rebuild on the Nano) and **`pcb`** (the Nano board before that rework). Neither is maintained;
> nothing should be ported *to* them.

The repository, the design script and the KiCad files are still called `imx8nano`: the board started
as an i.MX 8M Nano (tag `imx8mn-100x100-v1`), was forked onto a microcontroller, and the 12-port
field-I/O rebuild was replayed on top. The names were kept so that the fork and the field-I/O
rework could combine without a rename conflict — see **design.md** "Naming".

The board is a **rack I/O controller**: powered from a DIN 41612 C/2 backplane at 24 V, with **one
12-port RJ45 field block** (Glgnet 45048-99M111, C2942265) carrying **52 channels and two buses on 11 of its
12 ports** (64 signal contacts; port 7 is spare) — 2 × RS-422 full duplex, 2 × CAN on native
FlexCAN, 12 discrete outputs, 18 discrete inputs, 16 × 4-20 mA in on the on-chip ADCs and 6 × 4-20 mA
out (FlexPWM setpoint, LM2904 on an 8.6 V CJ431 rail, docs/field-io.md "4-20 mA outputs") — plus an
andon LED stack, microSD, USB-C, a Qwiic connector and a single-sided load: everything on F.Cu, the BGA included, its decoupling in a band around
the package and its balls on a generated dog-bone fan-out of 0.40 / 0.20 mm through vias. 46 unique
BOM lines, 513 footprints, 372 nets, 84.3 % of a 100 × 100 mm outline.

**Ethernet: a PHY and no port.** The KSZ8081RNBCA, its straps and the whole RMII + MDIO bus are on
the card, but the HR911130A magjack is not: the MDI pairs, the two centre taps and the PHY's two LED
outputs end on unpopulated DNP pads (TP1…TP8). There is **no usable ENET link on this build** — no
magnetics, no Bob-Smith network, no impedance work done on the pair stubs. Where Ethernet leaves the
board is deliberately still open.

**Debug: a Tag-Connect footprint and DNP pads, not a connector.** SWD comes out on J5, a Tag-Connect
TC2050-IDC-NL pogo footprint (copper only, no BOM line). VREF is **3.3 V** (`NVCC_GPIO`; the
i.MX 8M Nano's was 1.8 V). No SWO. The LPUART1 console is on test pads TP16 (TX) and TP17 (RX), with
GND on TP15 and 3V3 on TP9; the JST-SH console header is gone. Flashing is unchanged: ROM serial
downloader over USB-C. J4 is now a Qwiic / STEMMA QT connector (I2C on LPI2C1). See
[docs/field-io.md](docs/field-io.md) "Debug and console access".

**The backplane header overhangs the card edge.** J6 is placed on its card-edge datum per FCI
drawing C-8609-2003 rev G, so 7.44 mm of its 11.1 mm housing hangs off the rear edge and only the
flanges and tail field land on the laminate — see **docs/backplane.md** "Placement datum". See **docs/requirements.md**, **docs/rt1062-pinmap.md**, **docs/hdg-verification.md**,
**docs/backplane.md**, **docs/field-io.md** and **docs/stackup.md**. The schematic and PCB are
generated; the PCB carries U1's fan-out and is otherwise unrouted.

## Environment
```
nix develop --extra-experimental-features 'nix-command flakes'   # harmless "unknown setting" warnings may print
nix develop --extra-experimental-features 'nix-command flakes' -c just check
```
Provides `kicad-cli` (nixpkgs KiCad, currently 10.0.x; reads/writes 8/9-era formats, generated files
use KiCad 9 format versions), python3 with `pytest` and `sexpdata`, and poppler (`pdftotext`).
Notes: nixpkgs KiCad exposes no `pcbnew` Python module in this shell, so the generators write
s-expressions directly (`tools/gen/sexp.py`) and do not need it. `easyeda2kicad` is not in nixpkgs:
`pipx install easyeda2kicad` for LCSC footprints.

## Layout
* `data/rt1062_balls.csv` 196-ball map, parsed from NXP IMXRT1060CEC Tables 82/83 and cross-checked
  ball-by-ball against the EasyEDA/LCSC symbol for C2990557 — see `docs/pin-data.md`
* `data/rt1062_pinmux.csv` 984 ALT functions for 125 pads, from NXP's MCUXpresso SDK `fsl_iomuxc.h`
* `design/rt1062_core.py` the processor core: MCU, rails, clocks, boot straps, SWD, FlexSPI flash,
  microSD, USB device, Ethernet PHY — and `PINMAP`, the pin map everything else is checked against
* `design/imx8nano.py` the board: BOM table, part helpers, then the backplane, 24 V input, andon and
  field-I/O sections
* `tools/gen/` generators: `symbol.py` (multi-unit .kicad_sym by function group), `footprint.py`
  (BGA .kicad_mod), `schematic.py` (flat .kicad_sch from `Design`/`Part` Python objects, nets by
  labels), `board.py` (6-layer .kicad_pcb with stackup, outline, netclasses, a first-fit placement,
  the plane zones -- In1/In4 GND, In3 +3V3, docs/stackup.md "Plane roles and zones" -- and the custom
  rules `dru_text`), `fanout.py` (U1's dog-bone fan-out and its max-flow escape check, docs/stackup.md
  "BGA fan-out"), `kicli.py` (ERC / BOM / netlist via kicad-cli), `bom.py`, `pinparse.py`
* `data/u1_fanout.csv` the cached fan-out plan (`python -m gen fanout` / `just fanout`, a ~30 s seeded
  search); `gen.fanout.load` refuses it once the nets no longer match
* `kicad/imx8nano.kicad_dru` generated custom rules: 0.10 mm clearance inside U1's courtyard, 0.2 mm
  plane clearance everywhere else (`gen.board.dru_text`)
* `tools/via_policy.py` fails on any non-through via, any via under 0.40 / 0.20 mm and any via centre
  inside a pad (the owner's 0.40 / 0.20 via, JLC's small-via option -- docs/stackup.md "Vias")
* `tools/gen/padvia.py` vias beside pads, never in them: the plane-pad vias of the generated board and
  `tools/via_out_of_pad.py`, which moves any via the router dropped into a pad back out (route.sh step 5b)
* `tools/rt1062_pinmux.py` re-extracts `data/rt1062_pinmux.csv` from the SDK header
* `tools/pinmap_doc.py` regenerates `docs/rt1062-pinmap.md` (`just pinmap`; `tests/test_docs.py`
  fails if it is stale)
* `tools/area_budget.py` measures the F.Cu area budget off the generated board (`just area`); it is
  what docs/field-io.md "What fits in 100 x 100" publishes and what decides the port count
* `tools/bom_unique.py` fails if unique (value, footprint, LCSC) lines exceed `bom/budget.txt`
* `tools/imx6_parts.py` re-extracts `data/imx6_parts.csv`, the imx6 reference design's JLC-basic part
  set that `tests/test_parts_from_imx6.py` gates every commodity BOM line against
* `tools/examples/demo.py` end-to-end sample into `build/demo/`
* `tools/check.sh` pytest + BOM budget + ERC + PCB + DRC summary (the pre-push gate)
* `kicad/kopt.toml` router config for `kopt` (empty `bottom_allow`: nothing on the bottom; the
  `U1-fanout` region with the 0.40 / 0.20 via and 0.10 mm clearance; through vias only; `[place]` /
  `[spread]` movable and frozen refs; netclass rules)

## Usage
```
export PYTHONPATH=$PWD/tools
python -m gen sym   -o build/mimxrt1062.kicad_sym
python -m gen mod   -o build/imx8nano.pretty/BGA-196_10x10mm_P0.65mm.kicad_mod [--pad 0.31] [--smd-mask]
python -m gen erc   some.kicad_sch --ignore pin_not_connected
python -m gen bom   some.kicad_sch
python tools/bom_unique.py some.kicad_sch   # or a kicad-cli BOM csv
tools/check.sh
```
Footprint note: the default is **NSMD** — 0.31 mm copper, no extra mask margin: the largest land that
keeps 0.10 mm to a 0.40 mm via on the site between four balls (0.1046; 0.32 would leave 0.0996 —
docs/stackup.md "BGA fan-out"). `--smd-mask` gives a
solder-mask-defined pad (0.36 mm copper under a 0.31 mm opening). The ball diameter is in the
datasheet's package *drawing*, which `pdftotext` cannot read, so the 0.30 mm ball the land is sized
from is the usual convention for a 0.65 mm-pitch MAPBGA rather than a datasheet number —
`docs/pin-data.md` gap 1.

## Fabrication
```
nix develop -c just fab                                  # from kicad/imx8nano.routed.kicad_pcb (*)
nix develop -c just fab kicad/imx8nano.kicad_pcb         # the unrouted generated board
nix develop -c just fab kicad/imx8nano.routed.kicad_pcb true   # strict: fail if any connection is unrouted
```
(`just` recipe parameters are positional: `just fab <board> <strict>`; `just fab strict=true` would
pass the string `strict=true` as the board.)
(*) **There is no routed board on this branch at the moment.** The JLC-basic rework
(docs/economy-bom.md) and then the single-sided load changed the netlist and the placement, so the
old routed board was removed rather than left stale; run `nix develop -c just kopt` first (about 2 h; it is `tools/route.sh`, and
`just kopt --quick --no-check` is a shorter smoke run), or pass `board=kicad/imx8nano.kicad_pcb`.
The router is found as `$KOPT`, then `kopt` on PATH, then a build at `../kopt/result/bin/kopt`.

`tools/fab.py` writes a JLCPCB-ready package into `fab/` (gitignored): `imx8nano-gerbers.zip`
(13 gerbers + PTH/NPTH Excellon drills — upload this zip to the JLC order form),
`imx8nano-bom.csv` and `imx8nano-cpl.csv` (upload to the SMT-assembly step), and `MANIFEST.txt`
(sha256s, counts, DRC summary and the order settings: 6 layers, 100 × 100 mm, JLC06161H-3313
impedance stackup, ENIG). `imx8nano-bom-manual.csv` holds the two hand-assembled connectors
(J6 DIN 41612, J7 RJ45 block — both overhang the board edge), which are kept out of the JLC
BOM/CPL. **Every part is on the top side, U1 included, so order single-sided Economic PCBA**: one
reflow, no hand-placed BGA (docs/stackup.md "Single-sided load"; `tools/fab.py` refuses to write a
CPL row for a JLC-assembled part that is not on top). Vias are 0.40 / 0.20 mm plain through vias (a JLC surcharge option, accepted),
JLCPCB's smallest without a surcharge, and there is no via-in-pad. DRC errors fail the run; open connections only warn (and are recorded in the manifest) unless
`strict=true`. CPL rotations follow
`tools/jlc_rotations.csv`; packages without a rule are printed — check them in JLC's pre-order
3D preview, along with everything JLC's own DFM check flags (it cannot be run from here).

### What stands between this card and JLCPCB Economic PCBA

* **Placement side: no longer a blocker.** Nothing is on B.Cu
  (`tests/test_pcb.py::test_every_part_is_on_the_top_side`).
* **Board conditions: met as generated.** 6 layers, 1.6 mm, JLC06161H-3313, 100 × 100 mm, 0402 the
  smallest part, BGA pitch 0.65 mm.
* **Extended lines: 7 SMT** (the 46 BOM lines are 32 basic, 5 preferred and 9 extended), $3.07 each = $21.49 per order on Economic — the MIMXRT1062CVL5B
  (C2990557), KSZ8081RNBCA (C89763), the 24 MHz crystal (C70590), USB-C (C165948), microSD
  (C585350), the Qwiic connector SM04B-SRSS-TB (C160404, added at the owner's request) and the
  FNR6045S100MT inductor (C168076). It was 10. The two through-hole connectors
  (C464622, C2942265) are extended too and are hand-fitted.
* **Routing: not done.** The board is unrouted; `tools/route.sh` (about 2 h) has not been run on
  the single-sided placement, and the double-sided board it was last run on did not reach zero open
  connections (design.md item 37b).
* **JLC's own DFM check** cannot be run from here.

## Release
`.github/workflows/release.yml` runs on a pushed `v*` tag (a published release) or by hand
(`gh workflow run release.yml`, a **draft** `dev-<run>-<sha>` release plus a workflow artifact).
`nix develop -c just release <tag>` builds the same package locally into `dist/`. Assets are
numbered in priority order, the ones a browser opens straight from the link first:
`01-03` 3D renders (PNG), `04-05` top/bottom layer SVGs, `06` schematic PDF, `07` pin map (Markdown),
`08-10` BOM / CPL / hand-assembly BOM (CSV), `11` DRC report (JSON), `12` MANIFEST, `13` the JLCPCB
gerbers zip.

**The gerbers zip (and MANIFEST) are attached only when `tools/fab.py --strict true` passes**: zero
DRC errors and zero unconnected (unrouted) items. Otherwise the release is still produced, its title
and body say `⚠️ review only` with the counts, it is marked a prerelease, and the zip is withheld
(BOM/CPL still ship when there are no DRC errors: they come from the schematic and the placement,
not the routing). With DRC errors the BOM/CPL are withheld too. There is no routed board committed
yet, so today's releases are review-only until `just kopt` produces one.
