#!/usr/bin/env python3
"""Apply a kopt write-back edits file (`kopt place|route ... --emit-edits FILE`, or `<work>/edits.json`) to a board
with pcbnew, touching only what the edits name.

kopt's own output board has every zone refilled, which makes a diff of tens of thousands of lines. This tool
applies the same edits to the committed board and leaves the fills alone:

  * `moves`: footprint position and orientation (a side change is refused: only U1/U2/U3 are on B.Cu),
  * `rip_uuids`: tracks and vias removed by uuid,
  * `routes`: new track segments and through vias per net (vias tented on both sides, the economy rule).

Anything else in the file that would change the board (`copper_moves`, `rip_nets`, `outline`) is refused.

    tools/kpy_geo.sh tools/apply_kopt_edits.py rex.kicad_pcb edits.json [--out OTHER.kicad_pcb] [--dry-run]
"""
from __future__ import annotations

import argparse
import json
import os
import sys

UNSUPPORTED = ('copper_moves', 'rip_nets', 'outline')


class EditError(ValueError):
    """the edits cannot be applied to this board"""


def check_edits(edits):
    """reject an edits file this tool would apply incompletely; returns (moves, rip_uuids, routes)"""
    for key in UNSUPPORTED:
        if edits.get(key):
            raise EditError(f'edits contain {key!r}, which this tool does not apply')
    moves = edits.get('moves') or []
    for m in moves:
        for key in ('ref', 'x', 'y', 'rot', 'side'):
            if key not in m:
                raise EditError(f'move without {key!r}: {m}')
    routes = edits.get('routes') or {}
    for net, r in routes.items():
        for s in r.get('segs', []):
            if s.get('mid') is not None:
                raise EditError(f'{net}: arc segments are not supported')
        for v in r.get('vias', []):
            if v.get('layers'):
                raise EditError(f'{net}: only through vias are allowed (no blind / buried / micro via)')
    return moves, list(edits.get('rip_uuids') or []), routes


def apply_edits(board, edits):
    """apply `edits` to a loaded pcbnew board; returns a report dict"""
    import pcbnew

    moves, rips, routes = check_edits(edits)
    rep = {'moved': [], 'ripped': 0, 'segments': 0, 'vias': 0}

    for m in moves:
        f = board.FindFootprintByReference(m['ref'])
        if f is None:
            raise EditError(f'no footprint {m["ref"]}')
        side = 'B' if f.IsFlipped() else 'F'
        if side != m['side']:
            raise EditError(f'{m["ref"]}: the edits move it to side {m["side"]}, it is on {side}')
        f.SetOrientationDegrees(float(m['rot']))
        f.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(float(m['x'])), pcbnew.FromMM(float(m['y']))))
        rep['moved'].append(m['ref'])

    want = set(rips)
    found = set()
    for t in list(board.GetTracks()):
        u = t.m_Uuid.AsString()
        if u in want:
            board.Delete(t)         # not Remove: the python-owned leftover is freed twice at exit (segfault)
            found.add(u)
    if found != want:
        raise EditError(f'rip_uuids not on the board: {sorted(want - found)}')
    rep['ripped'] = len(found)

    for name, r in routes.items():
        net = board.FindNet(name)
        if net is None:
            raise EditError(f'no net {name!r}')
        for s in r.get('segs', []):
            layer = board.GetLayerID(s['layer'])
            if layer < 0:
                raise EditError(f'{name}: no layer {s["layer"]!r}')
            t = pcbnew.PCB_TRACK(board)
            t.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(float(s['a'][0])), pcbnew.FromMM(float(s['a'][1]))))
            t.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(float(s['b'][0])), pcbnew.FromMM(float(s['b'][1]))))
            t.SetWidth(pcbnew.FromMM(float(s['w'])))
            t.SetLayer(layer)
            t.SetNet(net)
            board.Add(t)
            rep['segments'] += 1
        for v in r.get('vias', []):
            via = pcbnew.PCB_VIA(board)
            via.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(float(v['xy'][0])), pcbnew.FromMM(float(v['xy'][1]))))
            via.SetWidth(pcbnew.FromMM(float(v['d'])))
            via.SetDrill(pcbnew.FromMM(float(v['drill'])))
            via.SetNet(net)
            via.SetFrontTentingMode(pcbnew.TENTING_MODE_TENTED)
            via.SetBackTentingMode(pcbnew.TENTING_MODE_TENTED)
            board.Add(via)
            rep['vias'] += 1
    return rep


def save_board_only(board, path):
    """pcbnew.SaveBoard also rewrites the .kicad_pro next to the board: keep the project file as it was"""
    import pcbnew

    pro = os.path.splitext(path)[0] + '.kicad_pro'
    old = open(pro, 'rb').read() if os.path.exists(pro) else None
    pcbnew.SaveBoard(path, board)
    if old is not None:
        with open(pro, 'wb') as fh:
            fh.write(old)
    elif os.path.exists(pro):
        os.remove(pro)


def main(argv=None):
    ap = argparse.ArgumentParser(description='apply a kopt write-back edits file to a board with pcbnew')
    ap.add_argument('board')
    ap.add_argument('edits')
    ap.add_argument('--out', help='write here (default: in place)')
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args(argv)
    import pcbnew

    with open(a.edits) as fh:
        edits = json.load(fh)
    board = pcbnew.LoadBoard(a.board)
    try:
        rep = apply_edits(board, edits)
    except EditError as e:
        print(f'apply_kopt_edits: {e}', file=sys.stderr)
        return 1
    print(json.dumps(rep))
    if not a.dry_run:
        save_board_only(board, a.out or a.board)
    return 0


if __name__ == '__main__':
    sys.exit(main())
