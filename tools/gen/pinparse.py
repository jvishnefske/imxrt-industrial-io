"""Parse the i.MX RT1060 datasheet (IMXRT1060CEC) contact-assignment tables into a ball CSV.

Input is `pdftotext -layout` output of the datasheet. Two tables are read, both from
section 6.1 ("10 x 10 mm package information", the 196-ball MAPBGA our MIMXRT1062CVL5B uses):

* Table 82 "10 x 10 mm supplies contact assignment" -- supply rail name -> ball list
* Table 83 "10 x 10 mm functional contact assignments" -- ball name, ball, power group,
  ball type, default mode, default function, input/output, reset value

Table 84 (the ball-map grid) is not parsed; `tests/test_rt1062.py` cross-checks the result
against the 14 x 14 grid instead (196 balls, no gaps, no duplicates).

The `kicad_type` and `group` columns are ours, not NXP's: `group` splits the generated symbol
into units, `kicad_type` is the electrical type ERC sees. See docs/pin-data.md.
"""

import csv
import re
import sys

from gen.balls import split_ball

# Supply rails that are outputs of an on-chip LDO or the on-chip DCDC: they must be decoupled and
# never driven (datasheet sec. 4.2.2 "The *_CAP signals should not be powered externally").
# Modelled as power_out so ERC sees the net as driven by the chip.
LDO_OUT = ("VDD_HIGH_CAP", "VDD_SNVS_CAP", "VDD_USB_CAP", "NVCC_PLL")
# Supplies fed from the board.
SUPPLY_IN = (
    "VDD_SOC_IN",
    "VDD_HIGH_IN",
    "VDD_SNVS_IN",
    "DCDC_IN",
    "DCDC_IN_Q",
    "VDDA_ADC_3P3",
    "NVCC_EMC",
    "NVCC_GPIO",
    "NVCC_SD0",
    "NVCC_SD1",
)
GROUNDS = ("VSS", "DCDC_GND", "NGND_KEL0")

# group -> symbol unit. Order is gen.balls.GROUP_ORDER.
PAD_GROUP = {
    "GPIO_EMC": "EMC",
    "GPIO_AD_B0": "AD_B0",
    "GPIO_AD_B1": "AD_B1",
    "GPIO_B0": "B0",
    "GPIO_B1": "B1",
    "GPIO_SD_B0": "SD_B0",
    "GPIO_SD_B1": "SD_B1",
}

COLUMNS = [
    "ball",
    "name",
    "power_group",
    "ball_type",
    "default_mode",
    "default_function",
    "reset_state",
    "kicad_type",
    "group",
    "source",
]

SOURCE = (
    "NXP IMXRT1060CEC Rev.1 07/2020 Tables 82/83 (10 x 10 mm, 0.65 mm pitch); "
    "grid cross-checked vs Table 84 and the EasyEDA/LCSC C2990557 symbol"
)

_SUPPLY_ROW = re.compile(r"^\s*([A-Z][A-Z0-9_]{2,})\s{2,}((?:[A-P]\d{1,2}\s*,\s*)*[A-P]\d{1,2})\s{2,}\S")
# "GPIO_AD_B0_04   F11   NVCC_GPIO   Digital   ALT0   SRC.BOOT.MODE[0]   Input   100 K PD"
_FUNC_ROW = re.compile(
    r"^\s*([A-Z][A-Z0-9_]+)\s{2,}([A-P]\d{1,2})\s{2,}(\S+(?:\s\S+)?)\s{2,}(\S+)\s{2,}"
    r"(\S+)\s{2,}(\S+)\s{2,}(\S+)\s{2,}(.+?)\s*$"
)
# the no-function rows (clocks, USB, analog) are all em-dashes after the ball
_BARE_ROW = re.compile(r"^\s*([A-Z][A-Z0-9_]+)\s{2,}([A-P]\d{1,2})\s{2,}[—-]\s")


def _kicad_type(name, ball_type, direction):
    if name in GROUNDS:
        return "power_in"
    if name in LDO_OUT:
        return "power_out"
    if name in SUPPLY_IN:
        return "power_in"
    if name in ("DCDC_LP", "DCDC_SENSE", "DCDC_PSWITCH"):
        return "passive"
    if name in ("XTALI", "XTALO", "RTC_XTALI", "RTC_XTALO"):
        # Analog oscillator nodes, not logic: the crystal, its load caps and the XTALI bias
        # resistor are all passive, so typing these as input/output only makes ERC ask for a
        # driver that an oscillator does not have.
        return "passive"
    if name.endswith("_VBUS"):
        return "power_in"
    if name in ("GPANAIO",):
        return "output"
    if name.startswith("USB_OTG") or name.startswith("CCM_CLK1"):
        return "bidirectional"
    if ball_type and ball_type.startswith("Digital"):
        return "output" if direction == "Output" else "bidirectional"
    return "passive"


def _group(name):
    for pfx, g in PAD_GROUP.items():
        if name.startswith(pfx + "_"):
            return g
    if name in GROUNDS:
        return "GND"
    if name in LDO_OUT or name in SUPPLY_IN or name.startswith("DCDC"):
        return "POWER"
    if name.startswith("USB_OTG"):
        return "USB"
    if "XTAL" in name or name.startswith("CCM_CLK1"):
        return "CLOCK"
    if name in ("POR_B", "ONOFF", "WAKEUP", "TEST_MODE", "PMIC_ON_REQ", "PMIC_STBY_REQ"):
        return "SYSTEM"
    return "MISC"


def build(text):
    """Return a list of CSV row dicts, one per ball, sorted by ball name."""
    rows, seen = [], {}

    def emit(ball, name, pwr="", bt="", mode="", func="", rst=""):
        split_ball(ball)  # a ball the 14 x 14 grid does not have is an error, not a row
        if ball in seen:
            raise ValueError(f"duplicate ball {ball}: {seen[ball]} and {name}")
        seen[ball] = name
        pwr, bt, mode, func, rst = ("" if v in ("—", "-") else v for v in (pwr, bt, mode, func, rst))
        rows.append(
            dict(
                ball=ball,
                name=name,
                power_group=pwr,
                ball_type=bt,
                default_mode=mode,
                default_function=func,
                reset_state=rst,
                kicad_type=_kicad_type(name, bt, rst),
                group=_group(name),
                source=SOURCE,
            )
        )

    body = text.split("6.1.2", 1)[-1].split("6.2 ", 1)[0]
    for line in body.splitlines():
        m = _SUPPLY_ROW.match(line)
        if m and (
            m.group(1) in GROUNDS
            or m.group(1) in SUPPLY_IN
            or m.group(1) in LDO_OUT
            or m.group(1).startswith("DCDC")
            or m.group(1) == "GPANAIO"
        ):
            for ball in re.split(r"\s*,\s*", m.group(2)):
                emit(ball, m.group(1), pwr=m.group(1), bt="POWER")
            continue
        m = _FUNC_ROW.match(line)
        if m and m.group(1) not in ("Ball", "Table"):
            name, ball, pwr, bt, mode, func, io, rst = (g.strip() for g in m.groups())
            emit(ball, name, pwr, bt, mode, func, io)
            continue
        m = _BARE_ROW.match(line)
        if m and m.group(1) not in ("Ball", "Table"):
            emit(m.group(2), m.group(1))
    return sorted(rows, key=lambda r: r["name"])


def write(rows, path):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return len(rows)


if __name__ == "__main__":
    from safe_paths import checked_path

    txt = open(checked_path(sys.argv[1])).read()
    rows = build(txt)
    print(write(rows, checked_path(sys.argv[2])), "balls")
