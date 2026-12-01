-- WeatherPulse Stage 5: PostgreSQL Analytical Queries
-- Covers aggregations, JOINs, CTEs, window functions, rolling baselines,
-- duplicate report detection, and multi-day extreme weather streaks.

-- Q1: Top 5 locations by total observed rainfall (Open-Meteo primary feed)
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

-- Q2: Average monthly temperature and total rainfall trend across India
SELECT
    DATE_TRUNC('month', w.observation_time)::DATE AS month_start,
    ROUND(AVG(w.temperature), 2) AS avg_temperature_c,
    ROUND(MAX(w.temp_max), 2) AS max_temperature_c,
    ROUND(SUM(w.rainfall), 2) AS total_rainfall_mm
FROM weather_observations w
WHERE w.source_id = 1
GROUP BY 1
ORDER BY 1;

-- Q3: Unusual rainfall evaluated against each city's historical baseline (CTE)
WITH city_baseline AS (
    SELECT
        location_id,
        AVG(rainfall) AS hist_mean_rain,
        STDDEV(rainfall) AS hist_std_rain,
        PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY rainfall) AS p99_rain
    FROM weather_observations
    WHERE source_id = 1 AND rainfall IS NOT NULL
    GROUP BY location_id
)
SELECT
    l.city,
    l.state,
    w.observation_time,
    w.rainfall,
    ROUND(b.hist_mean_rain::NUMERIC, 2) AS city_mean_rain,
    ROUND(b.p99_rain::NUMERIC, 2) AS city_p99_rain,
    w.rainfall_z_score
FROM weather_observations w
JOIN locations l ON w.location_id = l.location_id
JOIN city_baseline b ON w.location_id = b.location_id
WHERE w.source_id = 1
  AND (w.rainfall > b.p99_rain OR ABS(w.rainfall_z_score) > 3)
ORDER BY w.rainfall DESC
LIMIT 25;

-- Q4: Count verified, pending, needs-review, and rejected reports by event category
SELECT
    event_type,
    verification_status,
    COUNT(*) AS report_count,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY event_type), 1) AS pct_within_event
FROM weather_reports
GROUP BY event_type, verification_status
ORDER BY event_type, report_count DESC;

-- Q5: Continuous 7-calendar-day moving average rainfall for Bengaluru using generate_series
WITH date_spine AS (
    SELECT generate_series(
        (SELECT MIN(observation_time) FROM weather_observations WHERE source_id = 1),
        (SELECT MAX(observation_time) FROM weather_observations WHERE source_id = 1),
        INTERVAL '1 day'
    )::DATE AS cal_date
),
bengaluru_daily AS (
    SELECT
        d.cal_date,
        w.rainfall
    FROM date_spine d
    LEFT JOIN weather_observations w
      ON w.observation_time = d.cal_date
     AND w.source_id = 1
     AND w.location_id = (SELECT location_id FROM locations WHERE city = 'Bengaluru')
)
SELECT
    cal_date,
    rainfall,
    ROUND(
        AVG(rainfall) OVER (ORDER BY cal_date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW)::NUMERIC,
        2
    ) AS rolling_7_day_avg_mm
FROM bengaluru_daily
ORDER BY cal_date DESC
LIMIT 30;

-- Q6: Potential duplicate reports grouped by location, date, and event type
SELECT
    l.city,
    r.report_date,
    r.event_type,
    COUNT(*) AS total_reports,
    SUM(CASE WHEN r.is_potential_duplicate THEN 1 ELSE 0 END) AS flagged_duplicates
FROM weather_reports r
LEFT JOIN locations l ON r.location_id = l.location_id
GROUP BY l.city, r.report_date, r.event_type
HAVING COUNT(*) > 1
ORDER BY total_reports DESC, r.report_date DESC;

-- Q7: Karnataka spotlight — district-level rainfall & report activity
SELECT
    l.city,
    l.district,
    ROUND(SUM(w.rainfall), 1) AS total_rainfall_mm,
    SUM(CASE WHEN w.is_anomaly THEN 1 ELSE 0 END) AS anomaly_days,
    COUNT(DISTINCT r.report_id) AS submitted_reports
FROM locations l
LEFT JOIN weather_observations w
  ON l.location_id = w.location_id AND w.source_id = 1
LEFT JOIN weather_reports r
  ON l.location_id = r.location_id
WHERE l.state = 'Karnataka'
GROUP BY l.city, l.district
ORDER BY total_rainfall_mm DESC;

-- Q8: Repeated extreme-weather episodes (consecutive heavy-rain days >= 30 mm) via window functions
WITH rain_flags AS (
    SELECT
        l.city,
        w.observation_time,
        w.rainfall,
        CASE WHEN w.rainfall >= 30 THEN 1 ELSE 0 END AS is_heavy,
        w.observation_time - (ROW_NUMBER() OVER (
            PARTITION BY w.location_id, (CASE WHEN w.rainfall >= 30 THEN 1 ELSE 0 END)
            ORDER BY w.observation_time
        ) * INTERVAL '1 day') AS streak_grp
    FROM weather_observations w
    JOIN locations l ON w.location_id = l.location_id
    WHERE w.source_id = 1
)
SELECT
    city,
    MIN(observation_time) AS spell_start,
    MAX(observation_time) AS spell_end,
    COUNT(*) AS consecutive_heavy_days,
    ROUND(SUM(rainfall), 1) AS spell_total_rainfall_mm
FROM rain_flags
WHERE is_heavy = 1
GROUP BY city, streak_grp
HAVING COUNT(*) >= 3
ORDER BY consecutive_heavy_days DESC, spell_total_rainfall_mm DESC;

-- Q9: Source quality & verification breakdown
SELECT
    s.source_name,
    s.reliability_tier,
    COUNT(r.report_id) AS total_reports,
    SUM(CASE WHEN r.verification_status = 'Verified' THEN 1 ELSE 0 END) AS verified_cnt,
    SUM(CASE WHEN r.verification_status = 'Needs Review' THEN 1 ELSE 0 END) AS needs_review_cnt,
    SUM(CASE WHEN r.verification_status = 'Rejected' THEN 1 ELSE 0 END) AS rejected_cnt
FROM sources s
LEFT JOIN weather_reports r ON s.source_id = r.source_id
WHERE s.source_type IN ('citizen_report', 'web_portal', 'public_advisory')
GROUP BY s.source_name, s.reliability_tier
ORDER BY total_reports DESC;

-- Q10: Anomaly flags summary by type and severity
SELECT
    anomaly_type,
    severity,
    review_status,
    COUNT(*) AS flag_count
FROM event_flags
GROUP BY anomaly_type, severity, review_status
ORDER BY flag_count DESC;
