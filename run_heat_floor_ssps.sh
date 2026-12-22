#!/bin/bash
# Heat floor (4.f) of the C_crop chain for the 4 SSPs (ISIMIP3b 0.5 deg, delta, 6 GCMs, 4 periods), one run per SSP in
# parallel (FLOOR_TAG=_<ssp>, one file per SSP); SSP3-7.0 starts when its 144 delta files are there and none was written
# in the last 10 minutes; then merge_heat_floor.py writes heat_floor_<crop>.nc (read by 4.g). 4.g is NOT run here.
# Executed notebooks: ~/isimip05_C_executed/4.f_<ssp>; DONE / FAILED lines in ~/heat_floor_ssps.log.
# Usage: cd ~/crop_suitability && setsid nohup bash run_heat_floor_ssps.sh > ~/heat_floor_ssps.log 2>&1 < /dev/null &
export PYTHONPATH=$HOME/.local/lib/python3.11/site-packages${PYTHONPATH:+:$PYTHONPATH}
export HDF5_USE_FILE_LOCKING=FALSE CROP_REF=w5e5 CHOSEN_RAD=no_rad BIO_VARIANT=C_crop GCM_BIO=delta
export CROP_GRID=isimip3b CROP_SCEN=isimip
unset ISIMIP_GCMS ISIMIP_PERIODS
cd "$(dirname "$0")"
F4="1_SVM/4_SVM_predict/4.f)_heat_floor/4.f)_heat_floor.ipynb"
X=$HOME/isimip05_C_executed; mkdir -p $X
DL=/eos/jeodpp/data/projects/DROUGHTOBS/elisa/Crop_suitability/outputs/grid_isimip3b/ref_w5e5/scen_isimip/1_biovariables/GCM_delta_mirca2000_cellareafrac0.05pct/C_crop_no_rad
run() { local E=$1
        echo "=== $(date '+%F %T') start 4.f $E"
        if ISIMIP_SSPS=$E FLOOR_TAG=_$E jupyter nbconvert --to notebook --execute "$F4" --output 4.f_$E --output-dir $X \
             --ExecutePreprocessor.timeout=-1 > $X/4.f_$E.log 2>&1; then
          echo "=== $(date '+%F %T') DONE 4.f $E"
        else
          echo "=== $(date '+%F %T') FAILED 4.f $E (see $X/4.f_$E.log)"
        fi; }
for E in ssp126 ssp245 ssp585; do
  run $E &
  sleep 120                                  # stagger the reading of the W5E5 daily data
done
until [ "$(ls $DL 2>/dev/null | grep -c 'ssp370_.*\.nc$')" -ge 144 ] && [ -z "$(find $DL -name '*ssp370_*.nc' -mmin -10 2>/dev/null)" ]; do sleep 60; done
echo "=== $(date '+%F %T') 144 delta files of SSP3-7.0"
run ssp370 &
wait
if grep -q "FAILED 4.f" ~/heat_floor_ssps.log; then
  echo "=== a 4.f run failed: no merge"
else
  python3 merge_heat_floor.py _ssp126 _ssp245 _ssp370 _ssp585 && echo "=== $(date '+%F %T') DONE merge"
fi
echo HEAT_FLOOR_SSPS_END
