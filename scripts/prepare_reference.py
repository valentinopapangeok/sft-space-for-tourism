#!/usr/bin/env python3
"""Build the 20 m Sentinel-2 reference, aligned DEM, and provisional patches."""

from __future__ import annotations

import json
from math import atan2, degrees, hypot
import os
from pathlib import Path
import shutil
import sys
import xml.etree.ElementTree as ET

import numpy as np
import rasterio
from affine import Affine
from pyproj import CRS
from rasterio.enums import Resampling
from rasterio.warp import reproject, transform_geom
from shapely.geometry import Polygon, box, mapping
import requests

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw"
OUT = ROOT / "data/outputs"
S2_ROOT = "S2A_MSIL2A_20260512T102041_N0512_R065_T32TMQ_20260512T181520.SAFE"
S2_GRANULE = "L2A_T32TMQ_A056862_20260512T102805"
S2_BASE = RAW / "cdse" / S2_ROOT / "GRANULE" / S2_GRANULE / "IMG_DATA" / "R20m"
S2_METADATA = RAW / "cdse" / S2_ROOT / "MTD_MSIL2A.xml"
SRTM_HGT = RAW / "dem" / "N44E007.hgt"
WORLD_COVER_URL = (
    "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/"
    "ESA_WorldCover_10m_2021_v200_N42E006_Map.tif"
)
WORLD_COVER = RAW / "worldcover" / "ESA_WorldCover_10m_2021_v200_N42E006_Map.tif"
OSM_URL = "https://api.openstreetmap.org/api/0.6/way/231034663/full.json"
CRS_HORIZONTAL = CRS.from_epsg(32632)
CRS_DEM = CRS.from_string("EPSG:32632+5773")
RESOLUTION = 20
SIZE = 203
NODATA = -9999.0

# Keep PROJ's database and its geoid grid in one search directory. PROJ_DATA
# accepts one directory here; a colon-separated list would hide proj.db.
_proj_dir = Path(rasterio.__file__).parent / "proj_data"
_egm_grid = RAW / "dem" / "us_nga_egm96_15.tif"
if _egm_grid.is_file() and not (_proj_dir / _egm_grid.name).exists():
    shutil.copyfile(_egm_grid, _proj_dir / _egm_grid.name)
os.environ["PROJ_DATA"] = str(_proj_dir)
os.environ["PROJ_LIB"] = str(_proj_dir)
os.environ.setdefault("PROJ_NETWORK", "ON")


def get_site_geometry() -> tuple[Polygon, dict]:
    response = requests.get(OSM_URL, headers={"User-Agent": "sft-space-for-tourism/1.0"}, timeout=45)
    response.raise_for_status()
    body = response.json()
    way = next((item for item in body.get("elements", []) if item.get("type") == "way"), None)
    if way is None:
        raise RuntimeError("OSM did not return the requested site way.")
    nodes = {
        item["id"]: (item["lon"], item["lat"])
        for item in body.get("elements", [])
        if item.get("type") == "node"
    }
    ring = [nodes[node_id] for node_id in way["nodes"] if node_id in nodes]
    if len(ring) < 4:
        raise RuntimeError("OSM site way has too few nodes to form a polygon.")
    polygon = Polygon(ring)
    if not polygon.is_valid:
        polygon = polygon.buffer(0)
    props = {
        "name": way.get("tags", {}).get("name", "Augusta Bagiennorum"),
        "source": "OpenStreetMap way 231034663",
        "osm_way_id": way["id"],
        "osm_version": way.get("version"),
        "osm_timestamp": way.get("timestamp"),
        "status": "provisional",
    }
    return polygon, props


def make_grid(site_utm: Polygon) -> tuple[Affine, float, float]:
    centroid = site_utm.centroid
    # Pixel centers are 10 m modulo 20 m. Snap the central pixel center there.
    center_x = round((centroid.x - RESOLUTION / 2) / RESOLUTION) * RESOLUTION + RESOLUTION / 2
    center_y = round((centroid.y - RESOLUTION / 2) / RESOLUTION) * RESOLUTION + RESOLUTION / 2
    left = center_x - (SIZE // 2 + 0.5) * RESOLUTION
    top = center_y + (SIZE // 2 + 0.5) * RESOLUTION
    return Affine(RESOLUTION, 0, left, 0, -RESOLUTION, top), center_x, center_y


def ensure_worldcover() -> None:
    if WORLD_COVER.exists():
        return
    WORLD_COVER.parent.mkdir(parents=True, exist_ok=True)
    partial = WORLD_COVER.with_suffix(".tif.partial")
    with requests.get(WORLD_COVER_URL, stream=True, timeout=(30, 180)) as response:
        response.raise_for_status()
        with partial.open("wb") as stream:
            for block in response.iter_content(chunk_size=1024 * 1024):
                if block:
                    stream.write(block)
    partial.replace(WORLD_COVER)


def read_s2_scaling() -> tuple[float, dict[str, int]]:
    root = ET.parse(S2_METADATA).getroot()
    quantification = next(
        (int(item.text) for item in root.iter() if item.tag.endswith("BOA_QUANTIFICATION_VALUE")),
        10000,
    )
    offsets: dict[str, int] = {}
    band_id_to_name = {1: "B02", 2: "B03", 3: "B04", 8: "B8A"}
    for item in root.iter():
        if item.tag.endswith("BOA_ADD_OFFSET"):
            band = band_id_to_name.get(int(item.attrib.get("band_id", "-1")))
            if band:
                offsets[band] = int(item.text or "0")
    return float(quantification), offsets


def write_s2_reference(transform: Affine) -> None:
    quantification, offsets = read_s2_scaling()
    band_names = ("B02", "B03", "B04", "B8A")
    profile = {
        "driver": "GTiff",
        "width": SIZE,
        "height": SIZE,
        "count": len(band_names),
        "dtype": "float32",
        "crs": CRS_HORIZONTAL,
        "transform": transform,
        "nodata": NODATA,
        "compress": "DEFLATE",
        "predictor": 3,
    }
    path = OUT / "sentinel2_reference_20m.tif"
    with rasterio.open(path, "w", **profile) as dst:
        for band_index, band_name in enumerate(band_names, 1):
            source_path = S2_BASE / f"T32TMQ_20260512T102041_{band_name}_20m.jp2"
            data = np.full((SIZE, SIZE), NODATA, dtype=np.float32)
            with rasterio.open(source_path) as src:
                reproject(
                    source=rasterio.band(src, 1),
                    destination=data,
                    src_transform=src.transform,
                    src_crs=src.crs,
                    src_nodata=0,
                    dst_transform=transform,
                    dst_crs=CRS_HORIZONTAL,
                    dst_nodata=NODATA,
                    resampling=Resampling.bilinear,
                    init_dest_nodata=True,
                )
            data[data != NODATA] = (data[data != NODATA] + offsets.get(band_name, 0)) / quantification
            dst.write(data, band_index)
            dst.set_band_description(band_index, f"{band_name} BOA reflectance")
        dst.update_tags(
            ACQUISITION="2026-05-12T10:20:41.024000Z",
            PRODUCT_UUID="a5ac8b9e-80c9-477d-96af-6a6dddc8c45b",
            SENTINEL2_TILE="T32TMQ",
            SCALING="(DN + BOA_ADD_OFFSET) / BOA_QUANTIFICATION_VALUE",
            BOA_QUANTIFICATION_VALUE=str(int(quantification)),
        )

    scl_source = S2_BASE / "T32TMQ_20260512T102041_SCL_20m.jp2"
    scl_path = OUT / "sentinel2_scl_20m.tif"
    scl_data = np.zeros((SIZE, SIZE), dtype=np.uint8)
    with rasterio.open(scl_source) as src:
        reproject(
            source=rasterio.band(src, 1),
            destination=scl_data,
            src_transform=src.transform,
            src_crs=src.crs,
            src_nodata=0,
            dst_transform=transform,
            dst_crs=CRS_HORIZONTAL,
            dst_nodata=0,
            resampling=Resampling.nearest,
            init_dest_nodata=True,
        )
    with rasterio.open(
        scl_path,
        "w",
        driver="GTiff",
        width=SIZE,
        height=SIZE,
        count=1,
        dtype="uint8",
        crs=CRS_HORIZONTAL,
        transform=transform,
        nodata=0,
        compress="DEFLATE",
    ) as dst:
        dst.write(scl_data, 1)
        dst.set_band_description(1, "Sentinel-2 scene classification layer")


def write_worldcover_grid(transform: Affine) -> np.ndarray:
    ensure_worldcover()
    classes = np.zeros((SIZE, SIZE), dtype=np.uint8)
    with rasterio.open(WORLD_COVER) as src:
        reproject(
            source=rasterio.band(src, 1),
            destination=classes,
            src_transform=src.transform,
            src_crs=src.crs,
            src_nodata=0,
            dst_transform=transform,
            dst_crs=CRS_HORIZONTAL,
            dst_nodata=0,
            resampling=Resampling.mode,
            init_dest_nodata=True,
        )
    return classes


def select_controls(classes: np.ndarray, transform: Affine, site_utm: Polygon) -> list[dict]:
    site_center = site_utm.centroid
    candidates: list[dict] = []
    block = 5  # 100 m square at 20 m resolution
    for row in range(0, SIZE - block + 1, block):
        for col in range(0, SIZE - block + 1, block):
            patch_classes = classes[row : row + block, col : col + block]
            fraction = float(np.mean(patch_classes == 40))
            if fraction < 0.80:
                continue
            left = transform.c + col * RESOLUTION
            top = transform.f - row * RESOLUTION
            patch = box(left, top - block * RESOLUTION, left + block * RESOLUTION, top)
            center = patch.centroid
            distance = hypot(center.x - site_center.x, center.y - site_center.y)
            if distance < 300 or distance > 2600 or not patch.disjoint(site_utm.buffer(50)):
                continue
            bearing = (degrees(atan2(center.x - site_center.x, center.y - site_center.y)) + 360) % 360
            sector = int(bearing // 60)
            candidates.append({
                "geometry_utm": patch,
                "cropland_fraction": fraction,
                "distance_m": distance,
                "bearing_deg": bearing,
                "sector": sector,
            })

    selected: list[dict] = []
    for sector in range(6):
        group = [item for item in candidates if item["sector"] == sector]
        group.sort(key=lambda item: (-item["cropland_fraction"], abs(item["distance_m"] - 1000)))
        if group:
            selected.append(group[0])
    if len(selected) < 6:
        for item in sorted(candidates, key=lambda x: (-x["cropland_fraction"], -x["distance_m"])):
            if all(item["geometry_utm"].distance(chosen["geometry_utm"]) >= 100 for chosen in selected):
                selected.append(item)
            if len(selected) == 6:
                break
    if len(selected) < 6:
        raise RuntimeError(f"WorldCover produced only {len(selected)} qualifying control patches; need six.")
    return selected[:6]


def polygon_to_geojson(feature_geometry) -> dict:
    return transform_geom(CRS_HORIZONTAL.to_string(), "EPSG:4326", mapping(feature_geometry))


def write_dem(transform: Affine) -> None:
    destination = np.full((SIZE, SIZE), NODATA, dtype=np.float32)
    with rasterio.open(SRTM_HGT) as src:
        src_crs = CRS.from_string("EPSG:4326+5773")
        reproject(
            source=rasterio.band(src, 1),
            destination=destination,
            src_transform=src.transform,
            src_crs=src_crs,
            src_nodata=src.nodata if src.nodata is not None else -32768,
            dst_transform=transform,
            dst_crs=CRS_DEM,
            dst_nodata=NODATA,
            resampling=Resampling.bilinear,
            init_dest_nodata=True,
        )
    path = OUT / "srtm_egm96_dem_20m.tif"
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=SIZE,
        height=SIZE,
        count=1,
        dtype="float32",
        crs=CRS_DEM,
        transform=transform,
        nodata=NODATA,
        compress="DEFLATE",
        predictor=3,
    ) as dst:
        dst.write(destination, 1)
        dst.set_band_description(1, "SRTM elevation, EGM96 orthometric metres")
        dst.update_tags(VERTICAL_DATUM="EGM96", SOURCE_TILE="NASA SRTMGL1 N44E007")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    try:
        site_wgs, site_props = get_site_geometry()
        site_utm = Polygon(transform_geom("EPSG:4326", CRS_HORIZONTAL.to_string(), mapping(site_wgs))["coordinates"][0])
        transform, center_x, center_y = make_grid(site_utm)
        write_s2_reference(transform)
        write_dem(transform)
        classes = write_worldcover_grid(transform)
        controls = select_controls(classes, transform, site_utm)

        grid = {
            "crs": "EPSG:32632",
            "width": SIZE,
            "height": SIZE,
            "resolution_m": RESOLUTION,
            "transform": [transform.c, transform.a, transform.b, transform.f, transform.d, transform.e],
            "center_pixel_center": [center_x, center_y],
            "site_centroid_utm": [site_utm.centroid.x, site_utm.centroid.y],
            "s2_product_uuid": "a5ac8b9e-80c9-477d-96af-6a6dddc8c45b",
            "s2_tile": "T32TMQ",
            "osm_way": site_props,
            "worldcover": {"version": "2021 v200", "tile": "N42E006", "class": 40, "label": "cropland", "status": "provisional"},
            "dem": {"source": "NASA SRTMGL1", "tile": "N44E007", "resolution": "1 arc-second", "vertical_datum": "EGM96", "grid": "OSGeo us_nga_egm96_15.tif"},
        }
        (OUT / "grid.json").write_text(json.dumps(grid, indent=2) + "\n", encoding="utf-8")

        features = [{
            "type": "Feature",
            "geometry": mapping(site_wgs),
            "properties": {"patch_id": "site", "patch_type": "archaeological site", **site_props},
        }]
        for i, item in enumerate(controls, 1):
            features.append({
                "type": "Feature",
                "geometry": polygon_to_geojson(item["geometry_utm"]),
                "properties": {
                    "patch_id": f"cropland_{i}",
                    "patch_type": "cropland control",
                    "source": "ESA WorldCover 2021 v200 class 40",
                    "status": "provisional",
                    "cropland_fraction_20m": item["cropland_fraction"],
                    "distance_from_site_centroid_m": round(item["distance_m"], 2),
                    "bearing_from_site_deg": round(item["bearing_deg"], 1),
                },
            })
        collection = {"type": "FeatureCollection", "name": "Augusta Bagiennorum provisional site and cropland patches", "features": features}
        (OUT / "site_and_controls.geojson").write_text(json.dumps(collection, indent=2) + "\n", encoding="utf-8")
        print(f"Reference ready: {SIZE}x{SIZE} at {RESOLUTION} m in EPSG:32632; six provisional controls.")
        return 0
    except Exception as exc:
        print(f"Reference preparation failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
