"""Run KiCad DRC (zones refilled) on a temp copy of the board and summarise.   python3 tools/economy/drc.py [BOARD] [--json OUT]
Prints counts by type/severity, by rule, and the unconnected count; the board files are not modified."""
import collections
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile

from common import ROOT, board_path, checked_path


def cli():
    return os.environ.get('KICAD_CLI') or sorted(glob.glob('/nix/store/*-kicad-small-10.*/bin/kicad-cli') + glob.glob('/nix/store/*-kicad-10.*/bin/kicad-cli'))[-1]


def run(board=None, keep=None, refill=True):
    board = board_path(board)
    d = os.path.dirname(board)
    with tempfile.TemporaryDirectory() as t:
        for ext in ('kicad_pcb', 'kicad_pro', 'kicad_dru'):
            src = os.path.join(d, 'rex.' + ext)
            if os.path.exists(src):
                shutil.copy(src, os.path.join(t, 'rex.' + ext))
        shutil.copy(board, os.path.join(t, 'rex.kicad_pcb'))
        out = os.path.join(t, 'drc.json')
        subprocess.run([cli(), 'pcb', 'drc'] + (['--refill-zones'] if refill else []) + ['--severity-all', '--format', 'json', '-o', out,
                        os.path.join(t, 'rex.kicad_pcb')], check=True, capture_output=True)
        rep = json.load(open(out))
        if keep:
            shutil.copy(out, keep)
    return rep


def summarise(rep):
    v = rep['violations']
    types = collections.Counter((x['type'], x['severity']) for x in v)
    rules = collections.Counter()
    for x in v:
        d = x['description']
        if "rule '" in d:
            rules[d.split("rule '")[1].split("'")[0]] += 1
        elif "netclass '" in d:
            rules['netclass ' + d.split("netclass '")[1].split("'")[0]] += 1
    return dict(errors=sum(c for (t, s), c in types.items() if s == 'error'),
                warnings=sum(c for (t, s), c in types.items() if s == 'warning'),
                unconnected=len(rep['unconnected_items']),
                types={f'{t}/{s}': c for (t, s), c in sorted(types.items(), key=lambda kv: -kv[1])}, rules=dict(rules))


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    keep = sys.argv[sys.argv.index('--json') + 1] if '--json' in sys.argv else None
    if keep and keep in args:
        args.remove(keep)
    print(json.dumps(summarise(run(args[0] if args else None, checked_path(keep) if keep else None)), indent=1))
