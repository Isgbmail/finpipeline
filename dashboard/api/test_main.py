import os
import unittest
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import psycopg
from fastapi.testclient import TestClient

from main import app


class DashboardApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)
        self.database_environment = patch.dict(
            os.environ,
            {
                "POSTGRES_HOST": "db",
                "POSTGRES_DB": "warehouse",
                "POSTGRES_USER": "dashboard_reader",
                "POSTGRES_PASSWORD": "test-only-secret",
            },
            clear=True,
        )
        self.database_environment.start()
        self.addCleanup(self.database_environment.stop)

    @patch("main.psycopg.connect")
    def test_health_returns_ready(self, connect: MagicMock) -> None:
        response = self.client.get("/api/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})
        connect.assert_called_once()

    @patch("main.psycopg.connect")
    def test_prices_are_ordered_and_limited(self, connect: MagicMock) -> None:
        connection = connect.return_value.__enter__.return_value
        cursor = connection.cursor.return_value.__enter__.return_value
        cursor.fetchall.side_effect = [
            [{"symbol": "AAPL"}, {"symbol": "MSFT"}],
            [{
                "symbol": "AAPL",
                "minute_ts": datetime(2026, 1, 1, tzinfo=timezone.utc),
                "close_price": 123.45,
            }],
        ]

        response = self.client.get("/api/prices?symbol=AAPL&days=7&limit=100")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["returned"], 1)
        self.assertEqual(response.json()["rows"][0]["symbol"], "AAPL")
        self.assertEqual(response.json()["symbols"], ["AAPL", "MSFT"])
        self.assertEqual(cursor.execute.call_count, 2)
        symbols_query = cursor.execute.call_args_list[0].args[0]
        prices_query = cursor.execute.call_args_list[1].args[0]
        self.assertIn("FROM gold.price_bars_1m_stream", symbols_query)
        self.assertIn("WHERE bar_ts >=", symbols_query)
        self.assertIn("FROM gold.price_bars_1m_stream", prices_query)
        self.assertIn("bar_ts AS minute_ts", prices_query)
        self.assertEqual(cursor.execute.call_args.args[1], (7, "AAPL", "AAPL", 100))

    def test_prices_reject_unbounded_limits(self) -> None:
        response = self.client.get("/api/prices?limit=5001")

        self.assertEqual(response.status_code, 422)

    @patch("main.psycopg.connect", side_effect=psycopg.OperationalError("private detail"))
    def test_health_does_not_expose_database_errors(self, _connect: MagicMock) -> None:
        response = self.client.get("/api/health")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"detail": "Database unavailable"})


if __name__ == "__main__":
    unittest.main()
