"""Kenya Flood and Drought Hazard Monitor — interactive Streamlit dashboard."""
import json
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.visualization import briefing

ROOT = Path(__file__).parent

st.set_page_config(
    page_title="Kenya Flood & Drought Hazard Monitor",
    page_icon="🗺️",
    layout="wide",
    initial_sidebar_state="expanded",
)

CLASS_ORDER = briefing.CLASS_ORDER
PERIOD, PERIOD_SHORT, PERIOD_SW = "December 2025", "Dec 2025", "Des 2025"
FLOOD_COLORS = dict(zip(CLASS_ORDER, ["#E8EEF4", "#9ECAE1", "#3182BD", "#08306B"]))
DROUGHT_COLORS = dict(zip(CLASS_ORDER, ["#F4F0E8", "#FDD49E", "#FC8D59", "#B30000"]))
HAZARD_COLORS = {"Flood": "#3182BD", "Drought": "#FC8D59", "None": "#BBBBBB", "No data": "#E0E0E0"}

MAP_LAYERS = {
    "Priority score": ("priority_score", "YlOrRd", (0, 1)),
    "Drought hazard": ("drought_hazard", "OrRd", (0, 1)),
    "Flood hazard": ("flood_hazard", "Blues", (0, 1)),
    "Rainfall SPI": ("spi_1", "BrBG", (-2.5, 2.5)),
}


def _simplify(coords, p=3):
    """Recursively round coordinate precision — reduces 7.9 MB GeoJSON ~70%."""
    if coords and isinstance(coords[0], (int, float)):
        return [round(c, p) for c in coords]
    return [_simplify(c, p) for c in coords]


@st.cache_data
def load_data():
    # keep_default_na=False: the literal hazard label "None" must not be parsed as NaN,
    # which dropped every no-hazard county from the map and ranking filter.
    df = pd.read_csv(
        ROOT / "outputs" / "reports" / "county_risk_report.csv",
        keep_default_na=False, na_values=[""],
    )
    with open(ROOT / "data" / "raw" / "kenya_counties.geojson", encoding="utf-8") as f:
        geojson = json.load(f)
    for feat in geojson["features"]:
        feat["id"] = feat["properties"]["shapeName"]
        feat["geometry"]["coordinates"] = _simplify(feat["geometry"]["coordinates"])
    return df, geojson


def _spi_label(spi):
    """WMO SPI wording (WMO-No. 1090)."""
    if pd.isna(spi):
        return "No data"
    for bound, label in ((2, "Extremely wet"), (1.5, "Very wet"), (1, "Moderately wet")):
        if spi >= bound:
            return label
    for bound, label in ((-2, "Extremely dry"), (-1.5, "Severely dry"), (-1, "Moderately dry")):
        if spi <= bound:
            return label
    return "Near normal"


# ── Load ──────────────────────────────────────────────────────────────────────
df, geojson = load_data()

# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.title("Hazard Monitor")
    st.caption("Kenya county flood & drought hazard\nDecember 2025 vs 1991–2020 normal")
    st.divider()

    layer = st.radio("Map layer", list(MAP_LAYERS))
    hazards = [h for h in HAZARD_COLORS if h in set(df["dominant_hazard"])]
    selected_hazards = st.multiselect("Dominant hazard", hazards, default=hazards)
    st.divider()
    selected_county = st.selectbox("County spotlight", sorted(df["shapeName"]))

filtered = df[df["dominant_hazard"].isin(selected_hazards)]

# ── Header ────────────────────────────────────────────────────────────────────
st.title("Kenya Flood & Drought Hazard Monitor")
st.caption(
    "Sources: CHIRPS v2.0 (SPI-1 against 1991–2020) · MODIS MOD13A1 NDVI (vs 2019–2023) · "
    "KNBS 2019 Census  |  Flood and drought are scored separately on fixed thresholds; "
    "population only orders counties within a class."
)
st.caption(
    "**Hazard levels:** Normal → Watch → Warning → Severe, set on WMO rainfall-anomaly (SPI) "
    "levels. They are not NDMA drought phases (Normal, Alert, Alarm, Emergency) and do not "
    "replace NDMA or KMD bulletins."
)

# ── KPI row ───────────────────────────────────────────────────────────────────
def _at_least(col, cls):
    return int(df[col].isin(CLASS_ORDER[CLASS_ORDER.index(cls):]).sum())


k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Counties", len(df))
k2.metric("Drought Warning+", _at_least("drought_class", "Warning"))
k3.metric("Drought Watch+", _at_least("drought_class", "Watch"))
k4.metric("Flood Warning+", _at_least("flood_class", "Warning"))
k5.metric("Flood Watch+", _at_least("flood_class", "Watch"))

st.divider()

# ── Choropleth map + ranking bar ───────────────────────────────────────────────
map_col, rank_col = st.columns([3, 2])

with map_col:
    color_col, scale, rng = MAP_LAYERS[layer]
    fig_map = px.choropleth_mapbox(
        filtered,
        geojson=geojson,
        featureidkey="id",
        locations="shapeName",
        color=color_col,
        hover_name="shapeName",
        hover_data={
            "spi_1": ":.2f",
            "rainfall_pct_of_normal": ":.0f",
            "drought_class": True,
            "flood_class": True,
            "ndvi_deviation": ":.3f",
            "population_total": ":,.0f",
        },
        color_continuous_scale=scale,
        range_color=rng,
        # Carto basemap tiles now need an API key and render "API KEY REQUIRED"
        # watermarks; a plain background needs no external tile server.
        mapbox_style="white-bg",
        zoom=5,
        center={"lat": 0.4, "lon": 37.9},
        opacity=0.9,
        height=520,
        title=f"{layer} by County",
        labels={
            color_col: layer,
            "spi_1": "SPI",
            "rainfall_pct_of_normal": "% of normal rain",
            "drought_class": "Drought",
            "flood_class": "Flood",
            "ndvi_deviation": "NDVI deviation",
            "population_total": "Population",
        },
    )
    fig_map.update_layout(
        margin={"r": 0, "t": 40, "l": 0, "b": 0},
        coloraxis_colorbar=dict(title=layer, thickness=14, len=0.8),
    )
    st.plotly_chart(fig_map, use_container_width=True)

with rank_col:
    top_n = st.slider("Show top N counties", min_value=5, max_value=20, value=10)
    top = filtered.nlargest(top_n, "priority_score")

    fig_bar = go.Figure(go.Bar(
        x=top["priority_score"],
        y=top["shapeName"],
        orientation="h",
        marker_color=[HAZARD_COLORS.get(h, "#999") for h in top["dominant_hazard"]],
        text=[f"{v:.2f}" for v in top["priority_score"]],
        textposition="outside",
    ))
    fig_bar.update_layout(
        title=f"Top {top_n} Priority Counties (orange = drought, blue = flood)",
        xaxis=dict(title="Priority score", range=[0, 1.08]),
        yaxis=dict(autorange="reversed"),
        height=520,
        margin={"r": 60, "t": 40, "l": 10, "b": 40},
        showlegend=False,
    )
    st.plotly_chart(fig_bar, use_container_width=True)

# ── County spotlight ──────────────────────────────────────────────────────────
st.divider()
st.subheader(f"County Spotlight: {selected_county}")

row = df[df["shapeName"] == selected_county].iloc[0]
rank = int(df["priority_score"].rank(ascending=False, method="min")[df["shapeName"] == selected_county].iloc[0])

m1, m2, m3, m4, m5 = st.columns(5)
m1.metric("Rainfall", f"{row['avg_rainfall_mm']:.0f} mm",
          f"{row['rainfall_pct_of_normal'] - 100:+.0f}% vs normal")
m2.metric("SPI-1", f"{row['spi_1']:.2f}", _spi_label(row["spi_1"]), delta_color="off")
m3.metric("Drought class", row["drought_class"])
m4.metric("Flood class", row["flood_class"])
m5.metric("Priority", f"{row['priority_score']:.2f}", f"Rank {rank} / {len(df)}", delta_color="off")

# Plain-language briefing: what is happening, what to consider doing, a ready-to-send message
_, head_cls = briefing.headline(row)
brief_col, sms_col = st.columns([3, 2])
with brief_col:
    st.markdown("**What this means**")
    st.write(briefing.summary(row, PERIOD))
    box = {"Severe": st.error, "Warning": st.warning, "Watch": st.info, "No data": st.info}.get(head_cls, st.success)
    box(f"**Suggested action:** {briefing.action(row)}")
    st.caption("Suggested actions are prompts linked to the county contingency plan, "
               "to be agreed with the county disaster risk management office.")
with sms_col:
    st.markdown("**SMS / WhatsApp preview**")
    tab_en, tab_sw = st.tabs(["English", "Kiswahili"])
    with tab_en:
        msg = briefing.sms(row, PERIOD_SHORT)
        st.code(msg, language=None, wrap_lines=True)
        st.caption(f"{len(msg)} characters")
    with tab_sw:
        msg_sw = briefing.sms(row, PERIOD_SW, lang="sw")
        st.code(msg_sw, language=None, wrap_lines=True)
        st.caption(f"{len(msg_sw)} characters · draft translation")

bar_col, scatter_col = st.columns(2)

with bar_col:
    fig_cmp = go.Figure(go.Bar(
        x=["Normal (1991–2020)", "December 2025"],
        y=[row["clim_mean_rainfall_mm"], row["avg_rainfall_mm"]],
        marker_color=["#BBBBBB", HAZARD_COLORS.get(row["dominant_hazard"], "#999")],
        text=[f"{row['clim_mean_rainfall_mm']:.0f} mm", f"{row['avg_rainfall_mm']:.0f} mm"],
        textposition="outside",
    ))
    fig_cmp.update_layout(
        title=f"December rainfall vs normal — {selected_county}",
        yaxis_title="County mean rainfall (mm)",
        height=400,
        margin={"t": 60, "b": 20},
    )
    st.plotly_chart(fig_cmp, use_container_width=True)

with scatter_col:
    fig_scatter = px.scatter(
        df,
        x="spi_1",
        y="ndvi_deviation",
        color="dominant_hazard",
        size="population_total",
        size_max=24,
        hover_name="shapeName",
        color_discrete_map=HAZARD_COLORS,
        title="Rainfall anomaly vs vegetation anomaly",
        labels={"spi_1": "SPI-1 (left = drier than normal)",
                "ndvi_deviation": "NDVI deviation (lower = vegetation stress)",
                "dominant_hazard": "Dominant hazard"},
        height=400,
    )
    fig_scatter.add_vline(x=0, line_dash="dot", line_color="grey")
    fig_scatter.add_hline(y=0, line_dash="dot", line_color="grey")
    sel = df[df["shapeName"] == selected_county]
    fig_scatter.add_trace(go.Scatter(
        x=sel["spi_1"],
        y=sel["ndvi_deviation"],
        mode="markers+text",
        marker=dict(size=16, color="black", symbol="star"),
        text=[selected_county],
        textposition="top center",
        showlegend=False,
    ))
    st.plotly_chart(fig_scatter, use_container_width=True)

# ── Hazard heatmap ─────────────────────────────────────────────────────────────
st.divider()
st.subheader("All-County Hazard Heatmap")
st.caption("Scores are on fixed 0–1 scales (not rescaled to this month), "
           "so a pale row means genuinely near-normal conditions.")

heat_base = df.set_index("shapeName").sort_values("priority_score", ascending=False)
heat = pd.DataFrame({
    "Drought hazard":      heat_base["drought_hazard"],
    "Flood hazard":        heat_base["flood_hazard"],
    "Population exposure": heat_base["exposure_norm"],
    "Priority":            heat_base["priority_score"],
})

fig_heat = px.imshow(
    heat.T,
    color_continuous_scale="YlOrRd",
    zmin=0, zmax=1,
    aspect="auto",
    height=320,
    labels=dict(x="County (sorted by priority)", y="Indicator", color="Score"),
)
fig_heat.update_xaxes(tickfont_size=8, tickangle=45)
fig_heat.update_layout(margin={"t": 20, "b": 80})
st.plotly_chart(fig_heat, use_container_width=True)

# ── Full data table ────────────────────────────────────────────────────────────
st.divider()
with st.expander("Full county data table", expanded=False):
    display = (
        df[["shapeName", "priority_score", "dominant_hazard", "drought_class",
            "flood_class", "avg_rainfall_mm", "clim_mean_rainfall_mm",
            "rainfall_pct_of_normal", "spi_1", "ndvi_deviation",
            "population_total", "pop_density_per_km2"]]
        .sort_values("priority_score", ascending=False)
        .rename(columns={
            "shapeName":              "County",
            "priority_score":         "Priority",
            "dominant_hazard":        "Hazard",
            "drought_class":          "Drought",
            "flood_class":            "Flood",
            "avg_rainfall_mm":        "Rainfall (mm)",
            "clim_mean_rainfall_mm":  "Normal (mm)",
            "rainfall_pct_of_normal": "% of normal",
            "spi_1":                  "SPI-1",
            "ndvi_deviation":         "NDVI deviation",
            "population_total":       "Population",
            "pop_density_per_km2":    "People / km²",
        })
        .reset_index(drop=True)
    )
    st.dataframe(
        display,
        use_container_width=True,
        hide_index=True,
        column_config={
            "Priority": st.column_config.ProgressColumn(
                "Priority", min_value=0, max_value=1, format="%.2f"
            ),
            "Rainfall (mm)": st.column_config.NumberColumn(format="%.0f"),
            "Normal (mm)": st.column_config.NumberColumn(format="%.0f"),
            "% of normal": st.column_config.NumberColumn(format="%.0f%%"),
            "SPI-1": st.column_config.NumberColumn(format="%.2f"),
            "NDVI deviation": st.column_config.NumberColumn(format="%.3f"),
            # "%,d" is not a valid Streamlit format and showed an error marker per cell
            "Population": st.column_config.NumberColumn(format="localized"),
            "People / km²": st.column_config.NumberColumn(format="%.0f"),
        },
    )
    st.download_button(
        "Download table (CSV)",
        display.to_csv(index=False).encode("utf-8"),
        file_name=f"kenya_county_hazard_{PERIOD.lower().replace(' ', '_')}.csv",
        mime="text/csv",
    )
