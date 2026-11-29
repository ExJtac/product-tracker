from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dealradar.collectors import BestBuyCollector
from dealradar.secrets import LocalSecrets


class BestBuyCollectorTests(unittest.TestCase):
    def test_live_sale_products_are_normalized(self) -> None:
        requested_urls: list[str] = []

        def fetch(url: str) -> dict:
            requested_urls.append(url)
            return {
                "totalPages": 1,
                "products": [
                    {
                        "sku": 12345,
                        "name": "75 Percent Off Tool",
                        "salePrice": 49.99,
                        "regularPrice": 199.99,
                        "url": "https://www.bestbuy.com/site/example/12345.p",
                        "onlineAvailability": True,
                        "percentSavings": 75,
                        "categoryPath": [{"name": "Best Buy"}, {"name": "Tools"}],
                        "modelNumber": "MODEL-1",
                    },
                    {
                        "sku": 67890,
                        "name": "Small Discount",
                        "salePrice": 89.99,
                        "regularPrice": 99.99,
                        "onlineAvailability": True,
                    },
                ],
            }

        observations = BestBuyCollector(
            "test-api-key", location="79938", fetch_json=fetch
        ).collect(minimum_discount_percent=50)

        self.assertEqual(1, len(observations))
        self.assertEqual("12345", observations[0].product_id)
        self.assertEqual(75, observations[0].advertised_discount_percent)
        self.assertEqual("Tools", observations[0].category)
        self.assertEqual("79938", observations[0].location)
        self.assertIn("onSale=true", requested_urls[0])
        self.assertIn("percentSavings>=50", requested_urls[0])

    def test_local_api_key_is_saved_with_private_permissions(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "secrets.json"
            secrets = LocalSecrets(path)
            secrets.set("best_buy_api_key", "private-test-key")
            self.assertEqual("private-test-key", secrets.get("best_buy_api_key"))
            self.assertEqual(0o600, path.stat().st_mode & 0o777)


if __name__ == "__main__":
    unittest.main()
