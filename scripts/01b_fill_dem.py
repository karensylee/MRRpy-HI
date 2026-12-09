"""Fill the 2023 lidar gap along the Koʻolau crest with the 2013 USGS 10 m DEM → dem_{res}m.tif."""
import numpy as np, rasterio
from rasterio.warp import reproject, Resampling
from common import DATA

with rasterio.open(DATA / "dem_ned_10m.tif") as n:
    ned, ned_tr, crs = n.read(1), n.transform, n.crs
for res in (1, 2, 5, 10):
    with rasterio.open(DATA / f"dem_lidar_{res}m.tif") as r:
        z, prof = r.read(1), r.profile
    fill = np.full_like(z, -9999.0)
    reproject(ned, fill, src_transform=ned_tr, src_crs=crs, dst_transform=prof["transform"], dst_crs=crs,
              resampling=Resampling.bilinear, src_nodata=-9999.0, dst_nodata=-9999.0, num_threads=8)
    gap = (z == -9999.0) & (fill > 0.5)
    z = np.where(gap, fill, z)
    src = np.where(z == -9999.0, 0, np.where(gap, 2, 1)).astype("uint8")
    with rasterio.open(DATA / f"dem_{res}m.tif", "w", **prof) as d:
        d.write(z, 1)
    if res == 10:
        with rasterio.open(DATA / "dem_source_10m.tif", "w", **dict(prof, dtype="uint8", nodata=0, predictor=1)) as d:
            d.write(src, 1)
    print(f"dem_{res}m.tif: {gap.mean()*100:.1f}% filled from NED")
