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

## Outputs

- `data/outputs/spatial_change/archaeology_reference_overlay.png` — overview and VV/VH close-ups.
- `data/outputs/spatial_change/published_interpretation_fig14_mask.tif` — approximate EPSG:32632 raster mask; 1 is classified red trace, 0 is no classified red trace, and 255 is NoData.
- `data/outputs/spatial_change/archaeology_reference_metadata.json` — citation, tick values, transformation, pixel count, and caveats.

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
