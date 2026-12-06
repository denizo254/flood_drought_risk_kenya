import geopandas as gpd
from pathlib import Path

from src.indicators._zonal import zonal


def compute_ndvi_deviation(
    gdf: gpd.GeoDataFrame,
    ndvi_path: Path,
    baseline_path: Path,
    config: dict,
) -> gpd.GeoDataFrame:
    """
    NDVI deviation = current NDVI − long-term baseline NDVI.
    Negative values indicate vegetation stress (drought signal).
    Falls back to placeholder zeros when rasters are absent.
    """
    col = config["columns"]["ndvi_deviation"]

    if not ndvi_path.exists() or not baseline_path.exists():
        missing = [p for p in (ndvi_path, baseline_path) if not p.exists()]
        print(f"  [warn] NDVI rasters not found ({[p.name for p in missing]}) — using zeros.")
        gdf = gdf.copy()
        gdf[col] = 0.0
        return gdf

    current = zonal(gdf, ndvi_path, ["mean"], config)["mean"]
    baseline = zonal(gdf, baseline_path, ["mean"], config)["mean"]

    gdf = gdf.copy()
    gdf[col] = current - baseline

    print(f"  [OK] NDVI deviation computed for {len(gdf)} counties.")
    return gdf
