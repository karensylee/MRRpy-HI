"""Blender (Cycles) render of a storm: lidar terrain with the modelled flood rising and draining, orbiting camera.

blender -b -P 11_blender_scene.py -- data/blender/2026-08.npz OUT_DIR START_H END_H [FRAMES] [SAMPLES]
Writes OUT_DIR/f_0001.png … and OUT_DIR/overlay.json (clock and gauge screen positions per frame).
"""
import json, math, sys
import numpy as np
import bpy
from bpy_extras.object_utils import world_to_camera_view

argv = sys.argv[sys.argv.index("--") + 1:]
npz, out_dir, h0, h1 = argv[0], argv[1], float(argv[2]), float(argv[3])
N = int(argv[4]) if len(argv) > 4 else 540
SAMPLES = int(argv[5]) if len(argv) > 5 else 48
EXAG, W, H = 1.2, 1280, 720

D = np.load(npz)
terrain = D["terrain"].astype(np.float32)
depth = D["depth"]
times = D["times_s"]
cell = float(D["cell"])
ny, nx = terrain.shape
gauges = json.loads(str(D["gauges"]))
ox, oy = D["origin"]
cx0, cy0 = ox + nx * cell / 2, oy - ny * cell / 2

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

def grid(name, nrows, ncols, z, x_off=0.0, y_off=0.0):
    """Mesh grid with vertex (i, j) at x = j*cell, y = -i*cell (relative), z given (nrows, ncols)."""
    jj, ii = np.meshgrid(np.arange(ncols), np.arange(nrows))
    co = np.column_stack([(jj.ravel() * cell + x_off), (-ii.ravel() * cell + y_off), z.ravel()]).astype(np.float32)
    q = (ii[:-1, :-1] * ncols + jj[:-1, :-1]).ravel()
    faces = np.column_stack([q, q + 1, q + ncols + 1, q + ncols]).astype(np.int32)
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(co)); me.vertices.foreach_set("co", co.ravel())
    me.loops.add(faces.size); me.loops.foreach_set("vertex_index", faces.ravel())
    me.polygons.add(len(faces))
    me.polygons.foreach_set("loop_start", np.arange(0, faces.size, 4, dtype=np.int32))
    me.update(calc_edges=True); me.validate(clean_customdata=False)
    me.polygons.foreach_set("use_smooth", np.ones(len(faces), bool))
    ob = bpy.data.objects.new(name, me); scene.collection.objects.link(ob)
    return ob, me

# terrain, centred on the scene origin
x_left, y_top = -nx * cell / 2, ny * cell / 2
ter, tme = grid("terrain", ny, nx, terrain * EXAG, x_left, y_top)
att = tme.attributes.new("elev", "FLOAT", "POINT"); att.data.foreach_set("value", terrain.ravel())

# water, only over the cells that are ever wet
wet_any = np.isfinite(depth).any(axis=0)
ri, rj = np.where(wet_any)
i0, i1, j0, j1 = ri.min(), ri.max() + 1, rj.min(), rj.max() + 1
tw = terrain[i0:i1, j0:j1]
dep = depth[:, i0:i1, j0:j1]
wat, wme = grid("water", i1 - i0, j1 - j0, tw * EXAG - 3, x_left + j0 * cell, y_top - i0 * cell)
watt = wme.attributes.new("depth", "FLOAT", "POINT")

def shader(name, build):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial"); bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs[0], out.inputs[0]); build(nt, bsdf); return m

def ramp(nt, attr, lo, hi, stops):
    a = nt.nodes.new("ShaderNodeAttribute"); a.attribute_name = attr
    mr = nt.nodes.new("ShaderNodeMapRange"); mr.inputs[1].default_value, mr.inputs[2].default_value = lo, hi
    cr = nt.nodes.new("ShaderNodeValToRGB")
    els = cr.color_ramp.elements
    while len(els) < len(stops): els.new(0.5)
    for el, (pos, hexc) in zip(els, stops):
        el.position = pos
        rgb = [int(hexc[k:k + 2], 16) / 255 for k in (1, 3, 5)]
        el.color = [c ** 2.2 for c in rgb] + [1]
    nt.links.new(a.outputs["Fac"], mr.inputs[0]); nt.links.new(mr.outputs[0], cr.inputs[0]); return cr

def land(nt, bsdf):
    cr = ramp(nt, "elev", 0, 600, [(0, "#3b4a3a"), (0.12, "#5d7a4f"), (0.3, "#8c9a5e"), (0.55, "#b8a77a"), (0.8, "#ddd2b8"), (1, "#ffffff")])
    nt.links.new(cr.outputs[0], bsdf.inputs["Base Color"]); bsdf.inputs["Roughness"].default_value = 0.9

def water(nt, bsdf):
    cr = ramp(nt, "depth", 0, 3, [(0, "#8ef0ff"), (0.33, "#29b6f6"), (0.66, "#1565c0"), (1, "#0d2a7a")])
    nt.links.new(cr.outputs[0], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.06
    bsdf.inputs["Coat Weight"].default_value = 0.6

ter.data.materials.append(shader("land", land))
wat.data.materials.append(shader("water", water))

# gauges: small glowing markers
mk = bpy.data.materials.new("marker"); mk.use_nodes = True
nt = mk.node_tree; nt.nodes.clear()
em = nt.nodes.new("ShaderNodeEmission"); em.inputs[0].default_value = (1.0, 0.65, 0.15, 1); em.inputs[1].default_value = 4
o = nt.nodes.new("ShaderNodeOutputMaterial"); nt.links.new(em.outputs[0], o.inputs[0])
gpos = {}
for name, (gx, gy, gz) in gauges.items():
    p = (gx - cx0, gy - cy0, gz * EXAG + 8)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=16, location=p, segments=16, ring_count=8)
    bpy.context.object.data.materials.append(mk); gpos[name] = p

# light: sun, black sky seen by the camera, soft grey fill for everything else
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN")); scene.collection.objects.link(sun)
sun.data.energy = 4.0; sun.data.angle = math.radians(2)
sun.rotation_euler = (math.radians(50), 0, math.radians(-35))
world = bpy.data.worlds.new("world"); scene.world = world; world.use_nodes = True
wn = world.node_tree; wn.nodes.clear()
lp = wn.nodes.new("ShaderNodeLightPath"); mix = wn.nodes.new("ShaderNodeMixShader")
fill = wn.nodes.new("ShaderNodeBackground"); fill.inputs[0].default_value = (0.55, 0.62, 0.75, 1); fill.inputs[1].default_value = 0.35
black = wn.nodes.new("ShaderNodeBackground"); black.inputs[0].default_value = (0, 0, 0, 1)
wo = wn.nodes.new("ShaderNodeOutputWorld")
wn.links.new(lp.outputs["Is Camera Ray"], mix.inputs[0]); wn.links.new(fill.outputs[0], mix.inputs[1])
wn.links.new(black.outputs[0], mix.inputs[2]); wn.links.new(mix.outputs[0], wo.inputs[0])

# camera orbit, as in the banner
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); scene.collection.objects.link(cam)
cam.data.lens = 30; cam.data.clip_end = 60000; scene.camera = cam
target = bpy.data.objects.new("target", None); scene.collection.objects.link(target)
ext_y = ny * cell
target.location = (0, -0.12 * ext_y, 40)
tc = cam.constraints.new("TRACK_TO"); tc.target = target; tc.track_axis = "TRACK_NEGATIVE_Z"; tc.up_axis = "UP_Y"
R = 0.82 * max(nx, ny) * cell

r = scene.render
r.engine = "CYCLES"; r.resolution_x, r.resolution_y = W, H; r.resolution_percentage = 100
r.image_settings.file_format = "PNG"; r.filepath = f"{out_dir}/f_"; r.use_persistent_data = True
scene.frame_start, scene.frame_end = 1, N
cy = scene.cycles
cy.samples = SAMPLES; cy.use_denoising = True; cy.max_bounces = 4
prefs = bpy.context.preferences.addons["cycles"].preferences
for kind in ("OPTIX", "CUDA"):
    try:
        prefs.compute_device_type = kind; prefs.get_devices()
        if any(d.type == kind for d in prefs.devices):
            for d in prefs.devices: d.use = d.type == kind
            cy.device = "GPU"; print("Cycles device:", kind); break
    except Exception as ex:
        print(kind, ex)

overlay = {"start_utc": str(D["start_utc"]), "hyd_t": D["hyd_t"].tolist(), "hyd_q": D["hyd_q"].tolist(), "frames": {}}

def update(scene, *_):
    f = scene.frame_current
    a = (f - 1) / max(N - 1, 1)
    hrs = h0 + a * (h1 - h0)
    t = hrs * 3600
    k = int(np.clip(np.searchsorted(times, t) - 1, 0, len(times) - 2))
    w = float(np.clip((t - times[k]) / (times[k + 1] - times[k]), 0, 1))
    d0, d1 = dep[k].astype(np.float32), dep[k + 1].astype(np.float32)
    d = np.where(np.isnan(d0) & np.isnan(d1), np.nan, (1 - w) * np.nan_to_num(d0) + w * np.nan_to_num(d1))
    wet = np.nan_to_num(d) > 0.05
    z = np.where(wet, (tw + d) * EXAG + 0.6, tw * EXAG - 3)
    co = np.empty(z.size * 3, np.float32); wme.vertices.foreach_get("co", co)
    co[2::3] = z.ravel(); wme.vertices.foreach_set("co", co)
    watt.data.foreach_set("value", np.nan_to_num(d).ravel().astype(np.float32))
    wme.update()
    th = math.radians(-150 + a * 110)
    cam.location = (R * math.cos(th), -0.12 * ext_y + R * math.sin(th), R * 0.5 + 300)
    bpy.context.view_layer.update()
    pts = {}
    for name, p in gpos.items():
        v = world_to_camera_view(scene, cam, __import__("mathutils").Vector(p))
        if v.z > 0 and 0 <= v.x <= 1 and 0 <= v.y <= 1:
            pts[name] = (v.x * W, (1 - v.y) * H)
    overlay["frames"][f] = {"hours": hrs, "gauges": pts}

bpy.app.handlers.frame_change_pre.append(update)
scene.frame_set(1)
bpy.ops.render.render(animation=True)
json.dump(overlay, open(f"{out_dir}/overlay.json", "w"))
print("render done")
