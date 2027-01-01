"""What solve.py, solve5.py, solve7.py and solve7v.py share: the common options and the option set they start from."""
import argparse, json, os, sys
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../../../tools'))
from safe_paths import checked_path

EXCURSION = 2.0 + 1e-6   # mm an option may run sideways past its two balls

def base_parser():
    ap = argparse.ArgumentParser()
    ap.add_argument('--lanes', default='strict')       # strict: whole lane on one layer; relaxed: any layer
    ap.add_argument('--time', type=float, default=120)
    ap.add_argument('--out', default='sol.json')
    ap.add_argument('--pitch', type=float, default=0.18)
    ap.add_argument('--greedy', action='store_true')
    ap.add_argument('--opts', default='opts.json')
    return ap

def parse(ap):
    """parsed options with every path checked"""
    a = ap.parse_args()
    a.opts, a.out = checked_path(a.opts), checked_path(a.out)
    if getattr(a, 'keep', None): a.keep = checked_path(a.keep)
    return a

def _excursion(o):
    xs = [v for s in o['segs'] for v in (s[1], s[3])] + [v[0] for v in o['vias']]
    return min(xs), max(xs)

def load_options(path):
    """(options file, net names, indices of the options that run more than 2 mm sideways)"""
    d, nets, drop = json.load(open(path)), json.load(open('nets.json')), set()
    for k, o in enumerate(d['opts']):
        x1, x2 = nets[o['net']]['U1'][1], nets[o['net']]['U2'][1]
        lo, hi = _excursion(o)
        if lo < min(x1, x2) - EXCURSION or hi > max(x1, x2) + EXCURSION: drop.add(k)
    print('options dropped for lateral excursion >2 mm:', len(drop), 'of', len(d['opts']))
    return d, list(nets), drop
