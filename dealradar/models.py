from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class PriceObservation:
    retailer: str
    product_id: str
    title: str
    price_cents: int
    url: str
    observed_at: datetime = field(default_factory=utc_now)
    regular_price_cents: int | None = None
    category: str = "Uncategorized"
    currency: str = "USD"
    in_stock: bool = True
    online_available: bool | None = None
    location: str = "online"
    model_number: str | None = None
    variant_group: str | None = None

    def __post_init__(self) -> None:
        if self.price_cents < 0:
            raise ValueError("price_cents cannot be negative")
        if self.regular_price_cents is not None and self.regular_price_cents < 0:
            raise ValueError("regular_price_cents cannot be negative")
        if self.observed_at.tzinfo is None:
            object.__setattr__(self, "observed_at", self.observed_at.replace(tzinfo=timezone.utc))

    @property
    def price(self) -> float:
        return self.price_cents / 100

    @property
    def advertised_discount_percent(self) -> int | None:
        if (
            self.regular_price_cents is None
            or self.regular_price_cents <= 0
            or self.price_cents >= self.regular_price_cents
        ):
            return None
        return round(
            (self.regular_price_cents - self.price_cents)
            / self.regular_price_cents
            * 100
        )

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["observed_at"] = self.observed_at.isoformat()
        result["price"] = self.price
        result["regular_price"] = (
            self.regular_price_cents / 100 if self.regular_price_cents is not None else None
        )
        result["advertised_discount_percent"] = self.advertised_discount_percent
        return result


@dataclass(frozen=True)
class DealSignal:
    observation: PriceObservation
    score: int
    severity: str
    confidence: int
    reasons: tuple[str, ...]
    historical_median_cents: int | None = None
    comparison_median_cents: int | None = None

    @property
    def is_deal(self) -> bool:
        return self.score >= 40


@dataclass(frozen=True)
class ScanResult:
    observation: PriceObservation
    signal: DealSignal
