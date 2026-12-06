"""
Download a 3 arc-second (~90 m) DEM for the AOI.

Default source: NASADEM (NASA's 2020 reprocessing of SRTM) from Microsoft Planetary
Computer, which needs no account. Its 1 arc-second tiles are read through their COG
overviews and averaged to 3 arc-seconds, matching the SRTMGL3 grid used before.
Set ingestion.dem_source to "opentopography" (with OPENTOPO_API_KEY) to use SRTMGL3.
"""
import os
from pathlib import Path

import numpy as np
import planetary_computer
import pystac_client
import rasterio
import requests
from rasterio.enums import Resampling
from rasterio.merge import merge as rio_merge
from tqdm import tqdm

from src.ingestion.checksum import register_or_verify, save_checksum, verify_checksum
from src.ingestion.coverage import archive, covers_bbox

_OPENTOPO_ENDPOINT = "https://portal.opentopography.org/API/globaldem"
_PC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1"
_RES_DEG = 1 / 1200  # 3 arc-seconds
_NODATA = -32768


def _nasadem(bbox: list, part: Path) -> None:
    cat = pystac_client.Client.open(_PC_URL, modifier=planetary_computer.sign_inplace)
    items = cat.search(collections=["nasadem"], bbox=bbox).item_collection()
    if not items:
        raise FileNotFoundError("No NASADEM tiles found for the AOI.")
    print(f"  Mosaicking {len(items)} NASADEM tiles at 3 arc-seconds...")
    srcs = [rasterio.open(it.assets["elevation"].href) for it in tqdm(items, desc="open tiles")]
    try:
        mosaic, transform = rio_merge(
            srcs, bounds=tuple(bbox), res=_RES_DEG, nodata=_NODATA,
            resampling=Resampling.average,
        )
    finally:
        for s in srcs:
            s.close()
    with rasterio.open(
        part, "w", driver="GTiff", dtype="int16", crs="EPSG:4326", transform=transform,
        width=mosaic.shape[2], height=mosaic.shape[1], count=1, nodata=_NODATA,
        compress="lzw", tiled=True, blockxsize=512, blockysize=512,
    ) as dst:
        dst.write(mosaic[0].astype(np.int16), 1)
        dst.update_tags(PRODUCT="NASADEM_HGT v001", SOURCE="Microsoft Planetary Computer",
                        RESOLUTION="3 arc-second (average of 1 arc-second)")


def _opentopography(bbox: list, part: Path, config: dict) -> None:
    api_key = os.environ.get("OPENTOPO_API_KEY") or config["ingestion"].get("opentopo_api_key", "")
    if not api_key:
        raise EnvironmentError(
            "dem_source 'opentopography' needs an API key: register free at "
            "https://portal.opentopography.org/login and set OPENTOPO_API_KEY."
        )
    params = {
        "demtype": "SRTMGL3", "south": bbox[1], "north": bbox[3], "west": bbox[0],
        "east": bbox[2], "outputFormat": "GTiff", "API_Key": api_key,
    }
    print("  Downloading SRTM 90 m DEM from OpenTopography...")
    with requests.get(_OPENTOPO_ENDPOINT, params=params, stream=True, timeout=300) as r:
        r.raise_for_status()
        total = int(r.headers.get("content-length", 0))
        with open(part, "wb") as f, tqdm(total=total, unit="B", unit_scale=True, desc=part.name) as bar:
            for chunk in r.iter_content(chunk_size=8192):
                f.write(chunk)
                bar.update(len(chunk))


def ingest_dem(config: dict) -> Path:
    raw_dir = Path(config["paths"]["raw_data"])
    checksum_dir = Path(config["paths"]["checksums"])
    dest = raw_dir / config["data"]["dem_file"]
    bbox = config["ingestion"]["kenya_bbox"]
    source = config["ingestion"].get("dem_source", "nasadem")

    if dest.exists():
        register_or_verify(dest, checksum_dir)
        if covers_bbox(dest, bbox):
            print(f"  [skip] {dest.name} already verified.")
            return dest
        archive(dest, checksum_dir, f"does not cover kenya_bbox {bbox}")

    raw_dir.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part.tif")
    try:
        if source == "nasadem":
            _nasadem(bbox, part)
        elif source == "opentopography":
            _opentopography(bbox, part, config)
        else:
            raise ValueError(f"Unknown ingestion.dem_source: {source!r}")
        part.replace(dest)  # only a complete file gets the final name
    except BaseException:
        part.unlink(missing_ok=True)
        raise

    save_checksum(dest, checksum_dir)
    print(f"  [OK] DEM saved: {dest.name} ({source})")
    return dest
