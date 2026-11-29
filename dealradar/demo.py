from __future__ import annotations

from datetime import datetime, timedelta, timezone

from .database import PriceDatabase
from .models import PriceObservation, ScanResult
from .service import DealRadar


def _observation(
    product_id: str,
    title: str,
    price_cents: int,
    regular_price_cents: int,
    observed_at: datetime,
    *,
    category: str,
    variant_group: str | None = None,
) -> PriceObservation:
    return PriceObservation(
        retailer="Lowe's Demo",
        product_id=product_id,
        title=title,
        price_cents=price_cents,
        regular_price_cents=regular_price_cents,
        observed_at=observed_at,
        category=category,
        url=f"https://example.test/products/{product_id}",
        online_available=True,
        model_number=f"MODEL-{product_id}",
        variant_group=variant_group,
    )


def seed_demo(database: PriceDatabase) -> list[ScanResult]:
    radar = DealRadar(database)
    now = datetime.now(timezone.utc).replace(microsecond=0)
    catalog = [
        ("knob-brass", "Classic Brass Passage Door Knob", 2998, "Door Hardware", "classic-knobs"),
        ("knob-nickel", "Classic Nickel Passage Door Knob", 3198, "Door Hardware", "classic-knobs"),
        ("knob-black", "Classic Matte Black Passage Door Knob", 2898, "Door Hardware", "classic-knobs"),
        ("drill-kit", "20V Cordless Drill Kit", 9999, "Power Tools", None),
        ("shop-light", "4-ft LED Shop Light", 3498, "Lighting", None),
    ]
    for days_ago in range(14, 1, -2):
        observed_at = now - timedelta(days=days_ago)
        for index, (product_id, title, regular, category, group) in enumerate(catalog):
            normal_price = regular - (100 if (days_ago + index) % 3 == 0 else 0)
            database.record(
                _observation(
                    product_id,
                    title,
                    normal_price,
                    regular,
                    observed_at,
                    category=category,
                    variant_group=group,
                )
            )

    current = [
        _observation(
            "knob-brass",
            "Classic Brass Passage Door Knob",
            298,
            2998,
            now,
            category="Door Hardware",
            variant_group="classic-knobs",
        ),
        _observation(
            "knob-nickel",
            "Classic Nickel Passage Door Knob",
            398,
            3198,
            now,
            category="Door Hardware",
            variant_group="classic-knobs",
        ),
        _observation(
            "knob-black",
            "Classic Matte Black Passage Door Knob",
            2798,
            2898,
            now,
            category="Door Hardware",
            variant_group="classic-knobs",
        ),
        _observation(
            "drill-kit",
            "20V Cordless Drill Kit",
            5999,
            9999,
            now,
            category="Power Tools",
        ),
        _observation(
            "shop-light",
            "4-ft LED Shop Light",
            3298,
            3498,
            now,
            category="Lighting",
        ),
    ]
    return radar.observe_many(current)
