#!/usr/bin/env python3
"""The search behind design/fieldmap.GROUP_PORTS, and the port table docs/field-io.md publishes.

A field channel's copper runs MCU ball -> its stage -> its J7 port contact, and both ends are free
to permute without changing what the channel does (design/fieldmap.py says why). This is the search
over the first end: which ports each group of channels occupies. The second end -- the pad a channel
takes inside its group -- is solved exactly at import time by `fieldmap.assign`.

    channel_map.py                 the chosen layout, per group, as a table
    channel_map.py --search        every contiguous layout, best first, with the cost of each
    channel_map.py --ports         the port map (what docs/field-io.md "Port allocation" prints)

Objective: total ball-to-contact Manhattan distance, summed over every channel of the four groups
that have an MCU pad each (DO, DI, AI, AO). The 4-20 mA outputs are in it now: their MCU end is a
FlexPWM pad again (rt1062_core.AO_PWM); while they were a DAC on the I2C bus it was not a pad.

Ports 1 and 2 are held for the two bus ports (RS-422 A/B and CAN 1/2) and are not searched: they
are upper-row jacks, they are what docs/field-io.md specifies, and their transceivers are placed
rather than fixed, so moving them saves nothing.

Every candidate keeps each group on CONSECUTIVE ports. The field harness is labelled per port, so
a group scattered across the block is a wiring error waiting to happen. (Measured while U1 was on
B.Cu, the unconstrained optimum was 2 233 mm against 2 257 mm for the best contiguous layout --
25 mm, 1 % of the subtotal, for a connector map no one can read. Not re-measured since.)
"""
import argparse
import itertools
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "design"))
import fieldmap  # noqa: E402
import rt1062_core as rc  # noqa: E402

# The pad sets, in their natural (index) order -- i.e. before `fieldmap.assign` permutes them.
NATURAL = {
    "DO": [f"GPIO_EMC_{i:02d}" for i in range(11)] + ["GPIO_EMC_13"],
    "DI": [f"GPIO_EMC_{i}" for i in range(14, 32)],
    "AI": [f"GPIO_AD_B1_{i:02d}" for i in range(16)],
    "AO": list(rc.AO_PWM),
}
SIZE = {"DO": rc.N_DO, "DI": rc.N_DI, "AI": rc.N_AI, "AO": rc.N_AO}
BUS_PORTS = (1, 2)
NPORTS = 12
# The layout the generated board had before this search: groups in the brief's priority order,
# starting at port 3 and running through the block.
AS_GENERATED = {"DO": (3, 4), "DI": (5, 6, 7), "AI": (8, 9, 10), "AO": (11,)}


def cost(group, ports, pads=None, assign=True):
    """Total ball-to-contact Manhattan distance of `group` on `ports`, mm.

    `assign=True` solves the pad-to-contact matching exactly (what the board does); `assign=False`
    keeps the natural index order (what it did before)."""
    pads = pads or NATURAL[group][:SIZE[group]]
    saved = fieldmap.GROUP_PORTS.get(group)
    fieldmap.GROUP_PORTS[group] = tuple(ports)
    try:
        if assign:
            pads = fieldmap.assign(group, pads)
        return fieldmap.cost_of(group, pads)
    finally:
        if saved is None:
            del fieldmap.GROUP_PORTS[group]
        else:
            fieldmap.GROUP_PORTS[group] = saved


def runs(n, avail):
    """Every run of `n` consecutive ports inside `avail`."""
    return [tuple(range(s, s + n)) for s in range(3, NPORTS - n + 2)
            if all(p in avail for p in range(s, s + n))]


def search(assign=True):
    """[(cost, {group: ports})] over every contiguous layout, best first."""
    need = {g: -(-SIZE[g] // fieldmap.CONTACTS) for g in ("DO", "DI", "AI", "AO")}
    free = set(range(3, NPORTS + 1))
    # cost(group, ports) does not depend on the other groups, so cache it per (group, ports)
    c = {(g, p): cost(g, p, assign=assign) for g in ("DO", "DI", "AI", "AO")
         for p in runs(need[g], free)}
    out = []
    for do in runs(need["DO"], free):
        f1 = free - set(do)
        for di in runs(need["DI"], f1):
            f2 = f1 - set(di)
            for ai in runs(need["AI"], f2):
                f3 = f2 - set(ai)
                for ao in runs(need["AO"], f3):
                    tot = c[("DO", do)] + c[("DI", di)] + c[("AI", ai)] + c[("AO", ao)]
                    out.append((tot, {"DO": do, "DI": di, "AI": ai, "AO": ao}))
    out.sort(key=lambda t: (round(t[0], 6), sorted(t[1].items())))
    return out


def port_table():
    lines = ["| port | row | carries | contacts 1..6 |", "|---|---|---|---|"]
    fn = {}
    for g, fmt in (("DO", "DO{}"), ("DI", "DI{}"), ("AI", "AI{}"), ("AO", "AO{}")):
        for ch, (p, cn) in enumerate(fieldmap.slots(g, SIZE[g])):
            fn.setdefault(p, {})[cn] = fmt.format(ch)
    fn[1] = {1: "TXA_P", 2: "TXA_N", 3: "RXA_P", 4: "CAN1_H", 5: "CAN1_L", 6: "RXA_N"}
    fn[2] = {1: "TXB_P", 2: "TXB_N", 3: "RXB_P", 4: "CAN2_H", 5: "CAN2_L", 6: "RXB_N"}
    what = {p: g for g, ps in fieldmap.GROUP_PORTS.items() for p in ps}
    for p in range(1, NPORTS + 1):
        row = "upper" if p <= 6 else "lower"
        got = fn.get(p, {})
        cells = ", ".join(got.get(c, "-") for c in range(1, fieldmap.CONTACTS + 1))
        lines.append(f"| {p} | {row} | {what.get(p, 'spare')} | {cells} |")
    return "\n".join(lines)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--search", action="store_true", help="every contiguous layout, best first")
    ap.add_argument("--ports", action="store_true", help="the port map as a markdown table")
    ap.add_argument("--top", type=int, default=10)
    a = ap.parse_args()
    if a.ports:
        print(port_table())
        raise SystemExit
    if a.search:
        res = search()
        print(f"{len(res)} contiguous layouts; best {a.top} (bus on ports {BUS_PORTS}):")
        for tot, lay in res[:a.top]:
            print(f"  {tot:8.1f} mm  " + "  ".join(f"{g}{lay[g]}" for g in ("DO", "DI", "AI", "AO")))
        print()
    chosen = {g: tuple(p) for g, p in fieldmap.GROUP_PORTS.items() if g != "bus"}
    print(f"{'layout':<44}{'DO':>9}{'DI':>9}{'AI':>9}{'AO':>9}{'total':>10}")
    for name, lay, asg in (("as generated, channel i on pad i", AS_GENERATED, False),
                           ("as generated ports, pads assigned", AS_GENERATED, True),
                           ("chosen (design/fieldmap.GROUP_PORTS)", chosen, True)):
        cs = [cost(g, lay[g], assign=asg) for g in ("DO", "DI", "AI", "AO")]
        print(f"{name:<44}" + "".join(f"{c:9.1f}" for c in cs) + f"{sum(cs):10.1f}")
    print("\nports: " + "  ".join(f"{g} {tuple(p)}" for g, p in fieldmap.GROUP_PORTS.items())
          + f"  spare {fieldmap.SPARE_PORTS}")
