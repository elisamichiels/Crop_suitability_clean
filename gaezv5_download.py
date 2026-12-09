"""Download of the GAEZ v5 (FAO 2025) crop suitability and attainable yield of Theme 4 (RES05) for the crops of the
SVM, from the public bucket of the GAEZ v5 platform (https://storage.googleapis.com/fao-gismgr-gaez-v5-data), to compare
the SVM with GAEZ v5 under the same ISIMIP3b GCMs (paper 1).

Layers (Module V of GAEZ v5, wiki github.com/un-fao/gaezv5, page 07), 5 arc-minutes, GeoTIFF:
  SXX  average suitability index of the total grid cell (0-10000)
  SX1  share of the grid cell very suitable or suitable (VS, S)
  SX2  share of the grid cell VS, S or moderately suitable (MS)
  SX3  share of the grid cell VS, S, MS or marginally suitable (mS)
  YXX  maximum attainable class yield in the grid cell (kg/ha)
Crops: MZE maize, WHE wheat, SOY soybean, RCD dryland rice, RCW wetland rice, RCG rice (GAEZ v5 code, kept to check
which rice matches the MIRCA2000 rainfed rice), WPO white potato. Water supply and input: HRLM rain-fed high input,
LRLM rain-fed low input (historical periods only in GAEZ v5).
Periods: HP8100 1981-2000 (the baseline of the GAEZ v5 delta), HP0120 2001-2020 (AgERA5); FP2140, FP4160, FP6180,
FP8100 (2021-2100) for GFDL-ESM4, IPSL-CM6A-LR, MPI-ESM1-2-HR, MRI-ESM2-0, UKESM1-0-LL and their ENSEMBLE, SSP1-2.6,
SSP3-7.0, SSP5-8.5 (no SSP2-4.5 and no EC-Earth3 in GAEZ v5). 2,660 files, 7.3 GB (listing of 9 Dec 2026).

Files written in <out>/<mapset>/ with their GAEZ v5 names; a file already there with the size of the bucket is skipped
(the script can be relaunched); the listing of the bucket is saved as <out>/inventory_gaezv5.csv.
Usage on JEO-lab: setsid nohup python gaezv5_download.py > ~/gaezv5_download.log 2>&1 &
"""
import argparse
import csv
import os
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BUCKET = "https://storage.googleapis.com/fao-gismgr-gaez-v5-data/"
MAPSETS = ("SXX", "SX1", "SX2", "SX3", "YXX")
CROPS = ("MZE", "WHE", "SOY", "RCD", "RCW", "RCG", "WPO")
MANAGEMENT = ("HRLM", "LRLM")
OUT = "/eos/jeodpp/data/projects/DROUGHTOBS/elisa/Crop_suitability/gaezv5"


def listing(prefix):
    """(key, size) of every object of the bucket under `prefix` (pages of 1000)."""
    out, marker = [], ""
    while True:
        u = f"{BUCKET}?prefix={prefix}&max-keys=1000" + (f"&marker={marker}" if marker else "")
        t = urllib.request.urlopen(u, timeout=120).read().decode()
        page = re.findall(r"<Key>([^<]*)</Key>.*?<Size>(\d+)</Size>", t)
        out += [(k, int(s)) for k, s in page]
        if "<IsTruncated>true" not in t or not page:
            return out
        marker = page[-1][0]


def wanted(name):
    # GAEZ-V5.RES05-<mapset>.<period>.<climate>.<ssp>.<crop>.<management>.tif
    p = name[:-4].split(".")
    return name.endswith(".tif") and len(p) == 7 and p[5] in CROPS and p[6] in MANAGEMENT


def fetch(job, retries=4):
    key, size, dst = job
    if dst.exists() and dst.stat().st_size == size:
        return "skip"
    tmp = dst.with_suffix(".part")
    for a in range(retries):
        try:
            with urllib.request.urlopen(BUCKET + key, timeout=300) as r, open(tmp, "wb") as f:
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    f.write(b)
            if tmp.stat().st_size != size:
                raise IOError(f"size {tmp.stat().st_size} != {size}")
            os.replace(tmp, dst)
            return "ok"
        except Exception as e:   # network errors: wait and retry
            err = e
            time.sleep(10 * (a + 1))
    return f"FAILED {key}: {err}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--dry-run", action="store_true", help="list the files and their total size only")
    a = ap.parse_args()
    out = Path(a.out)
    jobs = []
    for m in MAPSETS:
        objs = [(k, s) for k, s in listing(f"DATA/GAEZ-V5/MAPSET/RES05-{m}/") if wanted(os.path.basename(k))]
        print(f"RES05-{m}: {len(objs)} files, {sum(s for _, s in objs) / 1e9:.2f} GB", flush=True)
        jobs += [(k, s, out / m / os.path.basename(k)) for k, s in objs]
    print(f"total {len(jobs)} files, {sum(j[1] for j in jobs) / 1e9:.2f} GB -> {out}", flush=True)
    if a.dry_run:
        return
    for m in MAPSETS:
        (out / m).mkdir(parents=True, exist_ok=True)
    with open(out / "inventory_gaezv5.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["file", "mapset", "period", "climate", "ssp", "crop", "management", "bytes"])
        for k, s, _ in jobs:
            n = os.path.basename(k)
            p = n[:-4].split(".")
            w.writerow([n, p[1].replace("RES05-", ""), p[2], p[3], p[4], p[5], p[6], s])
    n_ok = n_skip = 0
    failed = []
    with ThreadPoolExecutor(a.workers) as ex:
        for i, r in enumerate(ex.map(fetch, jobs), start=1):
            n_ok += r == "ok"
            n_skip += r == "skip"
            if r.startswith("FAILED"):
                failed.append(r)
                print(r, flush=True)
            if i % 100 == 0:
                print(f"{time.strftime('%F %T')} {i}/{len(jobs)} (downloaded {n_ok}, already there {n_skip}, failed {len(failed)})", flush=True)
    print(f"downloaded {n_ok}, already there {n_skip}, failed {len(failed)}")
    print("GAEZV5_DONE" if not failed else "GAEZV5_INCOMPLETE: relaunch the script", flush=True)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
