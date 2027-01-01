# Spike: does relaxing U1/U2/U3 placement make the DDR3 fly-by routable? (card t_33f0ecc0, option b)

Throwaway experiment, 2027-01-01. Base board: `rex.kicad_pcb` at f3e430f (HEAD 24b24d5). Router: `tools/route_ddr3.py`
(copied to `route_spike.py` with three env knobs: `ONLY_U2=1` routes U1->U2 only, `RR=` rip-up rounds, `MAXVIC=`
victim limit). Routed count = best "routed=N/72" over the run (strict pass + rip-up rounds), no length tuning.

## Finding 0: the router was slow only because numba was missing
`kpy_geo.sh` has no numba. With `numba 0.67` + `llvmlite 0.49` from the nix store added to PYTHONPATH (`kpy.sh` here) a
full 20-round run takes 30-60 s instead of 130-450 s **per round**. Results are the same as before (plateau at ~53).

## Finding 1: moving U2/U3 does not move the plateau
`move_cluster.py` moves a DRAM rigidly with its shadow passives, its fan-out vias/stubs and its `+1V5_DDR` In3 zone, then
rips the foreign copper at the destination.

| run | placement | foreign nets ripped | top-side courtyard clashes | routed /72 |
|---|---|---|---|---|
| P0 | current (U2 south rot 90, U3 east rot 180) | 0 | 0 | **53** |
| P3 | U3 in line east of U2 (126.6, 121.5) rot 90 | 9 | 15 (L4 etc.) | 54 |
| P5 | U2 3 mm further south + U3 east in line (127, 121.5) | 16 | 24 | 54 |
| P1 | U2 3 mm further south (103, 128.4) | 9 | 9 | 50 |
| P4 | U3 at current spot, rot 0 (data half south) | 10 | 4 | 45 |
| P2 | U3 in line west of U2 (79.4, 121.5) rot 270 | 10 | 16 (L2, U11) | 41 |
| P2b | same, rot 90 | 8 | 17 | 34 |
| ONLY_U2 | current, U3 nets skipped (U1->U2 only) | - | - | 46/50 |

Every in-line position for U3 lands on a power stage (west: L2/U11/U24 of the 1V375/3V3 bucks; east: L4 and the
B.Cu pours of the 2V5/1V5 bucks), and none routes more than one extra net. U1->U2 alone does not route either.

## Finding 2: the binding constraint is U1's DRAM escape, not U2/U3
`pockets.py`: 27 DRAM balls have no usable dog-bone pocket (U1 15/55, U2 10/50, U3 2/50). Blockers: top-side decaps
over the ball fields (U1: C98 C102 C104 C113 C115 C116 C159 C170; U2: C19 C24 C25 C29, R3, R7), F.Cu
`+1V1_VDDSOC_CAP` tracks, and stray foreign tracks in the fields (UART4_TXD/RXD, ENET_REF_CLK, EN_3V3, I2C1_SCL,
WD_OUT_R, RS485_DE).

`escape_flow.py`: max-flow (node capacity 1, grid at track pitch 0.16-0.20 mm, 0.076 track + 0.09 clearance) from the 72
U1 DRAM balls (ball + its dog-bone) to a ring just outside U1's courtyard, on B.Cu + In2 (+F.Cu):

| board | max nets that can leave U1 (6 grid pitches/offsets) |
|---|---|
| current | 59-68 / 72 (never 72) |
| blockers removed (U6b) | 54-71 / 72 (never 72) |

So on the current board **at most ~66 of 72 DRAM nets can physically escape U1**, whatever U2/U3 do. Removing the
blockers raises the bound to ~71 (still not provably 72, and the sink ring ignores congestion beyond it).

## Finding 3: with the blockers removed the router still stalls at 59-61
Upper-bound runs (`clear_fields.py`: blocking parts deleted, stray tracks ripped): all dog-bones assign (U1 53/53, U2
50/50), routed 55-61/72 (U6a-e, U7*, U8*). 80 rip-up rounds or a victim limit of 20-40 do not help (fixed point after ~16
rounds); ripping *all* foreign copper in the DDR region makes it worse (56, 54): the sequential A* + limited rip-up is
order-bound, not capacity-bound, at that point.

## Verdict: INVALIDATED (option b alone)
Placement of U2/U3 is not what limits the DDR3 route. The limits are (1) U1's escape capacity with the present
top-side decaps and stray tracks (<=66/72 by max-flow), and (2) the router, which stalls at 59-61 even when escape is
freed. Length matching was never reached (pre-tune spreads 20-90 mm vs the 0.635 mm budget).

## Next decision (owner)
1. Free the DRAM ball fields: move U1's DRAM-corner decaps and U2's C19/C24/C25/C29/R3/R7 off the pockets and
   reroute the stray nets (kopt). Needed in every option; raises escape bound 66 -> ~71 and the router 53 -> 59-61.
2. Then close the last ~11 nets + length tuning by one of: (c) hand-route DDR3 in KiCad, tools for length report;
   (a) give the U1 DRAM corner a third escape layer (local In3 signal area or 8 layers); or a router rewrite
   (true negotiated congestion over all 72 nets with bus ordering; unverified that it converges).

Files: `move_cluster.py`, `clear_fields.py`, `pockets.py`, `escape_flow.py`, `run_cand.sh`, `run_clear.sh`.
