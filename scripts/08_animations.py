"""MRRpy's own animations and field maps for the page.

python 08_animations.py
"""
import shutil
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from MRRpy import animate_inundation, animate_fields, plot_field, plot_inundation
from common import RUNS, FIG, FLOOD_BOX, chosen_runs

def done(name):
    return (RUNS / name / "DONE").exists()

for ev, run in chosen_runs().items():
    key = ev[-2:]
    if not (RUNS / run / "inundation" / "flood_model.npz").exists():
        print("skip", run, "(flood data not on this machine)"); continue
    out = str(RUNS / run) + "/"
    for ext in ("gif", "mp4"):
        try:
            animate_inundation(out, out_path=str(FIG / f"flood_{key}.{ext}"), fps=8, dpi=110, max_frames=150)
        except Exception as e:
            print("animate_inundation", run, ext, e)
    for name, fn in ((f"mrrpy_flood_peak_{key}.png", lambda ax: plot_inundation(out, ax=ax, area=FLOOD_BOX)),
                     (f"network_peak_q_{key}.png", lambda ax: plot_field(out, "discharge", ax=ax))):
        try:
            fig, ax = plt.subplots(figsize=(9, 9)); fn(ax)
            fig.savefig(FIG / name, dpi=150, bbox_inches="tight"); plt.close(fig)
        except Exception as e:
            print(name, e)

if done("whole_ev08") and not (FIG / "whole_valley_08.mp4").exists():
    out = str(RUNS / "whole_ev08") + "/"
    for ext in ("gif", "mp4"):
        try:
            animate_fields(out, ["depth", "discharge"], out_path=str(FIG / f"whole_valley_08.{ext}"), fps=10, dpi=90)
        except Exception as e:
            print("animate_fields", ext, e)
    fig, ax = plt.subplots(figsize=(9, 9))
    plot_field(out, "depth", ax=ax)
    fig.savefig(FIG / "whole_valley_peak_depth_08.png", dpi=150, bbox_inches="tight"); plt.close(fig)

for p in RUNS.glob("*/inundation/flood_animation.gif"):
    shutil.copy(p, FIG / f"mrrpy_default_{p.parts[-3]}.gif")
print("animations done")
