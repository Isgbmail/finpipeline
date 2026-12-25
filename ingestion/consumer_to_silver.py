from datetime import datetime, timezone

from ingestion.streaming import (
    commit_record, consumer, env, object_store, producer, topics, write_jsonl,
)


def curate(message: dict) -> dict | None:
    try:
        symbol = str(message["symbol"]).strip().upper()
        price = float(message["price"])
        timestamp = datetime.fromisoformat(str(message["ts_ingestion"]).replace("Z", "+00:00"))
        if not symbol or price <= 0:
            return None
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        return {
            "symbol": symbol,
            "price": round(price, 4),
            "currency": message.get("currency"),
            "source": message.get("source"),
            "ts": timestamp.astimezone(timezone.utc).isoformat(),
        }
    except (KeyError, TypeError, ValueError):
        return None


def main() -> None:
    raw_topic, silver_topic, _ = topics()
    store = object_store()
    bucket = env("S3_SILVER_BUCKET", "silver")
    if not store.bucket_exists(bucket):
        store.make_bucket(bucket)
    source = consumer(raw_topic, "prices-silver-curator")
    target = producer()
    try:
        for record in source:
            row = curate(record.value)
            if row is None:
                print(f"Silver: message invalide ignoré à offset {record.offset}")
                commit_record(source, record)
                continue
            target.send(silver_topic, key=row["symbol"], value=row).get(timeout=30)
            key = write_jsonl(store, bucket, [row], prefix="stream/prices")
            commit_record(source, record)
            print(f"Silver: {row['symbol']} -> topic {silver_topic}, s3://{bucket}/{key}")
    finally:
        target.flush()
        target.close()
        source.close()


if __name__ == "__main__":
    main()
