"""Stages 3 & 6: Data cleaning, preprocessing, anomaly detection, and report verification."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from rapidfuzz import fuzz

from src.config import (
    CITIES,
    CITY_ALIASES,
    DATA_DIR,
    DUPLICATE_SIMILARITY_THRESHOLD,
    ILLUSTRATIVE_HEAVY_RAIN_MM,
    POWERBI_DATA_DIR,
    PROCESSED_DIR,
    RAINFALL_BINS,
    RAINFALL_LABELS,
    RAW_DIR,
    ROLLING_MIN_PERIODS,
    ROLLING_WINDOW_DAYS,
    SOURCES,
    Z_SCORE_THRESHOLD,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)
logger = logging.getLogger("weatherpulse.pipeline")

CITY_META_MAP = {c["city"]: c for c in CITIES}


def standardize_city(value: Any) -> str | None:
    """Map raw city strings and historical aliases to canonical city names."""
    if pd.isna(value):
        return None
    cleaned = str(value).strip().lower()
    if not cleaned:
        return None
    return CITY_ALIASES.get(cleaned, str(value).strip().title())


def assign_season(month: int) -> str:
    """Assign Indian meteorological season for a calendar month."""
    if month in (12, 1, 2):
        return "Winter"
    if month in (3, 4, 5):
        return "Summer"
    if month in (6, 7, 8, 9):
        return "Monsoon"
    return "Post-Monsoon"


def categorize_event(event_raw: Any, description: Any) -> str:
    """Rule-based event categorization combining declared category and text keywords."""
    text = f"{'' if pd.isna(event_raw) else event_raw} {'' if pd.isna(description) else description}".lower()
    if any(k in text for k in ("flood", "waterlog", "submerged", "inundat")):
        return "Flood"
    if any(k in text for k in ("heavy rain", "downpour", "rain", "drain overflow")):
        return "Heavy Rainfall"
    if any(k in text for k in ("storm", "wind", "gust", "tree", "thunder", "cyclone")):
        return "Storm"
    if any(k in text for k in ("heat", "hot", "heatwave", "sunstroke")):
        return "Heatwave"
    return "Other"


def clean_observations(raw_dfs: list[pd.DataFrame]) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Clean, validate, deduplicate, and enrich combined observation sources."""
    raw = pd.concat(raw_dfs, ignore_index=True)
    raw_count = len(raw)

    raw["city_canonical"] = raw["city"].map(standardize_city)
    raw["location_id"] = raw["city_canonical"].map(
        lambda c: CITY_META_MAP[c]["location_id"] if c in CITY_META_MAP else None
    )
    raw["district"] = raw["city_canonical"].map(
        lambda c: CITY_META_MAP[c]["district"] if c in CITY_META_MAP else None
    )
    raw["state"] = raw["city_canonical"].map(
        lambda c: CITY_META_MAP[c]["state"] if c in CITY_META_MAP else raw.get("state")
    )
    raw["latitude"] = raw["city_canonical"].map(
        lambda c: CITY_META_MAP[c]["latitude"] if c in CITY_META_MAP else None
    )
    raw["longitude"] = raw["city_canonical"].map(
        lambda c: CITY_META_MAP[c]["longitude"] if c in CITY_META_MAP else None
    )

    raw["parsed_time"] = pd.to_datetime(raw["observation_time"], errors="coerce")

    for col in ("temp_max", "temp_min", "temperature", "rainfall", "humidity", "wind_speed"):
        raw[col] = pd.to_numeric(raw[col], errors="coerce")

    missing_before_dedup = raw[["parsed_time", "city_canonical", "rainfall", "temperature", "humidity", "wind_speed"]].isnull().sum().to_dict()

    # Flag invalid rows rather than silently fixing or deleting extreme events
    issues: list[str] = []
    for _, row in raw.iterrows():
        row_issues: list[str] = []
        if pd.isna(row["parsed_time"]):
            row_issues.append("invalid_timestamp")
        if pd.isna(row["location_id"]):
            row_issues.append("unknown_location")
        if pd.notna(row["rainfall"]) and row["rainfall"] < 0:
            row_issues.append("negative_rainfall")
        if pd.notna(row["humidity"]) and (row["humidity"] < 0 or row["humidity"] > 100):
            row_issues.append("humidity_out_of_range")
        if pd.notna(row["temp_max"]) and pd.notna(row["temp_min"]) and row["temp_max"] < row["temp_min"]:
            row_issues.append("temp_max_below_temp_min")
        issues.append(";".join(row_issues))

    raw["validation_issue"] = issues
    invalid_df = raw[raw["validation_issue"] != ""].copy()
    valid_df = raw[raw["validation_issue"] == ""].copy()

    valid_df["observation_date"] = valid_df["parsed_time"].dt.strftime("%Y-%m-%d")
    before_dedup = len(valid_df)
    valid_df = valid_df.drop_duplicates(
        subset=["location_id", "observation_date", "source_id"], keep="last"
    ).copy()
    duplicates_removed = before_dedup - len(valid_df)

    valid_df = valid_df.sort_values(["location_id", "parsed_time", "source_id"]).reset_index(drop=True)
    valid_df["observation_id"] = np.arange(1, len(valid_df) + 1)
    valid_df["location_id"] = valid_df["location_id"].astype(int)

    # Derived columns
    valid_df["rainfall_category"] = pd.cut(
        valid_df["rainfall"],
        bins=RAINFALL_BINS,
        labels=RAINFALL_LABELS,
    ).astype("object")
    valid_df["temp_range"] = (valid_df["temp_max"] - valid_df["temp_min"]).round(2)
    valid_df["year"] = valid_df["parsed_time"].dt.year
    valid_df["month"] = valid_df["parsed_time"].dt.month
    valid_df["month_name"] = valid_df["parsed_time"].dt.month_name()
    valid_df["day"] = valid_df["parsed_time"].dt.day
    valid_df["season"] = valid_df["month"].map(assign_season)

    quality_stats = {
        "raw_observations_total": int(raw_count),
        "valid_observations_clean": int(len(valid_df)),
        "invalid_observations_flagged": int(len(invalid_df)),
        "duplicate_observations_removed": int(duplicates_removed),
        "missing_values_in_raw": {k: int(v) for k, v in missing_before_dedup.items()},
        "missing_rainfall_retained_as_null": int(valid_df["rainfall"].isna().sum()),
    }
    return valid_df, invalid_df, quality_stats


def detect_anomalies(obs_df: pd.DataFrame, invalid_df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compute shift(1) rolling baselines, Z-scores, IQR bounds, and generate event flags."""
    df = obs_df.copy()
    df = df.sort_values(["location_id", "source_id", "parsed_time"]).reset_index(drop=True)

    # Compute rolling baseline per (location_id, source_id) with shift(1) to prevent leakage
    grouped = df.groupby(["location_id", "source_id"])["rainfall"]
    df["rolling_30d_mean"] = grouped.transform(
        lambda s: s.shift(1).rolling(ROLLING_WINDOW_DAYS, min_periods=ROLLING_MIN_PERIODS).mean()
    )
    df["rolling_30d_std"] = grouped.transform(
        lambda s: s.shift(1).rolling(ROLLING_WINDOW_DAYS, min_periods=ROLLING_MIN_PERIODS).std()
    )

    valid_std = df["rolling_30d_std"].notna() & (df["rolling_30d_std"] > 0)
    df["rainfall_z_score"] = np.where(
        valid_std & df["rainfall"].notna(),
        (df["rainfall"] - df["rolling_30d_mean"]) / df["rolling_30d_std"],
        np.nan,
    )
    df["rainfall_z_score"] = df["rainfall_z_score"].round(3)

    # City-level IQR bounds for non-zero / overall rainfall context
    q1 = df.groupby("location_id")["rainfall"].transform(lambda s: s.quantile(0.25))
    q3 = df.groupby("location_id")["rainfall"].transform(lambda s: s.quantile(0.75))
    iqr = q3 - q1
    df["iqr_upper_bound"] = (q3 + 1.5 * iqr).round(2)

    df["is_z_anomaly"] = (df["rainfall_z_score"].abs() > Z_SCORE_THRESHOLD) & (df["rainfall"] >= 15.0)
    df["is_heavy_rain_threshold"] = df["rainfall"] >= ILLUSTRATIVE_HEAVY_RAIN_MM
    df["is_anomaly"] = df["is_z_anomaly"] | df["is_heavy_rain_threshold"]

    flags: list[dict[str, Any]] = []
    flag_id = 1
    for _, row in df.iterrows():
        if row["is_z_anomaly"]:
            severity = "high" if row["rainfall_z_score"] >= 4.5 or row["rainfall"] >= 80 else "medium"
            flags.append(
                {
                    "flag_id": flag_id,
                    "observation_id": int(row["observation_id"]),
                    "location_id": int(row["location_id"]),
                    "city": row["city_canonical"],
                    "observation_date": row["observation_date"],
                    "source_id": int(row["source_id"]),
                    "anomaly_type": "statistical_rainfall_spike",
                    "severity": severity,
                    "metric_value": round(float(row["rainfall"]), 2),
                    "z_score": float(row["rainfall_z_score"]),
                    "review_status": "Pending Review",
                }
            )
            flag_id += 1
        elif row["is_heavy_rain_threshold"]:
            flags.append(
                {
                    "flag_id": flag_id,
                    "observation_id": int(row["observation_id"]),
                    "location_id": int(row["location_id"]),
                    "city": row["city_canonical"],
                    "observation_date": row["observation_date"],
                    "source_id": int(row["source_id"]),
                    "anomaly_type": "heavy_rainfall_threshold",
                    "severity": "high",
                    "metric_value": round(float(row["rainfall"]), 2),
                    "z_score": None if pd.isna(row["rainfall_z_score"]) else float(row["rainfall_z_score"]),
                    "review_status": "Pending Review",
                }
            )
            flag_id += 1

        if pd.notna(row["temp_max"]) and row["temp_max"] >= 42.0:
            flags.append(
                {
                    "flag_id": flag_id,
                    "observation_id": int(row["observation_id"]),
                    "location_id": int(row["location_id"]),
                    "city": row["city_canonical"],
                    "observation_date": row["observation_date"],
                    "source_id": int(row["source_id"]),
                    "anomaly_type": "extreme_heat_spike",
                    "severity": "high" if row["temp_max"] >= 44.0 else "medium",
                    "metric_value": round(float(row["temp_max"]), 2),
                    "z_score": None,
                    "review_status": "Pending Review",
                }
            )
            flag_id += 1

        if pd.notna(row["wind_speed"]) and row["wind_speed"] >= 45.0:
            flags.append(
                {
                    "flag_id": flag_id,
                    "observation_id": int(row["observation_id"]),
                    "location_id": int(row["location_id"]),
                    "city": row["city_canonical"],
                    "observation_date": row["observation_date"],
                    "source_id": int(row["source_id"]),
                    "anomaly_type": "high_wind_gust",
                    "severity": "medium",
                    "metric_value": round(float(row["wind_speed"]), 2),
                    "z_score": None,
                    "review_status": "Pending Review",
                }
            )
            flag_id += 1

    # Also log sensor range errors into event_flags (with observation_id = None)
    for _, inv in invalid_df.iterrows():
        flags.append(
            {
                "flag_id": flag_id,
                "observation_id": None,
                "location_id": None if pd.isna(inv["location_id"]) else int(inv["location_id"]),
                "city": inv["city_canonical"],
                "observation_date": str(inv["observation_time"]),
                "source_id": int(inv["source_id"]),
                "anomaly_type": f"data_quality:{inv['validation_issue']}",
                "severity": "high",
                "metric_value": None,
                "z_score": None,
                "review_status": "Quarantined",
            }
        )
        flag_id += 1

    flags_df = pd.DataFrame(flags)
    return df, flags_df


def process_and_verify_reports(reports_df: pd.DataFrame, clean_obs_df: pd.DataFrame) -> pd.DataFrame:
    """Standardize, categorize, detect exact/near-duplicate reports, and assign verification statuses."""
    df = reports_df.copy()
    df["city_canonical"] = df["city_raw"].map(standardize_city)
    df["location_id"] = df["city_canonical"].map(
        lambda c: CITY_META_MAP[c]["location_id"] if c in CITY_META_MAP else None
    )
    df["state"] = df["city_canonical"].map(
        lambda c: CITY_META_MAP[c]["state"] if c in CITY_META_MAP else df.get("state")
    )
    df["parsed_time"] = pd.to_datetime(df["report_time"], errors="coerce")
    df["report_date"] = df["parsed_time"].dt.strftime("%Y-%m-%d")
    df["event_type"] = df.apply(
        lambda r: categorize_event(r["event_type_raw"], r["description"]), axis=1
    )
    df["description_clean"] = df["description"].fillna("").astype(str).str.strip()

    # Build lookup of daily max observed rainfall/wind/temp by (location_id, observation_date)
    obs_daily = (
        clean_obs_df.groupby(["location_id", "observation_date"], as_index=False)
        .agg(
            max_rainfall=("rainfall", "max"),
            max_wind=("wind_speed", "max"),
            max_temp=("temp_max", "max"),
        )
    )
    df = df.merge(
        obs_daily,
        left_on=["location_id", "report_date"],
        right_on=["location_id", "observation_date"],
        how="left",
    )

    df = df.sort_values(["parsed_time", "report_id"]).reset_index(drop=True)
    df["is_potential_duplicate"] = False
    df["duplicate_type"] = "unique"
    df["duplicate_of_report_id"] = None
    df["similarity_score"] = 0.0

    # Exact + RapidFuzz near-duplicate detection within same city, event_type, and +/- 24 hours
    seen_rows: list[dict[str, Any]] = []
    for idx, row in df.iterrows():
        loc_id = row["location_id"]
        ts = row["parsed_time"]
        desc = row["description_clean"]
        ev = row["event_type"]

        if pd.notna(loc_id) and pd.notna(ts) and desc:
            for prev in seen_rows:
                if prev["location_id"] != loc_id or prev["event_type"] != ev:
                    continue
                hours_diff = abs((ts - prev["parsed_time"]).total_seconds()) / 3600.0
                if hours_diff > 24.0:
                    continue
                if desc.lower() == prev["description_clean"].lower():
                    df.at[idx, "is_potential_duplicate"] = True
                    df.at[idx, "duplicate_type"] = "exact"
                    df.at[idx, "duplicate_of_report_id"] = prev["report_id"]
                    df.at[idx, "similarity_score"] = 100.0
                    break
                score = float(fuzz.token_sort_ratio(desc, prev["description_clean"]))
                if score >= DUPLICATE_SIMILARITY_THRESHOLD:
                    df.at[idx, "is_potential_duplicate"] = True
                    df.at[idx, "duplicate_type"] = "similarity"
                    df.at[idx, "duplicate_of_report_id"] = prev["report_id"]
                    df.at[idx, "similarity_score"] = round(score, 1)
                    break

        seen_rows.append(
            {
                "report_id": row["report_id"],
                "location_id": loc_id,
                "parsed_time": ts,
                "event_type": ev,
                "description_clean": desc,
            }
        )

    # Multi-rule verification workflow (never auto-verify citizen reports on API match alone)
    statuses: list[str] = []
    reasons: list[str] = []
    for _, row in df.iterrows():
        missing_required = (
            pd.isna(row["location_id"])
            or pd.isna(row["parsed_time"])
            or not row["description_clean"]
        )
        if missing_required:
            statuses.append("Rejected")
            reasons.append("missing_required_fields")
            continue

        if row["is_potential_duplicate"]:
            statuses.append("Needs Review")
            reasons.append(f"potential_{row['duplicate_type']}_duplicate")
            continue

        sid = int(row["source_id"])
        ev = row["event_type"]
        rain = row["max_rainfall"]
        wind = row["max_wind"]
        temp = row["max_temp"]

        corroborated = (
            (ev in ("Flood", "Heavy Rainfall") and pd.notna(rain) and rain >= 10.0)
            or (ev == "Storm" and pd.notna(wind) and wind >= 22.0)
            or (ev == "Heatwave" and pd.notna(temp) and temp >= 36.0)
        )

        if sid == 6 and corroborated:
            statuses.append("Verified")
            reasons.append("authoritative_advisory_corroborated")
        elif sid == 5 and corroborated:
            statuses.append("Needs Review")
            reasons.append("portal_corroborated_awaiting_signoff")
        elif sid == 4 and not corroborated:
            statuses.append("Needs Review")
            reasons.append("uncorroborated_by_nearby_observations")
        else:
            statuses.append("Pending")
            reasons.append("awaiting_human_verification")

    df["verification_status"] = statuses
    df["verification_reason"] = reasons
    return df


def export_powerbi_star_schema(
    obs_df: pd.DataFrame, reports_df: pd.DataFrame, flags_df: pd.DataFrame
) -> None:
    """Export star-schema dimension and fact CSVs for Power BI Desktop."""
    POWERBI_DATA_DIR.mkdir(parents=True, exist_ok=True)

    pd.DataFrame(CITIES).to_csv(POWERBI_DATA_DIR / "dim_locations.csv", index=False)
    pd.DataFrame(SOURCES).to_csv(POWERBI_DATA_DIR / "dim_sources.csv", index=False)

    dates = pd.date_range(obs_df["observation_date"].min(), obs_df["observation_date"].max(), freq="D")
    dim_date = pd.DataFrame(
        {
            "date": dates.strftime("%Y-%m-%d"),
            "year": dates.year,
            "quarter": "Q" + dates.quarter.astype(str),
            "month": dates.month,
            "month_name": dates.month_name(),
            "week_of_year": dates.isocalendar().week.astype(int),
            "season": [assign_season(m) for m in dates.month],
        }
    )
    dim_date.to_csv(POWERBI_DATA_DIR / "dim_date.csv", index=False)

    fact_obs_cols = [
        "observation_id",
        "location_id",
        "source_id",
        "observation_date",
        "temp_max",
        "temp_min",
        "temperature",
        "temp_range",
        "rainfall",
        "rainfall_category",
        "humidity",
        "wind_speed",
        "rolling_30d_mean",
        "rolling_30d_std",
        "rainfall_z_score",
        "is_anomaly",
    ]
    obs_df[fact_obs_cols].to_csv(POWERBI_DATA_DIR / "fact_weather_observations.csv", index=False)

    fact_rep_cols = [
        "report_id",
        "location_id",
        "source_id",
        "report_time",
        "report_date",
        "reported_location",
        "event_type",
        "description_clean",
        "is_potential_duplicate",
        "duplicate_type",
        "duplicate_of_report_id",
        "similarity_score",
        "verification_status",
        "verification_reason",
        "is_synthetic",
    ]
    reports_df[fact_rep_cols].to_csv(POWERBI_DATA_DIR / "fact_weather_reports.csv", index=False)
    flags_df.to_csv(POWERBI_DATA_DIR / "fact_event_flags.csv", index=False)


def run_pipeline() -> dict[str, Any]:
    """Execute full cleaning, anomaly detection, report verification, and star-schema export."""
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    raw_frames: list[pd.DataFrame] = []
    for fname in ("open_meteo_raw.csv", "historical_climate_standardized.csv", "legacy_station_sample.csv"):
        fpath = RAW_DIR / fname
        if fpath.exists():
            raw_frames.append(pd.read_csv(fpath))

    if not raw_frames:
        raise FileNotFoundError("No raw observation files found in data/raw/. Run ingest_weather.py first.")

    clean_obs, invalid_obs, quality_stats = clean_observations(raw_frames)
    enriched_obs, flags_df = detect_anomalies(clean_obs, invalid_obs)

    reports_path = RAW_DIR / "weather_reports_synthetic.csv"
    reports_raw = pd.read_csv(reports_path)
    processed_reports = process_and_verify_reports(reports_raw, enriched_obs)

    enriched_obs.to_csv(PROCESSED_DIR / "observations_clean.csv", index=False)
    invalid_obs.to_csv(PROCESSED_DIR / "observations_invalid.csv", index=False)
    flags_df.to_csv(PROCESSED_DIR / "event_flags.csv", index=False)
    processed_reports.to_csv(PROCESSED_DIR / "reports_processed.csv", index=False)

    # Also keep legacy data/weather_data_cleaned.csv refreshed with standardized ISO dates
    primary_om = enriched_obs[enriched_obs["source_id"] == 1].copy()
    if not primary_om.empty:
        primary_om.to_csv(DATA_DIR / "weather_data_cleaned.csv", index=False)

    export_powerbi_star_schema(enriched_obs, processed_reports, flags_df)

    summary = {
        **quality_stats,
        "anomalies_flagged_total": int(len(flags_df)),
        "statistical_z_anomalies": int((flags_df["anomaly_type"] == "statistical_rainfall_spike").sum())
        if not flags_df.empty
        else 0,
        "reports_total": int(len(processed_reports)),
        "reports_by_status": processed_reports["verification_status"].value_counts().to_dict(),
        "potential_duplicate_reports": int(processed_reports["is_potential_duplicate"].sum()),
    }
    (PROCESSED_DIR / "data_quality_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    logger.info("Pipeline complete: %s", summary)
    return summary


if __name__ == "__main__":
    run_pipeline()
