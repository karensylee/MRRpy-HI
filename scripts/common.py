"""Shared settings for the Mānoa–Pālolo MRRpy study."""
from pathlib import Path
import os

ROOT = Path(os.environ.get("MHI_ROOT", Path(__file__).resolve().parents[1]))
RAW = ROOT / "data" / "raw"
DATA = ROOT / "data"
RUNS = ROOT / "runs"
FIG = ROOT / "docs" / "assets"
for p in (RAW, DATA, RUNS, FIG):
    p.mkdir(parents=True, exist_ok=True)

CRS = "EPSG:32604"                                   # WGS 84 / UTM 4N (MRRpy's "auto" for Oʻahu)
BBOX = (-157.850, 21.272, -157.748, 21.385)          # model domain, lon/lat (W, S, E, N)
OAHU_BBOX = (-158.32, 21.22, -157.62, 21.74)         # rain animations

# Lower Mānoa / Mōʻiliʻili / McCully: the 2D flood-map box
FLOOD_BOX = (-157.8265, 21.2868, -157.8005, 21.3145)

GAUGES = {   # USGS site: (short name, lat, lon, drainage area mi²)
    "16238500": ("Waihi", 21.3283611, -157.800861, 1.12),
    "16240500": ("Waiakeakua", 21.32822222, -157.799611, 1.05),
    "16241600": ("Woodlawn", 21.30844444, -157.8095, 4.28),
    "16242500": ("Kanewai", 21.29322222, -157.8127222, 5.76),
    "16244000": ("Pukele", 21.30666667, -157.7883333, 1.15),
    "16247100": ("Canal", 21.28652778, -157.8185556, 10.2),
}
OUTLET = (GAUGES["16247100"][1], GAUGES["16247100"][2])

# Storm windows (UTC). HST = UTC − 10 h.
EVENTS = {
    "2026-03": dict(label="23–24 March 2026", start="2026-03-22 12:00", hours=48,
                    peak="2026-03-23 23:30"),
    "2026-08": dict(label="16 August 2026", start="2026-08-16 00:00", hours=36,
                    peak="2026-08-16 15:00"),
}

CFS = 0.3048 ** 3

FLOOD_RUNS = {e: [f"ev{e[-2:]}_{p}_{a}" for p in ("adj", "mrms") for a in ("iii", "ii")] for e in EVENTS}

def chosen_runs():
    """{event: run} written by 05_figures.py: the finished flood run whose canal peak is closest to USGS."""
    import json
    p = FIG / "chosen_runs.json"
    return json.loads(p.read_text()) if p.exists() else {}
