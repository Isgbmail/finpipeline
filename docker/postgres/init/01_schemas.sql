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

-- Streaming Gold is kept separate from the Airflow/Spark batch table.
CREATE TABLE IF NOT EXISTS gold.price_bars_1m_stream (
    symbol      TEXT             NOT NULL,
    bar_ts      TIMESTAMPTZ      NOT NULL,
    open        DOUBLE PRECISION NOT NULL,
    high        DOUBLE PRECISION NOT NULL,
    low         DOUBLE PRECISION NOT NULL,
    close       DOUBLE PRECISION NOT NULL,
    avg_price   DOUBLE PRECISION NOT NULL,
    n_ticks     INTEGER          NOT NULL CHECK (n_ticks > 0),
    first_ts    TIMESTAMPTZ      NOT NULL,
    last_ts     TIMESTAMPTZ      NOT NULL,
    updated_at  TIMESTAMPTZ      NOT NULL DEFAULT now(),
    PRIMARY KEY (symbol, bar_ts)
);

CREATE TABLE IF NOT EXISTS gold.price_stream_ticks (
    symbol      TEXT             NOT NULL,
    ts          TIMESTAMPTZ      NOT NULL,
    price       DOUBLE PRECISION NOT NULL,
    PRIMARY KEY (symbol, ts, price)
);
