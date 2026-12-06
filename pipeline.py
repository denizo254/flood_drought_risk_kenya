"""
Single-entry pipeline orchestrator.
Usage: python pipeline.py [--config config.yaml]
"""
import sys
import argparse
import yaml
import rasterio
import geopandas as gpd
from pathlib import Path
from shapely.geometry import box

from src.ingestion.download_rainfall import ingest_rainfall
from src.ingestion.download_rainfall_baseline import ingest_rainfall_baseline
from src.ingestion.download_boundaries import ingest_boundaries
from src.ingestion.download_population import ingest_population
from src.ingestion.download_dem import ingest_dem
from src.ingestion.download_ndvi import ingest_ndvi
from src.preprocessing.harmonize import crop_to_reference_grid
from src.indicators.rainfall_anomaly import compute_rainfall_anomaly
from src.indicators.ndvi_deviation import compute_ndvi_deviation
from src.indicators.population_density import compute_population_exposure
from src.indicators.slope import compute_slope_susceptibility
from src.indicators.risk_index import compute_hazard_indices
from src.visualization.risk_map import plot_risk_map, plot_county_ranking


def _try_ingest(fn, config: dict, label: str) -> None:
    """Run an optional ingestion step; warn and continue on auth/missing-key errors."""
    try:
        fn(config)
    except (OSError, EnvironmentError, FileNotFoundError) as exc:
        print(f"  [warn] Skipping {label}: {exc}")


def load_config(config_path: str = "config.yaml") -> dict:
    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def _check_rainfall_period(raster_path: Path, config: dict) -> None:
    """
    Rainfall file names are fixed in config, so changing ingestion.year/month alone would
    silently re-use the old month. CHIRPS records its source file name in the TIFF tags;
    refuse to run if it names a different month.
    """
    ing = config["ingestion"]
    expected = f"{ing['year']}.{int(ing['month']):02d}"
    with rasterio.open(raster_path) as src:
        doc = src.tags().get("TIFFTAG_DOCUMENTNAME", "")
    if doc and expected not in doc:
        raise ValueError(
            f"{raster_path.name} is CHIRPS '{Path(doc).name}', but config asks for {expected}. "
            "Update the data.rainfall_* file names in config.yaml for the new period."
        )


def _check_aoi_coverage(gdf: gpd.GeoDataFrame, grid_path: Path, config: dict) -> None:
    """Report county area outside the rainfall grid: it is excluded from the SPI."""
    eq = "ESRI:102022"  # Africa Albers Equal Area
    with rasterio.open(grid_path) as src:
        grid = gpd.GeoSeries([box(*src.bounds)], crs=src.crs).to_crs(eq).iloc[0]
    counties = gdf.to_crs(eq)
    outside = counties.geometry.difference(grid).area / 1e6
    total = counties.geometry.area / 1e6
    for name, km2, tot in zip(gdf[config["columns"]["county_name"]], outside, total):
        if km2 > 1:
            print(f"  [warn] {name}: {km2:,.0f} km2 ({100 * km2 / tot:.1f}%) lies outside the "
                  f"AOI box {config['ingestion']['kenya_bbox']} and is not analysed.")


def run_pipeline(config: dict) -> gpd.GeoDataFrame:
    raw_dir = Path(config["paths"]["raw_data"])
    processed_dir = Path(config["paths"]["processed_data"])
    reports_dir = Path(config["paths"]["reports"])
    reports_dir.mkdir(parents=True, exist_ok=True)
    processed_dir.mkdir(parents=True, exist_ok=True)

    # ── 1. Ingestion ───────────────────────────────────────────────────────────
    print("\n[1/6] Ingesting data...")
    counties_path = ingest_boundaries(config)
    rainfall_raw_path = ingest_rainfall(config)
    baseline_paths = ingest_rainfall_baseline(config)
    ingest_population(config)
    _try_ingest(ingest_dem, config, "DEM (set OPENTOPO_API_KEY to enable)")
    _try_ingest(ingest_ndvi, config, "NDVI (Planetary Computer unreachable)")

    # ── 2. Preprocessing ───────────────────────────────────────────────────────
    print("\n[2/6] Cropping current rainfall to the baseline grid...")
    _check_rainfall_period(rainfall_raw_path, config)
    # Same pixels as the 1991-2020 baseline, so SPI compares like with like. Masking only
    # the current month to the county polygons (the old step) shifted coastal county
    # means by up to 14%. Regenerated every run: it is cheap and can never go stale.
    clipped_path = processed_dir / config["data"]["rainfall_clipped"]
    crop_to_reference_grid(
        raster_path=rainfall_raw_path,
        reference_path=baseline_paths[0],
        output_path=clipped_path,
        nodata=config["zonal_stats"]["nodata"],
    )

    # ── 3. Load boundaries ─────────────────────────────────────────────────────
    print("\n[3/6] Loading county boundaries...")
    gdf = gpd.read_file(counties_path)
    if gdf.crs is None:
        gdf = gdf.set_crs(config["project"]["crs"])
    elif gdf.crs != config["project"]["crs"]:
        gdf = gdf.to_crs(config["project"]["crs"])
    if gdf.geometry.isna().any() or gdf.geometry.is_empty.any():
        raise ValueError("County layer has null or empty geometries.")
    if not gdf.is_valid.all():
        print(f"  [warn] Repairing {int((~gdf.is_valid).sum())} invalid county geometries (make_valid).")
        gdf["geometry"] = gdf.geometry.make_valid()
    name_col = config["columns"]["county_name"]
    if gdf[name_col].duplicated().any():
        raise ValueError(f"Duplicate county names: {gdf.loc[gdf[name_col].duplicated(), name_col].tolist()}")
    print(f"  [OK] {len(gdf)} counties loaded (CRS: {gdf.crs}).")
    _check_aoi_coverage(gdf, clipped_path, config)

    # ── 4. Compute indicators ──────────────────────────────────────────────────
    print("\n[4/6] Computing indicators...")
    gdf = compute_rainfall_anomaly(gdf, clipped_path, baseline_paths, config)
    gdf = compute_ndvi_deviation(
        gdf,
        raw_dir / config["data"]["ndvi_file"],
        raw_dir / config["data"]["ndvi_baseline_file"],
        config,
    )
    gdf = compute_population_exposure(
        gdf,
        raw_dir / config["data"]["population_file"],
        Path(config["data"]["census_file"]),
        config,
    )
    gdf = compute_slope_susceptibility(gdf, raw_dir / config["data"]["dem_file"], config)

    # ── 5. Hazard indices ──────────────────────────────────────────────────────
    print("\n[5/6] Computing flood and drought hazard indices...")
    gdf = compute_hazard_indices(gdf, config)

    # ── 6. Export ──────────────────────────────────────────────────────────────
    print("\n[6/6] Exporting results & generating maps...")
    cols = config["columns"]
    report_cols = [
        cols["county_name"],
        cols["avg_rainfall"],
        cols["clim_rainfall"],
        cols["pct_of_normal"],
        cols["spi"],
        cols["ndvi_deviation"],
        cols["population"],
        "population_worldpop",
        cols["pop_density"],
        cols["exposure"],
        cols["slope"],
        cols["flood_hazard"],
        cols["flood_class"],
        cols["drought_hazard"],
        cols["drought_class"],
        cols["dominant_hazard"],
        cols["priority"],
    ]
    report_path = reports_dir / config["data"]["risk_report"]
    gdf[report_cols].sort_values(cols["priority"], ascending=False).to_csv(report_path, index=False)
    print(f"  [OK] Report saved: {report_path}")

    plot_risk_map(gdf, config)
    plot_county_ranking(gdf, config)

    return gdf


def _print_summary(gdf: gpd.GeoDataFrame, config: dict) -> None:
    cols = config["columns"]
    print("\n" + "=" * 55)
    print("  PIPELINE COMPLETE")
    print("=" * 55)
    print(f"\nTop 5 priority counties:\n")
    top5 = gdf.nlargest(5, cols["priority"])[
        [cols["county_name"], cols["spi"], cols["dominant_hazard"],
         cols["flood_class"], cols["drought_class"], cols["priority"]]
    ]
    print(top5.to_string(index=False))
    print()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Flood-Drought Risk Kenya pipeline")
    parser.add_argument("--config", default="config.yaml", help="Path to config.yaml")
    args = parser.parse_args()

    cfg = load_config(args.config)
    result = run_pipeline(cfg)
    _print_summary(result, cfg)
