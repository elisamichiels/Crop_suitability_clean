#!/bin/bash
# AMOC chain of the final model (paper 2) after a change of the heat floor (4.f): 4.f -> 4.g -> 5.h -> 6.b with W5E5,
# no radiation, scenario set "amoc". Executed notebooks in ~/w5e5_executed/<step>_<TAG> (TAG, default b6 = base 6 degC of
# 15.d); a notebook already there is skipped, so the script can be relaunched.
# Usage: setsid nohup bash run_amoc_chain.sh > ~/amoc_chain.log 2>&1 &
export PYTHONPATH=$HOME/.local/lib/python3.11/site-packages${PYTHONPATH:+:$PYTHONPATH}
export HDF5_USE_FILE_LOCKING=FALSE CROP_REF=w5e5 CHOSEN_RAD=no_rad
TAG=${TAG:-b6}
cd "$(dirname "$0")"
X=$HOME/w5e5_executed; mkdir -p $X
run() { if [ -f "$X/$2.ipynb" ]; then echo "=== skip (done) $2"; return 0; fi
        echo "=== $(date '+%F %T') $2"
        jupyter nbconvert --to notebook --execute "$1" --output "$2" --output-dir $X --ExecutePreprocessor.timeout=-1 \
          || { echo "FAILED $2"; exit 1; }; }
P=1_SVM
run "$P/4_SVM_predict/4.f)_heat_floor/4.f)_heat_floor.ipynb" 4.f_$TAG
run "$P/4_SVM_predict/4.g)_SVM_predict_global/4.g)_SVM_predict_global.ipynb" 4.g_$TAG
run "$P/5_Suitability_climate_soil_combined_validation/5.h)_climate_soil_global/5.h)_climate_soil_global.ipynb" 5.h_$TAG
run "$P/6_Suitability_climate_soil_combined_AMOC/6.b)_climate_soil_AMOC_global/6.b)_climate_soil_AMOC_global.ipynb" 6.b_$TAG
echo AMOC_CHAIN_DONE
