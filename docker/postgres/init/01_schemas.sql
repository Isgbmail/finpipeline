CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS marts;
CREATE SCHEMA IF NOT EXISTS gold;

CREATE TABLE IF NOT EXISTS raw.prices_raw (
    symbol        TEXT             NOT NULL,
    price         DOUBLE PRECISION NOT NULL,
    currency      TEXT,
    source        TEXT,
    ts_ingestion  TIMESTAMPTZ      NOT NULL,
    s3_key        TEXT             NOT NULL,
    loaded_at     TIMESTAMPTZ      NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS raw.loaded_files (
    s3_key     TEXT PRIMARY KEY,
    row_count  INTEGER     NOT NULL,
    loaded_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
