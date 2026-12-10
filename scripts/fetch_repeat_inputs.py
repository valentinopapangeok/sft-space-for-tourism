#!/usr/bin/env python3
"""Fetch one configured repeat pair into ignored raw-data storage."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
from pathlib import Path
import sys

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from fetch_inputs import collect_tree, download_file, get_token, list_nodes  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / "config/repeat_2026-05-24.json")
    parser.add_argument("--credentials", type=Path, required=True, help="Secure CDSE credential JSON outside the repository.")
    parser.add_argument("--raw-dir", type=Path, default=ROOT / "data/raw")
    args = parser.parse_args()
    try:
        cfg = json.loads(args.config.read_text(encoding="utf-8"))
        secret_config = json.loads(args.credentials.read_text(encoding="utf-8"))
        token = get_token(secret_config)
        session = requests.Session()
        session.headers.update({"Authorization": f"Bearer {token}", "User-Agent": "sft-space-for-tourism/1.0"})

        s1 = cfg["sentinel1"]
        s1_files = collect_tree(session, s1["product_uuid"], s1["product_name"])
        if not s1_files:
            raise RuntimeError("The Sentinel-1 COG product contains no downloadable files.")
        s1_root = args.raw_dir / "cdse" / s1["product_name"]
        jobs = [
            (s1["product_uuid"], s1["product_name"], parts, size, s1_root.joinpath(*parts))
            for parts, size in s1_files
        ]

        s2 = cfg["sentinel2"]
        root_nodes = list_nodes(session, s2["product_uuid"], (s2["product_name"],))
        metadata = next((node for node in root_nodes if node["Name"] == "MTD_MSIL2A.xml"), None)
        if metadata is None:
            raise RuntimeError("Sentinel-2 product metadata is missing.")
        s2_root = args.raw_dir / "cdse" / s2["product_name"]
        s2_jobs = [
            (s2["product_uuid"], s2["product_name"], ("MTD_MSIL2A.xml",), int(metadata["ContentLength"]), s2_root / "MTD_MSIL2A.xml")
        ]
        granule_name = s2.get("granule")
        if not granule_name:
            granules = list_nodes(session, s2["product_uuid"], (s2["product_name"], "GRANULE"))
            granule = next((node for node in granules if int(node.get("ChildrenNumber", 0)) > 0), None)
            if granule is None:
                raise RuntimeError("No Sentinel-2 granule is available in the selected tile product.")
            granule_name = granule["Name"]
        prefix = ("GRANULE", granule_name, "IMG_DATA", "R20m")
        nodes = list_nodes(session, s2["product_uuid"], (s2["product_name"], *prefix))
        # Product filenames use the compact sensing time from the product name.
        timestamp = s2["product_name"].split("_", 3)[2]
        for band in s2["bands_20m"]:
            filename = f"{s2['tile']}_{timestamp}_{band}_20m.jp2"
            node = next((item for item in nodes if item["Name"] == filename), None)
            if node is None:
                raise RuntimeError(f"Required Sentinel-2 asset is missing: {filename}")
            relative = (*prefix, filename)
            s2_jobs.append((s2["product_uuid"], s2["product_name"], relative, int(node["ContentLength"]), s2_root.joinpath(*relative)))

        all_jobs = jobs + s2_jobs
        total_bytes = sum(item[3] for item in all_jobs)
        print(f"Authenticated to CDSE; preparing {len(all_jobs)} files ({total_bytes / (1024**3):.2f} GiB).")
        args.raw_dir.mkdir(parents=True, exist_ok=True)
        downloaded = 0
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
            futures = [executor.submit(download_file, session, *job) for job in all_jobs]
            for future in concurrent.futures.as_completed(futures):
                downloaded += future.result()
                print(f"Inputs transferred: {downloaded / (1024**3):.2f} GiB of {total_bytes / (1024**3):.2f} GiB.")

        print(f"Repeat inputs ready under {args.raw_dir / 'cdse'}.")
        return 0
    except Exception as exc:
        print(f"Repeat input fetch failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
