import numpy as np
import rasterio
import rasterstats
import geopandas as gpd
from pathlib import Path


def raster_nodata(raster_path: Path, fallback: float) -> float:
    """
    The raster's own declared nodata, else the config fallback.

    Each source uses a different sentinel (WorldPop -99999, MODIS -9999, SRTM 0,
    CHIRPS declares none but stores -9999). Passing one config value for all of them
    let WorldPop's -99999 pixels into the county means.
    """
    with rasterio.open(raster_path) as src:
        return src.nodata if src.nodata is not None else fallback


def zonal(
    gdf: gpd.GeoDataFrame, raster_path: Path, stats: list, config: dict, all_touched: bool = True
) -> dict:
    """
    Zonal statistics per county as {stat: np.ndarray}; counties with no valid pixels get NaN.

    all_touched=True suits means on coarse rasters (small counties still get pixels), but it
    counts boundary pixels in every county they touch, so pass False for sums.
    """
    nodata = raster_nodata(raster_path, config["zonal_stats"]["nodata"])
    results = rasterstats.zonal_stats(
        gdf, str(raster_path), stats=stats, nodata=nodata, all_touched=all_touched
    )
    return {
        stat: np.array([r[stat] if r[stat] is not None else np.nan for r in results], dtype=float)
        for stat in stats
    }


def minmax(values: np.ndarray) -> np.ndarray:
    v_min, v_max = np.nanmin(values), np.nanmax(values)
    if v_max == v_min:
        return np.zeros_like(values)
    return (values - v_min) / (v_max - v_min)
