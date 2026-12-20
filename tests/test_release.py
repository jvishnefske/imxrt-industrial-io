"""tools/release.py, the release-package builder behind .github/workflows/release.yml.

kicad-cli and tools/fab.py are replaced by a fake runner here, so every branch of the fab gate
(included / review-only / DRC-failed) and the asset ordering and validation run in milliseconds
with no KiCad. fab.gate and fab.drc_counts are the REAL ones -- the fake only writes the files
tools/fab.py would write. The workflow itself was exercised against the real tools; see the PR.
"""

import json
import subprocess
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

import fab
import release

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 16


def _drc(errors, unconnected, warnings=3):
    return {
        "violations": [{"severity": "error"}] * errors + [{"severity": "warning"}] * warnings,
        "unconnected_items": [{}] * unconnected,
    }


def _arg(cmd, flag):
    return cmd[[str(c) for c in cmd].index(flag) + 1]


class FakeRun:
    """Stand-in for subprocess: records commands, writes the files the real tools would."""

    def __init__(self, tmp_path, errors=0, unconnected=0, fail_cmd=None, corrupt=None, fab_crash=False):
        self.errors, self.unconnected = errors, unconnected
        self.fail_cmd, self.corrupt, self.fab_crash = fail_cmd, corrupt, fab_crash
        self.cmds = []
        self.pinmap = tmp_path / "pinmap-src.md"
        self.pinmap.write_text("# pinmap\n")

    def __call__(self, cmd, **kw):
        cmd = [str(c) for c in cmd]
        self.cmds.append(cmd)
        ok = SimpleNamespace(returncode=0, stdout="", stderr="")
        if self.fail_cmd and self.fail_cmd in " ".join(cmd):
            return SimpleNamespace(returncode=1, stdout="", stderr="boom")
        if cmd[1].endswith("fab.py"):
            return self._fab(cmd)
        if cmd[1].endswith("pinmap_doc.py"):
            return ok
        out = Path(_arg(cmd, "-o"))
        out.parent.mkdir(parents=True, exist_ok=True)
        if out.suffix == ".png":
            body = PNG
        elif out.suffix == ".svg":
            body = b"<?xml version='1.0'?><svg/>"
        else:
            body = b"%PDF-1.5\n"
        if self.corrupt and out.name == self.corrupt:
            body = b"Error: could not load board" if out.suffix != ".pdf" else b""
        out.write_bytes(body)
        return ok

    def _fab(self, cmd):
        out = Path(_arg(cmd, "--out"))
        strict = _arg(cmd, "--strict") == "true"
        out.mkdir(parents=True, exist_ok=True)
        (out / f"{fab.NAME}.drc.json").write_text(json.dumps(_drc(self.errors, self.unconnected)))
        if self.fab_crash:
            return SimpleNamespace(returncode=1, stdout="", stderr="no LCSC number")
        msg = fab.gate(self.errors, self.unconnected, strict)
        if msg:
            return SimpleNamespace(returncode=1, stdout="", stderr=f"FAIL: {msg}")
        for n in ("bom", "cpl", "bom-manual"):
            (out / f"{fab.NAME}-{n}.csv").write_text("a,b\n1,2\n")
        (out / "MANIFEST.txt").write_text("manifest\n")
        with zipfile.ZipFile(out / f"{fab.NAME}-gerbers.zip", "w") as z:
            z.writestr("x.gbr", "G04*")
        return SimpleNamespace(returncode=0, stdout="", stderr="")


def build(tmp_path, **kw):
    run = FakeRun(tmp_path, **{k: v for k, v in kw.items() if k != "routed"})
    out, work = tmp_path / "dist", tmp_path / "work"
    v = release.package(
        tmp_path / "b.kicad_pcb",
        kw.get("routed", False),
        out,
        work,
        "v1.2.3",
        run=run,
        commit="abc123",
        stamp="2026-01-01T00:00:00Z",
        sch=tmp_path / "s.kicad_sch",
        pinmap_src=run.pinmap,
    )
    return v, run, out


def names(out):
    return sorted(p.name for p in (out / "assets").iterdir())


# ---------------------------------------------------------------- the three gate outcomes


def test_fully_routed_clean_board_attaches_the_fab_zip_and_manifest(tmp_path):
    v, run, out = build(tmp_path, routed=True)
    assert (v.state, v.fab_included) == ("included", True)
    got = names(out)
    assert "13-imx8nano-gerbers.zip" in got and "12-MANIFEST.txt" in got
    assert len(got) == 13
    assert (
        out.joinpath("release-title.txt")
        .read_text()
        .startswith("v1.2.3 — ✅ fab package included — 0 errors, 0 unconnected")
    )
    # one fab run only: the strict run is the gate and already has BOM/CPL
    assert sum(c[1].endswith("fab.py") for c in run.cmds) == 1


def test_unrouted_board_withholds_zip_but_keeps_bom_cpl_and_viewables(tmp_path):
    v, run, out = build(tmp_path, unconnected=7)
    assert (v.state, v.fab_included, v.unconnected) == ("review", False, 7)
    got = names(out)
    assert not any("gerbers" in n or "MANIFEST" in n for n in got)
    assert {
        "08-imx8nano-bom.csv",
        "09-imx8nano-cpl.csv",
        "01-render-iso.png",
        "06-schematic.pdf",
        "11-imx8nano.drc.json",
    } <= set(got)
    modes = [_arg(c, "--strict") for c in run.cmds if c[1].endswith("fab.py")]
    assert modes == ["true", "false"]  # the gate first, then the review run
    notes = out.joinpath("release-notes.md").read_text()
    assert "review only — 7 unconnected" in out.joinpath("release-title.txt").read_text()
    assert "Fab package withheld: board is not fully routed (7 unconnected items)" in notes
    assert "| 0 | 3 | 7 |" in notes and "`abc123`" in notes
    assert "Not attached: `MANIFEST.txt`, `imx8nano-gerbers.zip`" in notes


def test_drc_errors_withhold_zip_and_bom_cpl_but_still_publish_viewables(tmp_path):
    v, _, out = build(tmp_path, errors=4, unconnected=0)
    assert v.state == "failed"
    got = names(out)
    assert not any(n.endswith(("bom.csv", "cpl.csv", ".zip")) for n in got)
    assert "11-imx8nano.drc.json" in got and "01-render-iso.png" in got
    notes = out.joinpath("release-notes.md").read_text()
    assert "❌ DRC failed — 4 errors" in notes and "board has 4 DRC error(s)" in notes
    assert json.loads(out.joinpath("verdict.json").read_text())["fab_included"] is False


def test_errors_and_unconnected_together_is_still_a_failure_not_review(tmp_path):
    v, _, _ = build(tmp_path, errors=1, unconnected=9)
    assert v.state == "failed"


def test_strict_gate_is_fabs_gate_not_a_second_implementation(tmp_path):
    # unconnected alone: strict fails, non-strict passes -- the one rule release.py relies on
    assert fab.gate(0, 5, True) and fab.gate(0, 5, False) is None
    assert fab.gate(1, 0, False) and fab.gate(0, 0, True) is None
    v, _, _ = build(tmp_path, unconnected=1)
    assert not v.fab_included


# ---------------------------------------------------------------- ordering and validation


def test_assets_are_numbered_in_viewable_first_priority_order(tmp_path):
    _, _, out = build(tmp_path, routed=True)
    got = names(out)
    assert got == sorted(got)  # prefix sorts == priority
    kinds = [n.rsplit(".", 1)[1] for n in got]
    assert kinds[:3] == ["png"] * 3 and kinds[3:5] == ["svg"] * 2 and kinds[5] == "pdf"
    assert got[6].endswith(".md") and got[-1].endswith(".zip")
    assert json.loads(out.joinpath("verdict.json").read_text())["assets"] == got


def test_render_and_export_commands_are_the_documented_ones(tmp_path):
    _, run, _ = build(tmp_path)
    joined = [" ".join(c) for c in run.cmds]
    assert any("pcb render --perspective --rotate -45,0,45" in c for c in joined)
    assert any("pcb render --side top" in c for c in joined)
    assert any("pcb render --side bottom" in c for c in joined)
    top = next(c for c in joined if "pcb-top.svg" in c)
    bot = next(c for c in joined if "pcb-bottom.svg" in c)
    assert "--layers F.Cu,F.Mask,F.Silkscreen,Edge.Cuts" in top and "--mirror" not in top
    assert "--layers B.Cu,B.Mask,B.Silkscreen,Edge.Cuts" in bot and "--mirror" in bot
    assert any("sch export pdf" in c for c in joined)


@pytest.mark.parametrize("bad", ["render-top.png", "pcb-top.svg", "schematic.pdf"])
def test_a_corrupt_asset_fails_the_build_instead_of_publishing(tmp_path, bad):
    with pytest.raises(RuntimeError, match=bad):
        build(tmp_path, corrupt=bad)


def test_a_failing_render_command_is_fatal(tmp_path):
    with pytest.raises(RuntimeError, match="boom"):
        build(tmp_path, fail_cmd="pcb render --side bottom")


def test_fab_failing_outside_its_gate_is_a_build_error_not_a_review_release(tmp_path):
    with pytest.raises(RuntimeError, match="outside its DRC gate"):
        build(tmp_path, fab_crash=True)


@pytest.mark.parametrize(
    "kind,good,bad",
    [
        ("png", PNG, b"not a png"),
        ("pdf", b"%PDF-1.7", b"<html>"),
        ("svg", b"<?xml?><svg/>", b"<html/>"),
        ("text", "héllo\n".encode(), b"\xff\xfe\x00\x00" * 200),
    ],
)
def test_check_asset_accepts_the_format_and_rejects_impostors(tmp_path, kind, good, bad):
    g, b = tmp_path / "g", tmp_path / "b"
    g.write_bytes(good)
    b.write_bytes(bad)
    assert release.check_asset(g, kind) is None
    assert release.check_asset(b, kind)
    e = tmp_path / "e"
    e.write_bytes(b"")
    assert release.check_asset(e, kind) == "empty"
    assert release.check_asset(tmp_path / "nope", kind) == "missing"


def test_check_asset_zip(tmp_path):
    z = tmp_path / "z.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("a", "b")
    assert release.check_asset(z, "zip") is None
    z.write_bytes(b"PK nope")
    assert release.check_asset(z, "zip") == "not a zip"


def test_pick_board_prefers_a_routed_board_when_one_exists(tmp_path):
    (tmp_path / "kicad").mkdir()
    assert release.pick_board(tmp_path) == (tmp_path / release.GENERATED_BOARD, False)
    (tmp_path / release.ROUTED_BOARD).write_text("")
    assert release.pick_board(tmp_path) == (tmp_path / release.ROUTED_BOARD, True)


def test_every_asset_has_a_unique_priority_and_prefix():
    prios = [p for p, *_ in release.ASSETS]
    assert prios == sorted(set(prios)) == list(range(1, len(prios) + 1))
    assert len({release.asset_name(n) for _, n, _, _ in release.ASSETS}) == len(prios)


def test_notes_for_a_routed_board_and_run_link():
    v = release.Verdict(0, 5, 0, True)
    notes = release.release_notes(
        tag="v1",
        commit="c",
        board="kicad/x.routed.kicad_pcb",
        routed=True,
        verdict=v,
        attached=["render-iso.png"],
        stamp="t",
        run_url="https://example/run/1",
    )
    assert "— routed" in notes and "[workflow run](https://example/run/1)" in notes
    assert "passed the full gate" in notes and "0 DRC errors" in notes


def test_main_runs_end_to_end_with_the_default_board_choice(tmp_path, monkeypatch):
    # main(): board resolution + summary printing; package() is covered above
    seen = {}

    def fake_package(board, routed, out, work, tag, **kw):
        seen.update(board=board, routed=routed, tag=tag)
        (Path(out) / "assets").mkdir(parents=True)
        (Path(out) / "assets" / "01-x.png").write_bytes(PNG)
        return release.Verdict(0, 0, 3, False)

    monkeypatch.setattr(release, "package", fake_package)
    assert release.main(["--out", str(tmp_path / "o"), "--tag", "t9"]) == 0
    assert seen["tag"] == "t9" and seen["board"].name == "imx8nano.kicad_pcb"
    assert seen["routed"] is False
    assert release.main(["--out", str(tmp_path / "o2"), "--board", str(tmp_path / "a.routed.kicad_pcb")]) == 0
    assert seen["routed"] is True


def test_headless_env_drops_display_variables(monkeypatch):
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    env = release._headless_env()
    assert "DISPLAY" not in env and "WAYLAND_DISPLAY" not in env


def test_default_run_executes_and_captures(tmp_path):
    r = release.default_run([sys.executable, "-c", "print('hi')"])
    assert r.returncode == 0 and r.stdout.strip() == "hi"
    assert isinstance(r, subprocess.CompletedProcess)
