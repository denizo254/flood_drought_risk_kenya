import numpy as np
import pandas as pd
import geopandas as gpd
from pathlib import Path

from src.indicators._zonal import zonal, minmax

# Africa Albers Equal Area, for county areas in km²
_EQUAL_AREA_CRS = "ESRI:102022"


def compute_population_exposure(
    gdf: gpd.GeoDataFrame,
    pop_path: Path,
    census_path: Path,
    config: dict,
) -> gpd.GeoDataFrame:
    """
    Population exposure per county.

    Headcount comes from the 2019 KNBS census when the reference table is present, else
    from WorldPop 2020. WorldPop's unconstrained Kenya model is projected from the 2009
    census, whose north-eastern counts were disputed as inflated: it puts Mandera at ~3x
    its 2019 census count. The WorldPop total is still reported for comparison.

    Exposure is log10(total population), min-max scaled to [0, 1]. Total headcount, not
    density, is what matters for "how many people a hazard reaches", and density would
    rank sparsely settled pastoral counties at the bottom regardless of need. The log
    stops Nairobi alone from compressing every other county towards zero.
    Falls back to zeros when neither source is available.
    """
    cols = config["columns"]
    name_col = cols["county_name"]
    gdf = gdf.copy()

    worldpop = np.full(len(gdf), np.nan)
    if pop_path.exists():
        worldpop = zonal(gdf, pop_path, ["sum"], config, all_touched=False)["sum"]
    gdf["population_worldpop"] = worldpop

    if census_path.exists():
        census = pd.read_csv(census_path).set_index(name_col)["population_2019"]
        total = gdf[name_col].map(census).to_numpy(dtype=float)
        unmatched = gdf.loc[np.isnan(total), name_col].tolist()
        if unmatched:
            raise ValueError(f"Counties missing from {census_path.name}: {unmatched}")
        source = "KNBS 2019 census"
    elif pop_path.exists():
        total = worldpop
        source = "WorldPop 2020"
    else:
        print(f"  [warn] No population source found ({pop_path.name}, {census_path.name}) — using zeros.")
        gdf[cols["population"]] = 0.0
        gdf[cols["pop_density"]] = 0.0
        gdf[cols["exposure"]] = 0.0
        return gdf

    area_km2 = gdf.to_crs(_EQUAL_AREA_CRS).geometry.area.to_numpy() / 1e6

    gdf[cols["population"]] = total
    gdf[cols["pop_density"]] = total / area_km2
    gdf[cols["exposure"]] = minmax(np.log10(np.maximum(total, 1)))

    print(
        f"  [OK] Population exposure computed for {len(gdf)} counties from {source} "
        f"(national total {np.nansum(total) / 1e6:.1f} M)."
    )
    return gdf
