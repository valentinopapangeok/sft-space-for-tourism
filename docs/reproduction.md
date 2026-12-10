# Reproduction notes

## Purpose and status

This is an exploratory pairing of Sentinel-1 gamma-nought RTC with a same-day Sentinel-2 surface-reflectance reference near Augusta Bagiennorum. It is not a validated archaeological detection product. The OSM way 231034663 outline and WorldCover-based cropland controls are provisional; controls must be visually reviewed before scientific interpretation.

## Inputs and provenance

- Sentinel-1D GRDH IW VV/VH: CDSE UUID `d12f3501-a6d0-4be4-ac3d-96757e4c288e`, acquired `2026-05-12T17:22:10.615160Z`.
- Sentinel-2 L2A: CDSE UUID `a5ac8b9e-80c9-477d-96af-6a6dddc8c45b`, tile `T32TMQ`, acquired `2026-05-12T10:20:41.024Z`. The 20 m B02, B03, B04, B8A and SCL assets are used for the compact reference crop.
- NASA SRTMGL1 1 arc-second `N44E007` tile, elevations referenced to EGM96.
- OSGeo/PROJ geoid grid `us_nga_egm96_15.tif` for EGM96 to ellipsoidal-height conversion.
- OSM API way 231034663, retrieved when the trial is run. Record the OSM version and timestamp in output metadata; this outline is a provisional control geometry.
- ESA WorldCover 2021 v200 class 40 (cropland), used to select six provisional control patches.

## Common grid

The OSM polygon centroid is projected to EPSG:32632. The 203 × 203 pixel, 20 m grid is centered on the nearest 20 m pixel center and snapped to a 20 m-aligned upper-left origin. Sentinel-2 bands are reprojected/resampled to this transform. The same transform and dimensions are used for a DEM subset passed to Sarsen, so VV/VH outputs inherit the exact Sentinel-2 grid. The grid is a practical reconstruction because no earlier local grid file is assumed to exist.

Run `scripts/fetch_inputs.py --credentials /secure/path/input-availability-config.json`, then `scripts/fetch_dem.py --credentials /secure/path/input-availability-config.json`, followed by `prepare_reference.py`, `process_rtc.py`, and `summarize.py` in that order. The JSON credential file is only read at runtime and must stay outside the repository.

## RTC

The workflow uses Sarsen 0.9.6's Python API with `Sentinel1SarProduct` groups `IW/VV` and `IW/VH`, `correct_radiometry="gamma_nearest"`, `grouping_area_factor=(3, 3)`, and the local SRTM-derived DEM. The measurement, DEM, and radiometry chunk sizes are set to 1024, 512, and 1024 respectively. Sarsen gamma-nought outputs are stored as float32 linear power/backscatter. Summary tables include linear statistics and dB transforms (`10 log10`) for valid positive pixels. No SNAP software or SNAP graph is used.

## Controls and summaries

Six 100 m square patches are selected from the common grid where WorldCover class 40 (after mode resampling to 20 m) covers at least 80% of cells. Candidates are at least 300 m and at most 2.6 km from the site centroid, outside a 50 m buffer of the site, and distributed across six bearing sectors when candidates allow. Candidate selection and acceptance fractions are saved to the control-patch GeoJSON. These are exploratory/provisional controls; WorldCover is a coarse thematic label and does not prove a field was cropped on the acquisition date. Per-patch VV/VH summaries report valid pixel counts, mean, median, standard deviation, and quartiles in linear and dB units.

## Credentials and file hygiene

Use the supplied CDSE/Earthdata configuration via a file outside the repository or environment secret bindings. Never commit credentials, private keys, raw Sentinel products, DEM downloads, access tokens, or temporary files. `data/raw/` is Git-ignored. Scripts read secrets at runtime and do not print them.

## Outputs

`data/outputs/` contains `sentinel1_vv_gamma0_rtc.tif`, `sentinel1_vh_gamma0_rtc.tif`, the four-band `sentinel2_reference_20m.tif`, `sentinel2_scl_20m.tif`, `srtm_egm96_dem_20m.tif`, `site_and_controls.geojson`, `grid.json`, `patch_summary.csv`, `patch_summary.json`, and `quicklook.png`. Dated repeat products and patch statistics are under `data/outputs/repeats/`; see [repeat analysis](repeat_analysis.md) for their configs, dates, validation, and commands. Raw inputs are not included. Outputs should be regenerated after changing the OSM outline, WorldCover version, scene IDs, DEM grid, or Sarsen options.

## References

- [Sarsen 0.9.6](https://pypi.org/project/sarsen/0.9.6/) and [B-Open source](https://github.com/bopen/sarsen)
- [Copernicus Data Space Ecosystem APIs](https://documentation.dataspace.copernicus.eu/APIs.html)
- [NASA SRTMGL1](https://lpdaac.usgs.gov/products/srtmgl1v003/)
- [OSGeo PROJ transformation grids](https://cdn.proj.org/)
- [ESA WorldCover](https://worldcover2021.esa.int/)
- [OpenStreetMap](https://www.openstreetmap.org/way/231034663)
