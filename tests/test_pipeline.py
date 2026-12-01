"""Automated tests for WeatherPulse data cleaning, anomaly detection, reports, and SQLite layer."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import openpyxl
import pandas as pd

from src.clean_and_detect import (
    categorize_event,
    clean_observations,
    detect_anomalies,
    process_and_verify_reports,
    standardize_city,
)
from src.config import DB_PATH, EXCEL_DIR, POWERBI_DATA_DIR, PROCESSED_DIR


def test_city_standardization_aliases() -> None:
    assert standardize_city("Bangalore") == "Bengaluru"
    assert standardize_city("  BENGALURU ") == "Bengaluru"
    assert standardize_city("Bombay") == "Mumbai"
    assert standardize_city("Madras") == "Chennai"
    assert standardize_city("Calcutta") == "Kolkata"
    assert standardize_city("Mysore") == "Mysuru"
    assert standardize_city("") is None


def test_cleaning_preserves_missing_rainfall_and_flags_invalid() -> None:
    raw = pd.DataFrame(
        [
            {"observation_time": "2025-06-01", "city": "Bangalore", "state": "Karnataka", "temp_max": 30, "temp_min": 20, "temperature": 25, "rainfall": 12.0, "humidity": 80, "wind_speed": 10, "source_id": 1},
            {"observation_time": "2025-06-01", "city": "BENGALURU", "state": "Karnataka", "temp_max": 30, "temp_min": 20, "temperature": 25, "rainfall": 12.0, "humidity": 80, "wind_speed": 10, "source_id": 1},
            {"observation_time": "2025-06-02", "city": "Mysore", "state": "Karnataka", "temp_max": 29, "temp_min": 19, "temperature": 24, "rainfall": None, "humidity": 75, "wind_speed": 11, "source_id": 1},
            {"observation_time": "2025-06-03", "city": "Mysuru", "state": "Karnataka", "temp_max": 29, "temp_min": 19, "temperature": 24, "rainfall": -5.0, "humidity": 75, "wind_speed": 11, "source_id": 1},
            {"observation_time": "bad-date", "city": "Chennai", "state": "Tamil Nadu", "temp_max": 33, "temp_min": 25, "temperature": 29, "rainfall": 2.0, "humidity": 70, "wind_speed": 12, "source_id": 1},
        ]
    )
    clean_df, invalid_df, stats = clean_observations([raw])
    assert stats["duplicate_observations_removed"] == 1
    assert len(invalid_df) == 2
    assert len(clean_df) == 2
    # Missing rainfall must stay NaN (not replaced with 0)
    assert pd.isna(clean_df.loc[clean_df["city_canonical"] == "Mysuru", "rainfall"].iloc[0])


def test_z_score_shift_prevents_leakage_and_handles_zero_std() -> None:
    # 15 constant days (std = 0) followed by a huge spike on day 16
    rows = [
        {"observation_time": f"2025-07-{d:02d}", "city": "Bengaluru", "state": "Karnataka", "temp_max": 28, "temp_min": 20, "temperature": 24, "rainfall": 5.0 if d < 15 else (5.0 if d == 15 else 80.0), "humidity": 80, "wind_speed": 12, "source_id": 1}
        for d in range(1, 17)
    ]
    # Add slight variation on earlier days except first 11 days so we test both std==0 and std>0
    rows[12]["rainfall"] = 6.0
    clean_df, invalid_df, _ = clean_observations([pd.DataFrame(rows)])
    enriched, flags = detect_anomalies(clean_df, invalid_df)
    # Day 11 has only 10 constant prior rows -> std == 0 -> z_score must be NaN, not inf
    day11 = enriched[enriched["observation_date"] == "2025-07-11"].iloc[0]
    assert pd.isna(day11["rainfall_z_score"])
    # Day 16 has spike 80.0 mm -> flagged as statistical_rainfall_spike
    day16 = enriched[enriched["observation_date"] == "2025-07-16"].iloc[0]
    assert bool(day16["is_z_anomaly"]) is True
    assert "statistical_rainfall_spike" in flags["anomaly_type"].values


def test_duplicate_report_detection_and_verification_rules() -> None:
    obs = pd.DataFrame(
        [
            {"location_id": 1, "observation_date": "2025-08-10", "rainfall": 55.0, "wind_speed": 20.0, "temp_max": 27.0},
            {"location_id": 1, "observation_date": "2025-08-11", "rainfall": 0.0, "wind_speed": 10.0, "temp_max": 28.0},
        ]
    )
    reports = pd.DataFrame(
        [
            {"report_id": "R1", "report_time": "2025-08-10 10:00:00", "reported_location": "Indiranagar, Bengaluru", "city_raw": "Bangalore", "state": "Karnataka", "event_type_raw": "Flood", "description": "Severe waterlogging near Indiranagar main road after heavy rain.", "source_id": 4, "source_name": "Citizen Mobile App (Demo)", "is_synthetic": True},
            {"report_id": "R2", "report_time": "2025-08-10 10:45:00", "reported_location": "Indiranagar, Bengaluru", "city_raw": "Bengaluru", "state": "Karnataka", "event_type_raw": "Flood", "description": "Severe waterlogging near Indiranagar main road after heavy rain", "source_id": 4, "source_name": "Citizen Mobile App (Demo)", "is_synthetic": True},
            {"report_id": "R3", "report_time": "2025-08-11 11:00:00", "reported_location": "Hebbal, Bengaluru", "city_raw": "Bengaluru", "state": "Karnataka", "event_type_raw": "Flood", "description": "Flash flood claim in dry weather.", "source_id": 4, "source_name": "Citizen Mobile App (Demo)", "is_synthetic": True},
            {"report_id": "R4", "report_time": "2025-08-11 12:00:00", "reported_location": "", "city_raw": "", "state": "Karnataka", "event_type_raw": "Other", "description": "", "source_id": 4, "source_name": "Citizen Mobile App (Demo)", "is_synthetic": True},
        ]
    )
    out = process_and_verify_reports(reports, obs)
    by_id = out.set_index("report_id")
    # Citizen report on wet day stays Pending (never auto-verified solely by API match)
    assert by_id.loc["R1", "verification_status"] == "Pending"
    assert bool(by_id.loc["R2", "is_potential_duplicate"]) is True
    assert by_id.loc["R2", "verification_status"] == "Needs Review"
    assert by_id.loc["R3", "verification_status"] == "Needs Review"
    assert by_id.loc["R4", "verification_status"] == "Rejected"
    assert categorize_event("Storm", "Strong gusty winds") == "Storm"


def test_generated_deliverables_exist_and_db_integrity() -> None:
    assert (PROCESSED_DIR / "observations_clean.csv").exists()
    assert (PROCESSED_DIR / "reports_processed.csv").exists()
    assert (PROCESSED_DIR / "event_flags.csv").exists()
    assert (POWERBI_DATA_DIR / "fact_weather_observations.csv").exists()
    assert (EXCEL_DIR / "WeatherPulse_Validation.xlsx").exists()

    wb = openpyxl.load_workbook(EXCEL_DIR / "WeatherPulse_Validation.xlsx", read_only=True)
    assert "Overview_KPIs" in wb.sheetnames
    assert "Observations_Validation" in wb.sheetnames
    assert "Reports_Validation" in wb.sheetnames
    wb.close()

    with sqlite3.connect(DB_PATH) as conn:
        obs_cnt = conn.execute("SELECT COUNT(*) FROM weather_observations").fetchone()[0]
        rep_cnt = conn.execute("SELECT COUNT(*) FROM weather_reports").fetchone()[0]
        loc_cnt = conn.execute("SELECT COUNT(*) FROM locations").fetchone()[0]
        assert loc_cnt == 12
        assert obs_cnt > 15000
        assert rep_cnt >= 300
