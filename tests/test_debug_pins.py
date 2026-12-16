"""tools/debug_pins.py: the pad alternatives docs/swo-pins.md is built on."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "design"))
import debug_pins as dp  # noqa: E402
import rt1062_core as core  # noqa: E402


def test_swo_and_tdi_providers_and_what_the_board_uses_them_for():
    balls, mux = dp.load()
    assert dp.providers("JTAG_TDI", balls, mux) == [("GPIO_AD_B0_09", "F14", 0, "PHY_RST_B")]
    assert dp.providers("JTAG_TDO", balls, mux) == [("GPIO_AD_B0_10", "G13", 0, "PHY_INT_B")]
    swo = {(p, b, a): u for p, b, a, u in dp.providers("ARM_TRACE_SWO", balls, mux)}
    assert swo == {("GPIO_AD_B0_10", "G13", 9): "PHY_INT_B",
                   ("GPIO_B0_13", "D10", 2): "BT_CFG9 strap (10k to GND)"}


def test_the_phy_lines_stay_on_the_evkb_pads():
    assert core.PINMAP["GPIO_AD_B0_10"][0] == "PHY_INT_B"
    assert core.PINMAP["GPIO_AD_B0_09"][0] == "PHY_RST_B"
    assert core.BT_CFG_PADS[9] == "GPIO_B0_13"


def test_spare_gpio_candidates_match_the_pinmap_doc():
    got = {p for p, _b, _f in dp.spare_gpio()}
    assert got == {"GPIO_AD_B0_11", "GPIO_AD_B0_15", "GPIO_B1_14", "GPIO_B1_15",
                   "GPIO_EMC_32", "GPIO_EMC_35"}
    doc = (ROOT / "docs/rt1062-pinmap.md").read_text()
    assert all(f"`{p}`" in doc for p in got)
    assert dict((p, f) for p, _b, f in dp.spare_gpio())["GPIO_AD_B0_11"] == "GPIO1_IO11"


def test_doc_table_is_the_tool_output():
    out = subprocess.run([sys.executable, str(ROOT / "tools/debug_pins.py")], capture_output=True,
                         text=True, check=True).stdout
    table = out.split("\nSpare pads")[0].strip()
    assert table in (ROOT / "docs/swo-pins.md").read_text()
