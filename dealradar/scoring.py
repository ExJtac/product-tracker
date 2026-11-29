from __future__ import annotations

from statistics import median
from typing import Iterable

from .models import DealSignal, PriceObservation


def _median_cents(values: Iterable[int]) -> int | None:
    cleaned = [value for value in values if value > 0]
    return round(median(cleaned)) if cleaned else None


def _drop_fraction(current: int, reference: int | None) -> float:
    if not reference or reference <= 0 or current >= reference:
        return 0.0
    return (reference - current) / reference


class DealScorer:
    """Scores unexpected prices without depending on retailer-specific sale labels."""

    def score(
        self,
        observation: PriceObservation,
        *,
        history_prices: Iterable[int] = (),
        comparison_prices: Iterable[int] = (),
        sibling_prices: Iterable[int] = (),
    ) -> DealSignal:
        history = [price for price in history_prices if price > 0]
        comparisons = [price for price in comparison_prices if price > 0]
        siblings = [price for price in sibling_prices if price > 0]
        historical_median = _median_cents(history)
        comparison_median = _median_cents(comparisons)
        sibling_median = _median_cents(siblings)

        points = 0.0
        reasons: list[str] = []

        advertised_drop = _drop_fraction(
            observation.price_cents, observation.regular_price_cents
        )
        if advertised_drop >= 0.20:
            points += min(60, advertised_drop * 80)
            reasons.append(f"{advertised_drop:.0%} below the advertised regular price")

        history_drop = _drop_fraction(observation.price_cents, historical_median)
        if len(history) >= 3 and history_drop >= 0.18:
            points += min(45, history_drop * 65)
            reasons.append(f"{history_drop:.0%} below its recent median")

        comparison_drop = _drop_fraction(observation.price_cents, comparison_median)
        if comparisons and comparison_drop >= 0.25:
            points += min(25, comparison_drop * 35)
            reasons.append(f"{comparison_drop:.0%} below matching products elsewhere")

        sibling_drop = _drop_fraction(observation.price_cents, sibling_median)
        if len(siblings) >= 2 and sibling_drop >= 0.35:
            points += min(20, sibling_drop * 25)
            reasons.append(f"{sibling_drop:.0%} below sibling variants")

        decimal_reference = historical_median or observation.regular_price_cents
        if decimal_reference and observation.price_cents > 0:
            shifted_error = abs(observation.price_cents * 10 - decimal_reference) / decimal_reference
            if shifted_error <= 0.12:
                points += 55
                reasons.insert(0, "price resembles a one-place decimal shift")

        # Exact zero is interesting but often means a parsing failure, so flag it with low confidence.
        if observation.price_cents == 0:
            points = max(points, 45)
            reasons.insert(0, "zero price needs manual verification")

        if not observation.in_stock:
            points *= 0.35
            reasons.append("currently shown as out of stock")

        confidence = 20
        confidence += min(35, len(history) * 5)
        confidence += 15 if observation.regular_price_cents else 0
        confidence += min(15, len(comparisons) * 5)
        confidence += min(15, len(siblings) * 3)
        if observation.price_cents == 0:
            confidence = min(confidence, 35)
        confidence = min(100, confidence)

        score = min(100, round(points))
        if score >= 85:
            severity = "urgent"
        elif score >= 60:
            severity = "excellent"
        elif score >= 40:
            severity = "notable"
        else:
            severity = "normal"

        return DealSignal(
            observation=observation,
            score=score,
            severity=severity,
            confidence=confidence,
            reasons=tuple(reasons),
            historical_median_cents=historical_median,
            comparison_median_cents=comparison_median,
        )
