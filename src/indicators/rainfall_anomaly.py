import numpy as np
import rasterio
import geopandas as gpd
from pathlib import Path
from scipy import stats

from src.indicators._zonal import zonal


def _spi(value: float, history: np.ndarray) -> float:
    """
    Standardized Precipitation Index (McKee et al. 1993; WMO-No. 1090).

    Fits a gamma distribution to the county's baseline totals for this calendar month and
    maps the current total through it to a standard normal. Zero-rain years are handled
    with the usual mixed distribution: H(x) = q + (1 - q) G(x), q = share of dry years.
    """
    history = history[~np.isnan(history)]
    if np.isnan(value) or len(history) < 10:
        return np.nan
    wet = history[history > 0]
    q = 1.0 - len(wet) / len(history)
    if len(wet) < 5 or np.ptp(wet) == 0:
        return np.nan
    shape, _, scale = stats.gamma.fit(wet, floc=0)
    g = stats.gamma.cdf(value, shape, loc=0, scale=scale) if value > 0 else 0.0
    h = q + (1.0 - q) * g
    # Keep the probability off 0 and 1 so the index stays finite (|SPI| <= ~3.7)
    return float(stats.norm.ppf(np.clip(h, 1e-4, 1 - 1e-4)))


def _check_same_grid(raster_path: Path, baseline_paths: list) -> None:
    """Current and baseline rainfall must cover identical pixels, or the anomaly is biased."""
    with rasterio.open(raster_path) as src:
        ref = (src.crs, src.transform, src.shape)
    for p in baseline_paths:
        with rasterio.open(p) as src:
            if (src.crs, src.transform, src.shape) != ref:
                raise ValueError(
                    f"{Path(p).name} is not on the same grid as {Path(raster_path).name}; "
                    "crop the current raster with crop_to_reference_grid first."
                )


def compute_rainfall_anomaly(
    gdf: gpd.GeoDataFrame,
    raster_path: Path,
    baseline_paths: list,
    config: dict,
) -> gpd.GeoDataFrame:
    """
    Rainfall anomaly of each county against its OWN climatology.

    The previous version z-scored county means against each other, which measured
    aridity rather than anomaly: Mandera read as "dry" in every month of every year.
    Here each county is compared with the same calendar month over the baseline years.
    """
    cols = config["columns"]
    _check_same_grid(raster_path, baseline_paths)

    print("  Computing zonal statistics for current rainfall...")
    current = zonal(gdf, raster_path, ["mean", "max", "std"], config)

    print(f"  Computing county climatology from {len(baseline_paths)} baseline years...")
    history = np.column_stack([zonal(gdf, p, ["mean"], config)["mean"] for p in baseline_paths])

    gdf = gdf.copy()
    gdf[cols["avg_rainfall"]] = current["mean"]
    gdf["rainfall_max_mm"] = current["max"]
    gdf["rainfall_std_mm"] = current["std"]

    clim_mean = np.nanmean(history, axis=1)
    gdf[cols["clim_rainfall"]] = clim_mean
    gdf[cols["pct_of_normal"]] = np.where(clim_mean > 0, 100 * current["mean"] / clim_mean, np.nan)
    gdf[cols["spi"]] = [_spi(v, h) for v, h in zip(current["mean"], history)]

    spi = gdf[cols["spi"]]
    print(
        f"  [OK] SPI computed for {spi.notna().sum()}/{len(gdf)} counties "
        f"(range {spi.min():.2f} to {spi.max():.2f})."
    )
    return gdf
