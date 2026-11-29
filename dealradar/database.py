from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator, Sequence

from .models import PriceObservation


SCHEMA = """
CREATE TABLE IF NOT EXISTS observations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    retailer TEXT NOT NULL,
    product_id TEXT NOT NULL,
    title TEXT NOT NULL,
    category TEXT NOT NULL,
    price_cents INTEGER NOT NULL CHECK(price_cents >= 0),
    regular_price_cents INTEGER,
    currency TEXT NOT NULL,
    url TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    in_stock INTEGER NOT NULL,
    online_available INTEGER,
    location TEXT NOT NULL,
    model_number TEXT,
    variant_group TEXT
);

CREATE INDEX IF NOT EXISTS idx_observation_product_time
ON observations(retailer, product_id, location, observed_at DESC);

CREATE INDEX IF NOT EXISTS idx_observation_model_time
ON observations(model_number, observed_at DESC);

CREATE INDEX IF NOT EXISTS idx_observation_variant_time
ON observations(retailer, variant_group, observed_at DESC);
"""


class PriceDatabase:
    def __init__(self, path: str | Path = "dealradar.db") -> None:
        self.path = str(path)
        self.initialize()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        finally:
            connection.close()

    def initialize(self) -> None:
        with self.connect() as connection:
            connection.executescript(SCHEMA)
            columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(observations)").fetchall()
            }
            if "online_available" not in columns:
                connection.execute(
                    "ALTER TABLE observations ADD COLUMN online_available INTEGER"
                )

    def record(self, observation: PriceObservation) -> None:
        with self.connect() as connection:
            connection.execute(
                """
                INSERT INTO observations (
                    retailer, product_id, title, category, price_cents,
                    regular_price_cents, currency, url, observed_at, in_stock,
                    online_available, location, model_number, variant_group
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    observation.retailer,
                    observation.product_id,
                    observation.title,
                    observation.category,
                    observation.price_cents,
                    observation.regular_price_cents,
                    observation.currency,
                    observation.url,
                    observation.observed_at.astimezone(timezone.utc).isoformat(),
                    int(observation.in_stock),
                    (
                        int(observation.online_available)
                        if observation.online_available is not None
                        else None
                    ),
                    observation.location,
                    observation.model_number,
                    observation.variant_group,
                ),
            )

    def history_prices(
        self,
        observation: PriceObservation,
        *,
        days: int = 90,
        limit: int = 250,
    ) -> list[int]:
        cutoff = observation.observed_at - timedelta(days=days)
        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT price_cents
                FROM observations
                WHERE retailer = ? AND product_id = ? AND location = ?
                  AND observed_at < ? AND observed_at >= ? AND in_stock = 1
                ORDER BY observed_at DESC
                LIMIT ?
                """,
                (
                    observation.retailer,
                    observation.product_id,
                    observation.location,
                    observation.observed_at.astimezone(timezone.utc).isoformat(),
                    cutoff.astimezone(timezone.utc).isoformat(),
                    limit,
                ),
            ).fetchall()
        return [int(row["price_cents"]) for row in rows]

    def comparison_prices(self, observation: PriceObservation, *, days: int = 3) -> list[int]:
        if not observation.model_number:
            return []
        cutoff = observation.observed_at - timedelta(days=days)
        with self.connect() as connection:
            rows = connection.execute(
                """
                WITH ranked AS (
                    SELECT *, ROW_NUMBER() OVER (
                        PARTITION BY retailer, product_id, location
                        ORDER BY observed_at DESC, id DESC
                    ) AS row_number
                    FROM observations
                    WHERE model_number = ? AND observed_at >= ? AND in_stock = 1
                )
                SELECT price_cents
                FROM ranked
                WHERE row_number = 1
                  AND NOT (retailer = ? AND product_id = ? AND location = ?)
                """,
                (
                    observation.model_number,
                    cutoff.astimezone(timezone.utc).isoformat(),
                    observation.retailer,
                    observation.product_id,
                    observation.location,
                ),
            ).fetchall()
        return [int(row["price_cents"]) for row in rows]

    def sibling_prices(self, observation: PriceObservation, *, days: int = 3) -> list[int]:
        if not observation.variant_group:
            return []
        cutoff = observation.observed_at - timedelta(days=days)
        with self.connect() as connection:
            rows = connection.execute(
                """
                WITH ranked AS (
                    SELECT *, ROW_NUMBER() OVER (
                        PARTITION BY product_id, location
                        ORDER BY observed_at DESC, id DESC
                    ) AS row_number
                    FROM observations
                    WHERE retailer = ? AND variant_group = ? AND observed_at >= ? AND in_stock = 1
                )
                SELECT price_cents
                FROM ranked
                WHERE row_number = 1 AND retailer = ? AND product_id != ?
                """,
                (
                    observation.retailer,
                    observation.variant_group,
                    cutoff.astimezone(timezone.utc).isoformat(),
                    observation.retailer,
                    observation.product_id,
                ),
            ).fetchall()
        return [int(row["price_cents"]) for row in rows]

    def latest_observations(self, *, limit: int = 500) -> list[PriceObservation]:
        with self.connect() as connection:
            rows = connection.execute(
                """
                WITH ranked AS (
                    SELECT *, ROW_NUMBER() OVER (
                        PARTITION BY retailer, product_id, location
                        ORDER BY observed_at DESC, id DESC
                    ) AS row_number
                    FROM observations
                )
                SELECT *
                FROM ranked
                WHERE row_number = 1
                ORDER BY observed_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [self._from_row(row) for row in rows]

    def count(self) -> int:
        with self.connect() as connection:
            row = connection.execute("SELECT COUNT(*) AS count FROM observations").fetchone()
        return int(row["count"])

    def delete_before(self, retailer: str, cutoff: datetime) -> int:
        """Delete source data older than the source's permitted retention window."""
        with self.connect() as connection:
            cursor = connection.execute(
                "DELETE FROM observations WHERE retailer = ? AND observed_at < ?",
                (retailer, cutoff.astimezone(timezone.utc).isoformat()),
            )
            return max(0, cursor.rowcount)

    @staticmethod
    def _from_row(row: sqlite3.Row) -> PriceObservation:
        return PriceObservation(
            retailer=row["retailer"],
            product_id=row["product_id"],
            title=row["title"],
            category=row["category"],
            price_cents=int(row["price_cents"]),
            regular_price_cents=(
                int(row["regular_price_cents"])
                if row["regular_price_cents"] is not None
                else None
            ),
            currency=row["currency"],
            url=row["url"],
            observed_at=datetime.fromisoformat(row["observed_at"]),
            in_stock=bool(row["in_stock"]),
            online_available=(
                bool(row["online_available"])
                if row["online_available"] is not None
                else None
            ),
            location=row["location"],
            model_number=row["model_number"],
            variant_group=row["variant_group"],
        )


def record_many(database: PriceDatabase, observations: Sequence[PriceObservation]) -> None:
    for observation in observations:
        database.record(observation)
