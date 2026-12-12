#!/usr/bin/env python3
"""Which field-I/O channel lands on which J7 port contact, and which MCU pad drives it.

Both ends of a field channel are free to permute and neither affects what the channel does:

  * the J7 contact -- every port has the same six signal contacts and the same +24 V / GND pair on
    7 / 8 (docs/field-io.md), so which port a group of channels occupies and which contact of that
    port a channel takes is a labelling decision, not a functional one;
  * the MCU pad -- the twelve outputs are twelve pads of GPIO4, the eighteen inputs eighteen more,
    and the sixteen 4-20 mA inputs sixteen ADC-capable pads. Permuting within a group leaves the
    GPIO masks and the ADC capability exactly as they were.

What the permutation buys is copper. A channel's route is MCU ball -> its stage -> its port
contact, and the stages are placed by `gen.board.refine` at the pads they connect, so the ball and
the contact decide the length. Matching them by hand is what the generated board used to do (channel
i on pad i on contact i) and it cost 2 444 mm of ball-to-contact Manhattan distance against the
2 308 mm of the layout below -- 136 mm of copper, 6 % of the subtotal, on nets that are a third
of everything the router has to fit. `tools/channel_map.py` is the search that produced
GROUP_PORTS and prints the table docs/field-io.md publishes; `assign` below does the within-group
matching at import time, so it cannot go stale against the footprints.

Geometry, all of it from the footprints and from the two placement anchors, never from a placed
board (the schematic is generated before the board is):
  * U1 is the 196-ball MAPBGA on F.Cu at gen.board.ANCHORS, turned gen.board.BGA_ROT, so a
    ball's board position is the package centre plus its rotated footprint (x, y). (It was on B.Cu until the
    JLC-economy rework, and this took the y of a flipped footprint, i.e. minus.)
  * J7 is the 12-port block flush on the front edge, so its footprint origin (the peg row) is
    `face_to_peg` behind that edge.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from gen import balls as B, board  # noqa: E402
from gen.footprint import RJ45_2X6, rj45_2x6_pads  # noqa: E402

# Ports of the 12-port block, by what they carry. Ports 1 and 2 stay the two bus ports: they are
# upper-row jacks, they are the two the RS-422 and CAN pairs were specified on, and moving them
# saves nothing (their transceivers are placed, not fixed). The other ten were searched over every
# layout that keeps each group on consecutive ports -- the harness is labelled per port, so a group
# scattered across the block is a wiring error waiting to happen. tools/channel_map.py --search.
#
#   best contiguous   DI 3-5, AI 8-10, DO 11-12   2 288 mm
#   chosen            DI 3-5, AI 7-9,  DO 10-11   2 308 mm   (second best)
#   as generated      DO 3-4, DI 5-7, AI 8-10     2 444 mm
#
# The eighteen digital inputs win the upper row because they are the biggest group. This is the
# layout for U1 on F.Cu at gen.board.BGA_ROT = 180. While U1 was on B.Cu (ball map mirrored in y)
# the best was DI 3-5, DO 8-9, AI 10-12 at 2 257 mm; kept under the new orientation that layout
# costs 2 371 mm, so the two lower-row groups swapped ends: the ADC-capable pads (ADC_PADS) are
# on the package's left-hand columns now, and the 4-20 mA inputs follow them.
#
# Second best rather than best, for 20 mm (0.9 %): it leaves ports 6 and 12 spare, and those two
# are ONE COLUMN of the block -- port 6 sits directly over port 12. An upper and a lower port in
# the same column share one guard lane behind the connector (gen.board.GUARD_LANE), which is what
# sets the floor on how close a protection part can stand to its contact; with the end column
# empty, and the andon stack and the front M3 keep-out beside it, nothing has to queue there.
# Measured on the generated board (tools/path_metric.py, contact to protection part, worst
# channel): DO 26.0 mm against 30.0 for the 2 288 mm layout, AI 33.9 against 36.3.
# Port 6 carried the six 4-20 mA outputs until they were removed (docs/economy-bom.md).
GROUP_PORTS = {"bus": (1, 2), "DI": (3, 4, 5), "AI": (7, 8, 9), "DO": (10, 11)}
SPARE_PORTS = (6, 12)
CONTACTS = 6             # signal contacts per port; 7 and 8 are the common +24 V / GND pair


def _ball_xy():
    """{pad name: (x, y)} of every MCU pad, in board mm, from the ball map and U1's anchor."""
    cx, cy = board.ANCHORS["BGA-196"]
    out = {}
    for r in B.load_balls():
        x, y = B.ball_xy(r["ball"])
        dx, dy = board.rotate_pt(x, y, board.BGA_ROT)
        out[r["name"]] = (cx + dx, cy + dy)
    return out


def _contact_xy():
    """{(port, contact): (x, y)} of J7's 96 signal contacts, in board mm."""
    ox = board.REF_ANCHOR["J7"][0][0]
    oy = board.BOARD_Y - RJ45_2X6["face_to_peg"]
    out = {}
    for num, x, y, _d, _dia, kind in rj45_2x6_pads():
        if kind == "signal":
            out[((num - 1) // 8 + 1, (num - 1) % 8 + 1)] = (ox + x, oy + y)
    return out


BALL_XY = _ball_xy()
CONTACT_XY = _contact_xy()


def slots(group, n):
    """The first `n` signal contacts of `group`'s ports, as [(port, contact)] in reading order.

    Reading order, so a group that does not fill its last port leaves the gap at the end of that
    port rather than a hole in the middle of it: the sixteen 4-20 mA channels fill ports 10 and 11
    and then contacts 1..4 of port 12, and 12/5 and 12/6 are the two that stay unconnected."""
    all_slots = [(p, c) for p in GROUP_PORTS[group] for c in range(1, CONTACTS + 1)]
    assert n <= len(all_slots), (group, n, len(all_slots))
    return all_slots[:n]


def min_cost_assignment(cost):
    """row -> column minimising the total of the square matrix `cost` (Hungarian, O(n^3)).

    The textbook potentials / shortest-augmenting-path form. n is 18 at most here, and an exact
    solver is worth the forty lines: a greedy match on these point sets is not optimal, and the
    generated board has to be reproducible rather than nearly right."""
    n = len(cost)
    INF = float("inf")
    u, v = [0.0] * (n + 1), [0.0] * (n + 1)
    p, way = [0] * (n + 1), [0] * (n + 1)
    for i in range(1, n + 1):
        p[0], j0 = i, 0
        minv, used = [INF] * (n + 1), [False] * (n + 1)
        while True:
            used[j0] = True
            i0, delta, j1 = p[j0], INF, -1
            for j in range(1, n + 1):
                if used[j]:
                    continue
                cur = cost[i0 - 1][j - 1] - u[i0] - v[j]
                if cur < minv[j]:
                    minv[j], way[j] = cur, j0
                if minv[j] < delta:
                    delta, j1 = minv[j], j
            for j in range(n + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while j0:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
    out = [0] * n
    for j in range(1, n + 1):
        out[p[j] - 1] = j - 1
    return out


def assign(group, pads, key=lambda p: p):
    """`pads` reordered so that element i is the pad that belongs on channel i's contact.

    Cost is the Manhattan distance from the pad's ball to the contact, which is the right measure
    here: the escape leaves the package on one axis and runs down the board on the other, and no
    diagonal is available to a track that has to get past 195 other balls. `key` extracts the pad
    name when the caller's list holds tuples (ADC_PADS carries the GPIO and channel names too)."""
    sl = slots(group, len(pads))
    cost = [[abs(BALL_XY[key(p)][0] - CONTACT_XY[s][0]) + abs(BALL_XY[key(p)][1] - CONTACT_XY[s][1])
             for s in sl] for p in pads]
    col = min_cost_assignment(cost)            # pad index -> slot index
    out = [None] * len(pads)
    for i, j in enumerate(col):
        out[j] = pads[i]
    return out


def cost_of(group, pads, key=lambda p: p):
    """Total ball-to-contact Manhattan distance of a group as ordered, mm (the search's objective)."""
    return sum(abs(BALL_XY[key(p)][0] - CONTACT_XY[s][0]) + abs(BALL_XY[key(p)][1] - CONTACT_XY[s][1])
               for p, s in zip(pads, slots(group, len(pads))))
