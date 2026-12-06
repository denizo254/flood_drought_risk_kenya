"""Download the CHIRPS climatology baseline: the analysis calendar month for every baseline year."""
import gzip
import shutil
import tempfile
import requests
import rasterio
from rasterio.windows import from_bounds
from pathlib import Path

from src.ingestion.checksum import save_checksum


def _crop_to_bbox(src_path: Path, dest: Path, bbox: list) -> None:
    """Crop an Africa-wide CHIRPS raster to the AOI bounding box (keeps ~2% of the file)."""
    with rasterio.open(src_path) as src:
        window = from_bounds(*bbox, transform=src.transform).round_offsets().round_lengths()
        data = src.read(1, window=window)
        meta = src.meta.copy()
        meta.update({
            "height": data.shape[0],
            "width": data.shape[1],
            "transform": src.window_transform(window),
            "nodata": -9999,  # CHIRPS ocean/no-data pixels are -9999 but the file declares none
            "compress": "lzw",
        })
    with rasterio.open(dest, "w", **meta) as dst:
        dst.write(data, 1)


def baseline_paths(config: dict) -> list:
    """Expected per-year baseline raster paths, in year order."""
    ing = config["ingestion"]
    first, last = ing["baseline_years"]
    month = str(ing["month"]).zfill(2)
    base_dir = Path(config["paths"]["rainfall_baseline"])
    return [base_dir / f"chirps_{year}_{month}_aoi.tif" for year in range(first, last + 1)]


def ingest_rainfall_baseline(config: dict) -> list:
    ing = config["ingestion"]
    checksum_dir = Path(config["paths"]["checksums"])
    month = str(ing["month"]).zfill(2)
    paths = baseline_paths(config)
    paths[0].parent.mkdir(parents=True, exist_ok=True)

    missing = [p for p in paths if not p.exists()]
    if not missing:
        print(f"  [skip] Rainfall baseline already present ({len(paths)} years).")
        return paths

    print(f"  Downloading CHIRPS baseline: {len(missing)} of {len(paths)} years missing...")
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        for dest in missing:
            year = dest.name.split("_")[1]
            url = f"{ing['chirps_base_url']}/chirps-v2.0.{year}.{month}.tif.gz"
            gz_path = tmp_dir / f"{year}.tif.gz"
            tif_path = tmp_dir / f"{year}.tif"

            with requests.get(url, stream=True, timeout=ing["timeout_seconds"]) as r:
                r.raise_for_status()
                with open(gz_path, "wb") as f:
                    for chunk in r.iter_content(chunk_size=ing["chunk_size"]):
                        f.write(chunk)
            with gzip.open(gz_path, "rb") as f_in, open(tif_path, "wb") as f_out:
                shutil.copyfileobj(f_in, f_out)

            _crop_to_bbox(tif_path, dest, ing["kenya_bbox"])
            save_checksum(dest, checksum_dir)
            gz_path.unlink()
            tif_path.unlink()
            print(f"    [OK] {year}")

    print(f"  [OK] Rainfall baseline ready ({len(paths)} years).")
    return paths
