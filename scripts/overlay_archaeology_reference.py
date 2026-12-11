#!/usr/bin/env python3
"""Georeference interpreted traces from a published Augusta Bagiennorum map figure."""

from __future__ import annotations

import argparse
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
from matplotlib.colors import ListedColormap, TwoSlopeNorm
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
from matplotlib.patheffects import Normal, Stroke
from matplotlib.ticker import FuncFormatter
from PIL import Image
from rasterio.transform import array_bounds
from rasterio.warp import transform_geom
from shapely.geometry import shape

ROOT = Path(__file__).resolve().parents[1]
OUTPUTS = ROOT / "data/outputs"
PATCHES = OUTPUTS / "site_and_controls.geojson"
CHANGE_RASTER = OUTPUTS / "spatial_change/vv_delta_db_2026-05-12_to_2026-08-28.tif"


def figure14_transform(image: Image.Image) -> rasterio.Affine:
    """Fit an axis-aligned UTM transform from the UTM ticks printed in Figure 14."""
    if image.size != (1653, 1171):
        raise ValueError(f"Expected the 1653x1171 extracted Figure 14 image; got {image.size}.")
    hsv = np.asarray(image.convert("HSV"))
    hue, saturation, value = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
    orange_grid = (hue > 10) & (hue < 42) & (saturation > 110) & (value > 120)
    x_score = orange_grid.sum(axis=0)
    y_score = orange_grid.sum(axis=1)

    expected_x = [30, 427, 823, 1220, 1616]
    easting = [408400, 408600, 408800, 409000, 409200]
    x_pixels = [max(0, target - 12) + int(np.argmax(x_score[max(0, target - 12):target + 13]))
                for target in expected_x]
    expected_y = [366, 762]
    northing = [4934800, 4934600]
    y_pixels = [max(0, target - 12) + int(np.argmax(y_score[max(0, target - 12):target + 13]))
                for target in expected_y]
    if x_pixels != expected_x or y_pixels != expected_y:
        raise ValueError(f"Could not resolve printed UTM grid ticks: x={x_pixels}, y={y_pixels}.")

    # Pixel coordinates refer to pixel centres. The UTM lines are labelled in Figure 14.
    pixel_centres_x = np.asarray(x_pixels, dtype=float) + 0.5
    pixel_centres_y = np.asarray(y_pixels, dtype=float) + 0.5
    x_scale, x_intercept = np.polyfit(pixel_centres_x, easting, 1)
    y_scale, y_intercept = np.polyfit(pixel_centres_y, northing, 1)
    transform = rasterio.Affine(x_scale, 0, x_intercept - 0.5 * x_scale,
                                0, y_scale, y_intercept - 0.5 * y_scale)
    return transform


def extract_red_interpretation(image: Image.Image) -> np.ndarray:
    """Isolate the red interpreted-evidence traces specified in the figure caption."""
    rgb = np.asarray(image.convert("RGB"), dtype=np.uint8)
    hsv = np.asarray(image.convert("HSV"), dtype=np.uint8)
    hue, saturation = hsv[:, :, 0], hsv[:, :, 1]
    red_hue = (hue < 10) | (hue > 245)
    red_dominant = (rgb[:, :, 0] > rgb[:, :, 1] * 1.08) & (rgb[:, :, 0] > rgb[:, :, 2] * 1.08)
    return red_hue & (saturation > 20) & red_dominant


def draw_patch(ax, feature: dict, crs: str, *, is_site: bool, show_label: bool = True) -> None:
    geometry = shape(transform_geom("EPSG:4326", crs, feature["geometry"]))
    properties = feature["properties"]
    color = "#ff3b30" if is_site else "#00e5ff"
    label = "Provisional OSM site" if is_site else f"C{properties['patch_id'].rsplit('_', 1)[-1]}"
    polygons = list(geometry.geoms) if geometry.geom_type == "MultiPolygon" else [geometry]
    for polygon in polygons:
        x, y = polygon.exterior.xy
        ax.plot(x, y, color=color, linewidth=1.8 if is_site else 1.4,
                linestyle="-" if is_site else "--",
                path_effects=[Stroke(linewidth=3.3, foreground="#111111"), Normal()], zorder=5)
    if is_site and show_label:
        point = geometry.representative_point()
        ax.annotate(label, (point.x, point.y), xytext=(4, 4), textcoords="offset points", fontsize=7,
                    color="#111111", fontweight="bold",
                    bbox={"boxstyle": "round,pad=0.2", "facecolor": "white", "alpha": 0.88, "linewidth": 0.3},
                    zorder=7)


def set_utm_axes(ax) -> None:
    ax.set_xlabel("UTM Easting (km)")
    ax.set_ylabel("UTM Northing (km)")
    ax.xaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{value / 1000:.2f}"))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{value / 1000:.2f}"))
    ax.set_aspect("equal")
    ax.tick_params(labelsize=8)
    ax.grid(color="white", alpha=0.28, linewidth=0.5)
    ax.spines[["top", "right"]].set_visible(False)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--figure-image", type=Path, required=True,
                        help="Extracted Figure 14 image from the open University of Turin repository paper.")
    parser.add_argument("--output-dir", type=Path, default=OUTPUTS / "spatial_change")
    args = parser.parse_args()

    figure = Image.open(args.figure_image).convert("RGB")
    transform = figure14_transform(figure)
    interpreted = extract_red_interpretation(figure)
    if int(interpreted.sum()) < 1000:
        raise ValueError("Too few red interpretation pixels; verify that the input is Figure 14.")

    mask_path = args.output_dir / "published_interpretation_fig14_mask.tif"
    args.output_dir.mkdir(parents=True, exist_ok=True)
    mask_profile = {
        "driver": "GTiff", "width": figure.width, "height": figure.height, "count": 1,
        "dtype": "uint8", "crs": "EPSG:32632", "transform": transform,
        "nodata": 255, "compress": "deflate",
    }
    mask_data = np.where(interpreted, 1, 0).astype(np.uint8)
    with rasterio.open(mask_path, "w", **mask_profile) as dst:
        dst.write(mask_data, 1)
        dst.update_tags(
            SOURCE="Vergnano et al. (2025), Figure 14, Journal of Applied Geophysics 232, 105579",
            DOI="10.1016/j.jappgeo.2024.105579",
            REPOSITORY="https://hdl.handle.net/2318/2067470",
            LICENSE="CC BY (as stated in the open article)",
            CLASS_1="red interpreted archaeological evidence digitized from Figure 14",
            CLASS_0="no red trace detected in this figure; not evidence of archaeological absence",
            GEOREFERENCING="Axis-aligned affine fit to printed UTM 32N grid ticks; approximate figure digitization",
        )

    with rasterio.open(CHANGE_RASTER) as change_ds:
        change = change_ds.read(1, masked=True).filled(np.nan).astype(np.float32)
        change_profile = change_ds.profile.copy()
        change_crs = change_ds.crs.to_string()
        change_bounds = array_bounds(change_ds.height, change_ds.width, change_ds.transform)
    # Light display smoothing only; the VV change raster and published mask are left unchanged.
    padded = np.pad(change, 1, mode="edge")
    from numpy.lib.stride_tricks import sliding_window_view
    change_display = np.median(sliding_window_view(padded, (3, 3)), axis=(-2, -1))
    e_left, n_bottom, e_right, n_top = array_bounds(figure.height, figure.width, transform)
    with rasterio.open(mask_path) as ds:
        evidence = ds.read(1)
        evidence_extent = (e_left, e_right, n_bottom, n_top)

    patches = json.loads(PATCHES.read_text(encoding="utf-8"))["features"]
    site = next(feature for feature in patches if feature["properties"]["patch_id"] == "site")
    controls = [feature for feature in patches if feature["properties"]["patch_id"].startswith("cropland_")]

    extent = (change_profile["transform"].c,
              change_profile["transform"].c + change_profile["width"] * change_profile["transform"].a,
              change_profile["transform"].f + change_profile["height"] * change_profile["transform"].e,
              change_profile["transform"].f)
    limit = max(float(np.nanquantile(np.abs(change_display[np.isfinite(change_display)]), 0.98)), 1.0)
    norm = TwoSlopeNorm(vmin=-limit, vcenter=0, vmax=limit)

    fig, axes = plt.subplots(1, 3, figsize=(16.5, 6.7), gridspec_kw={"width_ratios": [1.1, 1, 1]})
    overview = axes[0]
    overview.imshow(change_display, extent=extent, origin="upper", cmap="RdBu_r", norm=norm,
                    interpolation="nearest")
    overview.set_title("Study-area overview\nVV change: Aug 28 − May 12")
    set_utm_axes(overview)
    draw_patch(overview, site, change_crs, is_site=True)
    for feature in controls:
        draw_patch(overview, feature, change_crs, is_site=False)
    overview.add_patch(Rectangle((e_left, n_bottom), e_right - e_left, n_top - n_bottom,
                                 fill=False, edgecolor="#ffe34d", linewidth=1.8,
                                 linestyle="--", zorder=4))
    overview.legend(handles=[
        Line2D([0], [0], color="#ff3b30", linewidth=2, label="Provisional OSM site"),
        Line2D([0], [0], color="#00e5ff", linewidth=1.5, linestyle="--", label="Provisional controls"),
        Line2D([0], [0], color="#ffe34d", linewidth=1.8, linestyle="--", label="Figure 14 coverage"),
    ], loc="lower left", framealpha=0.92, fontsize=7)

    for ax, polarization in zip(axes[1:], ("VV", "VH")):
        ax.imshow(change_display, extent=extent, origin="upper", cmap="RdBu_r", norm=norm,
                  interpolation="nearest")
        masked_evidence = np.ma.masked_where(evidence != 1, evidence)
        ax.imshow(masked_evidence, extent=evidence_extent, origin="upper",
                  cmap=ListedColormap(["#ffe34d"]), vmin=1, vmax=1, alpha=0.92,
                  interpolation="nearest", zorder=4)
        draw_patch(ax, site, change_crs, is_site=True, show_label=False)
        ax.set_xlim(e_left, e_right)
        ax.set_ylim(n_bottom, n_top)
        ax.set_title(f"Published interpretation over {polarization} change")
        set_utm_axes(ax)

    # The RTC change raster is VV; a separate VH backdrop is loaded for the right detail panel.
    vh_path = OUTPUTS / "spatial_change/vh_delta_db_2026-05-12_to_2026-08-28.tif"
    with rasterio.open(vh_path) as vh_ds:
        vh = vh_ds.read(1, masked=True).filled(np.nan).astype(np.float32)
    vh_pad = np.pad(vh, 1, mode="edge")
    vh_display = np.median(sliding_window_view(vh_pad, (3, 3)), axis=(-2, -1))
    axes[2].images[0].set_data(vh_display)
    vh_limit = max(float(np.nanquantile(np.abs(vh_display[np.isfinite(vh_display)]), 0.98)), 1.0)
    axes[2].images[0].set_norm(TwoSlopeNorm(vmin=-vh_limit, vcenter=0, vmax=vh_limit))
    axes[2].set_title("Published interpretation over VH change")

    for ax, pol_limit, label in ((axes[1], limit, "VV"), (axes[2], vh_limit, "VH")):
        image = ax.images[0]
        colorbar = fig.colorbar(image, ax=ax, shrink=0.77, pad=0.015)
        colorbar.set_label(f"{label} change (dB)", fontsize=8)
        colorbar.ax.tick_params(labelsize=7)
    fig.legend(handles=[
        Line2D([0], [0], color="#ffe34d", linewidth=2.2, label="Interpreted features digitized from Vergnano et al. (2025), Fig. 14"),
        Line2D([0], [0], color="#ff3b30", linewidth=2, label="Provisional OSM boundary"),
    ], loc="lower center", bbox_to_anchor=(0.60, 0.105), ncol=1, frameon=False, fontsize=8)
    fig.suptitle("Radar change with an independent archaeological reference", fontsize=14, y=0.97)
    fig.text(0.52, 0.015,
             "Article traces were digitized from a published map using its printed UTM grid. "
             "The paper notes positional uncertainty in older plans and aerial georeferencing; treat this overlay as approximate.",
             ha="center", fontsize=8)
    fig.subplots_adjust(left=0.055, right=0.985, top=0.86, bottom=0.23, wspace=0.32)
    map_path = args.output_dir / "archaeology_reference_overlay.png"
    fig.savefig(map_path, dpi=180, bbox_inches="tight")
    plt.close(fig)

    metadata = {
        "source": {
            "citation": "Vergnano, A., de Vingo, P., Rosso, G., Uggè, S., & Comina, C. (2025). Integration of satellite and aerial images with multichannel GPR surveys in the archaeological area of Augusta Bagiennorum for an improved description of the urban setting. Journal of Applied Geophysics, 232, 105579.",
            "doi": "https://doi.org/10.1016/j.jappgeo.2024.105579",
            "open_repository": "https://hdl.handle.net/2318/2067470",
            "license": "CC BY, as stated in the article",
            "source_figure": "Figure 14: interpreted archaeological evidence from aerial-image interpretation and GPR over a city-plan map.",
        },
        "digitization": {
            "input_image": args.figure_image.name,
            "method": "Red-hue classification of the interpreted-evidence overlay in Figure 14.",
            "red_pixels": int(interpreted.sum()),
            "pixel_size_m": [float(transform.a), float(-transform.e)],
            "crs": "EPSG:32632",
            "utm_tick_pixels": {"easting": [30, 427, 823, 1220, 1616], "northing": [366, 762]},
            "utm_tick_values_m": {"easting": [408400, 408600, 408800, 409000, 409200],
                                  "northing": [4934800, 4934600]},
            "caveat": "This is a rasterized digitization of a publication figure, not an author-provided GIS layer. Its accuracy is limited by the source figure and its georeferencing. The article reports possible error in the earlier city plan and aerial-image registration.",
        },
        "radar_background": {
            "source": "Existing Sarsen 0.9.6 Sentinel-1D gamma-nought RTC products",
            "comparison": "2026-08-28 minus 2026-05-12 VV/VH in dB",
            "display_filter": "3x3-pixel median filter on radar background for display only",
        },
    }
    (args.output_dir / "archaeology_reference_metadata.json").write_text(
        json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    print(f"Georeferenced {int(interpreted.sum())} interpreted-evidence pixels to {mask_path.relative_to(ROOT)}")
    print(f"Wrote {map_path.relative_to(ROOT)} and archaeology_reference_metadata.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
