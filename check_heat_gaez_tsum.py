# Heat floor without a percentile (22 Dec 2026), two readings:
#  (1) the strict minimum of today's presence cells (p0) and p0.1, against the adopted p1 (4.f outputs, C_crop no_rad);
#  (2) the GAEZ v4 heat requirement used as GAEZ defines it: accumulated temperature Tsum (sum of the daily mean
#      temperature above 0 degC) over the growth cycle must reach the lower boundary of the accumulated heat units
#      range of the LUT (GAEZ4_Appendices.xlsx, table A4-6.1); GAEZ keeps the best LUT, so the most permissive one is
#      used (lowest lower boundary) with its own cycle length, at the best start of the year (half-month climatology
#      of 18.k, W5E5 + change for the runs).
#  Winter wheat: GAEZ counts the cycle without the dormancy; here approximated by the best 140-day window of
#  max(T, 0), i.e. an upper bound of the GAEZ Tsum (the rule is more permissive than GAEZ for winter wheat).
# Reads 4.f (C_crop) and the 18.k / 18.j half-month files and the 4.g suitability of 18.k (A_60d); writes nothing.
# Usage on JEO-lab:  CROP_GRID=isimip3b CROP_SCEN=isimip python3 check_heat_gaez_tsum.py
import json, os
from pathlib import Path
import numpy as np, pandas as pd, xarray as xr

# GAEZ v4 table A4-6.1: lowest 'lower boundary of accumulated heat units range' over the LUTs of the crop, its cycle
GAEZ = {"Maize_rf": (1750, 90, "maize temperate/subtropical 90 d"), "Soybean_rf": (1850, 105, "soybean temperate/subtropical 105 d"),
        "Rice_rf": (1900, 105, "japonica wetland rice 105 d"), "Potato_rf": (1200, 90, "white potato 90 d"),
        "Wheat-spring_rf": (1200, 90, "spring wheat 90 d"), "Wheat-winter_rf": (1300, 140, "winter wheat 35+105 d (approx.)")}

NB = Path(__file__).resolve().parent / "1_SVM/18_test_ecocrop_tmax/18.k)_frost_ecocrop_gaez_test.ipynb"
os.chdir(NB.parent)
cells = ["".join(c["source"]) for c in json.load(open(NB, encoding="utf-8"))["cells"] if c["cell_type"] == "code"]
g = {"__name__": "__main__", "display": print}
for k in range(3):
    exec(cells[k], g)
exec(cells[3].split("rows, chg = []")[0], g)
cu, CFG, REF, LAND = g["cu"], g["CFG"], g["REF"], g["LAND"]
HM_LEN, to_grid, clim, TH = g["HM_LEN"], g["to_grid"], g["clim"], g["TH"]
SCEN, ALLRUNS = g["SCEN"], g["ALLRUNS"]
LAND_MHA = g["LAND_MHA"]
mha = lambda a: float(np.nansum(LAND_MHA * a))
SOIL = g["SOIL"]


def wq(x, w, q):
    o = np.argsort(x); c = np.cumsum(w[o]) / w.sum()
    return float(x[o][min(np.searchsorted(c, q), x.size - 1)])


def tsum_best(s, days):
    # best window of `days` days (whole half-months) of the half-month climatology: max over the 24 starts of sum(max(T, 0) * days)
    T = np.clip(clim(TH, s), 0.0, None) * HM_LEN[:, None]          # (24, cells) degC day per half-month
    n = int(round(days / 15.2))
    ext = np.concatenate([T, T[: n - 1]], axis=0)
    return np.max(np.stack([ext[k: k + n].sum(axis=0) for k in range(24)]), axis=0)


# ---- (1) strict minimum of today's presence cells, from 4.f (C_crop)
FD = cu.out_dir(CFG, "4_heat_floor", cu.route(0.0005), "C_crop_no_rad")
r1 = []
for crop in GAEZ:
    hf = xr.open_dataset(FD / f"heat_floor_{crop}.nc")
    gdd, high = hf[f"gdd_{REF}"].values, hf["highland"].values == 1
    ha = np.nan_to_num(cu.crop_mask(CFG, crop)["area_ha"].values)
    pres = (ha > 0.0005 * np.nan_to_num(cu.land_area_ha(CFG))) & np.isfinite(gdd)
    for name, zm in (("low", ~high), ("high", high)):
        z = pres & zm
        r1.append({"crop": crop, "zone": name, "cells": int(z.sum()), "p0 (min)": float(gdd[z].min()),
                   "p0.1": wq(gdd[z], ha[z], 0.001), "p1 (adopted)": float(hf.attrs["floor_p1" + ("_high" if name == "high" else "")])})
pd.set_option("display.width", 220); pd.set_option("display.max_columns", 20)
print("(1) floor without percentile: strict minimum of today's presence cells (degree-days of 4.f, lower part of the cell)")
print(pd.DataFrame(r1).round(0).to_string(index=False))

# ---- (2) GAEZ Tsum requirement, best start, most permissive LUT; against the 4.g heat floor of 18.k (A_60d)
P4G = g["P4G"]
r2, chg = [], []
for crop, (need, days, lut) in GAEZ.items():
    with xr.open_dataset(P4G / f"suitability_{crop}.nc") as ds:
        S4 = ds[["suit_proba", "novel", "below_heat_floor"]].sel(scenario=SCEN).load()
    ha = np.nan_to_num(cu.crop_mask(CFG, crop)["area_ha"].values)
    pa = lambda m: 100 * ha[m].sum() / ha.sum()
    svm = {s: LAND & (np.nan_to_num(S4["suit_proba"].sel(scenario=s).values) >= cu.CLIMATE_P) for s in SCEN}
    rule = {"no heat floor": {s: np.zeros(LAND.shape, bool) for s in SCEN},
            "heat floor p1 (4.g of 18.k, A_60d)": {s: S4["below_heat_floor"].sel(scenario=s).values == 1 for s in SCEN},
            f"GAEZ Tsum >= {need} ({lut})": {s: to_grid((tsum_best(s, days) < need).astype(np.float32)) == 1 for s in SCEN}}
    NOV = {s: S4["novel"].sel(scenario=s).values == 1 for s in SCEN}
    for v, L in rule.items():
        S = {s: LAND & cu.suitable(svm[s] & ~L[s], SOIL[crop].values) for s in SCEN}
        r2.append({"crop": crop, "rule": v, "today's area removed (%)": pa(svm[REF] & L[REF]),
                   "suitable land today (Mha)": mha(S[REF])})
        for s in ALLRUNS:
            both = LAND & ~(NOV[s] | NOV[REF])
            sn, sr = mha(S[s] & both), mha(S[REF] & both)
            chg.append({"crop": crop, "rule": v, "group": "_".join(s.split("_")[-2:]),
                        "suitable change (%)": 100 * (sn - sr) / sr if sr else np.nan})
    print(crop, "done", flush=True)
print("\n(2) GAEZ heat requirement (W5E5, today)")
print(pd.DataFrame(r2).round(2).to_string(index=False))
c = pd.DataFrame(chg).groupby(["crop", "rule", "group"])["suitable change (%)"].agg(["median", "min", "max"])
print("\nsuitable land change, median / min / max over the 6 GCMs (%)")
print(c.round(1).to_string())
