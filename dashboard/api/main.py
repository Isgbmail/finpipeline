import logging
import os
from typing import Annotated

import psycopg
from fastapi import FastAPI, HTTPException, Query
from psycopg.rows import dict_row

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("fin_pipeline.api")

app = FastAPI(title="Fin-Pipeline API", docs_url=None, redoc_url=None)


def database_config() -> dict[str, object]:
    required = ("POSTGRES_HOST", "POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD")
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        raise RuntimeError(f"Missing required database settings: {', '.join(missing)}")

    return {
        "host": os.environ["POSTGRES_HOST"],
        "port": int(os.getenv("POSTGRES_PORT", "5432")),
        "dbname": os.environ["POSTGRES_DB"],
        "user": os.environ["POSTGRES_USER"],
        "password": os.environ["POSTGRES_PASSWORD"],
        "connect_timeout": 5,
        "application_name": "fin_pipeline_api",
        "row_factory": dict_row,
    }


@app.get("/api/health")
def health() -> dict[str, str]:
    try:
        with psycopg.connect(**database_config()) as connection:
            connection.execute("SELECT 1")
    except (psycopg.Error, RuntimeError, ValueError) as error:
        sqlstate = getattr(error, "sqlstate", None)
        logger.warning("Database health check failed (SQLSTATE: %s)", sqlstate)
        raise HTTPException(status_code=503, detail="Database unavailable") from error

    return {"status": "ok"}


@app.get("/api/prices")
def prices(
    symbol: Annotated[str | None, Query(min_length=1, max_length=32)] = None,
    days: Annotated[int, Query(ge=1, le=30)] = 7,
    limit: Annotated[int, Query(ge=1, le=5000)] = 1200,
) -> dict[str, object]:
    query = """
        WITH ordered AS (
            SELECT
                symbol,
                bar_ts AS minute_ts,
                n_ticks,
                avg_price,
                low AS min_price,
                high AS max_price,
                open AS open_price,
                close AS close_price,
                lag(bar_ts) OVER w AS prev_minute_ts,
                lag(close) OVER w AS prev_close
            FROM gold.price_bars_1m_stream
            WINDOW w AS (PARTITION BY symbol ORDER BY bar_ts)
        ),
        filtered AS (
            SELECT *
            FROM ordered
            WHERE minute_ts >= now() - (%s * interval '1 day')
              AND (%s::text IS NULL OR symbol = %s)
        )
        SELECT
            symbol,
            minute_ts,
            n_ticks,
            avg_price::double precision AS avg_price,
            min_price::double precision AS min_price,
            max_price::double precision AS max_price,
            open_price::double precision AS open_price,
            close_price::double precision AS close_price,
            minutes_since_prev,
            pct_change_vs_prev_minute::double precision
                AS pct_change_vs_prev_minute
        FROM (
            SELECT
                *,
                (extract(epoch FROM (minute_ts - prev_minute_ts)) / 60)::int
                    AS minutes_since_prev,
                CASE
                    WHEN minute_ts - prev_minute_ts = interval '1 minute'
                    THEN 100 * (close_price - prev_close) / nullif(prev_close, 0)
                END AS pct_change_vs_prev_minute
            FROM filtered
        ) AS calculated
        ORDER BY minute_ts DESC, symbol
        LIMIT %s
    """
    symbols_query = """
        SELECT DISTINCT symbol
        FROM gold.price_bars_1m_stream
        WHERE bar_ts >= now() - (%s * interval '1 day')
        ORDER BY symbol
    """

    try:
        with psycopg.connect(**database_config()) as connection:
            with connection.cursor() as cursor:
                cursor.execute(symbols_query, (days,))
                symbols = [row["symbol"] for row in cursor.fetchall()]
                cursor.execute(query, (days, symbol, symbol, limit))
                rows = cursor.fetchall()
    except (psycopg.Error, RuntimeError, ValueError) as error:
        sqlstate = getattr(error, "sqlstate", None)
        logger.error("Price query failed (SQLSTATE: %s)", sqlstate)
        raise HTTPException(status_code=503, detail="Price data unavailable") from error

    rows.reverse()
    return {"rows": rows, "returned": len(rows), "symbols": symbols}
