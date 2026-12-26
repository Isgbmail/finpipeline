import json
import os
from datetime import datetime, timezone

from kafka import KafkaConsumer, KafkaProducer
from kafka.structs import OffsetAndMetadata, TopicPartition
from minio import Minio


def env(name: str, default: str | None = None) -> str:
    value = os.getenv(name, default)
    if not value:
        raise RuntimeError(f"Missing required setting: {name}")
    return value


def topics() -> tuple[str, str, str]:
    return (
        env("KAFKA_TOPIC", "prices.raw"),
        env("KAFKA_SILVER_TOPIC", "prices.silver"),
        env("KAFKA_GOLD_TOPIC", "prices.gold"),
    )


def consumer(topic: str, group: str) -> KafkaConsumer:
    return KafkaConsumer(
        topic,
        bootstrap_servers=env("KAFKA_BOOTSTRAP_SERVERS", "localhost:9094"),
        api_version=(3, 9, 0),
        group_id=group,
        auto_offset_reset="earliest",
        enable_auto_commit=False,
        value_deserializer=lambda payload: json.loads(payload.decode("utf-8")),
    )


def producer() -> KafkaProducer:
    return KafkaProducer(
        bootstrap_servers=env("KAFKA_BOOTSTRAP_SERVERS", "localhost:9094"),
        api_version=(3, 9, 0),
        acks="all",
        retries=5,
        key_serializer=lambda key: key.encode("utf-8"),
        value_serializer=lambda value: json.dumps(value).encode("utf-8"),
    )


def commit_record(source: KafkaConsumer, record) -> None:
    partition = TopicPartition(record.topic, record.partition)
    source.commit({partition: OffsetAndMetadata(record.offset + 1, None)})


def object_store() -> Minio:
    client = Minio(
        env("S3_ENDPOINT", "localhost:9000"),
        access_key=env("S3_USER"),
        secret_key=env("S3_PASSWORD"),
        secure=False,
    )
    return client


def write_jsonl(
    client: Minio, bucket: str, rows: list[dict], prefix: str = "prices"
) -> str:
    now = datetime.now(timezone.utc)
    key = f"{prefix}/date={now:%Y-%m-%d}/hour={now:%H}/{now:%Y%m%dT%H%M%S%f}.jsonl"
    payload = "".join(json.dumps(row, separators=(",", ":")) + "\n" for row in rows).encode()
    client.put_object(bucket, key, __import__("io").BytesIO(payload), len(payload),
                      content_type="application/x-ndjson")
    return key


def write_jsonl_at_key(client: Minio, bucket: str, key: str, row: dict) -> None:
    import io

    payload = (json.dumps(row, separators=(",", ":")) + "\n").encode()
    client.put_object(bucket, key, io.BytesIO(payload), len(payload),
                      content_type="application/x-ndjson")
