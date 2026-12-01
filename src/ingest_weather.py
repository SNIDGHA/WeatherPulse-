"""Stage 1A: Multi-source weather observations ingestion.

Ingests:
1. Open-Meteo Historical Archive API (source_id=1) for 12 Indian cities.
2. Existing repository dataset data/weather_data.csv (source_id=2).
3. Legacy station sample CSV (source_id=3) containing intentional dirty-data cases
   to demonstrate validation and cleaning rules.
"""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import requests

from src.config import (
    CITIES,
    DATA_DIR,
    DEFAULT_END_DATE,
    DEFAULT_START_DATE,
    OPEN_METEO_ARCHIVE_URL,
    RAW_DIR,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)
logger = logging.getLogger("weatherpulse.ingest")

CITY_BY_NAME = {c["city"]: c for c in CITIES}


def fetch_city_weather(
    city_meta: dict[str, Any],
    start_date: str = DEFAULT_START_DATE,
    end_date: str = DEFAULT_END_DATE,
    max_retries: int = 3,
    timeout_seconds: int = 20,
) -> pd.DataFrame:
    """Fetch daily historical observations for one city from Open-Meteo with retries."""
    params = {
        "latitude": city_meta["latitude"],
        "longitude": city_meta["longitude"],
        "start_date": start_date,
        "end_date": end_date,
        "daily": [
            "temperature_2m_max",
            "temperature_2m_min",
            "temperature_2m_mean",
            "precipitation_sum",
            "relative_humidity_2m_mean",
            "wind_speed_10m_max",
        ],
        "timezone": "Asia/Kolkata",
    }

    last_error: Exception | None = None
    for attempt in range(1, max_retries + 1):
        try:
            response = requests.get(
                OPEN_METEO_ARCHIVE_URL, params=params, timeout=timeout_seconds
            )
            response.raise_for_status()
            payload = response.json()
            daily = payload["daily"]
            ingested_at = datetime.now(timezone.utc).isoformat()
            return pd.DataFrame(
                {
                    "observation_time": daily["time"],
                    "city": city_meta["city"],
                    "district": city_meta["district"],
                    "state": city_meta["state"],
                    "latitude": city_meta["latitude"],
                    "longitude": city_meta["longitude"],
                    "temp_max": daily["temperature_2m_max"],
                    "temp_min": daily["temperature_2m_min"],
                    "temperature": daily["temperature_2m_mean"],
                    "rainfall": daily["precipitation_sum"],
                    "humidity": daily["relative_humidity_2m_mean"],
                    "wind_speed": daily["wind_speed_10m_max"],
                    "source_id": 1,
                    "source_name": "Open-Meteo Archive API",
                    "ingested_at": ingested_at,
                }
            )
        except (requests.RequestException, KeyError, ValueError) as exc:
            last_error = exc
            wait_seconds = 1.5 * attempt
            logger.warning(
                "Attempt %d/%d failed for %s: %s (retrying in %.1fs)",
                attempt,
                max_retries,
                city_meta["city"],
                exc,
                wait_seconds,
            )
            time.sleep(wait_seconds)

    raise RuntimeError(
        f"Failed to ingest Open-Meteo data for {city_meta['city']}: {last_error}"
    )


def load_existing_climate_csv(csv_path: Path) -> pd.DataFrame:
    """Adapt existing repo data/weather_data.csv into the WeatherPulse raw schema."""
    df = pd.read_csv(csv_path)
    ingested_at = datetime.now(timezone.utc).isoformat()
    mapped = pd.DataFrame(
        {
            "observation_time": df["Date"],
            "city": df["City"],
            "district": df["City"].map(lambda c: CITY_BY_NAME.get(c, {}).get("district", c)),
            "state": df["State"],
            "latitude": df["City"].map(lambda c: CITY_BY_NAME.get(c, {}).get("latitude")),
            "longitude": df["City"].map(lambda c: CITY_BY_NAME.get(c, {}).get("longitude")),
            "temp_max": df["Temperature_Max (°C)"],
            "temp_min": df["Temperature_Min (°C)"],
            "temperature": df["Temperature_Avg (°C)"],
            "rainfall": df["Rainfall (mm)"],
            "humidity": df["Humidity (%)"],
            "wind_speed": df["Wind_Speed (km/h)"],
            "aqi": df.get("AQI"),
            "aqi_category": df.get("AQI_Category"),
            "pressure_hpa": df.get("Pressure (hPa)"),
            "cloud_cover_pct": df.get("Cloud_Cover (%)"),
            "source_id": 2,
            "source_name": "Historical Indian Climate CSV (2024-2025)",
            "ingested_at": ingested_at,
        }
    )
    mapped.insert(0, "raw_obs_id", [f"HIS-{i+1:05d}" for i in range(len(mapped))])
    return mapped


def create_legacy_dirty_sample(output_path: Path) -> pd.DataFrame:
    """Create a small, clearly labeled dirty station sample to exercise data-cleaning rules."""
    ingested_at = datetime.now(timezone.utc).isoformat()
    rows = [
        {
            "observation_time": "2025-06-15",
            "city": "Bangalore",
            "district": "Bengaluru Urban",
            "state": "Karnataka",
            "latitude": 12.9716,
            "longitude": 77.5946,
            "temp_max": 28.4,
            "temp_min": 20.1,
            "temperature": 24.0,
            "rainfall": 42.5,
            "humidity": 84.0,
            "wind_speed": 18.2,
            "source_id": 3,
            "source_name": "Legacy Station Dirty Sample CSV",
            "ingested_at": ingested_at,
        },
        {
            "observation_time": "2025-06-15",
            "city": "BENGALURU ",
            "district": "Bengaluru Urban",
            "state": "Karnataka",
            "latitude": 12.9716,
            "longitude": 77.5946,
            "temp_max": 28.4,
            "temp_min": 20.1,
            "temperature": 24.0,
            "rainfall": 42.5,
            "humidity": 84.0,
            "wind_speed": 18.2,
            "source_id": 3,
            "source_name": "Legacy Station Dirty Sample CSV",
            "ingested_at": ingested_at,
        },
        {
            "observation_time": "2025-06-16",
            "city": "Mysore",
            "district": "Mysuru",
            "state": "Karnataka",
            "latitude": 12.2958,
            "longitude": 76.6394,
            "temp_max": 27.9,
            "temp_min": 19.8,
            "temperature": 23.4,
            "rainfall": None,
            "humidity": 81.0,
            "wind_speed": 15.6,
            "source_id": 3,
            "source_name": "Legacy Station Dirty Sample CSV",
            "ingested_at": ingested_at,
        },
        {
            "observation_time": "2025-06-17",
            "city": "mysuru",
            "district": "Mysuru",
            "state": "Karnataka",
            "latitude": 12.2958,
            "longitude": 76.6394,
            "temp_max": 29.0,
            "temp_min": 20.4,
            "temperature": 24.3,
            "rainfall": -15.0,
            "humidity": 76.0,
            "wind_speed": 14.0,
            "source_id": 3,
            "source_name": "Legacy Station Dirty Sample CSV",
            "ingested_at": ingested_at,
        },
        {
            "observation_time": "2025-07-08",
            "city": "Bombay",
            "district": "Mumbai Suburban",
            "state": "Maharashtra",
            "latitude": 19.0760,
            "longitude": 72.8777,
            "temp_max": 29.5,
            "temp_min": 24.2,
            "temperature": 26.8,
            "rainfall": 95.0,
            "humidity": 108.0,
            "wind_speed": 31.5,
            "source_id": 3,
            "source_name": "Legacy Station Dirty Sample CSV",
            "ingested_at": ingested_at,
        },
        {
            "observation_time": "not-a-date",
            "city": "Madras",
            "district": "Chennai",
            "state": "Tamil Nadu",
            "latitude": 13.0827,
            "longitude": 80.2707,
            "temp_max": 33.1,
            "temp_min": 26.0,
            "temperature": 29.5,
            "rainfall": 12.0,
            "humidity": 72.0,
            "wind_speed": 20.1,
            "source_id": 3,
            "source_name": "Legacy Station Dirty Sample CSV",
            "ingested_at": ingested_at,
        },
        {
            "observation_time": "2025-08-12",
            "city": "Calcutta",
            "district": "Kolkata",
            "state": "West Bengal",
            "latitude": 22.5726,
            "longitude": 88.3639,
            "temp_max": 30.2,
            "temp_min": 25.4,
            "temperature": 27.6,
            "rainfall": 168.4,
            "humidity": 94.0,
            "wind_speed": 34.0,
            "source_id": 3,
            "source_name": "Legacy Station Dirty Sample CSV",
            "ingested_at": ingested_at,
        },
    ]
    df = pd.DataFrame(rows)
    df.insert(0, "raw_obs_id", [f"LEG-{i+1:05d}" for i in range(len(df))])
    df.to_csv(output_path, index=False)
    return df


def run_ingestion(
    start_date: str = DEFAULT_START_DATE,
    end_date: str = DEFAULT_END_DATE,
    skip_api: bool = False,
) -> dict[str, Any]:
    """Ingest Open-Meteo data, historical dataset, and legacy dirty sample."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    open_meteo_path = RAW_DIR / "open_meteo_raw.csv"

    om_rows = 0
    if not skip_api:
        frames: list[pd.DataFrame] = []
        for city_meta in CITIES:
            logger.info("Fetching Open-Meteo archive for %s (%s)...", city_meta["city"], city_meta["state"])
            frames.append(fetch_city_weather(city_meta, start_date=start_date, end_date=end_date))
        om_df = pd.concat(frames, ignore_index=True)
        om_df.insert(0, "raw_obs_id", [f"OM-{i+1:05d}" for i in range(len(om_df))])
        om_df.to_csv(open_meteo_path, index=False)
        om_rows = len(om_df)
    elif open_meteo_path.exists():
        om_rows = len(pd.read_csv(open_meteo_path))

    hist_csv = DATA_DIR / "weather_data.csv"
    hist_out = RAW_DIR / "historical_climate_standardized.csv"
    hist_df = load_existing_climate_csv(hist_csv)
    hist_df.to_csv(hist_out, index=False)

    legacy_out = RAW_DIR / "legacy_station_sample.csv"
    legacy_df = create_legacy_dirty_sample(legacy_out)

    checkpoint = {
        "last_successful_run_utc": datetime.now(timezone.utc).isoformat(),
        "start_date": start_date,
        "end_date": end_date,
        "cities_count": len(CITIES),
        "open_meteo_rows": om_rows,
        "historical_dataset_rows": len(hist_df),
        "legacy_sample_rows": len(legacy_df),
    }
    (RAW_DIR / "ingestion_checkpoint.json").write_text(
        json.dumps(checkpoint, indent=2), encoding="utf-8"
    )
    logger.info("Ingestion complete: %s", checkpoint)
    return checkpoint


if __name__ == "__main__":
    run_ingestion()
