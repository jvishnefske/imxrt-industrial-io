# imx6/minimal bring-up checklist (routing pass, 2026-12-19)

Honest state: **placed, partially routed, NOT fab-ready.** Signal routing with `kopt` took the board from 610 to 512 unrouted
connections (kopt count; KiCad reports 499 unconnected items). The DDR3 nets, power rails, and many signals are still unrouted,
so the gerbers below are a **mechanical/fab-pipeline check only, not an orderable board.**

Tooling note: the available kopt (`~/src/kopt` master, Rust zoo CLI) has no `verify`, `route --escape/--align/--skip-nets` (the header of
`kopt.toml` is out of date). Commands used: `kopt check . drc parity unrouted sides vias`, `kopt route --preset best --nets @list`.

| Item | Result | Command / number |
|---|---|---|
| Schematic ERC | NOT RUN clean / **FAIL** | `kicad-cli sch erc --severity-all rex.kicad_sch`: 671 violations (442 lib_symbol_mismatch, 160 lib_symbol_issues, 51 same_local_global_label, 9 isolated_pin_label, 3 off-grid, 3 unconnected_wire_endpoint, 2 multiple_net_names, 1 power_pin_not_driven). Pre-existing, not touched. |
| Placement | PASS | `kopt check . sides vias`: 526 parts, 3 on bottom (U1/U2/U3 only), 1030 vias all through |
| Routing (complete) | **FAIL** | `kopt check . unrouted`: **512** unrouted (baseline 610). Passes: 497, 491, 485, 484, 483, then 30 via-in-pad vias removed -> 512. Router plateaued at ~483. |
| DRC (zones refilled) | PASS (errors) | `kopt check . drc`: **0 errors**, 392 warnings (baseline 313), 499 unconnected. New warnings: ~+33 dangling tracks, +9 dangling vias, +12 isolated copper fill (router stubs) |
| DRC parity | FAIL (pre-existing) | `kopt check . parity`: 8 issues (4 U3 NC pads without net, 2 CrossRef field diffs, ...) |
| Economy gate | PASS | `just economy`: 7 passed (new router vias were set to explicit tenting; 30 router vias landing in pads were deleted) |
| DDR length match | **FAIL** | `pytest minimal/tests/test_ddr_length.py`: all 20 length tests fail, DRAM_* nets (A*, SDCLK_1, DQ lanes to U2/U3) not routed at all |
| Power copper dT | **FAIL** | 13 `test_power_copper_dT` fail: rails unrouted; router cannot honour IPC-2221 widths (e.g. +VIN >= 2.77 mm) so power nets were excluded |
| RTC / RGMII / other tests | FAIL | full suite: 37 failed / 72 passed / 32 skipped (baseline 35 / 74). New: `test_clock_7_1_rtc_crystal` (RTC_XTALI routed 15.7 mm > 15 mm). Pre-existing, non-routing: `test_clock_7_7_xtali_2m2_bias`, `test_usb_12_4_vddusb_cap_clamp` |
| DDR VREF divider | FIXED | R11/R12 1k (C11702) -> 510R 1% (C25123, basic, already used by R248/R249): Thevenin 255 ohm <= 384 ohm (NXP Table 2-15, 768 ohm per leg, 4 loads), divider current ~1.5 mA. No new BOM line (`fab/rex-bom-jlc.csv`: 97 lines incl. header, `510R` x4) |
| Fab outputs | PARTIAL | `just fab`: gerbers zip (L1..L6, masks, paste, silk, Edge_Cuts, PTH + NPTH drill + maps, job file), BOM, CPL generated. Min PTH drill 0.300 mm, NPTH 0.650/0.991/3.250. Not meaningful until routing is complete. |
| BOM / CPL vs U3 | PASS | CPL: 454 parts, all Top; no U1/U2/U3 rows. `rex-bom-hand-assembled.csv`: U1; U2,U3 |
| BOM classes (5 unchecked lines) | NOT RUN | C5189958, C83423, C2835942, C5148689, C13482 not re-queried (JLC part pages are bot-walled; no offline table in repo covers them). `kopt check . bom`: 4 parts without LCSC (hand-assembled), 3 bottom = U1/U2/U3 by design |
| EasyEDA rotation check | NOT RUN | `python3 fab/fetch_easyeda.py` needs `easyeda2kicad`, not installed; `make_cpl.py` ran with the cached references (38 corrected; SW1 and U10 flagged) |
| Hand-assembly list | PASS | U1 (i.MX6Q), U2, U3 (H5TC4G63AFR), bottom side |
| DFM at JLC | NOT VERIFIED | nothing uploaded |
| Hardware | NOT VERIFIED | no board built |

## Open work
1. Route DDR3 (fly-by U1->U2->U3, length groups in `kopt.toml`) with `tools/bus` / `tools/topo`; the zoo router does not meet the group rules.
2. Route power rails (wide copper/pours; `kopt power`), then rerun `kicad-cli pcb drc` and `test_power_copper.py`.
3. Re-route RTC_XTALI (<= 15 mm), remove router stubs (dangling tracks/vias).
4. Fix the stale `kopt.toml` header commands.
