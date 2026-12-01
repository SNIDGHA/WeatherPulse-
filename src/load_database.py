"""Stage 4: Load WeatherPulse relational tables into SQLite (and optionally PostgreSQL)."""

from __future__ import annotations

import logging
import os
import sqlite3
from pathlib import Path
from typing import Any

import pandas as pd

from src.config import CITIES, DB_PATH, PROCESSED_DIR, SOURCES, SQL_DIR

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)
logger = logging.getLogger("weatherpulse.db")

SQLITE_DDL = """
PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS event_flags;
DROP TABLE IF EXISTS weather_reports;
DROP TABLE IF EXISTS weather_observations;
DROP TABLE IF EXISTS sources;
DROP TABLE IF EXISTS locations;

CREATE TABLE locations (
    location_id INTEGER PRIMARY KEY,
    city        TEXT NOT NULL UNIQUE,
    district    TEXT NOT NULL,
    state       TEXT NOT NULL,
    latitude    REAL NOT NULL,
    longitude   REAL NOT NULL
);

CREATE TABLE sources (
    source_id        INTEGER PRIMARY KEY,
    source_name      TEXT NOT NULL UNIQUE,
    source_type      TEXT NOT NULL,
    reliability_tier TEXT NOT NULL,
    is_synthetic     INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE weather_observations (
    observation_id     INTEGER PRIMARY KEY,
    location_id        INTEGER NOT NULL REFERENCES locations(location_id),
    source_id          INTEGER NOT NULL REFERENCES sources(source_id),
    observation_time   TEXT NOT NULL,
    temp_max           REAL,
    temp_min           REAL,
    temperature        REAL,
    temp_range         REAL,
    rainfall           REAL,
    rainfall_category  TEXT,
    humidity           REAL,
    wind_speed         REAL,
    rolling_30d_mean   REAL,
    rolling_30d_std    REAL,
    rainfall_z_score   REAL,
    is_anomaly         INTEGER NOT NULL DEFAULT 0,
    season             TEXT,
    UNIQUE (location_id, observation_time, source_id)
);

CREATE TABLE weather_reports (
    report_id                TEXT PRIMARY KEY,
    location_id              INTEGER REFERENCES locations(location_id),
    source_id                INTEGER NOT NULL REFERENCES sources(source_id),
    report_time              TEXT,
    report_date              TEXT,
    reported_location        TEXT,
    event_type               TEXT NOT NULL,
    description              TEXT,
    is_potential_duplicate   INTEGER NOT NULL DEFAULT 0,
    duplicate_type           TEXT NOT NULL DEFAULT 'unique',
    duplicate_of_report_id   TEXT,
    similarity_score         REAL DEFAULT 0,
    verification_status      TEXT NOT NULL,
    verification_reason      TEXT,
    is_synthetic             INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE event_flags (
    flag_id          INTEGER PRIMARY KEY,
    observation_id   INTEGER REFERENCES weather_observations(observation_id),
    location_id      INTEGER REFERENCES locations(location_id),
    source_id        INTEGER NOT NULL REFERENCES sources(source_id),
    observation_date TEXT,
    anomaly_type     TEXT NOT NULL,
    severity         TEXT NOT NULL,
    metric_value     REAL,
    z_score          REAL,
    review_status    TEXT NOT NULL
);

CREATE INDEX idx_obs_location_id ON weather_observations(location_id);
CREATE INDEX idx_obs_time ON weather_observations(observation_time);
CREATE INDEX idx_obs_loc_time ON weather_observations(location_id, observation_time);
CREATE INDEX idx_rep_location_id ON weather_reports(location_id);
CREATE INDEX idx_rep_event_type ON weather_reports(event_type);
CREATE INDEX idx_rep_status ON weather_reports(verification_status);
CREATE INDEX idx_flags_obs_id ON event_flags(observation_id);
"""


def _to_none(val: Any) -> Any:
    return None if pd.isna(val) else val


def load_sqlite(db_path: Path = DB_PATH) -> dict[str, int]:
    """Create schema and load cleaned data into SQLite using parameterized inserts."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    obs_df = pd.read_csv(PROCESSED_DIR / "observations_clean.csv")
    rep_df = pd.read_csv(PROCESSED_DIR / "reports_processed.csv")
    flags_df = pd.read_csv(PROCESSED_DIR / "event_flags.csv")

    with sqlite3.connect(db_path) as conn:
        conn.executescript(SQLITE_DDL)

        conn.executemany(
            "INSERT INTO locations (location_id, city, district, state, latitude, longitude) VALUES (?, ?, ?, ?, ?, ?)",
            [
                (c["location_id"], c["city"], c["district"], c["state"], c["latitude"], c["longitude"])
                for c in CITIES
            ],
        )

        conn.executemany(
            "INSERT INTO sources (source_id, source_name, source_type, reliability_tier, is_synthetic) VALUES (?, ?, ?, ?, ?)",
            [
                (s["source_id"], s["source_name"], s["source_type"], s["reliability_tier"], int(s["is_synthetic"]))
                for s in SOURCES
            ],
        )

        obs_rows = [
            (
                int(r["observation_id"]),
                int(r["location_id"]),
                int(r["source_id"]),
                str(r["observation_date"]),
                _to_none(r["temp_max"]),
                _to_none(r["temp_min"]),
                _to_none(r["temperature"]),
                _to_none(r["temp_range"]),
                _to_none(r["rainfall"]),
                _to_none(r["rainfall_category"]),
                _to_none(r["humidity"]),
                _to_none(r["wind_speed"]),
                _to_none(r["rolling_30d_mean"]),
                _to_none(r["rolling_30d_std"]),
                _to_none(r["rainfall_z_score"]),
                int(bool(r["is_anomaly"])),
                _to_none(r["season"]),
            )
            for _, r in obs_df.iterrows()
        ]
        conn.executemany(
            """
            INSERT INTO weather_observations (
                observation_id, location_id, source_id, observation_time,
                temp_max, temp_min, temperature, temp_range, rainfall,
                rainfall_category, humidity, wind_speed, rolling_30d_mean,
                rolling_30d_std, rainfall_z_score, is_anomaly, season
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            obs_rows,
        )

        rep_rows = [
            (
                str(r["report_id"]),
                None if pd.isna(r["location_id"]) else int(r["location_id"]),
                int(r["source_id"]),
                _to_none(r["report_time"]),
                _to_none(r["report_date"]),
                _to_none(r["reported_location"]),
                str(r["event_type"]),
                "" if pd.isna(r["description_clean"]) else str(r["description_clean"]),
                int(bool(r["is_potential_duplicate"])),
                str(r["duplicate_type"]),
                _to_none(r["duplicate_of_report_id"]),
                float(r["similarity_score"]) if pd.notna(r["similarity_score"]) else 0.0,
                str(r["verification_status"]),
                _to_none(r["verification_reason"]),
                int(bool(r["is_synthetic"])),
            )
            for _, r in rep_df.iterrows()
        ]
        conn.executemany(
            """
            INSERT INTO weather_reports (
                report_id, location_id, source_id, report_time, report_date,
                reported_location, event_type, description, is_potential_duplicate,
                duplicate_type, duplicate_of_report_id, similarity_score,
                verification_status, verification_reason, is_synthetic
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rep_rows,
        )

        flag_rows = [
            (
                int(r["flag_id"]),
                None if pd.isna(r["observation_id"]) else int(r["observation_id"]),
                None if pd.isna(r["location_id"]) else int(r["location_id"]),
                int(r["source_id"]),
                _to_none(r["observation_date"]),
                str(r["anomaly_type"]),
                str(r["severity"]),
                _to_none(r["metric_value"]),
                _to_none(r["z_score"]),
                str(r["review_status"]),
            )
            for _, r in flags_df.iterrows()
        ]
        conn.executemany(
            """
            INSERT INTO event_flags (
                flag_id, observation_id, location_id, source_id, observation_date,
                anomaly_type, severity, metric_value, z_score, review_status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            flag_rows,
        )
        conn.commit()

    counts = {
        "locations": len(CITIES),
        "sources": len(SOURCES),
        "weather_observations": len(obs_rows),
        "weather_reports": len(rep_rows),
        "event_flags": len(flag_rows),
    }
    logger.info("SQLite database loaded -> %s (%s)", db_path, counts)
    return counts


def load_postgres_if_configured() -> bool:
    """Optionally load PostgreSQL when DATABASE_URL is defined."""
    dsn = os.getenv("DATABASE_URL")
    if not dsn:
        return False
    import psycopg2
    from psycopg2.extras import execute_values

    schema_sql = (SQL_DIR / "schema.sql").read_text(encoding="utf-8")
    obs_df = pd.read_csv(PROCESSED_DIR / "observations_clean.csv")
    rep_df = pd.read_csv(PROCESSED_DIR / "reports_processed.csv")
    flags_df = pd.read_csv(PROCESSED_DIR / "event_flags.csv")

    with psycopg2.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(schema_sql)
            execute_values(
                cur,
                "INSERT INTO locations (location_id, city, district, state, latitude, longitude) VALUES %s",
                [(c["location_id"], c["city"], c["district"], c["state"], c["latitude"], c["longitude"]) for c in CITIES],
            )
            execute_values(
                cur,
                "INSERT INTO sources (source_id, source_name, source_type, reliability_tier, is_synthetic) VALUES %s",
                [(s["source_id"], s["source_name"], s["source_type"], s["reliability_tier"], s["is_synthetic"]) for s in SOURCES],
            )
            execute_values(
                cur,
                """
                INSERT INTO weather_observations (
                    observation_id, location_id, source_id, observation_time,
                    temp_max, temp_min, temperature, temp_range, rainfall,
                    rainfall_category, humidity, wind_speed, rolling_30d_mean,
                    rolling_30d_std, rainfall_z_score, is_anomaly, season
                ) VALUES %s
                """,
                [
                    (
                        int(r["observation_id"]), int(r["location_id"]), int(r["source_id"]),
                        str(r["observation_date"]), _to_none(r["temp_max"]), _to_none(r["temp_min"]),
                        _to_none(r["temperature"]), _to_none(r["temp_range"]), _to_none(r["rainfall"]),
                        _to_none(r["rainfall_category"]), _to_none(r["humidity"]), _to_none(r["wind_speed"]),
                        _to_none(r["rolling_30d_mean"]), _to_none(r["rolling_30d_std"]),
                        _to_none(r["rainfall_z_score"]), bool(r["is_anomaly"]), _to_none(r["season"]),
                    )
                    for _, r in obs_df.iterrows()
                ],
            )
            execute_values(
                cur,
                """
                INSERT INTO weather_reports (
                    report_id, location_id, source_id, report_time, report_date,
                    reported_location, event_type, description, is_potential_duplicate,
                    duplicate_type, duplicate_of_report_id, similarity_score,
                    verification_status, verification_reason, is_synthetic
                ) VALUES %s
                """,
                [
                    (
                        str(r["report_id"]), None if pd.isna(r["location_id"]) else int(r["location_id"]),
                        int(r["source_id"]), _to_none(r["report_time"]), _to_none(r["report_date"]),
                        _to_none(r["reported_location"]), str(r["event_type"]),
                        "" if pd.isna(r["description_clean"]) else str(r["description_clean"]),
                        bool(r["is_potential_duplicate"]), str(r["duplicate_type"]),
                        _to_none(r["duplicate_of_report_id"]),
                        float(r["similarity_score"]) if pd.notna(r["similarity_score"]) else 0.0,
                        str(r["verification_status"]), _to_none(r["verification_reason"]), bool(r["is_synthetic"]),
                    )
                    for _, r in rep_df.iterrows()
                ],
            )
            execute_values(
                cur,
                """
                INSERT INTO event_flags (
                    flag_id, observation_id, location_id, source_id, observation_date,
                    anomaly_type, severity, metric_value, z_score, review_status
                ) VALUES %s
                """,
                [
                    (
                        int(r["flag_id"]),
                        None if pd.isna(r["observation_id"]) else int(r["observation_id"]),
                        None if pd.isna(r["location_id"]) else int(r["location_id"]),
                        int(r["source_id"]), _to_none(r["observation_date"]), str(r["anomaly_type"]),
                        str(r["severity"]), _to_none(r["metric_value"]), _to_none(r["z_score"]),
                        str(r["review_status"]),
                    )
                    for _, r in flags_df.iterrows()
                ],
            )
    logger.info("PostgreSQL database loaded via DATABASE_URL.")
    return True


if __name__ == "__main__":
    load_sqlite()
    load_postgres_if_configured()
