"""
Generate the scientific report (.docx) from the pipeline outputs.

Every number in the report is read from outputs/reports/county_risk_report.csv, config.yaml
and the raster metadata at build time, so the narrative cannot drift from the results.
Run after `python pipeline.py`. Needs python-docx (requirements-pipeline.txt).
"""
import calendar
from datetime import date
from pathlib import Path

import pandas as pd
import rasterio
import yaml
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).parent
OUT_PATH = ROOT / "outputs" / "reports" / "kenya_flood_drought_risk_report.docx"
DASHBOARD_URL = "https://flooddroughtriskkenya-dfuqhmd2otleuftuahjvbp.streamlit.app/"
CLASS_ORDER = ["Normal", "Watch", "Warning", "Severe"]
FLOOD_FILL = dict(zip(CLASS_ORDER, ["E8EEF4", "9ECAE1", "3182BD", "08306B"]))
DROUGHT_FILL = dict(zip(CLASS_ORDER, ["F4F0E8", "FDD49E", "FC8D59", "B30000"]))


# ── Formatting helpers ────────────────────────────────────────────────────────
def set_cell_bg(cell, hex_color):
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color)
    cell._tc.get_or_add_tcPr().append(shd)


def para(doc, text, align=WD_ALIGN_PARAGRAPH.JUSTIFY):
    p = doc.add_paragraph(text)
    p.alignment = align
    return p


def equation(doc, text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run(text).bold = True


def caption(doc, text):
    p = doc.add_paragraph(text)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.runs[0].italic = True


def bullets(doc, items):
    for title, body in items:
        p = doc.add_paragraph(style="List Bullet")
        p.add_run(title + ": ").bold = True
        p.add_run(body)


def table(doc, headers, rows, fills=None):
    t = doc.add_table(rows=len(rows) + 1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(headers):
        c = t.rows[0].cells[i]
        c.text = h
        run = c.paragraphs[0].runs[0]
        run.bold = True
        run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        set_cell_bg(c, "1F3864")
    for r, row in enumerate(rows, start=1):
        for i, v in enumerate(row):
            t.rows[r].cells[i].text = str(v)
            if fills and (r - 1, i) in fills:
                set_cell_bg(t.rows[r].cells[i], fills[(r - 1, i)])
    return t


def names(series, limit=None):
    items = list(series)
    if limit and len(items) > limit:
        items = items[:limit] + [f"{len(series) - limit} others"]
    if not items:
        return "none"
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def at_least(df, col, cls):
    return df[df[col].isin(CLASS_ORDER[CLASS_ORDER.index(cls):])]


# ── Inputs ────────────────────────────────────────────────────────────────────
def load_inputs():
    config = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    report = ROOT / config["paths"]["reports"] / config["data"]["risk_report"]
    # "None" is a hazard label, not a missing value
    df = pd.read_csv(report, keep_default_na=False, na_values=[""])
    ndvi_tags = {}
    ndvi_path = ROOT / config["paths"]["raw_data"] / config["data"]["ndvi_file"]
    if ndvi_path.exists():
        with rasterio.open(ndvi_path) as src:
            ndvi_tags = src.tags()
    return config, df, ndvi_tags


# ── Report ────────────────────────────────────────────────────────────────────
def build_report(doc, config, df, ndvi_tags):
    ing, hz = config["ingestion"], config["hazard"]
    month_name = calendar.month_name[int(ing["month"])]
    period = f"{month_name} {ing['year']}"
    b0, b1 = ing["baseline_years"]
    ndvi_years = ing["ndvi_baseline_years"]
    ndvi_year = ndvi_tags.get("NDVI_SOURCE_YEAR", str(ing["year"]))
    ndvi_proxy = ndvi_tags.get("NDVI_PROXY", "False") == "True"
    s, n = hz["spi_saturation"], hz["ndvi_saturation"]
    w = hz["drought_weights"]
    cl = hz["classes"]
    floor = hz["exposure_floor"]
    n_counties = len(df)

    df = df.sort_values("priority_score", ascending=False).reset_index(drop=True)
    flood_w = at_least(df, "flood_class", "Warning")
    flood_watch = at_least(df, "flood_class", "Watch")
    drought_w = at_least(df, "drought_class", "Warning")
    drought_watch = at_least(df, "drought_class", "Watch")
    alerts = df[(df.flood_class == "Severe") | (df.drought_class == "Severe")]
    dom = df["dominant_hazard"].value_counts()
    wettest = df.loc[df.spi_1.idxmax()]
    driest = df.loc[df.spi_1.idxmin()]
    browning = df.nsmallest(3, "ndvi_deviation")
    top = df.iloc[0]

    # ── Title page ────────────────────────────────────────────────────────────
    t = doc.add_paragraph()
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = t.add_run(f"Kenya County Flood and Drought Hazard Assessment:\n"
                    f"Rainfall and Vegetation Anomalies for {period}")
    run.bold = True
    run.font.size = Pt(18)
    doc.add_paragraph()
    a = doc.add_paragraph()
    a.alignment = WD_ALIGN_PARAGRAPH.CENTER
    a.add_run("Lelaono Denis\nSenior Geospatial Data Scientist").font.size = Pt(12)
    d = doc.add_paragraph()
    d.alignment = WD_ALIGN_PARAGRAPH.CENTER
    d.add_run(date.today().strftime("%B %Y")).font.size = Pt(11)
    doc.add_page_break()

    # ── Abstract ──────────────────────────────────────────────────────────────
    doc.add_heading("Abstract", 1)
    para(doc,
        f"This report assesses flood and drought hazard separately for each of Kenya's "
        f"{n_counties} counties in {period}. Rainfall is expressed as a one-month "
        f"Standardized Precipitation Index (SPI-1) against each county's own {b0}–{b1} "
        f"{month_name} climatology from CHIRPS v2.0, and vegetation condition as the MODIS "
        f"MOD13A1 NDVI deviation from the {ndvi_years[0]}–{ndvi_years[-1]} {month_name} mean. "
        f"Hazard scores are placed on fixed, WMO-anchored thresholds rather than rescaled "
        f"across counties, so a normal month produces no alerts. Population exposure from "
        f"the 2019 KNBS census orders counties within a class but never changes the class. "
        f"In {period}, {len(flood_w)} counties reached flood Warning or higher and "
        f"{len(drought_w)} reached drought Warning or higher; "
        f"{'none' if alerts.empty else len(alerts)} reached Severe. "
        f"County SPI ranged from {driest.spi_1:+.2f} ({driest.shapeName}) to "
        f"{wettest.spi_1:+.2f} ({wettest.shapeName}). The highest-priority county was "
        f"{top.shapeName} ({top.dominant_hazard.lower()}-dominant, priority "
        f"{top.priority_score:.2f}). The pipeline is version-controlled with Git and DVC, raw "
        f"inputs are SHA-256 verified, and results are published through an interactive "
        f"Streamlit dashboard."
    )

    # ── 1. Introduction ───────────────────────────────────────────────────────
    doc.add_heading("1. Introduction", 1)
    para(doc,
        "Kenya's terrain spans the Indian Ocean coast, semi-arid lowlands, the Rift Valley "
        "and the equatorial highlands, so flood and drought can occur in the same month in "
        "different counties. Pastoral counties in the north and east are exposed to "
        "rainfall deficits and pasture loss, while the Lake Victoria basin and the "
        "highlands are exposed to excess rainfall. Decision-makers in disaster risk "
        "reduction need county-level information that keeps these two hazards apart."
    )
    para(doc,
        "Composite indices that add wet and dry signals into one score let a wet anomaly "
        "cancel a dry one, and rescaling across counties turns every month into a ranking "
        "with a guaranteed 'high-risk' tail (Birkmann, 2006). This assessment avoids both: "
        "flood and drought are scored separately, each county is compared with its own "
        "climatology, and the scores sit on fixed thresholds so that results are "
        "comparable between months."
    )
    para(doc,
        f"The objectives are to (i) compute SPI-1 and NDVI deviation for all {n_counties} "
        f"counties for {period}; (ii) translate them into flood and drought hazard classes "
        f"on WMO-consistent thresholds; (iii) order counties for attention by population "
        f"exposure; and (iv) publish the results reproducibly through a dashboard."
    )

    # ── 2. Data ───────────────────────────────────────────────────────────────
    doc.add_heading("2. Data Sources", 1)
    ndvi_current_desc = (
        f"{month_name} {ndvi_year} (proxy for {ing['year']}: current composites unavailable)"
        if ndvi_proxy else f"{month_name} {ndvi_year}"
    )
    table(doc, ["Layer", "Product", "Resolution", "Period", "Use"], [
        ("Rainfall", "CHIRPS v2.0 Africa monthly", "0.05°", f"{period}; {month_name} {b0}–{b1}", "SPI-1"),
        ("Vegetation", "MODIS MOD13A1 v6.1 NDVI", "500 m, 16-day", f"{ndvi_current_desc}; {ndvi_years[0]}–{ndvi_years[-1]}", "NDVI deviation"),
        ("Population", "KNBS 2019 Census (WorldPop 2020 for comparison)", "County", "2019", "Exposure"),
        ("Terrain", "NASADEM (reprocessed SRTM)", "3 arc-sec", "2000", "Context only"),
        ("Boundaries", "geoBoundaries KEN ADM1", "Vector", "—", f"{n_counties} counties"),
    ])
    caption(doc, "Table 1. Input datasets.")
    para(doc,
        f"CHIRPS blends satellite infrared precipitation estimates with station data "
        f"(Funk et al., 2015). The {period} raster and the thirty {month_name} rasters of "
        f"{b0}–{b1} are cropped to the same 0.05° grid covering {ing['kenya_bbox']} "
        f"(west, south, east, north), which contains every county in full."
    )
    para(doc,
        f"MOD13A1 NDVI composites (Didan, 2015) are read as Cloud-Optimized GeoTIFFs from "
        f"the Microsoft Planetary Computer. Monthly NDVI is the mean of the 16-day composites "
        f"in the month; values outside the product's valid range (−0.2 to 1.0) and fill "
        f"values are excluded."
    )
    para(doc,
        "Population totals come from the 2019 Kenya Population and Housing Census. WorldPop "
        "2020 (Stevens et al., 2015) is reported alongside but not used for exposure: its "
        "unconstrained Kenya model is projected from the 2009 census, whose north-eastern "
        "counts were disputed, and it places Mandera at roughly three times its 2019 census "
        "count. Terrain relief from NASADEM, the 2020 reprocessing of SRTM (Farr et al., 2007), is reported for context and is not scored, "
        "because the sign of its effect on flood hazard is not fixed at county scale."
    )

    # ── 3. Methodology ────────────────────────────────────────────────────────
    doc.add_heading("3. Methodology", 1)

    doc.add_heading("3.1 Pipeline and data integrity", 2)
    para(doc,
        "A single orchestrator (pipeline.py) runs six stages: ingestion, preprocessing, "
        "boundary checks, indicators, hazard indices and export. Every parameter (paths, "
        "thresholds, weights, period) is read from config.yaml. Downloaded files are "
        "streamed to a temporary name and renamed only when complete, and each raw file is "
        "checked against a SHA-256 record; a mismatch stops the run instead of being "
        "re-recorded. Raw rasters that no longer cover the configured AOI are archived, not "
        "deleted, before being fetched again. The pipeline also refuses to run when the "
        "CHIRPS file's own metadata names a different month from the configured period."
    )
    para(doc,
        "Before an anomaly is computed, the current and baseline layers are put on the same "
        "pixels. The current CHIRPS month is cropped to the exact grid of the baseline "
        "rasters, and NDVI deviation is computed pixel by pixel on a common grid using only "
        "pixels valid in both layers, then averaged per county. County boundaries are "
        "checked for null, empty, invalid and duplicate geometries, and areas are "
        "computed in an equal-area projection (Africa Albers, ESRI:102022)."
    )

    doc.add_heading("3.2 Rainfall anomaly: SPI-1", 2)
    para(doc,
        f"For each county, the mean areal rainfall of {month_name} in each year {b0}–{b1} "
        f"is fitted with a two-parameter gamma distribution (location fixed at zero). "
        f"Dry years are handled with the mixed distribution H(x) = q + (1 − q)·G(x), where "
        f"q is the share of zero-rain years (McKee et al., 1993; WMO, 2012). The "
        f"{period} county mean is passed through H and then through the inverse standard "
        f"normal:"
    )
    equation(doc, "SPI_c  =  Φ⁻¹( H_c(R_c) )")
    para(doc,
        "Because each county is compared with its own history, a given rainfall total can "
        "be a deficit in a wet county and a surplus in a dry one. A cross-county z-score "
        "would instead measure aridity and mark the arid north as 'dry' every month."
    )

    doc.add_heading("3.3 Vegetation anomaly: NDVI deviation", 2)
    equation(doc, "ΔNDVI_c  =  mean over county of ( NDVI_current − NDVI_baseline )")
    para(doc,
        "Negative values indicate vegetation that is browner than usual for the month, "
        "consistent with moisture stress."
    )

    doc.add_heading("3.4 Hazard scores and classes", 2)
    para(doc, "Flood and drought hazard are scored separately on a fixed 0–1 scale:")
    equation(doc, f"Flood_c  =  clip( SPI_c / {s:g}, 0, 1 )      if R_c ≥ {hz['flood_min_rain_mm']} mm, else 0")
    equation(doc, f"Drought_c  =  {w['rainfall']:g} · clip( −SPI_c / {s:g}, 0, 1 )  +  "
                  f"{w['vegetation']:g} · clip( −ΔNDVI_c / {n:g}, 0, 1 )")
    para(doc,
        f"An SPI of ±{s:g} (WMO 'extreme') saturates the rainfall term, and an NDVI deficit of "
        f"{n:g} saturates the vegetation term. The minimum of {hz['flood_min_rain_mm']} mm "
        f"prevents dry-season months, where a small total can still produce a large SPI, "
        f"from being read as flood hazard. Classes use lower bounds of {cl['watch']:g} "
        f"(Watch), {cl['warning']:g} (Warning) and {cl['severe']:g} (Severe); for flood, "
        f"{cl['warning']:g} and {cl['severe']:g} correspond to SPI {cl['warning'] * s:g} and "
        f"{cl['severe'] * s:g}, the WMO 'moderately' and 'severely' wet thresholds. A county "
        f"with no valid SPI is labelled 'No data' rather than 'Normal'."
    )

    doc.add_heading("3.5 Priority score", 2)
    equation(doc, f"Priority_c  =  max(Flood_c, Drought_c) · ( {floor:g} + {1 - floor:g} · E_c )")
    para(doc,
        "E_c is log10 of the county's 2019 census population, min-max scaled across "
        "counties. Total headcount, not density, measures how many people a hazard reaches, "
        "and the logarithm stops Nairobi from compressing every other county towards zero. "
        f"The floor of {floor:g} means exposure can at most halve a county's priority: it "
        "orders counties within a hazard class but cannot move a county between classes."
    )

    # ── 4. Results ────────────────────────────────────────────────────────────
    doc.add_heading("4. Results", 1)
    doc.add_heading("4.1 Overview", 2)
    para(doc,
        f"Of {n_counties} counties, {dom.get('Flood', 0)} are flood-dominant, "
        f"{dom.get('Drought', 0)} drought-dominant and {dom.get('None', 0)} below Watch "
        f"for both hazards. {len(flood_watch)} counties are at flood Watch or higher "
        f"({len(flood_w)} at Warning or higher) and {len(drought_watch)} at drought Watch "
        f"or higher ({len(drought_w)} at Warning or higher). "
        + (f"Severe-level counties: {names(alerts.shapeName)}. " if len(alerts)
           else "No county reached Severe, the WMO 'severely' wet or dry level. ")
        + f"County SPI ranged from {driest.spi_1:+.2f} in {driest.shapeName} "
        f"({driest.rainfall_pct_of_normal:.0f}% of normal) to {wettest.spi_1:+.2f} in "
        f"{wettest.shapeName} ({wettest.rainfall_pct_of_normal:.0f}% of normal)."
    )
    counts = pd.DataFrame({
        "Flood": df.flood_class.value_counts(),
        "Drought": df.drought_class.value_counts(),
    }).reindex(CLASS_ORDER + ["No data"]).fillna(0).astype(int)
    counts = counts[counts.sum(axis=1) > 0]
    table(doc, ["Class", "Flood (counties)", "Drought (counties)"],
          [(c, r.Flood, r.Drought) for c, r in counts.iterrows()])
    caption(doc, f"Table 2. Hazard class counts, {period}.")

    doc.add_heading("4.2 Priority counties", 2)
    top10 = df.head(10)
    rows, fills = [], {}
    for i, r in enumerate(top10.itertuples()):
        rows.append((r.shapeName, f"{r.priority_score:.2f}", r.dominant_hazard,
                     r.flood_class, r.drought_class, f"{r.spi_1:+.2f}",
                     f"{r.rainfall_pct_of_normal:.0f}%", f"{r.ndvi_deviation:+.3f}"))
        if r.flood_class in FLOOD_FILL:
            fills[(i, 3)] = FLOOD_FILL[r.flood_class]
        if r.drought_class in DROUGHT_FILL:
            fills[(i, 4)] = DROUGHT_FILL[r.drought_class]
    table(doc, ["County", "Priority", "Dominant", "Flood", "Drought", "SPI-1",
                "% normal", "ΔNDVI"], rows, fills)
    caption(doc, f"Table 3. Ten highest-priority counties, {period}.")

    doc.add_heading("4.3 Flood hazard", 2)
    fl = flood_w.sort_values("spi_1", ascending=False)
    para(doc,
        (f"Flood Warning or higher was reached in {names(fl.shapeName)}, with SPI from "
         f"{fl.spi_1.min():+.2f} to {fl.spi_1.max():+.2f} and {fl.avg_rainfall_mm.min():.0f}–"
         f"{fl.avg_rainfall_mm.max():.0f} mm of rain ({fl.rainfall_pct_of_normal.min():.0f}–"
         f"{fl.rainfall_pct_of_normal.max():.0f}% of normal). " if len(fl)
         else "No county reached flood Warning. ")
        + f"A further {len(flood_watch) - len(flood_w)} counties are at flood Watch. "
        + _dry_season_note(df, hz)
    )

    doc.add_heading("4.4 Drought hazard", 2)
    dr = drought_w.sort_values("drought_hazard", ascending=False)
    para(doc,
        (f"Drought Warning or higher was reached in {names(dr.shapeName)}. " if len(dr)
         else "No county reached drought Warning. ")
        + f"The largest vegetation deficits were in {names(browning.shapeName)} "
        f"(ΔNDVI {browning.ndvi_deviation.min():+.3f} to {browning.ndvi_deviation.max():+.3f}). "
        + _drought_driver_note(dr, hz)
    )

    for fig, cap in (
        ("kenya_risk_map.png", f"Figure 1. SPI-1, flood class and drought class by county, {period}."),
        ("county_risk_ranking.png", f"Figure 2. Fifteen highest-priority counties, {period}."),
    ):
        path = ROOT / config["paths"]["maps"] / fig
        if path.exists():
            doc.add_picture(str(path), width=Cm(16))
            doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
            caption(doc, cap)

    # ── 5. Dashboard ──────────────────────────────────────────────────────────
    doc.add_heading("5. Interactive Dashboard", 1)
    para(doc, "The results are published as a Streamlit dashboard:")
    u = doc.add_paragraph()
    u.alignment = WD_ALIGN_PARAGRAPH.CENTER
    u.add_run(DASHBOARD_URL).font.color.rgb = RGBColor(0x00, 0x56, 0xB2)
    bullets(doc, [
        ("Headline counts", "Counties at flood and drought Watch and Warning or higher."),
        ("Choropleth map", "Priority, drought hazard, flood hazard or SPI by county, "
                           "filterable by dominant hazard."),
        ("Priority ranking", "Top-N counties coloured by dominant hazard."),
        ("County spotlight", "Rainfall against the 1991–2020 normal, SPI wording per WMO, and "
                             "the county's position on an SPI vs NDVI-deviation scatter."),
        ("Hazard heatmap and table", "All counties on fixed 0–1 scales, plus the full data table."),
    ])

    # ── 6. Limitations ────────────────────────────────────────────────────────
    doc.add_heading("6. Limitations and Uncertainty", 1)
    lims = [
        ("Monthly, county-mean scale",
         "SPI-1 on county means smooths short convective events and local flooding; a "
         "dry county can still have a damaging flash flood."),
        ("Hazard, not impact",
         "Scores describe meteorological and vegetation anomalies. They are not calibrated "
         "against observed flood or drought losses."),
        ("Short NDVI baseline",
         f"The NDVI baseline covers {len(ndvi_years)} years ({ndvi_years[0]}–{ndvi_years[-1]}); "
         "a single anomalous year in that window shifts the reference. MODIS compositing "
         "reduces but does not remove cloud effects over the western highlands."),
        ("CHIRPS uncertainty",
         "Gauge density is low in northern and north-eastern Kenya, where CHIRPS leans "
         "more on satellite estimates."),
        ("Population vintage",
         "Exposure uses 2019 census totals and does not capture growth or displacement since."),
    ]
    if ndvi_proxy:
        lims.append(("NDVI proxy year",
                     f"{month_name} {ing['year']} composites were unavailable; {ndvi_year} was used."))
    bullets(doc, lims)

    # ── 7. Conclusions ────────────────────────────────────────────────────────
    doc.add_heading("7. Conclusions", 1)
    para(doc,
        f"Scored against each county's own climatology on fixed thresholds, {period} shows "
        f"{len(flood_w)} counties at flood Warning or higher and {len(drought_w)} at drought "
        f"Warning or higher, with {top.shapeName} the highest priority. Keeping flood and "
        f"drought separate shows where both hazards appear in the same month, which a "
        f"single composite would net out."
    )
    para(doc,
        "Recommended next steps: (i) run the pipeline for each month to build a time "
        "series and multi-month SPI (SPI-3) for agricultural drought; (ii) validate the "
        "classes against NDMA drought phase classifications and recorded flood events; "
        "(iii) lengthen the NDVI baseline; and (iv) link Warning and Severe classes to "
        "anticipatory-action triggers."
    )

    # ── References ────────────────────────────────────────────────────────────
    doc.add_heading("References", 1)
    for ref in [
        "Birkmann, J. (2006). Measuring vulnerability to natural hazards: Towards disaster "
        "resilient societies. United Nations University Press.",
        "Didan, K. (2015). MOD13A1 MODIS/Terra Vegetation Indices 16-Day L3 Global 500 m SIN "
        "Grid V006. NASA EOSDIS Land Processes DAAC. https://doi.org/10.5067/MODIS/MOD13A1.006",
        "Farr, T. G., et al. (2007). The Shuttle Radar Topography Mission. Reviews of "
        "Geophysics, 45(2), RG2004.",
        "Funk, C., et al. (2015). The climate hazards infrared precipitation with stations — "
        "a new environmental record for monitoring extremes. Scientific Data, 2, 150066.",
        "Kenya National Bureau of Statistics (2019). 2019 Kenya Population and Housing "
        "Census, Volume I: Population by County and Sub-County. KNBS, Nairobi.",
        "McKee, T. B., Doesken, N. J., & Kleist, J. (1993). The relationship of drought "
        "frequency and duration to time scales. Proceedings of the 8th Conference on Applied "
        "Climatology, 179–184. American Meteorological Society.",
        "Stevens, F. R., Gaughan, A. E., Linard, C., & Tatem, A. J. (2015). Disaggregating "
        "census data for population mapping using random forests with remotely-sensed and "
        "ancillary data. PLOS ONE, 10(2), e0107042.",
        "UNDRR (2015). Sendai Framework for Disaster Risk Reduction 2015–2030. United Nations "
        "Office for Disaster Risk Reduction.",
        "WMO (2012). Standardized Precipitation Index User Guide (WMO-No. 1090). World "
        "Meteorological Organization, Geneva.",
    ]:
        p = doc.add_paragraph(ref)
        p.paragraph_format.left_indent = Cm(0.5)
        p.paragraph_format.first_line_indent = Cm(-0.5)
        p.paragraph_format.space_after = Pt(6)


def _dry_season_note(df, hz):
    """Counties with a high SPI that the minimum-rainfall rule kept out of flood hazard."""
    held = df[(df.spi_1 >= hz["classes"]["watch"] * hz["spi_saturation"])
              & (df.avg_rainfall_mm < hz["flood_min_rain_mm"])]
    if held.empty:
        return ""
    verb = "is" if len(held) == 1 else "are"
    return (f"{names(held.shapeName)} had above-normal SPI on less than "
            f"{hz['flood_min_rain_mm']} mm of rain and {verb} not counted as flood hazard: "
            f"unusual rain in a dry month, not flooding.")


def _drought_driver_note(dr, hz):
    """Say whether drought Warning counties are driven by rainfall, vegetation or both."""
    if dr.empty:
        return ""
    s, n = hz["spi_saturation"], hz["ndvi_saturation"]
    rain = (-dr.spi_1 / s).clip(0, 1) * hz["drought_weights"]["rainfall"]
    veg = (-dr.ndvi_deviation / n).clip(0, 1) * hz["drought_weights"]["vegetation"]
    veg_led = dr.shapeName[veg > rain]
    rain_led = dr.shapeName[rain >= veg]
    parts = []
    if len(rain_led):
        parts.append(f"rainfall deficit is the larger term in {names(rain_led)}")
    if len(veg_led):
        parts.append(f"vegetation stress is the larger term in {names(veg_led)}")
    return "Of these, " + "; ".join(parts) + "."


def main():
    config, df, ndvi_tags = load_inputs()
    if df["spi_1"].isna().all():
        raise SystemExit("Report CSV has no SPI values; run pipeline.py first.")
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)
    for section in doc.sections:
        section.top_margin = section.bottom_margin = Cm(2.5)
        section.left_margin = section.right_margin = Cm(2.5)

    build_report(doc, config, df, ndvi_tags)

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    doc.save(OUT_PATH)
    print(f"Saved: {OUT_PATH} ({OUT_PATH.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
