"""3D renders of the lidar terrain with MRRpy's peak flood depth: a still and an orbit video.

python 06_render3d.py RUN_NAME
"""
import sys
import numpy as np, rasterio, pyvista as pv, imageio.v2 as imageio
from rasterio.warp import reproject, Resampling
from rasterio.windows import from_bounds
from pyproj import Transformer
from common import DATA, RUNS, FIG, FLOOD_BOX, CRS, EVENTS, chosen_runs

import os, subprocess, time
if not os.environ.get("DISPLAY"):
    subprocess.Popen(["Xvfb", ":99", "-screen", "0", "1920x1080x24"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    os.environ["DISPLAY"] = ":99"; time.sleep(2)
pv.OFF_SCREEN = True
key = sys.argv[1] if len(sys.argv) > 1 else "2026-03"
run = chosen_runs()[key]
tag = key[-2:]
depth_tif = RUNS / run / "inundation" / "flood_depth_max.tif"
STEP = 2   # metres per vertex

w, s, e, n = FLOOD_BOX
tf = Transformer.from_crs("EPSG:4326", CRS, always_xy=True)
x0, y0 = tf.transform(w - 0.012, s - 0.004)
x1, y1 = tf.transform(e + 0.010, n + 0.030)          # include the valley walls and upper Mānoa

with rasterio.open(DATA / f"dem_{STEP}m.tif") as r:
    win = from_bounds(x0, y0, x1, y1, r.transform).round_offsets().round_lengths()
    z = r.read(1, window=win, masked=True).filled(np.nan)
    tr = r.window_transform(win)
z = np.where(np.isnan(z), 0, z)
d = np.zeros_like(z)
with rasterio.open(depth_tif) as r:
    reproject(rasterio.band(r, 1), d, dst_transform=tr, dst_crs=CRS, resampling=Resampling.bilinear,
              src_nodata=r.nodata, dst_nodata=0)
d = np.nan_to_num(d, nan=0.0)

ny, nx = z.shape
xs = tr.c + (np.arange(nx) + 0.5) * tr.a
ys = tr.f + (np.arange(ny) + 0.5) * tr.e
X, Y = np.meshgrid(xs - xs.mean(), ys - ys.mean())
EXAG = 1.6

ground = pv.StructuredGrid(X, Y, z * EXAG)
ground["elev"] = z.ravel(order="F")
ls = np.gradient(z, STEP)
shade = np.clip(0.55 + 0.45 * (-ls[1] * 0.6 + ls[0] * 0.6) / np.sqrt(1 + ls[0] ** 2 + ls[1] ** 2), 0, 1)
ground["shade"] = shade.ravel(order="F")

wet = d > 0.05
water = pv.StructuredGrid(X, Y, (z + d) * EXAG + 0.8)
water["depth"] = np.where(wet, d, np.nan).ravel(order="F")
water = water.threshold(0.05, scalars="depth")

from matplotlib.colors import LinearSegmentedColormap
LAND = LinearSegmentedColormap.from_list("land", ["#3b4a3a", "#5d7a4f", "#8c9a5e", "#b8a77a", "#ddd2b8", "#ffffff"])
WATER = LinearSegmentedColormap.from_list("water", ["#8ef0ff", "#29b6f6", "#1565c0", "#0d2a7a"])

def scene(off_screen=True, size=(1920, 1080)):
    p = pv.Plotter(off_screen=off_screen, window_size=size, lighting="three lights")
    p.set_background("#0b1020", top="#1d2b4a")
    p.add_mesh(ground, scalars="elev", cmap=LAND, clim=(0, 600), show_scalar_bar=False,
               smooth_shading=True, ambient=0.25, diffuse=0.8, specular=0.05)
    p.add_mesh(water, scalars="depth", cmap=WATER, clim=(0, 3), opacity=0.97, smooth_shading=True,
               specular=0.6, specular_power=40,
               scalar_bar_args=dict(title="Peak flood depth (m)", color="white", vertical=True,
                                    position_x=0.84, position_y=0.25, height=0.5, width=0.05, title_font_size=18, label_font_size=14))
    return p

cx, cy = 0.0, -0.15 * (Y.max() - Y.min())
R = 0.95 * max(X.max() - X.min(), Y.max() - Y.min())
def cam(theta, elev=0.55):
    return [(cx + R * np.cos(theta), cy + R * np.sin(theta), R * elev + 300), (cx, cy, 40), (0, 0, 1)]

p = scene()
p.camera_position = cam(np.deg2rad(-110))
p.screenshot(str(FIG / f"render3d_{tag}.png"))
p.close()

p = scene(size=(1280, 720))
p.open_movie(str(FIG / f"orbit_{tag}.mp4"), framerate=30, quality=8)
for th in np.linspace(np.deg2rad(-150), np.deg2rad(-30), 240):
    p.camera_position = cam(th, 0.5)
    p.write_frame()
p.close()
frames = imageio.mimread(str(FIG / f"orbit_{tag}.mp4"), memtest=False)[::3]
imageio.mimsave(str(FIG / f"orbit_{tag}.gif"), [f[::2, ::2] for f in frames], duration=0.1, loop=0)
print("wrote", FIG / f"render3d_{tag}.png", FIG / f"orbit_{tag}.mp4")
