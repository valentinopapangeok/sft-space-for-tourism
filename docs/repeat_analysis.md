# Repeat-date exploratory analysis

This adds two Sentinel-1D repeats to the May 12 baseline while keeping the original OSM way 231034663 and the six WorldCover-based control polygons fixed and provisional. All three Sentinel-1 acquisitions use the same ascending relative orbit 88, dual-pol IW GRDH products, and the same 203 × 203, 20 m EPSG:32632 output grid.

## Scene pairs

| Sentinel-1 RTC scene | Sentinel-2 reference | Pairing note |
| --- | --- | --- |
| May 12, 2026 17:22 UTC, baseline | May 12, 2026 10:20 UTC | Same-day reference; baseline pair. |
| May 24, 2026 17:22 UTC, UUID `9f905efa-df86-4ce0-add0-18f6fc7c761f` | May 22, 2026 10:17 UTC, UUID `e25feb75-3937-4fa4-a5df-892ec8762027` | Same Sentinel-1D platform and pass; Sentinel-2 is two days earlier and clear over the seven patches. |
| June 5, 2026 17:22 UTC, UUID `615259e1-fbfa-45be-bb24-c31f488a8eff` | June 12, 2026 10:30 UTC, UUID `efd9515c-e445-424a-80cd-dcbf85ede15b` | Sentinel-2 is seven days later. The closer June 4 and June 7 Sentinel-2 scenes had clouds or cirrus over some patches; June 12 was clear over all seven. |

The June 12 Sentinel-2 scene has 13.16% catalog cloud cover across the full scene, but the local SCL pixels over the site and controls are only vegetation or bare soil. This is why the local patch check is used alongside the catalog percentage.

## What the three dates show

- The site VV median moved from about −10.8 dB to −11.0 dB to −11.7 dB. By June 5, several controls were brighter than the site.
- The site VH median moved from about −17.5 dB to −17.9 dB to −18.6 dB. Some controls changed by several dB over the same dates.
- Sentinel-2 conditions varied by patch. The site NDVI decreased across the three references, while C5 changed from mostly bare-soil SCL pixels on May 12 to almost entirely vegetation on May 22 and entirely vegetation on June 12. C1 and C6 also greened by June 12.

This is a useful exploratory result: the radar response changes differently across the site and individual controls, and the controls themselves are not one uniform baseline. It does not show that the radar signal identifies archaeology or any specific crop. The polygons are small, provisional, and only three radar dates are available. The Sentinel-2 reference dates are not simultaneous with both later radar scenes.

## Reproduction

Keep the secure CDSE credential file outside the repository. Raw product assets are stored under ignored `data/raw/`; repeat outputs use separate dated directories and do not overwrite the baseline.

```bash
.venv/bin/python scripts/fetch_repeat_inputs.py --config config/repeat_2026-05-24.json --credentials /secure/path/input-availability-config.json
.venv/bin/python scripts/prepare_repeat_reference.py --config config/repeat_2026-05-24.json
.venv/bin/python scripts/process_rtc.py --config config/repeat_2026-05-24.json --output-dir data/outputs/repeats/2026-05-24
.venv/bin/python scripts/summarize.py --config config/repeat_2026-05-24.json --output-dir data/outputs/repeats/2026-05-24
.venv/bin/python scripts/plot_control_screening.py --config config/repeat_2026-05-24.json

.venv/bin/python scripts/fetch_repeat_inputs.py --config config/repeat_2026-06-05.json --credentials /secure/path/input-availability-config.json
.venv/bin/python scripts/prepare_repeat_reference.py --config config/repeat_2026-06-05.json
.venv/bin/python scripts/process_rtc.py --config config/repeat_2026-06-05.json --output-dir data/outputs/repeats/2026-06-05
.venv/bin/python scripts/summarize.py --config config/repeat_2026-06-05.json --output-dir data/outputs/repeats/2026-06-05
.venv/bin/python scripts/plot_control_screening.py --config config/repeat_2026-06-05.json
.venv/bin/python scripts/plot_trial_timeseries.py --repeat-config config/repeat_2026-05-24.json config/repeat_2026-06-05.json
```

The time-series chart and compact table are written under `data/outputs/repeats/2026-06-05/` as `patch_time_series.png` and `patch_time_series.csv`. Each dated repeat directory also contains aligned Sentinel-2 and RTC rasters, patch summaries, a quicklook, and an SCL/NDVI screening chart.
