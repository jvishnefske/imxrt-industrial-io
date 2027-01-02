#!/usr/bin/env bash
# run_clear.sh NAME FROMDIR [clear_fields args...]
S=$HOME/.hermes/cache/scratch/imx6spike
n=$1; from=$2; shift 2
mkdir -p $S/$n; cp $S/base/rex.kicad_pro $S/base/rex.kicad_dru $S/$n/
$S/kpy.sh $S/clear_fields.py $S/$from/rex.kicad_pcb $S/$n/rex.kicad_pcb "$@" 2>/dev/null > $S/$n/clear.json
cd $S/$n
$S/kpy.sh $S/route_spike.py rex.kicad_pcb --out $S/$n/routed.kicad_pcb ${TUNE:---no-tune} > route.log 2>&1
best=$(grep -oE 'routed=[0-9]+' route.log | cut -d= -f2 | sort -n | tail -1)
fin=$(grep -oE 'routed=[0-9]+' route.log | tail -1 | cut -d= -f2)
echo "$n best=$best final=$fin $(grep Pre- route.log | tr '\n' ' ')"
