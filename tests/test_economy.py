"""JLCPCB Economic-PCBA BOM invariants (docs/economy-bom.md).

Economic PCBA loads *basic* parts and *preferred* extended parts free and charges a feeder fee
per unique *extended* part. So: every passive and discrete is basic unless it is listed below with
the reason no basic part can do the job, every non-basic line is listed at all, and the circuit
changes that bought the basic parts -- the all-ceramic TPS5430 output filter, the two-chip RS-422
port, the shunt USB ESD array -- are checked on the parts the design actually places.
"""

import csv
import importlib.util
import io
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "design"))
import buck_comp  # noqa: E402
import jlc_class  # noqa: E402

# Every BOM line that is not a JLC basic part: LCSC -> (class, why it stays). `class` is what
# tools/jlc_class.py read from JLC's library; a line that changes class fails here until someone
# has looked at it. Keep in step with docs/economy-bom.md "Remaining non-basic lines".
NOT_BASIC = {
    # --- preferred extended: no loading fee on Economic PCBA ---
    "C7420347": (
        "preferred",
        "HL2310A 60 V 3 A N-FET. The basic N-FETs are the 2N7002 (115 mA) "
        "and the AO3400A (30 V, below the 53.3 V TVS clamp)",
    ),
    "C12084": ("preferred", "SN65HVD230 3.3 V CAN transceiver; the basic library has no CAN part"),
    "C18229": (
        "preferred",
        "LM2904DR2G, the 4-20 mA loop driver: LM358DR2G (basic) is the same die "
        "at 0-70 C, so the -40..+105 C grade is the preferred one",
    ),
    "C19077587": ("preferred", "SMBJ33CA 24 V rail TVS; the basic TVS parts stop at 6.5 V standoff"),
    "C7420376": (
        "preferred",
        "SRV05-4 USB ESD array; the basic library has no low-capacitance array (PSM712 is 75 pF)",
    ),
    # --- extended, SMT: one loading fee each ---
    "C2990557": ("extended", "MIMXRT1062CVL5B, the processor"),
    "C89763": ("extended", "KSZ8081RNBCA RMII PHY; no Ethernet PHY is basic or preferred"),
    "C70590": (
        "extended",
        "24 MHz 3225 crystal; the basic crystals are 8/12/16/25 MHz and "
        "32.768 kHz, the only preferred one 11.0592 MHz",
    ),
    "C165948": ("extended", "USB-C receptacle; JLC has no basic or preferred connector at all"),
    "C585350": ("extended", "microSD socket; no basic or preferred connector"),
    "C160404": (
        "extended",
        "SM04B-SRSS-TB, the Qwiic / STEMMA QT connector J4; every 4-pin 1 mm SH-style "
        "part at JLC is extended (live sweep of ~1 100 hits, docs/economy-bom.md)",
    ),
    "C168076": (
        "extended",
        "FNR6045S100MT 10 uH 3.2 A, the one inductor of both converters; the "
        "basic and preferred inductors are multilayer chips of 3-50 mA",
    ),
    # --- extended, through-hole: hand-soldered, no feeder to load ---
    "C464622": ("extended", "Amphenol DIN 41612 C/2 backplane header (THT)"),
    "C2942265": ("extended", "Glgnet 12-port RJ45 block (THT)"),
}
PASSIVE = ("R", "C", "L", "D", "Y", "FB")
# The passives and discretes that could not be made basic. Anything else in PASSIVE must be basic.
PASSIVE_EXCEPTIONS = {"C19077587", "C70590", "C168076"}
# What the card pays a feeder fee for on Economic PCBA: the extended lines that go through the
# pick-and-place. The two through-hole connectors are extended too, but hand-fitted
# (tools/fab.py MANUAL_REFS), so they load no feeder.
EXTENDED_THT = {"C464622", "C2942265"}
EXTENDED_SMT_MAX = 7
# Lines this rework removed. None may come back as a BOM line without the count above moving.
REMOVED = {
    "C478093": "MCP4728 DAC, with the six 4-20 mA outputs",
    "C882648": "TLV9302 op-amp, with the six 4-20 mA outputs",
    "C38117": "SWPA4030S 10 uH -> the shared FNR6045S100MT (and no longer listed by JLC)",
    "C83374": "SWPA6045S 15 uH -> the shared FNR6045S100MT (and no longer listed by JLC)",
    "C2849537": "PNLS6045-100M 10 uH 4.5 A -> FNR6045S100MT C168076 (owner's part number)",
}


def _bom():
    return list(csv.DictReader(open(ROOT / "bom/unique_parts.csv", newline="")))


@pytest.fixture(scope="module")
def m():
    spec = importlib.util.spec_from_file_location("imx8nano_design", ROOT / "design/imx8nano.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# --------------------------------------------------------------- the class column
def test_every_bom_line_carries_a_verified_class():
    for r in _bom():
        assert r["jlc_class"] in jlc_class.CLASSES, (r["value"], r["jlc_class"])


def test_no_rationale_claims_a_class_in_prose():
    """The old BOM said '(JLC basic)' in the comment of parts that were extended and the reverse.
    The class lives in its own column, where tools/jlc_class.py can check it."""
    for r in _bom():
        assert not re.search(r"\(JLC (basic|preferred|extended)\)", r["rationale"]), r["value"]


def test_every_non_basic_line_is_declared_with_its_reason():
    rows = {r["lcsc"]: r for r in _bom()}
    non_basic = {code for code, r in rows.items() if r["jlc_class"] != "basic"}
    assert non_basic == set(NOT_BASIC), non_basic ^ set(NOT_BASIC)
    for lcsc, (cls, why) in NOT_BASIC.items():
        assert rows[lcsc]["jlc_class"] == cls, (lcsc, rows[lcsc]["jlc_class"], cls)
        assert len(why) > 20, lcsc


def test_the_4_20ma_parts_are_not_extended():
    """The owner's rule for the DAC and the op-amp: basic or promotional (preferred) parts only.
    The MCP4728 (C478093) and the TLV9302 (C882648) are extended and stay out; the replacements
    are the LM2904 (preferred) and, for its 8.6 V rail, the CJ431 (basic)."""
    rows = {r["lcsc"]: r["jlc_class"] for r in _bom()}
    assert rows["C18229"] == "preferred" and rows["C3113"] == "basic"
    assert not {"C478093", "C882648"} & set(rows)


def test_the_extended_smt_lines_are_the_seven_that_are_left():
    """The number Economic PCBA bills: 7 lines x $3.07. MCU, PHY, 24 MHz crystal, USB-C, microSD,
    the Qwiic connector and the one inductor. (Six before the Qwiic connector was asked for.)"""
    ext = {c for c, (cls, _why) in NOT_BASIC.items() if cls == "extended"} - EXTENDED_THT
    assert ext == {"C2990557", "C89763", "C70590", "C165948", "C585350", "C160404", "C168076"}
    assert len(ext) == EXTENDED_SMT_MAX
    rows = {r["lcsc"] for r in _bom()}
    assert not rows & set(REMOVED), rows & set(REMOVED)


def test_one_inductor_part_serves_both_converters(m):
    """Owner's rule: the same inductor part on every switching converter. One BOM line, two placed,
    one on the RT1062's on-chip DCDC and one on the TPS5430."""
    rows = [r for r in _bom() if r["ref_class"] == "L"]
    assert len(rows) == 1 and rows[0]["lcsc"] == "C168076", rows
    ls = [p for p in m.parts if p.ref.startswith("L")]
    assert {p.lcsc for p in ls} == {"C168076"}
    assert sorted(frozenset(p.nets.values()) for p in ls) == sorted(
        [frozenset({"DCDC_LP", "VDD_SOC"}), frozenset({"BUCK_PH", "VDD_3V3"})]
    )
    # HDG sec. 3 for the on-chip DCDC: 4.7-10 uH, Isat > 1 A, ESR < 0.2 Ohm
    assert 4.7e-6 <= buck_comp.L_OUT <= 10e-6
    assert buck_comp.L_ISAT > 1.0 and buck_comp.L_DCR_MAX < 0.2


def _uh(value):
    """'10uH FNR6045S100MT' -> 1e-5"""
    return float(re.match(r"([\d.]+)uH", value).group(1)) * 1e-6


def test_the_placed_inductors_hold_the_tps5430_selection_rules_at_the_load_limit(m):
    """SLVS632 sec. 7.2.1.2.4.1, read off the PLACED parts: each placed L's value comes from its BOM
    value string and its ratings from buck_comp.INDUCTORS by LCSC number, at the worst input
    (28.8 V, 24 V + 20 %), the inductance at -20 % and the oscillator at its 400 kHz minimum.

    Reproduces the datasheet's own example first (12.5 uH, 3.003 A, 3.31 A), so the equations are
    the datasheet's. Then the finding of the C168076 swap, stated as numbers: 10 uH is the right
    VALUE (L_MIN, K_IND, the 10-100 uH range) but the 3.2 A saturation current is NOT enough for
    the regulator's full 3 A: the worst-corner peak is 3.57 A and Irms 3.0 A against 2.45 A. The
    card is therefore limited to the load the part holds with 20 % margin, I_LOAD_LIMIT = 2.0 A,
    which is more than twice what the card draws (0.7 A design point + 0.226 A Qwiic)."""
    assert buck_comp.l_min(19.8, 5.0, 0.2) == pytest.approx(12.5e-6, rel=0.01)
    # (equation (5) as printed gives 3.0054 A for the datasheet's own numbers; it prints 3.003)
    assert buck_comp.i_rms(19.8, 5.0, l_out=15e-6) == pytest.approx(3.003, abs=0.003)
    assert buck_comp.i_peak(19.8, 5.0, l_out=15e-6) == pytest.approx(3.31, abs=0.005)
    vin, vout = 28.8, 3.3
    placed = [p for p in m.parts if p.ref.startswith("L")]
    assert len(placed) == 2
    for p in placed:
        r = buck_comp.INDUCTORS[p.lcsc]  # KeyError: a part nobody has rated
        assert _uh(p.value) == pytest.approx(r["l"]), (p.ref, p.value)
        low = r["l"] * (1 - r["tol"])
        # K_IND = 0.3 at the load limit needs 9.74 uH: the nominal part clears it, the -20 % part does
        # not (ripple 46 % of the load at that corner, which is inside the peak-current check below)
        assert buck_comp.l_min(vin, vout, 0.3, i_out=buck_comp.I_LOAD_LIMIT) <= r["l"]
        assert 10e-6 <= r["l"] <= 100e-6, "inside the range the datasheet says the part is used with"

        def worst(i, low=low):
            return buck_comp.i_peak(vin, vout, i_out=i, l_out=low, f_sw=400e3)

        # at the regulator's full 3 A the part FAILS its margin -- said out loud, not hidden
        assert worst(buck_comp.I_OUT_MAX) == pytest.approx(3.57, abs=0.01)
        assert r["isat"] < worst(buck_comp.I_OUT_MAX), "3.2 A < 3.57 A: not a 3 A inductor"
        assert r["irms"] < buck_comp.i_rms(vin, vout, i_out=buck_comp.I_OUT_MAX)
        # at the load limit it holds 20 % saturation margin and the RMS rating
        lim = buck_comp.I_LOAD_LIMIT
        assert lim <= buck_comp.i_load_limit(r["isat"]) < lim + 0.1, buck_comp.i_load_limit(r["isat"])
        assert r["isat"] >= buck_comp.SAT_MARGIN * worst(lim) - 1e-9
        assert r["irms"] > buck_comp.i_rms(vin, vout, i_out=lim)
        # the card's worst case (0.7 A design point + the Qwiic cable's 226 mA) is far inside
        card = 0.7 + 0.226
        assert card < lim / 2 + 0.05
        assert r["isat"] > 2 * worst(card), "better than 2x"
        assert r["dcr_max"] < 0.2, "HDG sec. 3 for the on-chip DCDC: ESR < 0.2 Ohm"
        assert r["isat"] > 1.0, "HDG sec. 3: Isat > 1 A"
    # DCM boundary and K_IND at the load limit, nominal part: ripple / load, <= 0.3 as asked
    ripple = vout * (vin - vout) / (vin * buck_comp.L_OUT * buck_comp.F_SW)
    assert ripple / buck_comp.I_LOAD_LIMIT == pytest.approx(0.29, abs=0.01)
    # ... and what it does NOT do: the part saturates below the TPS5430's 4-6 A current limit, so a
    # dead short takes the inductor past Isat before the cycle-by-cycle limit trips -- by more than
    # the 4.5 A part it replaces (docs/economy-bom.md "One inductor")
    assert buck_comp.L_ISAT < buck_comp.I_LIMIT[0]


def test_every_passive_is_basic_or_a_declared_exception():
    for r in _bom():
        if r["ref_class"] not in PASSIVE:
            continue
        if r["lcsc"] in PASSIVE_EXCEPTIONS:
            assert r["jlc_class"] != "basic", f"{r['value']} is basic now: drop the exception"
        else:
            assert r["jlc_class"] == "basic", (r["value"], r["lcsc"], r["jlc_class"])
    assert PASSIVE_EXCEPTIONS <= {r["lcsc"] for r in _bom()}


# --------------------------------------------------------------- passive keep rule
# Owner rule (docs/passive-keep-rule.md): a passive stays only if it is JLC basic or the processor
# cannot boot without it. KEEP_RULE_CLASSES is the rule's scope (R, C, L, ferrite bead, crystal).
KEEP_RULE_CLASSES = ("R", "C", "L", "FB", "Y")
# LCSC -> (the doc line that makes it boot-required, the net sets each placed part may sit on).
# A placed part of that LCSC on any other nets is an optional use, which the rule does not allow.
BOOT_REQUIRED = {
    "C168076": (
        "HDG sec. 3 DC/DC external inductor 4.7~10 uH, Isat >1 A (L1); "
        "SLVS632L sec. 7.2.1.2.4 TPS5430 output filter inductor for VDD_3V3 (L2)",
        ({"DCDC_LP", "VDD_SOC"}, {"BUCK_PH", "VDD_3V3"}),
    ),
    "C70590": (
        "HDG Table 4 #2: 24 MHz fundamental-mode crystal between XTALI and XTALO",
        ({"XTAL24_I", "XTAL24_O", "GND"},),
    ),
}


def _keep_rule_rows():
    return [r for r in _bom() if r["ref_class"] in KEEP_RULE_CLASSES]


def test_passive_keep_rule():
    rows = _keep_rule_rows()
    assert rows
    for r in rows:
        if r["lcsc"] in BOOT_REQUIRED:
            assert r["jlc_class"] != "basic", f"{r['value']} is basic now: drop it from BOOT_REQUIRED"
        else:
            assert r["jlc_class"] == "basic", (
                f"{r['value']} ({r['lcsc']}) is {r['jlc_class']}: passives must be basic or "
                "boot-required with a cited doc line (docs/passive-keep-rule.md)"
            )
    assert set(BOOT_REQUIRED) <= {r["lcsc"] for r in rows}
    # every boot-required passive is also a declared non-basic line with its economy reason
    assert set(BOOT_REQUIRED) <= set(NOT_BASIC)


def test_boot_required_passives_sit_on_the_boot_path(m):
    by_ref = {p.ref: p for p in m.parts}
    for lcsc, (_why, allowed) in BOOT_REQUIRED.items():
        placed = [p for p in m.parts if p.lcsc == lcsc and not p.dnp]
        assert placed, lcsc
        for p in placed:
            assert set(p.nets.values()) in [set(a) for a in allowed], (p.ref, lcsc, p.nets)
    # ... and those nets really are the boot path: the DCDC inductor ends on U1's DCDC_LP, the buck
    # inductor on the TPS5430's switch node and the rail U1's DCDC_IN/VDD_HIGH_IN take, the
    # crystal on U1's XTALI/XTALO.
    u1 = set(by_ref["U1"].nets.values())
    assert {"DCDC_LP", "VDD_SOC", "VDD_3V3", "XTAL24_I", "XTAL24_O"} <= u1
    buck = [p for p in m.parts if p.lcsc == "C9864"]
    assert len(buck) == 1 and buck[0].nets["8"] == "BUCK_PH"


def test_passive_keep_doc_lists_every_passive_line(m):
    text = (ROOT / "docs/passive-keep-rule.md").read_text()
    seen = {}
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 7 and re.fullmatch(r"C\d+", cells[1]):
            seen[cells[1]] = cells
    rows = _keep_rule_rows()
    assert set(seen) == {r["lcsc"] for r in rows}, set(seen) ^ {r["lcsc"] for r in rows}
    fitted = {}
    for p in m.parts:
        if p.lcsc and not p.dnp:
            fitted[p.lcsc] = fitted.get(p.lcsc, 0) + 1
    for r in rows:
        _line, _lcsc, cls, _stock, n, _refs, verdict = seen[r["lcsc"]]
        assert cls == r["jlc_class"], (r["lcsc"], cls, r["jlc_class"])
        assert int(n) == fitted[r["lcsc"]], (r["lcsc"], n, fitted[r["lcsc"]])
        want = "keep: boot-required" if r["lcsc"] in BOOT_REQUIRED else "keep: basic"
        assert verdict == want, (r["lcsc"], verdict)
    total = sum(fitted[r["lcsc"]] for r in rows)
    assert f"{len(rows)} lines,\n{total} fitted parts" in text, (len(rows), total)


def test_every_placed_part_is_a_classified_bom_line(m):
    """The class column is about what gets built, so read it through the placed parts."""
    cls = {r["lcsc"]: r["jlc_class"] for r in _bom()}
    placed = {p.lcsc for p in m.parts if p.lcsc}
    assert placed == set(cls), placed ^ set(cls)
    for kind in ("R", "C"):
        bad = {
            (p.ref, p.value) for p in m.parts if p.ref.startswith(kind) and p.lcsc and cls[p.lcsc] != "basic"
        }
        assert not bad, bad


def test_the_economy_doc_lists_every_line_with_its_class():
    text = (ROOT / "docs/economy-bom.md").read_text()
    seen = {}
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 4 and re.fullmatch(r"C\d+", cells[1]) and cells[2] in jlc_class.CLASSES:
            seen[cells[1]] = cells[2]
    want = {r["lcsc"]: r["jlc_class"] for r in _bom()}
    assert seen == want, {
        k: (seen.get(k), want.get(k)) for k in set(seen) | set(want) if seen.get(k) != want.get(k)
    }


# --------------------------------------------------------------- tools/jlc_class.py
def _hit(code, lib, pref=False, stock=100):
    return dict(componentCode=code, componentLibraryType=lib, preferredComponentFlag=pref, stockCount=stock)


def test_classify_reads_the_library_type_and_the_preferred_flag():
    assert jlc_class.classify(_hit("C1", "base")) == "basic"
    assert jlc_class.classify(_hit("C1", "base", pref=True)) == "basic"
    assert jlc_class.classify(_hit("C2", "expand", pref=True)) == "preferred"
    assert jlc_class.classify(_hit("C3", "expand")) == "extended"
    assert jlc_class.classify(dict(componentCode="C4", componentLibraryType="expand")) == "extended"


def test_check_flags_a_wrong_class_and_an_unlisted_part():
    rows = [
        dict(lcsc="C1", value="10k", jlc_class="basic"),
        dict(lcsc="C2", value="tvs", jlc_class="basic"),
        dict(lcsc="C3", value="gone", jlc_class="extended"),
    ]
    live = {"C1": _hit("C1", "base", stock=7), "C2": _hit("C2", "expand", pref=True)}
    result = jlc_class.check(rows, fetch_fn=live.get)
    assert result[0] == ("C1", "10k", "basic", "basic", 7)
    assert jlc_class.mismatches(result) == [
        ("C2", "tvs", "basic", "preferred", 100),
        ("C3", "gone", "extended", None, None),
    ]


def test_fetch_picks_the_exact_part_out_of_the_search_hits(monkeypatch):
    """A search for C1234 also returns C12345; only the exact code counts. Retries on a socket
    error, because the endpoint drops a TLS handshake now and then."""
    calls = []

    class Reply(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def opener(req, timeout):
        calls.append(req.data)
        if len(calls) == 1:
            raise OSError("handshake timed out")
        hits = [_hit("C12345", "expand"), _hit("C1234", "base")]
        return Reply(json.dumps({"data": {"componentPageInfo": {"list": hits}}}).encode())

    monkeypatch.setattr(jlc_class.time, "sleep", lambda s: None)
    assert jlc_class.fetch("C1234", opener=opener)["componentLibraryType"] == "base"
    assert len(calls) == 2 and b'"C1234"' in calls[0]
    assert jlc_class.fetch("C999", opener=opener) is None


def test_main_writes_the_live_class_back(tmp_path, monkeypatch, capsys):
    p = tmp_path / "bom.csv"
    p.write_text('value,lcsc,jlc_class,rationale\n10k,C1,extended,"a, b"\ntvs,C2,basic,x\n')
    live = {"C1": _hit("C1", "base"), "C2": _hit("C2", "expand", pref=True)}
    monkeypatch.setattr(jlc_class, "fetch", live.get)
    assert jlc_class.main(["--csv", str(p)]) == 1
    assert "2 mismatch" in capsys.readouterr().out
    assert jlc_class.main(["--csv", str(p), "--write"]) == 0
    assert p.read_text() == ('value,lcsc,jlc_class,rationale\n10k,C1,basic,"a, b"\ntvs,C2,preferred,x\n')
    assert jlc_class.main(["--csv", str(p)]) == 0


# --------------------------------------------------------------- TPS5430, all-ceramic output
def _between(m, kind, a, b):
    return [
        p for p in m.parts if p.ref.startswith(kind) and len(p.nets) == 2 and set(p.nets.values()) == {a, b}
    ]


def _ohms(p):
    v = p.value.split()[0]
    for s, mul in (("R", 1.0), ("k", 1e3), ("M", 1e6)):
        if s in v:
            a, b = v.split(s)
            return (float(a) + (float(b) / 10 ** len(b) if b else 0.0)) * mul
    raise ValueError(p.value)


def _r(m, a, b):
    return [_ohms(p) for p in _between(m, "R", a, b)]


def _c(m, a, b):
    return sum(buck_comp.farads(p.value) for p in _between(m, "C", a, b))


@pytest.fixture(scope="module")
def loop(m):
    """The compensation network and the output capacitance, read off the placed parts."""
    # R1 = 1k5 || (10k + 10k)
    ra, rb, rc = _r(m, "VDD_3V3", "BUCK_FB"), _r(m, "VDD_3V3", "BUCK_FB_A"), _r(m, "BUCK_FB_A", "BUCK_FB")
    assert (len(ra), len(rb), len(rc)) == (1, 1, 1)
    r1 = buck_comp.parallel(ra[0], rb[0] + rc[0])
    # R2 = 1k5 || 1k5 + 120R || 120R
    top, bot = _r(m, "BUCK_FB", "BUCK_FB_B"), _r(m, "BUCK_FB_B", "GND")
    assert len(top) == 2 and len(bot) == 2
    assert not _r(m, "BUCK_FB", "GND"), "nothing else may load VSENSE to ground"
    r2 = buck_comp.parallel(*top) + buck_comp.parallel(*bot)
    # R3 = 120R || 120R
    za = _r(m, "BUCK_FB_Z", "GND")
    assert len(za) == 2
    r3 = buck_comp.parallel(*za)
    rail = [(p.value, p.lcsc) for p in _between(m, "C", "VDD_3V3", "GND")]
    return dict(
        r1=r1,
        r2=r2,
        r3=r3,
        c6=_c(m, "VDD_3V3", "BUCK_FB"),
        c7=_c(m, "BUCK_FB", "BUCK_FB_Z"),
        c4=_c(m, "BUCK_FB", "GND"),
        rail=rail,
    )


def test_farads_parses_the_bom_values():
    got = [buck_comp.farads(v) for v in ("10u/50V", "220n", "4u7", "15p", "22u/25V", "1n", "100n/50V")]
    assert got == pytest.approx([1e-5, 2.2e-7, 4.7e-6, 1.5e-11, 2.2e-5, 1e-9, 1e-7])
    with pytest.raises(ValueError):
        buck_comp.farads("10k")


def test_the_datasheet_example_reproduces():
    """SLVS632 sec. 7.2.3.2: 15 uH and an effective 100 uF give F_LC = 4109 Hz, Fp1 = 401 Hz,
    Fz1 = 2876 Hz, Fz2 = 10.3 kHz, and the minimum capacitor for 7 kHz is 34 uF. If these do not
    come out, the equations here are not the datasheet's."""
    assert buck_comp.co_min(15e-6) == pytest.approx(34e-6, rel=0.02)
    flc = buck_comp.f_lc(100e-6, 15e-6)
    assert flc == pytest.approx(4109, rel=0.001)
    t = buck_comp.targets(3.3, flc)
    assert (t["fp1"], t["fz1"], t["fz2"]) == pytest.approx((401, 2876, 10300), rel=0.005)
    ti = buck_comp.network(r1=10e3, r2=5.9e3, r3=549, c6=1500e-12, c7=0.1e-6)
    assert ti["v_out"] == pytest.approx(3.29, abs=0.01)
    # what TI's own standard values make of those targets: the band this board is held to below
    assert ti["fp1"] / t["fp1"] == pytest.approx(1.07, abs=0.01)
    assert ti["fz1"] / flc == pytest.approx(0.705, abs=0.005)
    assert ti["fz2"] / flc == pytest.approx(2.58, abs=0.01)


def test_buck_output_is_ceramic_and_on_basic_parts(m):
    """No polymer or electrolytic can anywhere: the 220 uF ESR capacitor is gone, and what is on
    the 3.3 V rail is MLCC from the basic library."""
    cls = {r["lcsc"]: r["jlc_class"] for r in _bom()}
    assert not [p.ref for p in m.parts if "C_Elec" in p.footprint or "polymer" in p.value]
    rail = _between(m, "C", "VDD_3V3", "GND")
    assert all(cls[p.lcsc] == "basic" for p in rail)
    bulk = [p for p in rail if p.value == "10u/50V"]
    assert len(bulk) == buck_comp.N_COUT == 8
    assert all(p.footprint.endswith("C_1206_3216Metric") for p in bulk)


def test_buck_lc_resonance_is_inside_the_datasheet_limit(loop):
    """F_LC <= 7 kHz -- at the estimated DC-bias derating, with 40 % of it taken away again, and
    with the inductor at the bottom of its +/-20 % at the same time. The last is what the eight
    output capacitors are for: six were enough behind 15 uH and are not behind 10 uH (6.6 kHz
    nominal, 7.4 kHz at -20 % L)."""
    nominal = buck_comp.effective_c(loop["rail"])
    assert 105e-6 < nominal < 130e-6, nominal
    assert buck_comp.f_lc(nominal) == pytest.approx(4650, rel=0.05)
    low = buck_comp.L_OUT * (1 - buck_comp.L_TOL)
    for scale in (0.6, 1.0, 1.2):
        c = buck_comp.effective_c(loop["rail"], scale)
        for l_out in (low, buck_comp.L_OUT, buck_comp.L_OUT * (1 + buck_comp.L_TOL)):
            assert c > buck_comp.co_min(l_out), (scale, l_out, c)
            assert buck_comp.f_lc(c, l_out) < buck_comp.F_LC_MAX, (scale, l_out)
    # the eight caps at the inductor are enough on their own, at either end of the inductor's
    # tolerance: the loop does not depend on the processor's decoupling being fitted
    alone = buck_comp.effective_c([c for c in loop["rail"] if c[0] == "10u/50V"])
    assert buck_comp.f_lc(alone, low) < buck_comp.F_LC_MAX
    six = alone * 6 / 8
    assert buck_comp.f_lc(six, low) > buck_comp.F_LC_MAX, "six would do: drop two"


def test_buck_compensation_poles_and_zeros_sit_where_the_datasheet_puts_them(loop):
    flc = buck_comp.f_lc(buck_comp.effective_c(loop["rail"]))
    want = buck_comp.targets(3.3, flc)
    got = buck_comp.network(loop["r1"], loop["r2"], loop["r3"], loop["c6"], loop["c7"])
    assert 2.3 <= got["fz2"] / flc <= 2.7, got["fz2"] / flc  # equation (20) and its band
    assert 0.6 <= got["fz1"] / flc <= 0.8, got["fz1"] / flc  # equation (19): 0.7
    assert 0.85 <= got["fp1"] / want["fp1"] <= 1.2, got["fp1"] / want["fp1"]  # TI's own: 1.07
    assert 0 < loop["c4"] <= loop["c6"] / 10 + 1e-15, "C4 must be small against C6"
    # Not TI's example scaled any more (that was for 15 uH): the values are equations (21)-(23)
    # solved for this board's F_LC, each within the tolerance of a 10 % capacitor of the exact
    # answer except R3, which is the nearest value three 120R can make.
    r12 = buck_comp.parallel(loop["r1"], loop["r2"])
    assert loop["c7"] == pytest.approx(1 / (2 * 3.141592653589793 * want["fp1"] * r12), rel=0.10)
    assert loop["c6"] == pytest.approx(1 / (2 * 3.141592653589793 * want["fz2"] * loop["r1"]), rel=0.10)
    assert loop["r3"] == pytest.approx(1 / (2 * 3.141592653589793 * want["fz1"] * loop["c7"]), rel=0.10)


def test_buck_output_voltage(loop):
    """3.3 V nominal within 1 %, and inside the 3.0-3.6 V every 3.3 V part on the board takes with
    the reference at its limits (1.202-1.239 V, SLVS632) and both divider arms 1 % the wrong way."""
    v = buck_comp.network(loop["r1"], loop["r2"], loop["r3"], loop["c6"], loop["c7"])["v_out"]
    assert v == pytest.approx(3.3, rel=0.01), v
    hi = 1.239 * (1 + loop["r1"] * 1.01 / (loop["r2"] * 0.99))
    lo = 1.202 * (1 + loop["r1"] * 0.99 / (loop["r2"] * 1.01))
    assert 3.2 < lo and hi < 3.42, (lo, hi)
    assert 3.3 / (loop["r1"] + loop["r2"]) < 0.002, "divider current"


def test_buck_output_ripple_with_ceramics(loop):
    """Capacitive ripple at the worst input, dI / (8 f C): millivolts, where the polymer's 30 mOhm
    made 11 mV of ESR ripple."""
    vin, f = 30.0, 500e3
    di = 3.3 * (1 - 3.3 / vin) / (buck_comp.L_OUT * f)
    alone = buck_comp.effective_c([c for c in loop["rail"] if c[0] == "10u/50V"], 0.6)
    assert di / (8 * f * alone) < 0.005, di / (8 * f * alone)


# --------------------------------------------------------------- RS-422 on two SP3485
# Datasheet figures of the substituted parts, keyed by LCSC so the checks read whatever part the
# design places: swap the part and either the figure fails or the key is missing.
RATING = {
    # MaxLinear SP3485: 3.3 V +/-5 %, receiver threshold +/-0.2 V over -7..+12 V common mode,
    # fail-safe on open inputs only, 10 Mbps
    "C8963": dict(mpn="SP3485EN-L/TR", vth=0.2, vcc_min=3.135, mbps=10.0),
    # hongjiacheng SRV05-4: VRWM 5.0 V, VBR >= 6.0 V at 1 mA, 1.0 pF I/O to GND per channel
    "C7420376": dict(mpn="SRV05-4", vrwm=5.0, vbr_min=6.0, c_io_pf=1.0, channels=4),
}


def test_rs422_idle_pair_reads_mark_through_the_bias_network(m):
    """The SP3485 is fail-safe on open inputs only. With the cable out, the 120 R termination holds
    the pair together, so the bias network has to put more than the 200 mV threshold across it --
    worst case: 3.3 V - 5 %, bias resistors 1 % high, termination 1 % low."""
    for port in "AB":
        rcv = [p for p in m.parts if p.ref.startswith("U") and p.nets.get("6") == f"RX{port}_P"]
        assert len(rcv) == 1
        part = RATING[rcv[0].lcsc]
        up = _r(m, "VDD_3V3", f"RX{port}_P")
        dn = _r(m, f"RX{port}_N", "GND")
        term = _r(m, f"RX{port}_P", f"RX{port}_N")
        assert len(up) == 2 and len(dn) == 2 and len(term) == 1, port
        assert not _r(m, "VDD_3V3", f"RX{port}_N") and not _r(m, f"RX{port}_P", "GND"), (
            "bias polarity: P up, N down = mark"
        )
        rup, rdn = buck_comp.parallel(*up), buck_comp.parallel(*dn)
        nominal = 3.3 * term[0] / (rup + term[0] + rdn)
        worst = part["vcc_min"] * term[0] * 0.99 / ((rup + rdn) * 1.01 + term[0] * 0.99)
        assert nominal == pytest.approx(0.244, abs=0.002)
        assert worst > part["vth"] * 1.1, worst


def test_usb_esd_array_is_a_shunt_on_one_net_per_line(m):
    """SRV05-4: four independent channels, not the USBLC6-2's two internally-linked pin pairs. So
    there is no 'processor side' net any more -- receptacle, array and ball share one net per data
    line, and each line uses two of the array's four channels."""
    by = {}
    for p in m.parts:
        for pin, net in p.nets.items():
            by.setdefault(net, set()).add(p.ref)
    for net in ("USB_DP_SOC", "USB_DN_SOC"):
        assert by[net] == {"J2", "U5", "U1"}, (net, by[net])
    assert "USB_DP" not in by and "USB_DN" not in by
    u5 = next(p for p in m.parts if p.ref == "U5")
    assert u5.lcsc == "C7420376"
    assert u5.nets["1"] == u5.nets["6"] == "USB_DP_SOC"
    assert u5.nets["3"] == u5.nets["4"] == "USB_DN_SOC"
    assert u5.nets["2"] == "GND" and u5.nets["5"] == "USB_VBUS"
    part = RATING[u5.lcsc]
    used = [pin for pin in "1346" if u5.nets[pin] != "NC"]
    assert len(used) == part["channels"]
    # pin 5 is the clamp rail and sits on VBUS: it must not break down at the 5.5 V a USB-C
    # source may present, and two channels per line must stay under the 3.5 pF of the ST USBLC6-2
    assert part["vbr_min"] > 5.5
    assert 2 * part["c_io_pf"] <= 3.5
