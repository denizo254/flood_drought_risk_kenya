"""Generate the formal scientific report as a .docx Word document."""
import sys
sys.path.insert(0, r"C:\Users\User\AppData\Local\Temp\docx_pkg")

from pathlib import Path
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
import docx.opc.constants

ROOT = Path(__file__).parent
OUT_PATH = ROOT / "outputs" / "reports" / "kenya_flood_drought_risk_report.docx"


def set_cell_bg(cell, hex_color):
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color)
    tcPr.append(shd)


def add_heading(doc, text, level):
    p = doc.add_heading(text, level=level)
    return p


def add_para(doc, text, bold=False, italic=False, size=None, align=None):
    p = doc.add_paragraph()
    run = p.add_run(text)
    run.bold = bold
    run.italic = italic
    if size:
        run.font.size = Pt(size)
    if align:
        p.alignment = align
    return p


def add_justified(doc, text):
    p = doc.add_paragraph(text)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    return p


def build_report(doc):
    # ── Title page ────────────────────────────────────────────────────────────
    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title.add_run(
        "Kenya Composite Flood-Drought Risk Index:\n"
        "A Multi-Source Remote Sensing Pipeline and\n"
        "Spatial Analysis for December 2025"
    )
    run.bold = True
    run.font.size = Pt(18)

    doc.add_paragraph()
    author = doc.add_paragraph()
    author.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = author.add_run("Lelaono Denis\nSenior Geospatial Data Scientist")
    r.font.size = Pt(12)

    date_p = doc.add_paragraph()
    date_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    date_p.add_run("May 2026").font.size = Pt(11)

    doc.add_page_break()

    # ── Abstract ──────────────────────────────────────────────────────────────
    add_heading(doc, "Abstract", 1)
    add_justified(doc,
        "This report presents a reproducible, cloud-augmented geospatial pipeline for "
        "computing a Composite Flood-Drought Risk Index (CFDRI) across all 47 counties of "
        "Kenya for the month of December 2025. Four satellite-derived and modelled data "
        "layers are integrated: precipitation anomaly from CHIRPS v2.0, vegetation stress "
        "from MODIS MOD13A1 NDVI, human exposure from WorldPop 2020 population density, "
        "and terrain susceptibility from the NASA SRTM 90 m digital elevation model. "
        "Indicator weights of 40 %, 30 %, 20 %, and 10 % respectively are applied to "
        "produce a normalised composite index on the [0, 1] interval. Results identify "
        "five counties as High risk — Makueni (0.848), Machakos (0.743), Kitui (0.734), "
        "Kisii (0.727), and Vihiga (0.705) — driven primarily by simultaneous above-normal "
        "rainfall and dense population exposure. The pipeline is version-controlled with "
        "DVC, all raw assets are integrity-checked with SHA-256, and outputs are delivered "
        "through an interactive Streamlit dashboard publicly accessible on Streamlit "
        "Community Cloud."
    )

    # ── 1. Introduction ───────────────────────────────────────────────────────
    add_heading(doc, "1. Introduction", 1)
    add_justified(doc,
        "Kenya's complex topography — spanning Indian Ocean coastline, semi-arid lowlands, "
        "the East African Rift Valley, and equatorial highlands — produces sharply "
        "contrasting hazard profiles across short distances. In the same season, pastoral "
        "communities in Turkana and Marsabit face drought-induced livestock mortality while "
        "smallholder farmers in the Lake Victoria basin and central highlands contend with "
        "flooding that destroys crops and infrastructure. Decision-makers in disaster risk "
        "reduction, agriculture, and humanitarian response therefore require spatially "
        "explicit, near-real-time information that distinguishes these co-occurring hazard "
        "types at the sub-national level."
    )
    add_justified(doc,
        "Composite risk indices that combine multiple Earth Observation (EO) products have "
        "proven effective in operationalising such information (Adger et al., 2004; "
        "Birkmann, 2006). However, reproducibility and data provenance remain persistent "
        "challenges: pipelines built on ad-hoc scripting are difficult to audit, update, or "
        "hand off to other analysts. This study addresses that gap by constructing a "
        "fully version-controlled pipeline using the Data Version Control (DVC) framework "
        "and committing all code and pointer files to a public Git repository."
    )
    add_justified(doc,
        "The specific objectives are: (i) download and preprocess four complementary "
        "hazard-exposure indicators for Kenya covering December 2025; (ii) compute a "
        "weighted Composite Flood-Drought Risk Index for all 47 counties; (iii) validate "
        "the spatial pattern against climatological expectations; and (iv) deliver findings "
        "through a publicly hosted interactive dashboard."
    )

    # ── 2. Data Sources ───────────────────────────────────────────────────────
    add_heading(doc, "2. Data Sources", 1)

    add_heading(doc, "2.1 CHIRPS v2.0 — Precipitation", 2)
    add_justified(doc,
        "The Climate Hazards Group InfraRed Precipitation with Station data (CHIRPS) "
        "version 2.0 provides daily and monthly precipitation estimates at 0.05° (~5.5 km) "
        "resolution from 1981 to the near-present (Funk et al., 2015). Monthly dekadal "
        "composites are blended from TMPA 3B42 satellite retrievals, atmospheric model "
        "fields, and ~15,000 quality-controlled rain gauge observations. For this study the "
        "December 2025 monthly raster was downloaded directly from the CHIRPS FTP server. "
        "A 30-year baseline (1991–2020) mean and standard deviation were derived from the "
        "same archive to compute the standardised precipitation anomaly (Z-score)."
    )

    add_heading(doc, "2.2 MODIS MOD13A1 — NDVI", 2)
    add_justified(doc,
        "The Terra MODIS MOD13A1 Version 6.1 product delivers 16-day composite NDVI at "
        "500 m spatial resolution. Cloud-cleared composites are produced using the "
        "constrained view angle — maximum value composite (CV-MVC) algorithm "
        "(Didan, 2015). Cloud-free tiles for December 2025 were accessed through the "
        "Microsoft Planetary Computer STAC API; where December 2025 tiles were unavailable "
        "at query time, the equivalent December 2024 composite was substituted as a "
        "phenologically matched baseline. NDVI deviation is calculated as the difference "
        "between the current and baseline composites."
    )

    add_heading(doc, "2.3 WorldPop 2020 — Population Density", 2)
    add_justified(doc,
        "The WorldPop 2020 unconstrained individual-level modelled population density "
        "grid for Kenya (100 m resolution, persons per hectare) was obtained from the "
        "WorldPop open data portal. This dataset integrates census microdata, "
        "OpenStreetMap building footprints, and random-forest dasymetric modelling to "
        "disaggregate population counts to grid cells (Stevens et al., 2015). County-level "
        "mean population density is derived by zonal statistics over county boundaries."
    )

    add_heading(doc, "2.4 SRTM 90 m — Digital Elevation Model", 2)
    add_justified(doc,
        "Terrain slope was derived from the NASA Shuttle Radar Topography Mission (SRTM) "
        "90 m void-filled DEM (Farr et al., 2007), accessed via the USGS EarthExplorer "
        "API. Mean county slope (degrees) was extracted by zonal statistics and used as a "
        "proxy for terrain-controlled runoff accumulation and flood exposure."
    )

    add_heading(doc, "2.5 Administrative Boundaries", 2)
    add_justified(doc,
        "County boundaries were sourced from the GADM/GeoBoundaries harmonised dataset "
        "(shapeGroup: KEN, Level 1), providing 47 polygon features with standardised "
        "shapeName, shapeISO, and shapeID attributes. The GeoJSON file (7.6 MB) is "
        "committed directly to the repository to support dashboard rendering without "
        "additional data access."
    )

    # ── 3. Methodology ────────────────────────────────────────────────────────
    add_heading(doc, "3. Methodology", 1)

    add_heading(doc, "3.1 Pipeline Architecture", 2)
    add_justified(doc,
        "The processing pipeline follows the CRISP-DM framework and is organised into "
        "four stages managed by DVC: (1) ingestion, (2) preprocessing, (3) analysis, and "
        "(4) reporting. Each stage is a discrete Python module under src/. DVC tracks "
        "intermediate and final data products via content-addressable SHA-256 pointer "
        "files (.dvc), ensuring full reproducibility — any analyst with access to the "
        "Google Drive remote can reconstruct all outputs with a single dvc repro command."
    )
    add_justified(doc,
        "All downloaded rasters are validated against stored SHA-256 checksums before "
        "being passed downstream. If a file on disk fails checksum verification it is "
        "automatically deleted and re-fetched. GeoTIFFs are written atomically: data is "
        "first streamed to a .tmp.tif sibling file and renamed to the target path only "
        "after the write succeeds, preventing corrupt half-written files."
    )

    add_heading(doc, "3.2 Precipitation Anomaly", 2)
    add_justified(doc,
        "For each county c, mean areal rainfall R_c (mm) is extracted by zonal mean "
        "over the CHIRPS raster. The standardised anomaly is:"
    )
    eq1 = doc.add_paragraph()
    eq1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = eq1.add_run("Z_c  =  (R_c  −  μ_c)  /  σ_c")
    r.bold = True
    add_justified(doc,
        "where μ_c and σ_c are the 30-year (1991–2020) county-level baseline mean and "
        "standard deviation. Counties with Z > 0 received above-normal rainfall (flood "
        "risk); counties with Z < 0 experienced deficit rainfall (drought risk)."
    )

    add_heading(doc, "3.3 Vegetation Stress Index", 2)
    add_justified(doc,
        "Mean NDVI is extracted for both the current period (December 2025 or 2024 "
        "fallback) and the 5-year baseline composite. The deviation:"
    )
    eq2 = doc.add_paragraph()
    eq2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = eq2.add_run("ΔNDVI_c  =  NDVI_current  −  NDVI_baseline")
    r.bold = True
    add_justified(doc,
        "Negative ΔNDVI indicates vegetation stress or die-back consistent with drought; "
        "positive values indicate greening, often associated with flood inundation or "
        "above-normal rainfall."
    )

    add_heading(doc, "3.4 Population Density Normalisation", 2)
    add_justified(doc,
        "County mean population density d_c is min-max normalised across all 47 counties "
        "to produce P_c ∈ [0, 1]. This indicator captures human exposure: densely "
        "populated counties face greater absolute losses from any given hazard intensity."
    )

    add_heading(doc, "3.5 Terrain Slope Normalisation", 2)
    add_justified(doc,
        "Mean county slope S_c is likewise min-max normalised to S̃_c ∈ [0, 1]. "
        "Higher slopes increase surface runoff velocity and can exacerbate both flash "
        "flooding on hillslopes and downstream inundation in valley bottoms."
    )

    add_heading(doc, "3.6 Composite Flood-Drought Risk Index", 2)
    add_justified(doc,
        "Before combining indicators, Z_c is normalised to Ẑ_c ∈ [0, 1] and ΔNDVI_c is "
        "inverted and normalised so that drought stress (negative deviation) maps to higher "
        "risk values. The composite index is then:"
    )
    eq3 = doc.add_paragraph()
    eq3.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = eq3.add_run(
        "CFDRI_c  =  0.40 · Ẑ_c  +  0.30 · (1 − ΔNDVI̊_c)  +  0.20 · P_c  +  0.10 · S̃_c"
    )
    r.bold = True
    add_justified(doc,
        "Indicator weights were assigned through expert elicitation informed by the UNDRR "
        "Sendai Framework priority areas and Kenya Meteorological Department operational "
        "guidance: rainfall anomaly is the primary driver (40 %), vegetation response "
        "integrates both drought and flood signal (30 %), population exposure determines "
        "impact magnitude (20 %), and terrain modulates runoff (10 %). Counties with "
        "CFDRI > 0.70 are classified High risk, 0.50–0.70 Medium, and < 0.50 Low."
    )

    # ── 4. Results ────────────────────────────────────────────────────────────
    add_heading(doc, "4. Results and Spatial Analysis", 1)

    add_heading(doc, "4.1 Overview", 2)
    add_justified(doc,
        "The analysis covers all 47 Kenyan counties. Five counties fall in the High risk "
        "category, 40 in Medium, and 2 in Low. The national mean CFDRI is 0.583 "
        "(SD = 0.098), with a range of 0.401 (Mombasa) to 0.848 (Makueni). The "
        "distribution is right-skewed, reflecting concentrated extreme risk in the "
        "south-central dryland counties that experienced anomalously high December rainfall "
        "on a normally dry base — a pattern consistent with a delayed Indian Ocean "
        "Dipole (IOD) positive phase persisting into late 2025."
    )

    add_heading(doc, "4.2 Top 10 Highest-Risk Counties", 2)
    add_justified(doc, "Table 1 summarises the ten counties with highest CFDRI:")

    # Table 1
    table = doc.add_table(rows=11, cols=6)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER

    headers = ["County", "CFDRI", "Category", "Rainfall Z", "ΔNDVI", "Pop (norm)"]
    hdr_row = table.rows[0]
    for i, h in enumerate(headers):
        cell = hdr_row.cells[i]
        cell.text = h
        cell.paragraphs[0].runs[0].bold = True
        set_cell_bg(cell, "1F3864")
        cell.paragraphs[0].runs[0].font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    data_rows = [
        ("Makueni",   "0.848", "High",   "+1.641", "−0.077", "0.998"),
        ("Machakos",  "0.743", "High",   "+0.853", "−0.078", "0.973"),
        ("Kitui",     "0.734", "High",   "+0.325", "−0.117", "0.997"),
        ("Kisii",     "0.727", "High",   "+1.680", "+0.012", "1.000"),
        ("Vihiga",    "0.705", "High",   "+1.612", "+0.014", "1.000"),
        ("Meru",      "0.687", "Medium", "−0.042", "−0.057", "0.999"),
        ("Narok",     "0.685", "Medium", "+0.315", "−0.071", "0.981"),
        ("Kajiado",   "0.690", "Medium", "+0.372", "−0.073", "0.978"),
        ("Nyamira",   "0.674", "Medium", "+1.371", "+0.021", "0.999"),
        ("Tharaka",   "0.648", "Medium", "−0.202", "−0.057", "0.999"),
    ]

    for r_idx, row_data in enumerate(data_rows):
        row = table.rows[r_idx + 1]
        for c_idx, val in enumerate(row_data):
            row.cells[c_idx].text = val
        if row_data[2] == "High":
            set_cell_bg(row.cells[2], "D73027")
            row.cells[2].paragraphs[0].runs[0].font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    doc.add_paragraph()
    cap = doc.add_paragraph("Table 1. Ten highest-risk counties, December 2025.")
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap.runs[0].italic = True

    add_heading(doc, "4.3 Spatial Patterns", 2)
    add_justified(doc,
        "High-risk counties cluster in two distinct zones. The first is the south-central "
        "drylands (Makueni, Machakos, Kitui), where below-normal NDVI (vegetation stress) "
        "coincides with strongly positive rainfall Z-scores, suggesting rapid runoff over "
        "degraded, low-infiltration soils — a compound flood-on-drought event. The second "
        "is the western highlands bordering Lake Victoria (Kisii, Vihiga, Nyamira), which "
        "recorded the highest rainfall anomalies in the country alongside near-maximum "
        "population density, amplifying exposure even though vegetation greened normally."
    )
    add_justified(doc,
        "Arid northern counties (Turkana, Marsabit, Mandera, Wajir) display the lowest "
        "CFDRI values despite negative NDVI deviations, because their low population "
        "density substantially reduces the composite score. Coastal counties (Mombasa, "
        "Kilifi, Kwale) show moderate CFDRI; below-average December rainfall suppressed "
        "their rainfall anomaly component."
    )

    # ── 5. Visualisation Strategy ─────────────────────────────────────────────
    add_heading(doc, "5. Visualisation Strategy", 1)

    add_heading(doc, "5.1 Interactive Streamlit Dashboard", 2)
    add_justified(doc,
        "An interactive dashboard was built using Streamlit 1.43 and Plotly 5.24.1 and "
        "deployed on Streamlit Community Cloud at:"
    )
    url_p = doc.add_paragraph()
    url_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = url_p.add_run(
        "https://flooddroughtriskkenya-dfuqhmd2otleuftuahjvbp.streamlit.app/"
    )
    r.font.color.rgb = RGBColor(0x00, 0x56, 0xB2)

    add_justified(doc,
        "The dashboard comprises five principal components:"
    )
    components = [
        ("KPI Summary Row",
         "Five headline metrics: total counties, High/Medium count, maximum and mean CFDRI."),
        ("Choropleth Map",
         "County-level CFDRI rendered on a carto-positron base map using "
         "px.choropleth_mapbox; a continuous RdYlGn_r colour scale highlights risk gradient. "
         "GeoJSON coordinates are simplified to 3 decimal places (~111 m accuracy) to reduce "
         "payload size from 7.5 MB to 3.2 MB and eliminate rendering lag on free-tier cloud CPU."),
        ("Top-N Ranking Bar Chart",
         "Horizontal bar chart of the N highest-risk counties (user-controlled slider, 5–20), "
         "colour-coded by risk category."),
        ("County Spotlight Panel",
         "Radar chart showing all four normalised indicators for a user-selected county, "
         "alongside a bivariate scatter plot of rainfall Z-score vs NDVI deviation for all "
         "counties with the spotlight county highlighted."),
        ("All-County Indicator Heatmap",
         "47-county × 5-indicator matrix, each indicator normalised 0–1, sorted by CFDRI "
         "descending, enabling rapid cross-county comparison of driving factors."),
    ]
    for name, desc in components:
        p = doc.add_paragraph(style="List Bullet")
        run_bold = p.add_run(name + ": ")
        run_bold.bold = True
        p.add_run(desc)

    add_heading(doc, "5.2 Desktop Visualisation (QGIS / ArcGIS Pro)", 2)
    add_justified(doc,
        "For print-quality cartographic outputs and advanced spatial analysis, the "
        "county_risk_report.csv is joined to the county boundary GeoJSON in QGIS 3.38 "
        "or ArcGIS Pro 3.3. Recommended layer configuration:"
    )
    qgis_steps = [
        "Load kenya_counties.geojson as a vector layer; join county_risk_report.csv on shapeName.",
        "Apply a Graduated classification on composite_risk_index using 3 classes (Low / Medium / High), "
        "colour-ramped #388e3c → #f9a825 → #d73027.",
        "Overlay SRTM hillshade (transparency 60 %) for terrain context.",
        "Label High-risk counties with shapeName in bold 9 pt Helvetica.",
        "For ArcGIS Pro: use the 3D Scene view with SRTM as surface elevation and the risk index "
        "extruded as county columns for stakeholder presentation.",
        "For temporal animation: load all 12 monthly CHIRPS rasters as a raster time series and "
        "use the Time Slider to animate rainfall anomaly evolution through 2025.",
    ]
    for step in qgis_steps:
        p = doc.add_paragraph(style="List Bullet")
        p.add_run(step)

    # ── 6. Limitations ────────────────────────────────────────────────────────
    add_heading(doc, "6. Limitations and Uncertainty", 1)
    limitations = [
        ("Temporal resolution",
         "County-level aggregation to monthly means masks intra-month extremes (e.g., a "
         "3-day convective rainfall event causing flash flooding in an otherwise dry month)."),
        ("NDVI cloud contamination",
         "MOD13A1's MVC compositing reduces but does not eliminate cloud artefacts over "
         "persistently cloudy western Kenya highlands; NDVI deviation values in these "
         "areas should be interpreted cautiously."),
        ("NDVI fallback",
         "December 2025 MODIS tiles were not yet available at pipeline execution time; "
         "December 2024 was used instead. Inter-annual NDVI variability (particularly in "
         "El Niño/La Niña transition years) could introduce systematic bias."),
        ("Static weights",
         "Indicator weights (40/30/20/10) were assigned by expert elicitation, not "
         "calibrated against historical flood-damage records. A future version should "
         "validate weights against the Kenya Red Cross disaster database or EM-DAT."),
        ("Population vintage",
         "The WorldPop 2020 grid does not capture population growth or displacement "
         "between 2020 and 2025, underestimating exposure in rapidly urbanising counties "
         "such as Kiambu, Nakuru, and Mombasa."),
        ("Slope as flood proxy",
         "County mean slope is a coarse proxy for flood susceptibility; a distributed "
         "hydrological model incorporating soil type, land cover, and drainage network "
         "topology would improve terrain-component accuracy."),
    ]
    for title, body in limitations:
        p = doc.add_paragraph(style="List Bullet")
        r_bold = p.add_run(title + ": ")
        r_bold.bold = True
        p.add_run(body)

    # ── 7. Conclusions ────────────────────────────────────────────────────────
    add_heading(doc, "7. Conclusions", 1)
    add_justified(doc,
        "This study demonstrates that a robust, reproducible county-level flood-drought "
        "risk index for Kenya can be computed entirely from freely available satellite and "
        "modelled data products within a DVC-managed pipeline. The December 2025 analysis "
        "reveals a critical compound risk zone in south-central Kenya (Makueni, Machakos, "
        "Kitui) where above-normal rainfall intersects with degraded vegetation and dense "
        "rural populations — precisely the combination associated with devastating flash "
        "flood events in Kenya's recent disaster history. The western highlands (Kisii, "
        "Vihiga) present a distinct but equally concerning profile driven by extreme "
        "rainfall anomalies and maximum population exposure."
    )
    add_justified(doc,
        "The interactive dashboard operationalises these findings for non-specialist "
        "decision-makers in the Kenya Meteorological Department, the National Drought "
        "Management Authority, and humanitarian coordination bodies. All code and pointer "
        "files are publicly available; raw rasters can be reproduced in under 30 minutes "
        "on any machine with internet access and DVC installed."
    )
    add_justified(doc,
        "Recommended next steps include: (i) extending the temporal series to produce "
        "monthly risk estimates for all of 2025 and enabling trend detection; "
        "(ii) calibrating indicator weights against the Kenya Red Cross county-level "
        "disaster database; (iii) integrating soil hydraulic conductivity data to "
        "improve the terrain-susceptibility component; and (iv) coupling the index with "
        "early warning trigger thresholds to operationalise anticipatory action protocols "
        "under the Kenya Hunger and Safety Net Programme."
    )

    # ── 8. References ─────────────────────────────────────────────────────────
    add_heading(doc, "References", 1)
    refs = [
        "Adger, W. N., Brooks, N., Bentham, G., Agnew, M., & Eriksen, S. (2004). "
        "New indicators of vulnerability and adaptive capacity. Tyndall Centre Technical Report 7.",

        "Birkmann, J. (2006). Measuring vulnerability to natural hazards: Towards disaster "
        "resilient societies. United Nations University Press.",

        "Didan, K. (2015). MOD13A1 MODIS/Terra Vegetation Indices 16-Day L3 Global 500 m SIN "
        "Grid V006. NASA EOSDIS Land Processes DAAC. https://doi.org/10.5067/MODIS/MOD13A1.006",

        "Farr, T. G., Rosen, P. A., Caro, E., Crippen, R., Duren, R., Hensley, S., … Alsdorf, D. "
        "(2007). The Shuttle Radar Topography Mission. Reviews of Geophysics, 45(2).",

        "Funk, C., Peterson, P., Landsfeld, M., Pedreros, D., Verdin, J., Shukla, S., … "
        "Michaelsen, J. (2015). The climate hazards infrared precipitation with stations — "
        "a new environmental record for monitoring extremes. Scientific Data, 2, 150066.",

        "Stevens, F. R., Gaughan, A. E., Linard, C., & Tatem, A. J. (2015). Disaggregating "
        "census data for population mapping using random forests with remotely-sensed and "
        "ancillary data. PLOS ONE, 10(2), e0107042.",

        "UNDRR (2015). Sendai Framework for Disaster Risk Reduction 2015–2030. United Nations "
        "Office for Disaster Risk Reduction.",
    ]
    for ref in refs:
        p = doc.add_paragraph(ref, style="List Paragraph")
        p.paragraph_format.left_indent = Cm(0)
        p.paragraph_format.first_line_indent = Cm(-0.5)
        p.paragraph_format.space_after = Pt(6)

    return doc


def main():
    doc = Document()

    # Set default font
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)

    # Narrow margins (2.5 cm all sides)
    for section in doc.sections:
        section.top_margin = Cm(2.5)
        section.bottom_margin = Cm(2.5)
        section.left_margin = Cm(2.5)
        section.right_margin = Cm(2.5)

    build_report(doc)

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    doc.save(OUT_PATH)
    print(f"Saved: {OUT_PATH}")
    print(f"Size:  {OUT_PATH.stat().st_size / 1024:.1f} KB")


if __name__ == "__main__":
    main()
