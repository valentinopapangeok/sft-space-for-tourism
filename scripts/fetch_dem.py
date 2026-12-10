#!/usr/bin/env python3
"""Fetch NASA's SRTMGL1 N44E007 tile and the OSGeo PROJ EGM96 grid."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import urllib.parse
import urllib.request
import zipfile

import earthaccess
import requests

ROOT = Path(__file__).resolve().parents[1]
DEM_DIR = ROOT / "data/raw/dem"
EGM96_URL = "https://cdn.proj.org/us_nga_egm96_15.tif"
SRTM_NAME = "N44E007.SRTMGL1.hgt.zip"


def get_srtm(credentials: dict, destination: Path) -> Path:
    earthdata = credentials["providers"]["earthdata"]["env"]
    os.environ["EARTHDATA_USERNAME"] = earthdata["EARTHDATA_USER"]
    os.environ["EARTHDATA_PASSWORD"] = earthdata["EARTHDATA_PASSWORD"]
    auth = earthaccess.login(strategy="environment", persist=False)
    if not auth.authenticated:
        raise RuntimeError("NASA Earthdata authentication failed.")
    granules = earthaccess.search_data(
        short_name="SRTMGL1",
        version="003",
        bounding_box=(7, 44, 8, 45),
        count=20,
    )
    match = None
    for granule in granules:
        for link in granule.data_links():
            if urllib.parse.urlsplit(link).path.rsplit("/", 1)[-1] == SRTM_NAME:
                match = granule
                break
        if match is not None:
            break
    if match is None:
        raise RuntimeError("NASA CMR did not return the N44E007 SRTMGL1 granule.")
    files = earthaccess.download(
        match,
        local_path=destination,
        access="https",
        threads=1,
        show_progress=False,
    )
    path = next((Path(p) for p in files if Path(p).name == SRTM_NAME), None)
    if path is None or not path.is_file() or path.stat().st_size == 0:
        raise RuntimeError("NASA Earthdata download did not produce the expected SRTM tile.")
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--credentials", type=Path, required=True)
    parser.add_argument("--raw-dir", type=Path, default=DEM_DIR)
    args = parser.parse_args()
    try:
        config = json.loads(args.credentials.read_text(encoding="utf-8"))
        args.raw_dir.mkdir(parents=True, exist_ok=True)
        zip_path = args.raw_dir / SRTM_NAME
        hgt_path = args.raw_dir / "N44E007.hgt"
        if not hgt_path.exists():
            if not zip_path.exists():
                downloaded = get_srtm(config, args.raw_dir)
                if downloaded != zip_path:
                    downloaded.replace(zip_path)
            with zipfile.ZipFile(zip_path) as archive:
                member = next((n for n in archive.namelist() if n.lower().endswith(".hgt")), None)
                if member is None:
                    raise RuntimeError("Downloaded SRTM archive contains no HGT tile.")
                with archive.open(member) as source, hgt_path.open("wb") as target:
                    while block := source.read(1024 * 1024):
                        target.write(block)
        egm_path = args.raw_dir / "us_nga_egm96_15.tif"
        if not egm_path.exists():
            with requests.get(EGM96_URL, stream=True, timeout=(30, 120)) as response:
                if not response.ok:
                    raise RuntimeError(f"OSGeo EGM96 download failed (HTTP {response.status_code}).")
                partial = egm_path.with_suffix(".tif.partial")
                with partial.open("wb") as target:
                    for block in response.iter_content(chunk_size=1024 * 1024):
                        if block:
                            target.write(block)
                partial.replace(egm_path)
        print(f"DEM inputs ready: {hgt_path.name} and {egm_path.name}.")
        return 0
    except Exception as exc:
        print(f"DEM preparation failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
