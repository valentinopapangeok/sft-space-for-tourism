#!/usr/bin/env python3
"""Visualize Sentinel-2 scene classes and greenness over provisional patches."""

from __future__ import annotations

import argparse
import json
import os
from collections import Counter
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
OUT = ROOT / "data/outputs"
PATCHES = OUT / "site_and_controls.geojson"
S2_PATH = OUT / "sentinel2_reference_20m.tif"
SCL_PATH = OUT / "sentinel2_scl_20m.tif"
SCL_LABELS = {4: "Vegetation", 5: "Bare soil"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, help="Optional repeat-scene config; omitted for the original May 12 baseline.")
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    config = json.loads(args.config.read_text(encoding="utf-8")) if args.config else None
    output_dir = args.output_dir or (OUT / "repeats" / config["label"] if config else OUT)
    if not output_dir.is_absolute():
        output_dir = ROOT / output_dir
    patch_path = ROOT / config["patches_source"] if config else PATCHES
    s2_path = output_dir / S2_PATH.name if config else S2_PATH
    scl_path = output_dir / SCL_PATH.name if config else SCL_PATH
    image_path = output_dir / "control_s2_screening.png"
    features = json.loads(patch_path.read_text(encoding="utf-8"))["features"]
    with rasterio.open(s2_path) as src:
        bands = src.read()
        transform = src.transform
        crs = src.crs
    with rasterio.open(scl_path) as src:
        scl = src.read(1)
        if src.crs != crs or src.transform != transform or src.shape != scl.shape:
            raise RuntimeError("Sentinel-2 reflectance and SCL grids do not match.")

    fig, axes = plt.subplots(1, 2, figsize=(12, 5.5), constrained_layout=True)
    names = []
    counts_by_class: list[Counter] = []
    ndvi_stats: list[tuple[float, float, float]] = []
    sample_counts: list[int] = []
    for feature in features:
        props = feature["properties"]
        geom = shape(transform_geom("EPSG:4326", crs.to_string(), feature["geometry"]))
        mask = geometry_mask([geom.__geo_interface__], out_shape=scl.shape,
                             transform=transform, invert=True, all_touched=False)
        pixel_classes = scl[mask]
        counts_by_class.append(Counter(pixel_classes.tolist()))
        red = bands[2][mask].astype(np.float64)
        nir = bands[3][mask].astype(np.float64)
        valid = np.isfinite(red) & np.isfinite(nir) & (red >= 0) & (nir >= 0) & ((red + nir) > 0)
        ndvi = (nir[valid] - red[valid]) / (nir[valid] + red[valid])
        ndvi_stats.append((float(np.median(ndvi)), float(np.min(ndvi)), float(np.max(ndvi))))
        sample_counts.append(int(valid.sum()))
        names.append("Site" if props["patch_id"] == "site" else props["patch_id"].replace("cropland_", "C"))

    y = np.arange(len(names))
    color_by_class = {4: "#4e9a51", 5: "#c9a66b"}
    left = np.zeros(len(names), dtype=float)
    for code in (4, 5):
        vals = np.array([counts.get(code, 0) for counts in counts_by_class])
        axes[0].barh(y, vals, left=left, color=color_by_class[code], label=f"SCL {code}: {SCL_LABELS[code]}")
        left += vals
    other = np.array([sum(v for k, v in counts.items() if k not in SCL_LABELS) for counts in counts_by_class])
    if np.any(other):
        axes[0].barh(y, other, left=left, color="#8d8d8d", label="Other SCL classes")
    axes[0].set_yticks(y, names)
    axes[0].invert_yaxis()
    axes[0].set_xlim(0, max(25, int(left.max() + other.max())))
    axes[0].set_xlabel("20 m pixels in patch")
    axes[0].set_title("Sentinel-2 scene class")
    axes[0].legend(loc="lower right", fontsize=8)
    for index, n in enumerate(sample_counts):
        axes[0].text(n + 0.3, index, f"n={n}", va="center", fontsize=8)

    medians = np.array([item[0] for item in ndvi_stats])
    lows = np.array([item[1] for item in ndvi_stats])
    highs = np.array([item[2] for item in ndvi_stats])
    axes[1].errorbar(medians, y, xerr=[medians - lows, highs - medians], fmt="o",
                     color="#356b9a", ecolor="#8ab0d4", capsize=3, markersize=6)
    axes[1].set_yticks(y, names)
    axes[1].invert_yaxis()
    axes[1].set_xlim(0, 1)
    axes[1].set_xlabel("NDVI (median dot; range line)")
    axes[1].set_title("Sentinel-2 greenness")
    axes[1].grid(axis="x", alpha=0.25)
    for ax in axes:
        ax.spines[["top", "right"]].set_visible(False)

    fig.suptitle("May 12, 2026 Sentinel-2 screen · patch labels and controls remain provisional\nSCL classes describe the image, not crop type; bare soil may still be a cropland field", fontsize=12)
    fig.savefig(image_path, dpi=180)
    plt.close(fig)

    print("patch,valid_pixels,vegetation_scl4,bare_soil_scl5,other_scl,ndvi_median,ndvi_min,ndvi_max")
    for name, counts, stats, n in zip(names, counts_by_class, ndvi_stats, sample_counts):
        other_count = sum(v for k, v in counts.items() if k not in SCL_LABELS)
        print(f"{name},{n},{counts.get(4, 0)},{counts.get(5, 0)},{other_count},{stats[0]:.3f},{stats[1]:.3f},{stats[2]:.3f}")
    print(f"Wrote {image_path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
