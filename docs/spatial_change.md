# Spatial Sentinel-1 change maps

This analysis uses only the saved baseline and repeat gamma-nought RTC rasters. It does not download data or rerun Sarsen. The rasters share the 203 × 203, 20 m EPSG:32632 grid.

## Map panels

- **VV and VH endpoint change:** August 28, 2026 minus May 12, 2026 in dB. Positive values mean stronger backscatter at the end of summer; negative values mean weaker backscatter.
- **VV and VH temporal spread:** the per-pixel population standard deviation in dB across all nine Sentinel-1 dates from May 12 through August 28. Larger values mean a pixel varied more over this series.

Each map uses a 3 × 3 pixel median filter (a 60 m neighborhood) for display so broad spatial patterns are easier to see. The GeoTIFFs and polygon statistics are calculated from the original, unfiltered pixels. Color limits use the crop-wide 98th percentile to reduce the influence of a few extremes; values beyond those display limits remain unchanged in the data files.

The red outline marks OSM way 231034663. Cyan dashed outlines mark the six provisional ESA WorldCover 2021 v200 class-40 controls. These geometries remain provisional. The full crop contains other land surfaces, so changes away from the polygons provide spatial context, not ground-truth labels.

Pixel-scale radar differences can reflect speckle, residual alignment, surface moisture, vegetation, and other conditions. A change pattern is not evidence of archaeology or a particular crop. The maps are a way to see where changes occurred and whether they appear confined to the provisional site polygon or spread across the surrounding crop.

In this first comparison, the site’s median unfiltered pixel change is about −0.75 dB in VV and +0.66 dB in VH. The controls differ: C1 changes by about +4.62 dB VV and +8.31 dB VH, while C3 changes by about +0.50 dB VV and −4.16 dB VH. This variation across the surrounding patches means the end-to-end radar changes are not unique to the site. These are summaries of very small polygons (18 site pixels and 25 per control), so individual pixels and medians should be interpreted cautiously.

## Outputs

`data/outputs/spatial_change/` contains the four unfiltered GeoTIFF layers, the four-panel display map, a polygon summary CSV, and metadata:

- `vv_delta_db_2026-05-12_to_2026-08-28.tif`
- `vh_delta_db_2026-05-12_to_2026-08-28.tif`
- `vv_temporal_std_db_9_dates.tif`
- `vh_temporal_std_db_9_dates.tif`
- `spatial_change_maps.png`
- `patch_spatial_change_summary.csv`
- `spatial_change_metadata.json`

Rebuild the figure and compact layers from the checked-in outputs with:

```bash
.venv/bin/python scripts/plot_radar_spatial_change.py
```

To use a different ordered set of saved repeat dates, pass their configs with `--repeat-config`. The final config must still be the August 28, 2026 endpoint because the endpoint comparison is defined against that date.
