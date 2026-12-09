"""Download of the GGCMI phase 3 crop-model yields under the ISIMIP3b GCMs (Jägermeyr et al. 2021, Nat. Food 2, 873-885;
ISIMIP repository, sector agriculture), to compare the SVM suitability with process-based crop models under the same
bias-adjusted climate (paper 1).

Selection (ISIMIP3b, OutputData, agriculture), found with the API of data.isimip.org:
  variable  yield, rain-fed (noirr), annual per growing season (annual-gs), 0.5 deg, t ha-1 yr-1 (dry matter)
  crops     mai maize, ri1 / ri2 rice (first / second season), soy soybean, swh spring wheat, wwh winter wheat (no potato)
  climate   historical, ssp126, ssp370, ssp585 of GFDL-ESM4, IPSL-CM6A-LR, MPI-ESM1-2-HR, MRI-ESM2-0, UKESM1-0-LL
  CO2       default (rising CO2) and 2015co2 (CO2 fixed at 2015): the SVM has no CO2 effect, so 2015co2 is the
            comparison closest to it; default as in GAEZ v5
  models    all those with the files (ACEA, CROVER, CYGMA1p74, DayCent, DSSAT-Pythia, EPIC-IIASA, ISAM, LDNDC,
            LPJ-GUESS, LPJmL, pDSSAT, PEPIC, PROMET, SIMPLACE-LINTUL5); 2015soc
2,165 files, 31.4 GB (listing of 9 Dec 2026). Files written in <out>/<model>/ with their ISIMIP names; a file
already there with the size of the repository is skipped (the script can be relaunched); the SHA-512 checksum of the
repository is checked on download; the selection is saved as <out>/inventory_ggcmi3.csv.
Usage on JEO-lab: setsid nohup python ggcmi_download.py > ~/ggcmi_download.log 2>&1 &
"""
import argparse
import csv
import hashlib
import json
import os
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

API = "https://data.isimip.org/api/v1/datasets/"
MODELS = ("acea", "crover", "cygma1p74", "daycent", "dssat-pythia", "epic-iiasa", "isam", "ldndc", "lpj-guess",
          "lpjml", "pdssat", "pepic", "promet", "simplace-lintul5")
CROPS = ("mai", "ri1", "ri2", "soy", "swh", "wwh")
SCENARIOS = ("historical", "ssp126", "ssp370", "ssp585")
SENS = ("default", "2015co2")
OUT = "/eos/jeodpp/data/projects/DROUGHTOBS/elisa/Crop_suitability/ggcmi3"


def datasets(model, crop):
    """Datasets of the ISIMIP repository for one model and crop (the API returns at most about 1000 per query)."""
    url = (f"{API}?simulation_round=ISIMIP3b&sector=agriculture&variable=yield&irrigation=noirr"
           f"&model={model}&crop={crop}&page_size=1000")
    out = []
    while url:
        d = json.load(urllib.request.urlopen(url, timeout=120))
        out += d["results"]
        url = d.get("next")
    return out


def fetch(job, retries=4):
    url, size, sha, dst = job
    if dst.exists() and dst.stat().st_size == size:
        return "skip"
    tmp = dst.with_suffix(".part")
    for a in range(retries):
        try:
            h = hashlib.sha512()
            with urllib.request.urlopen(url, timeout=300) as r, open(tmp, "wb") as f:
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    h.update(b)
                    f.write(b)
            if tmp.stat().st_size != size or (sha and h.hexdigest() != sha):
                raise IOError("size or checksum differs from the repository")
            os.replace(tmp, dst)
            return "ok"
        except Exception as e:   # network errors: wait and retry
            err = e
            time.sleep(10 * (a + 1))
    return f"FAILED {url}: {err}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--dry-run", action="store_true", help="list the files and their total size only")
    a = ap.parse_args()
    out = Path(a.out)
    jobs, rows = [], []
    for m in MODELS:
        n0 = len(jobs)
        for c in CROPS:
            for d in datasets(m, c):
                s = d["specifiers"]
                if s.get("climate_scenario") not in SCENARIOS or s.get("sens_scenario") not in SENS or not d.get("public", True):
                    continue
                for f in d["files"]:
                    jobs.append((f["file_url"], f["size"], f.get("checksum") if f.get("checksum_type") == "sha512" else None,
                                 out / m / f["name"]))
                    rows.append([f["name"], m, c, s.get("climate_forcing"), s.get("climate_scenario"),
                                 s.get("sens_scenario"), f["size"], f["file_url"]])
        print(f"{m}: {len(jobs) - n0} files, {sum(j[1] for j in jobs[n0:]) / 1e9:.2f} GB", flush=True)
    print(f"total {len(jobs)} files, {sum(j[1] for j in jobs) / 1e9:.2f} GB -> {out}", flush=True)
    if a.dry_run:
        return
    for m in MODELS:
        (out / m).mkdir(parents=True, exist_ok=True)
    with open(out / "inventory_ggcmi3.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["file", "model", "crop", "gcm", "scenario", "co2", "bytes", "url"])
        w.writerows(rows)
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
    print("GGCMI_DONE" if not failed else "GGCMI_INCOMPLETE: relaunch the script", flush=True)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
