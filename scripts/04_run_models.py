"""MRRpy runs for the March and August 2026 Mānoa–Pālolo storms.

python 04_run_models.py               # every scenario
python 04_run_models.py ev08_mrms_ii  # one or more by name
"""
import json, shutil, sys, time
import pandas as pd
from pyproj import Transformer
from MRRpy import Config, run_pipeline
from common import DATA, RUNS, EVENTS, GAUGES, OUTLET, FLOOD_BOX, CRS

GAUGE_SPECS = [{"name": f"{v[0]}_{k}", "lat": v[1], "lon": v[2], "snap_to_channel": True, "snap_radius_cells": 2}
               for k, v in GAUGES.items()]

def lyon_gauge_files(key):
    """Lyon Arboretum HADS (MNLH1) 15-min rain as MRRpy gauge CSVs (single gauge → uniform rain)."""
    ev = EVENTS[key]
    d = pd.read_csv(DATA / "obs" / "hads_2026.csv", parse_dates=["utc_valid"])
    c = d[d.station == "MNLH1"].set_index("utc_valid").PCIRGZZ.dropna().sort_index()
    c = c[~c.index.duplicated()]
    inc = c.diff().clip(lower=0).where(lambda x: x < 4, 0) * 25.4
    t0 = pd.Timestamp(ev["start"])
    inc = inc[(inc.index > t0) & (inc.index <= t0 + pd.Timedelta(hours=ev["hours"]))].resample("15min").sum()
    out = DATA / "rain" / key / "lyon"
    out.mkdir(parents=True, exist_ok=True)
    x, y = Transformer.from_crs("EPSG:4326", CRS, always_xy=True).transform(-157.8000, 21.3283)
    pd.DataFrame([{"gauge_id": "MNLH1", "name": "Lyon Arboretum", "easting_m": x, "northing_m": y}]).to_csv(out / "gauges.csv", index=False)
    pd.DataFrame({"time_s": ((inc.index - t0).total_seconds()).astype(int), "MNLH1": inc.values.round(2)}).to_csv(out / "rain.csv", index=False)
    return out / "gauges.csv", out / "rain.csv"

def base(key, amc="ii", rain="mrms"):
    ev = EVENTS[key]
    cfg = dict(
        DEM_PATH=str(DATA / "dem_10m.tif"), TARGET_CRS_EPSG=CRS, OUTPUT_POINT=OUTLET,
        CHANNEL_MIN_AREA_KM2=0.25,
        EVENT_START_UTC=ev["start"], TOTAL_SIMULATION_TIME_HOURS=ev["hours"],
        RUNOFF_SOURCE="scs_cn", RUNOFF_CN_SOURCE="raster", RUNOFF_CN_PATH=str(DATA / "curve_number.tif"),
        RUNOFF_CN_AMC=amc,
        MANNINGS_N_SOURCE="lulc", MANNINGS_N_LULC_PATH=str(DATA / "worldcover_10m.tif"),
        ROUTING_SCHEME="diffusive_implicit",
        ROUTING_GAUGES=GAUGE_SPECS, OUTPUT_INTERVAL_SECONDS=300,
        SAVE_FIELDS=True, FIELD_VARS=["depth", "discharge"],
    )
    if rain in ("mrms", "adj"):
        folder = "1h" if rain == "mrms" else "adj15"
        cfg.update(PRECIP_METHOD="gridded", PRECIP_GRID_FILES=str(DATA / "rain" / key / folder / "*.tif"),
                   PRECIP_GRID_UNITS="mm", PRECIP_GRID_TIME_STAMP="end", PRECIP_GRID_TIME_FORMAT="%Y%m%d%H%M")
    else:
        g, r = lyon_gauge_files(key)
        cfg.update(PRECIP_METHOD="thiessen", PRECIP_GRID_FILES="", PRECIP_GAUGE_FILE=str(g), PRECIP_TIMESERIES_FILE=str(r))
    return cfg

def flood(cfg, dem="dem_2m.tif", method="sfincs"):
    return dict(cfg, INUNDATION_MAP=True, INUNDATION_METHOD=method, INUNDATION_AREA=FLOOD_BOX,
                INUNDATION_DEM="file", INUNDATION_DEM_PATH=str(DATA / dem), INUNDATION_ANIMATION=True,
                SFINCS_CELL_SIZE_M=8 if dem == "dem_2m.tif" else None)

SCENARIOS = {
    "ev03_mrms_ii":  lambda: flood(base("2026-03", "ii")),
    "ev03_mrms_iii": lambda: flood(base("2026-03", "iii")),
    "ev08_mrms_ii":  lambda: flood(base("2026-08", "ii")),
    "ev08_mrms_iii": lambda: flood(base("2026-08", "iii")),
    "ev03_adj_ii":   lambda: flood(base("2026-03", "ii", rain="adj")),
    "ev03_adj_iii":  lambda: flood(base("2026-03", "iii", rain="adj")),
    "ev08_adj_ii":   lambda: flood(base("2026-08", "ii", rain="adj")),
    "ev08_adj_iii":  lambda: flood(base("2026-08", "iii", rain="adj")),
    "ev08_lyon_ii":  lambda: base("2026-08", "ii", rain="lyon"),
    "ev08_kinematic": lambda: dict(base("2026-08", "ii"), ROUTING_SCHEME="kinematic", BACKEND="gpu", SAVE_FIELDS=False),
    "ev08_hand":     lambda: flood(base("2026-08", "ii"), method="hand"),
    "whole_ev08":    lambda: dict(base("2026-08", "ii"), MODEL_AREA="whole_dem", ROUTING_SCHEME="kinematic",
                                  BACKEND="gpu", OUTPUT_INTERVAL_SECONDS=300, FIELD_VARS=["depth", "discharge"]),
    # the March flood map redrawn on the 2013 USGS 10 m DEM, from the routed flows of the chosen March run
    "ev03_ned_flood": lambda: dict(flood(base("2026-03", ned_src().split("_")[2], rain=ned_src().split("_")[1]), dem="dem_ned_on2m.tif"), SFINCS_CELL_SIZE_M=8),
}

def ned_src():
    from common import chosen_runs
    return chosen_runs().get("2026-03", "ev03_adj_iii")

REUSE_ROUTING = {"ev03_ned_flood": ned_src}

def run(name):
    out = RUNS / name
    if (out / "DONE").exists():
        print("skip", name); return
    shutil.rmtree(out, ignore_errors=True)
    cfg = Config(**SCENARIOS[name](), OUTPUT_DIR=str(out) + "/")
    t = time.time()
    if name in REUSE_ROUTING:
        shutil.copytree(RUNS / REUSE_ROUTING[name](), out, ignore=shutil.ignore_patterns("DONE", "fields"))
        [f.unlink() for f in (out / "inundation").glob("*") if f.is_file() and f.name != "network.npz"]
        run_pipeline(cfg, stages=("inundation",))
    else:
        run_pipeline(cfg)
    (out / "DONE").write_text(json.dumps({"seconds": round(time.time() - t, 1)}))
    print(f"== {name} done in {time.time() - t:.0f} s")

if __name__ == "__main__":
    for n in sys.argv[1:] or SCENARIOS:
        try:
            run(n)
        except Exception as e:
            import traceback; traceback.print_exc()
            print(f"!! {n} failed: {e}")
