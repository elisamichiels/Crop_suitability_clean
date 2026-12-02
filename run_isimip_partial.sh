#!/bin/bash
# Early run of the ISIMIP3b ensemble on the GCMs already downloaded (all 15 aggregated files: historical and 4 SSPs x
# tasmax, tasmin, pr), while the download goes on: 1.3.a, 4.f, 4.g and 6.d at 0.7 deg (delta, the model of both
# papers) and at 0.5 deg (raw, the second model). The raw BIO of 1.3.a are reused by the full chains (run_isimip_chain.sh,
# run_isimip05_chain.sh), which then add the other GCMs; their 4.f / 4.g / 6.d outputs replace these.
# Executed notebooks in ~/isimip_partial_executed/<GCMs>/ (a notebook already there is skipped).
# PARTIAL_GRIDS="07" or "05" runs one grid only (default both, 0.7 deg first): two instances run the grids in parallel.
# Usage: setsid nohup bash run_isimip_partial.sh > ~/isimip_partial.log 2>&1 &
D=${ISIMIP_DIR:-/eos/jeodpp/data/projects/DROUGHTOBS/elisa/Crop_suitability/input_data}
GCMS=""
for M in GFDL-ESM4 IPSL-CM6A-LR MPI-ESM1-2-HR MRI-ESM2-0 UKESM1-0-LL EC-Earth3; do
  n=$(ls $D/ISIMIP3b_on_ecearth3grid/$M/*/*_${M}_*_day_*.nc 2>/dev/null | wc -l)
  [ "$n" -eq 15 ] && GCMS="$GCMS,$M"
done
GCMS=${GCMS#,}
[ -n "$GCMS" ] || { echo "no GCM complete yet"; exit 1; }
echo "complete GCMs: $GCMS"
export PYTHONPATH=$HOME/.local/lib/python3.11/site-packages${PYTHONPATH:+:$PYTHONPATH}
export HDF5_USE_FILE_LOCKING=FALSE CROP_REF=w5e5 CROP_SCEN=isimip CHOSEN_RAD=no_rad ISIMIP_GCMS=$GCMS
cd "$(dirname "$0")"
X=$HOME/isimip_partial_executed/$(echo $GCMS | tr ',' '_'); mkdir -p $X
run() { if [ -f "$X/$2.ipynb" ]; then echo "=== skip (done) $2"; return 0; fi
        echo "=== $(date '+%F %T') $2"
        jupyter nbconvert --to notebook --execute "$1" --output "$2" --output-dir $X --ExecutePreprocessor.timeout=-1 \
          || { echo "FAILED $2"; exit 1; }; }
P=1_SVM
B13="$P/1_preprocessing_BIOvariables/1.3)_preprocessing_biovariables_GCM/1.3.a)_BIOvariables_EC-Earth3_raw_and_delta.ipynb"
B4F="$P/4_SVM_predict/4.f)_heat_floor/4.f)_heat_floor.ipynb"
B4G="$P/4_SVM_predict/4.g)_SVM_predict_global/4.g)_SVM_predict_global.ipynb"
B6D="$P/6_Suitability_climate_soil_combined_AMOC/6.d)_climate_soil_ISIMIP_ensemble/6.d)_climate_soil_ISIMIP_ensemble.ipynb"
G=" ${PARTIAL_GRIDS:-07 05} "
if [[ $G == *" 07 "* ]]; then
  CROP_GRID=ecearth3 run "$B13" 07_1.3.a
  CROP_GRID=ecearth3 GCM_BIO=delta run "$B4F" 07_4.f_delta
  CROP_GRID=ecearth3 GCM_BIO=delta run "$B4G" 07_4.g_delta
  CROP_GRID=ecearth3 GCM_BIO=delta run "$B6D" 07_6.d_delta
fi
if [[ $G == *" 05 "* ]]; then
  CROP_GRID=isimip3b run "$B13" 05_1.3.a
  CROP_GRID=isimip3b GCM_BIO=raw run "$B4F" 05_4.f_raw
  CROP_GRID=isimip3b GCM_BIO=raw run "$B4G" 05_4.g_raw
  CROP_GRID=isimip3b GCM_BIO=raw run "$B6D" 05_6.d_raw
fi
echo ISIMIP_PARTIAL_DONE
