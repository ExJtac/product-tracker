from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dealradar.collectors import ApprovedFeedCollector, JsonLdCollector


class ApprovedFeedTests(unittest.TestCase):
    def test_common_affiliate_columns_are_normalized(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            feed = Path(directory) / "products.csv"
            feed.write_text(
                "Item ID,Product Name,Sale Price,List Price,Product URL,Availability,Fulfillment\n"
                "123,Passage Knob,$2.98,$29.98,https://retailer.test/p/123,In Stock,Shipping Available\n"
                "124,Pickup Knob,$3.98,$31.98,https://retailer.test/p/124,In Stock,Pickup Only\n",
                encoding="utf-8",
            )
            observations = ApprovedFeedCollector(
                feed,
                retailer="Test Retailer",
                location="79938",
            ).collect()

        self.assertEqual(2, len(observations))
        self.assertEqual(298, observations[0].price_cents)
        self.assertEqual(2998, observations[0].regular_price_cents)
        self.assertTrue(observations[0].online_available)
        self.assertFalse(observations[1].online_available)
        self.assertEqual("79938", observations[0].location)

    def test_lowes_direct_page_collection_is_disabled(self) -> None:
        collector = JsonLdCollector(["https://www.lowes.com/pd/example/123"])
        with self.assertRaises(PermissionError):
            collector.collect_one("https://www.lowes.com/pd/example/123")


if __name__ == "__main__":
    unittest.main()

