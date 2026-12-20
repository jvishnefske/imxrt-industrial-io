"""i.MX RT1062 core invariants: ball map, pin map, rails, decoupling, boot, firmware fit.

Everything here is checked against a primary source committed in the repo:
  * `data/rt1062_balls.csv`   NXP IMXRT1060CEC Rev.1 Tables 82/83 (docs/pin-data.md)
  * `data/rt1062_pinmux.csv`  NXP MCUXpresso SDK `fsl_iomuxc.h` for MIMXRT1062
  * HDG numbers (MIMXRT105060HDUG Rev.3) are restated as literals below, so a change to
    `design/rt1062_core.py` has to agree with the guide rather than with itself.
"""

import collections
import csv
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "design"))

from gen import balls as B  # noqa: E402

# HDG Table 2 "Power supply decoupling recommendations" (min qty), summed per board net. The i.MX
# RT1062 variant ties every NVCC_* bank, DCDC_IN, VDD_HIGH_IN, VDD_SNVS_IN and VDDA_ADC_3P3 to one
# 3.3 V rail, so their requirements add up on VDD_3V3. 0.22 uF -> 220n and 4.7 uF -> 4u7, in 0402
# as the table's footnotes require.
HDG_DECOUPLING = {
    "VDD_SOC": {"220n": 5, "4u7": 1, "22u/25V": 1},
    "VDD_3V3": {"220n": 6, "4u7": 5, "22u/25V": 1, "100n": 7, "1u": 1},
    "VDD_HIGH_CAP": {"220n": 1, "4u7": 1},
    "VDD_SNVS_CAP": {"220n": 1, "4u7": 1},
    "VDD_USB_CAP": {"220n": 1, "4u7": 1},  # not in HDG Table 2; DS sec. 4.2.2 requires a cap
    "NVCC_PLL": {"220n": 1, "4u7": 1},  # not in HDG Table 2; LDO_1P1 output
    "USB_VBUS": {"1u": 1},  # HDG Table 2, 10 V rated
}

# Signals the datasheet / HDG say must be left unconnected.
MUST_FLOAT = ("GPANAIO", "CCM_CLK1_P", "CCM_CLK1_N")


@pytest.fixture(scope="module")
def rows():
    return B.load_balls()


@pytest.fixture(scope="module")
def mux():
    by = collections.defaultdict(set)
    for r in csv.DictReader(open(ROOT / "data/rt1062_pinmux.csv", newline="")):
        by[r["pad"]].add((int(r["alt"]), r["function"]))
    return by


@pytest.fixture(scope="module")
def core():
    import rt1062_core

    return rt1062_core


@pytest.fixture(scope="module")
def m():
    spec = importlib.util.spec_from_file_location("imx8nano_design", ROOT / "design/imx8nano.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def mcu(m):
    return next(p for p in m.parts if p.ref == "U1")


# ------------------------------------------------------------------ ball map
def test_ball_map_is_a_complete_196_ball_grid(rows):
    balls = [r["ball"] for r in rows]
    assert len(balls) == 196
    assert len(set(balls)) == 196, [b for b, n in collections.Counter(balls).items() if n > 1]
    assert set(balls) == B.full_grid()
    assert (len(B.ROW_LETTERS), B.NCOLS, B.PITCH, B.BODY) == (14, 14, 0.65, 10.0)
    assert "I" not in B.ROW_LETTERS and "O" not in B.ROW_LETTERS


def test_pad_groups_have_the_right_sizes(rows):
    g = collections.Counter(r["group"] for r in rows)
    # 124 IOMUXC pads: EMC 42, AD_B0/AD_B1/B0/B1 16 each, SD_B0 6, SD_B1 12
    assert (g["EMC"], g["AD_B0"], g["AD_B1"], g["B0"], g["B1"], g["SD_B0"], g["SD_B1"]) == (
        42,
        16,
        16,
        16,
        16,
        6,
        12,
    )
    assert sum(g[k] for k in ("EMC", "AD_B0", "AD_B1", "B0", "B1", "SD_B0", "SD_B1")) == 124
    assert g["GND"] == 22, "19 VSS + 2 DCDC_GND + NGND_KEL0"


def test_every_pinmux_pad_is_in_the_ball_map(rows, mux):
    names = {r["name"] for r in rows}
    unknown = {p for p in mux if p not in names and p != "SNVS_WAKEUP"}
    assert not unknown, sorted(unknown)
    pads = {n for n in names if n.startswith("GPIO_")}
    assert pads <= set(mux), sorted(pads - set(mux))


# ------------------------------------------------------------------ pin map
def test_every_mapped_pad_exists(rows, core):
    names = {r["name"] for r in rows}
    for pad in list(core.PINMAP) + core.BT_CFG_PADS + list(core.RESERVED):
        assert pad in names, pad


def test_no_pad_is_used_twice(core):
    used = list(core.PINMAP) + core.BT_CFG_PADS + list(core.RESERVED)
    dup = [p for p, n in collections.Counter(used).items() if n > 1]
    assert not dup, dup


def test_no_net_is_on_two_pads(core):
    nets = [n for n, _alt, _why in core.PINMAP.values()]
    dup = [n for n, c in collections.Counter(nets).items() if c > 1]
    assert not dup, dup


def test_every_alt_function_in_the_pin_map_is_real(core, mux):
    """The ALT number and function name of every mapped pad must exist in the SDK's IOMUXC table."""
    for pad, (net, alt, _why) in core.PINMAP.items():
        n, fn = alt.split(None, 1)
        assert n.startswith("ALT"), (pad, alt)
        want = (int(n[3:]), fn)
        assert want in mux[pad], (pad, net, alt, sorted(mux[pad]))


def test_pin_map_covers_every_function_the_board_needs(core):
    nets = {n for n, _a, _w in core.PINMAP.values()}
    assert {"CONSOLE_TXD", "CONSOLE_RXD", "SWDIO", "SWCLK", "JTAG_MOD"} <= nets
    assert {"BOOT_MODE0", "BOOT_MODE1"} <= nets
    assert {f"FLASH_D{i}" for i in range(4)} | {"FLASH_CS_B", "FLASH_SCLK"} <= nets
    assert {"SD_CLK", "SD_CMD", "SD_D0", "SD_D1", "SD_D2", "SD_D3", "SD_CD_B"} <= nets
    assert {
        "RMII_TXD0",
        "RMII_TXD1",
        "RMII_TXEN",
        "RMII_RXD0",
        "RMII_RXD1",
        "RMII_CRS_DV",
        "RMII_RXER",
        "RMII_REFCLK",
        "ENET_MDC",
        "ENET_MDIO",
        "PHY_RST_B",
        "PHY_INT_B",
    } <= nets


def test_boot_straps_select_internal_flexspi_boot(m, core):
    """BOOT_MODE[1:0] = 0b10 (internal boot) and BT_CFG[11:0] = 0x000 (FlexSPI serial NOR)."""
    assert len(core.BT_CFG_PADS) == 12
    pulls = {}
    for p in m.parts:
        if p.ref.startswith("R") and len(p.nets) == 2 and not p.dnp:
            a, b = p.nets["1"], p.nets["2"]
            for sig, rail in ((a, b), (b, a)):
                if sig.startswith(("BT_CFG", "BOOT_MODE")):
                    pulls.setdefault(sig, []).append(rail)
    for i in range(12):
        assert pulls[f"BT_CFG{i}"] == ["GND"], (i, pulls.get(f"BT_CFG{i}"))
    assert pulls["BOOT_MODE0"] == ["GND"]
    assert pulls["BOOT_MODE1"] == ["VDD_3V3"]


def test_both_sets_of_reserved_pads_were_actually_spent(core):
    """The fork held FlexCAN1/2 and eight GPIO_AD_B1_* ADC pads unconnected through the field-I/O
    merge so the merged design could drop its external SPI CAN controllers and I2C ADC onto them.
    Both moves have happened, so those pads must now be wired and out of RESERVED -- and what is
    left reserved must be real spare capacity, not a stale promise."""
    r = core.RESERVED
    for b in (1, 2):
        assert any(a.endswith(f"FLEXCAN{b}_TX") for _n, a, _w in core.PINMAP.values()), b
        assert any(a.endswith(f"FLEXCAN{b}_RX") for _n, a, _w in core.PINMAP.values()), b
    assert len(core.ADC_PADS) >= 8, core.ADC_PADS
    for pad, _gpio, _ch in core.ADC_PADS:
        assert pad in core.PINMAP and pad not in r, pad
    # LPI2C3's spare EMC pads went to the digital channels when the port count grew, so what is
    # still held is the CAN-FD instance and nothing else -- and nothing held is also used.
    assert sorted(r) == ["GPIO_EMC_36", "GPIO_EMC_37"], sorted(r)
    assert all("FLEXCAN3" in v for v in r.values()), r
    assert not set(r) & set(core.PINMAP), sorted(set(r) & set(core.PINMAP))
    # genuine spare capacity is what is in neither set: every IOMUXC pad the board never names
    pads = {n for n in (row["name"] for row in B.load_balls()) if n.startswith("GPIO_")}
    spare = pads - set(core.PINMAP) - set(r) - set(core.BT_CFG_PADS)
    # eight before the Qwiic bus took GPIO_SD_B1_04/05 and the 4-20 mA PWM took six more; six are left
    assert len(spare) >= 6, sorted(spare)
    assert "GPIO_AD_B0_11" in spare, "JTAG_TRSTB must stay unconnected (HDG Table 10)"


def test_reserved_pads_really_carry_those_functions(core, mux):
    for pad, what in core.RESERVED.items():
        if "(ALT" not in what:
            continue  # ADC inputs are not ALT functions
        fn, alt = what.split(" (ALT")
        assert (int(alt.split(",")[0].rstrip(")")), fn) in mux[pad], (pad, what)


def test_reserved_pads_are_not_connected(mcu, rows, core):
    by_name = {r["name"]: r["ball"] for r in rows}
    for pad in core.RESERVED:
        assert mcu.nets[by_name[pad]] == "NC", pad


# ------------------------------------------------------------------ rails
def test_every_power_and_ground_ball_is_connected(mcu, rows):
    """A floating supply ball on a 196-ball BGA is not something to find at bring-up."""
    for r in rows:
        if r["group"] not in ("POWER", "GND") or r["name"] in MUST_FLOAT:
            continue
        assert mcu.nets[r["ball"]] not in ("NC", None), (r["ball"], r["name"])


def test_io_bank_and_core_rails(mcu, rows, core):
    by_name = collections.defaultdict(list)
    for r in rows:
        by_name[r["name"]].append(r["ball"])
    for rail in (
        "DCDC_IN",
        "DCDC_IN_Q",
        "VDD_HIGH_IN",
        "VDD_SNVS_IN",
        "VDDA_ADC_3P3",
        "NVCC_EMC",
        "NVCC_GPIO",
        "NVCC_SD0",
        "NVCC_SD1",
    ):
        for ball in by_name[rail]:
            assert mcu.nets[ball] == "VDD_3V3", (rail, ball)
    for ball in by_name["VDD_SOC_IN"]:
        assert mcu.nets[ball] == "VDD_SOC", ball
    for ball in by_name["VSS"] + by_name["DCDC_GND"] + by_name["NGND_KEL0"]:
        assert mcu.nets[ball] == "GND", ball
    # VDD_SNVS_IN shorted to VDD_HIGH_IN satisfies the power-up sequence (DS sec. 4.2.1.1)
    assert mcu.nets[by_name["VDD_SNVS_IN"][0]] == mcu.nets[by_name["VDD_HIGH_IN"][0]]


def test_internal_ldo_outputs_are_never_driven(m, mcu, rows):
    """DS sec. 4.2.2: "The *_CAP signals should not be powered externally"."""
    caps_only = ("VDD_HIGH_CAP", "VDD_SNVS_CAP", "VDD_USB_CAP", "NVCC_PLL")
    by_name = {r["name"]: r["ball"] for r in rows}
    for rail in caps_only:
        net = mcu.nets[by_name[rail]]
        assert net == rail, rail
        others = [
            (p.ref, p.value)
            for p in m.parts
            if p.ref != "U1" and net in p.nets.values() and not p.ref.startswith("C")
        ]
        assert not others, (rail, others)
        assert [r["kicad_type"] for r in rows if r["name"] == rail] == ["power_out"], rail


def test_signals_that_must_float_are_not_connected(mcu, rows):
    by_name = {r["name"]: r["ball"] for r in rows}
    for name in MUST_FLOAT:
        assert mcu.nets[by_name[name]] == "NC", name


def test_dcdc_inductor_and_pswitch_delay(m, mcu, rows):
    """HDG sec.3: 4.7-10 uH, Isat > 1 A, ESR < 0.2 Ohm; DCDC_PSWITCH delayed >= 1 ms after DCDC_IN."""
    by_name = collections.defaultdict(list)
    for r in rows:
        by_name[r["name"]].append(r["ball"])
    for ball in by_name["DCDC_LP"]:
        assert mcu.nets[ball] == "DCDC_LP"
    ind = [p for p in m.parts if p.ref.startswith("L") and set(p.nets.values()) == {"DCDC_LP", "VDD_SOC"}]
    assert len(ind) == 1, ind
    assert ind[0].value.startswith("10uH"), ind[0].value
    # DCDC_SENSE must see the regulated node, not the switch node
    assert mcu.nets[by_name["DCDC_SENSE"][0]] == "VDD_SOC"
    r_delay = [
        p for p in m.parts if p.ref.startswith("R") and set(p.nets.values()) == {"VDD_3V3", "DCDC_PSW"}
    ]
    c_delay = [p for p in m.parts if p.ref.startswith("C") and set(p.nets.values()) == {"DCDC_PSW", "GND"}]
    assert len(r_delay) == 1 and len(c_delay) == 1
    rc_s = 10e3 * 100e-9
    assert rc_s >= 1e-3, rc_s
    assert r_delay[0].value == "10k" and c_delay[0].value == "100n"


def test_decoupling_meets_the_hdg_minimum(m):
    """Count the capacitors the design actually places on each rail against HDG Table 2."""
    got = collections.defaultdict(collections.Counter)
    for p in m.parts:
        if not p.ref.startswith("C") or len(p.nets) != 2:
            continue
        nets = set(p.nets.values())
        if "GND" not in nets or len(nets) != 2:
            continue
        got[(nets - {"GND"}).pop()][p.value] += 1
    for net, need in HDG_DECOUPLING.items():
        for val, n in need.items():
            assert got[net][val] >= n, (net, val, got[net][val], n)


def test_crystals_and_xtali_bias(m, mcu, rows):
    """HDG Table 4: 24 MHz on XTALI/XTALO with a 2.2 M bias to GND, 32.768 kHz on RTC_XTALI/XTALO."""
    by_name = {r["name"]: r["ball"] for r in rows}
    assert mcu.nets[by_name["XTALI"]] == "XTAL24_I"
    assert mcu.nets[by_name["XTALO"]] == "XTAL24_O"
    assert mcu.nets[by_name["RTC_XTALI"]] == "XTAL32_I"
    assert mcu.nets[by_name["RTC_XTALO"]] == "XTAL32_O"
    bias = [p for p in m.parts if p.ref.startswith("R") and set(p.nets.values()) == {"XTAL24_I", "GND"}]
    assert len(bias) == 1 and bias[0].value == "2M", bias
    y1 = next(p for p in m.parts if p.ref == "Y1")
    y2 = next(p for p in m.parts if p.ref == "Y2")
    assert y1.value == "24MHz" and y2.value == "32.768kHz"
    assert set(y2.nets.values()) == {"XTAL32_I", "XTAL32_O"}, "no biasing resistor (HDG Table 4 #1)"
    loads = collections.Counter(p.nets["1"] for p in m.parts if p.value == "15p")
    for n in ("XTAL24_I", "XTAL24_O", "XTAL32_I", "XTAL32_O"):
        assert loads[n] == 1, (n, loads)


# ------------------------------------------------------------------ firmware fit
def test_console_is_lpuart1_on_the_rom_downloader_pads(core, m):
    """HDG Table 8: the ROM polls LPUART1 on GPIO_AD_B0_12/13, and the firmware's console is
    LPUART1 too, so one header serves both."""
    assert core.PINMAP["GPIO_AD_B0_12"][:2] == ("CONSOLE_TXD", "ALT2 LPUART1_TX")
    assert core.PINMAP["GPIO_AD_B0_13"][:2] == ("CONSOLE_RXD", "ALT2 LPUART1_RX")
    pulls = [set(p.nets.values()) for p in m.parts if p.value == "10k" and len(p.nets) == 2]
    assert {"CONSOLE_TXD", "VDD_3V3"} in pulls and {"CONSOLE_RXD", "VDD_3V3"} in pulls


def test_phy_control_lines_match_the_evkb_gpio_lines(core):
    """firmware-imxrt drives GPIO1_IO09 as the KSZ8081 reset and GPIO1_IO10 as its interrupt."""
    assert core.PINMAP["GPIO_AD_B0_09"][:2] == ("PHY_RST_B", "ALT5 GPIO1_IO09")
    assert core.PINMAP["GPIO_AD_B0_10"][:2] == ("PHY_INT_B", "ALT5 GPIO1_IO10")


def test_phy_is_strapped_to_mdio_address_two(m):
    """firmware-imxrt's PHY probe expects address 2. PHYAD0 has an on-chip pull-up, PHYAD1 an
    on-chip pull-down, so a 0 needs an external pull-down and a 1 an external pull-up."""
    pairs = [(p.value, set(p.nets.values())) for p in m.parts if p.ref.startswith("R")]
    assert ("1k5", {"PHY_AD0", "GND"}) in pairs, "PHYAD0 forced low"
    assert ("4k7", {"PHY_AD1", "VDD_3V3"}) in pairs, "PHYAD1 forced high"
    assert not any(n == {"PHY_AD2", "VDD_3V3"} for _v, n in pairs), "PHYAD2 keeps its pull-down"


def test_phy_is_strapped_to_rmii_and_clocked_from_the_mac(m, core):
    """CONFIG[2:0] = 001 is RMII (000 is "reserved - not used" and all three straps have on-chip
    pull-downs). In 50 MHz mode XI takes the MAC's ENET_REF_CLK and XO/REF_CLK are no-connects, so
    the PHY needs no crystal of its own."""
    pairs = [(p.value, set(p.nets.values())) for p in m.parts if p.ref.startswith("R")]
    assert ("4k7", {"PHY_CONFIG0", "VDD_3V3"}) in pairs
    phy = next(p for p in m.parts if p.ref == "U2")
    assert phy.nets["9"] == "RMII_REFCLK", "XI from the MAC"
    assert phy.nets["8"] == "NC" and phy.nets["19"] == "NC", "XO and REF_CLK unused at 50 MHz"
    assert core.PINMAP["GPIO_B1_10"][:2] == ("RMII_REFCLK", "ALT6 ENET_REF_CLK")
    assert not [p for p in m.parts if p.value == "25MHz"], "no PHY crystal on this variant"


def test_boot_flash_is_qspi_nor_on_flexspi_a(m, core):
    flash = next(p for p in m.parts if p.ref == "U3")
    assert flash.lcsc == "C97521" and flash.value.startswith("W25Q128JV")
    # standard serial-NOR SOIC-8 pinout
    assert flash.nets == {
        "1": "FLASH_CS_B",
        "2": "FLASH_D1",
        "3": "FLASH_D2",
        "4": "GND",
        "5": "FLASH_D0",
        "6": "FLASH_SCLK",
        "7": "FLASH_D3",
        "8": "VDD_3V3",
    }
    for pad, (net, alt, _why) in core.PINMAP.items():
        if net.startswith("FLASH_"):
            assert alt.startswith("ALT1 FLEXSPIA_"), (pad, alt)
    assert not [p for p in m.parts if "HyperFlash" in p.value]


def test_no_sdram_and_no_second_dram_rail(m, core):
    """The RT1062's 1 MB OCRAM is the memory: no SEMC SDRAM is fitted, by decision."""
    assert not [p for p in m.parts if "SDRAM" in p.value or "LPDDR" in p.value]
    semc = [pad for pad, (_n, alt, _w) in core.PINMAP.items() if "SEMC" in alt]
    assert not semc, semc
