-- WeatherPulse PostgreSQL Database Schema (Stage 4)
-- Relational Star/Normalized Schema for Multi-Source Weather Observations,
-- Weather-Related Reports, and Statistical Anomaly Flags.

DROP TABLE IF EXISTS event_flags CASCADE;
DROP TABLE IF EXISTS weather_reports CASCADE;
DROP TABLE IF EXISTS weather_observations CASCADE;
DROP TABLE IF EXISTS sources CASCADE;
DROP TABLE IF EXISTS locations CASCADE;

CREATE TABLE locations (
    location_id   SERIAL PRIMARY KEY,
    city          VARCHAR(100) NOT NULL UNIQUE,
    district      VARCHAR(100) NOT NULL,
    state         VARCHAR(100) NOT NULL,
    latitude      DECIMAL(9, 6) NOT NULL,
    longitude     DECIMAL(9, 6) NOT NULL
);

CREATE TABLE sources (
    source_id        SERIAL PRIMARY KEY,
    source_name      VARCHAR(150) NOT NULL UNIQUE,
    source_type      VARCHAR(50) NOT NULL,
    reliability_tier VARCHAR(20) NOT NULL CHECK (reliability_tier IN ('high', 'medium', 'low')),
    is_synthetic     BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE weather_observations (
    observation_id     BIGSERIAL PRIMARY KEY,
    location_id        INT NOT NULL REFERENCES locations(location_id),
    source_id          INT NOT NULL REFERENCES sources(source_id),
    observation_time   DATE NOT NULL,
    temp_max           DECIMAL(5, 2),
    temp_min           DECIMAL(5, 2),
    temperature        DECIMAL(5, 2),
    temp_range         DECIMAL(5, 2),
    rainfall           DECIMAL(8, 2) CHECK (rainfall IS NULL OR rainfall >= 0),
    rainfall_category  VARCHAR(30),
    humidity           DECIMAL(5, 2) CHECK (humidity IS NULL OR (humidity >= 0 AND humidity <= 100)),
    wind_speed         DECIMAL(7, 2),
    rolling_30d_mean   DECIMAL(8, 2),
    rolling_30d_std    DECIMAL(8, 2),
    rainfall_z_score   DECIMAL(8, 3),
    is_anomaly         BOOLEAN NOT NULL DEFAULT FALSE,
    season             VARCHAR(20),
    CONSTRAINT uq_obs_loc_date_src UNIQUE (location_id, observation_time, source_id)
);

CREATE TABLE weather_reports (
    report_id                VARCHAR(40) PRIMARY KEY,
    location_id              INT REFERENCES locations(location_id),
    source_id                INT NOT NULL REFERENCES sources(source_id),
    report_time              TIMESTAMP,
    report_date              DATE,
    reported_location        VARCHAR(200),
    event_type               VARCHAR(50) NOT NULL,
    description              TEXT,
    is_potential_duplicate   BOOLEAN NOT NULL DEFAULT FALSE,
    duplicate_type           VARCHAR(20) NOT NULL DEFAULT 'unique',
    duplicate_of_report_id   VARCHAR(40),
    similarity_score         DECIMAL(5, 2) DEFAULT 0,
    verification_status      VARCHAR(20) NOT NULL CHECK (
        verification_status IN ('Pending', 'Verified', 'Rejected', 'Needs Review')
    ),
    verification_reason      VARCHAR(120),
    is_synthetic             BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE event_flags (
    flag_id           SERIAL PRIMARY KEY,
    observation_id    BIGINT REFERENCES weather_observations(observation_id) ON DELETE SET NULL,
    location_id       INT REFERENCES locations(location_id),
    source_id         INT NOT NULL REFERENCES sources(source_id),
    observation_date  VARCHAR(40),
    anomaly_type      VARCHAR(80) NOT NULL,
    severity          VARCHAR(20) NOT NULL CHECK (severity IN ('low', 'medium', 'high')),
    metric_value      DECIMAL(8, 2),
    z_score           DECIMAL(8, 3),
    review_status     VARCHAR(30) NOT NULL,
    flagged_at        TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Indexes matched to analytical query patterns
CREATE INDEX idx_obs_location_id ON weather_observations(location_id);
CREATE INDEX idx_obs_time ON weather_observations(observation_time);
CREATE INDEX idx_obs_loc_time ON weather_observations(location_id, observation_time);
CREATE INDEX idx_obs_anomaly ON weather_observations(is_anomaly) WHERE is_anomaly = TRUE;

CREATE INDEX idx_rep_location_id ON weather_reports(location_id);
CREATE INDEX idx_rep_event_type ON weather_reports(event_type);
CREATE INDEX idx_rep_verification_status ON weather_reports(verification_status);
CREATE INDEX idx_rep_date ON weather_reports(report_date);

CREATE INDEX idx_flags_obs_id ON event_flags(observation_id);
CREATE INDEX idx_flags_review_status ON event_flags(review_status);
