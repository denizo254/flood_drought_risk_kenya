import numpy as np
import geopandas as gpd
from pathlib import Path

from src.indicators._zonal import zonal
from src.preprocessing.harmonize import ndvi_deviation_raster


def compute_ndvi_deviation(
    gdf: gpd.GeoDataFrame,
    ndvi_path: Path,
    baseline_path: Path,
    config: dict,
) -> gpd.GeoDataFrame:
    """
    NDVI deviation = current NDVI - multi-year baseline NDVI, county mean of the pixel-wise
    difference over pixels valid in both layers. Negative values indicate vegetation stress.

    Differencing two county means taken from different grids let pixels that exist in only
    one layer (MODIS fill over lakes, the strip north of the AOI box) bias the result.
    Counties get NaN when the rasters are absent, so a missing layer is never read as
    "no stress".
    """
    col = config["columns"]["ndvi_deviation"]
    gdf = gdf.copy()

    if not ndvi_path.exists() or not baseline_path.exists():
        missing = [p.name for p in (ndvi_path, baseline_path) if not p.exists()]
        print(f"  [warn] NDVI rasters not found ({missing}) — NDVI deviation left as NaN.")
        gdf[col] = np.nan
        return gdf

    deviation_path = Path(config["paths"]["processed_data"]) / "ndvi_deviation.tif"
    ndvi_deviation_raster(ndvi_path, baseline_path, deviation_path,
                          nodata=config["zonal_stats"]["nodata"])
    gdf[col] = zonal(gdf, deviation_path, ["mean"], config)["mean"]

    missing = gdf.loc[gdf[col].isna(), config["columns"]["county_name"]].tolist()
    if missing:
        print(f"  [warn] No valid NDVI pixels for: {missing}")
    print(f"  [OK] NDVI deviation computed for {gdf[col].notna().sum()}/{len(gdf)} counties.")
    return gdf
