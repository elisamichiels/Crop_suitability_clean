# Check of the highland heat floor of potato (4.f, C_crop no_rad, 21 Dec 2026): 229 degree-days at 0.5 deg against
# 1172 in the lowland. Lists the highland presence cells of potato with their degree-days, season and elevation,
# by region, and the weighted percentiles of each zone. Reads only the outputs of 4.f (heat_floor_Potato_rf.nc).
# Usage on JEO-lab:  CROP_GRID=isimip3b python3 check_potato_highland.py ; CROP_GRID=ecearth3 python3 check_potato_highland.py
import os
os.environ.setdefault("HDF5_USE_FILE_LOCKING", "FALSE")
os.environ.setdefault("CROP_REF", "w5e5")
import numpy as np, pandas as pd, xarray as xr
import crop_utils as cu

CROP, SET, THR = "Potato_rf", "C_crop_no_rad", 0.0005
CFG = cu.load_config()
REF, PERIOD = cu.REF_LABEL, ("1981", "2014")
TAG = f"{REF}_{PERIOD[0]}_{PERIOD[1]}_{cu.GRID_TAG}"
ROUTE = cu.route(THR)
F = cu.out_dir(CFG, "4_heat_floor", ROUTE, SET) / f"heat_floor_{CROP}.nc"
B = cu.out_dir(CFG, "1_biovariables", f"{REF}_{ROUTE}", "C_crop") / f"BIOvariables_{TAG}_{CROP}.nc"
R = cu.out_dir(CFG, cu.MASKS) / f"relief_{cu.GRID_TAG}.nc"
print(F)

hf, bio, rel = xr.open_dataset(F), xr.open_dataset(B), xr.open_dataset(R)
gdd, gddm, high = hf[f"gdd_{REF}"].values, hf[f"gdd_mean_{REF}"].values, hf["highland"].values == 1
area = np.nan_to_num(cu.crop_mask(CFG, CROP)["area_ha"].values)
pres = (area > THR * np.nan_to_num(cu.land_area_ha(CFG))) & np.isfinite(gdd)
lat2, lon2 = np.meshgrid(hf["lat"].values, hf["lon"].values, indexing="ij")


def region(la, lo):
    if lo < -30:
        return "Andes / Americas S" if la < 15 else "N/C America"
    if -20 <= lo < 55 and la < 20:
        return "Africa highlands"
    if lo < 45:
        return "Europe / Turkey / Caucasus"
    if 60 <= lo < 105 and 25 <= la < 40:
        return "Himalaya / Tibet"
    if lo >= 95:
        return "China / E Asia"
    return "Iran / C Asia / other"


def wq(x, w, qs):
    o = np.argsort(x); c = np.cumsum(w[o]) / w.sum()
    return [float(x[o][min(np.searchsorted(c, q), x.size - 1)]) for q in qs]


QS = [0.01, 0.05, 0.10, 0.25, 0.50]
for name, z in (("lowland", pres & ~high), ("highland", pres & high)):
    print(f"{name}: {z.sum()} presence cells, {area[z].sum() / 1e6:.2f} Mha; weighted percentiles "
          + ", ".join(f"p{100 * q:g} {v:.0f}" for q, v in zip(QS, wq(gdd[z], area[z], QS))))

z = pres & high
sow, mat = bio["sowing_doy"].values[z], bio["maturity_doy"].values[z]
df = pd.DataFrame({"lat": lat2[z], "lon": lon2[z], "area_kha": area[z] / 1e3, "gdd_lower": gdd[z], "gdd_mean": gddm[z],
                   "sow": sow, "mat": mat, "season_d": np.where(mat >= sow, mat - sow, mat + 365 - sow),
                   "elev_p10": rel["elev_p10"].values[z], "elev_mean": rel["elev_mean"].values[z]})
df["mean_T_excess"] = df["gdd_lower"] / df["season_d"]      # mean (T - 5 degC) over the season, lower part of the cell
df["region"] = [region(a, o) for a, o in zip(df["lat"], df["lon"])]
pd.set_option("display.width", 200); pd.set_option("display.max_rows", 80)
g = df.groupby("region").apply(lambda d: pd.Series({
    "cells": len(d), "area_kha": d["area_kha"].sum(), "gdd_median": d["gdd_lower"].median(),
    "gdd_min": d["gdd_lower"].min(), "cells_below_400": int((d["gdd_lower"] < 400).sum()),
    "area_below_400_kha": d.loc[d["gdd_lower"] < 400, "area_kha"].sum(), "season_d_median": d["season_d"].median(),
    "elev_p10_median": d["elev_p10"].median()}))
print("\nhighland presence cells by region\n", g.round(1).to_string())
low = df[df["gdd_lower"] < 500].sort_values("gdd_lower")
print(f"\nhighland cells below 500 degree-days ({len(low)} cells, {low['area_kha'].sum():.0f} kha)\n",
      low.round(1).head(60).to_string(index=False))
