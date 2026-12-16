# SWO and TDI on the J5 pogo footprint: what the RT1062 offers

J5 pad 6 (SWO / TDO) and pad 8 (TDI) are open because the pads that carry those functions at
reset, `GPIO_AD_B0_10` and `GPIO_AD_B0_09`, are `PHY_INT_B` and `PHY_RST_B`
(docs/field-io.md "SWD / JTAG pogo footprint J5"). Reproduce the tables below with

    nix develop -c python3 tools/debug_pins.py
    nix develop -c python3 -m pytest -q tests/test_debug_pins.py

which read `design/rt1062_core.py` (what each pad does today), `data/rt1062_balls.csv` (balls) and
`data/rt1062_pinmux.csv` (the SDK IOMUXC table written by `tools/rt1062_pinmux.py`).

## Which pads can carry the functions

| function | pad | ball | ALT | board use today |
|---|---|---|---|---|
| JTAG_TDO | `GPIO_AD_B0_10` | G13 | 0 | PHY_INT_B |
| JTAG_TDI | `GPIO_AD_B0_09` | F14 | 0 | PHY_RST_B |
| ARM_TRACE_SWO | `GPIO_AD_B0_10` | G13 | 9 | PHY_INT_B |
| ARM_TRACE_SWO | `GPIO_B0_13` | D10 | 2 | BT_CFG9 strap (10k to GND) |

* **TDI exists on one pad only** (`GPIO_AD_B0_09`, ALT0). It is a JTAG signal: the board is SWD
  (`JTAG_MOD` low), which uses two wires, so TDI buys nothing. Leave pad 8 open.
* **SWO exists on two pads.** In SWD mode SWO shares the TDO pad (`GPIO_AD_B0_10`, ALT0;
  from the SWJ-DP convention, not checked against the reference manual); `ARM_TRACE_SWO` is the same signal as an explicit ALT on
  `GPIO_AD_B0_10` (ALT9) and on `GPIO_B0_13` (ALT2).

## Can SWO be freed with no schematic change? No.

Every route to SWO changes at least one net, because J5 pad 6 is `NC` today and nothing can be
wired to it by firmware alone. The three possibilities:

| option | schematic change | cost |
|---|---|---|
| A. SWO on `GPIO_B0_13` (ball D10, ALT2); J5.6 joins the `BT_CFG9` net | one net: J5.6 `NC` -> `BT_CFG9` (and a rename, e.g. `BT_CFG9_SWO`); `data/u1_fanout.csv` row D10 changes name only (it already escapes on top, no via) | no pad lost, PHY lines stay on the EVKB pads. The strap's 10k to GND stays: a push-pull SWO into 10k is 0.33 mA at 3.3 V. The strap is only read at reset release, when the probe's SWO input is high-impedance. The ROM boot configuration is not touched (BT_CFG9 stays low). Trace needs the probe's SWO input at 3.3 V, which VTref gives |
| B. SWO stays on `GPIO_AD_B0_10`, `PHY_INT_B` moves to a spare GPIO | PHY_INT_B moves ball (G13 -> e.g. G10 `GPIO_AD_B0_11`, GPIO1_IO11); J5.6 gets the old PHY_INT_B ball's net | spends one of the six spare pads, and the firmware's PHY pad choice no longer matches the EVKB (`board-pins`) |
| C. TDI too | `PHY_RST_B` moves as well, J5.8 wired | a second spare pad, for a JTAG-only signal |

Spare pads that can be plain GPIO, if a PHY line has to move (option B/C):
`GPIO_AD_B0_11` (G10, GPIO1_IO11), `GPIO_AD_B0_15` (L10, GPIO1_IO15), `GPIO_B1_14` (C14, GPIO2_IO30),
`GPIO_B1_15` (B14, GPIO2_IO31), `GPIO_EMC_32` (D5, GPIO3_IO18), `GPIO_EMC_35` (E5, GPIO3_IO21).
`GPIO_AD_B0_11` is the same GPIO1 bank as the EVKB's PHY pins, which keeps a firmware port to a
two-constant change; it is `JTAG_TRSTB` at reset with an on-chip 47k pull-up, which a PHY
interrupt line (open-drain, pulled up) does not mind.

## Recommendation

**Not worth doing now; if SWO trace is ever wanted, option A.** It is the only option that costs
no pad and leaves the PHY pins alone, and it is a one-pin net edit (`TC2050_PINS["6"]` in
`design/rt1062_core.py` plus the `BT_CFG9` net name, then `just sch fanout`). It was not made here
because `GPIO_B0_13` is a boot-configuration strap, not a free pad, so it is the owner's
decision, and because SWD debugging, RTT and semihosting need no SWO; what SWO adds is ITM/trace
output while the core runs. The board is unrouted and nothing about the J5 pad changes in the
meantime (pad 6 is already copper), so deferring costs nothing.

## Not verified

No hardware: that a TC2050 probe reads SWO from `GPIO_B0_13`, that the 10k strap does not load the
trace, and the `ARM_TRACE_SWO` ALT numbers beyond what the SDK header says, are paper results.
