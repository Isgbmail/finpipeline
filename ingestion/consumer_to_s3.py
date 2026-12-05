import io
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
from kafka import KafkaConsumer
from minio import Minio

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

KAFKA_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9094")
TOPIC = os.getenv("KAFKA_TOPIC", "prices.raw")
BUCKET = "raw"
BATCH_SIZE = 20
BATCH_SECONDS = 30

required = ("S3_USER", "S3_PASSWORD")
missing = [name for name in required if not os.getenv(name)]
if missing:
    raise RuntimeError(f"Missing required object-store settings: {', '.join(missing)}")

client = Minio(
    os.getenv("S3_ENDPOINT", "localhost:9000"),
    access_key=os.environ["S3_USER"],
    secret_key=os.environ["S3_PASSWORD"],
    secure=False,
)
if not client.bucket_exists(BUCKET):
    client.make_bucket(BUCKET)

consumer = KafkaConsumer(
    TOPIC,
    bootstrap_servers=KAFKA_SERVERS,
    group_id="s3-raw-writer",
    auto_offset_reset="earliest",
    enable_auto_commit=False,
    value_deserializer=lambda b: json.loads(b.decode("utf-8")),
)


def flush(batch: list) -> None:
    if not batch:
        return
    now = datetime.now(timezone.utc)
    key = (
        f"prices/date={now:%Y-%m-%d}/hour={now:%H}/"
        f"prices_{now:%Y%m%dT%H%M%S}_{uuid4().hex}.jsonl"
    )
    data = "\n".join(json.dumps(m) for m in batch).encode("utf-8")
    client.put_object(
        BUCKET, key, io.BytesIO(data), len(data),
        content_type="application/x-ndjson",
    )
    consumer.commit()
    print(f"[OK] {len(batch)} messages -> s3://{BUCKET}/{key}")


def main() -> None:
    print(f"Consumer démarré : {TOPIC} -> bucket S3 '{BUCKET}'")
    batch: list = []
    last_flush = time.time()
    try:
        while True:
            records = consumer.poll(timeout_ms=1000)
            for msgs in records.values():
                batch.extend(m.value for m in msgs)
            if len(batch) >= BATCH_SIZE or (
                batch and time.time() - last_flush >= BATCH_SECONDS
            ):
                flush(batch)
                batch = []
                last_flush = time.time()
    except KeyboardInterrupt:
        print("Arrêt : écriture du dernier lot")
        flush(batch)
    finally:
        consumer.close()


if __name__ == "__main__":
    main()
