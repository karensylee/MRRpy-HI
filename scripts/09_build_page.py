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
        tiles.append((fmt(b.get("area_km2"), 1, " km²"), "drainage area at the canal gauge"))
    for key in EV:
        e = S.get(key, {})
        if e.get("basin_rain_mm") is not None:
            tiles.append((fmt(e["basin_rain_mm"], 0, " mm"), f"basin-mean radar rain, {EV[key]}"))
    for key in EV:
        f = S.get(key, {}).get("flood")
        if f:
            tiles.append((f"{f['buildings_touched']:,}", f"buildings with ≥ 15 cm of modelled water, {EV[key]}"))
    if S.get("runtime_s"):
        tiles.append((f"{len(S['runtime_s'])}", "MRRpy runs on Colab"))
    return "".join(f"<div class='stat'><div class='v'>{v}</div><div class='l'>{l}</div></div>" for v, l in tiles[:6])

def adj_phrase():
    parts = []
    for key, label in EV.items():
        a = S.get(key, {}).get("adjust")
        if a:
            parts.append(f"{a['mrms_mm'] / a['gauge_mm'] * 100:.0f}% of the rain the {('Lyon Arboretum' if a['gauge'] == 'MNLH1' else 'Pālolo Fire Station')} gauge measured in {label.split()[-2]}")
    return " and ".join(parts) or "part of the rain the gauges measured"
adj_text = adj_phrase()

renders_section = (f"""<section id="renders">
  <h2>3D flood renders (Blender)</h2>
  <p>The modelled flood on 4 m terrain, rendered in Blender (Cycles) on Colab A100 GPUs. Vertical exaggeration 1.2×.</p>
  <div class="grid2">
  {media("blender_03", "Blender render of the modelled March 2026 flood in lower Mānoa", "23–24 March: model hours 28–46.")}
  {media("blender_08", "Blender render of the modelled August 2026 flood in lower Mānoa", "16 August: model hours 12–30.")}
  </div>
</section>""" if has("blender_03.mp4") or has("blender_08.mp4") else "")
renders_nav = '<a href="#renders">3D renders</a>' if renders_section else ""

layers = json.loads((A / "web" / "layers.json").read_text()) if has("web/layers.json") else {}

page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>2026 Mānoa Flood Model Results</title>
<meta name="description" content="Distributed rainfall–runoff and 2D flood simulations of the March and August 2026 storms in Mānoa Valley, Oʻahu, with MRRpy, 1 m lidar and NOAA MRMS radar rain.">
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<link rel="stylesheet" href="style.css">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 32 32%22%3E%3Cpath d=%22M16 3C16 3 6 15 6 21a10 10 0 0 0 20 0C26 15 16 3 16 3z%22 fill=%22%231d6fb8%22/%3E%3C/svg%3E">
</head>
<body>
<header class="hero">
  <div class="hero-media">{media("orbit_flood_08", "Orbiting 3D view of lower Mānoa Valley as the modelled 16 August 2026 flood rises and drains, with USGS gauge locations", "", controls=False)}</div>
  <div class="hero-text">
    <p class="kicker">Mānoa Valley, Oʻahu · March and August 2026</p>
    <h1>2026 Mānoa Flood Model Results</h1>
    <p class="lede">The two largest 2026 storms in Mānoa and Pālolo, simulated with <a href="https://github.com/SauravBhattarai19/MRRpy">MRRpy</a> from NOAA radar rain and 1 m lidar terrain, and checked against 5-minute USGS stream gauges.</p>
    <nav class="toc"><a href="#storms">Storms</a><a href="#model">Model</a><a href="#hydrographs">Hydrographs</a><a href="#map">Flood map</a>{renders_nav}<a href="#terrain">Terrain</a><a href="#sensitivity">Sensitivity</a><a href="#reproduce">Reproduce</a></nav>
  </div>
</header>

<main>
<section class="stats">{stats()}</section>

<section id="storms">
  <h2>2026 storms seen by radar</h2>
  <p>Woodlawn Drive (USGS 16241600) peaked on 23 March and 16 August. In March the Lyon Arboretum gauge was offline and the Pālolo gauge failed at the peak, so radar is the only rain record over the valley. Radar also read low: it caught {adj_text}. Each storm was run with the published MRMS rain and with MRMS scaled to the valley gauge.</p>
  <div class="grid2">
  {media("rain_2026-03", "Radar rain over Oʻahu during the March 2026 storm with USGS hydrographs", "23–24 March. Left: MRMS radar rain every 15 min. Right: USGS discharge at five gauges. Times in HST.")}
  {media("rain_2026-08", "Radar rain over Oʻahu during the August 2026 storm with USGS hydrographs", "16 August. Lyon Arboretum recorded 66 mm in one hour at the peak.")}
  </div>
  {img("fig_rain_totals.png", "Storm-total radar rain over Oʻahu and radar versus gauge scatter", "Storm totals (MRMS MultiSensor QPE, Pass 2) with the basin outlined. Right: hourly radar against the NWS HADS gauges.", "wide")}
</section>

<section id="model">
  <h2>The Model: MRRpy</h2>
  <p>MRRpy routes rain through every 10 m cell and channel to the canal gauge at Mōʻiliʻili and records flow at each USGS gauge. Below Woodlawn Drive, the routed flow drives a 2D flood simulation on 2 m lidar. No parameters were calibrated.</p>
  <ul class="facts">
    <li><b>Terrain:</b> USGS 3DEP 1 m lidar DEM (2023), averaged to 10 m for routing and 2 m for flood maps. The Koʻolau crest, outside the lidar, is filled from the 2013 USGS 10 m DEM.</li>
    <li><b>Rain:</b> NOAA MRMS Hawaiʻi MultiSensor QPE (Pass 2). The gauge-adjusted version splits each hour into 15-min steps using the radar's 15-min pattern, then scales by the gauge-to-radar ratio at the in-valley gauge.</li>
    <li><b>Runoff:</b> SCS curve numbers from ESA WorldCover 2021 and SSURGO soil groups (TR-55), for normal (AMC II) and wet (AMC III) soil.</li>
    <li><b>Routing:</b> semi-implicit diffusion wave; Manning's n from land cover; channels where drainage area exceeds 0.25 km².</li>
    <li><b>Flood map:</b> SFINCS, run through MRRpy, over 2.7 × 3.1 km of lower Mānoa, Mōʻiliʻili and McCully (8 m cells with 2 m subgrid). Each storm's map uses the run whose canal peak is closest to observed.</li>
  </ul>
  {img("fig_inputs.png", "Model inputs: lidar coverage, land cover, soil groups and curve numbers", f"Inputs on the 10 m grid. Basin: {fmt(S['basin']['area_km2'], 1, ' km²')}, {fmt(S['basin']['tree_pct'], 0, '%')} tree cover, {fmt(S['basin']['built_pct'], 0, '%')} built-up, mean curve number {fmt(S['basin']['cn_mean'], 1)}.", "wide")}
</section>

<section id="hydrographs">
  <h2>Simulated vs. observed flow</h2>
  <p>August, published radar, wet soil: canal NSE {S['2026-08']['sites']['16247100']['Radar as-is, AMC III']['nse']:.2f}, peak {S['2026-08']['sites']['16247100']['Radar as-is, AMC III']['sim_peak_m3s']:.0f} m³/s against {S['2026-08']['sites']['16247100']['Radar as-is, AMC III']['obs_peak_m3s']:.0f} observed. March: published radar misses most of the storm. Gauge-adjusted radar matches the timing and the Woodlawn peak but underpredicts the canal, where the urban lower basin adds a sharp peak the model misses.</p>
  {img("fig_hydrographs.png", "Observed and simulated hydrographs at five USGS gauges for both storms", "Top: basin-mean MRMS rain; light bars show the gauge adjustment. Below: USGS discharge (black), MRRpy with published radar (grey) and gauge-adjusted radar (red). Bands span normal (AMC II) to wet (AMC III) soil.", "wide")}
  {peak_table()}
  <p class="note">Several USGS records have gaps at the peak (Woodlawn stops at 74 m³/s on 16 August), so those observed peaks are lower bounds; statistics use only times with data. Ratio = simulated ÷ observed peak. Timing = simulated − observed peak time. NSE = Nash–Sutcliffe efficiency. 2026 USGS data are provisional.</p>
</section>

<section id="map">
  <h2>Flood depth and extent</h2>
  <p>Peak depth and speed from the 2D simulation. Switch layers in the top-right menu.</p>
  <div id="leaflet" role="application" aria-label="Interactive flood depth map"></div>
  <div class="grid2">
  {media("flood_03", "Animation of the March 2026 flood spreading over lower Mānoa", "23–24 March: flood rising and draining (MRRpy's built-in animation).")}
  {media("flood_08", "Animation of the August 2026 flood spreading over lower Mānoa", "16 August.")}
  </div>
  {img("fig_flood_maps.png", "Peak flood depth maps for both storms with building footprints", "Peak modelled depth over lidar relief, with building footprints.", "wide")}
</section>

{renders_section}

<section id="terrain">
  <h2>Lidar vs. 10 m DEM</h2>
  {img("render3d_08.png", "3D view of lower Mānoa with modelled peak flood depth", "Lower Mānoa, 2 m lidar (1.6× vertical exaggeration), with August peak depth.", "wide")}
  {img("fig_dem_compare.png", "Flood maps from the lidar DEM and from the 2013 10 m DEM", "Same March flows on 2 m lidar (left) and the 2013 USGS 10 m DEM (middle). Right: lidar relief near Woodlawn.", "wide")}
</section>

<section id="sensitivity">
  <h2>Sensitivity: rain and routing</h2>
  {img("fig_sensitivity.png", "Hydrographs for different rain sources and routing schemes", f"16 August at Woodlawn and the canal. Rain input matters most: applying the Lyon Arboretum gauge to the whole basin, or scaling radar to it, roughly doubles the canal peak, because Lyon sits at the wettest end of the valley. Routing scheme barely matters on these slopes: the GPU kinematic wave (purple) overlaps the implicit diffusion wave (grey) and ran in {S['runtime_s']['ev08_kinematic']/60:.0f} min instead of {S['runtime_s']['ev08_mrms_ii']/60:.0f}.", "wide")}
  {media("whole_valley_08", "Water depth and discharge over the whole valley during the August storm", "August storm routed over the entire DEM (MRRpy whole-DEM mode, kinematic wave, NVIDIA L4): depth and discharge from the Koʻolau crest to Waikīkī.")}
</section>

<section id="limits">
  <h2>Limits</h2>
  <ul class="facts">
    <li>No calibration. Curve numbers come from a land-cover map and the TR-55 table.</li>
    <li>MRMS pixels are about 1 km (about a dozen over the 11 km² Woodlawn basin) and can miss orographic rain on the ridges.</li>
    <li>Culverts, bridges and storm drains are not modelled.</li>
    <li>2026 USGS data are provisional. The Woodlawn rating has been under revision since mid-August (RATINGDEV), and its 16 August record stops at 74 m³/s on the rise.</li>
    <li>Depths over 5 m occur only in stream channels (about 2,000 of 2.1 million cells; maximum 12 m on Pālolo Stream at 21.288 N, 157.808 W), where crossings are poorly represented. Map colours cap at 3 m.</li>
    <li>Building counts are footprints with ≥ 15 cm of modelled water on or next to them, stream banks included. They are not damage estimates.</li>
    <li>These are model results, not observations or a hazard map.</li>
  </ul>
</section>

<section id="reproduce">
  <h2>Reproduce</h2>
  <p>All data are public. Open the <a href="https://colab.research.google.com/github/karensylee/MRRpy-HI/blob/main/notebooks/mrrpy_manoa_colab.ipynb">Colab notebook</a>, choose a GPU runtime with high RAM, and run all cells. Scripts in <code>scripts/</code> are numbered in run order.</p>
  <h3>Data</h3>
  <ul class="refs">
    <li>USGS 3DEP 1 m DEM (HI_NOAAMauiOahu_2020_B20) and 1/3 arc-second DEM n22w158 (2013), The National Map.</li>
    <li>NOAA MRMS Hawaiʻi QPE, NOAA Open Data Dissemination on AWS (<code>noaa-mrms-pds</code>).</li>
    <li>USGS Water Data continuous discharge: 16238500, 16240500, 16241600, 16244000, 16247100.</li>
    <li>NWS HADS rain gauges, Iowa Environmental Mesonet.</li>
    <li>ESA WorldCover 10 m 2021 v200; USDA-NRCS SSURGO (Soil Data Access); City and County of Honolulu building footprints.</li>
  </ul>
  <h3>Software</h3>
  <p>Bhattarai, S., Pradhan, N. R., and Talchabhadel, R. (2026). <i>MRRpy: A modular Python model for distributed rainfall–runoff, flood routing, and inundation mapping</i> (version 1.1.1). <a href="https://github.com/SauravBhattarai19/MRRpy">github.com/SauravBhattarai19/MRRpy</a></p>
</section>
</main>
<footer>MRRpy 1.1.1 on Google Colab · <a href="https://github.com/karensylee/MRRpy-HI">Source on GitHub</a>
  <p class="lab">Part of the work of Qi Chen's <a href="https://smartremotesensing.org/">Smart Remote Sensing Lab</a>, Department of Geography and Environment, University of Hawaiʻi at Mānoa.</p>
</footer>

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
