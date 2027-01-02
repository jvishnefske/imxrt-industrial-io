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
* Leaves C98, C102 and C104 (`+1V2_VDD_ARM_CAP`) to kopt, although they are approved. With 0 via-in-pad this
  tool finds no legal spot for them within `SLACK_MM` of the VDD_ARM_CAP balls: 61 spots are courtyard-legal, but
  none of them can be connected. `kopt place --decap` places them afterwards (section 1a).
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

The numbers in this table are from before section 1a (C98 and C102 still on the pockets).

The escape max-flow comes from `spikes/ddr-placement/escape_flow.py`, node-capacity grid at the track pitch. It
never reaches 72/72. `DRAM_D15` (U1 AC7, third row, with GND AD7 below it) is starved in every run. DRAM_A2 and
DRAM_D23 are starved next to the kept C102.

EN_3V3 was re-routed around the area (kopt, with temporary keep-outs), and WD_OUT_R, I2C1_SCL and RS485_DE were
partly re-routed. WD_OUT_R, I2C1_SCL, RS485_DE and UART4_RXD/TXD still have an open connection each. Each has an endpoint inside the area (the UART4_TXD ball, R47 and
R69 in U3's courtyard) or on the far side of the U1 -> U2 corridor (U26, R247). They go in after the DRAM nets,
between the DRAM tracks.

## 1a. C98 / C102 / C104 placed by kopt (owner decision 2027-01-01, "all to kopt")

`kopt place --decap` (jvishnefske/kopt#14, `kopt.toml [decap]`) moves a named decap to the nearest legal top-side
spot that is clear of the DRAM dog-bone pockets and keeps the rail pad within `max_loop` of a VDD_ARM_CAP ball. Each
pad gets a 0.20 mm stub to own-net copper or to a new 0.40/0.30 through via into the In3 area. No via hole is
closer than 0.10 mm to a pad. `max_loop = 10` is the owner's first option: farther from the balls, tied to the
plane by an own via.

```sh
kopt place rex.kicad_pcb --decap --out /tmp/out.kicad_pcb --work /tmp/work     # on a copy
tools/kpy_geo.sh tools/apply_kopt_edits.py rex.kicad_pcb /tmp/work/edits.json  # moves, rips, stubs, vias only
```

kopt's output board has every zone refilled (a 35 000 line diff), so `tools/apply_kopt_edits.py` applies the same
edits to the committed board instead. The edit is kept in `tools/kopt/decap.edits.json`, and
`tests/test_ddr_escape.py` holds the result.

| part | before | after | pad to nearest VDD_ARM_CAP ball |
|---|---|---|---|
| C98 | (106.50, 104.75) | (106.50, 104.50), 2 new vias | 5.43 -> 5.29 mm |
| C102 | (103.25, 106.00) | (110.50, 102.00), 1 new via, GND stub to existing copper | 4.55 -> 8.43 mm |
| C104 | (102.50, 107.50) | not moved: no legal spot within 10 mm | 5.91 mm |

KiCad gate of the kopt run: 0 new DRC violations, unrouted 510 -> 508. C100 is still the nearest small cap of the
rail (4.44 mm, 2-6.3). C104 stays on its pockets. `test_every_dram_ball_has_a_pocket` passes with it there.

A first kopt run put C102 on two existing vias of its own nets. The board test `test_no_via_in_moved_pads` caught
that, and kopt#14 now refuses such a spot.

## 2. kopt on the DRAM nets (measured, not committed)

### 2a. Tree router (kopt master plus kopt#9)

Without kopt#9 (`[route] layers`), kopt counts In3 as a routing layer because it carries power tracks. The repair
rounds then dropped the DRAM route to almost nothing (517 -> 512).

```sh
kopt route rex.kicad_pcb --nets @dram_nets.txt --time 25m --out routed.kicad_pcb   # [route] layers = F.Cu, In2.Cu, B.Cu
```

| run | KiCad unrouted (board) | DRAM nets complete | new DRC errors |
|---|---|---|---|
| committed board (after step 1) | 509 | 0 / 72 | - |
| pass 1 (existing DRAM stubs kept) | 468 | 19 / 72 | 0 |
| pass 1 (DRAM copper ripped first) | 466 | 19 / 72 | 0 |
| pass 2 on pass 1 (seed 1) | 452 / 459 | 30 / 72, 25 / 72 | 0 |

The router connects each net as a tree. DRAM_A3 was 28.7 mm to U2 and 97.8 mm to U3, with a 69.8 mm stub.

### 2b. Bus router (`kopt route --bus`, kopt#12) on the board of section 1a

`kopt.toml [[bus]]` routes address, command, control and clock as fly-by chains U1 -> U2 -> U3 (stub limit 1 mm)
and the byte lanes point to point, on F.Cu, In2.Cu and B.Cu.

```sh
kopt route rex.kicad_pcb --bus --preset noop --nets @tools/kopt/dram_nets.txt --budget 4e9 --time 45m --seed N --out routed.kicad_pcb
kopt check routed.kicad_pcb length
```

The counts are from `kopt check length` (71 nets in the length groups; DRAM_RESET_B is in none).

| run | KiCad unrouted | DRAM nets complete | fly-by complete | lanes complete | new DRC errors |
|---|---|---|---|---|---|
| board of section 1a | 508 | 0 / 71 | 0 / 27 | 0 / 44 | - |
| seed 0 | 448 | 45 / 71 | 13 / 27 | 32 / 44 | 0 |
| seed 1 | 451 | 42 / 71 | 13 / 27 | 29 / 44 | 0 |
| earlier placement (C104 moved too, C102 on vias), seeds 0 / 1 | 449 / 447 | 46 / 71, 44 / 71 | 15, 13 / 27 | 31, 31 / 44 | 0 |
| second pass on that seed 0 result | 446 | 44 / 71 | 15 / 27 | 29 / 44 | 0 |
| In3 added to the bus layers (zoo run, before 1a) | - | 56 / 72 | 20 / 28 | 36 / 44 | not gated |

What this shows:

* The fly-by nets that complete are chains now, not trees.
* The route stops at 42-46 nets, the same plateau as the earlier Python router (45 / 72). A second pass does not
  add nets.
* Different nets fail with each seed (DRAM_D15 routes in seed 0). In an earlier run, each of the 27 failing nets
  routed when it was alone on the board. So the limit is shared channel capacity between U1, U2 and U3, not a
  single starved ball.
* The nets that do complete take long detours: address to U3 is 65-91 mm and lane 3 to U3 is 27-67 mm, with U3
  about 20 mm from U1. Spreads are 6-40 mm against the 0.635 mm rule.
* The trial config lets the byte lanes use In2 as well as F.Cu and B.Cu. `DDR_ROUTING_GUIDE.md` wants lanes and
  clock on the outer layers only, so a compliant route has less room than these runs had.
* With In3 as a fourth signal layer the count rises to 56, still short of 72. `rex.kicad_dru` forbids signals on
  In3, so the gated CLI run drops those tracks again.

`kopt tune --shorten` (kopt#13) was run on a bus-routed copy. It shortened some members (DRAM_D24 55.3 -> 39.3 mm)
and left the incomplete fly-by nets alone. 0 of 25 length rules pass, because every group still has unrouted
members. No routed DDR board is committed: a partial route would have to be ripped again.

## 3. Decision needed (owner)

kopt now has the bus mode, two-way tuning and the decap placement this section asked for. The DDR3 route still
does not close on this stackup. On three signal layers, with 0.40/0.30 through vias and no via-in-pad, 26-30 of the
72 nets find no path. The options, each a design-rule or stackup change:

1. More signal layers under the DDR area. Making In3 a signal layer there gives 56 / 72 (measured). An 8-layer
   stackup with two more signal layers is the likely fix. It leaves JLC's 6-layer price tier.
2. Smaller fan-out geometry or via-in-pad for U1/U2/U3 (more tracks per channel). Both were rejected before for
   cost.
3. Move U2/U3 to open the U1 -> U2 -> U3 corridor. The placement spike measured 34-54 / 72 with such moves.
4. A channel-planning bus router in kopt (assign each net a layer and a track slot before routing). This is new
   router work. The 56 / 72 result with a fourth layer says it would not reach 72 on three layers by itself.

Second decision: C104 (VDD_ARM_CAP, 220 nF) has no legal spot within 10 mm of the balls. Options: DNP it (the rail
keeps C98, C100, C102, C103, C105, C97, C99 and the bulk caps), allow a via-in-pad for it, or allow more than 10 mm.

## 4. Not done in this change

* Power routing (`tools/route_power.py` / `kopt power`). Before this change 13 `test_power_copper` rails already
  failed; that is independent of the DDR work.
* `test_ddr_length` stays red: no DRAM net is complete on the committed board.
* ENET_REF_CLK is not rerouted: its pockets are still inside the DRAM corner, and the 25 mm loop limit holds only
  on the existing route.
* WD_OUT_R, I2C1_SCL, RS485_DE and UART4_RXD/TXD keep one open connection each. They go in after the DRAM nets.
