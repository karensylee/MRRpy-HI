"""Inputs for the Blender flood renders, at 4 m: terrain, water surface per output time, gauges, clock.

python 10_blender_prep.py 2026-08     → data/blender/2026-08.npz
"""
import json, sys
import numpy as np, pandas as pd, rasterio
from rasterio.windows import from_bounds
from pyproj import Transformer
from common import DATA, RUNS, FLOOD_BOX, CRS, GAUGES, EVENTS

key = sys.argv[1] if len(sys.argv) > 1 else "2026-08"
run = {"2026-08": "ev08_mrms_iii", "2026-03": "ev03_adj_iii"}[key]
B = 2                                   # 2 m → 4 m blocks
w, s, e, n = FLOOD_BOX
tf = Transformer.from_crs("EPSG:4326", CRS, always_xy=True)
x0, y0 = tf.transform(w - 0.012, s - 0.004)
x1, y1 = tf.transform(e + 0.016, n + 0.030)
with rasterio.open(DATA / "dem_2m.tif") as r:
    win = from_bounds(x0, y0, x1, y1, r.transform).round_offsets().round_lengths()
    z = r.read(1, window=win).astype(np.float32)
    tr = r.window_transform(win)
z[(z < -100)] = 0
ny, nx = (z.shape[0] // B) * B, (z.shape[1] // B) * B
z = z[:ny, :nx]

def blocks(a):
    return a.reshape(ny // B, B, nx // B, B)

fm = np.load(RUNS / run / "inundation" / "flood_model.npz")
meta = json.loads(str(fm["meta_json"])); ft = meta["transform"]
fx = ft[2] + (fm["cols"] + 0.5) * ft[0]
fy = ft[5] + (fm["rows"] + 0.5) * ft[4]
ti = np.round((fy - (tr.f + 0.5 * tr.e)) / tr.e).astype(int)
tj = np.round((fx - (tr.c + 0.5 * tr.a)) / tr.a).astype(int)
ok = (ti >= 0) & (ti < ny) & (tj >= 0) & (tj < nx)
ti, tj = ti[ok], tj[ok]
frames = fm["frames"][:, ok].astype(np.float32)
dmax = np.zeros((ny, nx), np.float32); dmax[ti, tj] = fm["depth_max"][ok]

# terrain: block mean, but block minimum where water ever flowed, so channels stay open
ever = blocks(dmax > 0.05).any(axis=(1, 3))
terrain = np.where(ever, blocks(z).min(axis=(1, 3)), blocks(z).mean(axis=(1, 3))).astype(np.float32)

# water depth above the 4 m terrain per output time (highest wet water surface in each block); NaN where dry
wse = np.full((len(frames),) + terrain.shape, np.nan, np.float16)
for k, d in enumerate(frames):
    g = np.full((ny, nx), -np.inf, np.float32)
    wet = d > 0.05
    g[ti[wet], tj[wet]] = z[ti[wet], tj[wet]] + d[wet]
    m = blocks(g).max(axis=(1, 3))
    wse[k] = np.where(np.isfinite(m), np.maximum(m - terrain, 0.05), np.nan)

gauges = {}
for site, (name, la, lo, _) in GAUGES.items():
    gx, gy = tf.transform(lo, la)
    i = int((gy - tr.f) / (tr.e * B)); j = int((gx - tr.c) / (tr.a * B))
    if 0 <= i < terrain.shape[0] and 0 <= j < terrain.shape[1]:
        gauges[{"16242500": "Kānewai", "16244000": "Pūkele"}.get(site, name)] = (gx, gy, float(terrain[i, j]))

hyd = pd.read_csv(RUNS / run / "hydrograph.csv")
out = DATA / "blender"; out.mkdir(parents=True, exist_ok=True)
np.savez_compressed(out / f"{key}.npz", terrain=terrain, depth=wse, times_s=fm["times_s"],
                    origin=np.array([tr.c, tr.f]), cell=np.float32(abs(tr.a) * B),
                    hyd_t=hyd.time_hr.values, hyd_q=hyd.Q_m3s.values,
                    start_utc=np.array(EVENTS[key]["start"]), gauges=np.array(json.dumps(gauges)))
print(key, run, "terrain", terrain.shape, "frames", wse.shape, "gauges", list(gauges))
