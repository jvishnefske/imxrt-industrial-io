"""tools/postprocess_route.py: after post-processing a board, every economy/stackup invariant audit is zero and
KiCad DRC (project rules, refill-free) reports 0 errors; the --check audit exit code reflects violations.

The committed rex.kicad_pcb is copied (with .kicad_pro/.kicad_dru) to a temp dir; the sources are only read.
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

BOARD_DIR = Path(__file__).resolve().parent.parent
PCB = BOARD_DIR / 'rex.kicad_pcb'

TOOL = BOARD_DIR / 'tools' / 'postprocess_route.py'
KPY = BOARD_DIR / 'tools' / 'kpy_geo.sh'
INT_KEYS = ('gnd_plane_tracks', 'in3_signal_tracks', 'untented_vias', 'undersized_vias', 'vias_in_pads',
            'undersized_power_tracks')


def _run(*args):
    return subprocess.run([str(KPY), str(TOOL), *map(str, args)], capture_output=True, text=True, timeout=900)


def _json(stdout):
    return json.loads(stdout[stdout.index('{'):])


@pytest.fixture(scope='module')
def work(tmp_path_factory):
    d = tmp_path_factory.mktemp('pp')
    for ext in ('kicad_pcb', 'kicad_pro', 'kicad_dru'):
        shutil.copy(BOARD_DIR / f'rex.{ext}', d / f'rex.{ext}')
    return d


@pytest.fixture(scope='module')
def processed(work):
    out = work / 'out'
    out.mkdir()
    for ext in ('kicad_pro', 'kicad_dru'):
        shutil.copy(work / f'rex.{ext}', out / f'rex.{ext}')
    r = _run(work / 'rex.kicad_pcb', '--out', out / 'rex.kicad_pcb')
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    return out / 'rex.kicad_pcb', _json(r.stdout)


def test_after_audit_is_clean(processed):
    _, res = processed
    assert all(res['after'][k] == 0 for k in INT_KEYS), res['after']
    assert res['after']['undersized_power_nets'] == []


def test_check_mode_passes_on_processed_board(processed):
    path, _ = processed
    r = _run(path, '--check')
    assert r.returncode == 0, r.stdout[-1500:]
    assert all(_json(r.stdout)[k] == 0 for k in INT_KEYS)


def test_check_mode_fails_on_unprocessed_board(work):
    """The committed board still has undersized power tracks, so --check must exit non-zero."""
    r = _run(PCB, '--check')
    assert r.returncode == 1
    assert _json(r.stdout)['undersized_power_tracks'] > 0


def test_processed_board_has_no_drc_errors(processed, tmp_path):
    path, _ = processed
    rep = tmp_path / 'drc.json'
    subprocess.run(['kicad-cli', 'pcb', 'drc', '--severity-error', '--format', 'json', '-o', str(rep), str(path)],
                   capture_output=True, text=True, timeout=900, check=True)
    assert json.loads(rep.read_text())['violations'] == []
