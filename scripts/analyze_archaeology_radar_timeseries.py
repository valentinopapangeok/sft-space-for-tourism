#!/usr/bin/env python3
"""Compare saved Sentinel-1 time series over published interpretation traces and nearby areas."""

from __future__ import annotations

import csv
import json
import os
from datetime import date
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", "/tmp/sft-matplotlib")
Path(os.environ["MPLCONFIGDIR"]).mkdir(parents=True, exist_ok=True)
os.environ.setdefault("XDG_CACHE_HOME", "/tmp/sft-matplotlib-cache")
Path(os.environ["XDG_CACHE_HOME"]).mkdir(parents=True, exist_ok=True)

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import rasterio
from rasterio.features import rasterize
from rasterio.warp import Resampling, reproject, transform_geom

ROOT = Path(__file__).resolve().parents[1]
OUTPUTS = ROOT / "data/outputs"
MASK = OUTPUTS / "spatial_change/published_interpretation_fig14_mask.tif"
PATCHES = OUTPUTS / "site_and_controls.geojson"
OUT = OUTPUTS / "spatial_change"
TRACE_COVERAGE_THRESHOLD = 0.01
NEAR_MIN_M = 40
NEAR_MAX_M = 120


def shifted(source: np.ndarray, dy: int, dx: int) -> tuple[slice, slice, slice, slice]:
    """Return aligned source and destination slices for a grid offset."""
    height, width = source.shape
    sy0, sy1 = max(0, -dy), min(height, height - dy)
    sx0, sx1 = max(0, -dx), min(width, width - dx)
    return slice(sy0, sy1), slice(sx0, sx1), slice(sy0 + dy, sy1 + dy), slice(sx0 + dx, sx1 + dx)


def cells_within_offsets(source: np.ndarray, offsets: list[tuple[int, int]]) -> np.ndarray:
    result = np.zeros_like(source, dtype=bool)
    for dy, dx in offsets:
        sy, sx, dy_slice, dx_slice = shifted(source, dy, dx)
        result[dy_slice, dx_slice] |= source[sy, sx]
    return result


def spread(values: np.ndarray) -> tuple[float, float, float]:
    values = values[np.isfinite(values)]
    if not values.size:
        return float("nan"), float("nan"), float("nan")
    q25, median, q75 = np.quantile(values, [0.25, 0.5, 0.75])
    return float(q25), float(median), float(q75)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    # The RTC rasters are already co-registered on the exact same 20 m grid.
    scenes = [(date(2026, 5, 12), OUTPUTS)]
    scenes.extend(
        (date.fromisoformat(path.parent.name), path.parent)
        for path in sorted((OUTPUTS / "repeats").glob("*/sentinel1_vv_gamma0_rtc.tif"))
    )
    scenes.sort(key=lambda item: item[0])
    if len(scenes) != 9 or scenes[0][0] != date(2026, 5, 12):
        raise ValueError(f"Expected the saved May 12 baseline and eight repeat scenes; found {len(scenes)} scenes.")

    with rasterio.open(OUTPUTS / "sentinel1_vv_gamma0_rtc.tif") as reference:
        transform, crs = reference.transform, reference.crs
        shape = (reference.height, reference.width)
        baseline_values: dict[str, np.ndarray] = {}
        for polarization in ("vv", "vh"):
            data = reference.read(1, masked=True).filled(np.nan).astype(np.float32)
            baseline_values[polarization] = np.where(data > 0, 10 * np.log10(data), np.nan)

    with rasterio.open(MASK) as source:
        source_trace = (source.read(1) == 1).astype(np.float32)
        source_coverage = np.ones(source_trace.shape, dtype=np.float32)
        trace_fraction = np.zeros(shape, dtype=np.float32)
        figure_fraction = np.zeros(shape, dtype=np.float32)
        reproject(source_trace, trace_fraction, src_transform=source.transform, src_crs=source.crs,
                  dst_transform=transform, dst_crs=crs, resampling=Resampling.average)
        reproject(source_coverage, figure_fraction, src_transform=source.transform, src_crs=source.crs,
                  dst_transform=transform, dst_crs=crs, resampling=Resampling.average)

    in_figure = figure_fraction >= 0.99
    trace_cells = (trace_fraction >= TRACE_COVERAGE_THRESHOLD) & in_figure
    # Use an annulus around trace-cell centres so a 20 m radar pixel is not compared with itself or
    # its immediate neighbors. Distances are quantized to the 20 m cell-centre grid.
    outer_offsets = [(dy, dx) for dy in range(-6, 7) for dx in range(-6, 7)
                     if np.hypot(dy, dx) <= NEAR_MAX_M / 20]
    inner_offsets = [(dy, dx) for dy in range(-2, 3) for dx in range(-2, 3)
                     if np.hypot(dy, dx) < NEAR_MIN_M / 20]
    within_outer = cells_within_offsets(trace_cells, outer_offsets)
    closer_than_minimum = cells_within_offsets(trace_cells, inner_offsets)
    near_cells = within_outer & ~closer_than_minimum & in_figure & ~trace_cells

    with rasterio.open(OUTPUTS / "sentinel1_vv_gamma0_rtc.tif") as reference:
        patches = json.loads(PATCHES.read_text(encoding="utf-8"))["features"]
        control_masks: dict[str, np.ndarray] = {}
        for feature in patches:
            patch_id = feature["properties"]["patch_id"]
            if not patch_id.startswith("cropland_"):
                continue
            geometry = transform_geom("EPSG:4326", crs.to_string(), feature["geometry"])
            control_masks[patch_id] = rasterize(
                [(geometry, 1)], out_shape=shape, transform=transform,
                fill=0, all_touched=False, dtype="uint8",
            ).astype(bool)

    groups: dict[str, dict[str, np.ndarray]] = {
        "Cells touched by published traces": {"mask": trace_cells},
        "Nearby (40–120 m)": {"mask": near_cells},
    }
    records: list[dict[str, object]] = []
    plotted: dict[str, dict[str, list[tuple[float, float, float]]]] = {
        pol: {name: [] for name in (*groups, "Cropland controls (patch medians)")}
        for pol in ("vv", "vh")
    }
    control_patch_counts: dict[str, dict[str, int]] = {}

    for scene_date, directory in scenes:
        date_text = scene_date.isoformat()
        control_patch_counts[date_text] = {}
        for polarization in ("vv", "vh"):
            raster_path = directory / f"sentinel1_{polarization}_gamma0_rtc.tif"
            with rasterio.open(raster_path) as source:
                if source.transform != transform or source.crs != crs or (source.height, source.width) != shape:
                    raise ValueError(f"Raster grid differs from baseline: {raster_path}")
                linear = source.read(1, masked=True).filled(np.nan).astype(np.float32)
            db = np.where(linear > 0, 10 * np.log10(linear), np.nan)
            delta = db - baseline_values[polarization]

            for group_name, definition in groups.items():
                values = delta[definition["mask"]]
                q25, median, q75 = spread(values)
                plotted[polarization][group_name].append((q25, median, q75))
                records.append({
                    "date": date_text, "polarization": polarization.upper(), "group": group_name,
                    "sample_count": int(np.isfinite(values).sum()), "sample_unit": "20 m radar cells",
                    "q25_delta_db": q25, "median_delta_db": median, "q75_delta_db": q75,
                })

            patch_deltas = []
            for patch_id, mask in sorted(control_masks.items()):
                valid = mask & np.isfinite(delta)
                control_patch_counts[date_text][patch_id] = int(valid.sum())
                patch_deltas.append(float(np.median(delta[valid])) if valid.any() else float("nan"))
            patch_deltas_array = np.asarray(patch_deltas, dtype=np.float64)
            q25, median, q75 = spread(patch_deltas_array)
            plotted[polarization]["Cropland controls (patch medians)"].append((q25, median, q75))
            records.append({
                "date": date_text, "polarization": polarization.upper(),
                "group": "Cropland controls (patch medians)",
                "sample_count": int(np.isfinite(patch_deltas_array).sum()),
                "sample_unit": "provisional field patch medians",
                "q25_delta_db": q25, "median_delta_db": median, "q75_delta_db": q75,
            })

    with (OUT / "archaeology_radar_time_series.csv").open("w", encoding="utf-8", newline="") as stream:
        fields = ["date", "polarization", "group", "sample_count", "sample_unit",
                  "q25_delta_db", "median_delta_db", "q75_delta_db"]
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)

    colors = {
        "Cells touched by published traces": "#ad3039",
        "Nearby (40–120 m)": "#2878a5",
        "Cropland controls (patch medians)": "#4e8c4a",
    }
    dates = [scene_date.isoformat() for scene_date, _ in scenes]
    fig, axes = plt.subplots(1, 2, figsize=(12.8, 5.2), sharey=True)
    for ax, polarization in zip(axes, ("vv", "vh")):
        for group_name, series in plotted[polarization].items():
            values = np.asarray(series)
            ax.plot(dates, values[:, 1], marker="o", linewidth=2, markersize=4,
                    label=group_name, color=colors[group_name])
            ax.fill_between(dates, values[:, 0], values[:, 2], color=colors[group_name], alpha=0.16)
        ax.axhline(0, color="#444444", linewidth=0.8, linestyle="--")
        ax.set_title(f"Sentinel-1 {polarization.upper()}")
        ax.set_xticks(range(len(dates)), [d[5:] for d in dates], rotation=40, ha="right")
        ax.grid(axis="y", alpha=0.25)
        ax.spines[["top", "right"]].set_visible(False)
        ax.set_xlabel("2026 acquisition date")
    axes[0].set_ylabel("Backscatter change from May 12 (dB)\nmedian and interquartile range")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", bbox_to_anchor=(0.5, 0.02), ncol=1,
               frameon=False, fontsize=8)
    fig.suptitle("Seasonal radar change near published archaeological interpretations\n"
                 "20 m cells; approximate Figure 14 traces and provisional field controls", fontsize=12)
    fig.text(0.5, 0.005,
             "Bands show the middle 50% of samples. Nearby cells are 40–120 m from trace cells; "
             "each control patch contributes one median. Groups are exploratory, not ground truth.",
             ha="center", fontsize=7.5)
    fig.subplots_adjust(left=0.09, right=0.98, top=0.82, bottom=0.34, wspace=0.08)
    chart_path = OUT / "archaeology_radar_time_series.png"
    fig.savefig(chart_path, dpi=180, bbox_inches="tight")
    plt.close(fig)

    metadata = {
        "source_mask": "published_interpretation_fig14_mask.tif",
        "radar_inputs": [
            {"date": d.isoformat(), "vv": str((directory / "sentinel1_vv_gamma0_rtc.tif").relative_to(ROOT)),
             "vh": str((directory / "sentinel1_vh_gamma0_rtc.tif").relative_to(ROOT))}
            for d, directory in scenes
        ],
        "comparison": "For each radar cell, 10*log10(gamma0) on each date minus that cell's May 12 baseline value.",
        "grid": {"crs": crs.to_string(), "resolution_m": 20, "shape": list(shape)},
        "groups": {
            "published_traces": {
                "definition": "Radar cells touched by the mean-resampled Figure 14 binary mask, restricted to fully covered Figure 14 cells; retain cells with at least 1% mask coverage.",
                "mask_coverage_threshold": TRACE_COVERAGE_THRESHOLD,
                "radar_cells": int(trace_cells.sum()),
            },
            "nearby": {
                "definition": "Figure 14-covered cells 40–120 m from the center of a trace cell, excluding trace cells.",
                "minimum_distance_m": NEAR_MIN_M, "maximum_distance_m": NEAR_MAX_M,
                "radar_cells": int(near_cells.sum()),
            },
            "cropland_controls": {
                "definition": "Median per provisional ESA WorldCover field patch; group spread is across patch medians.",
                "patch_ids": sorted(control_masks),
                "valid_cells_by_date": control_patch_counts,
            },
        },
        "limits": [
            "The published traces are digitized approximately from a rasterized map figure, not supplied as source GIS.",
            "Sentinel-1 cells are 20 m; a cell touching a trace still includes surrounding ground.",
            "Nearby cells are local spatial context and cropland patches are remote provisional controls, not matched field truth.",
            "Adjacent radar cells are spatially correlated; sample counts are not independent replicates.",
            "Seasonal backscatter changes may reflect vegetation, moisture, farming, and other surface conditions. No formal significance test or archaeological detection claim is made.",
        ],
    }
    (OUT / "archaeology_radar_time_series_metadata.json").write_text(
        json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    print(f"Trace cells: {int(trace_cells.sum())}; nearby cells: {int(near_cells.sum())}; "
          f"cropland control patches: {len(control_masks)}")
    print(f"Wrote {chart_path.relative_to(ROOT)}, archaeology_radar_time_series.csv, and metadata.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
