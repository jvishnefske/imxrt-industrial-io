"""Via policy for JLCPCB standard (no-surcharge) vias, checked on a .kicad_pcb.

    python3 tools/via_policy.py kicad/imx8nano.kicad_pcb [more boards]

Every via must be
  * a plain through via: F.Cu to B.Cu, no `blind` / `micro` / `buried` type keyword;
  * at least gen.board.VIA_DIA (0.40) across and gen.board.VIA_DRILL (0.20) drilled, so its annular
    ring is at least (VIA_DIA - VIA_DRILL) / 2 = 0.10 (nothing smaller: JLC charges more again for
    0.1 / 0.15 mm holes; the 0.20 / 0.40 via itself is in JLC's surcharged small-via option,
    accepted by the owner -- docs/stackup.md "Vias");
  * NOT in a pad: its centre outside the copper of every pad on a layer it passes through
    (via-in-pad needs JLC's filled-and-capped process, which is not ordered here).
Exit status 1 and one line per offending via when any rule fails.
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gen import board, sexp  # noqa: E402

EPS = 1e-6


def _pads(tree):
    """[(ref, pad name, x, y, angle, shape, w, h, copper layers)] in board coordinates."""
    out = []
    for f in sexp.find(tree, "footprint"):
        ref = next((p[2] for p in sexp.find(f, "property") if p[1] == "Reference"), "?")
        at = sexp.find1(f, "at")
        fx, fy = float(at[1]), float(at[2])
        frot = float(at[3]) if len(at) > 3 else 0.0
        for p in sexp.find(f, "pad"):
            pa, size = sexp.find1(p, "at"), sexp.find1(p, "size")
            dx, dy = board.rotate_pt(float(pa[1]), float(pa[2]), frot)
            # a pad's own `at` angle is absolute (footprint + pad rotation) and KiCad leaves it
            # out when that is 0 -- so a missing angle is 0, not the footprint's rotation
            ang = float(pa[3]) if len(pa) > 3 else 0.0
            lays = [str(x) for x in sexp.find1(p, "layers")[1:]]
            cu = [x for x in lays if x.endswith(".Cu")]
            out.append((ref, p[1], fx + dx, fy + dy, ang, str(p[3]), float(size[1]),
                        float(size[2]), cu))
    return out


def _in_pad(x, y, pad):
    _ref, _n, px, py, ang, shape, w, h, _cu = pad
    # into the pad's own frame (undo the rotation KiCad applies)
    lx, ly = board.rotate_pt(x - px, y - py, -ang)
    if shape == "circle":
        return math.hypot(lx, ly) <= w / 2 + EPS
    if shape == "oval":
        r = min(w, h) / 2
        hx, hy = max(w / 2 - r, 0), max(h / 2 - r, 0)
        cx, cy = max(-hx, min(hx, lx)), max(-hy, min(hy, ly))
        return math.hypot(lx - cx, ly - cy) <= r + EPS
    return abs(lx) <= w / 2 + EPS and abs(ly) <= h / 2 + EPS     # rect, roundrect, trapezoid, custom


def _layers_hit(pad_cu):
    """A via (F.Cu..B.Cu) passes through every copper layer, so any pad copper counts."""
    return bool(pad_cu)


def check(path):
    """[str] -- one message per policy violation on the board at `path`."""
    tree = sexp.parse(Path(path).read_text())
    pads = _pads(tree)
    bad = []
    for v in sexp.find(tree, "via"):
        x, y = float(sexp.find1(v, "at")[1]), float(sexp.find1(v, "at")[2])
        where = f"via at ({x:.3f}, {y:.3f})"
        kinds = {str(t) for t in v[1:] if not isinstance(t, list)}
        if kinds & {"blind", "micro", "buried", "blind_buried"}:
            bad.append(f"{where}: {sorted(kinds)} is not a through via")
        lay = sexp.find1(v, "layers")
        if lay is not None and [str(lay[1]), str(lay[-1])] != ["F.Cu", "B.Cu"]:
            bad.append(f"{where}: layers {lay[1:]} -- not F.Cu to B.Cu")
        dia, drill = float(sexp.find1(v, "size")[1]), float(sexp.find1(v, "drill")[1])
        if dia < board.VIA_DIA - EPS:
            bad.append(f"{where}: diameter {dia} < {board.VIA_DIA}")
        if drill < board.VIA_DRILL - EPS:
            bad.append(f"{where}: drill {drill} < {board.VIA_DRILL}")
        if (dia - drill) / 2 < (board.VIA_DIA - board.VIA_DRILL) / 2 - EPS:
            bad.append(f"{where}: annular ring {(dia - drill) / 2:.3f} < "
                       f"{(board.VIA_DIA - board.VIA_DRILL) / 2:.3f}")
        for pad in pads:
            if _layers_hit(pad[8]) and _in_pad(x, y, pad):
                bad.append(f"{where}: inside pad {pad[0]}.{pad[1]} (via-in-pad)")
                break
    return bad


def main(argv):
    rc = 0
    for p in argv or ["kicad/imx8nano.kicad_pcb"]:
        bad = check(p)
        n = len(sexp.find(sexp.parse(Path(p).read_text()), "via"))
        print(f"{p}: {n} vias, {len(bad)} policy violations")
        for b in bad:
            print("  " + b)
        rc |= bool(bad)
    return rc


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
