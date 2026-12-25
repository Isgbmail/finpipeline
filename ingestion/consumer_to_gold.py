from datetime import datetime, timezone

from ingestion.streaming import (
    consumer,
    commit_record,
    env,
    object_store,
    producer,
    topics,
    write_jsonl_at_key,
)


def main() -> None:
    _, silver_topic, gold_topic = topics()
    store = object_store()
    bucket = env("S3_GOLD_BUCKET", "gold")
    if not store.bucket_exists(bucket):
        store.make_bucket(bucket)
    source = consumer(silver_topic, "prices-gold-aggregator")
    target = producer()

    try:
        with __import__("psycopg").connect(
            host=env("POSTGRES_HOST", "localhost"),
            port=int(env("POSTGRES_PORT", "5433")),
            dbname=env("POSTGRES_DB"),
            user=env("POSTGRES_USER"),
            password=env("POSTGRES_PASSWORD"),
        ) as connection:
            connection.execute("CREATE SCHEMA IF NOT EXISTS gold")
            connection.execute(
                """CREATE TABLE IF NOT EXISTS gold.price_bars_1m_stream (
                   symbol TEXT NOT NULL, bar_ts TIMESTAMPTZ NOT NULL,
                   open DOUBLE PRECISION NOT NULL, high DOUBLE PRECISION NOT NULL,
                   low DOUBLE PRECISION NOT NULL, close DOUBLE PRECISION NOT NULL,
                   avg_price DOUBLE PRECISION NOT NULL, n_ticks INTEGER NOT NULL CHECK (n_ticks > 0),
                   first_ts TIMESTAMPTZ NOT NULL, last_ts TIMESTAMPTZ NOT NULL,
                   updated_at TIMESTAMPTZ NOT NULL DEFAULT now(), PRIMARY KEY (symbol, bar_ts))"""
            )
            connection.execute(
                """CREATE TABLE IF NOT EXISTS gold.price_stream_ticks (
                   symbol TEXT NOT NULL, ts TIMESTAMPTZ NOT NULL, price DOUBLE PRECISION NOT NULL,
                   PRIMARY KEY (symbol, ts, price))"""
            )
        for record in source:
            value = record.value
            try:
                timestamp = datetime.fromisoformat(value["ts"].replace("Z", "+00:00"))
                timestamp = timestamp.astimezone(timezone.utc)
                symbol = str(value["symbol"])
                price = float(value["price"])
                if not symbol or price <= 0:
                    raise ValueError("invalid symbol or price")
            except (KeyError, TypeError, ValueError):
                commit_record(source, record)
                continue

            minute = timestamp.replace(second=0, microsecond=0)
            with __import__("psycopg").connect(
                host=env("POSTGRES_HOST", "localhost"),
                port=int(env("POSTGRES_PORT", "5433")),
                dbname=env("POSTGRES_DB"),
                user=env("POSTGRES_USER"),
                password=env("POSTGRES_PASSWORD"),
            ) as connection:
                # The tick ledger makes Kafka redelivery idempotent for the Gold aggregate.
                inserted = connection.execute(
                    """INSERT INTO gold.price_stream_ticks (symbol, ts, price)
                       VALUES (%s, %s, %s) ON CONFLICT DO NOTHING RETURNING 1""",
                    (symbol, timestamp, price),
                ).fetchone()
                if inserted:
                    connection.execute(
                        """INSERT INTO gold.price_bars_1m_stream
                           (symbol, bar_ts, open, high, low, close, avg_price, n_ticks,
                            first_ts, last_ts)
                           VALUES (%s, %s, %s, %s, %s, %s, %s, 1, %s, %s)
                           ON CONFLICT (symbol, bar_ts) DO UPDATE SET
                             open = CASE WHEN EXCLUDED.first_ts < gold.price_bars_1m_stream.first_ts
                                         THEN EXCLUDED.open ELSE gold.price_bars_1m_stream.open END,
                             high = GREATEST(gold.price_bars_1m_stream.high, EXCLUDED.high),
                             low = LEAST(gold.price_bars_1m_stream.low, EXCLUDED.low),
                             close = CASE WHEN EXCLUDED.last_ts >= gold.price_bars_1m_stream.last_ts
                                          THEN EXCLUDED.close ELSE gold.price_bars_1m_stream.close END,
                             avg_price = (gold.price_bars_1m_stream.avg_price * gold.price_bars_1m_stream.n_ticks
                                          + EXCLUDED.avg_price) / (gold.price_bars_1m_stream.n_ticks + 1),
                             n_ticks = gold.price_bars_1m_stream.n_ticks + 1,
                             first_ts = LEAST(gold.price_bars_1m_stream.first_ts, EXCLUDED.first_ts),
                             last_ts = GREATEST(gold.price_bars_1m_stream.last_ts, EXCLUDED.last_ts),
                             updated_at = now()""",
                        (symbol, minute, price, price, price, price, price, timestamp, timestamp),
                    )
                bar = connection.execute(
                    """SELECT symbol, bar_ts, open, high, low, close, avg_price, n_ticks
                       FROM gold.price_bars_1m_stream WHERE symbol = %s AND bar_ts = %s""",
                    (symbol, minute),
                ).fetchone()
            row = {
                "symbol": bar[0], "bar_ts": bar[1].isoformat(), "open": bar[2],
                "high": bar[3], "low": bar[4], "close": bar[5],
                "avg_price": bar[6], "n_ticks": bar[7],
            }
            key = f"prices/date={minute:%Y-%m-%d}/symbol={symbol}/{minute:%H-%M}.jsonl"
            write_jsonl_at_key(store, bucket, key, row)
            target.send(gold_topic, key=symbol, value=row).get(timeout=30)
            commit_record(source, record)
            print(f"Gold: {symbol} {minute.isoformat()} -> {gold_topic}, s3://{bucket}/{key}")
    finally:
        target.flush()
        target.close()
        source.close()


if __name__ == "__main__":
    main()
