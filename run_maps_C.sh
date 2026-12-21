#!/bin/bash
# Maps of the C_crop chain before the JEO-lab shutdown (21 Dec 2026), with the filters decided so far: heat floor per
# zone (15.f), no ECOCROP TMIN (18.d), no combined wheat; TMAX and frost not yet in the chain (provisional maps).
#   AMOC (EC-Earth3 grid): waits for 3.g_amoc and 1.3.a_amoc of run_bio_C_amoc.sh, then 4.f -> 4.g -> 5.h -> 6.b;
#   SSP5-8.5 2081-2100 (0.5 deg, 6 GCMs, delta): waits for 3.g and 1.3.a_585_2100 of run_bio_C_ssp585.sh, then
#   4.f -> 4.g -> 6.d on that subset only (ISIMIP_SSPS / ISIMIP_PERIODS).
# Executed notebooks: ~/w5e5_C_executed/*_amoc_maps and ~/isimip05_C_executed/*_585_2100 (the full runs of January use
# other names and rewrite the outputs).
# Usage: cd ~/crop_suitability && setsid nohup bash run_maps_C.sh > ~/maps_C.log 2>&1 < /dev/null &
export PYTHONPATH=$HOME/.local/lib/python3.11/site-packages${PYTHONPATH:+:$PYTHONPATH}
export HDF5_USE_FILE_LOCKING=FALSE CROP_REF=w5e5 CHOSEN_RAD=no_rad BIO_VARIANT=C_crop GCM_BIO=delta
cd "$(dirname "$0")"
P=1_SVM
F4="$P/4_SVM_predict/4.f)_heat_floor/4.f)_heat_floor.ipynb"
G4="$P/4_SVM_predict/4.g)_SVM_predict_global/4.g)_SVM_predict_global.ipynb"
H5="$P/5_Suitability_climate_soil_combined_validation/5.h)_climate_soil_global/5.h)_climate_soil_global.ipynb"
B6="$P/6_Suitability_climate_soil_combined_AMOC/6.b)_climate_soil_AMOC_global/6.b)_climate_soil_AMOC_global.ipynb"
D6="$P/6_Suitability_climate_soil_combined_AMOC/6.d)_climate_soil_ISIMIP_ensemble/6.d)_climate_soil_ISIMIP_ensemble.ipynb"
run() { local X=$1; shift
        if [ -f "$X/$2.ipynb" ]; then echo "=== skip (done) $2"; return 0; fi
        echo "=== $(date '+%F %T') start $2"
        if jupyter nbconvert --to notebook --execute "$1" --output "$2" --output-dir $X --ExecutePreprocessor.timeout=-1 > $X/$2.log 2>&1; then
          echo "=== $(date '+%F %T') DONE $2"
        else
          echo "=== $(date '+%F %T') FAILED $2 (see $X/$2.log)"; return 1
        fi; }
wait_for() { until [ -f "$1" ]; do sleep 60; done; }

amoc() (
  export CROP_GRID=ecearth3 CROP_SCEN=amoc
  unset ISIMIP_GCMS ISIMIP_SSPS ISIMIP_PERIODS
  X=$HOME/w5e5_C_executed
  wait_for $X/3.g_amoc.ipynb; wait_for $X/1.3.a_amoc.ipynb
  run $X "$F4" 4.f_amoc_maps && run $X "$G4" 4.g_amoc_maps && run $X "$H5" 5.h_amoc_maps && run $X "$B6" 6.b_amoc_maps
)
ssp585() (
  export CROP_GRID=isimip3b CROP_SCEN=isimip ISIMIP_SSPS=ssp585 ISIMIP_PERIODS=2081-2100
  unset ISIMIP_GCMS
  X=$HOME/isimip05_C_executed
  wait_for $X/3.g.ipynb
  # the per-GCM 1.3.a (JEO-lab and JEO-desk) write the delta BIO of their runs: wait for the 36 files (6 GCMs x 6
  # crops) of SSP5-8.5 2081-2100, none written in the last 10 minutes
  DL=/eos/jeodpp/data/projects/DROUGHTOBS/elisa/Crop_suitability/outputs/grid_isimip3b/ref_w5e5/scen_isimip/1_biovariables/GCM_delta_mirca2000_cellareafrac0.05pct/C_crop_no_rad
  until [ "$(ls $DL 2>/dev/null | grep -c 'ssp585_2081-2100_.*\.nc$')" -ge 36 ] && [ -z "$(find $DL -name '*ssp585_2081-2100_*.nc' -mmin -10 2>/dev/null)" ]; do sleep 60; done
  echo "=== $(date '+%F %T') 36 delta files of SSP5-8.5 2081-2100: stopping the pass 2 of run_bio_C_585_seq.sh"
  pkill -f "bash run_bio_C_585_seq.sh"
  for p in $(pgrep -f "jupyter-nbconvert.*--output 1.3.a_.*_585"); do pkill -P $p; kill $p; done
  run $X "$F4" 4.f_585_2100 && run $X "$G4" 4.g_585_2100 && run $X "$D6" 6.d_585_2100
)
amoc &
ssp585 &
wait
echo MAPS_C_END
