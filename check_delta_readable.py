# Checks that every delta BIO file of the C_crop no_rad set (ISIMIP3b 0.5 deg) can be read (e.g. after a shutdown).
# Usage: python3 check_delta_readable.py   (prints the count and the unreadable files; writes nothing)
import glob
import xarray as xr

D = ("/eos/jeodpp/data/projects/DROUGHTOBS/elisa/Crop_suitability/outputs/grid_isimip3b/ref_w5e5/scen_isimip/"
     "1_biovariables/GCM_delta_mirca2000_cellareafrac0.05pct/C_crop_no_rad")
fs = sorted(glob.glob(D + "/BIOvariables_delta_*.nc"))
bad = []
for f in fs:
    try:
        with xr.open_dataset(f) as d:
            for v in d.data_vars:
                d[v].values.sum()
    except Exception as e:
        bad.append((f.split("/")[-1], str(e)[:80]))
print(len(fs), "files,", len(bad), "unreadable")
for b in bad:
    print(" ", *b)
