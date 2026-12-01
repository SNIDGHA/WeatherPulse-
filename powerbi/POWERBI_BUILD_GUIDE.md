# WeatherPulse Power BI Build Guide (Stage 7)

This folder contains the Power BI star-schema exports in `powerbi/data/` and reusable DAX definitions in `powerbi/DAX_Measures.dax`.

> **Note:** Power BI Desktop `.pbix` editing requires Windows. On macOS, run `python -m dashboard.build_dashboard` (or open `http://127.0.0.1:8501`) for the matching 3-page interactive web dashboard UI.

## 1. Star Schema Data Model

Load all six CSVs from `powerbi/data/` (or connect directly to PostgreSQL using `sql/schema.sql`):

- **Dimension Tables**
  - `dim_locations` (`location_id` PK)
  - `dim_sources` (`source_id` PK)
  - `dim_date` (`date` PK — mark as Date Table in Power BI)
- **Fact Tables**
  - `fact_weather_observations` (`location_id`, `source_id`, `observation_date`)
  - `fact_weather_reports` (`location_id`, `source_id`, `report_date`)
  - `fact_event_flags` (`observation_id`, `location_id`, `source_id`, `observation_date`)

Create single-direction many-to-one (`* : 1`) relationships from each Fact table to `dim_locations`, `dim_sources`, and `dim_date`.

## 2. Three Dashboard Pages

### Page 1: National Weather Overview
- **KPI Cards**: `[Total Observations]`, `[Locations Covered]`, `[Anomalies Flagged]`, `[Pending Reports]`
- **Visuals**:
  - Monthly Rainfall Trend (`dim_date[year]` + `dim_date[month_name]` vs `[Total Rainfall (mm)]`)
  - Monthly Temperature Trend (`[Average Temperature (°C)]` & `[Max Temperature (°C)]`)
  - Weather Events by Category (Donut / Bar on `fact_weather_reports[event_type]`)
  - Bubble Map (`dim_locations[latitude]`, `dim_locations[longitude]`, size = `[Total Rainfall (mm)]`)
  - State-wise Event & Anomaly Counts (`dim_locations[state]`)

### Page 2: Location & Event Intelligence
- **Slicers**: Date Range (`dim_date[date]`), State (`dim_locations[state]`), City (`dim_locations[city]`), Event Type (`fact_weather_reports[event_type]`), Source (`dim_sources[source_name]`)
- **Visuals**:
  - City-wise Rainfall Comparison (Clustered Bar)
  - District-wise Event Frequency (`dim_locations[district]`)
  - Anomaly Scatter / Timeline (`observation_date` vs `rainfall` colored by `is_anomaly`)
  - Temperature & Wind Speed Trends

### Page 3: Report Verification & Data Quality
- **KPI Cards**: `[Total Reports]`, `[Verified Reports]`, `[Pending Reports]`, `[Needs Review Reports]`, `[Rejected Reports]`, `[Potential Duplicate Reports]`, `[Verification Rate]`
- **Visuals**:
  - Reports by Source & Reliability Tier (`dim_sources[source_name]`, `verification_status`)
  - Duplicate Cluster Inspection Table (`report_id`, `report_date`, `city`, `event_type`, `duplicate_type`, `similarity_score`, `verification_status`, `verification_reason`)
  - Data Quality / Quarantined Flags Table (`fact_event_flags` filtered to `review_status = "Quarantined"`)
