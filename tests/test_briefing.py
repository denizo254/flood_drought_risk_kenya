"""Plain-language briefings must match the hazard classes and never hide missing data."""
import math

from src.visualization import briefing


def _row(**kw):
    row = {
        "shapeName": "Kilifi", "drought_class": "Warning", "flood_class": "Normal",
        "dominant_hazard": "Drought", "rainfall_pct_of_normal": 48.4, "avg_rainfall_mm": 39.2,
        "clim_mean_rainfall_mm": 81.0, "ndvi_deviation": -0.089, "population_total": 1453787.0,
    }
    row.update(kw)
    return row


def test_headline_takes_the_more_severe_hazard():
    assert briefing.headline(_row()) == ("Drought", "Warning")
    assert briefing.headline(_row(flood_class="Severe")) == ("Flood", "Severe")


def test_tie_goes_to_dominant_hazard():
    r = _row(drought_class="Watch", flood_class="Watch", dominant_hazard="Flood")
    assert briefing.headline(r) == ("Flood", "Watch")


def test_warning_summary_action_and_sms():
    r = _row()
    text = briefing.summary(r, "December 2025")
    assert "48%" in text and "WARNING" in text and "1.45 million" in text
    assert "vegetation below normal" in text
    assert briefing.action(r).startswith("Prepare")
    assert "DROUGHT WARNING" in briefing.sms(r, "Dec 2025")
    assert "UKAME: ONYO" in briefing.sms(r, "Des 2025", lang="sw")


def test_normal_county_gets_no_alarm():
    r = _row(drought_class="Normal", flood_class="Normal", dominant_hazard="None")
    assert "Neither flood nor drought" in briefing.summary(r, "December 2025")
    assert briefing.action(r) == briefing.NO_ACTION
    assert "NORMAL" in briefing.sms(r, "Dec 2025")


def test_missing_data_is_said_not_hidden():
    r = _row(drought_class="No data", flood_class="No data", dominant_hazard="No data",
             rainfall_pct_of_normal=math.nan)
    assert "missing" in briefing.summary(r, "December 2025")
    assert "check the rainfall data" in briefing.action(r)
    assert "no rainfall data" in briefing.sms(r, "Dec 2025")


def test_missing_ndvi_omits_vegetation_clause():
    text = briefing.summary(_row(ndvi_deviation=math.nan), "December 2025")
    assert "vegetation" not in text
