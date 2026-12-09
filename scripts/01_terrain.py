"""USGS 3DEP 1 m lidar DEM (2023 QL1, HI_NOAAMauiOahu_2020_B20) → model DEMs at 1, 2, 5, 10 m,
plus the 2013 USGS 1/3 arc-second (10 m) DEM for comparison."""
import json, time, urllib.request, urllib.parse
import numpy as np, rasterio
from rasterio.merge import merge
from rasterio.warp import reproject, Resampling, transform_bounds
from rasterio.transform import from_origin
from common import RAW, DATA, BBOX, CRS

def fetch(url, dst):
    if not dst.exists():
        print("download", url)
        urllib.request.urlretrieve(url, dst)
    return dst

def tnm(dataset):
    q = urllib.parse.urlencode({"bbox": ",".join(map(str, BBOX)), "datasets": dataset,
                                "max": 50, "outputFormat": "JSON"})
    for k in range(6):
        try:
            items = json.load(urllib.request.urlopen(f"https://tnmaccess.nationalmap.gov/api/v1/products?{q}", timeout=120))["items"]
            return [i["downloadURL"] for i in items]
        except Exception as e:
            print("TNM retry", k, e); time.sleep(15 * (k + 1))
    raise RuntimeError("TNM API unavailable")

def grid(res):
    w, s, e, n = transform_bounds("EPSG:4326", CRS, *BBOX)
    w, s, e, n = np.floor(w / 10) * 10, np.floor(s / 10) * 10, np.ceil(e / 10) * 10, np.ceil(n / 10) * 10
    return from_origin(w, n, res, res), int(round((n - s) / res)), int(round((e - w) / res))

def warp(srcs, dst, res, resampling):
    tr, h, w = grid(res)
    out = np.full((h, w), np.nan, np.float32)
    for src in srcs:
        with rasterio.open(src) as r:
            tmp = np.full((h, w), np.nan, np.float32)
            reproject(rasterio.band(r, 1), tmp, src_nodata=r.nodata, dst_transform=tr, dst_crs=CRS,
                      dst_nodata=np.nan, resampling=resampling, num_threads=8)
            out = np.where(np.isnan(out), tmp, out)
    prof = dict(driver="GTiff", height=h, width=w, count=1, dtype="float32", crs=CRS, transform=tr,
                nodata=-9999.0, compress="deflate", predictor=3, tiled=True, blockxsize=512, blockysize=512, BIGTIFF="IF_SAFER")
    with rasterio.open(dst, "w", **prof) as d:
        d.write(np.where(np.isnan(out), -9999.0, out), 1)
    print(dst.name, out.shape, f"{np.nanmin(out):.1f}–{np.nanmax(out):.1f} m", f"{np.isnan(out).mean()*100:.2f}% nodata")

lidar_urls = [u for u in tnm("Digital Elevation Model (DEM) 1 meter") if "NOAAMauiOahu_2020" in u]
lidar = [fetch(u, RAW / u.rsplit("/", 1)[1]) for u in lidar_urls]
print(len(lidar), "lidar tiles")
warp(lidar, DATA / "dem_lidar_1m.tif", 1, Resampling.bilinear)
for res in (2, 5, 10):
    warp([DATA / "dem_lidar_1m.tif"], DATA / f"dem_lidar_{res}m.tif", res, Resampling.average)

ned = fetch("https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/13/TIFF/historical/n22w158/USGS_13_n22w158_20130911.tif",
            RAW / "USGS_13_n22w158_20130911.tif")
warp([ned], DATA / "dem_ned_10m.tif", 10, Resampling.bilinear)
