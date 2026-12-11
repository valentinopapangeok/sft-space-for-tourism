# Published archaeology reference overlay

## Purpose

This is a visual comparison between existing Sentinel-1 seasonal change maps and archaeological evidence interpreted in an independent published study. It adds context for where radar change occurs. It does not show that Sentinel-1 detects buried remains, and it does not validate any archaeological feature.

The red traces in Figure 14 are the study authors' interpretation of archaeological evidence using aerial imagery and ground-penetrating radar (GPR), displayed over an older city plan. The traces are independent of this Sentinel-1 analysis. They should be treated as approximate reference features, not surveyed boundaries. The study also reports uncertainty in georeferencing older planimetric and aerial-image sources.

## Source and attribution

Vergnano, A., de Vingo, P., Rosso, G., Uggè, S., & Comina, C. (2025). “Integration of satellite and aerial images with multichannel GPR surveys in the archaeological area of Augusta Bagiennorum for an improved description of the urban setting.” *Journal of Applied Geophysics*, 232, 105579. [https://doi.org/10.1016/j.jappgeo.2024.105579](https://doi.org/10.1016/j.jappgeo.2024.105579). Open repository copy: [University of Turin](https://hdl.handle.net/2318/2067470). The paper states that it is licensed CC BY; retain the citation and link when reusing the figure-derived data.

## What is in the map

- Left: VV start-to-end change across the full study crop, with the OSM way 231034663 outline, six provisional cropland controls, and the Figure 14 footprint.
- Middle and right: the interpreted Figure 14 traces over VV and VH change from August 28 minus May 12, 2026.
- Yellow pixels in the exported mask (`published_interpretation_fig14_mask.tif`) are red interpreted-evidence traces classified from the publication figure. Zero means no red trace was detected in that figure; it does not mean archaeology is absent.
- Radar values use a 3 × 3 pixel median only for the displayed panels. The change GeoTIFFs remain unchanged and unfiltered.

The traces were aligned to EPSG:32632 using the printed UTM grid values shown in Figure 14. The affine fit is about 0.50 m per source-image pixel, but this is not the true archaeological survey resolution: it is only the sampling scale of the rasterized paper figure. JPEG quality, line thickness, the figure's own registration, and the red-color threshold all limit positional and boundary accuracy. The output is not suitable for precise measurement or field navigation.

The Figure 14 footprint partly covers the provisional OSM polygon, but the two outlines represent different things: the OSM geometry is an informal place/site outline, while the article traces are selected interpretations from its survey coverage. Neither should be used as ground truth for the other. The radar comparison spans seasons; backscatter can change with soil moisture, vegetation, farming, and other surface conditions. A visual overlap or lack of overlap is not evidence that a radar pattern is archaeological or non-archaeological.

## Radar time-series comparison

![Sentinel-1 time series over published interpretation traces, nearby cells, and provisional field controls](../data/outputs/spatial_change/archaeology_radar_time_series.png)

To check whether the Sentinel-1 time series behaved differently near the interpreted evidence, the saved VV/VH RTC rasters were converted to dB and differenced cell-by-cell against the May 12 baseline. The chart summarizes those changes on all nine acquisition dates through August 28.

- **Trace-touched cells:** the Figure 14 binary mask was averaged onto the 20 m radar grid. Cells with at least 1% mask coverage inside the figure footprint were included (271 cells). This threshold is an exploratory way to avoid counting isolated image-classification specks.
- **Nearby cells:** cells inside the Figure 14 footprint, 40–120 m from the nearest trace-touched cell center, and not themselves trace-touched (422 cells).
- **Cropland controls:** each of the six provisional WorldCover patches contributes one median per date (25 grid cells in each patch). The plotted middle range is across the six patch medians, so each patch has equal weight.

At the August 28 endpoint, median VV change from May 12 was +3.23 dB in trace-touched cells, +1.68 dB nearby, and +1.98 dB across the cropland patch medians. Their middle 50% ranges overlap substantially. For VH, the corresponding medians were −2.71, −3.74, and −4.30 dB, also with overlapping ranges. All groups show broadly similar seasonal movement, including a VV increase around July 11 followed by a decline. This small, single-season comparison does not show a radar pattern unique to the interpreted evidence.

These are descriptive summaries, not a significance test. Neighboring 20 m radar cells are spatially related, and a trace-touched cell still contains mostly surrounding ground. The trace mask itself comes from approximate digitization of a publication figure. The six cropland patches are provisional and are not matched ground-truth controls. Treat the chart as a screening view that can guide follow-up with author GIS, better surveyed archaeology, longer time series, or field data.

## Outputs

- `data/outputs/spatial_change/archaeology_reference_overlay.png` — overview and VV/VH close-ups.
- `data/outputs/spatial_change/published_interpretation_fig14_mask.tif` — approximate EPSG:32632 raster mask; 1 is classified red trace, 0 is no classified red trace, and 255 is NoData.
- `data/outputs/spatial_change/archaeology_reference_metadata.json` — citation, tick values, transformation, pixel count, and caveats.
- `data/outputs/spatial_change/archaeology_radar_time_series.png` — VV/VH seasonal radar comparison.
- `data/outputs/spatial_change/archaeology_radar_time_series.csv` and `archaeology_radar_time_series_metadata.json` — group summaries, definitions, and limitations.

## Recreate from the open article

Download the article PDF from the University of Turin repository above. Extract the page containing Figure 14 with Poppler's `pdfimages` (the repository copy used here has Figure 14 on PDF page 12):

```bash
pdfimages -f 12 -l 12 -j /path/to/article.pdf /tmp/augusta-fig14
```

Use the extracted JPEG named by `pdfimages` as `--figure-image`. It must be the 1653 × 1171 Figure 14 image with the printed UTM grid. From the repository root, run:

```bash
.venv/bin/python scripts/overlay_archaeology_reference.py \
  --figure-image /tmp/augusta-fig14-000.jpg
```

The script reads the already-saved VV/VH change rasters and provisional patch GeoJSON. It does not download data or rerun Sentinel-1 processing. It writes the three outputs listed above.

Rebuild the time-series comparison from the saved nine-date RTC rasters and the georeferenced Figure 14 mask with:

```bash
.venv/bin/python scripts/analyze_archaeology_radar_timeseries.py
```

This analysis also uses only saved outputs; it does not fetch scenes or rerun RTC.
