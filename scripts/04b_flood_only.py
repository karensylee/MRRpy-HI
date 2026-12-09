"""Redraw the flood maps of a routed run with another method or DEM, without routing again.

python 04b_flood_only.py SRC DST METHOD DEM [SFINCS_CELL_M]
e.g. python 04b_flood_only.py ev08_adj_iii ev08_adj_iii_sfincs sfincs dem_2m.tif 8
"""
import json, shutil, sys, time
from MRRpy import Config, run_pipeline
from common import DATA, RUNS
import importlib
runs = importlib.import_module("04_run_models")

src, dst, method, dem = sys.argv[1:5]
cell = float(sys.argv[5]) if len(sys.argv) > 5 else None
out = RUNS / dst
if dst != src:
    shutil.rmtree(out, ignore_errors=True)
    shutil.copytree(RUNS / src, out, ignore=shutil.ignore_patterns("DONE", "fields"))
[f.unlink() for f in (out / "inundation").glob("*") if f.is_file() and f.name != "network.npz"]
cfg = dict(runs.SCENARIOS[src](), INUNDATION_MAP=True, INUNDATION_METHOD=method, INUNDATION_DEM="file",
           INUNDATION_DEM_PATH=str(DATA / dem))
if cell:
    cfg["SFINCS_CELL_SIZE_M"] = cell
t = time.time()
run_pipeline(Config(**cfg, OUTPUT_DIR=str(out) + "/"), stages=("inundation",))
(out / "DONE").write_text(json.dumps({"seconds": round(time.time() - t, 1), "flood_seconds": round(time.time() - t, 1), "source": src, "method": method, "dem": dem, "cell": cell}))
print(f"== {dst} flood maps in {time.time() - t:.0f} s")
