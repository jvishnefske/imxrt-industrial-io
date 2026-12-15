"""Every commodity BOM line must come from the imx6 reference design's JLC-basic part set.

The imx6 "minimal" design was converted to JLCPCB basic parts for all R/C/D (see its git log,
"resistors to basic" / "all R/C/D basic"); data/imx6_parts.csv is the extracted table
(tools/imx6_parts.py). Anything not in that set has to be listed in NEW_PARTS below with a reason,
so a part creeping in off-catalogue is a test failure rather than a silent BOM line.
Mapping rationale: docs/parts-from-imx6.md.
"""
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# LCSC -> why this one is not in the imx6 reference set. Keep in step with docs/parts-from-imx6.md.
NEW_PARTS = {
    # --- i.MX RT1062 core silicon: no counterpart in the i.MX6 design ---
    "C2990557": "MIMXRT1062CVL5B, the processor of this variant (MAPBGA-196, 10 x 10 mm)",
    "C89763": "KSZ8081RNBCA RMII PHY: the PHY the owner's firmware already drives on the "
              "MIMXRT1050-EVKB, so the board needs no new PHY driver (imx6 uses RTL8211E)",
    "C97521": "W25Q128JVSIQ QSPI NOR: the RT1062 has no internal flash and boots from FlexSPI; "
              "the imx6 design boots from SD and has only a 2 Mbit SST25 for U-Boot",
    "C32346": "Epson Q13FC1350000400 32.768 kHz crystal for RTC_XTALI/XTALO; the imx6 design has "
              "no 32 kHz crystal (its PMIC generates the RTC clock)",
    "C168076": "cjiang FNR6045S100MT 10 uH 3.2 A, the one inductor of both converters: the on-chip "
                "DCDC wants 4.7-10 uH, Isat > 1 A, ESR < 0.2 Ohm (HDG sec.3) and the TPS5430 "
                "takes 10 uH at 3.3 V out (design/buck_comp.py). The imx6 set's 15 uH and 10 uH "
                "Sunlord lines (C83374, C38117) are no longer in JLC's library",
    # --- the 4-20 mA loop driver and its supply: nothing like them in the i.MX6 set ---
    "C18229": "LM2904DR2G dual op-amp (JLC preferred): the 4-20 mA loop driver; the imx6 set has no "
              "op-amp at all",
    "C3113": "CJ431 adjustable shunt reference (JLC basic): the 8.6 V supply of the LM2904s, because "
             "their 32 V absolute maximum is too close to the 30 V field rail",
    # --- connectors the i.MX6 board does not have (docs/backplane.md, docs/field-io.md) ---
    "C464622": "Amphenol 86094327313755ELF DIN 41612 C/2 backplane header",
    "C2942265": "Glgnet 45048-99M111, the 12-port (2 x 6) shielded 8P8C block the field I/O is "
                "built around; no 8P8C of any kind exists in the i.MX6 set",
    # --- industrial discretes: the imx6 set has nothing above 40 V / 0.3 A ---
    "C7420347": "HL2310A 60 V 3 A logic-level N-FET; the only JLC basic/preferred part that qualifies",
    "C14996": "SS210 100 V Schottky for the 24 V input block, the buck catch diode and the solenoid "
              "flyback; the imx6 set tops out at 40 V (SS54), which is below the 53.3 V TVS clamp",
    "C19077587": "SMBJ33CA 24 V-rail TVS (hongjiacheng, JLC preferred); the JLC basic library has "
                 "no TVS above 12 V standoff",
    # --- field I/O silicon: no counterpart in the i.MX6 design ---
    "C5605": "74HC14D hex Schmitt inverter: the digital-input front end, six channels per package",
    "C12084": "SN65HVD230 3.3 V CAN transceiver (JLC preferred); the imx6 set has no CAN PHY, and "
              "on this part it is the whole CAN circuit -- FlexCAN1/2 drive it directly",
    "C17936": "4k7 1206 digital-input series resistor. The imx6 set is 0402 only (62.5 mW) and "
              "this one burns 136 mW at 28.8 V, which is what buys the IEC 61131-2 Type 1 "
              "input current of 2.75 mA at 15 V (docs/field-io.md)",
    "C1523": "1 nF 0402 X7R: C4 of the TPS5430 all-ceramic compensation network, the one value "
             "the network needs that the BOM did not already have (design/buck_comp.py)",
    "C70590": "YXC X322524MOB4SI 24 MHz 3225-4P; the imx6 line C179634 is a 6035-2P Abracon ABM7 "
              "and never fitted the 3225 footprint it was placed on",
    "C7420376": "SRV05-4 USB ESD array (JLC preferred) in place of the extended USBLC6-2SC6",
    # --- andon stack: the only 0805 LEDs in the JLC basic library ---
    "C84256": "NCD0805R1 red 0805 (andon)",
    "C2296": "KT-0805Y yellow 0805 (andon)",
    "C2297": "KT-0805G green 0805 (andon)",
    "C34499": "KT-0805W white 0805 (andon / user LED)",
}

COMMODITY = ("C", "R", "L", "D", "FB")   # ref classes that must be basic parts


def _bom():
    return list(csv.DictReader(open(ROOT / "bom/unique_parts.csv", newline="")))


def _imx6():
    return list(csv.DictReader(open(ROOT / "data/imx6_parts.csv", newline="")))


def test_imx6_table_is_populated():
    rows = _imx6()
    assert len(rows) > 50
    assert {"C1525", "C25744", "C17168", "C9864", "C22452"} <= {r["lcsc"] for r in rows}


def test_every_bom_line_is_imx6_sourced_or_declared():
    known = {r["lcsc"] for r in _imx6()}
    for r in _bom():
        lcsc = r["lcsc"]
        assert lcsc, r
        assert lcsc in known or lcsc in NEW_PARTS, (r["ref_class"], r["value"], lcsc)


def test_commodity_lines_reuse_imx6_values():
    """R/C/L/D/ferrite lines must be exactly the imx6 part, same value and footprint."""
    by_lcsc = {}
    for r in _imx6():
        by_lcsc.setdefault(r["lcsc"], []).append(r)
    for r in _bom():
        if r["ref_class"] not in COMMODITY or r["lcsc"] in NEW_PARTS:
            continue
        cands = by_lcsc[r["lcsc"]]
        assert any(c["footprint"] == r["footprint"] for c in cands), \
            (r["value"], r["lcsc"], r["footprint"], [c["footprint"] for c in cands])


def test_no_unverified_commodity_lcsc():
    """'unverified' is only tolerated on the four core ICs, never on a passive or discrete."""
    for r in _bom():
        if r["ref_class"] in COMMODITY:
            assert r["lcsc"] != "unverified", (r["value"], r["lcsc"])


def test_every_declared_exception_has_a_reason_and_is_used():
    """NEW_PARTS must be a live list: every entry explains itself and is actually on the BOM."""
    used = {r["lcsc"] for r in _bom()}
    for lcsc, why in NEW_PARTS.items():
        assert len(why) > 20, (lcsc, why)
        assert lcsc in used, f"{lcsc} declared but not on the BOM"
