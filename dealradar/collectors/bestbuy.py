from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from ..models import PriceObservation
from ..money import price_to_cents


class BestBuyAPIError(RuntimeError):
    pass


class BestBuyCollector:
    """Collects current online sale products through Best Buy's official API."""

    endpoint = "https://api.bestbuy.com/v1/products"

    def __init__(
        self,
        api_key: str,
        *,
        location: str = "79938",
        max_pages: int = 5,
        fetch_json: Callable[[str], dict[str, Any]] | None = None,
    ) -> None:
        self.api_key = api_key.strip()
        self.location = location
        self.max_pages = max(1, min(max_pages, 10))
        self.fetch_json = fetch_json or self._fetch_json

    def collect(self, *, minimum_discount_percent: int = 50) -> list[PriceObservation]:
        observations: list[PriceObservation] = []
        for page in range(1, self.max_pages + 1):
            payload = self.fetch_json(
                self._url(page=page, minimum_discount_percent=minimum_discount_percent)
            )
            products = payload.get("products", [])
            if not isinstance(products, list):
                raise BestBuyAPIError("Best Buy returned an unexpected product response")
            for product in products:
                observation = self._observation(product, minimum_discount_percent)
                if observation is not None:
                    observations.append(observation)
            total_pages = int(payload.get("totalPages", page) or page)
            if page >= total_pages or not products:
                break
        return observations

    def _url(self, *, page: int, minimum_discount_percent: int) -> str:
        search = (
            "(onSale=true&onlineAvailability=true&"
            f"percentSavings>={int(minimum_discount_percent)})"
        )
        fields = ",".join(
            (
                "sku",
                "name",
                "salePrice",
                "regularPrice",
                "url",
                "onlineAvailability",
                "percentSavings",
                "categoryPath",
                "modelNumber",
            )
        )
        query = urlencode(
            {
                "format": "json",
                "show": fields,
                "sort": "percentSavings.dsc",
                "pageSize": 100,
                "page": page,
                "apiKey": self.api_key,
            },
            safe=",",
        )
        return f"{self.endpoint}{search}?{query}"

    def _observation(
        self, product: dict[str, Any], minimum_discount_percent: int
    ) -> PriceObservation | None:
        try:
            price_cents = price_to_cents(product["salePrice"])
            regular_price_cents = price_to_cents(product["regularPrice"])
            sku = str(product["sku"])
            title = str(product["name"])
        except (KeyError, TypeError, ValueError):
            return None
        if price_cents < 0 or regular_price_cents <= price_cents:
            return None
        discount = round((regular_price_cents - price_cents) / regular_price_cents * 100)
        if discount < minimum_discount_percent:
            return None
        category_path = product.get("categoryPath") or []
        category = "Uncategorized"
        if isinstance(category_path, list) and category_path:
            category = str(category_path[-1].get("name") or category)
        url = str(product.get("url") or "").strip()
        if not url.startswith(("http://", "https://")):
            url = f"https://www.bestbuy.com/site/{sku}.p?skuId={sku}"
        return PriceObservation(
            retailer="Best Buy",
            product_id=sku,
            title=title,
            category=category,
            price_cents=price_cents,
            regular_price_cents=regular_price_cents,
            url=url,
            in_stock=True,
            online_available=bool(product.get("onlineAvailability", True)),
            location=self.location,
            model_number=(
                str(product["modelNumber"]) if product.get("modelNumber") else None
            ),
        )

    @staticmethod
    def _fetch_json(url: str) -> dict[str, Any]:
        request = Request(url, headers={"User-Agent": "ProductTracker/0.2"})
        try:
            with urlopen(request, timeout=25) as response:
                return json.load(response)
        except HTTPError as error:
            if error.code in {401, 403}:
                raise BestBuyAPIError(
                    "Best Buy rejected the API key or its request limit was reached"
                ) from error
            raise BestBuyAPIError(f"Best Buy API returned HTTP {error.code}") from error
        except (URLError, TimeoutError, json.JSONDecodeError) as error:
            raise BestBuyAPIError("Could not reach the Best Buy API") from error
