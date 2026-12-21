# Test of a rule for the heat floor (4.f, C_crop no_rad, 21 Dec 2026): leave out of the floor the presence cells whose
# GGCMI season is nearly without heat at the cell mean (mean of T - T_base over the season below X degC), e.g. the
# altiplano and Afghan highland cells of potato with cold-season calendars. Per crop and zone: cells left out, the new
# p1 floor, today's area below it, and per scenario the land (Mha) below the floor with the current and the new floors.
# Reads only the outputs of 4.f; writes ~/floor_exclusion_<grid>.csv.
# Usage on JEO-lab:  CROP_GRID=isimip3b CROP_SCEN=isimip python3 check_floor_exclusion.py ; CROP_GRID=ecearth3 python3 check_floor_exclusion.py
import os
os.environ.setdefault("HDF5_USE_FILE_LOCKING", "FALSE")
os.environ.setdefault("CROP_REF", "w5e5")
from pathlib import Path
import numpy as np, pandas as pd, xarray as xr
import crop_utils as cu

SET, THR, Q, MIN_ZONE_CELLS = "C_crop_no_rad", 0.0005, 0.01, 20
CROPS = ["Maize_rf", "Potato_rf", "Soybean_rf", "Rice_rf", "Wheat-winter_rf", "Wheat-spring_rf"]
XS = [None, 0.5, 1.0, 2.0]          # leave out presence cells with mean (T - T_base) at the cell mean below X degC
CFG = cu.load_config()
REF, PERIOD = cu.REF_LABEL, ("1981", "2014")
TAG = f"{REF}_{PERIOD[0]}_{PERIOD[1]}_{cu.GRID_TAG}"
ROUTE = cu.route(THR)
FD = cu.out_dir(CFG, "4_heat_floor", ROUTE, SET)
BD = cu.out_dir(CFG, "1_biovariables", f"{REF}_{ROUTE}", "C_crop")
LAND_HA = np.nan_to_num(cu.land_area_ha(CFG))
print(FD)


def wq(x, w, q):
    o = np.argsort(x); c = np.cumsum(w[o]) / w.sum()
    return float(x[o][min(np.searchsorted(c, q), x.size - 1)])


rows = []
for crop in CROPS:
    try:
        hf = xr.open_dataset(FD / f"heat_floor_{crop}.nc")
        bio = xr.open_dataset(BD / f"BIOvariables_{TAG}_{crop}.nc")
    except Exception as e:
        print(crop, "skipped:", e); continue
    gdd, gddm, high = hf[f"gdd_{REF}"].values, hf[f"gdd_mean_{REF}"].values, hf["highland"].values == 1
    sow, mat = bio["sowing_doy"].values, bio["maturity_doy"].values
    slen = np.where(mat >= sow, mat - sow, mat + 365 - sow)
    excess = gddm / np.where(slen > 0, slen, np.nan)           # mean (T - T_base) over the season, cell mean
    area = np.nan_to_num(cu.crop_mask(CFG, crop)["area_ha"].values)
    pres = (area > THR * LAND_HA) & np.isfinite(gdd)
    land = np.isfinite(gdd)
    scen = [v.removeprefix("gdd_") for v in hf.data_vars if v.startswith("gdd_") and not v.startswith("gdd_mean_")]
    cur = hf["floor_p1_cell"].values
    for X in XS:
        keep = pres if X is None else pres & (np.nan_to_num(excess, nan=-1) >= X)
        fl = {}
        for name, zm in (("low", ~high), ("high", high)):
            z = keep & zm
            zz = z if z.sum() >= MIN_ZONE_CELLS else keep
            fl[name] = wq(gdd[zz], area[zz], Q)
        new = np.where(high, fl["high"], fl["low"])
        r = {"crop": crop, "rule": "current (all presence cells)" if X is None else f"leave out excess < {X} degC",
             "left out low": int((pres & ~high & ~keep).sum()), "left out high": int((pres & high & ~keep).sum()),
             "left out area (kha)": area[pres & ~keep].sum() / 1e3,
             "floor p1 low": fl["low"], "floor p1 high": fl["high"],
             "today's area below floor (%)": 100 * area[pres & (gdd < new)].sum() / area[pres].sum()}
        for sc in scen:
            g = hf[f"gdd_{sc}"].values
            r[f"below floor, {sc} (Mha)"] = LAND_HA[land & (g < new)].sum() / 1e6
        rows.append(r)
        if X is None and not np.allclose(np.nan_to_num(new[land]), np.nan_to_num(cur[land]), atol=0.5):
            print(f"  warning {crop}: recomputed current floor differs from floor_p1_cell of 4.f")
    print(crop, "done", flush=True)

df = pd.DataFrame(rows)
out = Path.home() / f"floor_exclusion_{cu.GRID_TAG}.csv"
df.to_csv(out, index=False)
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 12); pd.set_option("display.max_colwidth", 30)
print(df.iloc[:, :8].round(1).to_string(index=False))
sc_cols = [c for c in df.columns if c.startswith("below floor")]
print("\nland below the floor (Mha) per scenario: change of the rule against the current floor")
base = df[df["rule"].str.startswith("current")].set_index("crop")[sc_cols]
for X in XS[1:]:
    d = df[df["rule"] == f"leave out excess < {X} degC"].set_index("crop")[sc_cols] - base
    print(f"rule excess < {X}: min / max over scenarios (Mha)")
    print(pd.DataFrame({"min": d.min(axis=1), "max": d.max(axis=1)}).round(2).to_string())
print("written", out)
