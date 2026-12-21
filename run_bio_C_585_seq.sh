#!/bin/bash
# 21 Dec 2026: the two 1.3.a of run_bio_C_ssp585.sh died together (kernel died: memory, next to 1.3.a_amoc, 3.g and
# 18.i). This script stops that script and its 1.3.a (not its 3.g, nor the AMOC chain, nor 18.i), then runs the 1.3.a
# of SSP5-8.5 ONE GCM AT A TIME: pass 1 = historical + 2081-2100 (and the ensemble delta), pass 2 = the four periods.
# Same executed names as run_bio_C_ssp585.sh in ~/isimip05_C_executed (a notebook already there is skipped).
# Usage: cd ~/crop_suitability && setsid nohup bash run_bio_C_585_seq.sh > ~/bio_C_585_seq.log 2>&1 < /dev/null &
export PYTHONPATH=$HOME/.local/lib/python3.11/site-packages${PYTHONPATH:+:$PYTHONPATH}
export HDF5_USE_FILE_LOCKING=FALSE CROP_GRID=isimip3b CROP_REF=w5e5 CROP_SCEN=isimip CHOSEN_RAD=no_rad
export BIO_VARIANT=C_crop BIO_VARIANTS=C_crop
cd "$(dirname "$0")"
X=$HOME/isimip05_C_executed
# stop the old script and its 1.3.a (their kernels first), leave 3.g running
pkill -f "bash run_bio_C_ssp585.sh"
for p in $(pgrep -f "jupyter-nbconvert.*--output 1.3.a_.*_585"); do pkill -P $p; kill $p; done
sleep 5
echo "=== $(date '+%F %T') old SSP5-8.5 script stopped; 3.g still running: $(pgrep -fc 'jupyter-nbconvert.*3.g\)_SVM')"
run() { if [ -f "$X/$2.ipynb" ]; then echo "=== skip (done) $2"; return 0; fi
        echo "=== $(date '+%F %T') start $2"
        if jupyter nbconvert --to notebook --execute "$1" --output "$2" --output-dir $X --ExecutePreprocessor.timeout=-1 > $X/$2.log 2>&1; then
          echo "=== $(date '+%F %T') DONE $2"
        else
          echo "=== $(date '+%F %T') FAILED $2 (see $X/$2.log)"; return 1
        fi; }
B13="1_SVM/1_preprocessing_BIOvariables/1.3)_preprocessing_biovariables_GCM/1.3.a)_BIOvariables_EC-Earth3_raw_and_delta.ipynb"
GCMS="GFDL-ESM4 IPSL-CM6A-LR MRI-ESM2-0 MPI-ESM1-2-HR UKESM1-0-LL EC-Earth3"
pass() {
  for M in $GCMS; do ISIMIP_GCMS=$M run "$B13" 1.3.a_${M}_$1; done
  for M in $GCMS; do [ -f "$X/1.3.a_${M}_$1.ipynb" ] || { echo "FAILED: 1.3.a_${M}_$1 missing, no ensemble run"; return 1; }; done
  run "$B13" 1.3.a_$1
}
export ISIMIP_SSPS=ssp585 ISIMIP_PERIODS=2081-2100
pass 585_2100
unset ISIMIP_PERIODS
pass 585
echo BIO_C_585_SEQ_END
