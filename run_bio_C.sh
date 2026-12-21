#!/bin/bash
# Beginning of the chain with the BIO split C_crop (phase 2 from the flowering of each crop; test 1.b, 21 Dec 2026:
# C preferable), ISIMIP3b grid 0.5 deg, W5E5, no radiation:
#   1.1.d (W5E5 BIO and training tables, C_crop only) -> 3.g (final SVM on C_crop / no_rad)
#   and, in parallel with 3.g: 1.3.a per GCM (raw BIO, BIO_PAR at a time) -> 1.3.a on the ensemble (delta BIO).
# Stops before 4.f / 4.g: TMAX period, frost and heat floor still to be decided. The A_60d outputs are not touched
# (C_crop writes in its own folders); only summary_<tag>.csv of 1.1.d is rewritten with the C_crop rows.
# Executed notebooks in ~/isimip05_C_executed (a notebook already there is skipped: the script can be relaunched).
# Usage: cd ~/crop_suitability && setsid nohup bash run_bio_C.sh > ~/bio_C.log 2>&1 < /dev/null &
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
run "$B11" 1.1.d || exit 1
run "$S3G" 3.g &
P3G=$!
for M in GFDL-ESM4 IPSL-CM6A-LR MRI-ESM2-0 MPI-ESM1-2-HR UKESM1-0-LL EC-Earth3; do
  while [ $(jobs -rp | grep -v "^$P3G$" | wc -l) -ge ${BIO_PAR:-2} ]; do sleep 60; done
  ISIMIP_GCMS=$M run "$B13" 1.3.a_$M &
done
for p in $(jobs -rp | grep -v "^$P3G$"); do wait $p; done
for M in GFDL-ESM4 IPSL-CM6A-LR MRI-ESM2-0 MPI-ESM1-2-HR UKESM1-0-LL EC-Earth3; do
  [ -f "$X/1.3.a_$M.ipynb" ] || { echo "FAILED: 1.3.a_$M missing, ensemble 1.3.a not run"; wait $P3G; exit 1; }
done
run "$B13" 1.3.a
wait $P3G
[ -f "$X/3.g.ipynb" ] && [ -f "$X/1.3.a.ipynb" ] && echo BIO_C_DONE || echo BIO_C_INCOMPLETE
