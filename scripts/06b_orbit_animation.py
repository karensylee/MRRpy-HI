"""Banner video: orbiting 3D view of lower Mānoa while the August flood rises and drains.

python 06b_orbit_animation.py [RUN] [START_H] [END_H]
"""
import os, subprocess, sys, time
import numpy as np, pandas as pd, rasterio, pyvista as pv
from rasterio.windows import from_bounds
from pyproj import Transformer
from matplotlib.colors import LinearSegmentedColormap
from common import DATA, RUNS, FIG, FLOOD_BOX, CRS, GAUGES, EVENTS

if not os.environ.get("DISPLAY"):
    subprocess.Popen(["Xvfb", ":99", "-screen", "0", "1920x1080x24"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    os.environ["DISPLAY"] = ":99"; time.sleep(2)
pv.OFF_SCREEN = True

run = sys.argv[1] if len(sys.argv) > 1 else "ev08_mrms_iii"
h0, h1 = (float(sys.argv[2]), float(sys.argv[3])) if len(sys.argv) > 3 else (12.0, 30.0)
EXAG, STEP, FPS, N = 1.2, 2, 30, 540
W, H = 1280, 720
t_start = pd.Timestamp(EVENTS["2026-08"]["start"])

# terrain
w, s, e, n = FLOOD_BOX
tf = Transformer.from_crs("EPSG:4326", CRS, always_xy=True)
x0, y0 = tf.transform(w - 0.012, s - 0.004)
x1, y1 = tf.transform(e + 0.016, n + 0.030)
with rasterio.open(DATA / f"dem_{STEP}m.tif") as r:
    win = from_bounds(x0, y0, x1, y1, r.transform).round_offsets().round_lengths()
    z = r.read(1, window=win, masked=True).filled(np.nan)
    tr = r.window_transform(win)
z = np.where(np.isnan(z) | (z < -100), 0, z).astype(np.float32)
ny, nx = z.shape
xs = tr.c + (np.arange(nx) + 0.5) * tr.a
ys = tr.f + (np.arange(ny) + 0.5) * tr.e
cx0, cy0 = xs.mean(), ys.mean()
X, Y = np.meshgrid(xs - cx0, ys - cy0)
ground = pv.StructuredGrid(X, Y, z * EXAG)
ground["elev"] = z.ravel(order="F")

# flood frames (2 m grid of the 2D model), placed on the terrain grid
fm = np.load(RUNS / run / "inundation" / "flood_model.npz")
import json
meta = json.loads(str(fm["meta_json"]))
ftr = meta["transform"]
rows, cols, times = fm["rows"], fm["cols"], fm["times_s"]
frames = fm["frames"]
fx = ftr[2] + (cols + 0.5) * ftr[0]
fy = ftr[5] + (rows + 0.5) * ftr[4]
ti = np.round((fy - (tr.f + 0.5 * tr.e)) / tr.e).astype(int)
tj = np.round((fx - (tr.c + 0.5 * tr.a)) / tr.a).astype(int)
ok = (ti >= 0) & (ti < ny) & (tj >= 0) & (tj < nx)
ti, tj, frames = ti[ok], tj[ok], frames[:, ok]

wi0, wi1, wj0, wj1 = ti.min(), ti.max() + 1, tj.min(), tj.max() + 1
WX, WY, WZ = X[wi0:wi1, wj0:wj1], Y[wi0:wi1, wj0:wj1], z[wi0:wi1, wj0:wj1]
water = pv.StructuredGrid(WX, WY, WZ * EXAG)
li, lj = ti - wi0, tj - wj0
blank = np.full(WZ.shape, np.nan, np.float32)

def depth_at(hours):
    t = hours * 3600.0
    k = int(np.clip(np.searchsorted(times, t) - 1, 0, len(times) - 2))
    a = float(np.clip((t - times[k]) / (times[k + 1] - times[k]), 0, 1))
    d = (1 - a) * frames[k].astype(np.float32) + a * frames[k + 1].astype(np.float32)
    g = blank.copy(); g[li, lj] = d
    return g

def set_water(hours):
    d = depth_at(hours)
    wet = np.nan_to_num(d) > 0.05
    zz = WZ + np.where(wet, d, 0)
    pts = water.points.copy(); pts[:, 2] = (zz * EXAG + np.where(wet, 1.5, -3.0)).ravel(order="F")
    water.points = pts
    water["depth"] = np.where(wet, d, np.nan).ravel(order="F")

hyd = pd.read_csv(RUNS / run / "hydrograph.csv")
q_at = lambda hours: float(np.interp(hours, hyd.time_hr, hyd.Q_m3s))

LAND = LinearSegmentedColormap.from_list("land", ["#3b4a3a", "#5d7a4f", "#8c9a5e", "#b8a77a", "#ddd2b8", "#ffffff"])
WATER = LinearSegmentedColormap.from_list("water", ["#8ef0ff", "#29b6f6", "#1565c0", "#0d2a7a"])

p = pv.Plotter(off_screen=True, window_size=(W, H), lighting="three lights")
p.set_background("black")
p.add_mesh(ground, scalars="elev", cmap=LAND, clim=(0, 600), show_scalar_bar=False, smooth_shading=True,
           ambient=0.25, diffuse=0.8, specular=0.05)
set_water(h0)
p.add_mesh(water, scalars="depth", cmap=WATER, clim=(0, 3), nan_opacity=0.0, opacity=0.97, smooth_shading=True,
           specular=0.6, specular_power=40, show_scalar_bar=False)
p.add_scalar_bar(title="", n_labels=4, fmt="%.0f", color="white", vertical=True, position_x=0.915,
                 position_y=0.52, height=0.36, width=0.03, label_font_size=13)
p.add_text("Flood depth (m)", position=(W - 175, int(H * 0.935)), font_size=11, color="white")

# gauges: small markers on the ground, small labels
interp = lambda lon, lat: tf.transform(lon, lat)
names = {"16238500": "Waihi", "16240500": "Waiakeakua", "16241600": "Woodlawn", "16242500": "Kānewai",
         "16244000": "Pūkele", "16247100": "Canal"}
nudge = {"16238500": (-110, 0), "16240500": (110, 0)}
mk, lab_pts, labs = [], [], []
for site, name in names.items():
    _, la, lo, _ = GAUGES[site]
    gx, gy = interp(lo, la)
    i = int(np.clip(round((gy - ys[0]) / tr.e), 0, ny - 1)); j = int(np.clip(round((gx - xs[0]) / tr.a), 0, nx - 1))
    zz = z[i, j] * EXAG + 6
    mk.append((gx - cx0, gy - cy0, zz))
    dx, dy = nudge.get(site, (0, 0))
    lab_pts.append((gx - cx0 + dx, gy - cy0 + dy, zz + 25)); labs.append(name)
p.add_points(np.array(mk), color="#ffd166", point_size=9, render_points_as_spheres=True)
p.add_point_labels(np.array(lab_pts), labs, font_size=11, text_color="white", shape=None, show_points=False,
                   always_visible=True, font_family="arial")

clock = p.add_text("", position="lower_left", font_size=11, color="white", shadow=True)
cx, cy = 0.0, -0.12 * (Y.max() - Y.min())
R = 0.82 * max(X.max() - X.min(), Y.max() - Y.min())
def cam(theta, elev=0.5):
    return [(cx + R * np.cos(theta), cy + R * np.sin(theta), R * elev + 300), (cx, cy, 40), (0, 0, 1)]

out = FIG / "orbit_flood_08.mp4"
p.open_movie(str(out), framerate=FPS, quality=8)
for k, (th, hrs) in enumerate(zip(np.linspace(np.deg2rad(-150), np.deg2rad(-40), N), np.linspace(h0, h1, N))):
    set_water(hrs)
    hst = t_start + pd.Timedelta(hours=hrs) - pd.Timedelta(hours=10)
    clock.SetText(0, f"{hst:%d %b %Y  %H:%M} HST\nModelled flow at the canal: {q_at(hrs):.0f} m³/s")
    p.camera_position = cam(th)
    p.write_frame()
    if k % 60 == 0:
        print(k, f"{hrs:.1f} h", flush=True)
p.camera_position = cam(np.deg2rad(-110)); set_water(15.8)
hst = t_start + pd.Timedelta(hours=15.8) - pd.Timedelta(hours=10)
clock.SetText(0, f"{hst:%d %b %Y  %H:%M} HST\nModelled flow at the canal: {q_at(15.8):.0f} m³/s")
p.render()
p.screenshot(str(FIG / "orbit_flood_08.png"))
p.close()
print("wrote", out)
