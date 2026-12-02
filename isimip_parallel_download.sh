#!/bin/bash
# isimip_ensemble_download.sh run as several instances in parallel, one per group of models (ISIMIP_GROUPS, groups
# separated by ';'), all appending to the log read by the chains (~/isimip_ens.log). ISIMIP_DONE is written once, when
# every instance has finished, so run_isimip_chain.sh / run_isimip05_chain.sh start only after the whole download.
# The groups must not share a model (two instances would write the same files). Finished outputs are skipped.
# Usage on JEO-lab:  setsid nohup bash isimip_parallel_download.sh > /dev/null 2>&1 &
LOG=${ISIMIP_LOG:-$HOME/isimip_ens.log}
SETS=${ISIMIP_GROUPS:-"MRI-ESM2-0:r1i1p1f1 GFDL-ESM4:r1i1p1f1 IPSL-CM6A-LR:r1i1p1f1 MPI-ESM1-2-HR:r1i1p1f1;UKESM1-0-LL:r1i1p1f2;EC-Earth3:r1i1p1f1"}
cd "$(dirname "$0")"
echo "$(date '+%F %T') parallel download, groups: $SETS" >> "$LOG"
IFS=';' read -ra G <<< "$SETS"
for g in "${G[@]}"; do
  ISIMIP_MODELS="$g" bash isimip_ensemble_download.sh 2>&1 | grep --line-buffered -v '^ISIMIP_DONE$' >> "$LOG" &
done
wait
echo ISIMIP_DONE >> "$LOG"
