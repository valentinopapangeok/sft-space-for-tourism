# Repeat-date exploratory analysis

This analysis compares the May 12 baseline with eight later Sentinel-1D scenes while keeping OSM way 231034663 and the six ESA WorldCover-based control polygons fixed and provisional. All nine Sentinel-1 acquisitions use ascending relative orbit 88, IW GRDH dual-pol VV/VH products, Sarsen 0.9.6 gamma-nought RTC, and the same 203 × 203, 20 m EPSG:32632 grid.

## Scene pairs

| Sentinel-1 scene (UTC) | Sentinel-1 UUID | Sentinel-2 reference (UTC) | Offset |
| --- | --- | --- | --- |
| May 12 17:22, baseline | `d12f3501-a6d0-4be4-ac3d-96757e4c288e` | May 12 10:20 | same day |
| May 24 17:22 | `9f905efa-df86-4ce0-add0-18f6fc7c761f` | May 22 10:17 | 2 days before |
| June 5 17:22 | `615259e1-fbfa-45be-bb24-c31f488a8eff` | June 12 10:30 | 7 days after |
| June 17 17:22 | `1caa0c3d-3f12-46e0-a691-24d02f24a731` | June 17 10:25 | same day |
| July 11 17:22 | `afd1ea60-ed7f-445a-8e30-aa50acac5bb8` | July 11 10:20 | same day |
| July 23 17:22 | `fe3afefd-cd67-49b6-83eb-e0b0cfe74c6f` | July 24 10:27 | 1 day after |
| August 4 17:22 | `7a1ea47c-2961-4b0b-aa15-627bc1e143fe` | August 3 10:15 | 1 day before |
| August 16 17:22 | `f50eaec7-456f-4142-9082-b203ca6178a7` | August 16 10:25 | same day |
| August 28 17:22 | `7d0b1fa9-2017-4553-9904-1d86454458d8` | August 30 10:20 | 2 days after |

The June 4 and June 7 Sentinel-2 candidates had clouds or cirrus over some patches, so June 12 was chosen even though it was a week after the June 5 radar acquisition. It has 13.16% catalog cloud cover scene-wide, but local Sentinel-2 scene-classification (SCL) checks show only vegetation or bare-soil classes in the site and six controls. The other selected optical references also have no cloud or shadow classes in those seven patches. Thin-cloud class pixels elsewhere in the crop do not intersect the patches. Cloud screening is local to the sampled polygons; it does not mean every pixel in every crop is cloud-free.

## What the longer series shows

- Site VV moves between roughly −10.4 and −12.8 dB after the baseline; it does not follow one smooth seasonal direction. Site VH reaches its lowest value on August 4 and rises again by late August.
- Sentinel-2 shows a seasonal change over the site: median NDVI falls from about 0.67 in May to about 0.31 in August, then is about 0.40 on August 30. The controls do not all follow the same pattern. For example, C3 changes from high NDVI in May to low NDVI from July onward, while C1 and C5 remain relatively green through most of summer.
- The site has 18 sampled pixels at each date; each control has 25. The small, fixed polygons and the visibly different control trajectories mean controls should be read individually, not averaged as one uniform reference.

In simple terms, we now have same-track radar looks mostly about every 12 days from May to late August, with one 24-day gap between June 17 and July 11, alongside optical views that help describe what the surface looked like. The radar values vary through the season and differ among patches. This is exploratory evidence only: it does not show that Sentinel-1 identifies archaeology, a crop type, or a cause for the observed changes. The OSM boundary and WorldCover controls remain provisional.

## Reproduction and outputs

Keep the secure CDSE credential file outside the repository. Raw product assets are stored under ignored `data/raw/`; repeat outputs use separate dated directories and do not overwrite the baseline. Each repeat directory contains the aligned Sentinel-2 reference and SCL, VV/VH RTC rasters, patch CSV/JSON summaries, quicklook, and a local Sentinel-2 control-screening visual. The final multi-date chart and compact table are in `data/outputs/repeats/2026-08-28/` as `patch_time_series.png` and `patch_time_series.csv`.

For a new date, use its secret-free config in the same stages:

```bash
.venv/bin/python scripts/fetch_repeat_inputs.py --config config/repeat_YYYY-MM-DD.json --credentials /secure/path/input-availability-config.json
.venv/bin/python scripts/prepare_repeat_reference.py --config config/repeat_YYYY-MM-DD.json
.venv/bin/python scripts/process_rtc.py --config config/repeat_YYYY-MM-DD.json --output-dir data/outputs/repeats/YYYY-MM-DD
.venv/bin/python scripts/summarize.py --config config/repeat_YYYY-MM-DD.json --output-dir data/outputs/repeats/YYYY-MM-DD
.venv/bin/python scripts/plot_control_screening.py --config config/repeat_YYYY-MM-DD.json
```

To rebuild the current chart, pass the eight repeat configs to `scripts/plot_trial_timeseries.py` in chronological order. It reads the saved summaries and optical crops; it does not rerun RTC:

```bash
.venv/bin/python scripts/plot_trial_timeseries.py --repeat-config \
  config/repeat_2026-05-24.json config/repeat_2026-06-05.json \
  config/repeat_2026-06-17.json config/repeat_2026-07-11.json \
  config/repeat_2026-07-23.json config/repeat_2026-08-04.json \
  config/repeat_2026-08-16.json config/repeat_2026-08-28.json
```
