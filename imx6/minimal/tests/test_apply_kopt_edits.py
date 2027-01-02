"""tools/apply_kopt_edits.py: a kopt write-back edits file is applied to a board through pcbnew, or refused whole.

The pure checks need no KiCad. The board tests run the tool on a copy of the committed rex.kicad_pcb in a temp dir.
"""
import copy
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'tools'))
import apply_kopt_edits as ake  # noqa: E402

BOARD = HERE.parent / 'rex.kicad_pcb'
TOOL = HERE.parent / 'tools' / 'apply_kopt_edits.py'
KPY = HERE.parent / 'tools' / 'kpy_geo.sh'
NET = '/CPU-POWER/+1V2_VDD_ARM_CAP'
EDITS = {
    'moves': [{'ref': 'C98', 'x': 106.5, 'y': 104.5, 'rot': 0.0, 'side': 'F'}],
    'rip_uuids': [],
    'routes': {NET: {'segs': [{'a': [105.2, 104.4], 'b': [106.02, 104.5], 'layer': 'F.Cu', 'w': 0.2}],
                     'vias': [{'xy': [105.2, 104.4], 'd': 0.4, 'drill': 0.3, 'layers': None}]}},
}


def edits(**change):
    e = copy.deepcopy(EDITS)
    e.update(change)
    return e


# ----------------------------------------------------------------------------------------------- pure checks
def test_check_edits_accepts_moves_rips_and_routes():
    moves, rips, routes = ake.check_edits(edits(rip_uuids=['a-b']))
    assert [m['ref'] for m in moves] == ['C98'] and rips == ['a-b'] and list(routes) == [NET]


def test_check_edits_accepts_an_empty_file():
    assert ake.check_edits({}) == ([], [], {})


@pytest.mark.parametrize('key, value', [('copper_moves', [{'uuid': 'x'}]), ('rip_nets', ['GND']),
                                        ('outline', {'rect': [0, 0, 1, 1]})])
def test_check_edits_refuses_what_it_cannot_apply(key, value):
    with pytest.raises(ake.EditError, match=key):
        ake.check_edits(edits(**{key: value}))


def test_check_edits_refuses_an_incomplete_move():
    with pytest.raises(ake.EditError, match="'side'"):
        ake.check_edits(edits(moves=[{'ref': 'C98', 'x': 1, 'y': 2, 'rot': 0}]))


def test_check_edits_refuses_blind_vias_and_arcs():
    e = edits()
    e['routes'][NET]['vias'][0]['layers'] = ['F.Cu', 'In2.Cu']
    with pytest.raises(ake.EditError, match='through vias'):
        ake.check_edits(e)
    e = edits()
    e['routes'][NET]['segs'][0]['mid'] = [105.5, 104.6]
    with pytest.raises(ake.EditError, match='arc'):
        ake.check_edits(e)


# ----------------------------------------------------------------------------------------------- on the board
# Each pcbnew step runs in its own process: after a second LoadBoard, or after Remove / Add, the swig objects of
# one process lose their types (FindFootprintByReference returns a bare SwigPyObject).
DUMP = r"""
import json, sys, pcbnew
b = pcbnew.LoadBoard(sys.argv[1])
f = b.FindFootprintByReference('C98')
tracks = list(b.GetTracks())
vias = [t for t in tracks if t.Type() == pcbnew.PCB_VIA_T]
print(json.dumps({
    'c98': [pcbnew.ToMM(f.GetX()), pcbnew.ToMM(f.GetY()), f.GetOrientationDegrees(), f.IsFlipped()],
    'segs': len(tracks) - len(vias), 'vias': len(vias),
    'first_seg': next(t.m_Uuid.AsString() for t in tracks if t.Type() != pcbnew.PCB_VIA_T),
    'uuids': sorted(t.m_Uuid.AsString() for t in tracks),
    'at': [[v.GetNetname(), v.GetViaType() == pcbnew.VIATYPE_THROUGH, pcbnew.ToMM(v.GetDrillValue()),
            pcbnew.ToMM(v.GetWidth(pcbnew.F_Cu)), v.GetFrontTentingMode() == pcbnew.TENTING_MODE_TENTED,
            v.GetBackTentingMode() == pcbnew.TENTING_MODE_TENTED]
           for v in vias if (pcbnew.ToMM(v.GetX()), pcbnew.ToMM(v.GetY())) == (105.2, 104.4)],
}))
"""


def _first_json(stdout):
    """the JSON line of a tool's stdout (pcbnew's swig leak notes may follow it)"""
    return json.loads(next(line for line in stdout.splitlines() if line.startswith('{')))


def _kpy(*args):
    return subprocess.run([str(KPY), *map(str, args)], capture_output=True, text=True, timeout=900)


def _dump(work, board):
    script = work / 'dump.py'
    script.write_text(DUMP)
    r = _kpy(script, board)
    assert r.returncode == 0, r.stderr[-2000:]
    return _first_json(r.stdout)


@pytest.fixture(scope='module')
def work(tmp_path_factory):
    if not KPY.exists() or _kpy('-c', 'import pcbnew').returncode != 0:
        pytest.skip('no KiCad python with pcbnew (tools/kpy_geo.sh)')
    d = tmp_path_factory.mktemp('ake')
    for ext in ('kicad_pcb', 'kicad_pro', 'kicad_dru'):
        shutil.copy(BOARD.with_suffix('.' + ext), d / f'rex.{ext}')
    return d


@pytest.fixture(scope='module')
def before(work):
    return _dump(work, work / 'rex.kicad_pcb')


def _apply(work, e, name):
    f = work / f'{name}.json'
    f.write_text(json.dumps(e))
    out = work / f'{name}.kicad_pcb'
    return _kpy(TOOL, work / 'rex.kicad_pcb', f, '--out', out), out


def test_apply_moves_rips_and_adds(work, before):
    e = edits(rip_uuids=[before['first_seg']])
    e['moves'][0].update(x=50.0, y=60.0, rot=90.0)
    pro = (work / 'rex.kicad_pro').read_bytes()
    r, out = _apply(work, e, 'ok')
    assert r.returncode == 0, r.stderr[-2000:]
    assert _first_json(r.stdout) == {'moved': ['C98'], 'ripped': 1, 'segments': 1, 'vias': 1}
    assert (work / 'rex.kicad_pro').read_bytes() == pro, 'the project file beside the input changed'
    assert not (work / 'ok.kicad_pro').exists(), 'SaveBoard left a project file beside the output'
    after = _dump(work, out)
    assert after['c98'] == [50.0, 60.0, 90.0, False]
    assert (after['segs'], after['vias']) == (before['segs'], before['vias'] + 1)   # one ripped, one added; a via
    assert before['first_seg'] not in after['uuids']
    assert [NET, True, 0.3, 0.4, True, True] in after['at'], after['at']


def test_dry_run_writes_nothing(work):
    f = work / 'dry.json'
    f.write_text(json.dumps(edits()))
    out = work / 'dry.kicad_pcb'
    r = _kpy(TOOL, work / 'rex.kicad_pcb', f, '--out', out, '--dry-run')
    assert r.returncode == 0 and not out.exists()


@pytest.mark.parametrize('name, change, message', [
    ('side', {'moves': [{'ref': 'C98', 'x': 1.0, 'y': 2.0, 'rot': 0.0, 'side': 'B'}]}, 'side B'),
    ('ref', {'moves': [{'ref': 'C99999', 'x': 1.0, 'y': 2.0, 'rot': 0.0, 'side': 'F'}]}, 'no footprint'),
    ('uuid', {'rip_uuids': ['00000000-0000-0000-0000-000000000000']}, 'rip_uuids not on the board'),
    ('net', {'routes': {'NO_SUCH_NET': {'segs': [], 'vias': []}}}, 'no net'),
    ('layer', {'routes': {NET: {'segs': [{'a': [0, 0], 'b': [1, 1], 'layer': 'Nope.Cu', 'w': 0.2}], 'vias': []}}},
     'no layer'),
    ('kind', {'rip_nets': ['GND']}, 'rip_nets'),
])
def test_apply_refuses_and_writes_nothing(work, name, change, message):
    r, out = _apply(work, edits(**change), name)
    assert r.returncode == 1
    assert message in r.stderr
    assert not out.exists()
