"""
Put the current-period rasters on exactly the same pixels as their baselines.

An anomaly is only meaningful when the current value and the baseline are averaged over
the same pixels. Two mismatches broke that:

* Rainfall: the current month was masked to the county polygons, while the 1991-2020
  baseline was cropped to the bounding box. With all_touched zonal stats, coastal and
  border counties averaged different pixel sets now and in the baseline (Lamu's
  December mean shifted by 14%).
* NDVI: current and baseline sit on different grids, and the baseline carries MODIS
  fill pixels (-3000 x 0.0001 = -0.3) over Lake Turkana and Lake Victoria as if they
  were vegetation. That pulled lakeside county baselines down and hid vegetation stress.
"""
import numpy as np
import rasterio
from pathlib import Path
from rasterio.warp import reproject, Resampling
from rasterio.windows import from_bounds
from scipy import ndimage

# MOD13A1 NDVI valid range is -2000..10000 at scale 0.0001
NDVI_VALID_MIN, NDVI_VALID_MAX = -0.2, 1.0


def _write(path: Path, array: np.ndarray, profile: dict) -> None:
    """Write a single-band GeoTIFF atomically."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp.tif")
    try:
        with rasterio.open(tmp, "w", **profile) as dst:
            dst.write(array, 1)
        tmp.replace(path)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise


def crop_to_reference_grid(
    raster_path: Path, reference_path: Path, output_path: Path, nodata: float
) -> Path:
    """
    Crop raster_path to the reference raster's exact grid (same CRS, resolution, origin).

    Raises if the grids are not aligned: resampling rainfall would blur the totals the
    SPI is computed from, so a mismatch has to be fixed at ingestion instead.
    """
    with rasterio.open(reference_path) as ref:
        ref_crs, ref_transform, ref_shape = ref.crs, ref.transform, ref.shape
        ref_bounds = ref.bounds

    with rasterio.open(raster_path) as src:
        if src.crs != ref_crs:
            raise ValueError(f"CRS mismatch: {raster_path.name} {src.crs} vs {ref_crs}")
        if not np.allclose(src.res, (ref_transform.a, -ref_transform.e), rtol=1e-6):
            raise ValueError(f"Resolution mismatch: {raster_path.name} {src.res}")
        window = from_bounds(*ref_bounds, transform=src.transform)
        if (
            abs(window.col_off - round(window.col_off)) > 1e-3
            or abs(window.row_off - round(window.row_off)) > 1e-3
        ):
            raise ValueError(f"{raster_path.name} is not pixel-aligned with {reference_path.name}")
        window = window.round_offsets().round_lengths()
        data = src.read(1, window=window, boundless=True, fill_value=nodata)
        if src.nodata is not None and src.nodata != nodata:
            data = np.where(data == src.nodata, nodata, data)
        # CHIRPS declares no nodata but stores -9999 over the ocean
        data = np.where(data <= -9999, nodata, data).astype(np.float32)
        profile = {
            "driver": "GTiff", "dtype": "float32", "crs": ref_crs,
            "transform": src.window_transform(window),
            "width": data.shape[1], "height": data.shape[0],
            "count": 1, "nodata": nodata, "compress": "lzw",
        }

    if data.shape != ref_shape:
        raise ValueError(f"Cropped shape {data.shape} != reference {ref_shape}")
    _write(output_path, data, profile)
    print(f"  [OK] {output_path.name} on the baseline grid {data.shape}.")
    return output_path


def _ndvi_valid(array: np.ndarray, nodata: float) -> np.ndarray:
    return (array != nodata) & (array >= NDVI_VALID_MIN) & (array <= NDVI_VALID_MAX)


def ndvi_deviation_raster(
    current_path: Path, baseline_path: Path, output_path: Path, nodata: float = -9999.0
) -> Path:
    """
    Pixel-wise NDVI deviation (current - baseline) on the current raster's grid.

    Values outside the MOD13A1 valid range are treated as missing. Where the baseline was
    bilinearly resampled across a fill pixel, the neighbouring pixels are blends of fill
    and real NDVI, so the invalid mask is grown by one pixel before alignment. Only
    pixels valid in both layers are kept, so both sides of the difference cover the same
    ground.
    """
    with rasterio.open(current_path) as cur:
        cur_nd = cur.nodata if cur.nodata is not None else nodata
        current = cur.read(1).astype(np.float32)
        profile = {
            "driver": "GTiff", "dtype": "float32", "crs": cur.crs,
            "transform": cur.transform, "width": cur.width, "height": cur.height,
            "count": 1, "nodata": nodata, "compress": "lzw",
        }
        current = np.where(_ndvi_valid(current, cur_nd), current, np.nan)

    with rasterio.open(baseline_path) as base:
        base_nd = base.nodata if base.nodata is not None else nodata
        baseline = base.read(1).astype(np.float32)
        invalid = ndimage.binary_dilation(~_ndvi_valid(baseline, base_nd), iterations=1)
        baseline = np.where(invalid, np.nan, baseline)
        aligned = np.full(current.shape, np.nan, dtype=np.float32)
        reproject(
            source=baseline, destination=aligned,
            src_transform=base.transform, src_crs=base.crs,
            dst_transform=profile["transform"], dst_crs=profile["crs"],
            resampling=Resampling.bilinear,
            src_nodata=np.nan, dst_nodata=np.nan,
        )

    deviation = current - aligned
    deviation = np.where(np.isnan(deviation), nodata, deviation).astype(np.float32)
    _write(output_path, deviation, profile)
    valid = int((deviation != nodata).sum())
    print(f"  [OK] {output_path.name}: {valid:,} pixels valid in both current and baseline NDVI.")
    return output_path
