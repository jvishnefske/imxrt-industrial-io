"""CPL rotation coverage (docs/cpl-rotation.md): every assembled package has an explicit rule in
tools/jlc_rotations.csv, and the ones whose rule is not trusted are on tools/jlc_preview.csv, which
the fab manifest prints; plus the footprint-vs-JLC measurement logic behind both."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import fab  # noqa: E402
import jlc_footprint_rot as jr  # noqa: E402
from gen import bom  # noqa: E402


@pytest.fixture(scope="module")
def assembled():
    """{footprint name: sorted refs} of the JLC-assembled parts of the committed schematic."""
    lines = list(bom.schematic_lines(str(ROOT / "kicad/imx8nano.kicad_sch")))
    _rows, _manual, refs, _ = fab.jlc_bom(lines)
    out = {}
    for _v, fp, _lcsc, ref in lines:
        if ref in refs:
            out.setdefault(fab.short_footprint(fp), []).append(ref)
    return {k: sorted(v) for k, v in out.items()}, refs


def test_every_assembled_package_has_a_rule_or_is_listed_for_preview(assembled):
    pk, _refs = assembled
    rules, preview = fab.load_rotations(), fab.load_preview()
    bare = [p for p in pk if not fab.rotation_offset(p, rules)[1] and fab.needs_preview(p, preview) is None]
    assert bare == [], f"no rotation rule and not on tools/jlc_preview.csv: {bare}"


def test_every_assembled_package_has_an_explicit_rule_now(assembled):
    pk, _refs = assembled
    rules = fab.load_rotations()
    assert [p for p in pk if not fab.rotation_offset(p, rules)[1]] == []


def test_preview_list_is_not_stale(assembled):
    pk, _refs = assembled
    for rx, why in fab.load_preview():
        assert any(rx.search(p) for p in pk), f"{rx.pattern} matches no assembled package"
        assert len(why) > 20, rx.pattern


def test_new_parts_rotation_state(assembled):
    pk, refs = assembled
    rules, preview = fab.load_rotations(), fab.load_preview()
    off = lambda name: fab.rotation_offset(name, rules)[0]  # noqa: E731
    # C168076 inductor: nonpolar, measured 0 against its own EasyEDA footprint, no preview needed
    assert off("L_Sunlord_SWPA6045S") == 0 and fab.needs_preview("L_Sunlord_SWPA6045S", preview) is None
    # LM2904 (SOIC-8): FT, JKT and the measurement all say 270
    assert off("SOIC-8_3.9x4.9mm_P1.27mm") == 270
    assert fab.needs_preview("SOIC-8_3.9x4.9mm_P1.27mm", preview) is None
    # CJ431 (SOT-23): FT 180 = measured 180, JKT disagrees (-90): kept on the preview list
    assert off("SOT-23") == 180 and fab.needs_preview("SOT-23", preview)
    # J4 Qwiic JST SH: new measured rule 0; side-entry body direction goes to the preview
    jst = "JST_SH_SM04B-SRSS-TB_1x04-1MP_P1.00mm_Horizontal"
    assert jst in pk and pk[jst] == ["J4"]
    assert off(jst) == 0 and fab.needs_preview(jst, preview)
    # J5 (TC2050 pogo): copper only, never assembled, never in the CPL
    assert "J5" not in refs and not any("TC2050" in p for p in pk)


def test_the_four_measured_conflicts_stay_on_the_preview_list():
    preview = fab.load_preview()
    for pkg in (
        "SOT-23-6",
        "QFN-32-1EP_5x5mm_P0.5mm_EP3.1x3.1mm",
        "TI_SO-PowerPAD-8_ThermalVias",
        "USB_C_Receptacle_HRO_TYPE-C-31-M-12",
        "BGA-196_10x10mm_P0.65mm",
    ):
        assert fab.needs_preview(pkg, preview), pkg


def test_the_doc_names_every_assembled_package(assembled):
    pk, _refs = assembled
    doc = (ROOT / "docs/cpl-rotation.md").read_text()
    assert [p for p in pk if p not in doc] == []


def test_manifest_lists_the_preview_packages():
    txt = fab.manifest_text(
        board="b",
        commit="c",
        dirty=False,
        stamp="s",
        files=[("z.zip", 1, "0" * 64)],
        bom_lines=1,
        parts=1,
        manual=[],
        cpl_rows=1,
        pth=0,
        npth=0,
        gerbers=1,
        errors=0,
        warnings=0,
        unconnected=0,
        unmatched=[],
        preview=["SOT-23: reason"],
    )
    assert "need the JLC 3D preview" in txt and "SOT-23: reason" in txt
    assert "need the JLC 3D preview" not in fab.manifest_text(
        board="b",
        commit="c",
        dirty=False,
        stamp="s",
        files=[("z.zip", 1, "0" * 64)],
        bom_lines=1,
        parts=1,
        manual=[],
        cpl_rows=1,
        pth=0,
        npth=0,
        gerbers=1,
        errors=0,
        warnings=0,
        unconnected=0,
        unmatched=[],
    )


# ---------------------------------------------------------------- tools/jlc_footprint_rot.py

PCB = """
\t(footprint "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm"
\t\t(pad "1" smd roundrect
\t\t\t(at -2 -1)
\t\t\t(size 1 1))
\t\t(pad "2" smd roundrect
\t\t\t(at -2 1)
\t\t\t(size 1 1))
\t\t(pad "3" smd roundrect
\t\t\t(at 2 1)
\t\t\t(size 1 1))
\t)
\t(footprint "Other:X"
\t\t(pad "1" smd rect
\t\t\t(at 9 9)
"""


def _svg(pads):
    g = ""
    for n, x, y in pads:  # EasyEDA units are 10 mil: x_mm / 0.254
        g += (
            f'<g c_partid="part_pad" c_etype="pinpart" c_origin="{x / 0.254:.4f},{y / 0.254:.4f}" '
            f'layerid="1" number="{n}" net="" c_shapetype="group"></g>'
        )
    return f'<svg><g c_origin="0,0">{g}</g></svg>'


def test_kicad_pads_reads_only_the_named_footprint():
    assert jr.kicad_pads(PCB, "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm") == {
        "1": (-2.0, -1.0),
        "2": (-2.0, 1.0),
        "3": (2.0, 1.0),
    }
    with pytest.raises(KeyError):
        jr.kicad_pads(PCB, "Nope")


def test_jlc_pads_converts_units_and_skips_unnumbered():
    got = jr.jlc_pads(_svg([("1", 1.0, 2.0), ("", 5, 5)]))
    assert got == {"1": pytest.approx((1.0, 2.0), abs=1e-3)}


@pytest.mark.parametrize("offset", [0, 90, 180, 270])
def test_measure_recovers_a_known_offset_and_its_sign(offset):
    ours = {"1": (-2.0, -1.0), "2": (-2.0, 1.0), "3": (2.0, 1.0)}
    # JLC's footprint is ours rotated by -offset (CCW on screen): measure() must give back offset
    theirs = {n: jr._rot(p, (-offset) % 360) for n, p in ours.items()}
    r = jr.measure(ours, theirs)
    assert r["offset"] == offset and r["residual_mm"] < 1e-9 and not r["ambiguous"]


def test_soic_8_example_matches_the_database_value_270():
    """Our SOIC-8 has pin 1 top-left; EasyEDA's has it where a 90 degree turn puts it. The
    fab databases (FT and JKT agree) add 270, and so does the measurement: the sign convention
    of measure() is the databases'."""
    ours = {
        "1": (-2.7, -1.905),
        "2": (-2.7, -0.635),
        "3": (-2.7, 0.635),
        "4": (-2.7, 1.905),
        "5": (2.7, 1.905),
        "6": (2.7, 0.635),
        "7": (2.7, -0.635),
        "8": (2.7, -1.905),
    }
    theirs = {n: jr._rot(p, 90) for n, p in ours.items()}  # pin 1 moved 90 deg CCW on screen
    assert jr.measure(ours, theirs)["offset"] == 270


def test_symmetric_parts_are_flagged_ambiguous():
    two = {"1": (-1.0, 0.0), "2": (1.0, 0.0)}
    r = jr.measure(two, {"1": (-1.0, 0.0), "2": (1.0, 0.0)})
    assert r["offset"] == 0 and not r["ambiguous"]  # numbering breaks the tie
    sq = {"A": (0, 0), "B": (0, 0)}
    assert jr.measure(sq, sq)["ambiguous"]
    with pytest.raises(ValueError):
        jr.measure({"1": (0, 0)}, {"2": (0, 0)})


def test_fetch_svg_uses_the_product_page_link():
    seen = []

    def getter(url):
        seen.append(url)
        if "product/detail" in url:
            return '{"result": {"productModel": "M", "edaSvgInfo": {"pcbSvg": "//img/x.svg?t=1"}}}'
        return "<svg/>"

    assert jr.fetch_svg("C1", getter) == ("M", "<svg/>")
    assert seen == [jr.PRODUCT + "C1", "https://img/x.svg?t=1"]
