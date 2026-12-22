#!/bin/bash
# ISIMIP3b maps of the C_crop chain (0.5 deg, 6 GCMs, the SSPs of MAP_SSPS, default ssp126,ssp585 = those with delta BIO
# on 22 Dec 2026; the four GAEZ v5 periods, delta BIO),
# with the filters decided so far: heat floor per zone (15.f), no ECOCROP TMIN (18.d), no combined wheat; TMAX and
# frost not yet in the chain. 4.f -> 4.g -> 6.d, one at a time (memory). Rewrites the outputs of the SSP5-8.5
# 2081-2100 subset of 21 Dec (same filters). Executed notebooks: ~/isimip05_C_executed/*_all.
# Usage: cd ~/crop_suitability && setsid nohup bash run_maps_C_isimip_all.sh > ~/maps_C_all.log 2>&1 < /dev/null &
export PYTHONPATH=$HOME/.local/lib/python3.11/site-packages${PYTHONPATH:+:$PYTHONPATH}
export HDF5_USE_FILE_LOCKING=FALSE CROP_REF=w5e5 CHOSEN_RAD=no_rad BIO_VARIANT=C_crop GCM_BIO=delta
export CROP_GRID=isimip3b CROP_SCEN=isimip
unset ISIMIP_GCMS ISIMIP_PERIODS
export ISIMIP_SSPS=${MAP_SSPS:-ssp126,ssp585}   # 4.f reads the delta BIO of every run of the set: only SSPs with their files
cd "$(dirname "$0")"
P=1_SVM
F4="$P/4_SVM_predict/4.f)_heat_floor/4.f)_heat_floor.ipynb"
G4="$P/4_SVM_predict/4.g)_SVM_predict_global/4.g)_SVM_predict_global.ipynb"
D6="$P/6_Suitability_climate_soil_combined_AMOC/6.d)_climate_soil_ISIMIP_ensemble/6.d)_climate_soil_ISIMIP_ensemble.ipynb"
X=$HOME/isimip05_C_executed
mkdir -p $X
run() { echo "=== $(date '+%F %T') start $2"
        if jupyter nbconvert --to notebook --execute "$1" --output "$2" --output-dir $X --ExecutePreprocessor.timeout=-1 > $X/$2.log 2>&1; then
          echo "=== $(date '+%F %T') DONE $2"
        else
          echo "=== $(date '+%F %T') FAILED $2 (see $X/$2.log)"; return 1
        fi; }
run "$F4" 4.f_all && run "$G4" 4.g_all && run "$D6" 6.d_all
echo MAPS_C_ALL_END
