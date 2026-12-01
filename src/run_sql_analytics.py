"""Stage 5: Execute analytical SQL queries against the local SQLite database and export results."""

from __future__ import annotations

import json
import logging
import sqlite3
from pathlib import Path
from typing import Any

from src.config import DB_PATH, PROCESSED_DIR

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)
logger = logging.getLogger("weatherpulse.sql_analytics")

SQLITE_QUERIES: dict[str, str] = {
    "top_5_rainfall_locations": """
        SELECT
            l.city,
            l.district,
            l.state,
            ROUND(SUM(w.rainfall), 2) AS total_rainfall_mm,
            ROUND(AVG(w.rainfall), 2) AS avg_daily_rainfall_mm,
            MAX(w.rainfall) AS peak_daily_rainfall_mm
        FROM weather_observations w
        JOIN locations l ON w.location_id = l.location_id
        WHERE w.source_id = 1
        GROUP BY l.city, l.district, l.state
        ORDER BY total_rainfall_mm DESC
        LIMIT 5;
    """,
    "monthly_weather_trends": """
        SELECT
            SUBSTR(w.observation_time, 1, 7) AS year_month,
            ROUND(AVG(w.temperature), 2) AS avg_temperature_c,
            ROUND(MAX(w.temp_max), 2) AS max_temperature_c,
            ROUND(SUM(w.rainfall), 2) AS total_rainfall_mm
        FROM weather_observations w
        WHERE w.source_id = 1
        GROUP BY 1
        ORDER BY 1;
    """,
    "unusual_rainfall_z_score": """
        SELECT
            l.city,
            l.state,
            w.observation_time,
            w.rainfall,
            ROUND(w.rolling_30d_mean, 2) AS rolling_30d_mean,
            w.rainfall_z_score
        FROM weather_observations w
        JOIN locations l ON w.location_id = l.location_id
        WHERE w.source_id = 1
          AND ABS(w.rainfall_z_score) > 3
          AND w.rainfall >= 15
        ORDER BY w.rainfall DESC
        LIMIT 15;
    """,
    "reports_by_event_and_status": """
        SELECT
            event_type,
            verification_status,
            COUNT(*) AS report_count
        FROM weather_reports
        GROUP BY event_type, verification_status
        ORDER BY event_type, report_count DESC;
    """,
    "bengaluru_7day_rolling_recent": """
        SELECT
            w.observation_time,
            w.rainfall,
            ROUND(
                AVG(w.rainfall) OVER (
                    ORDER BY w.observation_time
                    ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
                ), 2
            ) AS rolling_7_day_avg_mm
        FROM weather_observations w
        JOIN locations l ON w.location_id = l.location_id
        WHERE w.source_id = 1 AND l.city = 'Bengaluru'
        ORDER BY w.observation_time DESC
        LIMIT 14;
    """,
    "karnataka_district_spotlight": """
        SELECT
            l.city,
            l.district,
            ROUND(SUM(w.rainfall), 1) AS total_rainfall_mm,
            SUM(CASE WHEN w.is_anomaly = 1 THEN 1 ELSE 0 END) AS anomaly_days,
            (SELECT COUNT(*) FROM weather_reports r WHERE r.location_id = l.location_id) AS submitted_reports
        FROM locations l
        LEFT JOIN weather_observations w
          ON l.location_id = w.location_id AND w.source_id = 1
        WHERE l.state = 'Karnataka'
        GROUP BY l.location_id, l.city, l.district
        ORDER BY total_rainfall_mm DESC;
    """,
    "duplicate_report_clusters": """
        SELECT
            l.city,
            r.report_date,
            r.event_type,
            COUNT(*) AS total_reports,
            SUM(r.is_potential_duplicate) AS flagged_duplicates
        FROM weather_reports r
        LEFT JOIN locations l ON r.location_id = l.location_id
        GROUP BY l.city, r.report_date, r.event_type
        HAVING COUNT(*) > 1
        ORDER BY total_reports DESC, r.report_date DESC
        LIMIT 15;
    """,
    "source_verification_breakdown": """
        SELECT
            s.source_name,
            s.reliability_tier,
            COUNT(r.report_id) AS total_reports,
            SUM(CASE WHEN r.verification_status = 'Verified' THEN 1 ELSE 0 END) AS verified_cnt,
            SUM(CASE WHEN r.verification_status = 'Needs Review' THEN 1 ELSE 0 END) AS needs_review_cnt,
            SUM(CASE WHEN r.verification_status = 'Pending' THEN 1 ELSE 0 END) AS pending_cnt,
            SUM(CASE WHEN r.verification_status = 'Rejected' THEN 1 ELSE 0 END) AS rejected_cnt
        FROM sources s
        JOIN weather_reports r ON s.source_id = r.source_id
        GROUP BY s.source_name, s.reliability_tier
        ORDER BY total_reports DESC;
    """,
    "anomaly_flags_breakdown": """
        SELECT
            anomaly_type,
            severity,
            review_status,
            COUNT(*) AS flag_count
        FROM event_flags
        GROUP BY anomaly_type, severity, review_status
        ORDER BY flag_count DESC;
    """,
}


def run_all_queries(db_path: Path = DB_PATH) -> dict[str, list[dict[str, Any]]]:
    """Execute analytical SQL queries against SQLite and persist JSON output."""
    results: dict[str, list[dict[str, Any]]] = {}
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        for name, sql in SQLITE_QUERIES.items():
            rows = [dict(row) for row in conn.execute(sql).fetchall()]
            results[name] = rows

    out_path = PROCESSED_DIR / "sql_analytics_results.json"
    out_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    logger.info("Executed %d SQL queries -> %s", len(results), out_path)
    return results


if __name__ == "__main__":
    run_all_queries()
