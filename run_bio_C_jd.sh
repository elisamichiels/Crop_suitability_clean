#!/bin/bash
# JEO-desk: delta BIO of the C_crop chain (ISIMIP3b 0.5 deg, W5E5, no radiation) for the SSPs still missing, one SSP
# after the other, JD_PAR GCMs at a time (default 3 = the CPUs of JEO-desk). 1.3.a per GCM writes the delta files of
# its runs; a GCM/SSP with its 24 delta files (4 periods x 6 crops) already there is skipped (the script can be
# relaunched). Runs the notebook without Jupyter (run_nb_plain.py) with /usr/bin/python3 (the python with numpy).
# Logs: ~/13a_<GCM>_<ssp>.log per run, ~/13a_jd2.log the DONE / FAILED lines (wait on these, never on a PID).
# Usage (JEO-desk): cd /eos/jeodpp/data/projects/DROUGHTOBS/elisa/crop_suitability_jd &&
#                   setsid nohup bash run_bio_C_jd.sh > ~/bio_C_jd.log 2>&1 < /dev/null &
export HDF5_USE_FILE_LOCKING=FALSE CROP_GRID=isimip3b CROP_SCEN=isimip CROP_REF=w5e5 CHOSEN_RAD=no_rad
export BIO_VARIANT=C_crop BIO_VARIANTS=C_crop DAILY_CACHE=all
cd "$(dirname "$0")"
B13='1_SVM/1_preprocessing_BIOvariables/1.3)_preprocessing_biovariables_GCM/1.3.a)_BIOvariables_EC-Earth3_raw_and_delta.ipynb'
DL=/eos/jeodpp/data/projects/DROUGHTOBS/elisa/Crop_suitability/outputs/grid_isimip3b/ref_w5e5/scen_isimip/1_biovariables/GCM_delta_mirca2000_cellareafrac0.05pct/C_crop_no_rad
SSPS=${JD_SSPS:-"ssp245 ssp370"}
for E in $SSPS; do
  for M in GFDL-ESM4 IPSL-CM6A-LR MPI-ESM1-2-HR MRI-ESM2-0 UKESM1-0-LL EC-Earth3; do
    if [ "$(ls $DL 2>/dev/null | grep -c "^BIOvariables_delta_${M}_${E}_.*\.nc$")" -ge 24 ]; then
      echo "$M $E skip (24 files) $(date +%H:%M)" >> ~/13a_jd2.log; continue
    fi
    while [ "$(jobs -rp | wc -l)" -ge "${JD_PAR:-3}" ]; do sleep 60; done
    ( ISIMIP_GCMS=$M ISIMIP_SSPS=$E /usr/bin/python3 run_nb_plain.py "$B13" > ~/13a_${M}_${E}.log 2>&1 \
        && echo "$M $E DONE $(date +%H:%M)" >> ~/13a_jd2.log \
        || echo "$M $E FAILED $(date +%H:%M)" >> ~/13a_jd2.log ) &
  done
  wait                                   # finish one SSP before the next
done
echo "ALL_END $(date +%H:%M)" >> ~/13a_jd2.log
