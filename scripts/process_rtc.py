#!/usr/bin/env python3
"""Produce VV and VH gamma-nought RTC rasters with Sarsen 0.9.6."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
import shutil
import sys

import numpy as np
import rasterio
from affine import Affine
from rasterio.warp import reproject, Resampling
import sarsen
from sarsen.sentinel1 import Sentinel1SarProduct

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw"
OUT = ROOT / "data/outputs"
TMP = ROOT / "data/tmp"
S1_ROOT = RAW / "cdse" / "S1D_IW_GRDH_1SDV_20260512T172210_20260512T172235_002754_004A63_AA09_COG.SAFE"
DEM = OUT / "srtm_egm96_dem_20m.tif"
GRID_JSON = OUT / "grid.json"
NODATA = -9999.0


def configured_grid() -> tuple[dict, Affine]:
    grid = json.loads(GRID_JSON.read_text(encoding="utf-8"))
    values = grid["transform"]
    transform = Affine(values[1], values[2], values[0], values[4], values[5], values[3])
    return grid, transform


def write_horizontal_output(source_path: Path, destination: Path, transform: Affine, grid: dict, pol: str) -> None:
    width, height = grid["width"], grid["height"]
    data = np.full((height, width), NODATA, dtype=np.float32)
    with rasterio.open(source_path) as src:
        src_data = src.read(1, masked=True).filled(NODATA).astype(np.float32)
        same_grid = (
            src.width == width
            and src.height == height
            and src.transform.almost_equals(transform, precision=1e-8)
        )
        if same_grid:
            data[:] = src_data
        else:
            reproject(
                source=src_data,
                destination=data,
                src_transform=src.transform,
                src_crs=src.crs,
                src_nodata=src.nodata if src.nodata is not None else NODATA,
                dst_transform=transform,
                dst_crs=grid["crs"],
                dst_nodata=NODATA,
                resampling=Resampling.bilinear,
                init_dest_nodata=True,
            )
    data[~np.isfinite(data)] = NODATA
    data[data <= 0] = NODATA
    with rasterio.open(
        destination,
        "w",
        driver="GTiff",
        width=width,
        height=height,
        count=1,
        dtype="float32",
        crs=grid["crs"],
        transform=transform,
        nodata=NODATA,
        compress="DEFLATE",
        predictor=3,
    ) as dst:
        dst.write(data, 1)
        dst.set_band_description(1, f"{pol} gamma-nought RTC, linear power")
        dst.update_tags(
            PROCESSOR="Sarsen",
            SARSEN_VERSION=sarsen.__version__,
            PRODUCT_UUID="d12f3501-a6d0-4be4-ac3d-96757e4c288e",
            ACQUISITION="2026-05-12T17:22:10.615160Z",
            POLARIZATION=pol,
            RTC="gamma-nought",
            GAMMA_METHOD="gamma_nearest",
            DEM="NASA SRTMGL1 N44E007; EGM96",
            GRID=f"{width}x{height}, {grid['resolution_m']} m, {grid['crs']}",
        )


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        OUT.mkdir(parents=True, exist_ok=True)
        TMP.mkdir(parents=True, exist_ok=True)
        # Keep PROJ's database and the downloaded OSGeo grid in one directory.
        proj_dir = Path(rasterio.__file__).parent / "proj_data"
        egm_grid = RAW / "dem" / "us_nga_egm96_15.tif"
        if not egm_grid.is_file():
            raise RuntimeError("The OSGeo EGM96 grid is missing; run fetch_dem.py first.")
        if not (proj_dir / egm_grid.name).exists():
            shutil.copyfile(egm_grid, proj_dir / egm_grid.name)
        os.environ["PROJ_DATA"] = str(proj_dir)
        os.environ["PROJ_LIB"] = str(proj_dir)
        os.environ.setdefault("PROJ_NETWORK", "ON")

        grid, transform = configured_grid()
        if not S1_ROOT.is_dir() or not DEM.is_file():
            raise RuntimeError("Run fetch_inputs.py and prepare_reference.py before RTC processing.")
        for pol in ("VV", "VH"):
            temp = TMP / f"sentinel1_{pol.lower()}_sarsen.tif"
            final = OUT / f"sentinel1_{pol.lower()}_gamma0_rtc.tif"
            temp.unlink(missing_ok=True)
            product = Sentinel1SarProduct(
                str(S1_ROOT),
                measurement_group=f"IW/{pol}",
                measurement_chunks=1024,
            )
            logging.info("Running Sarsen 0.9.6 gamma-nearest RTC for %s", pol)
            sarsen.terrain_correction(
                product,
                dem_urlpath=str(DEM),
                output_urlpath=str(temp),
                correct_radiometry="gamma_nearest",
                interp_method="nearest",
                grouping_area_factor=(3.0, 3.0),
                chunks=512,
                radiometry_chunks=1024,
                radiometry_bound=128,
                enable_dask_distributed=False,
            )
            write_horizontal_output(temp, final, transform, grid, pol)
            temp.unlink(missing_ok=True)
        print("RTC complete: VV and VH gamma-nought rasters written to data/outputs/.")
        return 0
    except Exception as exc:
        print(f"RTC processing failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
