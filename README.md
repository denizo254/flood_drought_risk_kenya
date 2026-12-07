# Flood–Drought Risk Kenya

A reproducible spatial data pipeline that scores **flood hazard and drought hazard separately** for each of Kenya's 47 counties. It compares each county's rainfall with its own 1991–2020 climatology (SPI) and its vegetation with a multi-year baseline, then ranks counties for attention by population exposure. Every input is regional, so the method transfers to other IGAD countries.

---

## Architecture

```
flood_drought_risk_kenya/
├── src/
│   ├── ingestion/          # Data download & SHA-256 checksum verification
│   │   ├── checksum.py
│   │   ├── download_rainfall.py
│   │   ├── download_rainfall_baseline.py   ← 1991–2020 CHIRPS climatology
│   │   └── download_boundaries.py
│   ├── preprocessing/      # Raster clipping & alignment
│   │   ├── clip_raster.py
│   │   └── align_layers.py
│   ├── indicators/         # Hazard & exposure computations
│   │   ├── rainfall_anomaly.py
│   │   ├── ndvi_deviation.py
│   │   ├── population_density.py
│   │   ├── slope.py
│   │   └── risk_index.py       ← Flood / drought hazard classes + priority
│   └── visualization/
│       └── risk_map.py
├── data/
│   ├── raw/                # Source data (git-ignored, populated by pipeline)
│   │   └── chirps/         # 30 years of baseline rainfall, cropped to Kenya
│   ├── processed/          # Clipped rasters (git-ignored)
│   └── checksums/          # SHA-256 manifests (versioned)
├── outputs/
│   ├── maps/               # PNG risk maps
│   └── reports/            # CSV county risk reports
├── config.yaml             # All paths, column names, weights — no hardcoding
├── pipeline.py             # Single-entry orchestrator
└── requirements.txt        # Pinned dependencies
```

---

## Quick Start

```bash
# 1. Clone and create virtual environment
git clone <repo-url>
cd flood_drought_risk_kenya
python -m venv venv
# Windows:
venv\Scripts\activate
# macOS/Linux:
source venv/bin/activate

# 2. Install pinned dependencies
pip install -r requirements.txt

# 3. Place data files in data/raw/
#    Required:
#      kenya_counties.geojson      (auto-downloaded if absent)
#      rainfall_dec_2025.tif.gz    (auto-downloaded from CHIRPS if absent)
#
#      chirps/chirps_YYYY_12_aoi.tif (1991–2020 baseline; auto-downloaded, ~5 MB)
#
#    Optional — add for full index (pipeline degrades gracefully without them):
#      ndvi_current.tif            (MODIS MOD13A1 monthly mean of 16-day composites)
#      ndvi_baseline.tif           (MODIS same-month mean, 2019–2023)
#      population_density.tif      (WorldPop 100 m)
#      srtm_dem.tif                (NASADEM 90 m elevation; auto-downloaded, no account)

# 4. Run the full pipeline
python pipeline.py

# Optional: use a custom config
python pipeline.py --config config.yaml
```

**Outputs written to:**
- `outputs/reports/county_risk_report.csv` — SPI, hazard scores, classes and priority per county
- `outputs/maps/kenya_risk_map.png` — three panels: SPI, flood class, drought class
- `outputs/maps/county_risk_ranking.png` — top-15 priority counties, coloured by dominant hazard

Interactive dashboard: `streamlit run dashboard.py`

The dashboard's County Spotlight turns each county's result into a plain-language summary, a suggested action tied to the county contingency plan, and an SMS/WhatsApp-length message in English and Kiswahili (`src/visualization/briefing.py`; the Kiswahili is a draft for review). The data table can be downloaded as CSV.

---

## Execution Order

The pipeline runs six sequential stages:

| Stage | Module | Description |
|-------|--------|-------------|
| 1 | `src/ingestion/` | Download & verify source data (with checksum guard) |
| 2 | `src/preprocessing/harmonize.py` | Crop the current CHIRPS month to the exact 1991–2020 baseline grid; NDVI deviation is computed pixel-wise on a common grid |
| 3 | *(internal)* | Load county GeoDataFrame, enforce CRS |
| 4 | `src/indicators/` | SPI, NDVI deviation, population exposure, terrain |
| 5 | `src/indicators/risk_index.py` | Flood and drought hazard scores, classes, priority |
| 6 | `src/visualization/` | Export CSV report + PNG maps |

---

## Hazard Methodology

Flood and drought are scored **separately**. An earlier version summed a rainfall z-score and an
NDVI deficit into one index, which let a wet signal cancel a dry one and hid drought in the
counties that needed it most.

### 1. Rainfall anomaly: SPI against each county's own climatology

For the analysis month, each county's mean CHIRPS rainfall is compared with **the same calendar
month in 1991–2020** (the WMO standard normal period). A gamma distribution is fitted to the 30
baseline totals and the current total is mapped to a standard normal, giving the
**Standardized Precipitation Index (SPI-1)** (McKee et al. 1993; WMO-No. 1090). Years with zero
rain are handled with the standard mixed distribution. The pipeline also reports
**% of normal**.

The earlier version z-scored counties against *each other*, which measured aridity rather than
anomaly: Mandera and Wajir read as "dry" in every month, whatever the season was doing.

### 2. Hazard scores (fixed scales, not min-max)

$$\text{Flood} = \text{clip}\left(\frac{SPI}{2},\,0,\,1\right)$$

$$\text{Drought} = 0.6 \cdot \text{clip}\left(\frac{-SPI}{2},\,0,\,1\right) + 0.4 \cdot \text{clip}\left(\frac{-\Delta NDVI}{0.10},\,0,\,1\right)$$

The flood score is set to 0 when the county's monthly mean rainfall is below **50 mm**. In a dry
month, SPI turns small totals into large anomalies: in December 2025, Turkana's 42 mm was 178% of
normal and SPI 1.2. That is unusual rain, not a flood hazard.

The saturation points (SPI 2, NDVI deficit 0.10) are fixed, so **a normal month produces no
alerts** and scores can be compared across months. Min-max scaling guaranteed that some county
was always "High".

| Class | Score | SPI equivalent (rainfall only) |
|-------|:-----:|:------------------------------:|
| Normal | < 0.25 | \|SPI\| < 0.5 |
| Watch | 0.25–0.50 | 0.5–1.0 |
| Warning | 0.50–0.75 | 1.0–1.5 (WMO "moderately" wet/dry) |
| Severe | ≥ 0.75 | ≥ 1.5 (WMO "severely" wet/dry) |

### 3. Exposure and priority

Population exposure is **log₁₀ of the county's total population** from the **2019 KNBS census**, min-max
scaled. Exposure never changes a county's hazard class. It only orders counties within a class:

$$\text{Priority} = \max(\text{Flood},\,\text{Drought}) \times (0.5 + 0.5 \cdot \text{Exposure})$$

Total headcount is used instead of density because density would push sparsely settled
pastoral counties to the bottom regardless of need.

The census is used instead of the WorldPop 2020 raster total. That raster is projected from the
2009 census and puts Mandera at about 3.1× and Wajir at about 2.2× their 2019 census counts.
WorldPop is still reported as `population_worldpop` (see `data/reference/README.md`).

### 4. Terrain: reported, not scored

The county-level DEM standard deviation is included in the report for context. It is left out
of the score because, at county scale, relief does not have a consistent sign. High relief marks
flash-flood highlands, but the counties that flood most often (Tana River, Budalangi, the Kano
plains) are flat riverine lowlands.

All saturation points, weights and class bounds are in `config.yaml` under `hazard`.

### Nodata handling

Each source uses its own nodata sentinel (WorldPop −99999, MODIS −9999, NASADEM −32768; CHIRPS declares
none but stores −9999). Zonal statistics read each raster's declared value. A single config
value of −9999 previously let WorldPop's −99999 pixels into the county means, which set Homa Bay
(Lake Victoria pixels) to 0 and compressed the other 46 counties into 0.88–1.0.

### Known limitations

- **County scale is coarse** for pastoral decisions; ward-level aggregation is the next step.
- **SPI-1 captures one month.** Seasonal (SPI-3, OND/MAM) totals matter more for drought.
- **Not yet validated against observed impacts.** The planned check is NDMA drought phases and the
  April–May 2024 flood record.
- **Riverine floods** driven by upstream rain (e.g. the Tana) are not captured by local rainfall.

---

## Data Sources

| Dataset | Resolution | Provider |
|---------|-----------|----------|
| CHIRPS v2.0 monthly rainfall, 1991–2025 | 0.05° (~5 km) | Climate Hazards Center, UCSB |
| MODIS NDVI (MOD13A1, monthly mean of 16-day composites) | 500 m | NASA LP DAAC via Microsoft Planetary Computer |
| County population (exposure) | County | KNBS 2019 Census, Vol. I |
| Population (people per pixel, 2020, comparison only) | ~100 m | WorldPop |
| NASADEM (reprocessed SRTM) | 90 m (3 arc-sec) | Microsoft Planetary Computer (OpenTopography SRTMGL3 optional) |
| County Boundaries | Vector (ADM1) | geoBoundaries |

---

## Security & Reproducibility

- **SHA-256 checksums** — every downloaded file is verified against a stored manifest in `data/checksums/`. Re-runs skip already-verified files.
- **No hardcoded paths** — all file names and column names live in `config.yaml`.
- **pathlib throughout** — all file I/O uses `pathlib.Path` for cross-OS compatibility.
- **Missing data is shown, not hidden** — if the NDVI rasters or DEM are absent, those values are left empty (NaN) with a warning, never set to zero: drought then rests on rainfall alone, and terrain is not reported. A county with no rainfall data gets the class "No data" rather than "Normal". Exposure comes from the census table in `data/reference/`, which is part of the repository.

---

## Policy Relevance

Intended to support climate risk monitoring, anticipatory action and prioritisation of counties for follow-up in Kenya and the wider IGAD region. Hazard classes follow WMO SPI categories. The tool is a research prototype, not an official forecast or warning product.

---

## Author

**Denis Lelaono** — Data Scientist  
Email: lelaonodenis@gmail.com
