# Space For Tourism: Augusta Bagiennorum Sentinel-1 RTC trial

This repository contains an exploratory, Python-only Sentinel-1 radiometric terrain-correction (RTC) workflow for Augusta Bagiennorum, Italy. It uses Sarsen 0.9.6 and does not use SNAP.

## Trial inputs

- Sentinel-1D IW GRDH dual polarization, acquired 2026-05-12 17:22:10.615160 UTC (CDSE UUID `d12f3501-a6d0-4be4-ac3d-96757e4c288e`).
- Sentinel-2 L2A acquired 2026-05-12 10:20:41.024 UTC, tile T32TMQ (CDSE UUID `a5ac8b9e-80c9-477d-96af-6a6dddc8c45b`).
- NASA SRTM 1 arc-second tile N44E007, with the OSGeo PROJ EGM96 grid.
- A 203 × 203 pixel grid at 20 m in EPSG:32632.

The OSM site outline (way 231034663) and six ESA WorldCover cropland control patches are **provisional**. They are exploratory sampling geometries, not surveyed archaeological boundaries or validated agronomic controls.

## Contents

- `scripts/fetch_inputs.py` obtains only the required Sentinel-1 SAFE files and selected Sentinel-2 20 m bands from CDSE.
- `scripts/prepare_reference.py` fetches the OSM outline and builds the common grid, Sentinel-2 reference crop, and provisional control patches from WorldCover.
- `scripts/process_rtc.py` calls the Sarsen Python API for VV and VH gamma-nought RTC on the common grid.
- `scripts/summarize.py` writes patch summaries and a quicklook.
- `docs/reproduction.md` describes data sources, methods, credential handling, and rerunning the trial.
- `data/outputs/` contains the compact derived rasters and summaries. Raw scenes and DEM inputs are excluded by `.gitignore`.

## Credentials and data

CDSE and NASA Earthdata credentials are needed only to fetch source data. Provide them through a local credential file or secret-backed environment settings, never commit them, and never put them on a command line or in chat. The input downloader accepts the path to the user-provided JSON configuration through `--credentials`; the file is ignored by Git. Raw source downloads remain under `data/raw/` and are also ignored.

## Reproduce

Use Python 3.11 or newer. From the repository root:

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
