"""The 2013 USGS 10 m DEM resampled (bilinear) onto the 2 m lidar grid, so a flood map on it differs from
the lidar one only in the terrain, not in the grid or the SFINCS cells."""
import numpy as np, rasterio
from rasterio.warp import reproject, Resampling
from common import DATA

with rasterio.open(DATA / "dem_2m.tif") as r:
    prof = r.profile
z = np.full((prof["height"], prof["width"]), -9999.0, np.float32)
with rasterio.open(DATA / "dem_ned_10m.tif") as n:
    reproject(rasterio.band(n, 1), z, dst_transform=prof["transform"], dst_crs=prof["crs"],
              resampling=Resampling.bilinear, dst_nodata=-9999.0, num_threads=8)
with rasterio.open(DATA / "dem_ned_on2m.tif", "w", **prof) as d:
    d.write(z, 1)
print("dem_ned_on2m.tif", z.shape)
