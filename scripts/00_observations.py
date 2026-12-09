"""Observations for checking and adjusting the model (2026):
USGS 5-min discharge and stage (Water Data OGC API) and NWS HADS gauge data (Iowa Environmental Mesonet).
Writes data/obs/usgs_continuous_2026.csv, hads_2026.csv, rain_hourly_mm.csv."""
import io, json, time, urllib.parse, urllib.request
import numpy as np, pandas as pd
from common import DATA

OBS = DATA / "obs"
OBS.mkdir(parents=True, exist_ok=True)
START, END = "2026-01-01", "2026-12-09"

def get(url):
    for k in range(6):
        try:
            return urllib.request.urlopen(url, timeout=300).read()
        except Exception as e:
            print("retry", k, e); time.sleep(5 * 2 ** k)
    raise RuntimeError(url)

def usgs(site, param):
    q = urllib.parse.urlencode({"f": "json", "limit": 10000, "monitoring_location_id": f"USGS-{site}",
                                "parameter_code": param, "time": f"{START}T00:00:00Z/{END}T00:00:00Z",
                                "properties": "time,value,qualifier,approval_status"})
    url, rows = f"https://api.waterdata.usgs.gov/ogcapi/v0/collections/continuous/items?{q}", []
    while url:
        d = json.loads(get(url))
        rows += [f["properties"] for f in d["features"]]
        url = next((l["href"] for l in d["links"] if l["rel"] == "next"), None)
    df = pd.DataFrame(rows)
    if not df.empty:
        df["site"], df["param"] = site, param
    return df

frames = [usgs(s, p) for s, ps in {"16238500": ["00060"], "16240500": ["00060"], "16241600": ["00060", "00065"],
                                    "16247100": ["00060", "00065"], "16244000": ["00060"]}.items() for p in ps]
o = pd.concat([f for f in frames if not f.empty])
o["time"] = pd.to_datetime(o.time, utc=True).dt.tz_convert(None)
o["value"] = pd.to_numeric(o.value, errors="coerce")
o.to_csv(OBS / "usgs_continuous_2026.csv", index=False)
print("USGS rows", len(o))

stations = ["MNLH1", "PFSH1", "MAUH1", "STVH1", "LULH1", "WISH1", "WKGH1", "MNWH1", "PKSH1", "MPDH1"]
parts = []
for a in pd.date_range(START, END, freq="MS"):
    b = a + pd.offsets.MonthBegin(1)
    q = "&".join(f"stations={s}" for s in stations)
    url = (f"https://mesonet.agron.iastate.edu/cgi-bin/request/hads.py?network=HI_DCP&{q}"
           f"&sts={a:%Y-%m-%dT%H:%MZ}&ets={b:%Y-%m-%dT%H:%MZ}&what=txt&delim=comma")
    parts.append(pd.read_csv(io.BytesIO(get(url))))
h = pd.concat(parts)
h.to_csv(OBS / "hads_2026.csv", index=False)

h["utc_valid"] = pd.to_datetime(h.utc_valid)
hourly = {}
for s, g in h.groupby("station"):
    c = g.set_index("utc_valid").PCIRGZZ.dropna().sort_index() if "PCIRGZZ" in g else pd.Series(dtype=float)
    c = c[~c.index.duplicated()]
    if len(c) < 100:
        continue
    inc = c.diff()
    inc[(inc < 0) | (inc > 4)] = np.nan          # counter resets and spikes
    hourly[s] = inc.resample("1h").sum(min_count=1) * 25.4
pd.DataFrame(hourly).to_csv(OBS / "rain_hourly_mm.csv")
print("HADS rain gauges:", list(hourly))
