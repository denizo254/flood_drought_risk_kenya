"""Regression tests for the data-integrity fixes from the December 2026 audit."""
import numpy as np
import pandas as pd
import pytest
import rasterio
import yaml
from pathlib import Path
from rasterio.transform import from_origin

from src.indicators.risk_index import compute_hazard_indices
from src.ingestion.checksum import ChecksumMismatchError, register_or_verify
from src.preprocessing.harmonize import crop_to_reference_grid, ndvi_deviation_raster
from tests.test_hazard import _frame

CONFIG = yaml.safe_load((Path(__file__).parent.parent / "config.yaml").read_text(encoding="utf-8"))
COLS = CONFIG["columns"]


def _tif(path, array, transform, nodata=None):
    with rasterio.open(
        path, "w", driver="GTiff", dtype="float32", crs="EPSG:4326", transform=transform,
        width=array.shape[1], height=array.shape[0], count=1, nodata=nodata,
    ) as dst:
        dst.write(array.astype(np.float32), 1)
    return path


# ── Missing data must not read as "normal" ─────────────────────────────────────
def test_missing_spi_is_no_data_not_normal():
    out = compute_hazard_indices(_frame([np.nan, 1.6], [0.0, 0.0], [0.5, 0.5]), CONFIG)
    assert out[COLS["flood_class"]].tolist() == ["No data", "Severe"]
    assert out[COLS["drought_class"]].iloc[0] == "No data"
    assert out[COLS["dominant_hazard"]].iloc[0] == "No data"
    assert np.isnan(out[COLS["priority"]].iloc[0])


# ── Rainfall: current month on the baseline's pixels ──────────────────────────
def test_crop_to_reference_grid_matches_baseline_pixels(tmp_path):
    big = np.arange(100, dtype=float).reshape(10, 10)
    big[0, 0] = -9999  # CHIRPS ocean sentinel with no declared nodata
    src = _tif(tmp_path / "africa.tif", big, from_origin(0, 10, 1, 1))
    ref = _tif(tmp_path / "base.tif", np.zeros((4, 3)), from_origin(0, 10, 1, 1), nodata=-9999)
    out = crop_to_reference_grid(src, ref, tmp_path / "cur.tif", nodata=-9999)
    with rasterio.open(out) as o, rasterio.open(ref) as r:
        assert (o.transform, o.shape, o.crs) == (r.transform, r.shape, r.crs)
        data = o.read(1)
    assert data[0, 0] == -9999 and data[3, 2] == big[3, 2]


def test_crop_refuses_misaligned_grid(tmp_path):
    src = _tif(tmp_path / "a.tif", np.ones((10, 10)), from_origin(0, 10, 1, 1))
    ref = _tif(tmp_path / "b.tif", np.ones((4, 4)), from_origin(0.5, 9.5, 1, 1))
    with pytest.raises(ValueError, match="pixel-aligned"):
        crop_to_reference_grid(src, ref, tmp_path / "c.tif", nodata=-9999)


# ── NDVI: MODIS fill must not enter the baseline ──────────────────────────────
def test_ndvi_deviation_drops_modis_fill_and_its_halo(tmp_path):
    t = from_origin(0, 5, 1, 1)
    current = np.full((5, 5), 0.40)
    baseline = np.full((5, 5), 0.50)
    baseline[2, 2] = -0.3  # MOD13A1 fill (-3000 x 0.0001) leaked as a value
    _tif(tmp_path / "cur.tif", current, t, nodata=-9999)
    _tif(tmp_path / "base.tif", baseline, t, nodata=-9999)
    out = ndvi_deviation_raster(tmp_path / "cur.tif", tmp_path / "base.tif", tmp_path / "dev.tif")
    with rasterio.open(out) as o:
        dev = o.read(1)
    assert dev[2, 2] == -9999 and dev[2, 1] == -9999  # fill pixel and its neighbour masked
    valid = dev[dev != -9999]
    assert valid.size > 0 and np.allclose(valid, -0.10, atol=1e-6)


# ── Checksums: a mismatch is an error, not a re-registration ──────────────────
def test_checksum_mismatch_raises(tmp_path):
    f, sums = tmp_path / "x.tif", tmp_path / "sums"
    f.write_bytes(b"original")
    register_or_verify(f, sums)          # first sight: recorded
    register_or_verify(f, sums)          # unchanged: passes
    f.write_bytes(b"truncated")
    with pytest.raises(ChecksumMismatchError):
        register_or_verify(f, sums)


# ── Dashboard: hazard label "None" survives CSV round-trip ────────────────────
def test_none_label_survives_csv_round_trip(tmp_path):
    p = tmp_path / "r.csv"
    pd.DataFrame({"dominant_hazard": ["None", "Flood"], "spi_1": [np.nan, 1.0]}).to_csv(p, index=False)
    df = pd.read_csv(p, keep_default_na=False, na_values=[""])
    assert df["dominant_hazard"].tolist() == ["None", "Flood"]
    assert np.isnan(df["spi_1"].iloc[0])


# ── AOI coverage: rasters cut to an older, smaller box are detected and archived ──
def test_short_raster_is_detected_and_archived(tmp_path):
    from src.ingestion.coverage import archive, covers_bbox
    f = _tif(tmp_path / "old.tif", np.ones((10, 8)), from_origin(33.9, 5.0, 1, 1))
    sums = tmp_path / "sums"
    register_or_verify(f, sums)
    assert covers_bbox(f, [33.9, -4.8, 41.0, 5.0])
    assert not covers_bbox(f, [33.9, -4.8, 41.0, 5.5])  # misses the northern strip
    archive(f, sums, "test")
    assert not f.exists() and not (sums / "old.json").exists()
    assert list((tmp_path / "_archive").rglob("old.tif"))
