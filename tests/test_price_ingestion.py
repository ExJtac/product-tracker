from __future__ import annotations

import io
import json
import tempfile
import threading
import unittest
from email.message import Message
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from dealradar import dashboard
from dealradar.cli import _observation_from_dict
from dealradar.collectors import ApprovedFeedCollector, BestBuyCollector, JsonLdCollector
from dealradar.dashboard import candidate_observation
from dealradar.database import PriceDatabase
from dealradar.money import MAX_PRICE_CENTS, price_to_cents


class PriceIngestionTests(unittest.TestCase):
    def test_complete_decimal_formats_and_cent_rounding(self) -> None:
        for value, expected in [
            ("$1,299.99", 129999), ("USD 1,299.99", 129999),
            ("1,299.99 USD", 129999), ("1e2", 10000), (0, 0),
            ("2.665", 267), (2.665, 267), ("2.66499999999999999999999999999", 266),
            ("92233720368547758.07", MAX_PRICE_CENTS),
        ]:
            with self.subTest(value=value):
                self.assertEqual(expected, price_to_cents(value))

    def test_malformed_nonfinite_and_unstorable_prices_are_rejected(self) -> None:
        for value in ["12abc34", "12,34", "1.2.3", "NaN", "Infinity",
                      "9" * 310, "1e9999", "-0.001", True, [], None,
                      "92233720368547758.08"]:
            with self.subTest(value=str(value)[:30]):
                with self.assertRaises(ValueError):
                    price_to_cents(value)

    def test_feed_does_not_turn_exponent_or_arbitrary_text_into_other_prices(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "feed.json"
            row = {"sku": "one", "name": "Product", "price": "1e2",
                   "url": "https://example.test/product"}
            path.write_text(json.dumps([row]))
            collector = ApprovedFeedCollector(path, retailer="Example")
            self.assertEqual(10000, collector.collect()[0].price_cents)
            for field in ["price", "regular_price"]:
                path.write_text(json.dumps([{**row, field: "12abc34"}]))
                with self.subTest(field=field), self.assertRaises(ValueError):
                    collector.collect()

    def test_cli_decimal_import_survives_database_roundtrip_exactly(self) -> None:
        item = dict(retailer="Example", product_id="one", title="Product",
                    url="https://example.test/product", price="2.665", regular_price="9.995")
        observation = _observation_from_dict(item)
        with tempfile.TemporaryDirectory() as directory:
            database = PriceDatabase(Path(directory) / "prices.db")
            database.record(observation)
            with database.connect() as connection:
                row = connection.execute("SELECT price_cents, regular_price_cents FROM observations").fetchone()
            self.assertEqual((267, 1000), tuple(row))

    def test_integer_cent_fields_are_not_silently_truncated_or_coerced(self) -> None:
        item = dict(retailer="Example", product_id="one", title="Product", url="https://example.test/product")
        for field in ["price_cents", "regular_price_cents"]:
            for value in [1.99, True, "123", float("nan"), MAX_PRICE_CENTS + 1]:
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    _observation_from_dict({**item, "price_cents": 0, field: value})

    def test_manual_entry_matches_import_rounding_and_rejects_overflow(self) -> None:
        payload = dict(retailer="Example", title="Product", url="https://example.test/product",
                       price="2.665", regular_price="9.995")
        observation = candidate_observation(payload, location="online")
        self.assertEqual((267, 1000), (observation.price_cents, observation.regular_price_cents))
        with self.assertRaisesRegex(ValueError, "Current price"):
            candidate_observation({**payload, "price": "1e9999"}, location="online")

    def test_bestbuy_skips_invalid_prices_and_keeps_valid_decimal_values(self) -> None:
        base = dict(sku=1, name="Product", salePrice="2.665", regularPrice="9.995")
        collector = BestBuyCollector("fixture", fetch_json=lambda _: {
            "totalPages": 1, "products": [
                {**base, "salePrice": "9" * 310},
                {**base, "salePrice": True}, base,
            ],
        })
        observations = collector.collect(minimum_discount_percent=50)
        self.assertEqual(1, len(observations))
        self.assertEqual((267, 1000), (observations[0].price_cents, observations[0].regular_price_cents))

    def test_jsonld_zero_is_a_price_not_a_missing_value(self) -> None:
        product = {"@type": "Product", "name": "Free sample", "regularPrice": 12,
                   "offers": {"price": 0, "lowPrice": 4, "highPrice": 0}}
        response = io.BytesIO(('<script type="application/ld+json">' + json.dumps(product) + '</script>').encode())
        response.headers = Message()
        with patch("dealradar.collectors.jsonld.urlopen", return_value=response):
            observation = JsonLdCollector([]).collect_one("https://example.test/product")
        self.assertEqual((0, 0), (observation.price_cents, observation.regular_price_cents))

    def test_http_rejects_bad_prices_without_writes_and_accepts_next_candidate(self) -> None:
        ready = threading.Event()
        servers = []

        def server_factory(address, handler):
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
            servers.append(server)
            ready.set()
            return server

        with tempfile.TemporaryDirectory() as directory:
            database = PriceDatabase(Path(directory) / "prices.db")
            with patch("dealradar.dashboard.ThreadingHTTPServer", side_effect=server_factory):
                worker = threading.Thread(target=dashboard.serve, args=(database,), kwargs={
                    "port": 0, "secrets_path": str(Path(directory) / "secrets.json"),
                }, daemon=True)
                worker.start()
                try:
                    self.assertTrue(ready.wait(5), "Dashboard did not bind its local socket")
                    connection = HTTPConnection("127.0.0.1", servers[0].server_port, timeout=5)
                    try:
                        for price in ["12abc34", "1e9999", True, "2.665"]:
                            payload = dict(retailer="Example", title="Product", price=price,
                                           regular_price="10", url="https://example.test/product")
                            connection.request("POST", "/api/candidates", json.dumps(payload),
                                               {"Content-Type": "application/json"})
                            response = connection.getresponse()
                            result = json.loads(response.read())
                            if price == "2.665":
                                self.assertEqual(201, response.status)
                                self.assertEqual(267, result["deal"]["price_cents"])
                            else:
                                self.assertEqual(400, response.status)
                                self.assertIn("Current price", result["error"])
                                self.assertEqual(0, database.count())
                        self.assertEqual(1, database.count())
                    finally:
                        connection.close()
                finally:
                    if servers:
                        servers[0].shutdown()
                    worker.join(5)
                    self.assertFalse(worker.is_alive(), "Dashboard did not stop")


if __name__ == "__main__":
    unittest.main()
