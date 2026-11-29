from __future__ import annotations

import json
from html.parser import HTMLParser
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from ..models import PriceObservation


class _JsonLdParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.in_jsonld = False
        self.buffer: list[str] = []
        self.documents: list[object] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag.lower() == "script" and attributes.get("type", "").lower() == "application/ld+json":
            self.in_jsonld = True
            self.buffer = []

    def handle_data(self, data: str) -> None:
        if self.in_jsonld:
            self.buffer.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "script" and self.in_jsonld:
            raw = "".join(self.buffer).strip()
            try:
                self.documents.append(json.loads(raw))
            except (json.JSONDecodeError, ValueError):
                pass
            self.in_jsonld = False
            self.buffer = []


def _walk_json(value: object):
    if isinstance(value, dict):
        yield value
        for nested in value.values():
            yield from _walk_json(nested)
    elif isinstance(value, list):
        for nested in value:
            yield from _walk_json(nested)


def _type_is_product(value: object) -> bool:
    if isinstance(value, str):
        return value.lower() == "product"
    if isinstance(value, list):
        return any(str(item).lower() == "product" for item in value)
    return False


def _first_offer(product: dict) -> dict:
    offers = product.get("offers", {})
    if isinstance(offers, list):
        return next((offer for offer in offers if isinstance(offer, dict)), {})
    return offers if isinstance(offers, dict) else {}


def _price_to_cents(value: object) -> int | None:
    if value is None:
        return None
    try:
        return round(float(str(value).replace(",", "")) * 100)
    except (TypeError, ValueError):
        return None


class JsonLdCollector:
    """Collects product data from pages that publish Schema.org Product JSON-LD."""

    def __init__(self, urls: list[str], *, location: str = "online", timeout: int = 20) -> None:
        self.urls = urls
        self.location = location
        self.timeout = timeout

    def collect(self) -> list[PriceObservation]:
        observations: list[PriceObservation] = []
        for url in self.urls:
            observations.append(self.collect_one(url))
        return observations

    def collect_one(self, url: str) -> PriceObservation:
        parsed_url = urlparse(url)
        hostname = (parsed_url.hostname or "").lower()
        if hostname == "lowes.com" or hostname.endswith(".lowes.com"):
            raise PermissionError(
                "Automated Lowe's page collection is disabled. "
                "Import an approved product or affiliate feed instead."
            )
        request = Request(
            url,
            headers={
                "User-Agent": "DealRadar/0.1 (+personal price monitoring)",
                "Accept": "text/html,application/xhtml+xml",
            },
        )
        with urlopen(request, timeout=self.timeout) as response:
            html = response.read().decode(response.headers.get_content_charset() or "utf-8", "replace")

        parser = _JsonLdParser()
        parser.feed(html)
        product = next(
            (node for document in parser.documents for node in _walk_json(document) if _type_is_product(node.get("@type"))),
            None,
        )
        if not product:
            raise ValueError(f"No Schema.org Product data found at {url}")

        offer = _first_offer(product)
        price = _price_to_cents(offer.get("price") or offer.get("lowPrice"))
        if price is None:
            raise ValueError(f"No product price found at {url}")

        retailer = parsed_url.hostname or "unknown"
        retailer = retailer.removeprefix("www.")
        product_id = str(
            product.get("sku")
            or product.get("productID")
            or product.get("mpn")
            or product.get("gtin13")
            or url
        )
        availability = str(offer.get("availability", "")).lower()
        in_stock = not availability or "outofstock" not in availability
        regular_price = _price_to_cents(
            offer.get("highPrice") or product.get("regularPrice") or product.get("listPrice")
        )

        category = product.get("category", "Uncategorized")
        if isinstance(category, dict):
            category = category.get("name", "Uncategorized")

        return PriceObservation(
            retailer=retailer,
            product_id=product_id,
            title=str(product.get("name") or product_id),
            price_cents=price,
            regular_price_cents=regular_price,
            currency=str(offer.get("priceCurrency") or "USD"),
            category=str(category),
            url=url,
            in_stock=in_stock,
            location=self.location,
            model_number=(str(product.get("mpn")) if product.get("mpn") else None),
            variant_group=(str(product.get("isVariantOf")) if product.get("isVariantOf") else None),
        )
