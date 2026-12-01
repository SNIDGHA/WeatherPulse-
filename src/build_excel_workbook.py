"""Stage 2: Build Excel validation & preliminary analysis workbook (WeatherPulse_Validation.xlsx)."""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from src.config import CITIES, EXCEL_DIR, PROCESSED_DIR, RAW_DIR

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)
logger = logging.getLogger("weatherpulse.excel")

HEADER_FILL = PatternFill("solid", fgColor="102A43")
HEADER_FONT = Font(color="FFFFFF", bold=True, size=11)
SUBHEADER_FILL = PatternFill("solid", fgColor="D9E2EC")
ALERT_RED = PatternFill("solid", fgColor="FDE8E8")
ALERT_AMBER = PatternFill("solid", fgColor="FEF3C7")
ALERT_GREEN = PatternFill("solid", fgColor="DEF7EC")


def _style_header(ws, row_idx: int = 1) -> None:
    for cell in ws[row_idx]:
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


def _auto_fit_columns(ws, max_width: int = 42) -> None:
    for col in ws.columns:
        col_letter = get_column_letter(col[0].column)
        lengths = [len(str(cell.value or "")) for cell in col]
        ws.column_dimensions[col_letter].width = min(max(lengths, default=10) + 3, max_width)


def build_excel_workbook(output_path: Path | None = None) -> Path:
    """Create a multi-sheet Excel validation workbook with live formulas, formatting, and charts."""
    EXCEL_DIR.mkdir(parents=True, exist_ok=True)
    output_path = output_path or (EXCEL_DIR / "WeatherPulse_Validation.xlsx")

    obs_clean = pd.read_csv(PROCESSED_DIR / "observations_clean.csv")
    legacy_raw = pd.read_csv(RAW_DIR / "legacy_station_sample.csv")
    reports_df = pd.read_csv(PROCESSED_DIR / "reports_processed.csv")

    wb = Workbook()

    # 1. Overview_KPIs
    ws_kpi = wb.active
    ws_kpi.title = "Overview_KPIs"
    ws_kpi["A1"] = "WeatherPulse – Stage 2 Excel Validation & Preliminary Summary"
    ws_kpi["A1"].font = Font(bold=True, size=14, color="102A43")
    ws_kpi["A2"] = "Note: Illustrative thresholds (e.g., >100 mm) are analytical helpers, not official IMD warnings."
    ws_kpi["A2"].font = Font(italic=True, size=10, color="486581")

    kpi_headers = ["Metric", "Excel Formula Value", "Validation Notes"]
    ws_kpi.append([])
    ws_kpi.append(kpi_headers)
    _style_header(ws_kpi, 4)

    obs_sample_end = 257  # Header row 1 + 250 primary + 7 legacy rows
    rep_end = min(len(reports_df) + 1, 301)

    kpi_rows = [
        ["Sample Observations Inspected", f"=COUNTA(Observations_Validation!A2:A{obs_sample_end})", "250 recent Open-Meteo rows + 7 legacy dirty sample rows"],
        ["Heavy Rainfall Observations (>100 mm)", f'=COUNTIF(Observations_Validation!J2:J{obs_sample_end},"Heavy Rainfall")', "Formula-driven =IF(rainfall>100, ...) check"],
        ["Invalid / Negative Rainfall Flags", f'=COUNTIF(Observations_Validation!F2:F{obs_sample_end},"<0")', "Flags sensor errors rather than silently zeroing"],
        ["Sample Total Rainfall (mm)", f'=SUMIFS(Observations_Validation!F2:F{obs_sample_end},Observations_Validation!F2:F{obs_sample_end},">=0")', "Excludes negative sensor-error readings"],
        ["Reports Reviewed in Sample", f"=COUNTA(Reports_Validation!A2:A{rep_end})", "Synthetic demonstration reports"],
        ["Flood Reports (COUNTIFS)", f'=COUNTIFS(Reports_Validation!D2:D{rep_end},"Flood")', "Count of categorized Flood events"],
        ["Verified Reports", f'=COUNTIFS(Reports_Validation!G2:G{rep_end},"Verified")', "Authoritative corroborated reports"],
        ["Needs Review / Pending Reports", f'=COUNTIFS(Reports_Validation!G2:G{rep_end},"Needs Review")+COUNTIFS(Reports_Validation!G2:G{rep_end},"Pending")', "Queue requiring analyst triage"],
    ]
    for r in kpi_rows:
        ws_kpi.append(r)

    # 2. Locations_Lookup
    ws_loc = wb.create_sheet("Locations_Lookup")
    loc_headers = ["location_id", "city", "district", "state", "latitude", "longitude"]
    ws_loc.append(loc_headers)
    _style_header(ws_loc, 1)
    for c in CITIES:
        ws_loc.append([c["location_id"], c["city"], c["district"], c["state"], c["latitude"], c["longitude"]])

    # 3. Observations_Validation
    ws_obs = wb.create_sheet("Observations_Validation")
    obs_headers = [
        "raw_obs_id",
        "observation_date",
        "city_raw",
        "state_lookup (XLOOKUP)",
        "temperature_c",
        "rainfall_mm",
        "humidity_pct",
        "wind_speed_kmh",
        "source_name",
        "heavy_rain_flag (IF)",
        "data_quality_check (IF)",
    ]
    ws_obs.append(obs_headers)
    _style_header(ws_obs, 1)

    # Combine 7 legacy dirty rows + 250 wet/recent Open-Meteo rows for compact inspection
    om_sample = (
        obs_clean[obs_clean["source_id"] == 1]
        .sort_values(["rainfall", "observation_date"], ascending=[False, False])
        .head(250)
    )
    sample_records: list[dict] = []
    for _, r in legacy_raw.iterrows():
        sample_records.append(
            {
                "raw_obs_id": r["raw_obs_id"],
                "observation_date": r["observation_time"],
                "city_raw": r["city"],
                "temperature_c": r["temperature"],
                "rainfall_mm": r["rainfall"],
                "humidity_pct": r["humidity"],
                "wind_speed_kmh": r["wind_speed"],
                "source_name": r["source_name"],
            }
        )
    for _, r in om_sample.iterrows():
        sample_records.append(
            {
                "raw_obs_id": r["raw_obs_id"],
                "observation_date": r["observation_date"],
                "city_raw": r["city_canonical"],
                "temperature_c": r["temperature"],
                "rainfall_mm": r["rainfall"],
                "humidity_pct": r["humidity"],
                "wind_speed_kmh": r["wind_speed"],
                "source_name": r["source_name"],
            }
        )

    for idx, rec in enumerate(sample_records, start=2):
        rain_val = None if pd.isna(rec["rainfall_mm"]) else float(rec["rainfall_mm"])
        ws_obs.append(
            [
                rec["raw_obs_id"],
                rec["observation_date"],
                rec["city_raw"],
                f'=_xlfn.XLOOKUP(C{idx},Locations_Lookup!$B$2:$B$13,Locations_Lookup!$D$2:$D$13,"Alias / Unmapped")',
                None if pd.isna(rec["temperature_c"]) else float(rec["temperature_c"]),
                rain_val,
                None if pd.isna(rec["humidity_pct"]) else float(rec["humidity_pct"]),
                None if pd.isna(rec["wind_speed_kmh"]) else float(rec["wind_speed_kmh"]),
                rec["source_name"],
                f'=IF(ISBLANK(F{idx}),"Missing",IF(F{idx}>100,"Heavy Rainfall","Normal"))',
                f'=IF(OR(ISBLANK(F{idx}),F{idx}<0,G{idx}<0,G{idx}>100),"Review Required","OK")',
            ]
        )

    ws_obs.conditional_formatting.add(
        f"F2:F{len(sample_records)+1}",
        CellIsRule(operator="greaterThan", formula=["100"], fill=ALERT_AMBER),
    )
    ws_obs.conditional_formatting.add(
        f"F2:F{len(sample_records)+1}",
        CellIsRule(operator="lessThan", formula=["0"], fill=ALERT_RED),
    )
    ws_obs.conditional_formatting.add(
        f"K2:K{len(sample_records)+1}",
        CellIsRule(operator="equal", formula=['"Review Required"'], fill=ALERT_RED),
    )

    # 4. Reports_Validation
    ws_rep = wb.create_sheet("Reports_Validation")
    rep_headers = [
        "report_id",
        "report_date",
        "city_canonical",
        "event_type",
        "source_name",
        "is_potential_duplicate",
        "verification_status",
        "description",
    ]
    ws_rep.append(rep_headers)
    _style_header(ws_rep, 1)

    rep_sample = reports_df.head(300)
    for _, r in rep_sample.iterrows():
        ws_rep.append(
            [
                r["report_id"],
                "" if pd.isna(r["report_date"]) else r["report_date"],
                "" if pd.isna(r["city_canonical"]) else r["city_canonical"],
                r["event_type"],
                r["source_name"],
                bool(r["is_potential_duplicate"]),
                r["verification_status"],
                r["description_clean"],
            ]
        )

    dv_status = DataValidation(
        type="list",
        formula1='"Pending,Verified,Rejected,Needs Review"',
        allow_blank=False,
    )
    ws_rep.add_data_validation(dv_status)
    dv_status.add(f"G2:G{len(rep_sample)+1}")

    ws_rep.conditional_formatting.add(
        f"G2:G{len(rep_sample)+1}",
        CellIsRule(operator="equal", formula=['"Verified"'], fill=ALERT_GREEN),
    )
    ws_rep.conditional_formatting.add(
        f"G2:G{len(rep_sample)+1}",
        CellIsRule(operator="equal", formula=['"Needs Review"'], fill=ALERT_AMBER),
    )
    ws_rep.conditional_formatting.add(
        f"G2:G{len(rep_sample)+1}",
        CellIsRule(operator="equal", formula=['"Rejected"'], fill=ALERT_RED),
    )

    # 5. City_Event_Reconciliation (SUMIFS / COUNTIFS pivot-style sheet + BarChart)
    ws_sum = wb.create_sheet("City_Event_Reconciliation")
    sum_headers = [
        "City",
        "State",
        "Total Rainfall (2024-25 mm)",
        "Avg Temp (°C)",
        "Max Rainfall Day (mm)",
        "Total Reports (COUNTIFS)",
        "Flood Reports (COUNTIFS)",
        "Verified Reports (COUNTIFS)",
    ]
    ws_sum.append(sum_headers)
    _style_header(ws_sum, 1)

    om_all = obs_clean[obs_clean["source_id"] == 1]
    city_stats = (
        om_all.groupby(["city_canonical", "state"], as_index=False)
        .agg(
            total_rain=("rainfall", "sum"),
            avg_temp=("temperature", "mean"),
            max_rain=("rainfall", "max"),
        )
        .sort_values("total_rain", ascending=False)
    )

    for idx, (_, row) in enumerate(city_stats.iterrows(), start=2):
        ws_sum.append(
            [
                row["city_canonical"],
                row["state"],
                round(float(row["total_rain"]), 1),
                round(float(row["avg_temp"]), 2),
                round(float(row["max_rain"]), 1),
                f'=COUNTIFS(Reports_Validation!$C$2:$C${len(rep_sample)+1},A{idx})',
                f'=COUNTIFS(Reports_Validation!$C$2:$C${len(rep_sample)+1},A{idx},Reports_Validation!$D$2:$D${len(rep_sample)+1},"Flood")',
                f'=COUNTIFS(Reports_Validation!$C$2:$C${len(rep_sample)+1},A{idx},Reports_Validation!$G$2:$G${len(rep_sample)+1},"Verified")',
            ]
        )

    chart = BarChart()
    chart.type = "col"
    chart.title = "Total Observed Rainfall by City (2024-2025, Open-Meteo)"
    chart.y_axis.title = "Rainfall (mm)"
    chart.x_axis.title = "City"
    data_ref = Reference(ws_sum, min_col=3, min_row=1, max_row=len(city_stats) + 1)
    cats_ref = Reference(ws_sum, min_col=1, min_row=2, max_row=len(city_stats) + 1)
    chart.add_data(data_ref, titles_from_data=True)
    chart.set_categories(cats_ref)
    chart.width = 20
    chart.height = 11
    ws_sum.add_chart(chart, "A16")

    for ws in wb.worksheets:
        ws.views.sheetView[0].showGridLines = True
        _auto_fit_columns(ws)

    wb.save(output_path)
    logger.info("Excel workbook saved -> %s", output_path)
    return output_path


if __name__ == "__main__":
    build_excel_workbook()
