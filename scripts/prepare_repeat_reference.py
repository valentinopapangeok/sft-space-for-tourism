#!/usr/bin/env python3
"""Align one repeat Sentinel-2 reference and SCL raster to the trial grid."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

os.environ.setdefault("GDAL_CACHEMAX", "256")

import numpy as np
import rasterio
from affine import Affine
from rasterio.warp import Resampling, reproject

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/cdse"
GRID_PATH = ROOT / "data/outputs/grid.json"
NODATA = -9999.0
BANDS = ("B02", "B03", "B04", "B8A")
BAND_ID_TO_NAME = {1: "B02", 2: "B03", 3: "B04", 8: "B8A"}


def get_scaling(metadata_path: Path) -> tuple[float, dict[str, int]]:
    root = ET.parse(metadata_path).getroot()
    quantification = next(
        (int(item.text) for item in root.iter() if item.tag.endswith("BOA_QUANTIFICATION_VALUE")),
        10000,
    )
    offsets: dict[str, int] = {}
    for item in root.iter():
        if item.tag.endswith("BOA_ADD_OFFSET"):
            name = BAND_ID_TO_NAME.get(int(item.attrib.get("band_id", "-1")))
            if name:
                offsets[name] = int(item.text or "0")
    return float(quantification), offsets


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / "config/repeat_2026-05-24.json")
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    try:
        cfg = json.loads(args.config.read_text(encoding="utf-8"))
        s2 = cfg["sentinel2"]
        output_dir = args.output_dir or (ROOT / "data/outputs/repeats" / cfg["label"])
        output_dir.mkdir(parents=True, exist_ok=True)
        grid = json.loads(GRID_PATH.read_text(encoding="utf-8"))
        t = grid["transform"]
        transform = Affine(t[1], t[2], t[0], t[4], t[5], t[3])
        root = RAW / s2["product_name"]
        granule_name = s2.get("granule")
        if not granule_name:
            granules = sorted((root / "GRANULE").glob(f"L2A_{s2['tile']}_*"))
            if len(granules) != 1:
                raise RuntimeError(f"Expected one Sentinel-2 granule for {s2['tile']}; found {len(granules)}.")
            granule_name = granules[0].name
        granule = root / "GRANULE" / granule_name / "IMG_DATA" / "R20m"
        timestamp = s2["product_name"].split("_", 3)[2]
        quantification, offsets = get_scaling(root / "MTD_MSIL2A.xml")

        reflectance_path = output_dir / "sentinel2_reference_20m.tif"
        profile = {
            "driver": "GTiff", "width": grid["width"], "height": grid["height"],
            "count": len(BANDS), "dtype": "float32", "crs": grid["crs"],
            "transform": transform, "nodata": NODATA, "compress": "DEFLATE", "predictor": 3,
        }
        with rasterio.open(reflectance_path, "w", **profile) as dst:
            for index, name in enumerate(BANDS, 1):
                source_path = granule / f"{s2['tile']}_{timestamp}_{name}_20m.jp2"
                data = np.full((grid["height"], grid["width"]), NODATA, dtype=np.float32)
                with rasterio.open(source_path) as src:
                    reproject(
                        source=rasterio.band(src, 1), destination=data,
                        src_transform=src.transform, src_crs=src.crs, src_nodata=0,
                        dst_transform=transform, dst_crs=grid["crs"], dst_nodata=NODATA,
                        resampling=Resampling.bilinear, init_dest_nodata=True,
                    )
                valid = data != NODATA
                data[valid] = (data[valid] + offsets.get(name, 0)) / quantification
                dst.write(data, index)
                dst.set_band_description(index, f"{name} BOA reflectance")
            dst.update_tags(
                ACQUISITION=s2["acquired_utc"], PRODUCT_UUID=s2["product_uuid"],
                SENTINEL2_TILE=s2["tile"],
                SCALING="(DN + BOA_ADD_OFFSET) / BOA_QUANTIFICATION_VALUE",
                BOA_QUANTIFICATION_VALUE=str(int(quantification)),
                ALIGNED_TO_GRID=cfg["grid_source"],
            )

        scl_path = output_dir / "sentinel2_scl_20m.tif"
        scl_data = np.zeros((grid["height"], grid["width"]), dtype=np.uint8)
        scl_source = granule / f"{s2['tile']}_{timestamp}_SCL_20m.jp2"
        with rasterio.open(scl_source) as src:
            reproject(
                source=rasterio.band(src, 1), destination=scl_data,
                src_transform=src.transform, src_crs=src.crs, src_nodata=0,
                dst_transform=transform, dst_crs=grid["crs"], dst_nodata=0,
                resampling=Resampling.nearest, init_dest_nodata=True,
            )
        with rasterio.open(
            scl_path, "w", driver="GTiff", width=grid["width"], height=grid["height"],
            count=1, dtype="uint8", crs=grid["crs"], transform=transform,
            nodata=0, compress="DEFLATE",
        ) as dst:
            dst.write(scl_data, 1)
            dst.set_band_description(1, "Sentinel-2 scene classification layer")
            dst.update_tags(ACQUISITION=s2["acquired_utc"], PRODUCT_UUID=s2["product_uuid"], SENTINEL2_TILE=s2["tile"])

        print(f"Repeat Sentinel-2 reference aligned to {grid['width']}x{grid['height']} common grid: {output_dir.relative_to(ROOT)}")
        return 0
    except Exception as exc:
        print(f"Repeat reference preparation failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
