"""End-to-end WeatherPulse pipeline runner for Weather-Data-Analysis."""

from __future__ import annotations

import argparse

from dashboard.build_dashboard import build_dashboard
from src.build_excel_workbook import build_excel_workbook
from src.clean_and_detect import run_pipeline
from src.generate_reports import generate_synthetic_reports
from src.ingest_weather import run_ingestion
from src.load_database import load_postgres_if_configured, load_sqlite
from src.run_sql_analytics import run_all_queries


def main() -> None:
    parser = argparse.ArgumentParser(description="Run full WeatherPulse pipeline.")
    parser.add_argument(
        "--skip-api",
        action="store_true",
        help="Reuse existing data/raw/open_meteo_raw.csv instead of calling Open-Meteo API.",
    )
    args = parser.parse_args()

    run_ingestion(skip_api=args.skip_api)
    generate_synthetic_reports()
    run_pipeline()
    build_excel_workbook()
    load_sqlite()
    load_postgres_if_configured()
    run_all_queries()
    build_dashboard()


if __name__ == "__main__":
    main()
