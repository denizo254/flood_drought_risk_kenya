import numpy as np
import geopandas as gpd
from pathlib import Path

from src.indicators._zonal import zonal, minmax


def compute_slope_susceptibility(
    gdf: gpd.GeoDataFrame,
    dem_path: Path,
    config: dict,
) -> gpd.GeoDataFrame:
    """
    Terrain variability (within-county DEM standard deviation), normalised to [0, 1].

    Reported as context only, not scored: at county scale, high relief marks flash-flood
    highlands, but the counties that flood most often (Tana River, Budalangi in Busia,
    the Kano plains) are flat riverine lowlands, so the sign of the effect is not fixed.
    NaN when the DEM is absent (zero would read as 'flat').
    """
    col = config["columns"]["slope"]

    if not dem_path.exists():
        print(f"  [warn] DEM not found ({dem_path.name}) — terrain variability left as NaN.")
        gdf = gdf.copy()
        gdf[col] = np.nan
        return gdf

    relief = zonal(gdf, dem_path, ["std"], config)["std"]

    gdf = gdf.copy()
    gdf[col] = minmax(relief)

    print(f"  [OK] Terrain variability computed for {len(gdf)} counties.")
    return gdf
