#!/usr/bin/env python3
"""Summarize VV/VH RTC values over the site and provisional controls."""

from __future__ import annotations

import argparse
import csv
from datetime import datetime
import json
import os
from pathlib import Path
import sys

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
GRID_JSON = OUT / "grid.json"
RTC_PATHS = {
    "VV": OUT / "sentinel1_vv_gamma0_rtc.tif",
    "VH": OUT / "sentinel1_vh_gamma0_rtc.tif",
}
S2_PATH = OUT / "sentinel2_reference_20m.tif"
NODATA = -9999.0


def load_features(path: Path = PATCHES) -> list[dict]:
    collection = json.loads(path.read_text(encoding="utf-8"))
    result = []
    for feature in collection["features"]:
        geom = shape(transform_geom("EPSG:4326", "EPSG:32632", feature["geometry"]))
        result.append({"geometry": geom, "properties": feature["properties"]})
    return result


def summarise_values(values: np.ndarray) -> dict:
    values = np.asarray(values, dtype=np.float64)
    values = values[np.isfinite(values) & (values > 0)]
    if not values.size:
        return {"valid_pixels": 0}
    db = 10.0 * np.log10(values)
    return {
        "valid_pixels": int(values.size),
        "mean_linear": float(np.mean(values)),
        "median_linear": float(np.median(values)),
        "std_linear": float(np.std(values, ddof=1)) if values.size > 1 else 0.0,
        "p25_linear": float(np.percentile(values, 25)),
        "p75_linear": float(np.percentile(values, 75)),
        "mean_db": float(np.mean(db)),
        "median_db": float(np.median(db)),
        "std_db": float(np.std(db, ddof=1)) if values.size > 1 else 0.0,
        "p25_db": float(np.percentile(db, 25)),
        "p75_db": float(np.percentile(db, 75)),
    }


def patch_mask(geometry, transform, height: int, width: int) -> np.ndarray:
    return geometry_mask(
        [geometry.__geo_interface__],
        out_shape=(height, width),
        transform=transform,
        invert=True,
        all_touched=False,
    )


def get_extent(transform, width: int, height: int) -> tuple[float, float, float, float]:
    return (
        transform.c,
        transform.c + width * transform.a,
        transform.f + height * transform.e,
        transform.f,
    )


def format_utc(value: str) -> str:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).strftime("%d %b %Y %H:%M UTC")


def overlay_patches(axes, features) -> None:
    for feature in features:
        props, geom = feature["properties"], feature["geometry"]
        if geom.geom_type == "Polygon":
            polygons = [geom]
        else:
            polygons = list(geom.geoms)
        is_site = props.get("patch_id") == "site"
        color = "#ff3b30" if is_site else "#f4d03f"
        for polygon in polygons:
            x, y = polygon.exterior.xy
            for ax in axes:
                ax.plot(x, y, color=color, linewidth=1.6 if is_site else 1.0, linestyle="-" if is_site else "--")
        if not is_site:
            c = geom.centroid
            label = str(props.get("patch_id", "")).replace("cropland_", "C")
            for ax in axes:
                ax.text(c.x, c.y, label, color="black", fontsize=7, ha="center", va="center", bbox={"facecolor": color, "alpha": 0.8, "edgecolor": "none", "pad": 1})


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, help="Optional repeat-scene config; omitted for the original May 12 baseline.")
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    try:
        if args.config:
            config = json.loads(args.config.read_text(encoding="utf-8"))
            s1_meta, s2_meta = config["sentinel1"], config["sentinel2"]
            default_output_dir = OUT / "repeats" / config["label"]
            patch_path = ROOT / config["patches_source"]
            grid_path = ROOT / config["grid_source"]
        else:
            s1_meta = {"product_uuid": "d12f3501-a6d0-4be4-ac3d-96757e4c288e", "acquired_utc": "2026-05-12T17:22:10.615160Z"}
            s2_meta = {"product_uuid": "a5ac8b9e-80c9-477d-96af-6a6dddc8c45b", "acquired_utc": "2026-05-12T10:20:41.024000Z"}
            default_output_dir = OUT
            patch_path = PATCHES
            grid_path = GRID_JSON
        output_dir = args.output_dir or default_output_dir
        if not output_dir.is_absolute():
            output_dir = ROOT / output_dir
        output_dir.mkdir(parents=True, exist_ok=True)
        source_dir = output_dir if args.config else OUT
        patches = load_features(patch_path)
        grid = json.loads(grid_path.read_text(encoding="utf-8"))
        crs = grid["crs"]
        features = patches
        arrays: dict[str, np.ndarray] = {}
        transform = None
        height = width = 0
        for pol, path in RTC_PATHS.items():
            source_path = source_dir / path.name
            with rasterio.open(source_path) as src:
                arrays[pol] = src.read(1)
                transform = src.transform
                height, width = src.height, src.width
                if src.crs.to_string() != crs or src.width != grid["width"] or src.height != grid["height"]:
                    raise RuntimeError(f"{source_path.name} does not match the common grid.")
        assert transform is not None

        rows: list[dict] = []
        detailed: list[dict] = []
        for feature in features:
            geom, props = feature["geometry"], feature["properties"]
            mask = patch_mask(geom, transform, height, width)
            row = {
                "patch_id": props.get("patch_id"),
                "patch_type": props.get("patch_type"),
                "status": props.get("status", "provisional"),
                "source": props.get("source"),
                "cropland_fraction_20m": props.get("cropland_fraction_20m"),
                "distance_from_site_centroid_m": props.get("distance_from_site_centroid_m"),
            }
            per_pol = {}
            for pol, arr in arrays.items():
                valid = mask & np.isfinite(arr) & (arr != NODATA) & (arr > 0)
                stats = summarise_values(arr[valid])
                per_pol[pol] = stats
                for key, value in stats.items():
                    row[f"{pol.lower()}_{key}"] = value
            rows.append(row)
            detailed.append({"patch": props, "statistics": per_pol})

        fields = list(dict.fromkeys(key for row in rows for key in row))
        with (output_dir / "patch_summary.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)

        metadata = {
            "site": "Augusta Bagiennorum",
            "sentinel1_product_uuid": s1_meta["product_uuid"],
            "sentinel1_acquired_utc": s1_meta["acquired_utc"],
            "sentinel1_processor": "Sarsen 0.9.6",
            "rtc": "gamma-nought; linear raster values and dB summary statistics",
            "sentinel2_product_uuid": s2_meta["product_uuid"],
            "sentinel2_acquired_utc": s2_meta["acquired_utc"],
            "grid": {key: grid[key] for key in ("crs", "width", "height", "resolution_m", "transform")},
            "patches_status": "OSM outline and WorldCover cropland controls are provisional",
            "patch_summaries": detailed,
        }
        (output_dir / "patch_summary.json").write_text(json.dumps(metadata, indent=2, allow_nan=False) + "\n", encoding="utf-8")

        with rasterio.open(source_dir / S2_PATH.name) as src:
            s2 = src.read()
            s2_transform = src.transform
            s2_extent = get_extent(src.transform, src.width, src.height)
        fig, axes = plt.subplots(1, 3, figsize=(15, 5), constrained_layout=True)
        rgb = np.stack((s2[2], s2[1], s2[0]), axis=-1)
        rgb_stretched = np.zeros_like(rgb, dtype=np.float32)
        for i in range(3):
            values = rgb[..., i]
            valid = np.isfinite(values) & (values != NODATA)
            lo, hi = np.percentile(values[valid], (2, 98))
            rgb_stretched[..., i] = np.clip((values - lo) / max(hi - lo, 1e-6), 0, 1)
        axes[0].imshow(rgb_stretched, extent=s2_extent, origin="upper")
        axes[0].set_title(f"Sentinel-2 L2A true colour\n{format_utc(s2_meta['acquired_utc'])}")
        for index, pol in enumerate(("VV", "VH"), 1):
            arr = arrays[pol]
            valid = np.isfinite(arr) & (arr != NODATA) & (arr > 0)
            db = np.full(arr.shape, np.nan, dtype=np.float32)
            db[valid] = 10 * np.log10(arr[valid])
            image = axes[index].imshow(db, extent=get_extent(transform, width, height), origin="upper", cmap="gray", vmin=-25, vmax=0)
            axes[index].set_title(f"Sentinel-1 {pol} gamma-nought RTC\n{format_utc(s1_meta['acquired_utc'])} (dB)")
            fig.colorbar(image, ax=axes[index], shrink=0.78, label="dB")
        overlay_patches(axes, features)
        for ax in axes:
            ax.set_xlabel("Easting (m), EPSG:32632")
            ax.set_ylabel("Northing (m)")
            ax.set_aspect("equal")
        fig.suptitle("Augusta Bagiennorum exploratory SFT trial — site and cropland patches provisional", fontsize=12)
        fig.savefig(output_dir / "quicklook.png", dpi=180)
        plt.close(fig)
        print(f"Summaries and quicklook written to {output_dir.relative_to(ROOT)}.")
        return 0
    except Exception as exc:
        print(f"Summary generation failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
