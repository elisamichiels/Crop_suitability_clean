#!/bin/bash
# Paper 2 (AMOC), EC-Earth3 grid: the beginning of the chain on the BIO split C_crop (test 1.b, 21 Dec 2026), W5E5,
# no radiation: 1.1.d (W5E5 on the EC-Earth3 grid) -> 3.g, in parallel with 1.3.a on EC-Earth3 historical and the
# four AMOC runs (raw and delta). Daily data through the cache (cu.cell_series). Stops before 4.f / 4.g.
# Runs alongside run_bio_C_ssp585.sh (0.5 deg): different grid, different output folders.
# Executed notebooks in ~/w5e5_C_executed (a notebook already there is skipped: the script can be relaunched).
# Usage: cd ~/crop_suitability && setsid nohup bash run_bio_C_amoc.sh > ~/bio_C_amoc.log 2>&1 < /dev/null &
export PYTHONPATH=$HOME/.local/lib/python3.11/site-packages${PYTHONPATH:+:$PYTHONPATH}
export HDF5_USE_FILE_LOCKING=FALSE CROP_GRID=ecearth3 CROP_SCEN=amoc CROP_REF=w5e5 CHOSEN_RAD=no_rad
export BIO_VARIANT=C_crop BIO_VARIANTS=C_crop
unset ISIMIP_GCMS ISIMIP_SSPS ISIMIP_PERIODS
cd "$(dirname "$0")"
X=$HOME/w5e5_C_executed; mkdir -p $X
run() { if [ -f "$X/$2.ipynb" ]; then echo "=== skip (done) $2"; return 0; fi
        echo "=== $(date '+%F %T') start $2"
        if jupyter nbconvert --to notebook --execute "$1" --output "$2" --output-dir $X --ExecutePreprocessor.timeout=-1 > $X/$2.log 2>&1; then
          echo "=== $(date '+%F %T') DONE $2"
        else
          echo "=== $(date '+%F %T') FAILED $2 (see $X/$2.log)"; return 1
        fi; }
P=1_SVM
run "$P/1_preprocessing_BIOvariables/1.1)_preprocessing_biovariables_ERA5/1.1.d)_preprocessing_BIOvariables_ERA5_MIRCA2000_no_threshold.ipynb" 1.1.d_amoc || exit 1
run "$P/3_SVM_train/3.g)_SVM_train_global/3.g)_SVM_train_global.ipynb" 3.g_amoc &
run "$P/1_preprocessing_BIOvariables/1.3)_preprocessing_biovariables_GCM/1.3.a)_BIOvariables_EC-Earth3_raw_and_delta.ipynb" 1.3.a_amoc
wait
[ -f "$X/3.g_amoc.ipynb" ] && [ -f "$X/1.3.a_amoc.ipynb" ] && echo BIO_C_AMOC_DONE || echo BIO_C_AMOC_INCOMPLETE
