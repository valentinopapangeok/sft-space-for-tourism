# Space For Tourism: Augusta Bagiennorum Sentinel-1 RTC trial

This repository contains an exploratory, Python-only Sentinel-1 radiometric terrain-correction (RTC) workflow for Augusta Bagiennorum, Italy. It uses Sarsen 0.9.6 and does not use SNAP.

## Trial inputs

- Sentinel-1D IW GRDH dual polarization, acquired 2026-05-12 17:22:10.615160 UTC (CDSE UUID `d12f3501-a6d0-4be4-ac3d-96757e4c288e`).
- Sentinel-2 L2A acquired 2026-05-12 10:20:41.024 UTC, tile T32TMQ (CDSE UUID `a5ac8b9e-80c9-477d-96af-6a6dddc8c45b`).
- NASA SRTM 1 arc-second tile N44E007, with the OSGeo PROJ EGM96 grid.
- A 203 × 203 pixel grid at 20 m in EPSG:32632.

The OSM site outline (way 231034663) and six ESA WorldCover cropland control patches are **provisional**. They are exploratory sampling geometries, not surveyed archaeological boundaries or validated agronomic controls.

## First repeat dates

Two Sentinel-1D scenes from the same ascending relative orbit 88 pass have been added for May 24 and June 5, 2026. Sentinel-2 references are clear over the patches on May 22 and June 12 respectively; the June reference is seven days after the radar scene. This short time series is exploratory and does not establish an archaeological or crop-detection signal.

![Three-date VV/VH and Sentinel-2 patch comparison](data/outputs/repeats/2026-06-05/patch_time_series.png)

See [`docs/repeat_analysis.md`](docs/repeat_analysis.md) for scene provenance, date offsets, local cloud checks, findings, and reproduction commands.

## Contents

- `scripts/fetch_inputs.py` obtains only the required Sentinel-1 SAFE files and selected Sentinel-2 20 m bands from CDSE.
- `scripts/prepare_reference.py` fetches the OSM outline and builds the common grid, Sentinel-2 reference crop, and provisional control patches from WorldCover.
- `scripts/process_rtc.py` calls the Sarsen Python API for VV and VH gamma-nought RTC on the common grid.
- `scripts/summarize.py` writes patch summaries and a quicklook for the baseline or a configured repeat date.
- `scripts/fetch_repeat_inputs.py`, `scripts/prepare_repeat_reference.py`, and `scripts/plot_trial_timeseries.py` support repeat acquisitions and multi-date visuals.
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
