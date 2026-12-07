import numpy as np
import pandas as pd
import geopandas as gpd
import pytest
import yaml
from pathlib import Path

from src.indicators.rainfall_anomaly import _spi
from src.indicators.risk_index import compute_hazard_indices

CONFIG = yaml.safe_load((Path(__file__).parent.parent / "config.yaml").read_text(encoding="utf-8"))
COLS = CONFIG["columns"]


def _frame(spi, ndvi, exposure, rain_mm=None):
    return gpd.GeoDataFrame({
        COLS["avg_rainfall"]: rain_mm if rain_mm is not None else [200.0] * len(spi),
        COLS["spi"]: spi,
        COLS["ndvi_deviation"]: ndvi,
        COLS["exposure"]: exposure,
    })


# ── SPI ────────────────────────────────────────────────────────────────────────
def test_spi_median_is_near_zero():
    history = np.random.default_rng(0).gamma(2.0, 30.0, size=30)
    assert abs(_spi(np.median(history), history)) < 0.3


def test_spi_is_relative_to_own_climatology():
    # The same 20 mm is a deficit where 100 mm is normal and a surplus where 5 mm is normal,
    # which a cross-county z-score cannot express.
    rng = np.random.default_rng(1)
    wet_county = rng.gamma(4.0, 25.0, size=30)
    dry_county = rng.gamma(2.0, 2.5, size=30)
    assert _spi(20.0, wet_county) < -1.0
    assert _spi(20.0, dry_county) > 1.0


def test_spi_handles_dry_years_and_zero_rain():
    history = np.array([0.0] * 10 + list(np.linspace(5, 60, 20)))
    assert _spi(0.0, history) < 0
    assert np.isfinite(_spi(0.0, history))


def test_spi_needs_enough_history():
    assert np.isnan(_spi(10.0, np.array([5.0, 10.0, 15.0])))


# ── Hazard indices ─────────────────────────────────────────────────────────────
def test_normal_month_raises_no_alerts():
    out = compute_hazard_indices(_frame([0.1, -0.2, 0.3], [0.0, -0.01, 0.01], [0.2, 0.5, 1.0]), CONFIG)
    assert set(out[COLS["flood_class"]]) == {"Normal"}
    assert set(out[COLS["drought_class"]]) == {"Normal"}
    assert set(out[COLS["dominant_hazard"]]) == {"None"}


def test_flood_and_drought_do_not_cancel():
    # Dry rainfall plus browning vegetation must stay a drought, not net out to "medium".
    out = compute_hazard_indices(_frame([-1.6], [-0.12], [0.5]), CONFIG)
    assert out[COLS["drought_class"]].iloc[0] == "Severe"
    assert out[COLS["flood_class"]].iloc[0] == "Normal"
    assert out[COLS["dominant_hazard"]].iloc[0] == "Drought"


@pytest.mark.parametrize("spi, expected", [(0.6, "Watch"), (1.2, "Warning"), (1.6, "Severe")])
def test_flood_classes_follow_wmo_spi_bounds(spi, expected):
    out = compute_hazard_indices(_frame([spi], [0.0], [0.5]), CONFIG)
    assert out[COLS["flood_class"]].iloc[0] == expected


def test_high_spi_on_little_rain_is_not_a_flood():
    # Dry-season case: 42 mm is 178% of normal, but it is not flood hazard.
    out = compute_hazard_indices(_frame([1.2, 1.2], [0.0, 0.0], [0.5, 0.5], rain_mm=[42.0, 150.0]), CONFIG)
    assert out[COLS["flood_class"]].tolist() == ["Normal", "Warning"]


def test_exposure_orders_but_never_reclassifies():
    out = compute_hazard_indices(_frame([1.2, 1.2], [0.0, 0.0], [0.0, 1.0]), CONFIG)
    assert out[COLS["flood_class"]].tolist() == ["Warning", "Warning"]
    assert out[COLS["priority"]].iloc[1] > out[COLS["priority"]].iloc[0]


def test_drought_weights_must_sum_to_one():
    bad = {**CONFIG, "hazard": {**CONFIG["hazard"], "drought_weights": {"rainfall": 0.7, "vegetation": 0.7}}}
    with pytest.raises(ValueError):
        compute_hazard_indices(_frame([0.0], [0.0], [0.0]), bad)
