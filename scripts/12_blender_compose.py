"""Draw the clock (HST and model hour), depth legend and gauge labels onto the Blender frames; encode MP4.

python 12_blender_compose.py FRAME_DIR OUT.mp4 LABEL
"""
import json, subprocess, sys
from pathlib import Path
import numpy as np, pandas as pd
from PIL import Image, ImageDraw, ImageFont

src, out, title = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
ov = json.load(open(src / "overlay.json"))
start = pd.Timestamp(ov["start_utc"])
ht, hq = np.array(ov["hyd_t"]), np.array(ov["hyd_q"])
font = lambda s: ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", s)
bold = lambda s: ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", s)
ramp = [(0, (142, 240, 255)), (1 / 3, (41, 182, 246)), (2 / 3, (21, 101, 192)), (1, (13, 42, 122))]

def colour(v):
    for (a, ca), (b, cb) in zip(ramp, ramp[1:]):
        if v <= b:
            t = (v - a) / (b - a)
            return tuple(int(ca[k] + t * (cb[k] - ca[k])) for k in range(3))
    return ramp[-1][1]

legend = Image.new("RGBA", (120, 250), (0, 0, 0, 0))
dl = ImageDraw.Draw(legend)
dl.text((0, 0), "Flood depth", font=font(15), fill="white")
x0, y0, bh = 8, 34, 180
for y in range(bh):
    dl.line([(x0, y0 + y), (x0 + 16, y0 + y)], fill=colour(1 - y / (bh - 1)))
for v in range(4):
    y = y0 + bh - 1 - v * (bh - 1) / 3
    dl.line([(x0 + 16, y), (x0 + 21, y)], fill="white")
    dl.text((x0 + 26, y - 8), f"{v} m", font=font(13), fill="white")

files = sorted(src.glob("f_*.png"))
tmp = src / "composed"; tmp.mkdir(exist_ok=True)
for f in files:
    k = str(int(f.stem.split("_")[1]))
    fr = ov["frames"].get(k)
    im = Image.open(f).convert("RGBA")
    d = ImageDraw.Draw(im)
    if fr:
        hrs = fr["hours"]
        hst = start + pd.Timedelta(hours=hrs) - pd.Timedelta(hours=10)
        lines = [f"{hst.day} {hst:%B %Y}   {hst:%H:%M} HST   ·   model hour {hrs:4.1f}",
                 f"Modelled flow at the canal: {np.interp(hrs, ht, hq):.0f} m³/s"]
        box = Image.new("RGBA", (470, 58), (0, 0, 0, 140)); im.alpha_composite(box, (12, 12))
        d.text((22, 18), lines[0], font=bold(15), fill="white")
        d.text((22, 40), lines[1], font=font(14), fill=(220, 228, 236))
        for name, (x, y) in fr["gauges"].items():
            left = name == "Waihi"
            d.text((x - 8 if left else x + 8, y - 18), name, font=font(13), fill="white", stroke_width=2,
                   stroke_fill=(0, 0, 0), anchor="ra" if left else "la")
    im.alpha_composite(legend, (im.width - 140, 120))
    d.text((im.width - 250, im.height - 22), "Rendered in Blender (Cycles)", font=font(11), fill=(160, 170, 180))
    im.convert("RGB").save(tmp / f.name)
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-framerate", "30", "-i", str(tmp / "f_%04d.png"),
                "-c:v", "libx264", "-crf", "22", "-preset", "slow", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out], check=True)
peak = max(ov["frames"], key=lambda k: np.interp(ov["frames"][k]["hours"], ht, hq))
Image.open(tmp / f"f_{int(peak):04d}.png").save(Path(out).with_suffix(".png"))
print("wrote", out, len(files), "frames")
