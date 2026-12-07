import numpy as np
import pandas as pd
import geopandas as gpd

CLASS_LABELS = ["Normal", "Watch", "Warning", "Severe"]


def _classify(score: pd.Series, classes: dict) -> pd.Series:
    bins = [-np.inf, classes["watch"], classes["warning"], classes["severe"], np.inf]
    return pd.cut(score, bins=bins, labels=CLASS_LABELS, right=False).astype(object).fillna("No data")


def compute_hazard_indices(gdf: gpd.GeoDataFrame, config: dict) -> gpd.GeoDataFrame:
    """
    Separate flood and drought hazard scores (0–1), alert classes, and a priority score.

        flood   = clip( SPI / s, 0, 1)      (0 if monthly rain < flood_min_rain_mm)
        drought = w_r · clip(-SPI / s, 0, 1) + w_v · clip(-NDVI_dev / n, 0, 1)

    s and n are fixed saturation points from config, not the observed min/max, so a
    normal month yields no alerts. Population exposure does not change a county's
    hazard class; it only orders counties within the same class:

        priority = max(flood, drought) · (floor + (1 − floor) · exposure)
    """
    cols = config["columns"]
    hz = config["hazard"]
    w = hz["drought_weights"]
    if abs(w["rainfall"] + w["vegetation"] - 1.0) > 1e-6:
        raise ValueError("hazard.drought_weights must sum to 1.0")

    gdf = gdf.copy()
    name_col = cols.get("county_name")
    # Missing SPI must not read as "normal rainfall": those counties get no score and no class.
    spi = gdf[cols["spi"]]
    no_spi = spi.isna()
    if no_spi.any():
        names = gdf.loc[no_spi, name_col].tolist() if name_col in gdf else int(no_spi.sum())
        print(f"  [warn] No SPI for {names}: hazard left as NaN (class 'No data').")
    # A missing NDVI term only removes vegetation evidence; drought still rests on SPI.
    ndvi_raw = gdf[cols["ndvi_deviation"]]
    if ndvi_raw.isna().any():
        print(f"  [warn] NDVI deviation missing for {int(ndvi_raw.isna().sum())} counties: "
              "vegetation term set to 0 (drought may be understated).")
    ndvi = ndvi_raw.fillna(0)
    s, n = hz["spi_saturation"], hz["ndvi_saturation"]

    # In a dry month, a small total can still be a large SPI (Turkana: 42 mm = SPI 1.2 in
    # Dec 2025). That is unusual rain, not flood hazard, so require a minimum amount.
    enough_rain = gdf[cols["avg_rainfall"]].fillna(0) >= hz["flood_min_rain_mm"]
    flood = (spi / s).clip(0, 1).where(enough_rain, 0.0).where(~no_spi)
    drought = w["rainfall"] * (-spi / s).clip(0, 1) + w["vegetation"] * (-ndvi / n).clip(0, 1)

    gdf[cols["flood_hazard"]] = flood
    gdf[cols["drought_hazard"]] = drought
    gdf[cols["flood_class"]] = _classify(flood, hz["classes"])
    gdf[cols["drought_class"]] = _classify(drought, hz["classes"])

    top = np.maximum(flood, drought)
    gdf[cols["dominant_hazard"]] = np.select(
        [no_spi, top < hz["classes"]["watch"], flood >= drought],
        ["No data", "None", "Flood"],
        default="Drought",
    )
    floor = hz["exposure_floor"]
    gdf[cols["priority"]] = top * (floor + (1 - floor) * gdf[cols["exposure"]].fillna(0))

    print(f"  [OK] Hazard indices computed for {len(gdf)} counties.")
    for label, col in (("Flood", cols["flood_class"]), ("Drought", cols["drought_class"])):
        counts = gdf[col].value_counts().reindex(CLASS_LABELS + ["No data"], fill_value=0)
        print(f"    {label:<8}: " + "  ".join(f"{k}={v}" for k, v in counts.items()))
    return gdf
