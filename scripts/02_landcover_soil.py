"""ESA WorldCover 2021 (10 m) + SSURGO hydrologic soil groups → SCS curve numbers (AMC II, TR-55)."""
import json, urllib.request
import numpy as np, rasterio
from rasterio.features import rasterize
from rasterio.warp import reproject, Resampling
from shapely import wkt
from common import RAW, DATA, BBOX

WC_URL = "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_N21W159_Map.tif"

# TR-55 (USDA-NRCS 1986) Table 2-2, AMC II, by WorldCover class → (A, B, C, D)
CN = {
    10: (30, 55, 70, 77),   # tree cover         → woods, good
    20: (30, 48, 65, 73),   # shrubland          → brush, good
    30: (39, 61, 74, 80),   # grassland          → pasture, good
    40: (67, 78, 85, 89),   # cropland           → row crops, straight, good
    50: (77, 85, 90, 92),   # built-up           → residential 1/8 ac (65 % impervious)
    60: (77, 86, 91, 94),   # bare / sparse      → fallow, bare soil
    80: (98, 98, 98, 98),   # water
    90: (78, 78, 78, 78),   # herbaceous wetland
    95: (70, 70, 70, 70),   # mangroves
}
HSG = {"A": 0, "B": 1, "C": 2, "D": 3}

with rasterio.open(DATA / "dem_lidar_10m.tif") as r:
    prof, shape, tr, crs = r.profile, r.shape, r.transform, r.crs

wc_src = RAW / "worldcover_N21W159.tif"
if not wc_src.exists():
    urllib.request.urlretrieve(WC_URL, wc_src)
wc = np.zeros(shape, np.uint8)
with rasterio.open(wc_src) as s:
    reproject(rasterio.band(s, 1), wc, dst_transform=tr, dst_crs=crs, resampling=Resampling.mode)

def sda(q):
    req = urllib.request.Request("https://SDMDataAccess.sc.egov.usda.gov/Tabular/post.rest",
                                 data=json.dumps({"query": q, "format": "JSON+COLUMNNAME"}).encode(),
                                 headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=300))["Table"]

cache = RAW / "ssurgo.json"
if not cache.exists():
    w, s, e, n = BBOX
    aoi = f"POLYGON(({w} {s}, {e} {s}, {e} {n}, {w} {n}, {w} {s}))"
    rows = sda(f"""~DeclareGeometry(@aoi)~
select @aoi = geometry::STPolyFromText('{aoi}', 4326)
~DeclareIdGeomTable(@out)~
~GetClippedMapunits(@aoi,polygon,geo,@out)~
select o.id as mukey, m.hydgrpdcd, m.muname, o.geom.STAsText() as wkt from @out o join muaggatt m on m.mukey = o.id""")
    cache.write_text(json.dumps(rows))
rows = json.loads(cache.read_text())[1:]

import geopandas as gpd
g = gpd.GeoDataFrame({"hsg": [(r[1] or "D")[0] for r in rows], "name": [r[2] for r in rows]},
                     geometry=[wkt.loads(r[3]) for r in rows], crs="EPSG:4326").to_crs(crs)
g.to_file(DATA / "ssurgo_hsg.gpkg")
hsg = rasterize(((geom, HSG[h]) for geom, h in zip(g.geometry, g.hsg)), out_shape=shape, transform=tr,
                fill=255, dtype="uint8")
hsg[hsg == 255] = HSG["D"]   # unmapped (rock outcrop, urban land) → D

cn = np.full(shape, 75.0, np.float32)
for cls, vals in CN.items():
    for k, v in enumerate(vals):
        cn[(wc == cls) & (hsg == k)] = v

p = dict(prof, dtype="float32", nodata=-9999.0)
with rasterio.open(DATA / "curve_number.tif", "w", **p) as d:
    d.write(cn, 1)
with rasterio.open(DATA / "worldcover_10m.tif", "w", **dict(prof, dtype="uint8", nodata=0, predictor=1)) as d:
    d.write(wc, 1)
with rasterio.open(DATA / "hsg_10m.tif", "w", **dict(prof, dtype="uint8", nodata=255, predictor=1)) as d:
    d.write(hsg, 1)

u, c = np.unique(wc, return_counts=True)
print("WorldCover %:", {int(a): round(b / wc.size * 100, 1) for a, b in zip(u, c)})
u, c = np.unique(hsg, return_counts=True)
print("HSG %:", {"ABCD"[a]: round(b / hsg.size * 100, 1) for a, b in zip(u, c)})
print("CN mean", cn.mean().round(1))
