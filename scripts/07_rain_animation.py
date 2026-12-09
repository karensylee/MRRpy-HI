"""MRMS 15-min radar rain over Oʻahu, with the Mānoa–Pālolo basin and the observed hydrographs.

python 07_rain_animation.py 2026-08
"""
import sys, glob
import numpy as np, pandas as pd, rasterio, geopandas as gpd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.animation import FuncAnimation, FFMpegWriter, PillowWriter
from common import DATA, RUNS, FIG, EVENTS, GAUGES, OAHU_BBOX, CFS

key = sys.argv[1] if len(sys.argv) > 1 else "2026-08"
ev = EVENTS[key]
t0 = pd.Timestamp(ev["start"]) - pd.Timedelta(hours=6)
t1 = pd.Timestamp(ev["start"]) + pd.Timedelta(hours=ev["hours"])
files = sorted(glob.glob(str(DATA / "rain" / key / "15m" / "*.tif")))
times = pd.to_datetime([f[-16:-4] for f in files], format="%Y%m%d%H%M")
sel = [(t, f) for t, f in zip(times, files) if t0 <= t <= t1]

with rasterio.open(sel[0][1]) as r:
    ext = [r.bounds.left, r.bounds.right, r.bounds.bottom, r.bounds.top]
land = gpd.read_file("https://naciscdn.org/naturalearth/10m/physical/ne_10m_land.zip").clip(OAHU_BBOX)
shed = gpd.read_file(next(RUNS.glob("ev*/watershed.geojson"))).to_crs(4326)

obs = pd.read_csv(DATA / "obs" / "usgs_continuous_2026.csv", parse_dates=["time"], dtype={"site": str, "param": str})
obs = obs[(obs.param == "00060") & (obs.time >= t0) & (obs.time <= t1)]
q = obs.pivot_table(index="time", columns="site", values="value") * CFS
q.index = q.index - pd.Timedelta(hours=10)

cmap = LinearSegmentedColormap.from_list("rain", ["#00000000", "#9be7ff", "#2f9bff", "#2541b2", "#7b2cbf", "#e0007a", "#ff8c00", "#fff200"], N=256)
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11})
fig = plt.figure(figsize=(13, 6.4), facecolor="#0b1020")
ax = fig.add_axes([0.01, 0.06, 0.47, 0.86]); ax.set_facecolor("#06283d")
cax = fig.add_axes([0.485, 0.2, 0.012, 0.6])
axh = fig.add_axes([0.62, 0.16, 0.355, 0.7]); axh.set_facecolor("#0b1020")
land.plot(ax=ax, color="#1b2a38", edgecolor="#8aa0b4", linewidth=0.6)
im = ax.imshow(np.zeros((2, 2)), extent=ext, cmap=cmap, vmin=0, vmax=25, interpolation="bilinear", zorder=2)
shed.boundary.plot(ax=ax, color="white", linewidth=1.4, zorder=3)
ax.set_xlim(OAHU_BBOX[0], OAHU_BBOX[2]); ax.set_ylim(OAHU_BBOX[1], OAHU_BBOX[3]); ax.set_axis_off()
cb = fig.colorbar(im, cax=cax); cb.set_label("Rain in 15 min (mm)", color="w"); cb.ax.tick_params(colors="w")
title = ax.set_title("", color="w", fontsize=14, loc="left")
ax.text(0.01, 0.01, "NOAA MRMS radar-only QPE (15 min)  ·  outline: Mānoa–Pālolo basin above USGS 16247100",
        transform=ax.transAxes, color="#b8c4d0", fontsize=8.5)

colors = {"16247100": "#ffd166", "16241600": "#06d6a0", "16240500": "#4cc9f0", "16238500": "#a78bfa", "16244000": "#f78c6b"}
for s, c in colors.items():
    if s in q:
        axh.plot(q.index, q[s], color=c, lw=1.8, label=f"{GAUGES[s][0]} ({s})")
cursor = axh.axvline(t0 - pd.Timedelta(hours=10), color="w", lw=1)
axh.set_ylabel("Observed flow (m³/s)", color="w"); axh.tick_params(colors="w")
for sp in axh.spines.values(): sp.set_color("#55657a")
axh.legend(facecolor="#0b1020", labelcolor="w", fontsize=9, frameon=False, loc="upper left")
axh.set_title("USGS 5-min discharge (gaps: no data)", color="w", loc="left")
import matplotlib.dates as mdates
axh.xaxis.set_major_locator(mdates.HourLocator(byhour=[0, 12]))
axh.xaxis.set_major_formatter(mdates.DateFormatter("%d %b\n%H:%M"))
axh.set_xlabel("HST", color="w")

def frame(i):
    t, f = sel[i]
    with rasterio.open(f) as r:
        im.set_data(np.ma.masked_less(r.read(1), 0.2))
    hst = t - pd.Timedelta(hours=10)
    title.set_text(f"{ev['label']}   {hst:%a %d %b %H:%M} HST")
    cursor.set_xdata([hst, hst])
    return im, title, cursor

anim = FuncAnimation(fig, frame, frames=len(sel), blit=False)
anim.save(FIG / f"rain_{key}.mp4", writer=FFMpegWriter(fps=12, bitrate=4000), dpi=110, savefig_kwargs={"facecolor": fig.get_facecolor()})
anim.save(FIG / f"rain_{key}.gif", writer=PillowWriter(fps=10), dpi=60, savefig_kwargs={"facecolor": fig.get_facecolor()})
print("wrote", FIG / f"rain_{key}.mp4")
