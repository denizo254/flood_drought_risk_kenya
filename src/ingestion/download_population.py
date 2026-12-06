"""Download WorldPop Kenya 2020 population counts per pixel (ppp, 3 arc-second / ~100 m)."""
import requests
from pathlib import Path
from tqdm import tqdm

from src.ingestion.checksum import save_checksum, verify_checksum

_WORLDPOP_URL = (
    "https://data.worldpop.org/GIS/Population/"
    "Global_2000_2020/2020/KEN/ken_ppp_2020.tif"
)


def ingest_population(config: dict) -> Path:
    raw_dir = Path(config["paths"]["raw_data"])
    checksum_dir = Path(config["paths"]["checksums"])
    dest = raw_dir / config["data"]["population_file"]

    if dest.exists() and verify_checksum(dest, checksum_dir):
        print(f"  [skip] {dest.name} already verified.")
        return dest

    url = config["ingestion"].get("worldpop_url", _WORLDPOP_URL)
    print(f"  Downloading Kenya population raster (WorldPop 2020, ~100 m)...")
    raw_dir.mkdir(parents=True, exist_ok=True)

    with requests.get(url, stream=True, timeout=300) as r:
        r.raise_for_status()
        total = int(r.headers.get("content-length", 0))
        part = dest.with_name(dest.name + ".part")
        with open(part, "wb") as f, tqdm(
            total=total, unit="B", unit_scale=True, desc=dest.name
        ) as bar:
            for chunk in r.iter_content(chunk_size=8192):
                f.write(chunk)
                bar.update(len(chunk))
        part.replace(dest)  # only a complete download gets the final name

    save_checksum(dest, checksum_dir)
    print(f"  [OK] Population raster saved: {dest.name}")
    return dest
