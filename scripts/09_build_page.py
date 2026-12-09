"""Build docs/index.html (GitHub Pages) from docs/assets/summary.json and the rendered assets."""
import json, html
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / "docs"
A = DOCS / "assets"
S = json.loads((A / "summary.json").read_text())
EV = {"2026-03": "23–24 March 2026", "2026-08": "16 August 2026"}
NAMES = {"16238500": "Waihi", "16240500": "Waiakeakua", "16241600": "Mānoa at Woodlawn", "16244000": "Pūkele",
         "16247100": "Mānoa–Pālolo canal"}

def has(p):
    return (A / p).exists()

def fmt(x, nd=0, unit=""):
    if x is None:
        return "–"
    return f"{x:,.{nd}f}{unit}"

def media(stem, alt, caption, controls=True):
    if has(f"{stem}.mp4"):
        poster = f' poster="assets/{stem}.png"' if has(f"{stem}.png") else ""
        ctl = " controls" if controls else ""
        el = f'<video src="assets/{stem}.mp4"{poster} autoplay muted loop playsinline{ctl} aria-label="{html.escape(alt)}"></video>'
    elif has(f"{stem}.gif"):
        el = f'<img src="assets/{stem}.gif" alt="{html.escape(alt)}" loading="lazy">'
    elif has(f"{stem}.png"):
        el = f'<img src="assets/{stem}.png" alt="{html.escape(alt)}" loading="lazy">'
    else:
        return ""
    return f'<figure>{el}<figcaption>{caption}</figcaption></figure>'

def img(name, alt, caption, cls=""):
    if not has(name):
        return ""
    return f'<figure class="{cls}"><a href="assets/{name}"><img src="assets/{name}" alt="{html.escape(alt)}" loading="lazy" decoding="async"></a><figcaption>{caption}</figcaption></figure>'

def peak_table():
    rows = []
    for key, label in EV.items():
        sites = S.get(key, {}).get("sites", {})
        product = "Radar, gauge-adjusted" if "_adj_" in S.get("chosen_runs", {}).get(key, "") else "Radar as-is"
        for site, runs in sites.items():
            for amc, m in runs.items():
                if not amc.startswith(product):
                    continue
                ratio = (m["sim_peak_m3s"] / m["obs_peak_m3s"]) if m.get("obs_peak_m3s") else None
                rows.append(f"<tr><td>{label.replace(' 2026', '')}</td><td>{NAMES.get(site, site)}<span class='muted'> · {site}</span></td>"
                            f"<td>{amc.replace('Radar, gauge-adjusted 15-min', 'adjusted radar').replace('Radar as-is', 'radar as-is')}</td><td class='num'>{fmt(m.get('obs_peak_m3s'), 0)}</td><td class='num'>{fmt(m['sim_peak_m3s'], 0)}</td>"
                            f"<td class='num'>{fmt(ratio, 2)}</td><td class='num'>{fmt(m.get('peak_lag_min'), 0)}</td><td class='num'>{fmt(m.get('nse'), 2)}</td></tr>")
    if not rows:
        return ""
    return ("<div class='tablewrap'><table><thead><tr><th>Storm</th><th>Gauge</th><th>Rain, soil wetness</th><th>Observed peak, m³/s</th>"
            "<th>MRRpy peak, m³/s</th><th>Ratio</th><th>Timing, min</th><th>NSE</th></tr></thead><tbody>"
            + "".join(rows) + "</tbody></table></div>")

def stats():
    tiles = []
    b = S.get("basin", {})
    if b:
        tiles.append((fmt(b.get("area_km2"), 1, " km²"), "basin above the Mānoa–Pālolo canal gauge"))
    for key in EV:
        e = S.get(key, {})
        if e.get("basin_rain_mm") is not None:
            tiles.append((fmt(e["basin_rain_mm"], 0, " mm"), f"basin-mean radar rain, {EV[key]}"))
    for key in EV:
        f = S.get(key, {}).get("flood")
        if f:
            tiles.append((f"{f['buildings_touched']:,}", f"buildings reached by ≥ 15 cm of modelled water, {EV[key]}"))
    if S.get("runtime_s"):
        tiles.append((f"{len(S['runtime_s'])}", "MRRpy runs on Google Colab"))
    return "".join(f"<div class='stat'><div class='v'>{v}</div><div class='l'>{l}</div></div>" for v, l in tiles[:6])

def adj_phrase():
    parts = []
    for key, label in EV.items():
        a = S.get(key, {}).get("adjust")
        if a:
            parts.append(f"{a['mrms_mm'] / a['gauge_mm'] * 100:.0f}% of the rain the {('Lyon Arboretum' if a['gauge'] == 'MNLH1' else 'Pālolo Fire Station')} gauge measured in {label.split()[-2]}")
    return " and ".join(parts) or "part of the rain the gauges measured"
adj_text = adj_phrase()

layers = json.loads((A / "web" / "layers.json").read_text()) if has("web/layers.json") else {}

page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Mānoa Flood Lab · MRRpy on lidar terrain and radar rain</title>
<meta name="description" content="Distributed rainfall–runoff and 2D flood simulations of the March and August 2026 storms in Mānoa Valley, Oʻahu, with MRRpy, 1 m lidar and NOAA MRMS radar rain.">
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<link rel="stylesheet" href="style.css">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 32 32%22%3E%3Cpath d=%22M16 3C16 3 6 15 6 21a10 10 0 0 0 20 0C26 15 16 3 16 3z%22 fill=%22%231d6fb8%22/%3E%3C/svg%3E">
</head>
<body>
<header class="hero">
  <div class="hero-media">{media("orbit_08", "Orbiting 3D view of lower Mānoa Valley with the modelled peak flood depth", "", controls=False)}</div>
  <div class="hero-text">
    <p class="kicker">Mānoa Valley, Oʻahu · March and August 2026 storms</p>
    <h1>Mānoa Flood Lab</h1>
    <p class="lede">Rain from NOAA radar, terrain from 1 m lidar, and the open-source <a href="https://github.com/SauravBhattarai19/MRRpy">MRRpy</a> model:
    how the two biggest storms of 2026 moved through Mānoa and Pālolo streams and spread over the streets of Mōʻiliʻili, checked against USGS gauges every five minutes.</p>
    <nav class="toc"><a href="#storms">Storms</a><a href="#model">Model</a><a href="#hydrographs">Hydrographs</a><a href="#map">Flood map</a><a href="#terrain">Terrain</a><a href="#sensitivity">What matters</a><a href="#reproduce">Reproduce</a></nav>
  </div>
</header>

<main>
<section class="stats">{stats()}</section>

<section id="storms">
  <h2>Two storms, seen by radar</h2>
  <p>Woodlawn Drive gauge (USGS 16241600) recorded its highest flows of 2026 on the afternoon of 23 March and the morning of 16 August.
  In March the Lyon Arboretum rain gauge was offline and the Pālolo gauge stopped reporting at the storm's peak, so the rain that fell on the valley is known only from radar.
  The model runs on NOAA's MRMS rain (about 1 km) in two versions: as published (hourly, gauge-corrected Pass 2), and adjusted to the valley's own gauge, because the radar caught only {adj_text}.</p>
  <div class="grid2">
  {media("rain_2026-03", "Radar rain over Oʻahu during the March 2026 storm with USGS hydrographs", "23–24 March 2026. NOAA MRMS radar-only rain every 15 minutes (left) and USGS 5-minute discharge at five gauges (right). Times in HST.")}
  {media("rain_2026-08", "Radar rain over Oʻahu during the August 2026 storm with USGS hydrographs", "16 August 2026. Same layout. Lyon Arboretum logged 66 mm in one hour at the storm's peak.")}
  </div>
  {img("fig_rain_totals.png", "Storm-total radar rain over Oʻahu and radar versus gauge scatter", "Storm totals from MRMS MultiSensor QPE (Pass 2), with the Mānoa–Pālolo basin outlined, and hourly radar pixels against the NWS HADS gauges that reported.", "wide")}
</section>

<section id="model">
  <h2>The model</h2>
  <p>MRRpy traces the drainage network on the DEM, turns rain into runoff cell by cell, and routes it through every 10 m cell and channel to the canal gauge at Mōʻiliʻili, recording flow at each USGS gauge on the way.
  Below Woodlawn Drive the routed flows feed a 2D local-inertial flood simulation on the 2 m lidar surface, where water can leave the channel, pond behind obstructions and run down streets.
  No parameter was tuned to the observed flows.</p>
  <ul class="facts">
    <li><b>Terrain:</b> USGS 3DEP 1 m DEM from the 2023 QL1 lidar (HI_NOAAMauiOahu_2020_B20), averaged to 10 m for routing and 2 m for flood maps. The lidar does not reach the Koʻolau crest; that strip is filled from the 2013 USGS 10 m DEM.</li>
    <li><b>Rain:</b> NOAA MRMS Hawaiʻi MultiSensor QPE Pass 2, read by MRRpy's <code>gridded</code> method. As published (hourly), and gauge-adjusted: each hour split into 15-minute steps with the radar's own 15-minute pattern, then scaled by one factor per storm, the in-valley gauge total over the radar total at that gauge.</li>
    <li><b>Runoff:</b> SCS curve numbers from ESA WorldCover 2021 and SSURGO hydrologic soil groups (TR-55 table), at normal (AMC II) and wet (AMC III) antecedent conditions.</li>
    <li><b>Routing:</b> semi-implicit diffusion wave, Manning's n from land cover, channels where the drainage area passes 0.25 km².</li>
    <li><b>Flood map:</b> 2D simulation over 2.7 km × 3.1 km of lower Mānoa, Mōʻiliʻili and McCully, run through MRRpy by the SFINCS program on 8 m cells that keep the 2 m lidar ground in subgrid tables. The map shown for each storm is the run whose canal peak is closest to the USGS peak.</li>
  </ul>
  {img("fig_inputs.png", "Model inputs: lidar coverage, land cover, soil groups and curve numbers", f"Inputs on the 10 m grid. The basin covers {fmt(S['basin']['area_km2'], 1, ' km²')}, is {fmt(S['basin']['tree_pct'], 0, '%')} tree cover and {fmt(S['basin']['built_pct'], 0, '%')} built-up, with a mean curve number of {fmt(S['basin']['cn_mean'], 1)}.", "wide")}
</section>

<section id="hydrographs">
  <h2>Does it get the flow right?</h2>
  <p>Simulated flow at the five gauges against USGS 5-minute discharge. Nothing was calibrated. In August the radar as published, with wet soil, reproduces the canal hydrograph (Nash–Sutcliffe {S['2026-08']['sites']['16247100']['Radar as-is, AMC III']['nse']:.2f}, peak {S['2026-08']['sites']['16247100']['Radar as-is, AMC III']['sim_peak_m3s']:.0f} against {S['2026-08']['sites']['16247100']['Radar as-is, AMC III']['obs_peak_m3s']:.0f} m³/s). In March the radar as published misses most of the storm; adjusted to the Pālolo gauge it gets the timing and the Woodlawn peak but not the canal's, where the lower, urban part of the basin adds a sharp peak the model does not produce.</p>
  {img("fig_hydrographs.png", "Observed and simulated hydrographs at five USGS gauges for both storms", "Top: basin-mean MRMS rain, with the gauge adjustment stacked on top. Below: USGS discharge (black) and MRRpy driven by radar as published (grey) and gauge-adjusted (red); each band spans normal (AMC II) to wet (AMC III) soil.", "wide")}
  {peak_table()}
  <p class="note">USGS records have gaps at several peaks (Woodlawn stops at 74 m³/s on 16 August), so observed peaks there are lower bounds and the statistics use only the times with data. Ratio = simulated ÷ observed peak. Timing = simulated minus observed peak time. NSE = Nash–Sutcliffe efficiency over the run window. USGS data after 3 March 2026 are provisional.</p>
</section>

<section id="map">
  <h2>Where the water went</h2>
  <p>Peak depth and speed from the 2D simulation over lower Mānoa. Toggle layers in the top-right corner.</p>
  <div id="leaflet" role="application" aria-label="Interactive flood depth map"></div>
  <div class="grid2">
  {media("flood_03", "Animation of the March 2026 flood spreading over lower Mānoa", "23–24 March 2026: the flood rising and draining, MRRpy 2D on 2 m lidar.")}
  {media("flood_08", "Animation of the August 2026 flood spreading over lower Mānoa", "16 August 2026: the same area.")}
  </div>
  {img("fig_flood_maps.png", "Peak flood depth maps for both storms with building footprints", "Deepest modelled water for each storm over lidar relief, with building footprints.", "wide")}
</section>

<section id="terrain">
  <h2>Why the lidar matters</h2>
  {img("render3d_08.png", "3D view of lower Mānoa with modelled peak flood depth", "Lower Mānoa in 3D (2 m lidar, 1.6× vertical exaggeration) with the peak depth of the August flood.", "wide")}
  {img("fig_dem_compare.png", "Flood maps from the lidar DEM and from the 2013 10 m DEM", "The same routed March flows spread on the 2 m lidar (left) and on the 2013 USGS 10 m DEM (middle). Right: the street-level relief the lidar resolves.", "wide")}
</section>

<section id="sensitivity">
  <h2>What changes the answer</h2>
  {img("fig_sensitivity.png", "Hydrographs for different rain sources and routing schemes", f"16 August 2026 at Woodlawn and the canal. Rain matters most: the Lyon Arboretum gauge applied to the whole basin, or the radar scaled up to it, roughly doubles the canal peak, because Lyon sits at the wet head of the valley. The routing scheme hardly matters on slopes this steep: the kinematic wave on an NVIDIA L4 (purple) lies on top of the implicit diffusion wave (grey) and ran in {S['runtime_s']['ev08_kinematic']/60:.0f} minutes instead of {S['runtime_s']['ev08_mrms_ii']/60:.0f}.", "wide")}
  {media("whole_valley_08", "Water depth and discharge over the whole valley during the August storm", "Every cell of the DEM routed at once during the August storm (MRRpy whole-DEM mode, kinematic wave on an NVIDIA L4): water depth and river flow from the Koʻolau crest to Waikīkī.")}
</section>

<section id="limits">
  <h2>Limits</h2>
  <ul class="facts">
    <li>No calibration. Curve numbers come from a land-cover map and a textbook table, not from Mānoa's soils in these storms.</li>
    <li>MRMS is about 1 km; the 11 km² Woodlawn basin spans about a dozen pixels. Orographic rain on the upper ridges can be missed or misplaced.</li>
    <li>Culverts, bridges and storm drains are not in the model; water that a drain would carry is drawn on the surface, and water blocked by a bridge too small for the DEM is not.</li>
    <li>USGS discharge is provisional for 2026. The Woodlawn record stops at 74 m³/s while the 16 August flood was still rising, and its rating has been under revision since mid-August (qualifier RATINGDEV), so that peak is a lower bound.</li>
    <li>Depths above a few metres occur only inside the stream channels (about 2,000 of 2.1 million map cells exceed 5 m; the deepest, 12 m, is on Pālolo Stream at 21.288 N, 157.808 W) where crossings are poorly represented in a bare-earth DEM. The maps cap the colour at 3 m.</li>
    <li>Building counts are footprints with at least 15 cm of modelled water on or beside them, stream banks included; they are not damage estimates.</li>
    <li>The flood maps are model results, not observations, and are not a hazard map.</li>
  </ul>
</section>

<section id="reproduce">
  <h2>Reproduce it</h2>
  <p>Everything uses public data and runs on Google Colab. Open <a href="https://colab.research.google.com/github/karensylee/MRRpy-HI/blob/main/notebooks/mrrpy_manoa_colab.ipynb"><code>notebooks/mrrpy_manoa_colab.ipynb</code> in Colab</a>, pick a GPU runtime with high RAM, and run the cells; scripts are in <code>scripts/</code>, numbered in run order.</p>
  <h3>Data</h3>
  <ul class="refs">
    <li>USGS 3D Elevation Program, 1 m DEM, project HI_NOAAMauiOahu_2020_B20, and 1/3 arc-second DEM n22w158 (2013), via The National Map.</li>
    <li>NOAA Multi-Radar/Multi-Sensor (MRMS) Hawaiʻi QPE, NOAA Open Data Dissemination on AWS (<code>noaa-mrms-pds</code>).</li>
    <li>USGS Water Data, continuous discharge at 16238500, 16240500, 16241600, 16244000, 16247100.</li>
    <li>NWS HADS rain gauges via the Iowa Environmental Mesonet.</li>
    <li>ESA WorldCover 10 m 2021 v200; USDA-NRCS SSURGO via Soil Data Access; City and County of Honolulu Building Footprints.</li>
  </ul>
  <h3>Software</h3>
  <p>Bhattarai, S., Pradhan, N. R., and Talchabhadel, R. (2026). <i>MRRpy: A modular Python model for distributed rainfall–runoff, flood routing, and inundation mapping</i> (version 1.1.1). <a href="https://github.com/SauravBhattarai19/MRRpy">github.com/SauravBhattarai19/MRRpy</a></p>
</section>
</main>
<footer>Built with MRRpy 1.1.1 on Google Colab · <a href="https://github.com/karensylee/MRRpy-HI">source on GitHub</a> · Model results, not observations.</footer>

<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<script>
const LAYERS = {json.dumps(layers)};
const map = L.map('leaflet', {{scrollWheelZoom: false}}).setView([21.300, -157.814], 15);
const base = {{
  'Imagery': L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{{z}}/{{y}}/{{x}}', {{maxZoom: 19, attribution: 'Esri, Maxar, Earthstar Geographics'}}),
  'Light gray': L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{{z}}/{{y}}/{{x}}', {{maxZoom: 16, attribution: 'Esri, HERE, Garmin, &copy; OpenStreetMap contributors'}}),
  'Streets': L.tileLayer('https://tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png', {{maxZoom: 19, attribution: '&copy; OpenStreetMap contributors'}})
}};
base['Light gray'].addTo(map);
const names = {{depth_2026_03: 'Peak depth, 23–24 Mar 2026', 'depth_2026-03': 'Peak depth, 23–24 Mar 2026', 'depth_2026-08': 'Peak depth, 16 Aug 2026',
  'velocity_2026-03': 'Peak speed, 23–24 Mar 2026', 'velocity_2026-08': 'Peak speed, 16 Aug 2026', curve_number: 'Curve number'}};
const over = {{}};
let first = true;
for (const [k, v] of Object.entries(LAYERS)) {{
  const lyr = L.imageOverlay(v.url, v.bounds, {{opacity: 0.85}});
  over[names[k] || k] = lyr;
  if (first && k.startsWith('depth')) {{ lyr.addTo(map); first = false; }}
}}
fetch('assets/web/watershed.geojson').then(r => r.json()).then(g => {{
  const shed = L.geoJSON(g, {{style: {{color: '#1f2933', weight: 2, fill: false}}}}); over['Basin outline'] = shed; shed.addTo(map);
  L.control.layers(base, over, {{collapsed: false}}).addTo(map);
}});
const legend = L.control({{position: 'bottomleft'}});
legend.onAdd = () => {{ const d = L.DomUtil.create('div', 'legend'); d.innerHTML = '<b>Depth (m)</b><div class="ramp"></div><span>0</span><span style="float:right">3+</span>'; return d; }};
legend.addTo(map);
</script>
</body>
</html>
"""
(DOCS / "index.html").write_text(page)
print("wrote", DOCS / "index.html")
