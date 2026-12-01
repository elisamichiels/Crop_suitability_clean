#!/bin/bash
# Chain of the ISIMIP3b ensemble (paper 1) on JEO-lab, after isimip_ensemble_download.sh (waits for ISIMIP_DONE in its
# log): W5E5 training reference, no radiation, scenario set "isimip" (6 GCMs x 4 SSPs x 4 GAEZ v5 periods).
#   00 -> 1.3.a -> 4.f -> 4.g -> 6.d (GCM_BIO=delta, main) -> 4.f -> 4.g -> 6.d (GCM_BIO=raw, sensitivity) -> 17.a
# Executed notebooks in ~/isimip_executed (a notebook already executed there is skipped: the script can be relaunched).
# Usage: setsid nohup bash run_isimip_chain.sh > ~/isimip_chain.log 2>&1 &
LOG=${ISIMIP_LOG:-$HOME/isimip_ens.log}
until grep -q ISIMIP_DONE "$LOG" 2>/dev/null; do sleep 600; done
if grep -qE "INCOMPLETE|CDO FAILED" "$LOG"; then echo "the download has failures: rerun isimip_ensemble_download.sh first"; grep -E "INCOMPLETE|CDO FAILED" "$LOG"; exit 1; fi
export PYTHONPATH=$HOME/.local/lib/python3.11/site-packages${PYTHONPATH:+:$PYTHONPATH}
export HDF5_USE_FILE_LOCKING=FALSE CROP_REF=w5e5 CROP_SCEN=isimip CHOSEN_RAD=no_rad
cd "$(dirname "$0")"
X=$HOME/isimip_executed; mkdir -p $X
run() { if [ -f "$X/$2.ipynb" ]; then echo "=== skip (done) $2"; return 0; fi
        echo "=== $(date '+%F %T') $2"
        jupyter nbconvert --to notebook --execute "$1" --output "$2" --output-dir $X --ExecutePreprocessor.timeout=-1 \
          || { echo "FAILED $2"; exit 1; }; }
P=1_SVM
run 00_config_and_inventory.ipynb 00
run "$P/1_preprocessing_BIOvariables/1.3)_preprocessing_biovariables_GCM/1.3.a)_BIOvariables_EC-Earth3_raw_and_delta.ipynb" 1.3.a
for mode in delta raw; do
  export GCM_BIO=$mode
  run "$P/4_SVM_predict/4.f)_heat_floor/4.f)_heat_floor.ipynb" 4.f_$mode
  run "$P/4_SVM_predict/4.g)_SVM_predict_global/4.g)_SVM_predict_global.ipynb" 4.g_$mode
  run "$P/6_Suitability_climate_soil_combined_AMOC/6.d)_climate_soil_ISIMIP_ensemble/6.d)_climate_soil_ISIMIP_ensemble.ipynb" 6.d_$mode
done
unset GCM_BIO
run "$P/17_test_isimip_historical/17.a)_isimip_historical_vs_w5e5_test.ipynb" 17.a
echo ISIMIP_CHAIN_DONE
