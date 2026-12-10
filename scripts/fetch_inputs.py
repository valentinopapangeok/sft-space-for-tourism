#!/usr/bin/env python3
"""Download only the source files used by the Augusta Bagiennorum trial."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
from pathlib import Path
import sys
from urllib.parse import quote

import requests

ROOT = Path(__file__).resolve().parents[1]
CDSE_TOKEN_URL = (
    "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/"
    "protocol/openid-connect/token"
)
CDSE_DOWNLOAD = "https://download.dataspace.copernicus.eu/odata/v1"
S1_ID = "d12f3501-a6d0-4be4-ac3d-96757e4c288e"
S1_NAME = "S1D_IW_GRDH_1SDV_20260512T172210_20260512T172235_002754_004A63_AA09_COG.SAFE"
S2_ID = "a5ac8b9e-80c9-477d-96af-6a6dddc8c45b"
S2_NAME = "S2A_MSIL2A_20260512T102041_N0512_R065_T32TMQ_20260512T181520.SAFE"
S2_GRANULE = "L2A_T32TMQ_A056862_20260512T102805"
S2_BANDS = (
    "T32TMQ_20260512T102041_B02_20m.jp2",
    "T32TMQ_20260512T102041_B03_20m.jp2",
    "T32TMQ_20260512T102041_B04_20m.jp2",
    "T32TMQ_20260512T102041_B8A_20m.jp2",
    "T32TMQ_20260512T102041_SCL_20m.jp2",
)


def get_token(config: dict) -> str:
    env = config["providers"]["cdse"]["env"]
    response = requests.post(
        CDSE_TOKEN_URL,
        data={
            "client_id": "cdse-public",
            "username": env["CDSE_USER"],
            "password": env["CDSE_PASSWORD"],
            "grant_type": "password",
        },
        timeout=45,
    )
    if not response.ok:
        raise RuntimeError(f"CDSE authentication failed (HTTP {response.status_code}).")
    token = response.json().get("access_token")
    if not token:
        raise RuntimeError("CDSE authentication returned no access token.")
    return token


def list_nodes(session: requests.Session, product_id: str, parts: tuple[str, ...]) -> list[dict]:
    suffix = "".join(f"/Nodes({quote(part, safe='')})" for part in parts)
    url = f"{CDSE_DOWNLOAD}/Products({product_id}){suffix}/Nodes"
    response = session.get(url, timeout=60)
    if not response.ok:
        raise RuntimeError(f"CDSE node listing failed (HTTP {response.status_code}).")
    return response.json().get("result", [])


def collect_tree(
    session: requests.Session,
    product_id: str,
    product_root: str,
    relative: tuple[str, ...] = (),
) -> list[tuple[tuple[str, ...], int]]:
    nodes = list_nodes(session, product_id, (product_root, *relative))
    files: list[tuple[tuple[str, ...], int]] = []
    for node in nodes:
        name = node["Name"]
        if name.casefold() == "preview" or name.casefold().endswith((".jpg", ".jpeg", ".pdf")):
            continue
        path = (*relative, name)
        if int(node.get("ChildrenNumber", 0)) > 0:
            files.extend(collect_tree(session, product_id, product_root, path))
        else:
            files.append((path, int(node.get("ContentLength", 0))))
    return files


def download_file(
    session: requests.Session,
    product_id: str,
    product_root: str,
    parts: tuple[str, ...],
    expected_size: int,
    destination: Path,
) -> int:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() and (expected_size == 0 or destination.stat().st_size == expected_size):
        return 0
    node_path = "".join(
        f"/Nodes({quote(part, safe='')})" for part in (product_root, *parts)
    )
    url = f"{CDSE_DOWNLOAD}/Products({product_id}){node_path}/$value"
    partial = destination.with_suffix(destination.suffix + ".partial")
    written = 0
    try:
        with session.get(url, stream=True, timeout=(30, 180)) as response:
            if not response.ok:
                raise RuntimeError(f"CDSE file download failed (HTTP {response.status_code}).")
            with partial.open("wb") as stream:
                for block in response.iter_content(chunk_size=2 * 1024 * 1024):
                    if block:
                        stream.write(block)
                        written += len(block)
        if expected_size and written != expected_size:
            raise RuntimeError("CDSE download size did not match catalogue metadata.")
        os.replace(partial, destination)
        return written
    except Exception:
        partial.unlink(missing_ok=True)
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--credentials", type=Path, required=True, help="Path to the local input-availability JSON file.")
    parser.add_argument("--raw-dir", type=Path, default=ROOT / "data/raw")
    args = parser.parse_args()
    try:
        config = json.loads(args.credentials.read_text(encoding="utf-8"))
        token = get_token(config)
        session = requests.Session()
        session.headers.update({"Authorization": f"Bearer {token}", "User-Agent": "sft-space-for-tourism/1.0"})

        s1_files = collect_tree(session, S1_ID, S1_NAME)
        s1_dest = args.raw_dir / "cdse" / S1_NAME
        tasks = [
            (S1_ID, S1_NAME, parts, size, s1_dest.joinpath(*parts))
            for parts, size in s1_files
        ]
        s2_prefix = ("GRANULE", S2_GRANULE, "IMG_DATA", "R20m")
        s2_files: list[tuple[tuple[str, ...], int]] = []
        for filename in S2_BANDS:
            path = (*s2_prefix, filename)
            found = list_nodes(session, S2_ID, (S2_NAME, *path[:-1]))
            node = next((item for item in found if item["Name"] == filename), None)
            if node is None:
                raise RuntimeError(f"Required Sentinel-2 asset is missing: {filename}")
            s2_files.append((path, int(node.get("ContentLength", 0))))
        # The product metadata contains BOA quantification values and offsets.
        root_nodes = list_nodes(session, S2_ID, (S2_NAME,))
        metadata = next((item for item in root_nodes if item["Name"] == "MTD_MSIL2A.xml"), None)
        if metadata is None:
            raise RuntimeError("Sentinel-2 product metadata is missing.")
        s2_files.append((("MTD_MSIL2A.xml",), int(metadata.get("ContentLength", 0))))
        s2_dest = args.raw_dir / "cdse" / S2_NAME
        tasks.extend((S2_ID, S2_NAME, parts, size, s2_dest.joinpath(*parts)) for parts, size in s2_files)

        total_bytes = 0
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            futures = [pool.submit(download_file, session, *task) for task in tasks]
            for future in concurrent.futures.as_completed(futures):
                total_bytes += future.result()
        print(f"CDSE input files ready: {len(tasks)} files; downloaded {total_bytes:,} bytes.")
        print(f"Sentinel-1 files: {len(s1_files)}; Sentinel-2 selected assets: {len(s2_files)}.")
        return 0
    except Exception as exc:
        print(f"Input preparation failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
