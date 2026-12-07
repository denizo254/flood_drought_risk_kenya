"""
Plain-language county briefings for non-specialist users.

A county disaster officer needs "what is happening, how bad, what should I consider doing",
not SPI values. These functions turn one row of county_risk_report.csv into a short
summary, suggested actions and an SMS-length message in English and Kiswahili.

The suggested actions are prompts tied to existing county contingency plans, not
instructions: the right response depends on local plans and budgets, and should be agreed
with the county disaster risk management office.
"""
import math

CLASS_ORDER = ["Normal", "Watch", "Warning", "Severe"]

# Kiswahili wording: draft, to be reviewed by a native speaker before operational use
CLASS_SW = {"Normal": "Kawaida", "Watch": "Uangalizi", "Warning": "Onyo", "Severe": "Hatari"}
HAZARD_SW = {"Drought": "Ukame", "Flood": "Mafuriko"}

ACTIONS = {
    ("Drought", "Watch"): "Monitor: check water-point, pasture and market reports with ward "
                          "officers and review the drought contingency plan.",
    ("Drought", "Warning"): "Prepare: convene the county disaster steering group, check water "
                            "trucking, livestock feed and food stocks, and brief ward "
                            "administrators and extension officers.",
    ("Drought", "Severe"): "Act: activate the drought contingency plan and any anticipatory-"
                           "action triggers, prioritising water and livestock support in the "
                           "worst-affected wards.",
    ("Flood", "Watch"): "Monitor: follow KMD forecasts and river levels, and clear drains and "
                        "culverts at known flood spots.",
    ("Flood", "Warning"): "Prepare: convene the county disaster steering group, pre-position "
                          "rescue and relief stocks, and warn communities in flood-prone areas.",
    ("Flood", "Severe"): "Act: activate the flood contingency plan and issue evacuation "
                         "advisories for flood-prone areas with KMD, WRA and Kenya Red Cross.",
}
ACTIONS_SW = {
    ("Drought", "Watch"): "Fuatilia hali ya maji na malisho.",
    ("Drought", "Warning"): "Itisha kamati ya maafa ya kaunti; kagua akiba ya maji na chakula.",
    ("Drought", "Severe"): "Anzisha mpango wa dharura wa ukame.",
    ("Flood", "Watch"): "Fuatilia utabiri wa KMD na viwango vya mito.",
    ("Flood", "Warning"): "Itisha kamati ya maafa; onya jamii zilizo maeneo ya mafuriko.",
    ("Flood", "Severe"): "Anzisha mpango wa dharura wa mafuriko; toa ushauri wa kuhama.",
}
ACTIONS_SMS = {
    ("Drought", "Watch"): "monitor water & pasture",
    ("Drought", "Warning"): "convene steering group; check water & feed stocks",
    ("Drought", "Severe"): "activate drought contingency plan",
    ("Flood", "Watch"): "follow KMD forecasts & river levels",
    ("Flood", "Warning"): "convene steering group; warn flood-prone areas",
    ("Flood", "Severe"): "activate flood plan; issue evacuation advisories",
}
NO_ACTION = "No action beyond routine monitoring."
NO_ACTION_SW = "Hakuna hatua maalum; endelea kufuatilia."

# NDVI deficit at which vegetation is called "below normal": the drought Watch level of
# the vegetation term (0.25 x ndvi_saturation 0.10)
VEG_THRESHOLD = 0.025


def _missing(x) -> bool:
    return x is None or (isinstance(x, float) and math.isnan(x))


def _rank(cls) -> int:
    return CLASS_ORDER.index(cls) if cls in CLASS_ORDER else -1


def headline(row) -> tuple:
    """(hazard, class) of the more severe of the two hazards; ties go to the dominant hazard."""
    d, f = row["drought_class"], row["flood_class"]
    if _rank(d) < 0 and _rank(f) < 0:
        return None, "No data"
    if _rank(d) == _rank(f):
        hazard = row.get("dominant_hazard")
        hazard = hazard if hazard in ("Drought", "Flood") else "Drought"
        return hazard, d
    return ("Drought", d) if _rank(d) > _rank(f) else ("Flood", f)


def _pop(n, sw=False) -> str:
    if _missing(n):
        return "n/a"
    if n >= 1e6:
        return f"milioni {n / 1e6:.2f}" if sw else f"{n / 1e6:.2f} million"
    return f"{n:,.0f}"


def _veg(ndvi, sw=False) -> str:
    if _missing(ndvi):
        return ""
    if ndvi <= -VEG_THRESHOLD:
        return "mimea chini ya kawaida" if sw else "vegetation below normal"
    if ndvi >= VEG_THRESHOLD:
        return "mimea juu ya kawaida" if sw else "vegetation above normal"
    return "mimea ya kawaida" if sw else "vegetation near normal"


def summary(row, period: str) -> str:
    """Two or three plain sentences for the County Spotlight."""
    name = row["shapeName"]
    hazard, cls = headline(row)
    if cls == "No data":
        return f"{name}: rainfall data for {period} is missing, so no hazard level can be given."
    pct, rain, normal = row["rainfall_pct_of_normal"], row["avg_rainfall_mm"], row["clim_mean_rainfall_mm"]
    text = (f"{name} received {rain:.0f} mm of rain in {period}, {pct:.0f}% of its 1991–2020 "
            f"normal of {normal:.0f} mm")
    veg = _veg(row["ndvi_deviation"])
    text += f", and {veg}. " if veg else ". "
    if cls == "Normal":
        text += "Neither flood nor drought is above normal levels. "
    else:
        text += f"{hazard} level: {cls.upper()}. "
        other_h = "Flood" if hazard == "Drought" else "Drought"
        other_c = row["flood_class"] if hazard == "Drought" else row["drought_class"]
        if other_c in ("Watch", "Warning", "Severe"):
            text += f"{other_h} level: {other_c}. "
    text += f"About {_pop(row['population_total'])} people live in the county."
    return text


def action(row) -> str:
    hazard, cls = headline(row)
    if cls == "No data":
        return "No hazard level is available; check the rainfall data before acting."
    return ACTIONS.get((hazard, cls), NO_ACTION)


def sms(row, period: str, lang: str = "en") -> str:
    """A short message for SMS or WhatsApp; most fit in one or two SMS segments."""
    name = row["shapeName"].upper()
    hazard, cls = headline(row)
    sw = lang == "sw"
    if cls == "No data":
        return f"{name} {period}: {'hakuna data ya mvua' if sw else 'no rainfall data'}."
    pct = row["rainfall_pct_of_normal"]
    if cls == "Normal":
        level = "HALI YA KAWAIDA" if sw else "NORMAL"
    elif sw:
        level = f"{HAZARD_SW[hazard].upper()}: {CLASS_SW[cls].upper()}"
    else:
        level = f"{hazard.upper()} {cls.upper()}"
    veg = _veg(row["ndvi_deviation"], sw)
    if sw:
        body = f"Mvua {pct:.0f}% ya kawaida" + (f", {veg}" if veg else "")
        act = ACTIONS_SW.get((hazard, cls), NO_ACTION_SW)
        return f"{name} {period}: {level}. {body}. Wakazi {_pop(row['population_total'], True)}. {act}"
    body = f"Rain {pct:.0f}% of normal" + (f", {veg}" if veg else "")
    act = ACTIONS_SMS.get((hazard, cls), "routine monitoring")
    return f"{name} {period}: {level}. {body}. Pop {_pop(row['population_total'])}. Action: {act}."
