import json
import time
from datetime import datetime, timezone
from pathlib import Path

import yaml
import yfinance as yf
from kafka import KafkaProducer

ROOT = Path(__file__).resolve().parent.parent
cfg = yaml.safe_load((ROOT / "config" / "symbols.yml").read_text(encoding="utf-8"))

SYMBOLS = cfg["symbols"]
INTERVAL = cfg["poll_interval_seconds"]
TOPIC = cfg["kafka"]["topic"]

producer = KafkaProducer(
    bootstrap_servers=cfg["kafka"]["bootstrap_servers"],
    api_version=(3, 9, 0),
    key_serializer=lambda k: k.encode("utf-8"),
    value_serializer=lambda v: json.dumps(v).encode("utf-8"),
    acks="all",
    retries=5,
)


def fetch_price(symbol: str) -> dict:
    info = yf.Ticker(symbol).fast_info
    return {
        "symbol": symbol,
        "price": float(info["last_price"]),
        "currency": info["currency"],
        "source": "yfinance",
        "ts_ingestion": datetime.now(timezone.utc).isoformat(),
    }


def main() -> None:
    print(f"Producer démarré : {SYMBOLS} toutes les {INTERVAL}s -> {TOPIC}")
    try:
        while True:
            for symbol in SYMBOLS:
                try:
                    msg = fetch_price(symbol)
                    producer.send(TOPIC, key=symbol, value=msg)
                    print(f"[OK] {symbol} {msg['price']} {msg['currency']}")
                except Exception as exc:
                    print(f"[ERREUR] {symbol} : {exc}")
            producer.flush()
            time.sleep(INTERVAL)
    except KeyboardInterrupt:
        print("Arrêt du producer")
    finally:
        producer.close()


if __name__ == "__main__":
    main()
