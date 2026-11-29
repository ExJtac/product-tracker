from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from dealradar.database import PriceDatabase
from dealradar.models import PriceObservation
from dealradar.service import DealRadar


class DatabaseTests(unittest.TestCase):
    def test_source_retention_window_can_be_enforced(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = PriceDatabase(Path(directory) / "retention.db")
            now = datetime.now(timezone.utc)
            for days_ago in (4, 1):
                database.record(
                    PriceObservation(
                        retailer="Best Buy",
                        product_id=str(days_ago),
                        title="Product",
                        price_cents=1000,
                        regular_price_cents=2000,
                        url="https://example.test/product",
                        observed_at=now - timedelta(days=days_ago),
                    )
                )
            removed = database.delete_before("Best Buy", now - timedelta(hours=72))
            self.assertEqual(1, removed)
            self.assertEqual(1, database.count())

    def test_existing_database_is_migrated_for_online_availability(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "legacy.db"
            import sqlite3

            connection = sqlite3.connect(path)
            connection.execute(
                """
                CREATE TABLE observations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    retailer TEXT NOT NULL, product_id TEXT NOT NULL,
                    title TEXT NOT NULL, category TEXT NOT NULL,
                    price_cents INTEGER NOT NULL, regular_price_cents INTEGER,
                    currency TEXT NOT NULL, url TEXT NOT NULL,
                    observed_at TEXT NOT NULL, in_stock INTEGER NOT NULL,
                    location TEXT NOT NULL, model_number TEXT, variant_group TEXT
                )
                """
            )
            connection.commit()
            connection.close()

            database = PriceDatabase(path)
            with database.connect() as migrated:
                columns = {
                    row["name"]
                    for row in migrated.execute("PRAGMA table_info(observations)")
                }
            self.assertIn("online_available", columns)

    def test_observe_scores_against_prior_history_then_records(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = PriceDatabase(Path(directory) / "test.db")
            radar = DealRadar(database)
            now = datetime.now(timezone.utc)
            for days in range(5, 0, -1):
                radar.observe(
                    PriceObservation(
                        retailer="Store",
                        product_id="abc",
                        title="Test Product",
                        price_cents=4000,
                        regular_price_cents=4000,
                        url="https://example.test/abc",
                        observed_at=now - timedelta(days=days),
                    )
                )
            result = radar.observe(
                PriceObservation(
                    retailer="Store",
                    product_id="abc",
                    title="Test Product",
                    price_cents=400,
                    regular_price_cents=4000,
                    url="https://example.test/abc",
                    observed_at=now,
                )
            )
            self.assertEqual(6, database.count())
            self.assertEqual("urgent", result.signal.severity)
            self.assertEqual(4000, result.signal.historical_median_cents)

    def test_super_sale_filter_requires_displayed_discount(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = PriceDatabase(Path(directory) / "sales.db")
            radar = DealRadar(database)
            common = {
                "retailer": "Store",
                "title": "Product",
                "url": "https://example.test/product",
                "online_available": True,
            }
            radar.observe(
                PriceObservation(
                    **common,
                    product_id="super",
                    price_cents=2000,
                    regular_price_cents=5000,
                )
            )
            radar.observe(
                PriceObservation(
                    **common,
                    product_id="ordinary",
                    price_cents=4000,
                    regular_price_cents=5000,
                )
            )
            deals = radar.current_deals(
                minimum_score=0,
                online_only=True,
                minimum_discount_percent=50,
            )
            self.assertEqual(["super"], [deal.observation.product_id for deal in deals])


if __name__ == "__main__":
    unittest.main()
