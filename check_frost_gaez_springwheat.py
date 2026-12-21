# Where does the GAEZ frost-free period rule of 18.k remove today's spring wheat (3.7 % of today's area, W5E5)?
# Runs the set-up and the rule of the 18.k notebook itself (code cells 0-1, the reference part of cell 2, the
# functions of cell 3), for W5E5 only; writes nothing. Prints the removed area by region, with latitude, elevation,
# season length and frost-free days of the removed presence cells.
# Usage on JEO-lab:  CROP_GRID=isimip3b CROP_SCEN=isimip LIM_CROPS=Wheat-spring_rf python3 check_frost_gaez_springwheat.py
import json, os
from pathlib import Path
import numpy as np, pandas as pd, xarray as xr

NB = Path(__file__).resolve().parent / "1_SVM/18_test_ecocrop_tmax/18.k)_frost_ecocrop_gaez_test.ipynb"
os.chdir(NB.parent)
cells = ["".join(c["source"]) for c in json.load(open(NB, encoding="utf-8"))["cells"] if c["cell_type"] == "code"]
g = {"__name__": "__main__", "display": print}
exec(cells[0], g)
exec(cells[1], g)
exec(cells[2].replace("for s in SC:", "for s in [REF]:"), g)      # reference only
exec(cells[3].split("rows, chg = []")[0], g)                    # the rules, without the loop of the scenarios
cu, CFG, REF, crop = g["cu"], g["CFG"], g["REF"], "Wheat-spring_rf"
I, J, LAND = g["I"], g["J"], g["LAND"]

fail = g["to_grid"](g["gaez_ffp"](REF, crop, False).astype(np.float32)) == 1
use, ok, cy = g["season_half"](crop)
T = g["clim"](g["TH"], REF)
ffp = (g["HM_LEN"][:, None] * (T > 10)).sum(axis=0)
ha = np.nan_to_num(cu.crop_mask(CFG, crop)["area_ha"].values)
pres = LAND & (cu.cell_area_frac(CFG, ha) > g["CELL_AREA_THR"])
with xr.open_dataset(g["P4G"] / f"suitability_{crop}.nc") as ds:
    S4 = ds[["suit_proba", "below_heat_floor"]].sel(scenario=REF).load()
base = LAND & (np.nan_to_num(S4["suit_proba"].values) >= cu.CLIMATE_P) & (S4["below_heat_floor"].values != 1)
rel = xr.open_dataset(cu.out_dir(CFG, cu.MASKS) / f"relief_{cu.GRID_TAG}.nc")
lat2, lon2 = np.meshgrid(g["GRID"]["lat"], g["GRID"]["lon"], indexing="ij")
rm = base & fail & (ha > 0)
print(f"today's area removed: {100 * ha[rm].sum() / ha.sum():.2f} % ({ha[rm].sum() / 1e6:.2f} Mha of {ha.sum() / 1e6:.1f})")


def region(la, lo):
    if lo < -30:
        return "S America" if la < 15 else ("Canada / N USA" if la >= 45 else "USA / Mexico")
    if lo < 45:
        return "Africa" if la < 30 else ("N Europe / Scandinavia" if la >= 55 else "Europe / Turkey")
    if 70 <= lo < 105 and 26 <= la < 40:
        return "Tibet / Himalaya"
    if la >= 50:
        return "Russia / Siberia N of 50"
    if lo < 90:
        return "Kazakhstan / C Asia / Iran / Afghanistan"
    return "Mongolia / China / E Asia"


FF, CY = g["to_grid"](ffp.astype(np.float32)), g["to_grid"](cy.astype(np.float32))
df = pd.DataFrame({"lat": lat2[rm], "lon": lon2[rm], "area_kha": ha[rm] / 1e3, "presence": pres[rm],
                   "elev_mean": rel["elev_mean"].values[rm], "season_d": CY[rm], "frostfree_d": FF[rm]})
df["region"] = [region(a, o) for a, o in zip(df["lat"], df["lon"])]
pd.set_option("display.width", 200)
out = df.groupby("region").agg(cells=("lat", "size"), area_kha=("area_kha", "sum"), presence_cells=("presence", "sum"),
                               lat_median=("lat", "median"), elev_median=("elev_mean", "median"),
                               season_d=("season_d", "median"), frostfree_d=("frostfree_d", "median"))
out["share of removed (%)"] = 100 * out["area_kha"] / out["area_kha"].sum()
print(out.sort_values("area_kha", ascending=False).round(1).to_string())
print("\nlargest removed cells\n", df.sort_values("area_kha", ascending=False).head(15).round(1).to_string(index=False))

# GAEZ v4 cycle lengths of the spring wheat LUTs (GAEZ v4 model documentation, LUT list: 90, 105, 120, 135, 150 days)
# instead of the GGCMI season: a cell fails only if LGPt10 is shorter than the cycle (the shortest LUT = the best case)
FFG = g["to_grid"](ffp.astype(np.float32))
okg = g["to_grid"](ok.astype(np.float32)) == 1
print("\nGAEZ frost-free rule with the GAEZ cycle length instead of the GGCMI season")
for cyc in (90, 105, 120, 135, 150):
    f2 = okg & (FFG < cyc)
    r2 = base & f2 & (ha > 0)
    print(f"  cycle {cyc} d: today's area removed {100 * ha[r2].sum() / ha.sum():.2f} %  ({ha[r2].sum() / 1e6:.2f} Mha)")
