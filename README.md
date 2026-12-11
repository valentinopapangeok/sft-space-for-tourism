# Space For Tourism: Augusta Bagiennorum Sentinel-1 RTC trial

This repository contains an exploratory, Python-only Sentinel-1 radiometric terrain-correction (RTC) workflow for Augusta Bagiennorum, Italy. It uses Sarsen 0.9.6 and does not use SNAP.

## Trial inputs

- Sentinel-1D IW GRDH dual polarization, acquired 2026-05-12 17:22:10.615160 UTC (CDSE UUID `d12f3501-a6d0-4be4-ac3d-96757e4c288e`).
- Sentinel-2 L2A acquired 2026-05-12 10:20:41.024 UTC, tile T32TMQ (CDSE UUID `a5ac8b9e-80c9-477d-96af-6a6dddc8c45b`).
- NASA SRTM 1 arc-second tile N44E007, with the OSGeo PROJ EGM96 grid.
- A 203 × 203 pixel grid at 20 m in EPSG:32632.

The OSM site outline (way 231034663) and six ESA WorldCover cropland control patches are **provisional**. They are exploratory sampling geometries, not surveyed archaeological boundaries or validated agronomic controls.

## Repeat-date time series

Eight later Sentinel-1D scenes from the same ascending relative orbit 88 pass extend the baseline from May 12 through August 28, 2026. Each is paired with a May–August Sentinel-2 reference screened locally over the seven provisional patches; the June 5 radar scene uses a June 12 optical reference because the closer candidates were cloudy over some patches. The radar and optical data show seasonal variation but do not establish an archaeological or crop-detection signal.

![May–August VV/VH and Sentinel-2 patch comparison](data/outputs/repeats/2026-08-28/patch_time_series.png)

See [`docs/repeat_analysis.md`](docs/repeat_analysis.md) for scene provenance, date offsets, local cloud checks, simple findings, and chart reproduction instructions.

The saved RTC rasters also support a pixel-wise spatial comparison of start-to-end change and nine-date variability:

![Spatial Sentinel-1 change and variability with provisional OSM and WorldCover overlays](data/outputs/spatial_change/spatial_change_maps.png)

See [`docs/spatial_change.md`](docs/spatial_change.md) for map definitions, limits, and reproduction details. The map display is lightly smoothed to make broader patterns easier to see; the exported GeoTIFFs retain unfiltered values.

## Archaeological reference overlay

The saved radar change maps can be compared visually with interpreted evidence from a published Augusta Bagiennorum study. This independent reference was digitized approximately from the paper's Figure 14 and aligned using its printed UTM grid; it is a rasterized publication figure, not an author-provided GIS dataset. The OSM way remains a provisional site outline.

![Published archaeological interpretation over Sentinel-1 VV and VH change maps](data/outputs/spatial_change/archaeology_reference_overlay.png)

See [`docs/archaeology_reference.md`](docs/archaeology_reference.md) for the paper citation, digitization method, caveats, and reproduction instructions. The overlay does not establish that radar changes are archaeological.

We also compared saved VV/VH changes over 20 m cells touched by those traces, nearby cells, and the six provisional cropland patches:

![Sentinel-1 time series over published interpretation traces, nearby cells, and provisional field controls](data/outputs/spatial_change/archaeology_radar_time_series.png)

The groups follow broadly similar seasonal swings, so this short exploratory series does not show a radar pattern unique to the published traces. See [`docs/archaeology_reference.md`](docs/archaeology_reference.md) for the definitions, results, and limitations; this uses saved RTC rasters and does not rerun processing.

## Contents

- `scripts/fetch_inputs.py` obtains only the required Sentinel-1 SAFE files and selected Sentinel-2 20 m bands from CDSE.
- `scripts/prepare_reference.py` fetches the OSM outline and builds the common grid, Sentinel-2 reference crop, and provisional control patches from WorldCover.
- `scripts/process_rtc.py` calls the Sarsen Python API for VV and VH gamma-nought RTC on the common grid.
- `scripts/summarize.py` writes patch summaries and a quicklook for the baseline or a configured repeat date.
- `scripts/fetch_repeat_inputs.py`, `scripts/prepare_repeat_reference.py`, and `scripts/plot_trial_timeseries.py` support repeat acquisitions and multi-date visuals; the chart script reads existing summaries and crops and does not rerun RTC.
- `scripts/plot_radar_spatial_change.py` derives start-to-end change and temporal-variability maps from the saved RTC rasters without rerunning processing.
- `scripts/overlay_archaeology_reference.py` georeferences interpreted traces from a published archaeology map figure and overlays them on existing change rasters.
- `scripts/analyze_archaeology_radar_timeseries.py` compares existing radar changes over trace-touched cells, nearby cells, and provisional controls.
- `docs/reproduction.md` describes data sources, methods, credential handling, and rerunning the trial.
- `data/outputs/` contains the compact derived rasters, repeat-date summaries, and visuals. Raw scenes and DEM inputs are excluded by `.gitignore`.

## Credentials and data

CDSE and NASA Earthdata credentials are needed only to fetch source data. Provide them through a local credential file or secret-backed environment settings, never commit them, and never put them on a command line or in chat. The input downloader accepts the path to the user-provided JSON configuration through `--credentials`; the file is ignored by Git. Raw source downloads remain under `data/raw/` and are also ignored.

## Reproduce

Use Python 3.11 or newer. From the repository root, the original single-date trial can be reproduced with:

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/fetch_inputs.py --credentials /secure/path/input-availability-config.json
python scripts/fetch_dem.py --credentials /secure/path/input-availability-config.json
python scripts/prepare_reference.py
python scripts/process_rtc.py
python scripts/summarize.py
```

Set `PROJ_NETWORK=ON` for the PROJ transformation grid if it is not installed locally. See `docs/reproduction.md` for detailed notes and output definitions.
