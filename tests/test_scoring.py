from __future__ import annotations

import unittest

from dealradar.models import PriceObservation
from dealradar.scoring import DealScorer


def observation(price: int, regular: int = 2998, *, in_stock: bool = True) -> PriceObservation:
    return PriceObservation(
        retailer="Test Store",
        product_id="knob-1",
        title="Passage Door Knob",
        price_cents=price,
        regular_price_cents=regular,
        url="https://example.test/knob-1",
        in_stock=in_stock,
    )


class DealScorerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.scorer = DealScorer()

    def test_decimal_shift_is_urgent(self) -> None:
        signal = self.scorer.score(
            observation(298),
            history_prices=[2998, 2998, 2898, 2998, 2998, 2998],
            sibling_prices=[2798, 3198],
        )
        self.assertEqual("urgent", signal.severity)
        self.assertGreaterEqual(signal.score, 85)
        self.assertIn("decimal shift", " ".join(signal.reasons))

    def test_decimal_shift_is_urgent_even_without_history(self) -> None:
        signal = self.scorer.score(observation(298))
        self.assertEqual("urgent", signal.severity)
        self.assertGreaterEqual(signal.score, 85)

    def test_small_discount_is_normal(self) -> None:
        signal = self.scorer.score(
            observation(2698),
            history_prices=[2998, 2998, 2898, 2998, 2998],
        )
        self.assertEqual("normal", signal.severity)
        self.assertFalse(signal.is_deal)

    def test_advertised_discount_percent_is_explainable(self) -> None:
        self.assertEqual(90, observation(298).advertised_discount_percent)
        self.assertIsNone(observation(2998).advertised_discount_percent)

    def test_fifty_percent_advertised_sale_qualifies_without_history(self) -> None:
        signal = self.scorer.score(observation(1499))
        self.assertTrue(signal.is_deal)

    def test_real_deep_discount_is_detected(self) -> None:
        signal = self.scorer.score(
            observation(1698),
            history_prices=[2998, 2998, 2998, 2998, 2898],
        )
        self.assertTrue(signal.is_deal)
        self.assertIn(signal.severity, {"notable", "excellent"})

    def test_out_of_stock_reduces_signal(self) -> None:
        in_stock = self.scorer.score(observation(298), history_prices=[2998] * 5)
        unavailable = self.scorer.score(observation(298, in_stock=False), history_prices=[2998] * 5)
        self.assertLess(unavailable.score, in_stock.score)


if __name__ == "__main__":
    unittest.main()
