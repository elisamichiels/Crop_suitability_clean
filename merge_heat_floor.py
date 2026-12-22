# Merges the per-SSP outputs of 4.f (FLOOR_TAG=_<ssp>, parallel runs) into heat_floor_<crop>.nc, the file read by 4.g.
# The floors come from the reference only and must be identical in every part (checked); the degree-days of the
# scenarios (gdd_<scenario>, gdd_mean_<scenario>) are united. floors.csv is copied from the first part.
# Usage on JEO-lab (same environment as 4.f):
#   CROP_GRID=isimip3b CROP_SCEN=isimip BIO_VARIANT=C_crop python3 merge_heat_floor.py _ssp126 _ssp245 _ssp370 _ssp585
import os, shutil, sys
os.environ.setdefault("HDF5_USE_FILE_LOCKING", "FALSE")
os.environ.setdefault("CROP_REF", "w5e5")
import numpy as np, xarray as xr
import crop_utils as cu

TAGS = sys.argv[1:]
assert TAGS, "give the FLOOR_TAG of each part, e.g. _ssp126 _ssp585"
CFG = cu.load_config()
SET = f"{os.environ.get('BIO_VARIANT', 'A_60d')}_{os.environ.get('CHOSEN_RAD', 'no_rad')}"
OUT = cu.out_dir(CFG, "4_heat_floor", cu.route(0.0005), SET if os.environ.get("GCM_BIO", "delta") == "delta" else f"{SET}_gcmraw")
crops = sorted({f.name[len("heat_floor_"):-len(TAGS[0] + ".nc")] for f in OUT.glob(f"heat_floor_*{TAGS[0]}.nc")})
assert crops, f"no heat_floor_*{TAGS[0]}.nc in {OUT}"
print(OUT, crops)
for crop in crops:
    parts = [xr.open_dataset(OUT / f"heat_floor_{crop}{t}.nc").load() for t in TAGS]
    base = parts[0]
    fixed = [v for v in base.data_vars if not v.startswith("gdd_")]          # floors per cell, highland zone
    for t, p in zip(TAGS[1:], parts[1:]):
        for v in fixed:
            assert np.allclose(np.nan_to_num(p[v].values), np.nan_to_num(base[v].values)), f"{crop}{t}: {v} differs"
        for k, a in base.attrs.items():
            if k.startswith("floor_"):
                assert np.isclose(float(p.attrs[k]), float(a)), f"{crop}{t}: attribute {k} differs"
    gdd = {}
    for p in parts:
        for v in p.data_vars:
            if v.startswith("gdd_"):
                if v in gdd:                                                 # the reference is in every part
                    assert np.allclose(np.nan_to_num(gdd[v].values), np.nan_to_num(p[v].values)), f"{crop}: {v} differs"
                else:
                    gdd[v] = p[v]
    merged = xr.Dataset({**{v: base[v] for v in fixed}, **gdd}, attrs={**base.attrs, "merged_from": " ".join(TAGS)})
    tmp = OUT / f"heat_floor_{crop}.nc.tmp"
    merged.to_netcdf(tmp)
    for p in parts:
        p.close()
    os.replace(tmp, OUT / f"heat_floor_{crop}.nc")
    print(f"{crop}: {sum(v.startswith('gdd_mean_') for v in gdd)} scenarios -> heat_floor_{crop}.nc", flush=True)
shutil.copy(OUT / f"floors{TAGS[0]}.csv", OUT / "floors.csv")
print("done")
