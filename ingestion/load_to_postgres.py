import json
import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from minio import Minio

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

BUCKET = "raw"
PREFIX = "prices/"

required = (
    "S3_USER",
    "S3_PASSWORD",
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
    "POSTGRES_DB",
)
missing = [name for name in required if not os.getenv(name)]
if missing:
    raise RuntimeError(f"Missing required settings: {', '.join(missing)}")

s3 = Minio(
    os.getenv("S3_ENDPOINT", "localhost:9000"),
    access_key=os.environ["S3_USER"],
    secret_key=os.environ["S3_PASSWORD"],
    secure=False,
)


def postgres_connection() -> psycopg.Connection:
    return psycopg.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5433")),
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        dbname=os.environ["POSTGRES_DB"],
    )


def already_loaded() -> set[str]:
    with postgres_connection() as conn, conn.cursor() as cur:
        cur.execute("SELECT s3_key FROM raw.loaded_files")
        return {row[0] for row in cur.fetchall()}


def load_file(key: str) -> int:
    response = s3.get_object(BUCKET, key)
    try:
        content = response.read().decode("utf-8")
    finally:
        response.close()
        response.release_conn()

    rows = [
        (
            message["symbol"],
            message["price"],
            message.get("currency"),
            message.get("source"),
            message["ts_ingestion"],
            key,
        )
        for message in map(json.loads, filter(None, content.splitlines()))
    ]
    with postgres_connection() as conn:
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO raw.prices_raw "
                "(symbol, price, currency, source, ts_ingestion, s3_key) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                rows,
            )
            cur.execute(
                "INSERT INTO raw.loaded_files (s3_key, row_count) VALUES (%s, %s)",
                (key, len(rows)),
            )
    return len(rows)


def main() -> None:
    done = already_loaded()
    keys = sorted(
        item.object_name
        for item in s3.list_objects(BUCKET, prefix=PREFIX, recursive=True)
        if item.object_name.endswith(".jsonl")
    )
    new_keys = [key for key in keys if key not in done]
    print(f"{len(keys)} fichiers dans le lac, {len(new_keys)} à charger")
    total = 0
    for key in new_keys:
        count = load_file(key)
        total += count
        print(f"[OK] {count} lignes <- {key}")
    print(f"Terminé : {total} lignes insérées")


if __name__ == "__main__":
    main()
