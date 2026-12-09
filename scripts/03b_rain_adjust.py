"""Gauge-adjusted 15-minute radar rain.

1. Disaggregate each MultiSensor hourly map to 15 min with the RadarOnly 15-min pattern of that hour
   (pixel by pixel; an hour the 15-min radar saw no rain is split evenly).
2. Multiply by one storm factor: in-valley gauge total ÷ MRMS total at the gauge pixel, over the hours
   the gauge reported (Lyon Arboretum MNLH1 in August, Pālolo Fire Station PFSH1 in March).
Writes data/rain/<event>/adj15/rain_YYYYmmddHHMM.tif and data/rain/<event>/adjust.json."""
import glob, json
import numpy as np, pandas as pd, rasterio
from common import DATA, EVENTS

GAUGE = {"2026-08": ("MNLH1", 21.3283, -157.8000), "2026-03": ("PFSH1", 21.2996, -157.7945)}
hourly_gauge = pd.read_csv(DATA / "obs" / "rain_hourly_mm.csv", index_col=0, parse_dates=True)

for key, ev in EVENTS.items():
    t0 = pd.Timestamp(ev["start"]); t1 = t0 + pd.Timedelta(hours=ev["hours"])
    hdir, qdir, out = (DATA / "rain" / key / d for d in ("1h", "15m", "adj15"))
    out.mkdir(exist_ok=True)
    gid, la, lo = GAUGE[key]
    g_sum = m_sum = 0.0
    for f in sorted(glob.glob(str(hdir / "*.tif"))):
        t = pd.Timestamp(f[-16:-4])
        if not (t0 < t <= t1):
            continue
        gv = hourly_gauge[gid].get(t, np.nan)
        if np.isnan(gv):
            continue
        with rasterio.open(f) as r:
            rr, cc = r.index(lo, la)
            m_sum += float(np.nan_to_num(r.read(1)[rr, cc])); g_sum += float(gv)
    factor = g_sum / m_sum if m_sum > 0 else 1.0
    for f in sorted(glob.glob(str(hdir / "*.tif"))):
        t = pd.Timestamp(f[-16:-4])
        if not (t0 - pd.Timedelta(hours=1) < t <= t1):
            continue
        with rasterio.open(f) as r:
            H, prof = np.nan_to_num(r.read(1)), r.profile
        parts = []
        for m in (45, 30, 15, 0):
            p = qdir / f"rain_{(t - pd.Timedelta(minutes=m)):%Y%m%d%H%M}.tif"
            with rasterio.open(p) as r:
                parts.append(np.nan_to_num(r.read(1)))
        Q = np.stack(parts); s = Q.sum(0)
        w = np.where(s > 0.1, Q / np.where(s > 0.1, s, 1), 0.25)
        for i, m in enumerate((45, 30, 15, 0)):
            with rasterio.open(out / f"rain_{(t - pd.Timedelta(minutes=m)):%Y%m%d%H%M}.tif", "w", **prof) as d:
                d.write((H * w[i] * factor).astype("float32"), 1)
    info = dict(gauge=gid, gauge_mm=round(g_sum, 1), mrms_mm=round(m_sum, 1), factor=round(factor, 3))
    (DATA / "rain" / key / "adjust.json").write_text(json.dumps(info))
    print(key, info)
