from __future__ import annotations

import csv
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from ..models import PriceObservation, utc_now


ALIASES = {
    "product_id": ("product_id", "item_id", "item_number", "sku", "id"),
    "title": ("title", "product_name", "name", "description"),
    "price": ("sale_price", "current_price", "price", "offer_price"),
    "regular_price": ("regular_price", "list_price", "original_price", "was_price", "msrp"),
    "url": ("product_url", "product_link", "link", "url"),
    "category": ("category", "product_type", "department", "taxonomy"),
    "availability": ("availability", "stock_status", "in_stock", "inventory_status"),
    "online": (
        "online_available",
        "shipping_available",
        "ship_to_home",
        "delivery_available",
        "fulfillment",
    ),
    "model_number": ("model_number", "model", "mpn", "manufacturer_part_number"),
    "variant_group": ("variant_group", "parent_sku", "item_group_id", "product_group"),
    "observed_at": ("observed_at", "updated_at", "last_updated", "timestamp"),
}

TRUE_VALUES = {"1", "true", "yes", "y", "available", "in stock", "instock"}
FALSE_VALUES = {"0", "false", "no", "n", "unavailable", "out of stock", "outofstock"}


def _normalize_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", value.strip().lower()).strip("_")


def _normalized_row(row: dict[str, Any]) -> dict[str, Any]:
    return {_normalize_key(str(key)): value for key, value in row.items()}


def _pick(row: dict[str, Any], field: str) -> Any:
    for alias in ALIASES[field]:
        value = row.get(alias)
        if value is not None and str(value).strip() != "":
            return value
    return None


def _price_cents(value: Any) -> int | None:
    if value is None or str(value).strip() == "":
        return None
    cleaned = re.sub(r"[^0-9.\-]", "", str(value))
    try:
        return round(float(cleaned) * 100)
    except (TypeError, ValueError):
        return None


def _truth(value: Any) -> bool | None:
    if value is None:
        return None
    normalized = str(value).strip().lower().replace("_", " ")
    if normalized in TRUE_VALUES:
        return True
    if normalized in FALSE_VALUES:
        return False
    return None


def _online_status(value: Any) -> bool | None:
    direct = _truth(value)
    if direct is not None:
        return direct
    normalized = str(value or "").strip().lower()
    if any(word in normalized for word in ("ship", "delivery", "online")):
        return True
    if normalized and any(word in normalized for word in ("pickup only", "store only")):
        return False
    return None


def _timestamp(value: Any) -> datetime:
    if not value:
        return utc_now()
    text = str(value).strip().replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return utc_now()


class ApprovedFeedCollector:
    """Normalizes an authorized CSV, TSV, or JSON product feed."""

    def __init__(
        self,
        path: str | Path,
        *,
        retailer: str,
        location: str = "79938",
    ) -> None:
        self.path = Path(path)
        self.retailer = retailer
        self.location = location

    def collect(self) -> list[PriceObservation]:
        return [self._observation(row) for row in self._rows()]

    def _rows(self) -> Iterable[dict[str, Any]]:
        suffix = self.path.suffix.lower()
        if suffix == ".json":
            payload = json.loads(self.path.read_text(encoding="utf-8-sig"))
            rows = payload if isinstance(payload, list) else payload.get("products", payload.get("observations", []))
            yield from rows
            return
        delimiter = "\t" if suffix == ".tsv" else ","
        with self.path.open("r", encoding="utf-8-sig", newline="") as handle:
            yield from csv.DictReader(handle, delimiter=delimiter)

    def _observation(self, raw_row: dict[str, Any]) -> PriceObservation:
        row = _normalized_row(raw_row)
        product_id = _pick(row, "product_id")
        title = _pick(row, "title")
        price = _price_cents(_pick(row, "price"))
        url = _pick(row, "url")
        missing = [
            name
            for name, value in (
                ("product id", product_id),
                ("title", title),
                ("price", price),
                ("URL", url),
            )
            if value is None
        ]
        if missing:
            raise ValueError(f"Feed row is missing {', '.join(missing)}: {raw_row}")

        availability_value = _pick(row, "availability")
        in_stock = _truth(availability_value)
        if in_stock is None:
            normalized_availability = str(availability_value or "").lower()
            in_stock = "out" not in normalized_availability

        return PriceObservation(
            retailer=self.retailer,
            product_id=str(product_id),
            title=str(title),
            price_cents=int(price),
            regular_price_cents=_price_cents(_pick(row, "regular_price")),
            category=str(_pick(row, "category") or "Uncategorized"),
            currency="USD",
            url=str(url),
            observed_at=_timestamp(_pick(row, "observed_at")),
            in_stock=in_stock,
            online_available=_online_status(_pick(row, "online")),
            location=self.location,
            model_number=(str(_pick(row, "model_number")) if _pick(row, "model_number") else None),
            variant_group=(str(_pick(row, "variant_group")) if _pick(row, "variant_group") else None),
        )

