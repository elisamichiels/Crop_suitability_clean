#!/bin/bash
# ISIMIP3b bias-adjusted daily climate (ISIMIP3BASD, reference W5E5 v2.0, 0.5 deg) for the CMIP6 application of the
# crop model (paper 1): tasmax, tasmin and pr of 6 GCMs (r1, as ISIMIP3b; GAEZ v5 uses the first five), historical
# 1981-2014 and SSP1-2.6 / 2-4.5 / 3-7.0 / 5-8.5 2015-2100 (SSP2-4.5 and EC-Earth3 from SecondaryInputData).
# Each (model, experiment, variable) is downloaded from files.isimip.org (wget -c: resumes partial files), merged in
# time and aggregated onto the EC-Earth3 grid with CDO remapcon (towards a coarser grid, as W5E5), then:
#   <input_data>/ISIMIP3b_on_ecearth3grid/<model>/<experiment>/<var>_<model>_<experiment>_day_<y0>-<y1>.nc
# A finished output is skipped, so the script can be rerun after an interruption.
#   DRY_RUN=1   list the URLs only
#   DELETE_RAW=1  delete the 0.5 deg files of a (model, experiment, variable) once its aggregated file is written
#                 (about 235 GB per model at 0.5 deg; they can be downloaded again)
#   CDO_THREADS=2  threads of the CDO remapping
# Usage on JEO-lab:  setsid nohup bash isimip_ensemble_download.sh > ~/isimip_ens.log 2>&1 &
export HDF5_USE_FILE_LOCKING=FALSE
D=${ISIMIP_DIR:-/eos/jeodpp/data/projects/DROUGHTOBS/elisa/Crop_suitability/input_data}
RAW=$D/ISIMIP3b
OUT=$D/ISIMIP3b_on_ecearth3grid
BASE=https://files.isimip.org/ISIMIP3b
GRID_REF=/eos/jeodpp/data/projects/DROUGHTOBS/elisa/GCM_downscaling/Input_data/ERA5_daily_on_ecearth3grid/tasmax_ERA5_day_1981-2020.nc
MODELS=${ISIMIP_MODELS:-"MRI-ESM2-0:r1i1p1f1 GFDL-ESM4:r1i1p1f1 IPSL-CM6A-LR:r1i1p1f1 MPI-ESM1-2-HR:r1i1p1f1 UKESM1-0-LL:r1i1p1f2 EC-Earth3:r1i1p1f1"}
EXPERIMENTS=${ISIMIP_EXPERIMENTS:-"historical ssp126 ssp245 ssp370 ssp585"}
VARS="tasmax tasmin pr"

if [ "$DRY_RUN" != 1 ]; then
  CDO=$(command -v cdo || ls ~/conda/envs/cdo/bin/cdo ~/envs/cdo/bin/cdo 2>/dev/null | head -1)
  [ -x "$CDO" ] || { echo "cdo not found"; exit 1; }
  [ -s ~/ecearth3_grid.txt ] || $CDO griddes $GRID_REF > ~/ecearth3_grid.txt
fi

for spec in $MODELS; do
  M=${spec%%:*}; R=${spec##*:}; m=$(echo $M | tr 'A-Z' 'a-z')
  for e in $EXPERIMENTS; do
    if [ $e = historical ]; then
      CHUNKS="1981_1990 1991_2000 2001_2010 2011_2014"; Y0=1981; Y1=2014
    else
      CHUNKS="2015_2020 2021_2030 2031_2040 2041_2050 2051_2060 2061_2070 2071_2080 2081_2090 2091_2100"; Y0=2015; Y1=2100
    fi
    ROOT=InputData
    if [ $e = ssp245 ] || [ $M = EC-Earth3 ]; then ROOT=SecondaryInputData; fi
    for v in $VARS; do
      out=$OUT/$M/$e/${v}_${M}_${e}_day_${Y0}-${Y1}.nc
      urls=""
      for y in $CHUNKS; do
        urls="$urls $BASE/$ROOT/climate/atmosphere/bias-adjusted/global/daily/$e/$M/${m}_${R}_w5e5_${e}_${v}_global_daily_${y}.nc"
      done
      if [ "$DRY_RUN" = 1 ]; then printf '%s\n' $urls; continue; fi
      if [ -s "$out" ]; then echo "skip $M $e $v"; continue; fi
      dir=$RAW/$M/$e/$v
      mkdir -p "$dir" "$OUT/$M/$e"
      failed=$(printf '%s\n' $urls | xargs -P 4 -I{} sh -c 'wget -q -c -P "$1" "$0" || echo "FAILED $0"' {} "$dir")
      if [ -n "$failed" ]; then echo "$failed"; echo "INCOMPLETE $M $e $v: download failed"; continue; fi
      files=""
      for y in $CHUNKS; do files="$files $dir/${m}_${R}_w5e5_${e}_${v}_global_daily_${y}.nc"; done
      missing=0
      for f in $files; do [ -s "$f" ] || missing=$((missing + 1)); done
      if [ $missing -gt 0 ]; then echo "INCOMPLETE $M $e $v: $missing files missing"; continue; fi
      if $CDO -P ${CDO_THREADS:-2} -s -O -f nc4 -z zip_4 -remapcon,$HOME/ecearth3_grid.txt -mergetime $files "$OUT/$M/$e/tmp_$v.nc"; then
        mv "$OUT/$M/$e/tmp_$v.nc" "$out"
        echo "$(date '+%F %T') ok $M $e $v"
        if [ "$DELETE_RAW" = 1 ]; then rm -f $files; fi
      else
        rm -f "$OUT/$M/$e/tmp_$v.nc"
        echo "CDO FAILED $M $e $v"
      fi
    done
  done
done
echo ISIMIP_DONE
