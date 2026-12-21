"""Runs the code cells of a notebook in order, in one Python process, without Jupyter (for machines without
jupyter / nbconvert, e.g. JEO-desk). Usage, from inside the repository: python run_nb_plain.py <notebook.ipynb>.
display() prints the object; figures are written by the notebook itself (matplotlib backend Agg)."""
import json
import os
import sys
import time

os.environ.setdefault("MPLBACKEND", "Agg")
path = sys.argv[1]
nb = json.load(open(path, encoding="utf-8"))
ns = {"__name__": "__main__",
      "display": lambda *a, **k: [print(x.to_string() if hasattr(x, "to_string") else x) for x in a]}
t0 = time.time()
for k, c in enumerate(nb["cells"]):
    if c["cell_type"] != "code":
        continue
    src = "".join(c["source"])
    if src.lstrip().startswith(("%", "!")):
        print(f"--- cell {k}: magic skipped")
        continue
    print(f"--- cell {k} ({(time.time() - t0) / 60:.1f} min)", flush=True)
    exec(compile(src, f"{os.path.basename(path)}:cell{k}", "exec"), ns)
print(f"NOTEBOOK DONE in {(time.time() - t0) / 60:.1f} min", flush=True)
