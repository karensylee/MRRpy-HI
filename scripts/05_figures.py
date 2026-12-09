"""Static figures, web overlays and summary numbers for the GitHub page.

python 05_figures.py
"""
import glob, json, urllib.request, urllib.parse
import numpy as np, pandas as pd, rasterio, geopandas as gpd
from rasterio.features import geometry_mask
from rasterio.warp import reproject, Resampling, calculate_default_transform, transform_bounds
from rasterio.mask import mask as rio_mask
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib.colors import LightSource, LinearSegmentedColormap, ListedColormap, BoundaryNorm
from common import DATA, RUNS, FIG, EVENTS, GAUGES, FLOOD_BOX, OAHU_BBOX, CRS, CFS, FLOOD_RUNS

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10.5, "axes.spines.top": False,
                     "axes.spines.right": False, "savefig.dpi": 160, "savefig.bbox": "tight"})
INK, MUTED, GRID = "#1f2933", "#6b7785", "#e4e8ec"
OBS_C, SIM_C, SIM2_C, RAIN_C = "#1f2933", "#d1495b", "#edae49", "#3a86ff"
RAIN_CMAP = LinearSegmentedColormap.from_list("rain", ["#f7fbff", "#9be7ff", "#2f9bff", "#2541b2", "#7b2cbf", "#e0007a", "#ff8c00"])
DEPTH_CMAP = LinearSegmentedColormap.from_list("depth", ["#c6f1ff", "#5ab4e5", "#1d6fb8", "#0b3b8c", "#081d58"])
SUMMARY = {}

def run_dir(name):
    d = RUNS / name
    return d if (d / "DONE").exists() else None

def read(path, masked=True):
    with rasterio.open(path) as r:
        return r.read(1, masked=masked), r.transform, r.crs, r.bounds

def hillshade(z, dx):
    return LightSource(azdeg=315, altdeg=40).hillshade(np.ma.filled(z.astype(float), np.nan), vert_exag=1.5, dx=dx, dy=dx)

def obs_flow(t0, t1):
    o = pd.read_csv(DATA / "obs" / "usgs_continuous_2026.csv", parse_dates=["time"], dtype={"site": str, "param": str})
    o = o[(o.param == "00060") & (o.time >= t0) & (o.time <= t1)]
    return o.pivot_table(index="time", columns="site", values="value") * CFS

def sim_gauges(run, t0):
    g = pd.read_csv(RUNS / run / "gauges.csv")
    g.index = t0 + pd.to_timedelta(g.time_s, unit="s")
    out = {}
    for site, (name, *_rest) in GAUGES.items():
        col = f"{name}_{site}_Q_m3s"
        if col in g:
            out[site] = g[col]
    hyd = pd.read_csv(RUNS / run / "hydrograph.csv")
    out.setdefault("16247100", pd.Series(hyd.Q_m3s.values, index=t0 + pd.to_timedelta(hyd.time_s, unit="s")))
    return pd.DataFrame(out)

def basin_rain(key, run):
    shed = gpd.read_file(RUNS / run / "watershed.geojson").to_crs(4326)
    vals = {}
    for f in sorted(glob.glob(str(DATA / "rain" / key / "1h" / "*.tif"))):
        with rasterio.open(f) as r:
            a, _ = rio_mask(r, shed.geometry, crop=True, all_touched=True, nodata=np.nan, filled=True)
        vals[pd.Timestamp(f[-16:-4])] = np.nanmean(a)
    return pd.Series(vals).sort_index()

def nse(o, s):
    o, s = o.align(s, join="inner")
    m = o.notna() & s.notna()
    o, s = o[m], s[m]
    return 1 - ((o - s) ** 2).sum() / ((o - o.mean()) ** 2).sum() if len(o) > 10 else np.nan

def choose_runs():
    """Per storm, the finished 2D flood run whose canal (16247100) peak is closest to the USGS peak (log ratio)."""
    out = {}
    for key, runs in FLOOD_RUNS.items():
        t0 = pd.Timestamp(EVENTS[key]["start"]); t1 = t0 + pd.Timedelta(hours=EVENTS[key]["hours"])
        qo = obs_flow(t0, t1)["16247100"].max()
        cand = {r: abs(np.log(sim_gauges(r, t0)["16247100"].max() / qo)) for r in runs
                if run_dir(r) and (RUNS / r / "inundation" / "flood_depth_max.tif").exists()}
        if cand:
            out[key] = min(cand, key=cand.get)
    (FIG / "chosen_runs.json").write_text(json.dumps(out))
    SUMMARY["chosen_runs"] = out
    return out

# ── 1. Hydrographs: observed vs MRRpy, both storms ──────────────────────────
def fig_hydrographs():
    sites = ["16238500", "16240500", "16241600", "16244000", "16247100"]
    products = {"Radar as-is": ("mrms", "#9aa5b1"), "Radar, gauge-adjusted 15-min": ("adj", SIM_C)}
    fig, axes = plt.subplots(len(sites) + 1, 2, figsize=(13, 13.5), sharex="col",
                             gridspec_kw={"height_ratios": [0.9] + [1] * len(sites)})
    for j, key in enumerate(EVENTS):
        ev = EVENTS[key]; e = key[-2:]
        t0 = pd.Timestamp(ev["start"]); t1 = t0 + pd.Timedelta(hours=ev["hours"])
        obs = obs_flow(t0, t1)
        any_run = next((f"ev{e}_{p}_{a}" for p in ("adj", "mrms") for a in ("ii", "iii") if run_dir(f"ev{e}_{p}_{a}")), None)
        if not any_run:
            continue
        rain = basin_rain(key, any_run).loc[t0:t1]
        ax = axes[0, j]
        ax.bar(rain.index - pd.Timedelta(minutes=30), rain.values, width=1 / 24 * 0.9, color=RAIN_C, alpha=0.85,
               label="MRMS basin-mean rain")
        adj = DATA / "rain" / key / "adjust.json"
        if adj.exists():
            f = json.loads(adj.read_text())
            ax.bar(rain.index - pd.Timedelta(minutes=30), rain.values * (f["factor"] - 1), bottom=rain.values,
                   width=1 / 24 * 0.9, color=RAIN_C, alpha=0.35, label=f"+ gauge adjustment (× {f['factor']:.2f}, {f['gauge']})")
            SUMMARY.setdefault(key, {})["adjust"] = f
        ax.set_ylabel("mm / h"); ax.invert_yaxis(); ax.legend(frameon=False, fontsize=8.5, loc="lower right")
        ax.set_title(ev["label"], loc="left", fontsize=13, fontweight="bold", color=INK)
        SUMMARY.setdefault(key, {})["basin_rain_mm"] = round(float(rain.sum()), 1)
        SUMMARY[key]["max_hour_mm"] = round(float(rain.max()), 1)
        sims = {(lab, a): sim_gauges(f"ev{e}_{p}_{a}", t0) for lab, (p, _) in products.items() for a in ("ii", "iii")
                if run_dir(f"ev{e}_{p}_{a}")}
        for i, s in enumerate(sites, start=1):
            ax = axes[i, j]
            for lab, (p, c) in products.items():
                lo, hi = sims.get((lab, "ii")), sims.get((lab, "iii"))
                if lo is not None and hi is not None and s in lo and s in hi:
                    ax.fill_between(lo.index, lo[s], hi[s].reindex(lo.index), color=c, alpha=0.35, lw=0,
                                    label=f"MRRpy, {lab} (AMC II–III)")
                    ax.plot(hi.index, hi[s], color=c, lw=1.2)
                elif (lo if lo is not None else hi) is not None:
                    one = lo if lo is not None else hi
                    if s in one:
                        ax.plot(one.index, one[s], color=c, lw=1.4, label=f"MRRpy, {lab}")
            if s in obs:
                ax.plot(obs.index, obs[s], color=OBS_C, lw=1.6, label="USGS observed")
            for (lab, a), sim in sims.items():
                if s not in sim:
                    continue
                po = obs[s].max() if s in obs and obs[s].notna().any() else np.nan
                SUMMARY[key].setdefault("sites", {}).setdefault(s, {})[f"{lab}, AMC {a.upper()}"] = dict(
                    obs_peak_m3s=None if np.isnan(po) else round(float(po), 1), sim_peak_m3s=round(float(sim[s].max()), 1),
                    peak_lag_min=None if np.isnan(po) else round((sim[s].idxmax() - obs[s].idxmax()).total_seconds() / 60),
                    nse=None if s not in obs else round(float(nse(obs[s].resample("5min").mean(), sim[s].resample("5min").mean().interpolate())), 2))
            ax.set_ylabel("m³/s")
            ax.text(0.01, 0.92, f"{GAUGES[s][0]}  ·  USGS {s}  ·  {GAUGES[s][3]} mi²", transform=ax.transAxes,
                    fontsize=9.5, color=INK, va="top", fontweight="bold")
            ax.grid(axis="y", color=GRID, lw=0.6)
            if i == 1 and j == 1:
                fig.legend(*ax.get_legend_handles_labels(), loc="upper center", ncol=3, frameon=False, fontsize=9.5,
                           bbox_to_anchor=(0.5, 0.968))
        axes[-1, j].xaxis.set_major_locator(mdates.HourLocator(byhour=range(0, 24, 6)))
        axes[-1, j].xaxis.set_major_formatter(mdates.DateFormatter("%d %b\n%H:%M"))
        axes[-1, j].set_xlabel("UTC (HST = UTC − 10 h)")
        axes[-1, j].set_xlim(t0 + pd.Timedelta(hours=ev["hours"] * 0.25), t1)
    fig.suptitle("Uncalibrated MRRpy vs. USGS 5-minute discharge, Mānoa–Pālolo", x=0.01, y=0.995, ha="left",
                 fontsize=15, fontweight="bold", color=INK)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(FIG / "fig_hydrographs.png")
    plt.close(fig)

# ── 2. Storm totals over Oʻahu + MRMS vs gauges ────────────────────────────
def fig_rain_totals():
    land = gpd.read_file("https://naciscdn.org/naturalearth/10m/physical/ne_10m_land.zip").clip(OAHU_BBOX)
    shed = gpd.read_file(next(RUNS.glob("ev*_*_ii")) / "watershed.geojson").to_crs(4326)
    fig, axes = plt.subplots(1, 3, figsize=(16, 5.4), gridspec_kw={"width_ratios": [1, 1, 0.75]})
    gauges = pd.read_csv(DATA / "obs" / "rain_hourly_mm.csv", index_col=0, parse_dates=True)
    loc = {"MNLH1": (21.3283, -157.8000), "PFSH1": (21.2996, -157.7945), "MAUH1": (21.3519, -157.7661),
           "STVH1": (21.3667, -157.7786), "LULH1": (21.3873, -157.8098)}
    pairs = []
    for ax, key in zip(axes[:2], EVENTS):
        ev = EVENTS[key]; t0 = pd.Timestamp(ev["start"]); t1 = t0 + pd.Timedelta(hours=ev["hours"])
        files = [f for f in sorted(glob.glob(str(DATA / "rain" / key / "1h" / "*.tif"))) if t0 < pd.Timestamp(f[-16:-4]) <= t1]
        tot = None
        for f in files:
            with rasterio.open(f) as r:
                a = np.nan_to_num(r.read(1)); tr = r.transform; b = r.bounds
                tot = a if tot is None else tot + a
                for g, (la, lo) in loc.items():
                    t = pd.Timestamp(f[-16:-4])
                    if t in gauges.index and not np.isnan(gauges.at[t, g]):
                        rr, cc = r.index(lo, la)
                        pairs.append((key, g, gauges.at[t, g], a[rr, cc]))
        land.plot(ax=ax, color="#eef1f4", edgecolor="#8a96a3", lw=0.5)
        im = ax.imshow(np.ma.masked_less(tot, 5), extent=[b.left, b.right, b.bottom, b.top], cmap=RAIN_CMAP,
                       vmin=0, vmax=np.nanpercentile(tot, 99.8), alpha=0.92)
        shed.boundary.plot(ax=ax, color=INK, lw=1.3)
        ax.set_xlim(OAHU_BBOX[0], OAHU_BBOX[2]); ax.set_ylim(OAHU_BBOX[1], OAHU_BBOX[3]); ax.set_axis_off()
        ax.set_title(f"{ev['label']}: {ev['hours']} h MRMS total", loc="left", fontweight="bold", color=INK)
        cb = fig.colorbar(im, ax=ax, fraction=0.04, pad=0.01); cb.set_label("mm")
    p = pd.DataFrame(pairs, columns=["event", "gauge", "gauge_mm", "mrms_mm"])
    ax = axes[2]
    for (key, g), d in p.groupby(["event", "gauge"]):
        ax.scatter(d.gauge_mm, d.mrms_mm, s=12, alpha=0.6, marker="o" if key == "2026-08" else "^",
                   label=f"{g} {key}")
    m = max(p.gauge_mm.max(), p.mrms_mm.max()) * 1.05
    ax.plot([0, m], [0, m], color=MUTED, lw=1, ls="--"); ax.set_xlim(0, m); ax.set_ylim(0, m)
    ax.set_xlabel("HADS gauge, mm/h"); ax.set_ylabel("MRMS MultiSensor pixel, mm/h")
    ax.set_title("Hourly rain: radar product vs gauges", loc="left", fontweight="bold", color=INK)
    ax.legend(fontsize=7, frameon=False, ncol=2, loc="upper left")
    ratio = p.mrms_mm.sum() / p.gauge_mm.sum()
    ax.text(0.98, 0.03, f"all gauge-hours: radar = {ratio:.2f} × gauge", transform=ax.transAxes, ha="right", fontsize=9.5, color=INK)
    SUMMARY["mrms_pooled_ratio"] = round(float(ratio), 2)
    fig.subplots_adjust(wspace=0.32)
    for key, d in p.groupby("event"):
        SUMMARY.setdefault(key, {})["mrms_vs_gauge"] = {g: round(float(x.mrms_mm.sum() / x.gauge_mm.sum()), 2)
                                                         for g, x in d.groupby("gauge") if x.gauge_mm.sum() > 5}
    fig.savefig(FIG / "fig_rain_totals.png")
    plt.close(fig)

# ── 3. Inputs: DEM source, land cover, soils, curve number ──────────────────
def fig_inputs():
    run = next(RUNS.glob("ev*_*_ii"))
    shed = gpd.read_file(run / "watershed.geojson").to_crs(CRS)
    z, tr, _, b = read(DATA / "dem_10m.tif")
    ext = [b.left, b.right, b.bottom, b.top]
    hs = hillshade(z, 10)
    wc, *_ = read(DATA / "worldcover_10m.tif")
    hsg, *_ = read(DATA / "hsg_10m.tif")
    cn, *_ = read(DATA / "curve_number.tif")
    src, *_ = read(DATA / "dem_source_10m.tif")
    fig, axes = plt.subplots(1, 4, figsize=(18, 5.6))
    wc_cls = [10, 20, 30, 50, 60, 80, 90]
    wc_col = ["#1b7837", "#b8a14b", "#c7e9a0", "#d7301f", "#bdbdbd", "#2c7fb8", "#66c2a4"]
    wc_lab = ["Tree", "Shrub", "Grass", "Built-up", "Bare", "Water", "Wetland"]
    panels = [
        ("Terrain: lidar 1 m (grey: 2013 fill)", np.ma.masked_equal(src, 1), ListedColormap(["#00000000", "#8c8c8c"]), None),
        ("ESA WorldCover 2021", wc, ListedColormap(wc_col), BoundaryNorm(wc_cls + [100], len(wc_cls))),
        ("SSURGO hydrologic soil group", hsg, ListedColormap(["#fde725", "#35b779", "#31688e", "#440154"]), BoundaryNorm([0, 1, 2, 3, 4], 4)),
        ("SCS curve number (AMC II)", cn, "viridis_r", None),
    ]
    for ax, (title, arr, cmap, norm) in zip(axes, panels):
        ax.imshow(hs, extent=ext, cmap="gray", vmin=0, vmax=1)
        im = ax.imshow(arr, extent=ext, cmap=cmap, norm=norm, alpha=0.75 if "Terrain" not in title else 0.6,
                       interpolation="nearest")
        shed.boundary.plot(ax=ax, color="white", lw=1.6); shed.boundary.plot(ax=ax, color=INK, lw=0.7)
        ax.set_title(title, loc="left", fontsize=11, fontweight="bold", color=INK); ax.set_axis_off()
        if "WorldCover" in title:
            cb = fig.colorbar(im, ax=ax, fraction=0.04, pad=0.01, ticks=[(a + b2) / 2 for a, b2 in zip(wc_cls, wc_cls[1:] + [100])])
            cb.ax.set_yticklabels(wc_lab, fontsize=8)
        elif "soil" in title:
            cb = fig.colorbar(im, ax=ax, fraction=0.04, pad=0.01, ticks=[0.5, 1.5, 2.5, 3.5]); cb.ax.set_yticklabels(list("ABCD"))
        elif "curve" in title:
            fig.colorbar(im, ax=ax, fraction=0.04, pad=0.01)
    fig.savefig(FIG / "fig_inputs.png")
    plt.close(fig)
    m = ~geometry_mask(shed.geometry, out_shape=cn.shape, transform=tr)
    SUMMARY["basin"] = dict(area_km2=round(float(m.sum()) * 100 / 1e6, 2), cn_mean=round(float(cn[m].mean()), 1),
                            built_pct=round(float((wc[m] == 50).mean() * 100), 1), tree_pct=round(float((wc[m] == 10).mean() * 100), 1),
                            lidar_pct=round(float((src[m] == 1).mean() * 100), 1),
                            relief_m=[round(float(z[m].min()), 1), round(float(z[m].max()), 1)])

# ── 4. Peak flood depth, lidar 2 m, both storms + building exposure ─────────
def buildings():
    cache = DATA / "buildings_floodbox.gpkg"
    if cache.exists():
        return gpd.read_file(cache)
    url = "https://services.arcgis.com/tNJpAOha4mODLkXz/arcgis/rest/services/Structures_Facilities/FeatureServer/0/query"
    parts, off = [], 0
    while True:
        q = dict(where="1=1", geometry=",".join(map(str, FLOOD_BOX)), geometryType="esriGeometryEnvelope", inSR=4326,
                 spatialRel="esriSpatialRelIntersects", outFields="objectid", outSR=4326, f="geojson",
                 resultOffset=off, resultRecordCount=1000)
        js = json.loads(urllib.request.urlopen(url + "?" + urllib.parse.urlencode(q), timeout=120).read())
        if not js.get("features"):
            break
        g = gpd.GeoDataFrame.from_features(js["features"], crs=4326)
        if g.empty:
            break
        parts.append(g); off += len(g)
    b = pd.concat(parts).drop_duplicates("objectid").to_crs(CRS)
    b.to_file(cache)
    return b

def fig_flood():
    runs = list(choose_runs().items())
    if not runs:
        return
    bld = buildings()
    fig, axes = plt.subplots(1, len(runs), figsize=(8.2 * len(runs), 9.5))
    axes = np.atleast_1d(axes)
    for ax, (key, run) in zip(axes, runs):
        d, tr, crs, b = read(RUNS / run / "inundation" / "flood_depth_max.tif")
        z = np.zeros(d.shape, np.float32)
        with rasterio.open(DATA / "dem_2m.tif") as r:
            reproject(rasterio.band(r, 1), z, dst_transform=tr, dst_crs=crs, resampling=Resampling.average)
        ext = [b.left, b.right, b.bottom, b.top]
        ax.imshow(hillshade(np.ma.masked_less(z, -100), abs(tr.a)), extent=ext, cmap="gray", vmin=0.15, vmax=1)
        bld.to_crs(crs).plot(ax=ax, facecolor="#ffffff", edgecolor="#9aa5b1", lw=0.2, alpha=0.55)
        dd = np.ma.masked_less(d, 0.05)
        im = ax.imshow(dd, extent=ext, cmap=DEPTH_CMAP, vmin=0, vmax=3, interpolation="nearest")
        for s in ("16241600", "16242500", "16247100"):
            name, la, lo, _ = GAUGES[s]
            x, y = gpd.points_from_xy([lo], [la], crs=4326).to_crs(crs)[0].coords[0]
            ax.plot(x, y, marker="v", ms=8, color="#ffb703", mec=INK); ax.annotate(name, (x, y), xytext=(6, 4), textcoords="offset points", fontsize=9, color=INK, fontweight="bold")
        ax.set_axis_off()
        ax.set_title(f"{EVENTS[key]['label']}: deepest water", loc="left", fontsize=13, fontweight="bold", color=INK)
        cb = fig.colorbar(im, ax=ax, fraction=0.035, pad=0.01, extend="max"); cb.set_label("Peak flood depth (m)")
        wet = np.ma.filled(d, 0) > 0.15
        bb = bld.to_crs(crs)
        from rasterio.features import rasterize
        from scipy.ndimage import maximum_filter
        ids = rasterize(((g, i + 1) for i, g in enumerate(bb.geometry)), out_shape=d.shape, transform=tr, fill=0, dtype="int32", all_touched=True)
        # a building counts if water ≥ 15 cm reaches its footprint or the cell next to it
        ring_wet = maximum_filter(wet.astype(np.uint8), size=3).astype(bool)
        hit = len(np.unique(ids[(ids > 0) & ring_wet]))
        summ = json.loads((RUNS / run / "inundation" / "inundation_summary.json").read_text())
        SUMMARY.setdefault(key, {})["flood"] = dict(run=run, wet_area_km2=round(float(wet.sum() * tr.a ** 2 / 1e6), 3),
                                                   max_depth_m=round(float(d.max()), 2), buildings_touched=int(hit),
                                                   buildings_in_box=int(len(bb)), mrrpy_summary=summ)
        ax.text(0.01, 0.01, f"water ≥ 15 cm over {wet.sum() * tr.a ** 2 / 1e6:.2f} km² · touches {hit:,} of {len(bb):,} buildings",
                transform=ax.transAxes, fontsize=10, color=INK, bbox=dict(fc="white", ec="none", alpha=0.8))
    fig.tight_layout()
    fig.savefig(FIG / "fig_flood_maps.png")
    plt.close(fig)

# ── 5. Lidar vs 2013 10 m DEM: what the terrain does to the flood map ───────
def fig_dem_compare():
    a, b_ = run_dir(choose_runs().get("2026-03", "")), run_dir("ev03_ned_flood")
    if not (a and b_):
        return
    fig, axes = plt.subplots(1, 3, figsize=(19, 7.5))
    for ax, (title, run) in zip(axes[:2], [("2023 lidar, 2 m", a), ("2013 USGS DEM, 10 m", b_)]):
        d, tr, crs, b = read(run / "inundation" / "flood_depth_max.tif")
        dem = DATA / ("dem_2m.tif" if "lidar" in title else "dem_ned_10m.tif")
        z = np.zeros(d.shape, np.float32)
        with rasterio.open(dem) as r:
            reproject(rasterio.band(r, 1), z, dst_transform=tr, dst_crs=crs, resampling=Resampling.average)
        ext = [b.left, b.right, b.bottom, b.top]
        ax.imshow(hillshade(z, abs(tr.a)), extent=ext, cmap="gray", vmin=0.15, vmax=1)
        im = ax.imshow(np.ma.masked_less(d, 0.05), extent=ext, cmap=DEPTH_CMAP, vmin=0, vmax=3, interpolation="nearest")
        wet = (np.ma.filled(d, 0) > 0.15).sum() * tr.a ** 2 / 1e6
        ax.set_title(f"{title}: {wet:.2f} km² ≥ 15 cm", loc="left", fontweight="bold", color=INK); ax.set_axis_off()
        SUMMARY.setdefault("dem_compare", {})[title] = round(float(wet), 3)
    fig.colorbar(im, ax=axes[:2], fraction=0.02, pad=0.01).set_label("Peak flood depth (m)")
    zl, trl, crs, bl = read(DATA / "dem_2m.tif")
    w, s, e, n = transform_bounds("EPSG:4326", CRS, -157.8160, 21.2990, -157.8040, 21.3080)
    with rasterio.open(DATA / "dem_2m.tif") as r:
        win = rasterio.windows.from_bounds(w, s, e, n, r.transform)
        zz = r.read(1, window=win)
    ax = axes[2]
    ax.imshow(hillshade(zz, 2), cmap="gray", extent=[w, e, s, n])
    ax.set_title("Lidar 2 m relief near Woodlawn",
                 loc="left", fontsize=10.5, fontweight="bold", color=INK); ax.set_axis_off()
    fig.savefig(FIG / "fig_dem_compare.png")
    plt.close(fig)

# ── 6. Routing schemes and rain sources on the same storm ───────────────────
def fig_sensitivity():
    key = "2026-08"; t0 = pd.Timestamp(EVENTS[key]["start"]); t1 = t0 + pd.Timedelta(hours=EVENTS[key]["hours"])
    runs = {"Radar as-is, implicit diffusive": "ev08_mrms_ii",
            "Radar gauge-adjusted 15-min": "ev08_adj_ii",
            "Lyon gauge rain everywhere": "ev08_lyon_ii",
            "MRMS rain, kinematic wave on GPU": "ev08_kinematic"}
    runs = {k: v for k, v in runs.items() if run_dir(v)}
    if len(runs) < 2:
        return
    obs = obs_flow(t0, t1)
    fig, axes = plt.subplots(1, 2, figsize=(14, 4.6), sharex=True)
    for ax, s in zip(axes, ["16241600", "16247100"]):
        ax.plot(obs.index, obs.get(s, pd.Series(dtype=float)), color=OBS_C, lw=2, label="USGS observed")
        for (lab, r), c in zip(runs.items(), ("#9aa5b1", SIM_C, "#2a9d8f", "#8338ec")):
            ax.plot(sim_gauges(r, t0)[s], lw=3.2 if c == "#9aa5b1" else 1.5, color=c, label=lab, zorder=1 if c == "#9aa5b1" else 2)
            SUMMARY.setdefault("sensitivity", {}).setdefault(lab, {})[s] = round(float(sim_gauges(r, t0)[s].max()), 1)
        ax.set_title(f"{GAUGES[s][0]} (USGS {s})", loc="left", fontweight="bold", color=INK); ax.set_ylabel("m³/s")
        ax.grid(axis="y", color=GRID, lw=0.6); ax.xaxis.set_major_locator(mdates.HourLocator(byhour=range(0, 24, 4))); ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b\n%H:%M"))
    axes[0].legend(frameon=False, fontsize=8.5)
    axes[1].set_xlim(pd.Timestamp("2026-08-16 08:00"), pd.Timestamp("2026-08-17 06:00"))
    fig.tight_layout(); fig.savefig(FIG / "fig_sensitivity.png"); plt.close(fig)

# ── 7. Web overlays for the Leaflet map ─────────────────────────────────────
def to_png_overlay(src_path, name, cmap, vmin, vmax, minval):
    with rasterio.open(src_path) as r:
        tr, w, h = calculate_default_transform(r.crs, "EPSG:4326", r.width, r.height, *r.bounds)
        a = np.full((h, w), np.nan, np.float32)
        reproject(rasterio.band(r, 1), a, dst_transform=tr, dst_crs="EPSG:4326", resampling=Resampling.nearest,
                  src_nodata=r.nodata, dst_nodata=np.nan)
    a = np.ma.masked_invalid(np.where(a < minval, np.nan, a))
    rgba = plt.get_cmap(cmap) if isinstance(cmap, str) else cmap
    img = rgba(np.clip((a - vmin) / (vmax - vmin), 0, 1)); img[..., 3] = np.where(a.mask, 0, 0.88)
    plt.imsave(FIG / "web" / f"{name}.png", img)
    b = rasterio.transform.array_bounds(h, w, tr)
    return {"url": f"assets/web/{name}.png", "bounds": [[b[1], b[0]], [b[3], b[2]]], "vmin": vmin, "vmax": vmax}

def web_layers():
    (FIG / "web").mkdir(exist_ok=True)
    layers = {}
    for key, run in choose_runs().items():
        for _ in (0,):
            p = RUNS / run / "inundation" / "flood_depth_max.tif"
            if p.exists():
                layers[f"depth_{key}"] = to_png_overlay(p, f"depth_{key}", DEPTH_CMAP, 0, 3, 0.05)
                v = RUNS / run / "inundation" / "flood_velocity_max.tif"
                if v.exists():
                    layers[f"velocity_{key}"] = to_png_overlay(v, f"velocity_{key}", "magma_r", 0, 4, 0.1)
                break
    layers["curve_number"] = to_png_overlay(DATA / "curve_number.tif", "curve_number", "viridis_r", 30, 98, 1)
    run = next(RUNS.glob("ev*_*_ii"))
    gpd.read_file(run / "watershed.geojson").to_crs(4326).to_file(FIG / "web" / "watershed.geojson", driver="GeoJSON")
    (FIG / "web" / "layers.json").write_text(json.dumps(layers, indent=1))

if __name__ == "__main__":
    for f in (fig_inputs, fig_hydrographs, fig_rain_totals, fig_flood, fig_dem_compare, fig_sensitivity, web_layers):
        try:
            f(); print("ok", f.__name__)
        except Exception as e:
            import traceback; traceback.print_exc(); print("!!", f.__name__, e)
    for k in sorted(p.name for p in RUNS.iterdir() if p.is_dir()):
        d = run_dir(k)
        if d:
            SUMMARY.setdefault("runtime_s", {})[k] = json.loads((d / "DONE").read_text())["seconds"]
            mb = d / "mass_balance.csv"
            if mb.exists():
                SUMMARY.setdefault("mass_balance", {})[k] = pd.read_csv(mb).iloc[-1][["rain_m3", "outflow_m3", "rel_error", "runoff_ratio"]].to_dict()
    (FIG / "summary.json").write_text(json.dumps(SUMMARY, indent=1, default=str))
    print(json.dumps({k: v for k, v in SUMMARY.items() if k != "2026-03" and k != "2026-08"}, indent=1, default=str)[:3000])
