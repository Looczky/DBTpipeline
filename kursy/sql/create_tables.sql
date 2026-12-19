CREATE SCHEMA IF NOT EXISTS raw;

CREATE TABLE IF NOT EXISTS raw.rates (
    code VARCHAR,
    rate_date DATE,
    mid DECIMAL(12, 4),
    loaded_at TIMESTAMPTZ,
    PRIMARY KEY (code, rate_date)
);
