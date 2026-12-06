import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import geopandas as gpd
from pathlib import Path

from src.indicators.risk_index import CLASS_LABELS

_FLOOD_COLORS = dict(zip(CLASS_LABELS, ["#E8EEF4", "#9ECAE1", "#3182BD", "#08306B"]))
_DROUGHT_COLORS = dict(zip(CLASS_LABELS, ["#F4F0E8", "#FDD49E", "#FC8D59", "#B30000"]))
_ATTRIBUTION = (
    "Data: CHIRPS v2.0 (baseline 1991–2020), MODIS MOD13A1, KNBS 2019 Census | "
    "Boundaries: geoBoundaries | Author: Denis Lelaono"
)


def _period_label(config: dict) -> str:
    ing = config["ingestion"]
    return f"{ing['year']}-{str(ing['month']).zfill(2)}"


def _plot_classes(gdf, ax, class_col, palette, title):
    gdf.plot(
        color=gdf[class_col].astype(str).map(palette).fillna("#CCCCCC"),
        linewidth=0.5, ax=ax, edgecolor="0.3",
    )
    patches = [mpatches.Patch(color=c, label=lbl) for lbl, c in palette.items()]
    ax.legend(handles=patches, loc="lower left", fontsize=10, title="Class")
    ax.set_title(title, fontsize=14, pad=10)
    ax.set_axis_off()


def plot_risk_map(gdf: gpd.GeoDataFrame, config: dict) -> Path:
    cols = config["columns"]
    maps_dir = Path(config["paths"]["maps"])
    maps_dir.mkdir(parents=True, exist_ok=True)

    fig, axes = plt.subplots(1, 3, figsize=(27, 10))
    fig.suptitle(
        f"Kenya Flood and Drought Hazard — {_period_label(config)}",
        fontsize=20, fontweight="bold", y=0.98,
    )

    # Left panel: SPI against each county's own climatology (diverging, centred on 0)
    ax1 = axes[0]
    gdf.plot(
        column=cols["spi"],
        cmap="BrBG",
        vmin=-2.5, vmax=2.5,
        linewidth=0.5,
        ax=ax1,
        edgecolor="0.3",
        legend=True,
        legend_kwds={
            "label": "SPI-1 (negative = drier than normal)",
            "orientation": "horizontal",
            "shrink": 0.7,
            "pad": 0.05,
        },
        missing_kwds={"color": "lightgrey", "label": "No data"},
    )
    ax1.set_title("Rainfall vs 1991–2020 normal (SPI)", fontsize=14, pad=10)
    ax1.set_axis_off()

    _plot_classes(gdf, axes[1], cols["flood_class"], _FLOOD_COLORS, "Flood hazard class")
    _plot_classes(gdf, axes[2], cols["drought_class"], _DROUGHT_COLORS, "Drought hazard class")

    plt.annotate(
        _ATTRIBUTION,
        xy=(0.5, 0.02), xycoords="figure fraction",
        ha="center", fontsize=9, color="gray",
    )

    output_path = maps_dir / "kenya_risk_map.png"
    plt.savefig(output_path, dpi=200, bbox_inches="tight")
    plt.close()
    print(f"  [OK] Hazard map saved: {output_path}")
    return output_path


def plot_county_ranking(gdf: gpd.GeoDataFrame, config: dict, top_n: int = 15) -> Path:
    cols = config["columns"]
    maps_dir = Path(config["paths"]["maps"])
    maps_dir.mkdir(parents=True, exist_ok=True)

    top = gdf.nlargest(top_n, cols["priority"]).copy()
    colors = [
        _FLOOD_COLORS["Warning"] if h == "Flood"
        else _DROUGHT_COLORS["Warning"] if h == "Drought"
        else "#BBBBBB"
        for h in top[cols["dominant_hazard"]]
    ]

    fig, ax = plt.subplots(figsize=(10, 7))
    ax.barh(top[cols["county_name"]], top[cols["priority"]], color=colors)
    ax.set_xlabel("Priority score (hazard × population exposure, 0–1)", fontsize=12)
    ax.set_title(
        f"Top {top_n} Priority Counties — Kenya, {_period_label(config)}",
        fontsize=14, fontweight="bold",
    )
    ax.invert_yaxis()
    ax.set_xlim(0, 1)
    ax.legend(
        handles=[
            mpatches.Patch(color=_FLOOD_COLORS["Warning"], label="Flood-dominant"),
            mpatches.Patch(color=_DROUGHT_COLORS["Warning"], label="Drought-dominant"),
            mpatches.Patch(color="#BBBBBB", label="No hazard"),
        ],
        fontsize=10, loc="lower right",
    )
    plt.tight_layout()

    output_path = maps_dir / "county_risk_ranking.png"
    plt.savefig(output_path, dpi=200, bbox_inches="tight")
    plt.close()
    print(f"  [OK] County ranking chart saved: {output_path}")
    return output_path
