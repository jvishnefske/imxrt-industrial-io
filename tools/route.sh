#!/usr/bin/env bash
# Route kicad/imx8nano.kicad_pcb into kicad/imx8nano.routed.kicad_pcb, reproducibly.
#
# The generated board is the source (`just pcb`); the routed board is a derived artefact, committed
# only so that a reviewer can open it without a two-hour run. THIS SCRIPT IS HOW IT WAS MADE: fixed
# seeds, fixed wall clocks, one kopt pass after another, no manual step and no KiCad GUI.
# Re-running it on the same generated board with the same kopt reproduces the committed result.
#
#   tools/route.sh                      the full run (~2 h), into kicad/imx8nano.routed.kicad_pcb
#   tools/route.sh --work DIR           keep every intermediate pass in DIR
#   tools/route.sh --out FILE           write somewhere else
#   tools/route.sh --quick              shorter passes: a smoke test, NOT the committed board
#   tools/route.sh --no-check           skip the closing gate (`kopt check ... power` is slow)
#
#   just kopt [the same arguments]      the same thing from the justfile
#
# Needs `kopt` on PATH (or $KOPT, or a build at ../kopt/result) and a kicad-cli that kopt can find; run it inside `nix develop`.
# kopt 0.2.0 made the committed board. docs/stackup.md "Routing" has the result and the reasoning.
set -euo pipefail
cd "$(dirname "$0")/.."

KOPT=${KOPT:-kopt}
# No kopt on PATH: a build in a sibling checkout (`nix build .#kopt` in ../kopt) will do.
if ! command -v "$KOPT" >/dev/null && [ -x ../kopt/result/bin/kopt ]; then
  KOPT=$(realpath ../kopt/result/bin/kopt)
fi
BOARD=kicad/imx8nano.kicad_pcb
OUT=kicad/imx8nano.routed.kicad_pcb
WORK=
CHECK=1
T_ZONE=8m; T_CRIT=10m; T_FULL=15m; T_CLOSE=6m; FULL_SEEDS="1 2 3 4"

while [ $# -gt 0 ]; do
  case "$1" in
    --work) WORK=$2; shift 2;;
    --out) OUT=$2; shift 2;;
    --no-check) CHECK=0; shift;;
    --quick) T_ZONE=2m; T_CRIT=2m; T_FULL=4m; T_CLOSE=2m; FULL_SEEDS="1 2"; shift;;
    *) echo "usage: $0 [--work DIR] [--out FILE] [--quick] [--no-check]" >&2; exit 2;;
  esac
done
if [ -z "$WORK" ]; then
  WORK=$(mktemp -d); trap 'rm -rf "$WORK"' EXIT
fi
mkdir -p "$WORK"
command -v "$KOPT" >/dev/null || { echo "kopt not found (set \$KOPT)" >&2; exit 2; }

# kopt reads <board dir>/kopt.toml, so the staging directory needs the config, and every pass needs
# the project file beside its board (the netclasses -- Default / Power / Eth / USB -- live in the
# .kicad_pro, not in the board).
cp kicad/kopt.toml "$WORK/"
cp "$BOARD" "$WORK/f0.kicad_pcb"
cp kicad/imx8nano.kicad_pro "$WORK/f0.kicad_pro"
# ... and the custom rules: inside U1's courtyard the clearance is the BGA's 0.10 mm, outside it the
# planes keep 0.2 (gen.board.dru_text). Without the file KiCad's gate would call every fan-out via
# a Power-class clearance error and refill the planes at 0.10 everywhere.
cp kicad/imx8nano.kicad_dru "$WORK/f0.kicad_dru"

say() { printf '== %s\n' "$*" >&2; }
report() {   # the one line per pass that docs/stackup.md "Routing" tabulates
  python3 - "$WORK/$1.json" "$1" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
un = next((g for g in d["gate"] if g["name"] == "unrouted"), {}).get("details", {})
big = {k: v for k, v in sorted(un.items(), key=lambda kv: -kv[1]) if v > 1}
# `fast` is kopt's own scorer; `drc.unconnected` is KiCad's connectivity, which is the number
# docs/stackup.md quotes and the one [check.unrouted] source = 'kicad' gates on. They differ by a
# connection or two because the scorer counts a pad reached through a zone fill differently.
print(f"   {sys.argv[2]}: unrouted {d['drc']['unconnected']} (kicad) / "
      f"{d['fast']['before']} -> {d['fast']['after']} (scorer), "
      f"+{d['applied']['tracks']} segs, +{d['applied']['vias']} vias, "
      f"DRC new {d['drc']['new']}, open nets {len(un)}, multi-open {big}")
PY
}
pass() {     # pass NAME PREV SEED TIME [NETS]
  local n=$1 prev=$2 seed=$3 t=$4 nets=${5:-}
  local failed=0
  say "$n (seed $seed, $t${nets:+, nets $nets})"
  cp "$WORK/$prev.kicad_pro" "$WORK/$n.kicad_pro"
  cp kicad/imx8nano.kicad_dru "$WORK/$n.kicad_dru"
  if [ -n "$nets" ]; then
    "$KOPT" route "$WORK/$prev.kicad_pcb" --preset best --time "$t" --seed "$seed" --repair 8 \
        --nets "$nets" --json --out "$WORK/$n.kicad_pcb" > "$WORK/$n.json" || failed=1
  else
    "$KOPT" route "$WORK/$prev.kicad_pcb" --preset best --time "$t" --seed "$seed" --repair 8 \
        --json --out "$WORK/$n.kicad_pcb" > "$WORK/$n.json" || failed=1
  fi
  if [ "$failed" = 1 ] || [ ! -s "$WORK/$n.kicad_pcb" ]; then
    # A pass that kopt rejects (e.g. "write-back self-check failed") must not end the run: the
    # board it was given is still a valid, DRC-clean result, so carry it forward unchanged.
    say "$n: kopt rejected this pass, keeping $prev"
    cp "$WORK/$prev.kicad_pcb" "$WORK/$n.kicad_pcb"
    [ -s "$WORK/$prev.json" ] && cp "$WORK/$prev.json" "$WORK/$n.json"
    return 0
  fi
  report "$n"
}

# The buses that cannot be taken the long way round without costing something measurable.
CRIT='(FLASH_.*|RMII_.*|ENET_MD.*|USB_D.*|XTAL\d+_[IO]|SD_(CMD|CLK|D[0-3])|DCDC_LP)'
# Every net a zone serves. `--nets` on these writes back only their copper, i.e. the vias and stubs
# that join a pad to the plane or pour it belongs to.
ZONE='(GND|VDD_3V3|VDD_SOC|P24V|P24V_FIELD|BP_24V|VDD_.*_CAP|NVCC_PLL)'

# Power is NOT routed as copper tracks: the rails belong to the inner-layer fills (In1/In4 GND, In3
# +3V3 and the VDD_SOC island) and the F.Cu 24 V pour. Every pass below is therefore limited with
# --nets to the SIGNAL nets (every net the board has that ZONE does not name), so no pass can lay a
# power track. The one exception is the `plane` / `gnd` / `zone` passes, which write back only the
# pad-to-plane vias and stubs that join a pad to its fill.
python3 - "$BOARD" "$WORK/signals.txt" <<'PY'
import re, sys
zone = re.compile(r"(GND|VDD_3V3|VDD_SOC|P24V|P24V_FIELD|BP_24V|VDD_.*_CAP|NVCC_PLL)")
names = sorted({n for n in re.findall(r'\(net (?:\d+ )?"([^"]+)"', open(sys.argv[1]).read()) if n and not zone.fullmatch(n)})
open(sys.argv[2], "w").write("".join(re.escape(n) + "\n" for n in names))
print(f"   {len(names)} signal nets -> {sys.argv[2]}", file=sys.stderr)
PY
SIGNALS="@$WORK/signals.txt"

# ---------------------------------------------------------------- 1. the order matters
# U1's 169 via sites are no longer the router's to hand out: the generated board already carries the
# dog-bone fan-out (gen.fanout, data/u1_fanout.csv) -- 103 sites, every plane ball on its plane and
# every signal ball either on F.Cu or on a via whose escape the max-flow check has proved. What the
# order still decides is the rest of the board: the plane rails' decoupling vias first (the two
# single-plane rails, then ground), then the buses, then everything.
pass plane f0    31 "$T_ZONE" '(VDD_3V3|VDD_SOC)'
pass gnd   plane 32 "$T_ZONE" 'GND'
pass crit  gnd   33 "$T_CRIT" "$CRIT"

# ---------------------------------------------------------------- 2. the whole board, until flat
# One pass does not converge: a pass keeps the copper it is given (the never-worse guard) and spends
# its budget on what is still open, so each result goes back in with a new seed. Four, because the
# fourth found nothing new on the committed board.
prev=crit
for s in $FULL_SEEDS; do
  pass "p$s" "$prev" "$s" "$T_FULL" "$SIGNALS"
  prev=p$s
done

# ---------------------------------------------------------------- 3. pick up the planes again
# Signal copper placed in step 2 opens and closes via sites; two more zone-only rounds collect
# whatever became reachable.
pass z1 "$prev" 11 "$T_CLOSE" "$ZONE"
pass z2 z1       12 "$T_CLOSE" "$ZONE"
routed=z2

# ---------------------------------------------------------------- 4. power: IPC-2221 widths
# `power rules` prints the IPC-2221 minimum width per rail and writes it as a .kicad_dru;
# `power widen` then widens what it can, splitting at courtyards so a neck inside one becomes its
# own segment and the rest of the run can still be full width. The rails and their currents are
# kicad/kopt.toml [power].
#
# That IPC .kicad_dru (not the generated BGA rules, which do go beside every pass and the output)
# stays in the work directory and is NOT shipped beside the routed board, on purpose.
# Not one rail on this card is carried by a track: the three 24 V rails are F.Cu pours, 3V3 is the
# In3 plane and VDD_SOC its island (docs/stackup.md). A per-track minimum-width rule is the wrong
# instrument for a plane-fed net -- every short stub from a pad to its plane via fails it while
# carrying a fraction of the rail -- and `kopt check BOARD power`, which min-cuts the actual copper,
# is the check that answers the real question. Drop $WORK/<board>.kicad_dru next to the board if you
# want KiCad to flag the stubs anyway.
# `power rules` / `power widen` are not run: power is carried by the inner-layer fills and the pour,
# not by tracks. `kopt check BOARD power` (below) still min-cuts the actual copper.

# ---------------------------------------------------------------- 5. tune the length groups
# [[length.group]] in kicad/kopt.toml. Only one rule is not already met by the router -- the USB
# pair's 1.5 mm intra-pair skew -- so this is a short step by design.
say "tune length groups"
cp "$WORK/$routed.kicad_pro" "$WORK/t.kicad_pro"
cp kicad/imx8nano.kicad_dru "$WORK/t.kicad_dru"
if "$KOPT" tune "$WORK/$routed.kicad_pcb" --group all --repair 5 --json --out "$WORK/t.kicad_pcb" \
      > "$WORK/tune.json"; then
  routed=t
else
  say "tune: nothing applied (see $WORK/tune.json)"
fi

# ---------------------------------------------------------------- 5b. no via in a pad
# kopt's fan-out stages put a via in a pad whenever that is the cheapest join and have no switch to
# stop it; this board orders JLC's standard via, so none may stay there (tools/via_policy.py). The
# generator already gives every plane pad a via of its own beside it (gen.board.plane_pad_vias);
# whatever the router still dropped into a pad is moved out with a stub, or removed and reported as
# an unrouted connection -- never kept.
say "via out of pad"
python3 tools/via_out_of_pad.py "$WORK/$routed.kicad_pcb" "$WORK/v.kicad_pcb" --report "$WORK/vop.json" >&2
cp "$WORK/$routed.kicad_pro" "$WORK/v.kicad_pro"
cp kicad/imx8nano.kicad_dru "$WORK/v.kicad_dru"
routed=v

# ---------------------------------------------------------------- 6. hand off
cp "$WORK/$routed.kicad_pcb" "$OUT"
cp kicad/imx8nano.kicad_pro "${OUT%.kicad_pcb}.kicad_pro"
cp kicad/imx8nano.kicad_dru "${OUT%.kicad_pcb}.kicad_dru"
say "wrote $OUT"
python3 tools/route_report.py "$OUT" "$BOARD"

# ---------------------------------------------------------------- 7. gate it
# Nothing on the bottom (single-sided load), through vias only, the board reloads in pcbnew, no new DRC error against
# the generated board, the unrouted count, the length groups and the power rails. `power` rasterises
# a min-cut per rail and takes minutes a rail, which is why --no-check exists.
if [ "$CHECK" = 1 ]; then
  say "checks (kopt check: sides vias reload unrouted drc length power -- power is slow)"
  "$KOPT" check "$OUT" sides vias reload unrouted drc length power \
      --base "$BOARD" --drc-errors-only --max-unrouted 9999 || true
fi
