"""Stage 1B: Generate a clearly labeled synthetic weather-reports demonstration dataset.

Important: These records are synthetic demonstration records anchored to actual weather
dates in the Open-Meteo dataset so report verification, exact/fuzzy duplicate detection,
and location-wise event analytics can be demonstrated transparently.
"""

from __future__ import annotations

import logging
import random
from datetime import timedelta
from pathlib import Path

import pandas as pd

from src.config import RAW_DIR

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)
logger = logging.getLogger("weatherpulse.reports_gen")

CITY_ALIASES_POOL = {
    "Bengaluru": ["Bengaluru", "Bangalore", "BENGALURU", "blr"],
    "Mysuru": ["Mysuru", "Mysore", "mysuru"],
    "Mangaluru": ["Mangaluru", "Mangalore"],
    "Mumbai": ["Mumbai", "Bombay", "mumbai"],
    "Delhi": ["Delhi", "New Delhi", "delhi"],
    "Chennai": ["Chennai", "Madras", "chennai"],
    "Hyderabad": ["Hyderabad", "hyd"],
    "Kolkata": ["Kolkata", "Calcutta"],
    "Ahmedabad": ["Ahmedabad", "Amdavad"],
    "Jaipur": ["Jaipur", "jaipur"],
    "Lucknow": ["Lucknow", "lucknow"],
    "Bhopal": ["Bhopal", "bhopal"],
}

LOCALITIES = {
    "Bengaluru": ["Koramangala", "Indiranagar", "Whitefield", "Electronic City", "Hebbal"],
    "Mysuru": ["Vijayanagar", "Kuvempunagar", "Gokulam", "Nazarbad"],
    "Mangaluru": ["Hampankatta", "Kadri", "Surathkal", "Bejai"],
    "Mumbai": ["Andheri West", "Dadar", "Bandra", "Sion", "Kurla"],
    "Delhi": ["Connaught Place", "Rohini", "Dwarka", "Lajpat Nagar"],
    "Chennai": ["Velachery", "T. Nagar", "Adyar", "Tambaram"],
    "Hyderabad": ["Madhapur", "Begumpet", "Secunderabad", "LB Nagar"],
    "Kolkata": ["Salt Lake", "Park Street", "Howrah", "Ballygunge"],
    "Ahmedabad": ["Navrangpura", "Satellite", "Maninagar", "Bopal"],
    "Jaipur": ["Malviya Nagar", "Vaishali Nagar", "C-Scheme", "Mansarovar"],
    "Lucknow": ["Gomti Nagar", "Hazratganj", "Alambagh", "Indira Nagar"],
    "Bhopal": ["Arera Colony", "MP Nagar", "Kolar Road", "TT Nagar"],
}

SOURCE_CHOICES = [
    (4, "Citizen Mobile App (Demo)", 0.56),
    (5, "District Web Portal (Demo)", 0.28),
    (6, "Public Advisory Feed (Demo)", 0.16),
]


def _pick_source(rng: random.Random) -> tuple[int, str]:
    roll = rng.random()
    cumulative = 0.0
    for sid, sname, weight in SOURCE_CHOICES:
        cumulative += weight
        if roll <= cumulative:
            return sid, sname
    return SOURCE_CHOICES[0][0], SOURCE_CHOICES[0][1]


def generate_synthetic_reports(
    raw_weather_path: Path | None = None,
    output_path: Path | None = None,
    seed: int = 42,
) -> pd.DataFrame:
    """Create clearly labeled synthetic weather reports aligned with real observed weather."""
    raw_weather_path = raw_weather_path or (RAW_DIR / "open_meteo_raw.csv")
    output_path = output_path or (RAW_DIR / "weather_reports_synthetic.csv")

    weather = pd.read_csv(raw_weather_path)
    weather["obs_date"] = pd.to_datetime(weather["observation_time"])
    rng = random.Random(seed)

    records: list[dict] = []
    report_idx = 1

    # 1. Heavy rainfall / flood reports anchored to wet days (>= 20 mm)
    wet_days = weather[weather["rainfall"] >= 20.0].copy()
    sample_wet = wet_days.sample(n=min(170, len(wet_days)), random_state=seed)

    for _, row in sample_wet.iterrows():
        city = row["city"]
        locality = rng.choice(LOCALITIES[city])
        rep_ts = row["obs_date"] + timedelta(hours=rng.randint(6, 22), minutes=rng.randint(0, 59))
        source_id, source_name = _pick_source(rng)
        rain = float(row["rainfall"])

        if rain >= 60.0:
            event_hint = "Flood"
            desc = (
                f"Severe waterlogging and knee-deep flooding reported near {locality}, "
                f"{city} following intense downpour ({rain:.0f} mm area rain)."
            )
        else:
            event_hint = "Heavy Rainfall"
            desc = (
                f"Continuous heavy rainfall causing slow traffic and storm-drain overflow "
                f"in {locality}, {city}."
            )

        city_variant = rng.choice(CITY_ALIASES_POOL[city]) if rng.random() < 0.25 else city
        base_record = {
            "report_id": f"SYN-REP-{report_idx:05d}",
            "report_time": rep_ts.strftime("%Y-%m-%d %H:%M:%S"),
            "reported_location": f"{locality}, {city_variant}",
            "city_raw": city_variant,
            "state": row["state"],
            "event_type_raw": event_hint,
            "description": desc,
            "source_id": source_id,
            "source_name": source_name,
            "is_synthetic": True,
        }
        records.append(base_record)
        report_idx += 1

        # Near-duplicate citizen report describing the same localized incident
        if rain >= 45.0 and rng.random() < 0.45:
            dup_ts = rep_ts + timedelta(minutes=rng.randint(15, 110))
            records.append(
                {
                    "report_id": f"SYN-REP-{report_idx:05d}",
                    "report_time": dup_ts.strftime("%Y-%m-%d %H:%M:%S"),
                    "reported_location": f"{locality}, {city}",
                    "city_raw": city,
                    "state": row["state"],
                    "event_type_raw": event_hint,
                    "description": f"Waterlogging and flooded roads near {locality} in {city} after heavy downpour.",
                    "source_id": 4,
                    "source_name": "Citizen Mobile App (Demo)",
                    "is_synthetic": True,
                }
            )
            report_idx += 1

        # Occasional exact duplicate submission
        if rng.random() < 0.10:
            records.append({**base_record, "report_id": f"SYN-REP-{report_idx:05d}"})
            report_idx += 1

    # 2. High wind / storm reports anchored to wind_speed >= 28 km/h
    windy_days = weather[weather["wind_speed"] >= 28.0]
    if not windy_days.empty:
        sample_windy = windy_days.sample(n=min(55, len(windy_days)), random_state=seed + 1)
        for _, row in sample_windy.iterrows():
            city = row["city"]
            locality = rng.choice(LOCALITIES[city])
            rep_ts = row["obs_date"] + timedelta(hours=rng.randint(11, 21), minutes=rng.randint(0, 59))
            source_id, source_name = _pick_source(rng)
            records.append(
                {
                    "report_id": f"SYN-REP-{report_idx:05d}",
                    "report_time": rep_ts.strftime("%Y-%m-%d %H:%M:%S"),
                    "reported_location": f"{locality}, {city}",
                    "city_raw": rng.choice(CITY_ALIASES_POOL[city]) if rng.random() < 0.2 else city,
                    "state": row["state"],
                    "event_type_raw": "Storm",
                    "description": f"Strong gusty winds and fallen tree branches near {locality}, {city}.",
                    "source_id": source_id,
                    "source_name": source_name,
                    "is_synthetic": True,
                }
            )
            report_idx += 1

    # 3. Heatwave reports anchored to temp_max >= 38 C
    hot_days = weather[weather["temp_max"] >= 38.0]
    if not hot_days.empty:
        sample_hot = hot_days.sample(n=min(55, len(hot_days)), random_state=seed + 2)
        for _, row in sample_hot.iterrows():
            city = row["city"]
            locality = rng.choice(LOCALITIES[city])
            rep_ts = row["obs_date"] + timedelta(hours=rng.randint(12, 16), minutes=rng.randint(0, 59))
            source_id, source_name = _pick_source(rng)
            records.append(
                {
                    "report_id": f"SYN-REP-{report_idx:05d}",
                    "report_time": rep_ts.strftime("%Y-%m-%d %H:%M:%S"),
                    "reported_location": f"{locality}, {city}",
                    "city_raw": city,
                    "state": row["state"],
                    "event_type_raw": "Heatwave",
                    "description": f"Extreme afternoon heat discomfort and heatwave advisory in {locality}, {city}.",
                    "source_id": source_id,
                    "source_name": source_name,
                    "is_synthetic": True,
                }
            )
            report_idx += 1

    # 4. Uncorroborated / incomplete / false-alarm reports on dry calm days
    calm_days = weather[
        (weather["rainfall"] < 1.0)
        & (weather["wind_speed"] < 20.0)
        & (weather["temp_max"] < 34.0)
    ]
    sample_calm = calm_days.sample(n=min(40, len(calm_days)), random_state=seed + 3)
    for i, (_, row) in enumerate(sample_calm.iterrows()):
        city = row["city"]
        locality = rng.choice(LOCALITIES[city])
        rep_ts = row["obs_date"] + timedelta(hours=rng.randint(8, 20), minutes=rng.randint(0, 59))
        if i % 4 == 0:
            desc = ""
        elif i % 4 == 1:
            desc = f"Unconfirmed social rumor of major flash flood in {locality}, {city}."
        else:
            desc = f"Localized municipal pipe burst mistaken for rainwater flooding at {locality}, {city}."

        records.append(
            {
                "report_id": f"SYN-REP-{report_idx:05d}",
                "report_time": rep_ts.strftime("%Y-%m-%d %H:%M:%S"),
                "reported_location": f"{locality}, {city}" if i % 5 != 0 else "",
                "city_raw": city if i % 5 != 0 else "",
                "state": row["state"],
                "event_type_raw": "Flood" if i % 2 == 0 else "Other",
                "description": desc,
                "source_id": 4,
                "source_name": "Citizen Mobile App (Demo)",
                "is_synthetic": True,
            }
        )
        report_idx += 1

    reports_df = pd.DataFrame(records)
    reports_df.to_csv(output_path, index=False)
    logger.info("Generated %d synthetic demonstration reports -> %s", len(reports_df), output_path)
    return reports_df


if __name__ == "__main__":
    generate_synthetic_reports()
