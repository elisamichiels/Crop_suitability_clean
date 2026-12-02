#!/bin/bash
# The ISIMIP3b ensemble on its native 0.5 deg grid (CROP_GRID = isimip3b): a second model, trained on W5E5 at 0.5 deg
# (same grid as ISIMIP3b, no regridding of the climate; MIRCA2000, soil and relief aggregated to 0.5 deg), applied to the
# six GCMs directly (GCM_BIO = raw, main at 0.5 deg) and with the delta (sensitivity).
#   training now: 00 -> 0.1 -> 1.1.d -> 0.5 -> 2.g -> 3.g
#   then 1.3.a per GCM as each GCM is downloaded; after the download (ISIMIP_DONE): 1.3.a -> 4.f / 4.g / 5.h / 6.d (delta) -> 4.f / 4.g / 6.d (raw) -> 17.a
# Executed notebooks in ~/isimip05_executed (a notebook already there is skipped: the script can be relaunched).
# Usage: setsid nohup bash run_isimip05_chain.sh > ~/isimip05_chain.log 2>&1 &
export PYTHONPATH=$HOME/.local/lib/python3.11/site-packages${PYTHONPATH:+:$PYTHONPATH}
export HDF5_USE_FILE_LOCKING=FALSE CROP_GRID=isimip3b CROP_REF=w5e5 CROP_SCEN=isimip CHOSEN_RAD=no_rad
cd "$(dirname "$0")"
X=$HOME/isimip05_executed; mkdir -p $X
run() { if [ -f "$X/$2.ipynb" ]; then echo "=== skip (done) $2"; return 0; fi
        echo "=== $(date '+%F %T') $2"
        jupyter nbconvert --to notebook --execute "$1" --output "$2" --output-dir $X --ExecutePreprocessor.timeout=-1 \
          || { echo "FAILED $2"; exit 1; }; }
P=1_SVM
run 00_config_and_inventory.ipynb 00
run "$P/0_preprocessing_masks/0.1)_preprocessing_input_data.ipynb" 0.1
run "$P/1_preprocessing_BIOvariables/1.1)_preprocessing_biovariables_ERA5/1.1.d)_preprocessing_BIOvariables_ERA5_MIRCA2000_no_threshold.ipynb" 1.1.d
run "$P/0_preprocessing_masks/0.5)_relief_ecearth3.ipynb" 0.5
run "$P/2_soil_suitability_gaez/2.g)_Aggregate_SoilSuitability_global.ipynb" 2.g
run "$P/3_SVM_train/3.g)_SVM_train_global/3.g)_SVM_train_global.ipynb" 3.g
echo TRAINING_DONE
LOG=${ISIMIP_LOG:-$HOME/isimip_ens.log}
# 1.3.a, raw BIO: one notebook per GCM (separate processes; the forked BIO_WORKERS of 1.3.a were much slower on JEO-lab),
# each started as soon as the 15 aggregated files of its GCM are downloaded, BIO_PAR at a time (2 by default: memory).
# The raw BIO of a GCM are written by its own notebook only; 1.3.a on the whole ensemble then only computes the delta.
D=${ISIMIP_DIR:-/eos/jeodpp/data/projects/DROUGHTOBS/elisa/Crop_suitability/input_data}
B13="$P/1_preprocessing_BIOvariables/1.3)_preprocessing_biovariables_GCM/1.3.a)_BIOvariables_EC-Earth3_raw_and_delta.ipynb"
bio_gcm() {
  until [ "$(ls $D/ISIMIP3b_on_ecearth3grid/$1/*/*_${1}_*_day_*.nc 2>/dev/null | wc -l)" -eq 15 ]; do
    grep -q ISIMIP_DONE "$LOG" 2>/dev/null && { echo "FAILED 1.3.a_$1: download incomplete"; return 1; }
    sleep 600
  done
  ISIMIP_GCMS=$1 run "$B13" 1.3.a_$1
}
for M in GFDL-ESM4 IPSL-CM6A-LR MRI-ESM2-0 MPI-ESM1-2-HR UKESM1-0-LL EC-Earth3; do
  while [ $(jobs -rp | wc -l) -ge ${BIO_PAR:-2} ]; do wait -n; done
  bio_gcm $M &
done
wait
for M in GFDL-ESM4 IPSL-CM6A-LR MRI-ESM2-0 MPI-ESM1-2-HR UKESM1-0-LL EC-Earth3; do
  [ -f "$X/1.3.a_$M.ipynb" ] || { echo "FAILED 1.3.a: $M missing"; exit 1; }
done
until grep -q ISIMIP_DONE "$LOG" 2>/dev/null; do sleep 600; done
if grep -qE "INCOMPLETE|CDO FAILED" "$LOG"; then echo "the download has failures: rerun isimip_ensemble_download.sh first"; exit 1; fi
run "$B13" 1.3.a
for mode in delta raw; do
  export GCM_BIO=$mode
  run "$P/4_SVM_predict/4.f)_heat_floor/4.f)_heat_floor.ipynb" 4.f_$mode
  run "$P/4_SVM_predict/4.g)_SVM_predict_global/4.g)_SVM_predict_global.ipynb" 4.g_$mode
  [ $mode = delta ] && run "$P/5_Suitability_climate_soil_combined_validation/5.h)_climate_soil_global/5.h)_climate_soil_global.ipynb" 5.h
  run "$P/6_Suitability_climate_soil_combined_AMOC/6.d)_climate_soil_ISIMIP_ensemble/6.d)_climate_soil_ISIMIP_ensemble.ipynb" 6.d_$mode
done
unset GCM_BIO
run "$P/17_test_isimip_historical/17.a)_isimip_historical_vs_w5e5_test.ipynb" 17.a
echo ISIMIP05_CHAIN_DONE
