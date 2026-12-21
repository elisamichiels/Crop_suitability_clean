#!/bin/bash
# Same as run_bio_C.sh (BIO split C_crop, 0.5 deg, W5E5, no radiation), but SSP5-8.5 first, for the six GCMs, before
# the JEO-lab shutdown of 21 Dec 2026 midnight:
#   waits for the 1.1.d already running (started by run_bio_C.sh), then 3.g in parallel with
#   pass 1: 1.3.a per GCM on the historical + SSP5-8.5 2081-2100, then 1.3.a on the ensemble (delta) for them;
#   pass 2: the same with the four periods of SSP5-8.5.
# The other SSPs are left to run_bio_C.sh (relaunched later: 1.3.a reads the BIO files already written).
# Executed notebooks in ~/isimip05_C_executed, names with _585_2100 / _585 (not those of run_bio_C.sh).
# Usage: stop run_bio_C.sh first (pkill -f "bash run_bio_C.sh": its 1.1.d keeps running), then
#        cd ~/crop_suitability && setsid nohup bash run_bio_C_ssp585.sh > ~/bio_C_585.log 2>&1 < /dev/null &
export PYTHONPATH=$HOME/.local/lib/python3.11/site-packages${PYTHONPATH:+:$PYTHONPATH}
export HDF5_USE_FILE_LOCKING=FALSE CROP_GRID=isimip3b CROP_REF=w5e5 CROP_SCEN=isimip CHOSEN_RAD=no_rad
export BIO_VARIANT=C_crop BIO_VARIANTS=C_crop
cd "$(dirname "$0")"
X=$HOME/isimip05_C_executed; mkdir -p $X
run() { if [ -f "$X/$2.ipynb" ]; then echo "=== skip (done) $2"; return 0; fi
        echo "=== $(date '+%F %T') start $2"
        if jupyter nbconvert --to notebook --execute "$1" --output "$2" --output-dir $X --ExecutePreprocessor.timeout=-1 > $X/$2.log 2>&1; then
          echo "=== $(date '+%F %T') DONE $2"
        else
          echo "=== $(date '+%F %T') FAILED $2 (see $X/$2.log)"; return 1
        fi; }
P=1_SVM
B11="$P/1_preprocessing_BIOvariables/1.1)_preprocessing_biovariables_ERA5/1.1.d)_preprocessing_BIOvariables_ERA5_MIRCA2000_no_threshold.ipynb"
B13="$P/1_preprocessing_BIOvariables/1.3)_preprocessing_biovariables_GCM/1.3.a)_BIOvariables_EC-Earth3_raw_and_delta.ipynb"
S3G="$P/3_SVM_train/3.g)_SVM_train_global/3.g)_SVM_train_global.ipynb"
GCMS="GFDL-ESM4 IPSL-CM6A-LR MRI-ESM2-0 MPI-ESM1-2-HR UKESM1-0-LL EC-Earth3"
while pgrep -f "preprocessing_BIOvariables_ERA5_MIRCA2000_no_threshold" > /dev/null; do sleep 60; done
echo "=== $(date '+%F %T') no 1.1.d running"
run "$B11" 1.1.d || exit 1
run "$S3G" 3.g &
P3G=$!
pass() {   # $1 = suffix of the executed notebooks; ISIMIP_SSPS / ISIMIP_PERIODS set by the caller
  for M in $GCMS; do
    while [ $(jobs -rp | grep -v "^$P3G$" | wc -l) -ge ${BIO_PAR:-2} ]; do sleep 60; done
    ISIMIP_GCMS=$M run "$B13" 1.3.a_${M}_$1 &
  done
  for p in $(jobs -rp | grep -v "^$P3G$"); do wait $p; done
  for M in $GCMS; do [ -f "$X/1.3.a_${M}_$1.ipynb" ] || { echo "FAILED: 1.3.a_${M}_$1 missing"; return 1; }; done
  run "$B13" 1.3.a_$1
}
export ISIMIP_SSPS=ssp585 ISIMIP_PERIODS=2081-2100
pass 585_2100
unset ISIMIP_PERIODS
pass 585
unset ISIMIP_SSPS
wait $P3G
[ -f "$X/3.g.ipynb" ] && [ -f "$X/1.3.a_585.ipynb" ] && echo BIO_C_585_DONE || echo BIO_C_585_INCOMPLETE
