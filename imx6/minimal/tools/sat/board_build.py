"""What build.py, build5.py and build7.py share: add the selected options and the gap legs to a board.
Arguments of each: in.kicad_pcb sol.json opts.json gap.json out.kicad_pcb"""
import json, os, sys
import pcbnew
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../../../tools'))
from safe_paths import checked_path

MM = pcbnew.FromMM
LAYERS = {'B': pcbnew.B_Cu, 'I1': pcbnew.In1_Cu, 'I4': pcbnew.In4_Cu, 'F': pcbnew.F_Cu}
WIDTH = 0.09

class Build:
    def __init__(self, argv):
        board, sol, opts, gap, out = (checked_path(p) for p in argv[1:6])
        self.board, self.out = pcbnew.LoadBoard(board), out
        self.sol, self.opts, self.gap = (json.load(open(p)) for p in (sol, opts, gap))
        self.names = {str(k).split('/')[-1]: v for k, v in reversed(list(self.board.GetNetsByName().items()))}
        self.nets = [n for n in self.sol['routed'] if n in self.gap['gap']]
        self.tracks = self.vias = 0

    def track(self, net, layer, x1, y1, x2, y2, width=WIDTH):
        if abs(x1 - x2) < 1e-6 and abs(y1 - y2) < 1e-6: return
        t = pcbnew.PCB_TRACK(self.board)
        t.SetLayer(LAYERS[layer]); t.SetWidth(MM(width)); t.SetNet(self.names[net])
        t.SetStart(pcbnew.VECTOR2I(MM(x1), MM(y1))); t.SetEnd(pcbnew.VECTOR2I(MM(x2), MM(y2)))
        self.board.Add(t); self.tracks += 1

    def via(self, net, x, y):
        v = pcbnew.PCB_VIA(self.board)
        v.SetViaType(pcbnew.VIATYPE_THROUGH); v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
        v.SetWidth(MM(0.35)); v.SetDrill(MM(0.15)); v.SetNet(self.names[net])
        v.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
        self.board.Add(v); self.vias += 1

    def options(self, own_width):
        """the selected options; own_width: each segment at its own width instead of WIDTH"""
        for k in self.sol['sel']:
            o = self.opts['opts'][k]
            if o['net'] not in self.nets: continue
            for s in o['segs']: self.track(o['net'], *s[:5], round(2 * s[5], 4) if own_width else WIDTH)
            for v in o['vias']: self.via(o['net'], v[0], v[1])

    def gap_legs(self):
        """the gap legs, each net on its solved layer"""
        for n in self.nets:
            for s in self.gap['gap'][n]: self.track(n, self.sol['layer'][n], *s)

    def save(self):
        self.board.Save(self.out)
        print('nets', len(self.nets), 'tracks', self.tracks, 'vias', self.vias)
