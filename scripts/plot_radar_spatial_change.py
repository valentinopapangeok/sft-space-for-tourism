#!/usr/bin/env python3
"""Map pixel-wise Sentinel-1 seasonal change and variability."""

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
from matplotlib.colors import TwoSlopeNorm
from matplotlib.lines import Line2D
from matplotlib.patheffects import Normal, Stroke
from matplotlib.ticker import FuncFormatter
from rasterio.features import geometry_mask
from rasterio.warp import transform_geom
from shapely.geometry import shape

from numpy.lib.stride_tricks import sliding_window_view

ROOT = Path(__file__).resolve().parents[1]
OUTPUTS = ROOT / "data/outputs"
PATCHES = OUTPUTS / "site_and_controls.geojson"
DEFAULT_CONFIGS = [
    ROOT / "config" / f"repeat_{date}.json"
    for date in (
        "2026-05-24", "2026-06-05", "2026-06-17", "2026-07-11",
        "2026-07-23", "2026-08-04", "2026-08-16", "2026-08-28",
    )
]
POLARIZATIONS = ("vv", "vh")


def load_stack(configs: list[dict], polarization: str):
    paths = [OUTPUTS / f"sentinel1_{polarization}_gamma0_rtc.tif"]
    paths.extend(
        OUTPUTS / "repeats" / config["label"] / f"sentinel1_{polarization}_gamma0_rtc.tif"
        for config in configs
    )
    arrays: list[np.ndarray] = []
    profile = None
    dates: list[str] = []
    for path in paths:
        with rasterio.open(path) as src:
            current_profile = src.profile.copy()
            signature = (src.width, src.height, src.crs, src.transform)
            if profile is None:
                profile = (current_profile, signature)
            elif signature != profile[1]:
                raise ValueError(f"Raster grid differs from baseline: {path}")
            power = src.read(1, masked=True).filled(np.nan).astype(np.float64)
            power[power <= 0] = np.nan
            arrays.append(10.0 * np.log10(power))
            dates.append(src.tags().get("ACQUISITION", path.parent.name))
    stack = np.stack(arrays)
    valid = np.isfinite(stack).all(axis=0)
    if not valid.any():
        raise ValueError(f"No common valid pixels for {polarization.upper()}.")
    return stack, valid, profile[0], dates


def describe(array: np.ndarray, mask: np.ndarray) -> dict[str, float | int]:
    values = array[mask & np.isfinite(array)]
    if not values.size:
        return {"valid_pixels": 0}
    return {
        "valid_pixels": int(values.size),
        "median": float(np.median(values)),
        "q25": float(np.quantile(values, 0.25)),
        "q75": float(np.quantile(values, 0.75)),
    }


def median_filter_3x3(array: np.ndarray) -> np.ndarray:
    padded = np.pad(array, 1, mode="edge")
    return np.median(sliding_window_view(padded, (3, 3)), axis=(-2, -1))


def plot_geometry(ax, feature: dict, raster_crs: str) -> None:
    properties = feature["properties"]
    geometry = shape(transform_geom("EPSG:4326", raster_crs, feature["geometry"]))
    patch_id = properties["patch_id"]
    is_site = patch_id == "site"
    color = "#ff3b30" if is_site else "#00e5ff"
    label = "Site" if is_site else f"C{patch_id.rsplit('_', 1)[-1]}"
    polygons = list(geometry.geoms) if geometry.geom_type == "MultiPolygon" else [geometry]
    for polygon in polygons:
        x, y = polygon.exterior.xy
        ax.plot(x, y, color=color, linewidth=1.6, linestyle="-" if is_site else "--",
                path_effects=[Stroke(linewidth=3.0, foreground="#111111"), Normal()], zorder=5)
        for ring in polygon.interiors:
            x, y = ring.xy
            ax.plot(x, y, color=color, linewidth=1.0, zorder=5)
    point = geometry.representative_point()
    ax.annotate(label, (point.x, point.y), xytext=(3, 3), textcoords="offset points",
                fontsize=7, fontweight="bold", color="#111111",
                bbox={"boxstyle": "round,pad=0.18", "facecolor": "white", "alpha": 0.82, "linewidth": 0.3},
                zorder=6)


def write_raster(path: Path, array: np.ndarray, valid: np.ndarray, profile: dict,
                 *, statistic: str, polarization: str, dates: list[str]) -> None:
    output_profile = profile.copy()
    output_profile.update(driver="GTiff", dtype="float32", count=1, nodata=-9999.0,
                          compress="deflate", predictor=3)
    output = np.full(array.shape, -9999.0, dtype=np.float32)
    output[valid & np.isfinite(array)] = array[valid & np.isfinite(array)].astype(np.float32)
    path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(path, "w", **output_profile) as dst:
        dst.write(output, 1)
        dst.update_tags(
            POLARIZATION=polarization.upper(),
            STATISTIC=statistic,
            UNITS="dB",
            DATES=", ".join(date[:10] for date in dates),
            PROCESSING="Sarsen gamma-nought RTC input converted to dB; existing rasters only",
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeat-config", type=Path, nargs="+", default=DEFAULT_CONFIGS,
                        help="Repeat configs in chronological order; default uses all saved dates.")
    parser.add_argument("--output-dir", type=Path, default=OUTPUTS / "spatial_change")
    args = parser.parse_args()
    configs = [json.loads(path.read_text(encoding="utf-8")) for path in args.repeat_config]
    dates = ["2026-05-12", *(config["label"] for config in configs)]
    if dates[-1] != "2026-08-28":
        raise ValueError("The endpoint map expects the saved August 28, 2026 scene as the last date.")

    patches = json.loads(PATCHES.read_text(encoding="utf-8"))["features"]
    raster_sets = {pol: load_stack(configs, pol) for pol in POLARIZATIONS}
    outputs: dict[str, dict[str, np.ndarray]] = {pol: {} for pol in POLARIZATIONS}
    bounds = None
    raster_crs = None

    for pol, (stack, valid, profile, acquisition_dates) in raster_sets.items():
        baseline_to_end = stack[-1] - stack[0]
        temporal_std = np.nanstd(np.where(valid[None, :, :], stack, np.nan), axis=0, ddof=0)
        outputs[pol] = {"change": baseline_to_end, "std": temporal_std}
        raster_crs = profile["crs"].to_string()
        height, width = stack.shape[1:]
        transform = profile["transform"]
        left, top = transform * (0, 0)
        right, bottom = transform * (width, height)
        bounds = (left, right, bottom, top)
        suffix = f"{dates[0]}_to_{dates[-1]}"
        write_raster(args.output_dir / f"{pol}_delta_db_{suffix}.tif", baseline_to_end, valid,
                     profile, statistic="Aug 28 minus May 12 dB", polarization=pol, dates=acquisition_dates)
        write_raster(args.output_dir / f"{pol}_temporal_std_db_{len(dates)}_dates.tif", temporal_std, valid,
                     profile, statistic=f"population standard deviation across {len(dates)} acquisitions in dB",
                     polarization=pol, dates=acquisition_dates)

    fig, axes = plt.subplots(2, 2, figsize=(13.5, 10.5), constrained_layout=False)
    panels = [
        (axes[0, 0], "vv", "change", "VV: Aug 28 minus May 12 (dB)", "RdBu_r"),
        (axes[0, 1], "vh", "change", "VH: Aug 28 minus May 12 (dB)", "RdBu_r"),
        (axes[1, 0], "vv", "std", "VV: temporal standard deviation (dB)", "magma"),
        (axes[1, 1], "vh", "std", "VH: temporal standard deviation (dB)", "magma"),
    ]
    for ax, pol, kind, title, cmap in panels:
        array = outputs[pol][kind]
        display_array = median_filter_3x3(array)
        valid = raster_sets[pol][1]
        if kind == "change":
            limit = max(float(np.nanquantile(np.abs(display_array[valid]), 0.98)), 1.0)
            image = ax.imshow(display_array, extent=bounds, origin="upper", cmap=cmap,
                               norm=TwoSlopeNorm(vmin=-limit, vcenter=0, vmax=limit), interpolation="nearest")
            cbar_label = "Change (dB)"
        else:
            limit = max(float(np.nanquantile(display_array[valid], 0.98)), 0.1)
            image = ax.imshow(display_array, extent=bounds, origin="upper", cmap=cmap, vmin=0, vmax=limit,
                               interpolation="nearest")
            cbar_label = "Std. dev. (dB)"
        ax.set_title(title, fontsize=11)
        ax.set_aspect("equal")
        ax.set_xlabel("UTM Easting (km)")
        ax.set_ylabel("UTM Northing (km)")
        ax.xaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{value / 1000:.1f}"))
        ax.yaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{value / 1000:.1f}"))
        ax.tick_params(labelsize=8)
        ax.grid(color="white", alpha=0.25, linewidth=0.5)
        for feature in patches:
            plot_geometry(ax, feature, raster_crs)
        cbar = fig.colorbar(image, ax=ax, shrink=0.84, pad=0.02)
        cbar.set_label(cbar_label, fontsize=8)
        cbar.ax.tick_params(labelsize=8)

    legend = [
        Line2D([0], [0], color="#ff3b30", linewidth=2.2, label="Provisional OSM site outline"),
        Line2D([0], [0], color="#00e5ff", linewidth=1.8, linestyle="--",
               label="Provisional WorldCover control patches"),
    ]
    fig.legend(handles=legend, loc="lower center", bbox_to_anchor=(0.5, 0.055), ncol=2, frameon=False)
    fig.suptitle("Where Sentinel-1 gamma-nought changed across Augusta Bagiennorum",
                 fontsize=14, y=0.965)
    fig.text(0.5, 0.02,
             f"Top: end-minus-baseline pixel change. Bottom: per-pixel spread across all {len(dates)} dates. "
             "Maps use a 3×3-pixel median filter for display; GeoTIFFs and CSV retain raw values. "
             "Red/blue means increase/decrease; colors use robust crop-wide limits.",
             ha="center", fontsize=9)
    fig.subplots_adjust(left=0.07, right=0.96, top=0.91, bottom=0.14, hspace=0.26, wspace=0.22)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    map_path = args.output_dir / "spatial_change_maps.png"
    fig.savefig(map_path, dpi=180, bbox_inches="tight")
    plt.close(fig)

    csv_path = args.output_dir / "patch_spatial_change_summary.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as stream:
        fields = ["patch_id", "status", "valid_pixels"]
        for pol in POLARIZATIONS:
            for metric in ("delta", "temporal_std"):
                fields.extend([f"{pol}_{metric}_median_db", f"{pol}_{metric}_q25_db", f"{pol}_{metric}_q75_db"])
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for feature in patches:
            properties = feature["properties"]
            geom = shape(transform_geom("EPSG:4326", raster_crs, feature["geometry"]))
            base_profile = raster_sets["vv"][2]
            mask = geometry_mask([geom.__geo_interface__], out_shape=(base_profile["height"], base_profile["width"]),
                                 transform=base_profile["transform"], invert=True, all_touched=False)
            row: dict[str, str | int | float] = {
                "patch_id": properties["patch_id"],
                "status": properties.get("status", "provisional"),
            }
            row["valid_pixels"] = int((mask & raster_sets["vv"][1] & raster_sets["vh"][1]).sum())
            for pol in POLARIZATIONS:
                for kind, prefix in (("change", "delta"), ("std", "temporal_std")):
                    stats = describe(outputs[pol][kind], mask & raster_sets[pol][1])
                    row[f"{pol}_{prefix}_median_db"] = stats.get("median", "")
                    row[f"{pol}_{prefix}_q25_db"] = stats.get("q25", "")
                    row[f"{pol}_{prefix}_q75_db"] = stats.get("q75", "")
            writer.writerow(row)

    metadata = {
        "title": "Pixel-wise Sentinel-1 gamma-nought seasonal change and variability",
        "baseline_date": dates[0],
        "end_date": dates[-1],
        "acquisitions": dates,
        "crs": raster_sets["vv"][2]["crs"].to_string(),
        "grid": {"width": raster_sets["vv"][2]["width"], "height": raster_sets["vv"][2]["height"],
                 "resolution_m": 20},
        "map_display_filter": "3x3 pixel median filter; exported GeoTIFFs and CSV statistics are unfiltered",
        "patches": "OSM way 231034663 and ESA WorldCover 2021 v200 class-40 controls; all provisional",
        "interpretation_note": "Pixel-wise differences may include residual registration, speckle, and surface moisture or vegetation changes; not evidence of archaeology.",
    }
    (args.output_dir / "spatial_change_metadata.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {map_path.relative_to(ROOT)}")
    print(f"Wrote {csv_path.relative_to(ROOT)}")
    print(f"Wrote 4 GeoTIFF change layers and {args.output_dir.relative_to(ROOT)}/spatial_change_metadata.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
