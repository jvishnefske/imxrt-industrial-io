"""safe_paths: command-line paths stay in the allowed directories."""

import os
import tempfile

import pytest

import safe_paths as S


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    """work/ is an allowed root; outside/ is not."""
    for d in ("work", "outside"):
        (tmp_path / d).mkdir()
    (tmp_path / "outside" / "secret.json").write_text("{}")
    monkeypatch.chdir(tmp_path / "work")
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(tmp_path / "work"))
    monkeypatch.delenv(S.ROOTS_ENV, raising=False)
    return tmp_path


def test_accepts_and_resolves_inside_the_working_directory(sandbox):
    assert S.checked_path("a/../b.json") == str(sandbox / "work" / "b.json")
    assert S.checked_path(".") == str(sandbox / "work")


def test_accepts_the_checkout_and_its_siblings(sandbox):
    assert S.checked_path(os.path.join(S.CHECKOUT, "kicad")).endswith("kicad")
    assert S.checked_path(os.path.join(os.path.dirname(S.CHECKOUT), "kopt", "x")).endswith("x")


def test_refuses_outside_dotdot_symlink_and_prefix_twin(sandbox):
    (sandbox / "work" / "link").symlink_to(sandbox / "outside")
    for p in ("../outside/secret.json", "link/secret.json", "../work-old/x", "/etc/passwd", "/"):
        with pytest.raises(SystemExit, match="outside the allowed"):
            S.checked_path(p)


def test_environment_adds_roots_but_never_the_filesystem_root(sandbox, monkeypatch):
    monkeypatch.setenv(S.ROOTS_ENV, os.pathsep.join(["", str(sandbox / "outside"), "/"]))
    assert S.checked_path("../outside/secret.json") == str(sandbox / "outside" / "secret.json")
    with pytest.raises(SystemExit, match="outside the allowed"):
        S.checked_path("/etc/passwd")


def test_nix_develop_tmpdir_allows_its_parent(sandbox, monkeypatch):
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(sandbox / "outside" / "nix-shell.Ab12"))
    assert S.checked_path(sandbox / "outside" / "x") == str(sandbox / "outside" / "x")


def test_names_are_not_options():
    assert S.checked_names("") == S.checked_names(None) == ""
    assert S.checked_names("DRAM_A0,DRAM_A1") == "DRAM_A0,DRAM_A1"
    for bad in ("--out=x", "-x", ",A0"):
        with pytest.raises(SystemExit, match="list of names"):
            S.checked_names(bad)


def test_seconds_become_plain_digits():
    assert S.checked_seconds(60.0) == "60.0"
    assert S.checked_seconds("1.5") == "1.5"


@pytest.mark.parametrize("bad", ["--out", "", 0, -1, 0.0001, float("nan"), float("inf")])
def test_seconds_refusals(bad):
    with pytest.raises(SystemExit, match="positive number of seconds"):
        S.checked_seconds(bad)
