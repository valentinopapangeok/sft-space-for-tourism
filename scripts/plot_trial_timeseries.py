#!/usr/bin/env python3
"""Compare repeat Sentinel-1 and Sentinel-2 patch summaries across dates."""

from __future__ import annotations

import argparse
import csv
import json
import os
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
from rasterio.features import geometry_mask
from rasterio.warp import transform_geom
from shapely.geometry import shape

ROOT = Path(__file__).resolve().parents[1]
BASELINE_DIR = ROOT / "data/outputs"
PATCHES = ROOT / "data/outputs/site_and_controls.geojson"
DEFAULT_REPEAT_CONFIG = ROOT / "config/repeat_2026-05-24.json"
NAMES = ["site", *(f"cropland_{i}" for i in range(1, 7))]
COLORS = {"site": "#d62728", **{f"cropland_{i}": color for i, color in enumerate(
    ("#4c78a8", "#f58518", "#54a24b", "#b279a2", "#eeca3b", "#72b7b2"), 1)}}


def load_summary(directory: Path) -> tuple[dict, dict[str, dict]]:
    metadata = json.loads((directory / "patch_summary.json").read_text(encoding="utf-8"))
    with (directory / "patch_summary.csv").open(encoding="utf-8", newline="") as stream:
        rows = {row["patch_id"]: row for row in csv.DictReader(stream)}
    return metadata, rows


def s2_patch_stats(path: Path, scl_path: Path) -> tuple[dict[str, float], dict[str, float], str]:
    features = json.loads(PATCHES.read_text(encoding="utf-8"))["features"]
    with rasterio.open(path) as src:
        bands, transform, crs = src.read(), src.transform, src.crs
    with rasterio.open(scl_path) as src:
        scl = src.read(1)
    ndvi_stats: dict[str, float] = {}
    veg_fraction: dict[str, float] = {}
    for feature in features:
        props = feature["properties"]
        patch_id = props["patch_id"]
        geom = shape(transform_geom("EPSG:4326", crs.to_string(), feature["geometry"]))
        mask = geometry_mask([geom.__geo_interface__], out_shape=scl.shape,
                             transform=transform, invert=True, all_touched=False)
        red = bands[2][mask].astype(np.float64)
        nir = bands[3][mask].astype(np.float64)
        valid = np.isfinite(red) & np.isfinite(nir) & (red >= 0) & (nir >= 0) & ((red + nir) > 0)
        ndvi = (nir[valid] - red[valid]) / (nir[valid] + red[valid])
        ndvi_stats[patch_id] = float(np.median(ndvi))
        scene_classes = scl[mask]
        veg_fraction[patch_id] = float(np.mean(scene_classes == 4))
    with rasterio.open(path) as src:
        acquired = src.tags().get("ACQUISITION", "unknown")
    return ndvi_stats, veg_fraction, acquired


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeat-config", type=Path, nargs="+", default=[DEFAULT_REPEAT_CONFIG],
                        help="One or more repeat-scene configs in acquisition order.")
    args = parser.parse_args()
    configs = [json.loads(path.read_text(encoding="utf-8")) for path in args.repeat_config]
    repeat_dirs = [ROOT / "data/outputs/repeats" / config["label"] for config in configs]
    records = [load_summary(BASELINE_DIR), *(load_summary(directory) for directory in repeat_dirs)]
    s2_records = [
        s2_patch_stats(directory / "sentinel2_reference_20m.tif", directory / "sentinel2_scl_20m.tif")
        for directory in [BASELINE_DIR, *repeat_dirs]
    ]
    s1_dates = [record[0]["sentinel1_acquired_utc"][:10] for record in records]
    s2_dates = [record[2] for record in s2_records]
    series_labels = [*s1_dates]
    out_dir = repeat_dirs[-1]
    out_png = out_dir / "patch_time_series.png"
    out_csv = out_dir / "patch_time_series.csv"

    with out_csv.open("w", encoding="utf-8", newline="") as stream:
        fields = ["patch_id", *(f"valid_pixels_{date}" for date in s1_dates)]
        for pol in ("vv", "vh"):
            fields += [f"{pol}_median_db_{date}" for date in s1_dates]
        fields += [f"ndvi_median_s2_{date}" for date in s2_dates]
        fields += [f"vegetation_fraction_s2_{date}" for date in s2_dates]
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for patch in NAMES:
            row = {"patch_id": patch}
            for date, (_, summary) in zip(s1_dates, records):
                row[f"valid_pixels_{date}"] = summary[patch]["vv_valid_pixels"]
                for pol in ("vv", "vh"):
                    row[f"{pol}_median_db_{date}"] = float(summary[patch][f"{pol}_median_db"])
            for date, (ndvi, vegetation, _) in zip(s2_dates, s2_records):
                row[f"ndvi_median_s2_{date}"] = ndvi[patch]
                row[f"vegetation_fraction_s2_{date}"] = vegetation[patch]
            writer.writerow(row)

    labels = ["Site", *(f"C{i}" for i in range(1, 7))]
    times = np.arange(len(records))
    fig, axes = plt.subplots(2, 2, figsize=(14.5, 9.2))
    panels = [
        (axes[0, 0], "vv", "S1 VV median (dB)"),
        (axes[0, 1], "vh", "S1 VH median (dB)"),
    ]
    for ax, pol, title in panels:
        for patch, label in zip(NAMES, labels):
            values = [float(summary[patch][f"{pol}_median_db"]) for _, summary in records]
            ax.plot(times, values, marker="o", linewidth=2.8 if patch == "site" else 1.6,
                    markersize=7 if patch == "site" else 5, color=COLORS[patch], label=label)
        ax.set_title(title)
        ax.set_xticks(times, [date[5:] for date in series_labels])
        ax.tick_params(axis="x", labelrotation=40, labelsize=8)
        for tick in ax.get_xticklabels():
            tick.set_horizontalalignment("right")
        ax.grid(axis="y", alpha=0.25)
        ax.spines[["top", "right"]].set_visible(False)

    ax = axes[1, 0]
    for patch, label in zip(NAMES, labels):
        ax.plot(times, [ndvi[patch] for ndvi, _, _ in s2_records], marker="o",
                linewidth=2.8 if patch == "site" else 1.6, markersize=7 if patch == "site" else 5,
                color=COLORS[patch], label=label)
    ax.set_title("S2 median NDVI (green-up indicator)")
    ax.set_xticks(times, [date[5:10] for date in s2_dates])
    ax.tick_params(axis="x", labelrotation=40, labelsize=8)
    for tick in ax.get_xticklabels():
        tick.set_horizontalalignment("right")
    ax.set_ylim(0, 1)
    ax.grid(axis="y", alpha=0.25)
    ax.spines[["top", "right"]].set_visible(False)

    ax = axes[1, 1]
    for patch, label in zip(NAMES, labels):
        ax.plot(times, [vegetation[patch] for _, vegetation, _ in s2_records], marker="o",
                linewidth=2.8 if patch == "site" else 1.6, markersize=7 if patch == "site" else 5,
                color=COLORS[patch], label=label)
    ax.set_title("S2 SCL vegetation share")
    ax.set_xticks(times, [date[5:10] for date in s2_dates])
    ax.tick_params(axis="x", labelrotation=40, labelsize=8)
    for tick in ax.get_xticklabels():
        tick.set_horizontalalignment("right")
    ax.set_ylim(-0.05, 1.05)
    ax.set_ylabel("Fraction of patch pixels")
    ax.grid(axis="y", alpha=0.25)
    ax.spines[["top", "right"]].set_visible(False)

    handles, legend_labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, legend_labels, loc="lower center", ncol=7, frameon=False, bbox_to_anchor=(0.5, 0.025))
    fig.suptitle("Augusta Bagiennorum exploratory time series\nSentinel-1D ascending relative orbit 88; OSM site and WorldCover controls provisional", fontsize=13, y=0.985)
    fig.subplots_adjust(left=0.075, right=0.99, top=0.90, bottom=0.18, hspace=0.30, wspace=0.14)
    fig.savefig(out_png, dpi=180, bbox_inches="tight")
    plt.close(fig)
    print(f"Wrote {out_png.relative_to(ROOT)} and {out_csv.relative_to(ROOT)}")
    print(f"Sentinel-1 dates: {', '.join(s1_dates)}")
    print(f"Sentinel-2 dates: {', '.join(date[:10] for date in s2_dates)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
