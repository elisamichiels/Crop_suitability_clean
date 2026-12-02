#!/bin/bash
# Bad-season analysis of the AMOC runs (11.x) again with W5E5 as the training reference (the final model of both
# papers): heat thresholds mapped on the W5E5 quantiles (11.b), physiological indicators on today's cropland (11.c) and
# on the land suitable, gained and lost of 6.b (11.d), variability between the halves of the runs (11.e), cells (11.f),
# QDM check (11.g). Outputs under ref_w5e5/ (the ERA5 ones are kept).
# RISK_ONLY="11.d 11.c" runs only those steps (default: all, 11.d first).
# Executed notebooks in ~/w5e5_executed (a notebook already there is skipped: the script can be relaunched).
# Usage: setsid nohup bash run_risk_w5e5.sh > ~/risk_w5e5.log 2>&1 &
export PYTHONPATH=$HOME/.local/lib/python3.11/site-packages${PYTHONPATH:+:$PYTHONPATH}
export HDF5_USE_FILE_LOCKING=FALSE CROP_REF=w5e5 CHOSEN_RAD=no_rad
ONLY=${RISK_ONLY:-"11.d 11.b 11.c 11.e 11.f 11.g"}
cd "$(dirname "$0")"
X=$HOME/w5e5_executed; mkdir -p $X
R=1_SVM/11_test_risk_indicators
run() { case " $ONLY " in *" ${2%_w5e5} "*) ;; *) return 0;; esac
        if [ -f "$X/$2.ipynb" ]; then echo "=== skip (done) $2"; return 0; fi
        echo "=== $(date '+%F %T') $2"
        jupyter nbconvert --to notebook --execute "$1" --output "$2" --output-dir $X --ExecutePreprocessor.timeout=-1 \
          || { echo "FAILED $2"; exit 1; }; }
RISK_HEAT=physio RISK_DOMAIN=suitable run "$R/11.a)_risk_indicators_test.ipynb" 11.d_w5e5
RISK_HEAT=mapped run "$R/11.a)_risk_indicators_test.ipynb" 11.b_w5e5
RISK_HEAT=physio run "$R/11.a)_risk_indicators_test.ipynb" 11.c_w5e5
run "$R/11.e)_risk_variability_test.ipynb" 11.e_w5e5
run "$R/11.f)_risk_cells_test.ipynb" 11.f_w5e5
run "$R/11.g)_risk_qdm_test.ipynb" 11.g_w5e5
echo RISK_W5E5_DONE
