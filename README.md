# 2026 Mānoa Flood Model Results

The 23–24 March and 16 August 2026 storms in Mānoa Valley, Oʻahu, simulated with
[MRRpy](https://github.com/SauravBhattarai19/MRRpy) 1.1.1 on 1 m USGS 3DEP lidar terrain and NOAA MRMS radar
rain, and checked against USGS 5-minute discharge at five gauges. Every run was done on Google Colab.

**Project page:** https://karensylee.github.io/MRRpy-HI/ · [Open the notebook in Colab](https://colab.research.google.com/github/karensylee/MRRpy-HI/blob/main/notebooks/mrrpy_manoa_colab.ipynb)

## What is in it

| Path | Contents |
|---|---|
| `scripts/00_observations.py` | USGS 5-min discharge and NWS HADS gauge rain for 2026 |
| `scripts/01_terrain.py` | USGS 3DEP 1 m DEM (2023 QL1 lidar) → 1, 2, 5, 10 m grids; the 2013 USGS 10 m DEM for comparison |
| `scripts/01b_fill_dem.py` | fills the lidar gap along the Koʻolau crest with the 2013 DEM |
| `scripts/01c_ned_on_lidar_grid.py` | the 2013 DEM on the 2 m lidar grid, for the terrain comparison |
| `scripts/02_landcover_soil.py` | ESA WorldCover 2021 + SSURGO hydrologic soil groups → SCS curve numbers (TR-55, AMC II) |
| `scripts/03_rain_mrms.py` | NOAA MRMS Hawaiʻi rain from AWS: hourly MultiSensor QPE Pass 2 and 15-min radar-only |
| `scripts/03b_rain_adjust.py` | gauge-adjusted 15-min radar rain (one factor per storm from the in-valley gauge) |
| `scripts/04_run_models.py` | the MRRpy scenarios: rain source × antecedent moisture × routing scheme × flood-map method |
| `scripts/04b_flood_only.py` | redraws the flood maps of a routed run with another method or DEM |
| `scripts/05_figures.py` … `09_build_page.py` | figures, 3D renders, animations, the web map and the page |
| `notebooks/mrrpy_manoa_colab.ipynb` | the whole workflow as one Colab notebook |
| `data/obs/` | USGS 5-min discharge and hourly gauge rain used for checking and adjusting |
| `runs/` | each MRRpy run's hydrograph, virtual gauges, water balance and flood-map GeoTIFFs |

Large rasters and model outputs are not in git; the scripts download and rebuild them.

## Run it

Open `notebooks/mrrpy_manoa_colab.ipynb` in Colab, choose a GPU runtime with high RAM, run all cells.
Or, on any Linux machine with Python 3.10+:

```bash
pip install "MRRpy[notebook,usgs]==1.1.1" pyvista imageio-ffmpeg contextily
MRRpy install-sfincs                      # the 2D flood maps use SFINCS (built from source, GPL-3.0)
cd scripts
python 00_observations.py
python 03_rain_mrms.py && python 03b_rain_adjust.py
python 01_terrain.py && python 01b_fill_dem.py && python 01c_ned_on_lidar_grid.py && python 02_landcover_soil.py
python 04_run_models.py                   # all scenarios; or name the ones you want
python 05_figures.py && python 06_render3d.py 2026-08 && python 07_rain_animation.py 2026-08 && python 07_rain_animation.py 2026-03 && python 08_animations.py
python 09_build_page.py
```

The implicit diffusion-wave routing took 11–70 min per run on Colab CPUs; the kinematic wave on an NVIDIA L4 took
6 min. Each SFINCS flood map took 3–35 min on the CPU. The 13 runs were spread over four Colab VMs.

## Data and credits

- USGS 3D Elevation Program 1 m DEM (project HI_NOAAMauiOahu_2020_B20) and 1/3 arc-second DEM (2013).
- NOAA Multi-Radar/Multi-Sensor (MRMS) QPE, NOAA Open Data Dissemination (`s3://noaa-mrms-pds/HAWAII`).
- USGS Water Data continuous discharge; NWS HADS gauge data via the Iowa Environmental Mesonet.
- ESA WorldCover 10 m 2021 v200 (CC BY 4.0); USDA-NRCS SSURGO via Soil Data Access; City and County of Honolulu
  building footprints.
- MRRpy: Bhattarai, S., Pradhan, N. R., and Talchabhadel, R. (2026), version 1.1.1, MIT licence.
- SFINCS: Deltares, GPL-3.0, built from source by `MRRpy install-sfincs`.

Model results, not observations, and not a flood hazard map.
