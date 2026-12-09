"""NOAA MRMS Hawaiʻi rain (AWS open data) → hourly and 15-minute GeoTIFFs over Oʻahu.

MultiSensor_QPE_01H_Pass2: gauge-corrected 1-h totals (model forcing).
RadarOnly_QPE_15M: 15-min radar totals (animations, timing within the hour).
File times are the END of each accumulation period (UTC)."""
import gzip, io, urllib.request
from concurrent.futures import ThreadPoolExecutor
import numpy as np, pandas as pd, rasterio
from rasterio.transform import Affine
from rasterio.windows import from_bounds
from common import DATA, EVENTS, OAHU_BBOX

S3 = "https://noaa-mrms-pds.s3.amazonaws.com/HAWAII"
PRODUCTS = {"1h": ("MultiSensor_QPE_01H_Pass2_00.00", "1h"), "15m": ("RadarOnly_QPE_15M_00.00", "15min")}

def grab(product, t, out_dir):
    dst = out_dir / f"rain_{t:%Y%m%d%H%M}.tif"
    if dst.exists():
        return dst
    url = f"{S3}/{product}/{t:%Y%m%d}/MRMS_{product}_{t:%Y%m%d-%H%M%S}.grib2.gz"
    try:
        raw = gzip.decompress(urllib.request.urlopen(url, timeout=120).read())
    except Exception as e:
        print("missing", url, e)
        return None
    with rasterio.MemoryFile(raw) as m, m.open() as r:
        a, tr = r.read(1).astype(np.float32), r.transform
        if tr.c > 180:
            tr = Affine(tr.a, tr.b, tr.c - 360, tr.d, tr.e, tr.f)
        win = from_bounds(*OAHU_BBOX, transform=tr).round_offsets().round_lengths()
        r0, c0 = int(win.row_off), int(win.col_off)
        sub = a[r0:r0 + int(win.height), c0:c0 + int(win.width)]
        sub[sub < 0] = np.nan
        prof = dict(driver="GTiff", height=sub.shape[0], width=sub.shape[1], count=1, dtype="float32",
                    crs="EPSG:4326", transform=rasterio.windows.transform(win, tr), nodata=np.nan, compress="deflate")
    with rasterio.open(dst, "w", **prof) as d:
        d.write(sub, 1)
    return dst

for key, ev in EVENTS.items():
    t0 = pd.Timestamp(ev["start"]) - pd.Timedelta(hours=12)
    t1 = pd.Timestamp(ev["start"]) + pd.Timedelta(hours=ev["hours"])
    for tag, (product, step) in PRODUCTS.items():
        out = DATA / "rain" / key / tag
        out.mkdir(parents=True, exist_ok=True)
        times = pd.date_range(t0 + pd.Timedelta(step), t1, freq=step)
        with ThreadPoolExecutor(16) as ex:
            files = [f for f in ex.map(lambda t: grab(product, t, out), times) if f]
        print(key, tag, len(files), "of", len(times))

# Fill missing hourly MultiSensor maps with the sum of that hour's four 15-min radar maps.
for key, ev in EVENTS.items():
    t0 = pd.Timestamp(ev["start"]) - pd.Timedelta(hours=12)
    t1 = pd.Timestamp(ev["start"]) + pd.Timedelta(hours=ev["hours"])
    hdir, qdir = DATA / "rain" / key / "1h", DATA / "rain" / key / "15m"
    for t in pd.date_range(t0 + pd.Timedelta("1h"), t1, freq="1h"):
        dst = hdir / f"rain_{t:%Y%m%d%H%M}.tif"
        if dst.exists():
            continue
        parts = [qdir / f"rain_{(t - pd.Timedelta(minutes=m)):%Y%m%d%H%M}.tif" for m in (0, 15, 30, 45)]
        if not all(p.exists() for p in parts):
            print("cannot fill", dst.name); continue
        with rasterio.open(parts[0]) as r:
            prof, acc = r.profile, r.read(1)
        for p in parts[1:]:
            with rasterio.open(p) as r:
                acc = acc + r.read(1)
        with rasterio.open(dst, "w", **prof) as d:
            d.write(acc, 1)
        print("filled", key, dst.name, "from 15-min radar")
