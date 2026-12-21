"""
crop_utils.py - helpers shared by all notebooks of the crop-suitability pipeline (1_SVM/...).

Lives at the project root, next to 00_config_and_inventory.ipynb (locally and on BDAP).
No data path is defined here: everything comes from config/config_<profile>.json, written by notebook 00.
Only pathlib / forward-slash paths are used, so the code runs unchanged on Linux (BDAP JupyterLab) and Windows.

Typical use at the top of a notebook (after BASE is found):
    sys.path.insert(0, str(BASE)); import crop_utils as cu
    CFG = cu.load_config()
    ERA5_DIR = cu.data_dir(CFG, "era5")              # folder of a dataset
    HWSD_TIF = cu.data_file(CFG, "hwsd_raster")      # one file
    files    = cu.data_files(CFG, "isimip_mri_ssp585", "pr")   # all files of one variable
"""
import glob
import json
import os
os.environ.setdefault("HDF5_USE_FILE_LOCKING", "FALSE")   # BDAP/EOS refuses HDF5 file locks ("NetCDF: HDF error")
import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
CONFIG_DIR = PROJECT_ROOT / "config"

# --------------------------------------------------------------------------
# 0. Grid of the chain: the EC-Earth3 grid (AMOC runs, default) or the native grid of a CMIP6 model
# --------------------------------------------------------------------------
# Set with the environment variable CROP_GRID before importing crop_utils (e.g. CROP_GRID=mri-esm2-0). Regridding is
# only allowed towards a coarser grid, so each GCM keeps its own grid and the whole chain (masks, ERA5 BIO, SVM, soil)
# runs on it. With another grid than ecearth3:
#   - the outputs go to <out_root>/grid_<grid>/ and the grid files are named ..._<grid>.nc instead of ..._ecearth3.nc;
#   - a dataset '<name>@<grid>' of the configuration, when it exists, replaces '<name>' (era5, gcm_historical, runs);
#   - the scenarios of the delta method are those of SCENARIOS[grid].
# Grids: ecearth3 (AMOC runs, raw EC-Earth3), mri-esm2-0 (CMIP6 raw, WCRP mirror, gaussian ~1.1 deg), isimip3b (0.5 deg,
# ISIMIP3b bias-adjusted MRI-ESM2-0; to run with CROP_REF=w5e5, 'w5e5@isimip3b' being W5E5 v2.0 at 0.5 deg, the
# reference of the ISIMIP3b bias adjustment).
CROP_GRID = os.environ.get("CROP_GRID", "ecearth3")
GRID_TAG = CROP_GRID
GCM_LABEL = {"ecearth3": "EC-Earth3", "mri-esm2-0": "MRI-ESM2-0", "isimip3b": "ISIMIP3b"}.get(CROP_GRID, CROP_GRID)
# Training climate of the SVM (the observed reference, also the level of the delta method), set with CROP_REF:
# "era5" (default) or "w5e5" (W5E5 v2.0: ERA5 with the precipitation adjusted to the GPCC gauges and the temperature to
# CRU; Cucchi et al. 2020). Its dataset in the configuration is named after it (era5, w5e5, '@<grid>' as above); outside
# era5 the outputs go to ref_<ref>/ (masks and soil, which do not depend on the climate, stay shared), and the BIO
# files, models and scenario label carry REF_LABEL instead of ERA5.
CROP_REF = os.environ.get("CROP_REF", "era5")
REF_LABEL = {"era5": "ERA5", "w5e5": "W5E5"}.get(CROP_REF, CROP_REF.upper())
REF_FREE = ("0_masks_", "2_soil_suitability")   # output folders that do not depend on the training climate
# Scenario sets per grid: the historical reference of the GCM (dataset, years) and the runs: label -> (dataset, years
# or None = whole file); pairs (run, reference run) of the AMOC weakening. On the EC-Earth3 grid, CROP_SCEN chooses
# between the AMOC runs ("amoc", default, paper 2), the CMIP6 SSPs of EC-Earth3 r1i1p1f1 ("ssp") and the ISIMIP3b
# ensemble ("isimip", paper 1: the bias-adjusted r1 of 6 GCMs aggregated onto the EC-Earth3 grid, the five of GAEZ v5 and
# EC-Earth3, SSP1-2.6 to 5-8.5 over the four 20-year periods of GAEZ v5, each GCM against its own historical); the same
# SVM models serve all. Outside the default set of the grid, the outputs that depend on the scenarios (delta BIO,
# 4_svm_predict, 6_*) go to scen_<set>/. A set may have one historical per GCM ("references", "run_reference"):
# references() and reference_of(run) give them.
_SSP_WINDOWS = (("2041", "2070"), ("2071", "2100"))
ISIMIP_MODELS = ("GFDL-ESM4", "IPSL-CM6A-LR", "MPI-ESM1-2-HR", "MRI-ESM2-0", "UKESM1-0-LL", "EC-Earth3")
if os.environ.get("ISIMIP_GCMS"):   # a subset (e.g. the GCMs already downloaded): ISIMIP_GCMS=MRI-ESM2-0,GFDL-ESM4
    ISIMIP_MODELS = tuple(m for m in ISIMIP_MODELS if m in os.environ["ISIMIP_GCMS"].split(","))
ISIMIP_SSPS = ("ssp126", "ssp245", "ssp370", "ssp585")
if os.environ.get("ISIMIP_SSPS"):   # a subset of the SSPs, e.g. ISIMIP_SSPS=ssp585 (priority runs before a shutdown)
    ISIMIP_SSPS = tuple(e for e in ISIMIP_SSPS if e in os.environ["ISIMIP_SSPS"].split(","))
_GAEZ5_PERIODS = (("2021", "2040"), ("2041", "2060"), ("2061", "2080"), ("2081", "2100"))   # harvest years (GAEZ v5)
if os.environ.get("ISIMIP_PERIODS"):   # a subset of the periods, e.g. ISIMIP_PERIODS=2081-2100
    _GAEZ5_PERIODS = tuple(p for p in _GAEZ5_PERIODS if f"{p[0]}-{p[1]}" in os.environ["ISIMIP_PERIODS"].split(","))
_ISIMIP_RUNS = [(m, e, a, b) for m in ISIMIP_MODELS for e in ISIMIP_SSPS for a, b in _GAEZ5_PERIODS]
_ISIMIP_SET = {   # run '<GCM>_<ssp>_<first>-<last harvest year>': the daily data are read from the year before the first
                  # harvest year (a season may start in it), so the window has 20 harvest years; one historical per GCM
    "reference": None,
    "references": [(f"isimip_{m}_historical", ("1981", "2014")) for m in ISIMIP_MODELS],
    "runs": {f"{m}_{e}_{a}-{b}": (f"isimip_{m}_{e}", (str(int(a) - 1), b)) for m, e, a, b in _ISIMIP_RUNS},
    "run_reference": {f"{m}_{e}_{a}-{b}": f"isimip_{m}_historical" for m, e, a, b in _ISIMIP_RUNS},
    "pairs": [],
}
SCENARIO_SETS = {
    "ecearth3": {
        "amoc": {
            "reference": ("gcm_historical", ("1981", "2014")),
            "runs": {r: (r, None) for r in ("gcm_2025_nohosing", "gcm_2025_hosing", "gcm_2050_nohosing", "gcm_2050_hosing")},
            "pairs": [("gcm_2025_hosing", "gcm_2025_nohosing"), ("gcm_2050_hosing", "gcm_2050_nohosing")],
        },
        "ssp": {
            "reference": ("gcm_historical", ("1981", "2014")),
            "runs": {f"{e}_{a}-{b}": (f"gcm_{e}", (a, b)) for e in ("ssp126", "ssp245", "ssp370", "ssp585")
                     for a, b in _SSP_WINDOWS},
            "pairs": [],
        },
        "isimip": _ISIMIP_SET,   # the ISIMIP3b ensemble aggregated onto the EC-Earth3 grid (paper 1, delta: main)
    },
    "mri-esm2-0": {
        "ssp": {
            "reference": ("gcm_historical", ("1981", "2014")),   # the years of the ERA5 BIO (level of the delta)
            "runs": {f"{e}_{a}-{b}": (f"gcm_{e}", (a, b)) for e in ("ssp126", "ssp245", "ssp585") for a, b in _SSP_WINDOWS},
            "pairs": [],
        },
    },
    "isimip3b": {
        "ssp": {
            "reference": ("gcm_historical", ("1981", "2014")),
            "runs": {f"{e}_{a}-{b}": (f"gcm_{e}", (a, b)) for e in ("ssp126", "ssp370", "ssp585") for a, b in _SSP_WINDOWS},
            "pairs": [],
        },
        "isimip": _ISIMIP_SET,   # the same ensemble on its native 0.5 deg grid, SVM trained on W5E5 at 0.5 deg (GCM_BIO=raw)
    },
}
DEFAULT_SCEN = {g: next(iter(s)) for g, s in SCENARIO_SETS.items()}
CROP_SCEN = os.environ.get("CROP_SCEN", DEFAULT_SCEN.get(CROP_GRID, "ssp"))
SCENARIOS = {g: s.get(CROP_SCEN if g == CROP_GRID else DEFAULT_SCEN[g]) for g, s in SCENARIO_SETS.items()}   # set in use per grid
assert SCENARIOS.get(CROP_GRID), f"no scenario set {CROP_SCEN!r} on the grid {CROP_GRID!r}: {list(SCENARIO_SETS.get(CROP_GRID, {}))}"


def _scenario_dependent(parts):
    """Output folders that depend on the scenario set: delta BIO of the runs, predictions, climate x soil of the runs."""
    p = [str(x) for x in parts]
    return bool(p) and (p[0].startswith(("4_", "6_")) or (p[0] == "1_biovariables" and len(p) > 1 and p[1].startswith("GCM_delta")))


def runs():
    """Labels of the runs of the delta method on the current grid."""
    return list(SCENARIOS[CROP_GRID]["runs"])


def pairs():
    """(run, reference run) pairs of the AMOC weakening on the current grid ([] for the CMIP6 grids)."""
    return list(SCENARIOS[CROP_GRID]["pairs"])


def run_source(label, period=None):
    """(dataset, years) of a run label of the current grid; any other name (e.g. gcm_historical) is returned as is."""
    return SCENARIOS[CROP_GRID]["runs"].get(label, (label, period))


def references():
    """(dataset, years) of the GCM historical runs of the scenario set: one, or one per GCM (CROP_SCEN=isimip)."""
    s = SCENARIOS[CROP_GRID]
    return list(s.get("references") or [s["reference"]])


def reference_of(run):
    """Label of the GCM historical that is the baseline of the change of `run` (its own GCM with CROP_SCEN=isimip)."""
    s = SCENARIOS[CROP_GRID]
    return s.get("run_reference", {}).get(run) or s["reference"][0]

REQUIRED_PACKAGES = ["numpy", "pandas", "xarray", "netCDF4", "cftime", "scipy", "sklearn", "joblib",
                     "matplotlib", "rasterio", "regionmask", "geopandas", "shapely", "openpyxl"]


# --------------------------------------------------------------------------
# 1. Configuration
# --------------------------------------------------------------------------
def on_bdap():
    return Path("/eos/jeodpp").exists()


def profile():
    return "bdap" if on_bdap() else "local"


def find_config(path=None):
    """Locate config_<profile>.json written by notebook 00 (or the CROP_CONFIG environment variable)."""
    if path:
        return Path(path)
    if os.environ.get("CROP_CONFIG"):
        return Path(os.environ["CROP_CONFIG"])
    p = CONFIG_DIR / f"config_{profile()}.json"
    if p.exists():
        return p
    raise FileNotFoundError(f"{p} not found. Run 00_config_and_inventory.ipynb first (or set CROP_CONFIG).")


def load_config(path=None, verbose=True):
    p = find_config(path)
    cfg = json.loads(p.read_text(encoding="utf-8"))
    cfg["_config_file"] = str(p)
    if verbose:
        print(f"Config: {p}  (profile = {cfg['profile']})")
    return cfg


# --------------------------------------------------------------------------
# 2. Dataset paths
# --------------------------------------------------------------------------
def dataset_name(cfg, name):
    """'<name>@<CROP_GRID>' when the configuration has it (another grid than ecearth3), else `name`."""
    alt = f"{name}@{CROP_GRID}"
    return alt if CROP_GRID != "ecearth3" and alt in cfg["datasets"] else name


def _patterns(cfg, name, var=None):
    """Pattern(s) of one dataset; `var` = one of its variables (None = first one / no variable)."""
    pats = cfg["datasets"][dataset_name(cfg, name)]["patterns"]
    key = var if var is not None else next(iter(pats))
    p = pats[key]
    return p if isinstance(p, list) else [p]


def is_filled(pattern):
    return bool(pattern) and "TO_FILL" not in pattern


def data_files(cfg, name, var=None):
    """All files of a dataset (and variable), sorted; [] while the pattern is still TO_FILL."""
    pats = _patterns(cfg, name, var)
    if not all(is_filled(p) for p in pats):
        return []
    return sorted(f for p in pats for f in glob.glob(p))


def data_file(cfg, name, var=None):
    """The single file of a dataset. While not found, returns the (non-existing) pattern itself, so that
    `.exists()` is False and any read fails with a message that shows the path to fill in."""
    files = data_files(cfg, name, var)
    if len(files) > 1:
        raise ValueError(f"{name}: {len(files)} files match {_patterns(cfg, name, var)} but one is expected:\n  "
                         + "\n  ".join(files[:10]))
    return Path(files[0]) if files else Path(_patterns(cfg, name, var)[0])


def data_dir(cfg, name):
    """Folder of a dataset = the part of its pattern (with {var} still in it) before the first wildcard.
    While the pattern is still TO_FILL, returns it as is, so that any read fails showing what to fill in."""
    p = cfg["datasets"][dataset_name(cfg, name)]["template"]
    p = p[0] if isinstance(p, list) else p
    if not is_filled(p):
        return Path(p)
    m = re.search(r"[*?\[{]", p)
    if not m:
        return Path(p).parent
    head = p[:m.start()]
    return Path(head) if head.endswith("/") else Path(head).parent


def hwsd_connect(path):
    """Connection to the HWSD v2 attribute database, for pandas.read_sql: HWSD2.sqlite (any platform, written from the
    .mdb by hwsd2_mdb_to_sqlite.py) or HWSD2.mdb (Windows only: pyodbc + Microsoft Access driver)."""
    path = Path(path)
    if path.suffix.lower() in (".sqlite", ".db"):
        import sqlite3
        return sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    import pyodbc
    return pyodbc.connect(r"DRIVER={Microsoft Access Driver (*.mdb, *.accdb)};DBQ=" + str(path) + ";")


def out_dir(cfg, *parts, shared=False):
    """Output folder <out_root>/<parts> (created if needed). out_root comes from the config (BDAP:
    .../elisa/Crop_suitability/outputs), one sub-folder per step: 0_masks_ecearth3, 1_biovariables/<variant>, ...
    Outside the default grid under grid_<CROP_GRID>/; shared=True: the folder of the default grid, for the outputs
    that do not depend on the grid (2.c, per HWSD soil unit). Outside the ERA5 reference (CROP_REF) under ref_<ref>/,
    except the folders that do not depend on the climate (REF_FREE: masks, soil). Outside the default scenario set of
    the grid (CROP_SCEN) under scen_<set>/, for the folders that depend on the scenarios (_scenario_dependent)."""
    root = Path(cfg.get("out_root") or PROJECT_ROOT / "outputs")
    if CROP_GRID != "ecearth3" and not shared:
        root = root / f"grid_{CROP_GRID}"
    if CROP_REF != "era5" and not shared and not (parts and str(parts[0]).startswith(REF_FREE)):
        root = root / f"ref_{CROP_REF}"
    if CROP_SCEN != DEFAULT_SCEN.get(CROP_GRID) and not shared and _scenario_dependent(parts):
        root = root / f"scen_{CROP_SCEN}"
    d = root.joinpath(*parts)
    d.mkdir(parents=True, exist_ok=True)
    return d


# --------------------------------------------------------------------------
# 3. SVM grid = EC-Earth3 grid (0.7 deg, global)
# --------------------------------------------------------------------------
MASKS = f"0_masks_{GRID_TAG}"   # out_dir(cfg, MASKS): land mask and MIRCA2000 masks of notebook 0.1

# Final binary suitability: climate suitable (4.g) AND soil suitable (5.h, 6.b), each on its own scale (no product of
# the two, which has no physical meaning: the SVM probability is not a yield fraction like the GAEZ agro-climatic index).
CLIMATE_P = 0.5    # SVM probability at equal class priors (balanced_proba): the decision threshold of the classifier
SOIL_MIN = 10      # soil suitability rating (2.g, % of the attainable yield): GAEZ class "marginal" or better (very
                   # marginal and not suitable left out). 25 ("moderate" or better) until 6 Nov 2026: the crops are
                   # grown on "marginal" soils (most soil misses had a rating of 10-25); 25 kept as the sensitivity
# FAO ECOCROP absolute minimum temperature (degC) of the growing period and the temperature compared (3.h): the
# physiological floor of the climate suitability, in every scenario with its own temperatures
ECOCROP_TMIN = {"Maize_rf": (10, "season"), "Potato_rf": (7, "season"), "Soybean_rf": (10, "season"),
                "Rice_rf": (10, "season"), "Wheat-spring_rf": (5, "season"), "Wheat-winter_rf": (5, "phase2"),
                "Wheat_rf": (5, "phase2")}


LAPSE_RATE = 0.0065   # degC per m, standard atmosphere
TMIN_LAPSE = True     # ECOCROP TMIN tested on the lower part of the cell (tmin_warming); False = on the cell mean (until 6 Nov 2026)


def tmin_warming(cfg):
    """Warming (degC) of the lower part of the cell against its mean, for the ECOCROP TMIN test: LAPSE_RATE x (mean -
    10th percentile of the elevation of the land pixels, notebook 0.5), >= 0, 0 without relief data. A cell passes TMIN
    when at least about 10 % of its land is warm enough: the crops of the cold mountain cells occupy 0.1-0.3 % of the
    cell, in the valleys. 0 everywhere when TMIN_LAPSE is False."""
    import numpy as np
    import xarray as xr
    if not TMIN_LAPSE:
        return np.zeros(land_mask(cfg).shape)
    with xr.open_dataset(out_dir(cfg, MASKS) / f"relief_{GRID_TAG}.nc") as ds:
        dz = ds["elev_mean"].values - ds["elev_p10"].values
    return LAPSE_RATE * np.clip(np.nan_to_num(dz), 0.0, None)


USE_TMIN = os.environ.get("USE_TMIN", "0") == "1"   # ECOCROP TMIN in the climate suitability: dropped on 21 Dec 2026
                                                    # (test 18.d: removing it adds at most 0.7 Mha; the cold limit is the
                                                    # heat floor of 4.f); USE_TMIN=1 = the chain before that date


def climate_suitable(clim_p, t_grow, crop, dt=0.0):
    """Binary climate suitability (4.g): SVM probability at equal priors >= CLIMATE_P (0 where novel) and, when USE_TMIN,
    growing-period temperature (growing_temperature) + dt (tmin_warming, the lower part of the cell) >= the ECOCROP TMIN
    of the crop; NaN -> False."""
    import numpy as np
    ok = np.nan_to_num(clim_p) >= CLIMATE_P
    if not USE_TMIN:
        return ok
    t = np.asarray(t_grow, float) + dt
    return ok & np.isfinite(t) & (np.nan_to_num(t, nan=-99.0) >= ECOCROP_TMIN[crop][0])


def suitable(clim_ok, ssr):
    """Final binary suitability: climate suitable (suit_bin of 4.g, climate_suitable) and soil rating (0-100) >=
    SOIL_MIN; NaN -> False."""
    import numpy as np
    return (np.nan_to_num(clim_ok) == 1) & (np.nan_to_num(ssr) >= SOIL_MIN)


def lon180(lon):
    """Longitudes in [-180, 180)."""
    import numpy as np
    return ((np.asarray(lon, float) + 180.0) % 360.0) - 180.0


def _edges(c, lo=None, hi=None):
    import numpy as np
    c = np.asarray(c, float)
    e = np.concatenate([[c[0] - (c[1] - c[0]) / 2], (c[1:] + c[:-1]) / 2, [c[-1] + (c[-1] - c[-2]) / 2]])
    return e if lo is None else np.clip(e, lo, hi)


def svm_grid(cfg):
    """
    Grid of the SVM: the native grid of the GCM of CROP_GRID (EC-Earth3 0.7 deg by default; MRI-ESM2-0 gaussian 320 x 160),
    the grid of the ERA5 file regridded with CDO, of the historical run and of the future runs. Read from a historical
    file of that GCM (gcm_historical of the grid): cell centres (lat ascending, lon in
    [-180, 180) ascending) and cell edges (lat from lat_bnds, lon halfway between centres).
    """
    import numpy as np
    import xarray as xr
    with xr.open_dataset(data_files(cfg, "gcm_historical", "tasmax")[0]) as ds:
        lat, lon = ds["lat"].values, ds["lon"].values
        lat_b = ds["lat_bnds"].values if "lat_bnds" in ds else None
    ol, lat = np.argsort(lat), np.sort(lat)
    if lat_b is not None:
        b = np.sort(lat_b[ol], axis=1)
        lat_e = np.concatenate([b[:, 0], b[-1:, 1]])
    else:
        lat_e = _edges(lat, -90.0, 90.0)
    lon = np.sort(lon180(lon))
    return {"lat": lat, "lon": lon, "lat_edges": lat_e, "lon_edges": _edges(lon)}


def cell_of(lat, lon, grid):
    """(i, j) of the SVM cell containing the points (lat, lon) (arrays of the same shape); longitude periodic."""
    import numpy as np
    lat = np.asarray(lat, float)
    lon = lon180(lon)
    lon = np.where(lon >= grid["lon_edges"][-1], lon - 360.0, lon)
    i = np.clip(np.searchsorted(grid["lat_edges"], lat, side="right") - 1, 0, grid["lat"].size - 1)
    j = np.clip(np.searchsorted(grid["lon_edges"], lon, side="right") - 1, 0, grid["lon"].size - 1)
    return i, j


def to_svm_grid(da, grid):
    """A climate field (ERA5 regridded, EC-Earth3 historical or a run) with lat ascending and lon in [-180, 180),
    checked to be on the SVM grid."""
    import numpy as np
    ren = {k: v for k, v in (("latitude", "lat"), ("longitude", "lon")) if k in da.dims}
    da = da.rename(ren) if ren else da
    da = da.assign_coords(lon=lon180(da["lon"].values)).sortby("lon").sortby("lat")
    if not (np.allclose(da["lat"].values, grid["lat"], atol=1e-3) and np.allclose(da["lon"].values, grid["lon"], atol=1e-3)):
        raise ValueError("not on the SVM (EC-Earth3) grid")
    return da.assign_coords(lat=grid["lat"], lon=grid["lon"])


def land_mask(cfg):
    """Land mask of the SVM grid (True = land), written by notebook 0.1."""
    import xarray as xr
    with xr.open_dataset(out_dir(cfg, MASKS) / f"land_mask_{GRID_TAG}.nc") as ds:
        return ds["land_mask"].load() == 1


def relief(cfg):
    """RELIEF of notebook 0.5 on the SVM grid (standard deviation of the elevation of the land pixels of the cell, m):
    a static predictor, the same for every scenario and crop (test 6 of 3.g)."""
    import xarray as xr
    with xr.open_dataset(out_dir(cfg, MASKS) / f"relief_{GRID_TAG}.nc") as ds:
        return ds["RELIEF"].load()


def bio_array(ds, cols, cfg):
    """The predictors `cols` of a BIO file (1.1.d / 1.3.a) stacked as (lat, lon, n_cols); RELIEF, static, is read from
    the relief layer of 0.5 (it is not in the BIO files)."""
    import numpy as np
    rel = relief(cfg).values if "RELIEF" in cols else None
    return np.stack([rel if c == "RELIEF" else ds[c].values for c in cols], axis=-1)


def crop_mask(cfg, crop):
    """MIRCA2000 no-threshold presence, harvested area and calendar of `crop` (e.g. 'Maize_rf'), notebook 0.1."""
    import xarray as xr
    with xr.open_dataset(out_dir(cfg, MASKS) / f"mirca2000_no_threshold_{GRID_TAG}_{crop}.nc") as ds:
        return ds.load()


def mirca_cropland(cfg, cell_area_thr=None):
    """MIRCA2000 cropland of the SVM grid (True = harvested area > 0 of any of the 26 classes), notebook 0.1: the
    background of the SVM training (absences only where other crops are grown). With `cell_area_thr`, only the cells
    where the cropland is more than that fraction of the land area of the cell (route cellareafrac)."""
    import xarray as xr
    with xr.open_dataset(out_dir(cfg, MASKS) / f"mirca2000_any_crop_{GRID_TAG}.nc") as ds:
        ds = ds.load()
    c = ds["cropland"] == 1
    return c & (cell_area_frac(cfg, ds["area_ha"].values) > cell_area_thr) if cell_area_thr else c


def land_area_ha(cfg):
    """Land area (ha) of the cells of the SVM grid: cell area x land fraction of notebook 0.1 (Natural Earth)."""
    import numpy as np
    import xarray as xr
    g = svm_grid(cfg)
    r = 6371.0e3                                             # m
    area = (r ** 2 * np.diff(np.sin(np.radians(g["lat_edges"])))[:, None]
            * np.radians(np.diff(g["lon_edges"]))[None, :]) / 1e4
    with xr.open_dataset(out_dir(cfg, MASKS) / f"land_mask_{GRID_TAG}.nc") as ds:
        return area * ds["land_frac"].values


def cell_area_frac(cfg, area_ha):
    """Fraction of the land area of each cell covered by `area_ha` (2-D, NaN = 0): the cell rule of the route
    cellareafrac (pixel 5' no threshold, cell threshold on the true area fraction, as notebook 0.3 in Europe)."""
    import numpy as np
    la = land_area_ha(cfg)
    return np.where(la > 0, np.nan_to_num(area_ha) / np.maximum(la, 1e-9), 0.0)


def route(cell_area_thr=None):
    """Name of the MIRCA2000 presence route in the output folders: mirca2000_no_threshold or
    mirca2000_cellareafrac<thr>pct."""
    return f"mirca2000_cellareafrac{100 * cell_area_thr:g}pct" if cell_area_thr else "mirca2000_no_threshold"


def mess(X, ref):
    """MESS (Elith et al. 2010, Methods Ecol. Evol. 1, 330-342) of the rows of X against the reference rows `ref`
    (variables in columns): per variable, f = % of the reference below the value, similarity 2f (f <= 50),
    2(100 - f) (50 < f < 100), and below the minimum / above the maximum the distance to it in % of the range
    (negative); MESS = the smallest similarity over the variables. Returns (MESS, index of that variable)."""
    import numpy as np
    lo, hi = ref.min(axis=0), ref.max(axis=0)
    rng = np.where(hi > lo, hi - lo, 1.0)
    S = np.empty_like(X)
    for k in range(X.shape[1]):
        f = 100 * np.searchsorted(np.sort(ref[:, k]), X[:, k], side="left") / len(ref)
        S[:, k] = np.where(f == 0, 100 * (X[:, k] - lo[k]) / rng[k],
                  np.where(f <= 50, 2 * f,
                  np.where(f < 100, 2 * (100 - f), 100 * (hi[k] - X[:, k]) / rng[k])))
    return S.min(axis=1), S.argmin(axis=1)


def nt2(X, ref):
    """NT2 of ExDet (Mesgaran et al. 2014, Divers. Distrib. 20, 1147-1159): Mahalanobis distance of the rows of X to the
    mean of the reference rows (covariance of the reference), divided by the largest distance among the reference
    rows. NT2 > 1 = a combination of values outside the reference cloud, novel even when every variable is within its
    range (which the MESS does not see)."""
    import numpy as np
    mu = ref.mean(axis=0)
    icov = np.linalg.pinv(np.cov(ref, rowvar=False))
    dist = lambda A: np.sqrt(np.maximum(np.einsum("ij,jk,ik->i", A - mu, icov, A - mu), 0.0))
    return dist(X) / dist(ref).max()


def aoa(ref, label, n_folds=5, seed=42, n_sample=5000):
    """Area of applicability (Meyer & Pebesma 2021, Methods Ecol. Evol. 12, 1620-1633; trainDI / aoa of R CAST),
    unweighted. `ref`: the training rows in the space of the model (standardised by its scaler), `label`: their classes.
    Dissimilarity index DI = distance to the nearest training row / mean distance between training rows (from
    `n_sample` rows). Threshold from the cross-validation: DI of each training row to the rows of the other folds
    (the StratifiedKFold of 3.g), upper whisker of their boxplot (largest DI <= Q3 + 1.5 IQR). Returns a function
    X -> DI and the threshold; DI > threshold = outside the area of applicability, the model has seen no climate
    near it. Kept as information in 4.g: in the 2050 runs it flags 16-63 % of today's cropland of maize, soybean and
    rice where the SVM still predicts (kernel support, `kernel_support`), and it does not separate them from the far
    field of the Arctic potato cells."""
    import numpy as np
    from scipy.spatial import cKDTree
    from scipy.spatial.distance import pdist
    from sklearn.model_selection import StratifiedKFold
    s = np.random.default_rng(seed).choice(len(ref), min(n_sample, len(ref)), replace=False)
    dbar = pdist(ref[s]).mean()
    di = np.empty(len(ref))
    for tr, te in StratifiedKFold(n_folds, shuffle=True, random_state=seed).split(np.zeros(len(label)), label):
        di[te] = cKDTree(ref[tr]).query(ref[te])[0] / dbar
    q1, q3 = np.percentile(di, [25, 75])
    thr = float(di[di <= q3 + 1.5 * (q3 - q1)].max())
    tree = cKDTree(ref)
    return (lambda X: tree.query(X)[0] / dbar), thr


def crossfit_models(path, X, y, bundle, n_folds=5, seed=42, n_jobs=1):
    """Cross-fitting (4.g): the n_folds models of the stratified folds of 3.g (seed 42), with the cost and gamma of the
    final model `bundle`, so that every training cell is predicted by a model that did not see it (no memorisation of
    its label). Saved in `path` and read back when the training table, cost and gamma are the same (the fold models
    of test 8.a can be copied there). Returns {"fits": [(scaler, model)], "test_idx", "hash", "cost", "gamma"}."""
    import hashlib
    import joblib
    import numpy as np
    from joblib import Parallel, delayed
    from sklearn.model_selection import StratifiedKFold
    from sklearn.preprocessing import StandardScaler
    from sklearn.svm import SVC
    h = hashlib.md5(np.ascontiguousarray(X, dtype=np.float64).tobytes() + np.asarray(y, np.int8).tobytes()).hexdigest()
    cost, gamma = bundle["best_cost"], bundle["best_gamma"]
    if path.exists():
        F = joblib.load(path)
        if F.get("hash") == h and F.get("cost") == cost and F.get("gamma") == gamma:
            return F

    def fit(tr):
        s = StandardScaler().fit(X[tr])
        cw = {1: 1.0, 0: (y[tr] == 1).sum() / (y[tr] == 0).sum()}          # class weights of 3.g
        return s, SVC(kernel="rbf", C=cost, gamma=gamma, class_weight=cw, probability=True,
                      random_state=seed).fit(s.transform(X[tr]), y[tr])

    folds = list(StratifiedKFold(n_folds, shuffle=True, random_state=seed).split(np.zeros(len(y)), y))
    F = {"fits": Parallel(n_jobs=n_jobs)(delayed(fit)(tr) for tr, _ in folds), "test_idx": [te for _, te in folds],
         "hash": h, "cost": cost, "gamma": gamma}
    joblib.dump(F, path)
    return F


def crossfit_proba(F, X_cells):
    """Platt probability of each training cell (rows in the order of the training table, predictors of any climate)
    by the fold model that did not see it; NaN where a predictor is missing."""
    import numpy as np
    g = np.full(len(X_cells), np.nan)
    ok = np.isfinite(X_cells).all(axis=1)
    for (s, m), te in zip(F["fits"], F["test_idx"]):
        sel = np.zeros(len(X_cells), bool)
        sel[te] = True
        sel &= ok
        if sel.any():
            g[sel] = m.predict_proba(s.transform(X_cells[sel]))[:, 1]
    return g


def kernel_support(model):
    """Largest RBF kernel value between a row and the support vectors of a fitted sklearn SVC, Kmax = exp(-gamma d^2),
    d = distance to the nearest support vector in the space of the model (standardised by its scaler). The decision
    function is b + sum_i a_i y_i K(x, sv_i): when Kmax is near 0 no support vector is within the reach of the kernel,
    the decision falls back to the intercept b and the probability to its value far from all data (0.507 for potato,
    gamma 4). The threshold therefore comes from the kernel width of the model itself, not from the spread of the
    training rows (the DI of `aoa`). Returns a function X -> Kmax."""
    import numpy as np
    from scipy.spatial import cKDTree
    tree, g = cKDTree(model.support_vectors_), float(model._gamma)
    return lambda X: np.exp(-g * tree.query(X)[0] ** 2)


def balanced_proba(p, n1, n0, eps=1e-9):
    """Platt probability of the SVM brought to equal class priors. The SVM of 3.g is trained with balanced class
    weights, but libsvm fits its Platt sigmoid on the unweighted training cells, so `predict_proba` carries the prior
    of the training table (n1 presences, n0 absences). Prior correction of the odds (Saerens et al. 2002, Neural
    Comput. 14, 21-41; Elkan 2001, IJCAI): logit p' = logit p - log(n1 / n0). Monotonic (same ranking and AUC);
    numpy arrays or xarray DataArrays, NaN kept."""
    import numpy as np
    p = p.clip(eps, 1 - eps)
    z = np.log(p / (1 - p)) - np.log(n1 / n0)
    return 1 / (1 + np.exp(-z))


# Flowering (anthesis) of each crop, for the windows of the risks at flowering and grain filling (10.b, 22.a-22.c).
# The values of the variant C_crop of 1.1.d (literature). The BIO variables keep their own split (A_60d: phase 2 = the
# last 60 days for every crop), which is not the flowering of wheat, rice or soybean (decided 15 December 2026).
ANTHESIS_RULE = {
    "Wheat": ("before_maturity", 40),     # anthesis -> maturity: grain filling ~39 days (Embrapa)
    "Maize": ("before_maturity", 60),     # silking R1 -> maturity R6: 55-65 days (Abendroth et al. 2011)
    "Soybean": ("before_maturity", 70),   # beginning bloom R1 -> maturity R7: ~64 (Clemson) to ~80 days (Purdue)
    "Rice": ("before_maturity", 30),      # flowering -> maturity: ~30 days (tropics)
    "Potato": ("after_sowing", 50),       # tuber initiation (CIP, UF/IFAS): the sensitive stage of potato
}


def anthesis_doy(crop, sowing_doy, maturity_doy):
    """Flowering day of a crop (ANTHESIS_RULE) on the day axis of the calendar (maturity > 365 when the season crosses
    the year), kept within the season (sowing + 1 to maturity - 1, as the split of 1.1.d); NaN where the calendar is
    unknown. crop: e.g. 'Wheat-winter_rf', 'Rice_rf'."""
    import numpy as np
    base = str(crop).split("_")[0].split("-")[0]
    kind, d = ANTHESIS_RULE[base]
    sow, mat = np.asarray(sowing_doy, float), np.asarray(maturity_doy, float)
    a = mat - d if kind == "before_maturity" else sow + d
    return np.clip(a, sow + 1, mat - 1)


def growing_temperature(ds, which="season", calendar=None):
    """Mean temperature (degC) of the growing period from a BIO file of 1.1.d / 1.3.a: of the whole season (the two
    phases weighted by their lengths in days) or of phase 2 only (`which="phase2"`, winter wheat: the spring and
    summer after the winter rest). Phase means = (Tmax + Tmin) / 2, from BIO01/BIO02 (phase 1) and BIO06/BIO07
    (phase 2). Compared with the FAO ECOCROP absolute minimum temperature in 3.h and 5.h. `calendar`: the dataset
    holding the calendar when `ds` has none (raw GCM BIO files of 1.3.a: the reference BIO file, whose calendar they
    were computed with)."""
    import numpy as np
    t1 = (ds["BIO01"].values + ds["BIO02"].values) / 2
    t2 = (ds["BIO06"].values + ds["BIO07"].values) / 2
    if which == "phase2":
        return t2
    sow, ph2, mat = ((ds if calendar is None else calendar)[v].values for v in ("sowing_doy", "phase2_start_doy", "maturity_doy"))
    l1 = np.mod(ph2 - sow, 365)
    l2 = np.mod(mat - ph2, 365) + 1
    return np.where(l1 > 0, (l1 * t1 + l2 * t2) / (l1 + l2), t2)


def tss_threshold(score, label, step=0.01):
    """Threshold of a suitability score that maximises the true skill statistic TSS = sensitivity + specificity - 1
    on cells of known presence (label 1) and absence (label 0) (Allouche et al. 2006, J. Appl. Ecol. 43, 1223-1232;
    the "max SSS" criterion of Liu et al. 2005, Ecography 28, 385-393, and 2013, J. Biogeogr. 40, 778-789).
    Cell suitable = score >= threshold. Returns (threshold, TSS, sensitivity, specificity); NaN scores left out."""
    import numpy as np
    ok = np.isfinite(score)
    s, y = np.asarray(score)[ok], np.asarray(label)[ok].astype(bool)
    t = np.arange(0.0, 1.0 + step / 2, step)
    sens = np.array([(s[y] >= x).mean() for x in t])
    spec = np.array([(s[~y] < x).mean() for x in t])
    k = int(np.argmax(sens + spec - 1))
    return float(t[k]), float(sens[k] + spec[k] - 1), float(sens[k]), float(spec[k])


def area_threshold(score, area_ha, keep=0.95):
    """Presence-only threshold: the highest score such that the cells with score >= it hold `keep` of the harvested
    area `area_ha` (fixed sensitivity on the MIRCA2000 area; Liu et al. 2005, Ecography 28, 385-393; Pearson et al.
    2007, J. Biogeogr. 34, 102-117). Uses no absences: a cell where the crop is grown is suitable, a cell where it is
    not grown says nothing (land use). NaN scores left out."""
    import numpy as np
    s, a = np.asarray(score).ravel(), np.nan_to_num(np.asarray(area_ha, float)).ravel()
    ok = np.isfinite(s) & (a > 0)
    o = np.argsort(-s[ok])
    share = np.cumsum(a[ok][o]) / a[ok].sum()
    return float(s[ok][o][np.searchsorted(share, keep)])


def _to_std_units(da, var):
    """degC for tasmax / tasmin, mm/day for pr, W m-2 for the radiation; error on unknown units."""
    u = str(da.attrs.get("units", "")).strip().lower().replace(" ", "").replace("**", "").replace("^", "")
    if var in ("tasmax", "tasmin"):
        if u in ("k", "kelvin"):
            return da - 273.15
        if u in ("degc", "c", "celsius", "degreec", "degrees_c", "°c"):
            return da
    elif var == "pr":
        if u in ("kgm-2s-1", "kg/m2/s", "mm/s"):
            return da * 86400.0
        if u in ("mm/day", "mm/d", "mmday-1", "mmd-1", "mm"):
            return da
        if u in ("m", "m/day"):
            return da * 1000.0
    else:   # radiation
        if u in ("wm-2", "w/m2"):
            return da
        if u in ("jm-2", "j/m2"):
            return da / 86400.0
    raise ValueError(f"{var}: unknown units '{da.attrs.get('units')}'")


def read_climate(cfg, name, var, grid, period=None):
    """
    Daily climate field of a dataset of the configuration (era5, gcm_historical, gcm_<period>_<run>) on the SVM grid:
    variable found through the aliases, units converted (degC, mm/day, W m-2), lat ascending, lon in [-180, 180),
    grid checked; files combined by coordinates (yearly files, and the northern / southern hemisphere files of the
    runs' pr). var = 'tasmax', 'tasmin', 'pr' or 'rad' (the dataset's radiation key, dswrf or ssrd). Lazy (dask).
    """
    import xarray as xr
    if var == "rad":
        var_key = next(v for v in cfg["datasets"][dataset_name(cfg, name)]["vars"] if v in ("dswrf", "ssrd"))
    else:
        var_key = var
    files = data_files(cfg, name, var_key)
    if not files:
        raise FileNotFoundError(f"{name} / {var_key}: no file ({_patterns(cfg, name, var_key)})")
    ds = xr.open_mfdataset(files, combine="by_coords", chunks={"time": 366}, data_vars="minimal", coords="minimal",
                           compat="override")
    vname = next((a for a in cfg["aliases"].get(var_key, [var_key]) if a in ds.data_vars), None)
    if vname is None:
        raise KeyError(f"{name} / {var_key}: none of {cfg['aliases'].get(var_key)} in {list(ds.data_vars)}")
    std = {"tasmax": "degC", "tasmin": "degC", "pr": "mm/day", "rad": "W m-2"}[var]
    da = to_svm_grid(_to_std_units(ds[vname], var).rename(var).assign_attrs(units=std, source=name), grid)
    if period is not None:
        da = da.sel(time=slice(str(period[0]), str(period[1])))
    return da


def land_series(da, cells, years_per_block=1):
    """Values of a daily (time, lat, lon) field at the land cells (i, j) = cells, as a numpy array (time, n_cells),
    float32, read block of years by block of years (bounded memory)."""
    import numpy as np
    i, j = cells
    years = np.unique(da["time"].dt.year.values)
    out = []
    for k in range(0, years.size, years_per_block):
        sub = da.sel(time=slice(str(years[k]), str(years[min(k + years_per_block, years.size) - 1])))
        out.append(np.asarray(sub.values, dtype=np.float32)[:, i, j])
    return np.concatenate(out, axis=0)


# "all" | "none" | "no_isimip" (every dataset but ISIMIP3b). Default: "all" on BDAP / JEO-lab (Linux, cache in
# .../elisa/Crop_suitability/daily_cache, ~2 GB per variable and scenario at 0.7 deg), "no_isimip" on Windows (OneDrive)
DAILY_CACHE = os.environ.get("DAILY_CACHE", "no_isimip" if os.name == "nt" else "all")


def cell_series(cfg, name, var, grid, period, cells):
    """Daily series (time, n_cells) of a dataset at the cells (i, j) = cells and its dates (DatetimeIndex): the same
    values as land_series(read_climate(...)), through a cache of all the land cells of the grid
    (<out_root>/../daily_cache/<grid tag>/<name>_<var>_<period>.npy, written at the first read), so that the NetCDF
    files are read once. DAILY_CACHE (environment): 'all' (default on Linux / BDAP), 'no_isimip' (default on Windows: not the
    ISIMIP3b datasets, whose many runs would fill the local disk) or 'none'. Cells off the land mask: read directly."""
    import numpy as np
    import pandas as pd
    i, j = cells
    use = DAILY_CACHE == "all" or (DAILY_CACHE == "no_isimip" and not str(name).startswith("isimip"))
    land = np.asarray(land_mask(cfg).values, bool)
    pos = -np.ones(land.shape, int)
    pos[land] = np.arange(land.sum())
    k = pos[i, j]
    if not use or (k < 0).any():
        da = read_climate(cfg, name, var, grid, period)
        return land_series(da, cells), pd.DatetimeIndex(da["time"].values).normalize()
    tag = "all" if period is None else f"{period[0]}_{period[1]}"
    d = Path(cfg.get("out_root") or PROJECT_ROOT / "outputs").parent / "daily_cache" / GRID_TAG
    d.mkdir(parents=True, exist_ok=True)
    f, fd, fl = (d / f"{name}_{var}_{tag}{s}.npy" for s in ("", "_dates", "_land"))
    if f.exists() and fd.exists() and fl.exists() and np.array_equal(np.load(fl), np.flatnonzero(land)):
        x = np.load(f, mmap_mode="r")
        return np.ascontiguousarray(x[:, k]), pd.DatetimeIndex(np.load(fd)).normalize()
    da = read_climate(cfg, name, var, grid, period)
    x = land_series(da, np.nonzero(land))
    dates = pd.DatetimeIndex(da["time"].values).normalize()
    for path, val in ((fd, dates.values.astype("datetime64[D]")), (fl, np.flatnonzero(land)), (f, x)):   # values last
        tmp = path.with_name(f"{path.stem}.{os.getpid()}.tmp.npy")   # one per process: notebooks may write the same file
        np.save(tmp, val)
        os.replace(tmp, path)
    return x[:, k], dates


# --------------------------------------------------------------------------
# 4. Environment
# --------------------------------------------------------------------------
def check_environment():
    """Print which required Python packages are available (call at the top of a notebook)."""
    import importlib
    missing = []
    for mod in REQUIRED_PACKAGES:
        try:
            m = importlib.import_module(mod)
            print(f"  ok       {mod:11s} {getattr(m, '__version__', '')}")
        except Exception:
            print(f"  MISSING  {mod}")
            missing.append(mod)
    if missing:
        names = {"sklearn": "scikit-learn"}
        print("\nInstall in your conda environment (or create it from environment.yml), e.g.:")
        print("  conda install -c conda-forge " + " ".join(names.get(m, m) for m in missing))
    return missing
