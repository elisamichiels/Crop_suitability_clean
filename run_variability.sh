#!/bin/bash
# Internal variability of the AMOC runs with the final model (12.a, then 12.b): W5E5, no radiation, heat floor of 4.f.
# Waits for AMOC_CHAIN_DONE in the log of run_amoc_chain.sh (12.a reads the floor of 4.f and checks against 6.b).
# Executed notebooks in ~/w5e5_executed/<step>_<TAG>; a notebook already there is skipped.
# Usage: setsid nohup bash run_variability.sh > ~/variability.log 2>&1 &
LOG=${AMOC_LOG:-$HOME/amoc_chain.log}
until grep -q AMOC_CHAIN_DONE "$LOG" 2>/dev/null; do
  if grep -q FAILED "$LOG" 2>/dev/null; then echo "the AMOC chain failed: see $LOG"; exit 1; fi
  sleep 300
done
export PYTHONPATH=$HOME/.local/lib/python3.11/site-packages${PYTHONPATH:+:$PYTHONPATH}
export HDF5_USE_FILE_LOCKING=FALSE CROP_REF=w5e5 CHOSEN_RAD=no_rad
TAG=${TAG:-b6}
cd "$(dirname "$0")"
X=$HOME/w5e5_executed; mkdir -p $X
run() { if [ -f "$X/$2.ipynb" ]; then echo "=== skip (done) $2"; return 0; fi
        echo "=== $(date '+%F %T') $2"
        jupyter nbconvert --to notebook --execute "$1" --output "$2" --output-dir $X --ExecutePreprocessor.timeout=-1 \
          || { echo "FAILED $2"; exit 1; }; }
V=1_SVM/12_test_internal_variability
run "$V/12.a)_internal_variability_test.ipynb" 12.a_$TAG
run "$V/12.b)_robust_changes_maps.ipynb" 12.b_$TAG
echo VARIABILITY_DONE
