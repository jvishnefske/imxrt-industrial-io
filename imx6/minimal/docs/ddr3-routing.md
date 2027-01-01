# DDR3 routing status (card t_33f0ecc0)

U1 (i.MX6Q) connects to two x16 DDR3 chips, U2 and U3, all hand-fitted on B.Cu. DQ lanes 0-1 run point to point
to U2 and lanes 2-3 to U3. Address, command and clock are fly-by U1 -> U2 -> U3. That makes 72 DRAM signal nets.
The length rules are IMX6DQ6SDLHDG Rev. 3 Table 3-3 (`tests/test_ddr_length.py`, and `ddr3-imx6.toml` for kopt).

## 1. Escape area cleared (owner decision 2027-01-01)

`tools/place_ddr_escape.py` is the placement step for the escape area. It is deterministic and idempotent, and
`tests/test_ddr_escape.py` checks it. It does three things:

* Moves the approved parts off the dog-bone pockets, to the nearest legal top-side spot. A legal spot has a clear
  courtyard, no via in a pad, the board's hole clearance, and a stub or new via to the part's own net:
  * over U1: C113, C115, C116, C159, C170;
  * over U2: C19, C24, C25, C29, R3, R7.
* Stubs each pad to copper of its own net.
* Keeps C98, C102 and C104 (`+1V2_VDD_ARM_CAP`) in place, although they are approved. With 0 via-in-pad there is
  no legal spot for them within `SLACK_MM` of the VDD_ARM_CAP balls. The rail has 8 ball vias and small In3 areas;
  61 spots are courtyard-legal, but none of them can be connected. Before this change, C102 was fully unconnected
  and C98/C104 each had an unconnected pad.
* Rips the stray copper in the escape area: UART4_TXD/RXD, EN_3V3, I2C1_SCL, WD_OUT_R, RS485_DE, and the F.Cu
  `+1V1_VDDSOC_CAP` / `+1V2_VDD_ARM_CAP` tracks.
* Leaves ENET_REF_CLK where it is, although it is on the owner's list. The only route around the area that kopt
  found was 157 mm. The GPIO_16 -> ENET_REF_CLK loop limit is 25 mm (`test_enet_9_2_onchip_125m_ref`), so the
  reroute was dropped. Its pockets are covered by `test_every_dram_ball_has_a_pocket`.

```sh
cd imx6/minimal && tools/kpy_geo.sh tools/place_ddr_escape.py rex.kicad_pcb --report /tmp/place.json
```

| measure | before (4c26853) | after |
|---|---|---|
| DRAM balls with a dog-bone pocket (router assignment) | U1 40/55, U2 40/50, U3 48/50 | U1 51/54, U2 50/50, U3 50/50 |
| DRAM balls with no usable pocket (non-DRAM copper, `test_every_dram_ball_has_a_pocket`) | 8 | 0 |
| U1 escape max-flow, B.Cu+In2+F.Cu (12 grid pitch/offset runs) | 65-66 / 72 | 67-69 / 72 (one grid artefact: 54) |
| nearest small cap, VDDSOC_CAP / VDD_ARM_CAP (2-6.3 owner rule) | 5.85 / 4.44 mm | 5.87 / 4.44 mm (limits 5.90 / 4.50) |
| KiCad DRC errors (refilled) | 1 | 1 (the same RTC_XTALI width) |

With C98/C102/C104 moved too (an earlier run, in which the placer still allowed own-net vias inside pads), the
results were U1 54/54 pockets assigned and 69-71/72 escape.

The escape max-flow comes from `spikes/ddr-placement/escape_flow.py`, node-capacity grid at the track pitch. It
never reaches 72/72. `DRAM_D15` (U1 AC7, third row, with GND AD7 below it) is starved in every run. DRAM_A2 and
DRAM_D23 are starved next to the kept C102.

EN_3V3 was re-routed around the area (kopt, with temporary keep-outs), and WD_OUT_R, I2C1_SCL and RS485_DE were
partly re-routed. WD_OUT_R, I2C1_SCL, RS485_DE and UART4_RXD/TXD still have an open connection each. Each has an endpoint inside the area (the UART4_TXD ball, R47 and
R69 in U3's courtyard) or on the far side of the U1 -> U2 corridor (U26, R247). They go in after the DRAM nets,
between the DRAM tracks.

## 2. kopt on the DRAM nets (measured, not committed)

Setup: kopt at master plus jvishnefske/kopt#9 (`[route] layers`). Without #9, kopt counts In3 as a routing layer
because it carries power tracks. The repair rounds then dropped the DRAM route to almost nothing (517 -> 512).

```sh
kopt route rex.kicad_pcb --nets @dram_nets.txt --time 25m --out routed.kicad_pcb   # [route] layers = F.Cu, In2.Cu, B.Cu
```

| run | KiCad unrouted (board) | DRAM nets complete | new DRC errors |
|---|---|---|---|
| committed board (after step 1) | 509 | 0 / 72 | - |
| pass 1 (existing DRAM stubs kept) | 468 | 19 / 72 | 0 |
| pass 1 (DRAM copper ripped first) | 466 | 19 / 72 | 0 |
| pass 2 on pass 1 (seed 1) | 452 / 459 | 30 / 72, 25 / 72 | 0 |

Each pass adds fewer nets, so the route is converging well short of 72. The topology is also wrong for DDR3:

* The router connects each net as a tree. On the fly-by nets that leaves long branches. For example, DRAM_A3 is
  28.7 mm to U2 and 97.8 mm to U3, with a 69.8 mm stub.
* Spreads are far beyond the rules. Address/command to U3: 36-75 mm. Lane 0: 22.6 mm. Lane 1: 33.8 mm.
  Table 3-3 allows 0.635 mm.

`kopt tune` can only add length. It cannot remove a 70 mm branch or turn a tree into a fly-by chain. So running
`kopt tune` on these routes would not meet Table 3-3, and no routed DDR board is committed.

## 3. Decision needed (owner)

kopt needs a DDR bus mode before `kopt route` + `kopt tune` can close this:

1. Route each fly-by net as a chain U1 -> U2 -> U3 (pad order), with no branches off the chain.
2. Route each byte lane as a group, same layer and similar paths, so the tuner only trims millimetres.
3. Then tune to `[[length.group]]`.

The alternative is to hand-route the 72 nets in KiCad, using `tools/ddr_lenrpt.py` and
`kopt check rex.kicad_pcb length` for the lengths. The max-flow result (69-71/72 escape) says to expect one or two
nets (DRAM_D15 first) to need a local rework of the escape: an In3 signal patch under U1's DRAM corner, or a
different pocket choice.

Second decision: what to do with C98, C102 and C104 (VDD_ARM_CAP, 220 nF). The options, roughly in order of
preference:

* allow them more than 3 mm farther from the balls, tied to the In3 area by their own via;
* DNP them, since the rail keeps C100, C105, C103, C97 and C99 plus the bulk caps;
* allow a via-in-pad exception for them.

Each option frees DRAM_A2 and DRAM_D23 and raises the U1 escape from 67-69 to 69-71/72.

## 4. Not done in this change

* Power routing (`tools/route_power.py` / `kopt power`). Before this change 13 `test_power_copper` rails already
  failed; that is independent of the DDR work.
* `test_ddr_length` stays red: no DRAM net is complete on the committed board.
