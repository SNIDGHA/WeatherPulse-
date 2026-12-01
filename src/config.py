"""Configuration constants, city catalog, aliases, sources, and thresholds for WeatherPulse."""

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
EXCEL_DIR = BASE_DIR / "excel"
SQL_DIR = BASE_DIR / "sql"
POWERBI_DIR = BASE_DIR / "powerbi"
POWERBI_DATA_DIR = POWERBI_DIR / "data"
DASHBOARD_DIR = BASE_DIR / "dashboard"

DB_PATH = DATA_DIR / "weatherpulse.db"

OPEN_METEO_ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"

# Full 2024-2025 historical range aligning with existing Indian Climate Dataset
DEFAULT_START_DATE = "2024-01-01"
DEFAULT_END_DATE = "2025-12-31"

# 12 Indian cities: original 10 from repository + Mysuru & Mangaluru (Karnataka spotlight)
CITIES = [
    {"location_id": 1, "city": "Bengaluru", "district": "Bengaluru Urban", "state": "Karnataka", "latitude": 12.9716, "longitude": 77.5946},
    {"location_id": 2, "city": "Mysuru", "district": "Mysuru", "state": "Karnataka", "latitude": 12.2958, "longitude": 76.6394},
    {"location_id": 3, "city": "Mangaluru", "district": "Dakshina Kannada", "state": "Karnataka", "latitude": 12.9141, "longitude": 74.8560},
    {"location_id": 4, "city": "Mumbai", "district": "Mumbai Suburban", "state": "Maharashtra", "latitude": 19.0760, "longitude": 72.8777},
    {"location_id": 5, "city": "Delhi", "district": "New Delhi", "state": "Delhi", "latitude": 28.6139, "longitude": 77.2090},
    {"location_id": 6, "city": "Chennai", "district": "Chennai", "state": "Tamil Nadu", "latitude": 13.0827, "longitude": 80.2707},
    {"location_id": 7, "city": "Hyderabad", "district": "Hyderabad", "state": "Telangana", "latitude": 17.3850, "longitude": 78.4867},
    {"location_id": 8, "city": "Kolkata", "district": "Kolkata", "state": "West Bengal", "latitude": 22.5726, "longitude": 88.3639},
    {"location_id": 9, "city": "Ahmedabad", "district": "Ahmedabad", "state": "Gujarat", "latitude": 23.0225, "longitude": 72.5714},
    {"location_id": 10, "city": "Jaipur", "district": "Jaipur", "state": "Rajasthan", "latitude": 26.9124, "longitude": 75.7873},
    {"location_id": 11, "city": "Lucknow", "district": "Lucknow", "state": "Uttar Pradesh", "latitude": 26.8467, "longitude": 80.9462},
    {"location_id": 12, "city": "Bhopal", "district": "Bhopal", "state": "Madhya Pradesh", "latitude": 23.2599, "longitude": 77.4126},
]

CITY_ALIASES = {
    "bangalore": "Bengaluru",
    "bengaluru": "Bengaluru",
    "blr": "Bengaluru",
    "mysore": "Mysuru",
    "mysuru": "Mysuru",
    "mangalore": "Mangaluru",
    "mangaluru": "Mangaluru",
    "bombay": "Mumbai",
    "mumbai": "Mumbai",
    "new delhi": "Delhi",
    "delhi": "Delhi",
    "madras": "Chennai",
    "chennai": "Chennai",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
    "calcutta": "Kolkata",
    "kolkata": "Kolkata",
    "ahmedabad": "Ahmedabad",
    "amdavad": "Ahmedabad",
    "jaipur": "Jaipur",
    "lucknow": "Lucknow",
    "bhopal": "Bhopal",
}

SOURCES = [
    {
        "source_id": 1,
        "source_name": "Open-Meteo Archive API",
        "source_type": "weather_api",
        "reliability_tier": "high",
        "is_synthetic": False,
    },
    {
        "source_id": 2,
        "source_name": "Historical Indian Climate CSV (2024-2025)",
        "source_type": "historical_dataset",
        "reliability_tier": "medium",
        "is_synthetic": False,
    },
    {
        "source_id": 3,
        "source_name": "Legacy Station Dirty Sample CSV",
        "source_type": "station_csv",
        "reliability_tier": "medium",
        "is_synthetic": True,
    },
    {
        "source_id": 4,
        "source_name": "Citizen Mobile App (Demo)",
        "source_type": "citizen_report",
        "reliability_tier": "low",
        "is_synthetic": True,
    },
    {
        "source_id": 5,
        "source_name": "District Web Portal (Demo)",
        "source_type": "web_portal",
        "reliability_tier": "medium",
        "is_synthetic": True,
    },
    {
        "source_id": 6,
        "source_name": "Public Advisory Feed (Demo)",
        "source_type": "public_advisory",
        "reliability_tier": "high",
        "is_synthetic": True,
    },
]

# Illustrative analytical rainfall categories (mm/day); not official IMD warning thresholds.
RAINFALL_BINS = [-0.01, 2.5, 15.5, 64.5, 115.5, float("inf")]
RAINFALL_LABELS = ["Dry / Trace", "Light", "Moderate", "Heavy", "Very Heavy"]

# Exploratory anomaly detection parameters
Z_SCORE_THRESHOLD = 3.0
ROLLING_WINDOW_DAYS = 30
ROLLING_MIN_PERIODS = 10
ILLUSTRATIVE_HEAVY_RAIN_MM = 100.0
DUPLICATE_SIMILARITY_THRESHOLD = 82.0
