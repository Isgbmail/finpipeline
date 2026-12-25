import time

from ingestion.streaming import consumer, env, object_store, topics, write_jsonl


def main() -> None:
    raw_topic, _, _ = topics()
    store = object_store()
    bucket = env("S3_BRONZE_BUCKET", "bronze")
    if not store.bucket_exists(bucket):
        store.make_bucket(bucket)
    source = consumer(raw_topic, "prices-bronze-writer")
    batch = []
    last_flush = time.monotonic()
    try:
        while True:
            records = source.poll(timeout_ms=1000)
            batch.extend(record.value for messages in records.values() for record in messages)
            if batch and (len(batch) >= 20 or time.monotonic() - last_flush >= 30):
                key = write_jsonl(store, bucket, batch)
                source.commit()
                print(f"Bronze: {len(batch)} messages -> s3://{bucket}/{key}")
                batch = []
                last_flush = time.monotonic()
    finally:
        if batch:
            key = write_jsonl(store, bucket, batch)
            source.commit()
            print(f"Bronze: {len(batch)} messages -> s3://{bucket}/{key}")
        source.close()


if __name__ == "__main__":
    main()
