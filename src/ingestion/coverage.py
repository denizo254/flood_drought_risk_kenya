"""Detect raw rasters that no longer cover the configured AOI, and archive them before refresh."""
import shutil
from datetime import datetime
from pathlib import Path

import rasterio
from rasterio.warp import transform_bounds


def covers_bbox(raster_path: Path, bbox: list, tol: float = 1e-6) -> bool:
    """True if the raster's extent contains bbox [west, south, east, north] (EPSG:4326)."""
    with rasterio.open(raster_path) as src:
        w, s, e, n = transform_bounds(src.crs, "EPSG:4326", *src.bounds)
    return w <= bbox[0] + tol and s <= bbox[1] + tol and e >= bbox[2] - tol and n >= bbox[3] - tol


def archive(file_path: Path, checksum_dir: Path, reason: str) -> Path:
    """
    Move a raw file and its checksum record to data/raw/_archive/<timestamp>/ instead of
    deleting it, so a refresh never destroys the inputs earlier results were built from.
    """
    stamp = datetime.now().strftime("%Y%m%d")
    dest_dir = file_path.parent / "_archive" / stamp if file_path.parent.name != "chirps" \
        else file_path.parent.parent / "_archive" / stamp / "chirps"
    dest_dir.mkdir(parents=True, exist_ok=True)
    shutil.move(str(file_path), dest_dir / file_path.name)
    record = checksum_dir / f"{file_path.stem}.json"
    if record.exists():
        shutil.move(str(record), dest_dir / record.name)
    (dest_dir / "REASON.txt").open("a", encoding="utf-8").write(f"{file_path.name}: {reason}\n")
    print(f"  [archive] {file_path.name} -> {dest_dir} ({reason})")
    return dest_dir
