# Passive keep rule

**Owner rule (2027-01-01): a passive stays on the card only if it is a JLC basic part or the
processor cannot boot without it.** "Boot-required" has to rest on a line of the NXP hardware
development guide (HDG) or on the datasheet of the regulator that makes a rail the boot needs. An
extended passive that is only there for margin, a model, or EMC is dropped or swapped for a
basic part.

Scope: every R, C, L, ferrite-bead (FB) and crystal line of `bom/unique_parts.csv`: 21 lines,
381 fitted parts. Diodes, LEDs and TVS parts are discretes and not covered here; they are in
`docs/economy-bom.md`.

## Result

**Nothing changes.** 19 of the 21 lines are JLC basic. The other two are extended and
boot-required, each with the guide line below. No line is dropped or replaced, and the schematic
and PCB regenerate byte-identical (`nix develop -c just check`, `git status` clean afterwards).

`tests/test_economy.py` holds the rule from now on:

* `test_passive_keep_rule` fails if a passive line is neither basic nor in `BOOT_REQUIRED`, or if a
  `BOOT_REQUIRED` line turns basic (then it no longer needs the exception).
* `test_boot_required_passives_sit_on_the_boot_path` reads the placed parts. An extended passive
  is allowed only on the nets its citation covers, so a second, optional use of the same part
  fails the test instead of slipping in under the same BOM line.
* `test_passive_keep_doc_lists_every_passive_line` holds this table to the CSV.

## Every passive line

Class and stock were read live from JLC's library (`python3 tools/jlc_class.py`, 2027-01-01:
46 lines, 0 mismatches). "Fitted" counts the parts in the generated schematic, excluding DNP.

| line | LCSC | class | JLC stock | fitted | refs | verdict |
|---|---|---|---|---|---|---|
| 24MHz 3225-4P crystal | C70590 | extended | 453849 | 1 | Y1 | keep: boot-required |
| 32.768kHz 3215 crystal | C32346 | basic | 252027 | 1 | Y2 | keep: basic |
| 10uH FNR6045S100MT | C168076 | extended | 29098 | 2 | L1, L2 | keep: boot-required |
| 15p 0402 | C1548 | basic | 1456832 | 4 | C38, C39, C40, C41 | keep: basic |
| 100n 0402 | C1525 | basic | 38290155 | 49 | C18..C133 | keep: basic |
| 220n 0402 | C16772 | basic | 1002484 | 19 | C1..C67 | keep: basic |
| 1u 0402 | C52923 | basic | 12945105 | 18 | C17..C134 | keep: basic |
| 4u7 0402 | C23733 | basic | 3092034 | 28 | C6..C131 | keep: basic |
| 22u/25V 0805 | C45783 | basic | 3924844 | 2 | C7, C12 | keep: basic |
| 0R 0402 | C17168 | basic | 14536309 | 5 | R45..R242 | keep: basic |
| 120R 0402 | C25079 | basic | 2458030 | 77 | R28..R240 | keep: basic |
| 1k5 0402 | C25867 | basic | 1797022 | 71 | R27..R200 | keep: basic |
| 4k7 0402 | C25900 | basic | 12440035 | 13 | R6..R244 | keep: basic |
| 10k 0402 | C25744 | basic | 33483991 | 36 | R1..R239 | keep: basic |
| 100k 0402 | C25741 | basic | 13717946 | 18 | R67..R197 | keep: basic |
| 2M 0603 | C22976 | basic | 593934 | 1 | R2 | keep: basic |
| 100n/50V 0402 | C307331 | basic | 23779573 | 1 | C52 | keep: basic |
| 10u/50V 1206 | C13585 | basic | 3754215 | 10 | C50..C61 | keep: basic |
| 10n 0402 | C15195 | basic | 4154675 | 2 | C53, C63 | keep: basic |
| 1n 0402 | C1523 | basic | 3818506 | 1 | C68 | keep: basic |
| 4k7 1206 | C17936 | basic | 1742627 | 22 | R90..R157 | keep: basic |

The 15p crystal loads (C38..C41) and the 2M XTALI bias (R2) are basic, so the rule keeps them
whether or not they are boot-required. The board has no ferrite beads.

## Why the two extended lines are boot-required

Sources, read for this note:

* **HDG**: MIMXRT105060HDUG Rev. 3, 07/2019, sha256
  `94373d27d8caab2fc0c15427ea1db9337237761f6774fac3b98a91bff0a966a1` (the revision
  `docs/hdg-verification.md` pins; fetched from the NXP community attachment
  `.../imxrt/3999/1/MIMXRT105060HDUG.pdf`, since nxp.com returns "page not available" to scripts).
* **TPS5430**: TI SLVS632L, revised April 2026 (`ti.com/lit/ds/symlink/tps5430.pdf`).

### C168076, 10 uH FNR6045S100MT: L1 and L2

* **L1** (`DCDC_LP` to `VDD_SOC`) is the on-chip DCDC's inductor, and that DCDC is the card's only
  source of `VDD_SOC_IN`, the core supply. HDG sec. 3, "About on chip DC/DC module": *"The DC/DC
  requires external inductor and capacitors ... The recommended value for the external inductor
  is about 4.7~10 uH, saturation current >1A, ESR < 0.2 Ohm."* Without L1 the core has no supply
  and the ROM never runs.
* **L2** (`BUCK_PH` to `VDD_3V3`) is the TPS5430's output inductor. `VDD_3V3` is the card's only
  3.3 V rail, and HDG Table 1 puts DCDC_IN (3.0-3.6 V), VDD_HIGH_IN (2.8-3.6 V), VDD_SNVS_IN and
  NVCC_GPIO on it, so it has to be up before the processor can boot. SLVS632L sec. 7.2.1.2.4:
  *"Two components need to be selected for the output filter, L1 and C2"* and sec. 7.2.1.2.4.1
  sizes the inductor by eq. 4 (`design/buck_comp.py`, `docs/inductor-margin.md`).
* **No basic part can do it.** A live sweep of JLC's whole basic library (351 parts, 2027-01-01)
  has two inductors: C1035 (10 uH 0603, 3 mA) and C1046 (10 uH 0805, 15 mA), both multilayer chips.
  Both converters need amps (HDG: Isat > 1 A). `docs/inductor-margin.md` found 0 basic or
  preferred parts among 658 10 uH power inductors.

### C70590, 24 MHz 3225 crystal: Y1

* HDG Table 4 #2, XTALI/XTALO: *"For the precision 24-MHz oscillator, connect a fundamental-mode
  crystal between XTALI and XTALO ... a typical 50 Ohm ESR crystal rated for a maximum drive level
  of 200 uW may be used"* and *"The SDK software requires 24 MHz on XTALI/XTALO. The crystal can be
  eliminated if an external 24-MHz oscillator is available in the system."* The 24 MHz source is
  therefore required; a crystal or an oscillator are the only choices.
* **No basic part can do it.** The basic library has six crystals (8, 8, 12, 16 and 25 MHz, and the
  32.768 kHz Y2) and no oscillators. C70590 is the 50 Ohm / 200 uW part the HDG names
  (`docs/hdg-verification.md`, `docs/economy-bom.md` "TVS and crystal").

## Not in scope

The SMBJ33CA TVS (C19077587) is a preferred discrete, not a passive, and is free to load on
Economic PCBA. It protects the 24 V input and is not boot-required, so if the owner extends the
rule to discretes it is the one line to decide on.

## Keeping it true

```
nix develop -c python3 tools/jlc_class.py    # live class + stock of every line
nix develop -c just check                    # tests (incl. the keep rule), BOM budget, ERC, DRC
```
