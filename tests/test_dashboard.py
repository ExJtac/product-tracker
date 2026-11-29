from __future__ import annotations

import unittest

from dealradar.dashboard import candidate_observation


class DashboardCandidateTests(unittest.TestCase):
    def test_candidate_is_normalized_for_market(self) -> None:
        observation = candidate_observation(
            {
                "retailer": "Home Depot",
                "title": "Cordless Tool Kit",
                "price": "$49.99",
                "regular_price": "$199.99",
                "category": "Tools",
                "url": "https://example.test/tool-kit",
                "online_available": True,
            },
            location="79938",
        )
        self.assertEqual(4999, observation.price_cents)
        self.assertEqual(19999, observation.regular_price_cents)
        self.assertEqual(75, observation.advertised_discount_percent)
        self.assertEqual("79938", observation.location)
        self.assertEqual(20, len(observation.product_id))

    def test_candidate_rejects_unsafe_link(self) -> None:
        with self.assertRaisesRegex(ValueError, "http"):
            candidate_observation(
                {
                    "retailer": "Store",
                    "title": "Product",
                    "price": "10",
                    "regular_price": "20",
                    "url": "javascript:alert(1)",
                },
                location="79938",
            )

    def test_candidate_requires_a_real_discount(self) -> None:
        with self.assertRaisesRegex(ValueError, "higher"):
            candidate_observation(
                {
                    "retailer": "Store",
                    "title": "Product",
                    "price": "20",
                    "regular_price": "20",
                    "url": "https://example.test/product",
                },
                location="79938",
            )


if __name__ == "__main__":
    unittest.main()
