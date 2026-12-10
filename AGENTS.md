# Project guidance for coding agents

## Project scope

Maintain the exploratory Space For Tourism workflow for Augusta Bagiennorum as a Python-only Sentinel-1 RTC project. Do not introduce SNAP or SNAP graph dependencies. Sarsen 0.9.6 is the RTC processor used for this trial.

Before changing the workflow, inspect `config/trial.json`, the current Git branch/status, and the existing outputs. Do not assume files from another chat or checkout are available.

## Scientific and geospatial invariants

- Sentinel-1: Sentinel-1D IW GRDH dual-pol VV/VH, CDSE UUID `d12f3501-a6d0-4be4-ac3d-96757e4c288e`, acquired `2026-05-12T17:22:10.615160Z`.
- Sentinel-2: L2A tile T32TMQ, CDSE UUID `a5ac8b9e-80c9-477d-96af-6a6dddc8c45b`, acquired `2026-05-12T10:20:41.024Z`.
- DEM: NASA SRTMGL1 1 arc-second tile N44E007, orthometric heights in EGM96, with the OSGeo PROJ EGM96 grid.
- Common image grid: 203 × 203 pixels, 20 m, EPSG:32632. Sentinel-1 RTC and Sentinel-2 outputs must have identical horizontal CRS, dimensions, and affine transform. Keep the DEM vertical CRS tagged as EGM96.
- OSM way 231034663 and WorldCover 2021 v200 class-40 controls are provisional. Preserve that label in maps, metadata, tables, and prose. Do not describe the outline as surveyed or the controls as validated agricultural ground truth.
- Preserve source attribution, acquisition times, product IDs, processing version, and relevant resampling/RTC parameters in output metadata or reproduction notes.

## Credentials and data hygiene

- Never ask the user to paste a token or password into chat. Do not print, log, commit, or expose credentials or private keys in command output, source files, plots, or Git history.
- Credential config files must stay outside the repository. Scripts may accept a path to such a file or read secret-backed environment variables.
- Keep raw scenes, DEM downloads, caches, intermediate rasters, and temporary files under ignored `data/raw/` or `data/tmp/`. Keep local virtual environments under ignored `.venv/`.
- Commit only scripts, documentation, configuration without secrets, and compact derived outputs intended for review.
- Before any GitHub push, verify `GH_TOKEN` through a non-disclosing GitHub API check for this repository. Do not put credentials in the remote URL or command arguments.

## Workflow

Use the existing project environment and run the stages in order:

```bash
.venv/bin/python scripts/fetch_inputs.py --credentials /secure/path/input-availability-config.json
.venv/bin/python scripts/fetch_dem.py --credentials /secure/path/input-availability-config.json
.venv/bin/python scripts/prepare_reference.py
.venv/bin/python scripts/process_rtc.py
.venv/bin/python scripts/summarize.py
.venv/bin/python scripts/plot_patch_comparison.py
.venv/bin/python scripts/plot_control_screening.py
```

For a repeat acquisition, use its secret-free config in `config/repeat_*.json` and keep its outputs in a dated subdirectory. Do not overwrite the baseline outputs:

```bash
.venv/bin/python scripts/fetch_repeat_inputs.py --config config/repeat_YYYY-MM-DD.json --credentials /secure/path/input-availability-config.json
.venv/bin/python scripts/prepare_repeat_reference.py --config config/repeat_YYYY-MM-DD.json
.venv/bin/python scripts/process_rtc.py --config config/repeat_YYYY-MM-DD.json --output-dir data/outputs/repeats/YYYY-MM-DD
.venv/bin/python scripts/summarize.py --config config/repeat_YYYY-MM-DD.json --output-dir data/outputs/repeats/YYYY-MM-DD
.venv/bin/python scripts/plot_control_screening.py --config config/repeat_YYYY-MM-DD.json
.venv/bin/python scripts/plot_trial_timeseries.py --repeat-config config/repeat_YYYY-MM-DD.json
```

Pass all repeat configs to `plot_trial_timeseries.py` in chronological order to compare several dates against the baseline. Record the acquisition-date offset between Sentinel-1 and Sentinel-2 and verify local SCL cloud/shadow classes over the site and every control before including an optical reference.

The scripts are the source of truth for acquisition, grid construction, control selection, RTC, summaries, and quicklook generation. Avoid downloading whole products when the scripts can retrieve only the required assets. Keep Sarsen's gamma-nought method and parameters documented when changing them.

## Visual progress and communication

This is an imagery-centered project. Include a useful visual with progress updates and final reports whenever an image, raster, geometry, or comparison is available. Prefer the generated quicklook or a clearly labeled map/chart over decorative imagery. Link or embed the visual so the user can inspect it, and keep it consistent with the current outputs.

The quicklook should show the Sentinel-2 reference and both Sentinel-1 VV/VH RTC layers with the site and control patches overlaid. Mark provisional geometry visibly and explain what the colors or panels represent. Use `scripts/plot_patch_comparison.py` to regenerate the VV/VH median and interquartile-range comparison from `patch_summary.csv`; label sample counts and keep the provisional status in the figure title.

Use `scripts/plot_control_screening.py` to summarize the current Sentinel-2 scene classification and NDVI across the provisional site and controls. Treat SCL classes as acquisition-date image conditions, not as crop-type labels; bare soil may still be a cropland field.

## Validation and delivery

Before reporting a processing result:

1. Confirm required outputs exist and can be opened.
2. Verify the 203 × 203 dimensions and matching S2/RTC transforms and horizontal CRS.
3. Check that the OSM site and six WorldCover controls are present and labeled provisional.
4. Confirm summaries contain site and all six controls and that the quicklook is current.
5. Check `git diff --check` and inspect the staged file list for raw data or credentials.

When documenting or communicating results, distinguish source-data facts from exploratory interpretation. Summarize which visuals and outputs changed and link directly to the useful artifacts.
