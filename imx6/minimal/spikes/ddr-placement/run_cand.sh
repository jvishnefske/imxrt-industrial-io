#!/usr/bin/env bash
# run_cand.sh NAME [REF X Y ROT ...]  -> $S/NAME/{rex.kicad_pcb,move.json,route.log}
S=$HOME/.hermes/cache/scratch/imx6spike
n=$1; shift
mkdir -p $S/$n; cp $S/base/rex.kicad_pro $S/base/rex.kicad_dru $S/$n/
if [ $# -gt 0 ]; then
  $S/kpy.sh $S/move_cluster.py $S/base/rex.kicad_pcb $S/$n/rex.kicad_pcb "$@" 2>/dev/null > $S/$n/move.json
else
  cp $S/base/rex.kicad_pcb $S/$n/rex.kicad_pcb; echo '{}' > $S/$n/move.json
fi
cd $S/$n
$S/kpy.sh $S/route_spike.py rex.kicad_pcb --out $S/$n/routed.kicad_pcb ${TUNE:---no-tune} > route.log 2>&1
best=$(grep -oE 'routed=[0-9]+' route.log | cut -d= -f2 | sort -n | tail -1)
fin=$(grep -oE 'routed=[0-9]+' route.log | tail -1 | cut -d= -f2)
echo "$n best=$best final=$fin"
